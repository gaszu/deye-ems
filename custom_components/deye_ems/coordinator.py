"""Independent EMS runtime: read, plan, journal attempts, then command one owner.

The default is shadow. No operation takes ownership by disabling another
controller. Persisted attempts are not acknowledgements of physical charging.
"""
from __future__ import annotations

import asyncio
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from functools import partial
from hashlib import sha256
import json
import logging
import math
from decimal import Decimal
import re
from urllib.parse import urlsplit
from uuid import uuid4
from zoneinfo import ZoneInfo

from homeassistant.exceptions import HomeAssistantError

from . import cvl
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .const import (DEFAULT_OPTIONS, DEFAULT_SOURCES, DOMAIN,
                    OPTION_RANGES, OPTION_LABELS, battery_source_profile, wizard_sources, active_source)
from .grid_control import (calculate_grid_charge_cap, calculate_grid_charge_increase_cap,
                           calculate_grid_charge as calculate_grid_charge_demand, charge_at_available_power)
from .scheduled_current import (calculate_grid_charge, update_policy, dispatch_ready, initial_dispatch_ready,
                                describe_current_wait, policy_ready, tapering, ordinary_change_material,
                                QUANTUM_A, MAX_STEP_A)
from .planner import (BATTERY_VOLTAGE_MAX_AGE_SECONDS, plan_energy, tariff_context, tariff_identity, tariff_target_items,
                      physical_tariff_tou, tariff_slot_targets, remember_tariff_slot_targets,
                      seasonal_fallback)
from .solcast import forecast_summary
from .slot_meter import update_slot_measurements
from .slot_history import add_actual_soc, timeline_samples, annotate_charging, statistical_origin
from .topology import CTBalanceError, ct_load_balance
from .soc_policy import reserve_lower_bound, writable_reserves
from .inverter_models import hardware_profile, applied_limits
from .tariff_calendar import describe_calendar, annual_validity_revision, intervals_between
from .tariff_settings import DYNAMIC_RESERVE_PROFILES
from .g11_schedule import G11_PROFILE, validate_schedule, compile_schedule
from .telemetry_diagnostics import describe_telemetry, activation_diagnostics, POWER_TIME_SKEW_SECONDS
from .runtime_messages import (
    ConfigurationIssue, SOLAR_SELL_OFF_MESSAGE, charge_stop_reason, runtime_activity, runtime_message, runtime_notice,
)
from . import season_adaptation as seasonal
from .season_calendar import DEFAULT_SEASON_DATES, season_calendar, validate_season_dates, winter_share
from .post_save import cancel_post_save, get_post_save_status, configuration_requires_reload, configuration_editing

_LOGGER = logging.getLogger(__name__)
_UTC = timezone.utc
_TZ = ZoneInfo("Europe/Warsaw")
_BAD = {"unknown", "unavailable", "none", ""}
_TOPOLOGY_WORK_MODES = {"load_only": "Zero Export To Load", "load_with_external_ct": "Zero Export To CT"}
_HARDWARE_SETTINGS = {"work_mode": ("Tryb pracy falownika", "select_option"),
                      "energy_priority": ("Priorytet energii", "select_option"),
                      "tou_enabled": ("Harmonogram TOU", "turn_on"),
                      "battery_low_soc": ("Minimalny próg baterii w Deye", "set_value")}


def _number(value):
    if isinstance(value, bool):
        return None
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (ValueError, TypeError):
        return None


def _stamp(value):
    if isinstance(value, datetime):
        return value.timestamp() if value.tzinfo is not None else None
    if isinstance(value, str):
        try:
            return _stamp(datetime.fromisoformat(value.replace("Z", "+00:00")))
        except ValueError:
            return None
    result = _number(value)
    result = result / 1000 if result is not None and result > 10**11 else result
    return result if result is not None and 0 <= result < 253402214400 else None


# Match only the historical controller roles, never generic EMS sensors or
# notifications. Unknown states are treated as conflicts by the coordinator.
_LEGACY_CONTROLLER = re.compile(
    r"automation\.ems_(?:sterowanie_(?:popoludniowe_magazynu|ladowaniem_(?:nocnym_)?magazynu|tou_deye)"
    r"_[0-9]+kwh_g[0-9][a-z0-9]*(?:_(?:zima|lato))?(?:_old)?"
    r"|emhass_(?:sterowanie|ochrona|plan)_[a-z0-9_]+)"
)


class DeyeEMSCoordinator(DataUpdateCoordinator):
    """One durable runtime per config entry; service writes are always guarded."""

    def __init__(self, hass, entry, *, store=None, clock=None,
                 planner=None, controller=None, statistics_provider=None,
                 solcast_factory=None, solcast_fetcher=None):
        self.entry = entry
        initial = dict(getattr(entry, "data", {}))
        self._options = {**DEFAULT_OPTIONS, **initial, **dict(entry.options)}
        self._tariff_clock_explicit = "tariff_clock_basis" in initial or "tariff_clock_basis" in dict(entry.options)
        self._options["battery_source_profile"] = battery_source_profile(initial, dict(entry.options))
        # Only supported keys can enter the panel, telemetry and plan context.
        saved_sources = {**initial.get("sources", {}), **entry.options.get("sources", {})}
        self._options["sources"] = {k: saved_sources.get(k, v) for k, v in DEFAULT_SOURCES.items()}
        # Older prefixed entries have no PV power field. Match their configured
        # inverter, while preserving any explicit mapping or disabled source.
        prefix = self._options.get("entity_prefix")
        if (isinstance(prefix, str) and prefix.rstrip("_")
                and "pv_power" not in initial.get("sources", {})
                and "pv_power" not in entry.options.get("sources", {})):
            self._options["sources"]["pv_power"] = f"sensor.{prefix.rstrip('_')}_pv_power"
        self._sources = self._metering_sources()
        self._options["solcast"] = {**initial.get("solcast", {}),
                                   **dict(entry.options).get("solcast", {})}
        self._solcast_factory = solcast_factory
        self._solcast_fetcher = solcast_fetcher or self._solcast_fetch_json
        self._solcast_client = None
        self._solcast_status = {"status": "not_configured"}
        self._clock = clock or (lambda: datetime.now(_UTC))
        self._store = store or Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.runtime")
        # Calendar edits are UI-only and have their own storage and lock. They
        # must neither reload the config entry nor wait on the control lock.
        self._season_store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.season_calendar")
        self._season_dates = DEFAULT_SEASON_DATES.copy()
        self._adaptive_shifts = ()
        self._season_forecast = {}
        # The daily archive is persisted by its Recorder sensor, not runtime Store.
        self._season_archive = {}
        self._season_retention = seasonal.DEFAULT_RETENTION.copy()
        self._season_archive_needs_refresh = True
        self._season_archive_recording = None
        self._season_retry = 0
        # The tariff calculator is read-only. Keep completed results outside
        # the controller store and never feed them into charge decisions.
        self.tariff_cost_history = {}
        self.tariff_cost_request = 0
        self._planner = planner or plan_energy
        self._controller = controller or calculate_grid_charge
        self._statistics_provider = statistics_provider or self._recorder_statistics
        # A request belongs to this running controller, not the durable journal
        # of inverter settings that must be restored after a restart.
        self._cvl_message = ""
        self._cvl_stop = False
        self._balance_request = None
        self._lock = asyncio.Lock()
        self._store_lock = asyncio.Lock()
        self._plan_task = None
        self._startup_plan_deadline = 0
        self._waiting_for_plan_inputs = False
        self._startup_control_issue = None
        self._manual_start_waiting = False
        self._startup_unchecked_settings = set()
        self._clock_repair_candidate = None
        self._clock_repair_authority = None
        self._planning_revision = 0
        self._pv_evidence = None
        self._stopped = False
        self._plan_due = 0.0
        self._memory = {"mode": "shadow", "mode_intent": {}, "mode_history": {"events": []},
                        "target_cache": {}, "forecast_cache": {},
                        "load_profiles": {}, "ledger": {}, "plan": {}, "observed_owners": {},
                        "slot_measurements": {}, "safety_raise": {},
                        "solcast_cache": {}, "solcast_context": {}, "solcast_seed": {}, "pv_shortfall": {},
                        "grid_dispatch": {}, "current_policy": {}, "initial_charge_window": {},
                        "metering_context": {}, "soc_floor_guard": {}, "reserve_write_guard": {},
                        "tariff_slot_history": {}, "season_context": {}, "season_adaptation": {},
                        "cvl_config": {}, "cvl_journal": {}, "top_balance": {}, "top_balance_result": {}, "top_balance_modules": {}, "applied_tou_defaults": {},
                        "solar_sell_notice": {}, "hardware_reconciliation": {}, "summer_pv_limit": {},
                        "runtime_error_history": {"events": []}, "charge_stop_history": {"events": []}}
        self._summer_status = {"status": "inactive"}
        self._soc_history = {}
        self._last_save_ts = 0
        self._runtime_history_dirty = False
        self._charge_stop_dirty = False
        self._last_error = None
        self._tariff_runtime_cache = {}
        # Evidence of an accepted service call, never a physical charging ACK.
        # Kept only in RAM: a restart must re-establish settled readback.
        self._pending_grid_reduction = None
        # Private, bounded evidence since this process started. Service return,
        # HA state observation and physical battery response are different facts.
        self._command_diagnostics = {"since": self._now().isoformat(), "retention": "since_boot",
            "counts": {key: 0 for key in ("accepted", "uncertain", "not_sent", "suppressed")},
            "attempts": [], "last_suppressed": None, "readback": None}
        self._grid_reduction_chain = None
        self._current_grid_attempt = None
        super().__init__(hass, _LOGGER, name="Deye EMS", config_entry=entry,
                         update_interval=timedelta(seconds=self._update_seconds()))
        self.data = {"mode": "shadow", "status": "initializing", "owner": "shadow",
                     "inputs": {}, "plan": {}, "control": {}}

    def _now(self):
        value = self._clock()
        if value.tzinfo is None:
            raise ValueError("EMS requires an aware clock")
        return value.astimezone(_TZ)

    def _update_seconds(self):
        return max(5, min(300, int(self._options.get("update_seconds", 10))))

    def _hardware(self):
        return hardware_profile(self._options)

    def _catalog_battery_cap(self):
        try:
            value = self._hardware().get("max_charge_current_a")
            return 1000 if value is None else value
        except (ValueError, TypeError):
            return 0

    def _effective_hardware_limits(self):
        try:
            return {**self._options, **applied_limits(self._options)}
        except (ValueError, TypeError):
            # A corrupt or unsupported profile grants no charging headroom.
            return {**self._options, "inverter_max_power_kw": 0,
                    "inverter_phase_max_power_kw": 0, "discharge_max_kw": 0,
                    "combined_output_limit_kw": 0}

    def _native_power_keys(self):
        if self._options.get("inverter_phases", 3) == 1:
            return ("grid_power", "load_power")
        return ("grid_power", "load_power", "grid_l1_power", "grid_l2_power",
                "grid_l3_power", "load_l1_power", "load_l2_power", "load_l3_power")

    def _metering_sources(self):
        sources = dict(self._options["sources"])
        prefix = self._options.get("entity_prefix", "deye_inverter_")
        if not isinstance(prefix, str) or not prefix:
            prefix = "deye_inverter_"
        prefix = prefix.rstrip("_") + "_"
        # The GRID port is measured by internal CT in either inverter mode.
        # Legacy GRID aliases can follow external CT; resolve generated aliases
        # before telemetry, statistics or control reads without a meter fallback.
        # Keep saved assignments intact for rollback and preserve custom meters.
        for key in self._native_grid_keys():
            suffix = key.removeprefix("grid")
            if sources[key] in (f"sensor.deye_inverter_{key}", f"sensor.{prefix}{key}"):
                name = sources[key].removesuffix(key)
                sources[key] = f"{name}internal_ct{suffix}"
        return sources

    def _native_grid_keys(self):
        return tuple(key for key in self._native_power_keys() if key.startswith("grid"))

    @property
    def options(self):
        public = {key: self._options[key] for key in {*DEFAULT_OPTIONS, "sources", "extra_loads"}
                  if key != "solcast" and key in self._options}
        public["sources"] = dict(self._sources)
        # Report the very same alternatives the wizard offers. Do not infer
        # them from a blank reading, which may only mean a brief outage.
        alternatives = []
        public["wizard_sources"] = sorted(wizard_sources(
            self.entry.data, self.entry.options, self.hass.states.get, alternatives=alternatives))
        public["source_alternatives"] = alternatives
        # Match the options wizard even on old entries with no stored prefix.
        public["entity_prefix"] = self._options.get("entity_prefix", "deye_inverter_")
        config = self._options.get("solcast", {})
        public["solcast_configured"] = self._solcast_configured()
        public["solcast_site_count"] = len(config.get("resource_ids", []))
        threshold = self._inverter_soc_threshold()
        bound = reserve_lower_bound(threshold) if threshold is not None else None
        choices = self.reserve_write_choices()
        public.update(min_soc_lower_bound=bound, min_soc_bound_valid=bound is not None,
                      min_soc_inverter_threshold=threshold,
                      effective_min_soc_percent=self._effective_min_soc(),
                      min_soc_write_min=choices[0] if choices else None,
                      min_soc_write_max=choices[-1] if choices else None,
                      min_soc_write_step=choices[1] - choices[0] if len(choices) > 1 else 1)
        try:
            public["hardware_profile"] = self._hardware()
            public["effective_hardware_limits"] = applied_limits(self._options)
        except (ValueError, TypeError):
            public["hardware_profile"] = {"control_supported": False, "error": "invalid_inverter_profile"}
            public["effective_hardware_limits"] = {}
        try:
            public["tariff_calendar"] = describe_calendar(self._now(),
                self._options.get("tariff_profile", "legacy_g13"), self._options.get("tariff_clock_basis", "local"))
        except (ValueError, TypeError, KeyError):
            public["tariff_calendar"] = {"within_validity": False, "issue": "invalid_tariff_configuration", "today": [], "tomorrow": []}
        if self._real_tariff():
            public["tariff_calendar"].update(valid=self._tariff_context(self._now()).get("valid") is True,
                issue=self._tariff_context(self._now()).get("issue"))
            public["physical_tou"] = self._tou_program(self._now())
        public["g11_schedule_status"] = self._g11_schedule_status(self._now())
        return self._redact(public)

    def _inverter_soc_threshold(self):
        return self._measurement("battery_low_soc", self._now(), unit="%", low=0, high=90)

    def _soc_lower_bound(self):
        low = self._inverter_soc_threshold()
        return reserve_lower_bound(low) if low is not None else None

    def _effective_min_soc(self, candidate=None):
        bound = self._soc_lower_bound()
        if bound is None:
            retained = _number(self._memory.get("soc_floor_guard", {}).get("lower_bound"))
            bound = max(40, retained if retained is not None and 5 <= retained <= 90 else 40)
        configured = self._options["min_soc_percent"]
        guard = self._memory["reserve_write_guard"]
        held = _number(guard.get("previous_floor"))
        # HA persists entry options independently of the command journal. A
        # restart between them must retain the old floor until both agree.
        completed = guard.get("confirmed") is True and guard.get("target") == configured
        floor = configured if candidate is None else candidate
        return max(floor, bound, held if not completed and held is not None and 5 <= held <= 90 else 0)

    def reserve_write_choices(self):
        entity_id = self._sources.get("battery_low_soc", "")
        if (not isinstance(entity_id, str) or not entity_id.startswith("number.") or self._soc_lower_bound() is None
                or any(entity == entity_id for key, entity in self._sources.items() if key != "battery_low_soc")):
            return ()
        return writable_reserves(self._state("battery_low_soc"))

    @property
    def effective_loads(self):
        """The public meters explicitly saved in the receiver list."""
        return self._redact(self._configured_channels())

    @property
    def loads_revision(self):
        snapshot = json.dumps(self.effective_loads, sort_keys=True, separators=(",", ":"))
        return sha256(snapshot.encode("utf-8")).hexdigest()[:24]

    def _redact(self, value):
        """Secrets stay exclusively in the private ConfigEntry options."""
        if isinstance(value, dict):
            return {k: self._redact(v) for k, v in value.items()
                    if str(k).lower() not in ("api_key", "apikey", "authorization", "access_token", "password", "token")}
        if isinstance(value, (list, tuple)):
            return [self._redact(item) for item in value]
        if isinstance(value, str):
            secret = self._options.get("solcast", {}).get("api_key")
            if isinstance(secret, str):
                for candidate in (secret, secret.strip()):
                    if candidate:
                        value = value.replace(candidate, "[redacted]")
            return value
        return deepcopy(value)

    def _solcast_configured(self):
        config = self._options.get("solcast", {})
        return bool(config.get("api_key")) and config.get("enabled", True) is not False

    @property
    def mode(self):
        return self._memory.get("mode", "shadow")

    @property
    def _last_error(self):
        return self._runtime_error_code

    @_last_error.setter
    def _last_error(self, value):
        previous = getattr(self, "_runtime_error_code", None)
        self._runtime_error_code = value
        if value:
            self._runtime_error_sequence = getattr(self, "_runtime_error_sequence", 0) + 1
        if not value or value == previous:
            return
        code, description = runtime_message(value)
        if previous and runtime_message(previous)[0] == code:
            return
        # Odrębna historia pozostawia zapis po skasowaniu bieżącego błędu.
        # Używa okresowego zapisu Store, żeby diagnostyka nie wstrzymywała sterowania.
        events = self._memory["runtime_error_history"]["events"]
        events.append({"at": self._now().isoformat(), "code": code, "description": description})
        del events[:-50]
        self._runtime_history_dirty = True

    @property
    def auto_resume_requested(self):
        # Older stores cannot distinguish a pause from STOP. Preserve legacy
        # shadow rather than assuming permission to write after an upgrade.
        intent = self._memory.get("mode_intent", {})
        return intent.get("requested") == "active" if intent else self.mode == "active"

    def _record_mode_event(self, requested, reason):
        event = {"requested": requested, "reason": reason, "at": self._now().isoformat()}
        history = self._memory["mode_history"]
        events = history.get("events")
        if not isinstance(events, list):
            events = history["events"] = []
        events.append(event)
        del events[:-30]
        self._runtime_history_dirty = True
        _LOGGER.info("EMS mode intent: %s (%s).", requested, reason)
        return event.copy()

    def _record_mode_intent(self, requested, reason):
        self._memory["mode_intent"] = self._record_mode_event(requested, reason)

    async def async_initialize(self):
        """Load state only. The caller performs the first coordinator refresh."""
        self._startup_plan_deadline = asyncio.get_running_loop().time() + 60
        try:
            season_dates = await self._season_store.async_load()
            if season_dates is not None:
                if isinstance(season_dates, dict) and "dates" in season_dates:
                    self._season_dates = validate_season_dates(season_dates["dates"])
                    self._season_retention = seasonal.validate_retention(season_dates.get("retention", seasonal.DEFAULT_RETENTION))
                else:
                    self._season_dates = validate_season_dates(season_dates)
        except (ValueError, OSError, HomeAssistantError):
            _LOGGER.warning("Nie udało się wczytać kalendarza okresów EMS. Użyto domyślnych dat.")
        saved = await self._store.async_load()
        if isinstance(saved, dict):
            for key in self._memory:
                if key == "mode":
                    if saved.get(key) in ("shadow", "active"):
                        self._memory[key] = saved[key]
                elif key in ("grid_dispatch", "initial_charge_window") and key in saved and not isinstance(saved[key], dict):
                    self._memory[key] = {"invalid": True}
                elif isinstance(saved.get(key), dict):
                    self._memory[key] = saved[key]
        # Do not reuse targets calculated with the former forecast margin.
        # Keep the entry, manual mode, schedule, command journal and history.
        if (isinstance(saved, dict) and saved.get("reserve_policy") != {"direct": True}
                and (saved.get("soc_floor_guard") or saved.get("season_context"))):
            for key in ("plan", "target_cache", "safety_raise"):
                self._memory[key] = {}
            self._plan_due = 0
        self._memory["reserve_policy"] = {"direct": True}
        self._sync_season_context()
        # Older releases stored module IDs only for a running session. Carry
        # that list forward once, while preserving intentionally empty lists.
        if "entities" not in self._memory["top_balance_modules"]:
            existing_modules = self._memory["top_balance"].get("module_current_entities")
            if isinstance(existing_modules, list):
                self._memory["top_balance_modules"]["entities"] = existing_modules.copy()
        self._memory = self._redact(self._memory)
        # Accept only the bounded public audit records produced by this engine.
        mode_events = self._memory["mode_history"].get("events")
        self._memory["mode_history"]["events"] = [row for row in
            (mode_events[-30:] if isinstance(mode_events, list) else ())
            if isinstance(row, dict) and row.get("requested") in ("active", "shadow")
            and isinstance(row.get("reason"), str) and _stamp(row.get("at")) is not None]
        events = self._memory["runtime_error_history"].get("events")
        restored = []
        for event in events[-50:] if isinstance(events, list) else ():
            if not isinstance(event, dict) or not isinstance(event.get("code"), str):
                continue
            at = event.get("at")
            if not isinstance(at, str) or len(at) > 40:
                continue
            try:
                timestamp = datetime.fromisoformat(at)
            except ValueError:
                continue
            if timestamp.tzinfo is not None:
                code, description = runtime_message(event["code"])
                restored.append({"at": timestamp.isoformat(), "code": code, "description": description})
        self._memory["runtime_error_history"] = {"events": restored}
        stops = self._memory["charge_stop_history"].get("events")
        self._memory["charge_stop_history"]["events"] = [
            row for row in (stops[-5:] if isinstance(stops, list) else ())
            if isinstance(row, dict) and _stamp(row.get("at")) is not None
        ]
        # A previous run's notifications do not establish the current inverter
        # state. Recreate discrepancies from usable HA readbacks after restart.
        self._memory["hardware_reconciliation"] = {}
        self._startup_unchecked_settings = {
            *_HARDWARE_SETTINGS, *(f"tou_{field}_{slot}" for field in ("time", "gc") for slot in range(1, 7))}
        # An active session survives a restart. A voltage increase never
        # receives new authority from an old session or a prepared call.
        if self._memory["cvl_journal"]:
            self._memory["cvl_journal"]["phase"] = ("conflict" if
                self._memory["cvl_journal"].get("phase") == "conflict" else "restore")
        self._memory["top_balance"].pop("cvl_start", None)
        # Keep the operator's TOP BALANCE intent across restarts. The saved
        # slot, source identities and startup guards are rechecked before writes.
        # A restart retains the target latch and journal; re-read current inputs.
        self._memory["current_policy"]["observed_at"] = None
        dispatch = self._memory["grid_dispatch"]
        if (dispatch.get("outcome") in ("prepared", "accepted", "uncertain")
                and isinstance(dispatch.get("positive_deadline"), str)):
            at = _number(dispatch.get("attempt_at"))
            if at is not None and at <= self._now().timestamp():
                self._memory["initial_charge_window"] = {"version": 1,
                    "deadline": dispatch["positive_deadline"], "at": at,
                    "id": dispatch.get("id"), "spent": True}
        recovery = self._dispatch_history(self._now())
        if dispatch.get("outcome") == "prepared" and recovery["known"]:
            # A crash may have happened after a slow Store and actual dispatch.
            # An unfinished write-ahead record cannot grant an early retry.
            dispatch.update(outcome="uncertain", possible_at=self._now().timestamp())
            ordinary_at = recovery.get("ordinary_positive_at")
            if recovery.get("ordinary_kind") != "safety":
                ordinary_at = self._now().timestamp()
            self._set_ordinary_positive_history(dispatch,
                known=recovery.get("ordinary_positive_known") is True,
                kind=recovery.get("ordinary_kind", "legacy"), at=ordinary_at,
                previous=recovery.get("ordinary_positive_at"))
        # A restart does not grant authority over another controller, nor does
        # a restored active mode allow writes with unavailable telemetry.
        if (self.mode == "active" and self._memory["mode_intent"].get("requested") == "shadow"
                and not self._memory["top_balance"]):
            self._memory["mode"] = "shadow"
            await self._save()
        completion = self._post_save_status()
        pending_reload = completion.get("status") in ("waiting", "checking")
        if (completion.get("status") == "cancelled" and completion.get("reason") == "activation_cancelled"
                and self.mode == "shadow" and self.auto_resume_requested):
            # STOP can also arrive while the old coordinator is unloaded.
            # Do not let the replacement's persisted edit intent supersede it.
            self._record_mode_intent("shadow", "manual_stop")
            await self._save()
        if self.mode == "active" and pending_reload:
            self._record_mode_intent("active", "configuration_pause")
            self._memory["mode"] = "shadow"
            await self._save()
        elif (self.mode == "shadow" and not pending_reload and self.auto_resume_requested
                and self._memory["mode_intent"].get("reason") == "configuration_pause"
                and not self._memory["top_balance"]):
            # The editor lease existed only in RAM. Its durable intent permits
            # ordinary startup preflight, not a bypass of safety or ownership.
            if self._owner_conflicts():
                self._record_mode_intent("shadow", "ownership_conflict")
            else:
                self._memory["mode"] = "active"
                self._record_mode_intent("active", "restored_configuration_pause")
            await self._save()
        if self.mode == "active":
            self._check_startup_control(initial=True)

    def _check_startup_control(self, *, initial=False):
        previous = self._startup_control_issue
        try:
            self._preflight(reconcile=True)
        except ValueError as error:
            self._startup_control_issue = str(error)
            if initial or previous != self._startup_control_issue:
                self._record_mode_event("active", "startup_preflight_blocked")
        else:
            self._startup_control_issue = None
            if initial or previous is not None:
                self._record_mode_event("active", "startup_preflight_ready")

    async def async_shutdown(self):
        """Cancel future work, without emitting hardware commands on unload."""
        self._balance_request = None
        self._stopped = True
        self._cvl_stop = True
        if self._memory["cvl_journal"]:
            async with self._lock:
                await cvl.restore(self)
        self._pending_grid_reduction = None
        self._grid_reduction_chain = None
        await self._cancel_planning()
        shutdown = getattr(super(), "async_shutdown", None)
        if shutdown is not None:
            await shutdown()
        if self._runtime_history_dirty:
            try:
                await self._save()
            except Exception:
                _LOGGER.warning("Nie udało się zapisać historii komunikatów przy zamykaniu EMS.")

    @property
    def season_calendar(self):
        now = self._now()
        view = season_calendar(self._season_dates, now, self._adaptive_shifts)
        view["retention"] = self._season_retention.copy()
        view["archive_date"] = self._season_archive.get("as_of")
        view["archive_recording"] = self._season_archive_recording
        view["archive_display"] = seasonal.archive_display(
            self._season_archive, self._season_source(), self._season_retention)
        view["adaptation"] = seasonal.describe(self._memory["season_adaptation"], self._season_dates,
                                               now.astimezone(_TZ).date(), self._adaptive_shifts)
        return view

    def _summer_policy(self, now):
        return (not self._custom_g11(now) and self._winter_share(now) == 0 and
                season_calendar(self._season_dates, now, self._adaptive_shifts)["period"] == "summer")

    def _winter_share(self, now):
        return winter_share(self._season_dates, now, self._adaptive_shifts)

    def _season_source(self):
        # Fingerprint only PV inputs. A battery replacement or a different
        # storage capacity must not change the season or its evidence.
        source = [self._pv_measurement_context(), self._forecast_context(),
                  [self._sources.get(k) for k in ("pv_today", "pv_tomorrow", "pv_day3")]]
        return sha256(json.dumps(source, sort_keys=True, default=str).encode()).hexdigest()

    def _restore_adaptation(self):
        previous = self._memory["season_adaptation"]
        now = self._now()
        today = now.astimezone(_TZ).date()
        if previous and (previous.get("context") != self._season_source()
                         or previous.get("dates") != self._season_dates):
            # Neither votes nor forecast calibration transfer to another site.
            old = seasonal.offsets(previous, self._season_dates, today) or self._adaptive_shifts
            self._memory["season_adaptation"] = previous = {}
            self._season_forecast = {}
            self._season_archive = {}
            self._season_archive_needs_refresh = True
            self._planning_revision += 1
            self._plan_due = 0
            if winter_share(self._season_dates, now, old) != winter_share(self._season_dates, now):
                for key in ("plan", "target_cache", "safety_raise"):
                    self._memory[key] = {}
        self._adaptive_shifts = seasonal.offsets(previous, self._season_dates, today)

    def _capture_season_forecast(self, rows, now, issued):
        installed = _number(self._options.get("pv_peak_kwp"))
        specific = self._options.get("pv_forecast_mode") == "specific_profile"
        reference = _number(self._pv_reference_capacity()) if specific else installed
        version = seasonal.forecast_version(rows, now, issued, installed, reference)
        if version:
            version["context"] = self._season_source()
            # Preserve the first observation of an unchanged version. Re-reading
            # the same forecast every five minutes is not another data point.
            if all(self._season_forecast.get(k) == version[k] for k in ("issued_at", "context", "daily_kwh", "daily_p10_kwh")):
                return
        self._season_forecast = version

    @property
    def season_forecast(self):
        return self._season_forecast

    @property
    def tomorrow_pv(self):
        tomorrow = self._now().astimezone(_TZ).date() + timedelta(days=1)
        return self._season_forecast.get("daily_kwh", {}).get(tomorrow.isoformat())

    @property
    def season_archive(self):
        return self._season_archive

    async def _read_season_history(self, midnight, source):
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.statistics import statistics_during_period
        recorder = get_instance(self.hass)
        rows = []
        if source:
            job = partial(statistics_during_period, self.hass,
                          start_time=(midnight-timedelta(days=self._season_retention["measurements"])).astimezone(_UTC),
                          end_time=midnight.astimezone(_UTC), statistic_ids={source},
                          period="hour", units={"power": "W"}, types={"mean"})
            result = await asyncio.wait_for(recorder.async_add_executor_job(job), 10)
            rows = result.get("statistics", result).get(source, [])
        # Read the previous daily archive as one compact Recorder attribute.
        # Its latest record contains the whole requested window, so ordinary
        # 15–31 day raw-history purge does not remove older daily values.
        versions, archives = [], []
        from homeassistant.components.recorder.history import get_significant_states
        from homeassistant.helpers import entity_registry as er
        registry = er.async_get(self.hass)
        forecast = registry.async_get_entity_id("sensor", DOMAIN, f"{self.entry.entry_id}_season_forecast")
        archive = registry.async_get_entity_id("sensor", DOMAIN, f"{self.entry.entry_id}_season_archive")
        if forecast:
            job = partial(get_significant_states, self.hass,
                          (midnight-timedelta(days=self._season_retention["forecasts"]+1)).astimezone(_UTC),
                          midnight.astimezone(_UTC), entity_ids=[forecast],
                          include_start_time_state=False, significant_changes_only=False)
            states = await asyncio.wait_for(recorder.async_add_executor_job(job), 10)
            versions = [s.attributes.get("version") for s in states.get(forecast, [])
                        if not s.attributes.get("restored")]
        if archive:
            entity_filter = getattr(recorder, "entity_filter", None)
            self._season_archive_recording = "excluded" if entity_filter is not None and not entity_filter(archive) else "included"
            # A restart later on the same day must recover today's row.
            # Propagate failures: an empty result is not equivalent to a failed
            # read and must not overwrite an archive whose contents are unknown.
            job = partial(get_significant_states, self.hass,
                          (midnight-timedelta(days=42)).astimezone(_UTC), self._now().astimezone(_UTC),
                          entity_ids=[archive], include_start_time_state=False, significant_changes_only=False)
            states = await asyncio.wait_for(recorder.async_add_executor_job(job), 10)
            archives = [s.attributes.get("archive") for s in states.get(archive, [])
                        if not s.attributes.get("restored")]
        return rows, versions, archives

    async def _refresh_adaptation(self, now):
        local = now.astimezone(_TZ)
        today = local.date()
        previous = self._memory["season_adaptation"]
        context, dates = self._season_source(), self._season_dates.copy()
        retention = self._season_retention.copy()
        archive_current = (self._season_archive.get("as_of") == today.isoformat()
                           and self._season_archive.get("context") == context
                           and self._season_archive.get("retention") == retention)
        if ((local.hour < 4 and self._season_archive and not self._season_archive_needs_refresh)
                or (previous.get("day") == today.isoformat() and archive_current
                    and not self._season_archive_needs_refresh)
                or now.timestamp() < self._season_retry):
            return
        # No network fetches, no waiting for Recorder under the dispatch lock.
        self._season_retry = now.timestamp() + 3600
        rows, versions, snapshots = await self._read_season_history(
            local.replace(hour=0, minute=0, second=0, microsecond=0), self._sources.get("pv_power"))
        restored = seasonal.latest_archive([*snapshots, self._season_archive], today, context)
        if local.hour < 4:
            # At startup before daily statistics are complete, restore only;
            # never create a new day's analysis or count a decision vote.
            async with self._lock:
                if not self._stopped and self._season_source() == context and self._season_retention == retention:
                    if restored:
                        self._season_archive = seasonal.rolling_archive(restored, {}, [],
                            date.fromisoformat(restored["as_of"]), context, retention)
                    self._season_archive_needs_refresh = False
            return
        days = seasonal.production_days(rows, today, _number(self._options.get("pv_peak_kwp")), retention["measurements"])
        archive = seasonal.rolling_archive(restored, days, versions, today, context, retention)
        forecast = self._season_forecast
        issued = _stamp(forecast.get("issued_at"))
        if issued is None or not 0 <= now.timestamp() - issued <= 86400:
            forecast = {}
        sample = seasonal.evidence(seasonal.archive_measurements(archive), forecast,
                                   seasonal.archive_versions(archive, context), today, context,
                                   retention["forecasts"])
        updated = seasonal.decide(previous, dates, today, sample, context)
        if updated is previous:
            # Rebuild the archive after a restart or retention edit, but a
            # second analysis of the day cannot contribute another vote.
            updated = {**previous, "sample": {k: v for k, v in sample.items() if k != "paired"}}
        async with self._lock:
            if (self._stopped or self._season_dates != dates or self._season_source() != context
                    or self._season_retention != retention or self._now().astimezone(_TZ).date() != today
                    or self._memory["season_adaptation"] is not previous):
                return
            shifts = seasonal.offsets(updated, dates, today)
            self._memory["season_adaptation"] = updated
            # The sensor exposes this record on the next coordinator update.
            # It is never included in the independent actuator/decision store.
            self._season_archive = archive
            self._season_archive_needs_refresh = False
            if shifts != self._adaptive_shifts:
                self._adaptive_shifts = shifts
                self._planning_revision += 1
                self._plan_due = 0
            await self._save()


    def _sync_season_context(self):
        self._restore_adaptation()
        # The calendar and controller have separate durable stores. A restart
        # between writes must not revive targets from a different calendar.
        # The continuous weight itself is NOT the key: a plan must remain valid
        # between normal five-minute updates.
        context = {k: self._season_dates[k] for k in ("winter", "spring")}
        if self._memory["season_context"] == context:
            return
        previous = self._memory["season_context"]
        self._memory["season_context"] = context
        self._planning_revision += 1
        self._plan_due = 0
        # A harmless edit (or migration from a matching binary policy) must
        # not briefly replace a valid plan with the higher no-forecast target.
        now = self._now()
        if previous:
            try:
                old_dates = validate_season_dates({**self._season_dates, **previous})
            except ValueError:
                pass
            else:
                if winter_share(old_dates, now) == winter_share(context, now):
                    return
        if not previous and context == {k: DEFAULT_SEASON_DATES[k] for k in context}:
            if winter_share(context, now) == float(now.month in (10, 11, 12, 1, 2, 3)):
                return
        for key in ("plan", "target_cache", "safety_raise"):
            self._memory[key] = {}

    async def async_save_season_dates(self, value):
        dates = validate_season_dates(value)
        # Serialize with dispatch and plan acceptance. Saving never calls
        # inverter services. A failed write leaves the old snapshot intact.
        async with self._lock:
            try:
                await self._season_store.async_save(self._season_config(dates, self._season_retention))
            except (OSError, HomeAssistantError) as error:
                raise ValueError("Nie udało się zapisać dat okresów EMS.") from error
            self._season_dates = dates
            self._sync_season_context()

    @staticmethod
    def _season_config(dates, retention):
        # Keep the original calendar-store schema when using the defaults.
        return dates if retention == seasonal.DEFAULT_RETENTION else {"dates": dates, "retention": retention}

    async def async_save_season_retention(self, value):
        retention = seasonal.validate_retention(value)
        async with self._lock:
            try:
                await self._season_store.async_save(self._season_config(self._season_dates, retention))
            except (OSError, HomeAssistantError) as error:
                raise ValueError("Nie udało się zapisać retencji sezonów.") from error
            self._season_retention = retention
            if self._season_archive:
                self._season_archive = seasonal.rolling_archive(self._season_archive, {}, [],
                        date.fromisoformat(self._season_archive["as_of"]), self._season_source(), retention)
            self._season_archive_needs_refresh = True
            self._season_retry = 0
            self._plan_due = 0

    async def async_save_g11_schedule(self, value):
        """Commit the user's six slots; the guarded active driver owns all hardware writes."""
        async with self._lock:
            now = self._now()
            if (self.mode != "shadow" or self._memory["top_balance"] or self._stopped
                    or configuration_requires_reload(self.hass, self.entry.entry_id, self)):
                raise ValueError("Zakończ TOP BALANCE i przejdź do obserwacji przed zapisem G11.")
            if not self._g11_selected(now) or not self._flat_tariff(now):
                raise ValueError("Harmonogram jest dostępny wyłącznie dla potwierdzonej taryfy G11.")
            if self._soc_lower_bound() is None:
                raise ValueError("Brak potwierdzonego dolnego progu baterii.")
            schedule = validate_schedule(value, self._effective_min_soc(), self._options["grid_max_soc_percent"])
            if schedule == self._options.get("g11_schedule"):
                return
            # Do not let a stale plan/slot latch authorize charging after a
            # schedule edit. Preserve the independent current command journal.
            await self._cancel_planning()
            previous = {key: deepcopy(self._memory[key]) for key in (
                "plan", "target_cache", "safety_raise", "current_policy", "initial_charge_window", "applied_tou_defaults")}
            for key in previous:
                self._memory[key] = {}
            self._memory["applied_tou_defaults"] = {"signature": "pending"}
            try:
                await self._save()
            except BaseException:
                self._memory.update(previous)
                raise
            self._planning_revision += 1
            self._plan_due = 0
            candidate = {**self._options, "g11_schedule": schedule}
            # Native options listener fences/reloads this coordinator and
            # resumes only the existing operator intent, never a manual STOP.
            self.hass.config_entries.async_update_entry(self.entry, options=deepcopy(candidate))
            self._options["g11_schedule"] = schedule
            self._tariff_runtime_cache = {}
        await self.async_request_refresh()

    async def async_set_option(self, key, value, *, from_number_entity=False):
        if from_number_entity and key not in OPTION_RANGES:
            raise ValueError("Expected a numeric EMS setting")
        if key not in DEFAULT_OPTIONS and key not in ("sources", "extra_loads"):
            raise ValueError("Unknown EMS setting")
        if key in ("inverter_model", "inverter_phases", "connection_phases", "inverter_phase"):
            raise ValueError("Model i fazy zmień przez kreator falownika w trybie obserwacji.")
        if key in ("tariff_profile", "tariff_clock_basis", "tariff_contract_confirmed", "g11_schedule"):
            raise ValueError("Operatora, taryfę i zegar zmień przez kreator taryfy w trybie obserwacji.")
        if key == "extra_loads":
            async with self._lock:
                await self._commit_loads_locked(value)
            await self.async_request_refresh()
            return
        if key == "sources":
            if not isinstance(value, dict) or any(k not in DEFAULT_SOURCES for k in value):
                raise ValueError("Invalid source mapping")
            if any(not isinstance(v, str) or (v and "." not in v) for v in value.values()):
                raise ValueError("Sources must be entity IDs")
        elif key == "solcast":
            raise ValueError("Configure credentials in the integration setup")
        elif key == "topology":
            if value not in ("load_only", "load_with_external_ct"):
                raise ValueError("Invalid metering topology")
        elif key == "pv_forecast_mode":
            if value not in ("whole_system", "specific_profile"):
                raise ValueError("Invalid PV forecast mode")
        elif key in ("pv_peak_kwp", "pv_forecast_reference_kwp") and value is None:
            if key == "pv_peak_kwp" and self.mode == "active":
                raise ValueError("Switch to shadow before clearing PV capacity")
        else:
            number = _number(value)
            low, high = OPTION_RANGES.get(key, (5, 300))[:2]
            if number is None or not low <= number <= high:
                raise ConfigurationIssue("option_range", "Setting outside its allowed range")
            value = int(number) if key == "update_seconds" else number
        async with self._lock:
            if (key in ("sources", "extra_loads", "topology", "combined_output_limit_kw")
                    and self.mode == "active" and not from_number_entity):
                if key == "topology":
                    raise ValueError("Przejdź do obserwacji przed zmianą trybu falownika.")
                raise ValueError("Switch to shadow before changing hardware mappings")
            if key == "sources":
                # Check inside the lock, so a stale panel cannot bypass the
                # same read-only assignments enforced by the options wizard.
                locked = wizard_sources(self.entry.data, self.entry.options, self.hass.states.get)
                if any((k in locked or not active_source(k, self._options)) and v != self._options["sources"][k] for k, v in value.items()):
                    raise ValueError("To źródło zmienisz w kreatorze.")
                value = {**self._options["sources"], **value}
            # Merge queued HA saves for related parameters before validating the
            # whole set. The live coordinator keeps the old hardware limits.
            saved = dict(self.entry.options)
            candidate = {**self._options, **(saved if from_number_entity else {}), key: value}
            floor = value if key == "min_soc_percent" else self._effective_min_soc(candidate["min_soc_percent"])
            if floor > candidate["grid_max_soc_percent"]:
                raise ConfigurationIssue("reserve_limit", "Rezerwa SoC przekracza maksymalny cel ładowania z sieci.")
            if key == "min_soc_percent":
                if self._setup_defer_configuration_write():
                    if value not in self.reserve_write_choices():
                        raise ConfigurationIssue("reserve_option")
                else:
                    await self._sync_reserve_locked(value)
            if from_number_entity:
                if candidate[key] != saved.get(key, self._options[key]):
                    # The options listener owns the guarded pause and readback,
                    # reload, fresh plan and reactivation. Never hot-apply a
                    # pending number while the old coordinator owns control.
                    self.hass.config_entries.async_update_entry(self.entry, options={**saved, key: value})
                return
            if key == "topology" and not self._setup_defer_configuration_write() and not self._initial_setup_pending():
                # With a complete setup confirm explicit topology changes.
                # In incomplete setup the saved layout waits for activation.
                await self._set_topology_work_mode(value)
            await self._cancel_planning()
            self._planning_revision += 1
            self._options[key] = value
            if key != "update_seconds":
                self._memory["plan"] = {}
            self._sources = self._metering_sources()
            self._restore_adaptation()
            if key == "grid_max_soc_percent":
                # Discard targets calculated against the previous ceiling,
                # keeping measured load profiles available for replanning.
                self._memory["target_cache"] = {}
                self._memory["safety_raise"] = {}
            if key in ("min_soc_percent", "sources", "extra_loads",
                       "pv_peak_kwp", "pv_forecast_reference_kwp", "pv_forecast_mode"):
                self._memory["target_cache"] = {}
                self._memory["safety_raise"] = {}
                self._memory["load_profiles"] = {}
            self._plan_due = 0
            self.update_interval = timedelta(seconds=self._update_seconds())
            self.hass.config_entries.async_update_entry(self.entry, options=dict(self._options))
            await self._save()
        await self.async_request_refresh()

    async def async_prepare_reserve_option(self, changes):
        """Confirm the inverter threshold before the native options flow saves its entry."""
        async with self._lock:
            options = {**self._options, **self.entry.options, **changes}
            target = options["min_soc_percent"]
            if target > options["grid_max_soc_percent"]:
                raise ConfigurationIssue("reserve_limit")
            if self._setup_defer_configuration_write():
                if target not in self.reserve_write_choices():
                    raise ConfigurationIssue("reserve_option")
            else:
                await self._sync_reserve_locked(target)

    async def _sync_reserve_locked(self, reserve):
        """Journal an explicit write and retain the previous floor until HA confirms both settings."""
        if self._stopped or self._memory["top_balance"] or self._owner_conflicts():
            raise ConfigurationIssue("reserve_busy")
        choices = self.reserve_write_choices()
        if not choices:
            raise ConfigurationIssue("reserve_source")
        if reserve not in choices:
            raise ConfigurationIssue("reserve_option")
        # Write the chosen percentage unchanged. Keep the old floor in force
        # until both the fresh HA readback and options commit agree.
        low = reserve
        current = self._inverter_soc_threshold()
        previous = self._memory["reserve_write_guard"]
        if current == low and (not previous or previous.get("confirmed") is True
                               and previous.get("target") == reserve):
            return
        pending = {"previous_floor": self._effective_min_soc(), "target": reserve, "confirmed": False}
        self._memory["reserve_write_guard"] = pending
        if current != low:
            sent_at = self._now().timestamp()
            if not await self._attempt(self._sources["battery_low_soc"], "set_value", low, sent_at, cooldown=10):
                raise ConfigurationIssue("reserve_write")
            for attempt in range(21):
                state = self._state("battery_low_soc")
                report = _stamp(getattr(state, "last_reported", None) or getattr(state, "last_updated", None))
                readback = self._inverter_soc_threshold()
                if readback == low and report is not None and report >= sent_at:
                    break
                if attempt < 20:
                    await asyncio.sleep(.5)
            else:
                raise ConfigurationIssue("reserve_readback")
        if self._stopped or self._owner_conflicts():
            raise ConfigurationIssue("reserve_busy")
        self._memory["reserve_write_guard"] = {**pending, "confirmed": True}
        try:
            await self._save()
        except (OSError, HomeAssistantError):
            self._memory["reserve_write_guard"] = pending
            raise ConfigurationIssue("reserve_write") from None

    async def _set_topology_work_mode(self, topology):
        desired = _TOPOLOGY_WORK_MODES[topology]
        entity_id = self._sources.get("work_mode")
        state = self._state("work_mode")
        if self._stopped or self.mode != "shadow" or self._memory["top_balance"] or self._owner_conflicts():
            raise ValueError("Zmiana trybu falownika wymaga obserwacji bez aktywnego TOP BALANCE i konfliktów sterowania.")
        if state is None or state.state in _BAD or state.attributes.get("restored", False):
            raise ValueError("Brak aktualnego odczytu trybu falownika. Sprawdź encję System Work Mode w sekcji Źródła danych.")
        if state.state == desired:
            return
        if not entity_id or not entity_id.startswith("select.") or desired not in state.attributes.get("options", []):
            raise ValueError(f"Przypisana encja trybu falownika nie pozwala wybrać {desired}.")
        sent_at = self._now().timestamp()
        if not await self._attempt(entity_id, "select_option", desired, sent_at, cooldown=10):
            raise ValueError("Home Assistant nie potwierdził przyjęcia polecenia zmiany trybu falownika.")
        for attempt in range(21):
            state = self._state("work_mode")
            if (state is not None and state.state == desired and not state.attributes.get("restored", False)
                    and (_stamp(getattr(state, "last_reported", None) or state.last_updated) or 0) >= sent_at):
                if self._stopped or self._owner_conflicts():
                    raise ValueError("Przerwano zapis układu pomiarowego. Sprawdź bieżący tryb falownika.")
                return
            if attempt < 20:
                await asyncio.sleep(0.5)
        raise ValueError(f"Home Assistant przyjął polecenie, ale encja Deye nie zgłosiła trybu {desired}.")

    def _check_load_revision(self, expected):
        if not isinstance(expected, str) or expected != self.loads_revision:
            raise ValueError("Lista zużyć zmieniła się. Odśwież panel i spróbuj ponownie.")

    def _validate_loads(self, channels):
        if not isinstance(channels, list) or len(channels) > 32:
            raise ValueError("Lista może zawierać najwyżej 32 obwody.")
        previous = self._configured_channels()
        existing = {item["energy_entity"]: item["id"] for item in previous}
        previous_by_id = {item["id"]: item for item in previous}
        normalized, seen, ids, powers = [], set(), set(), set()
        for raw in channels:
            if not isinstance(raw, dict) or set(raw) - {
                    "id", "name", "energy_entity", "power_entity", "included_in_load", "enabled"}:
                raise ValueError("Nieprawidłowe pola obwodu.")
            name, energy = raw.get("name"), raw.get("energy_entity")
            power, included = raw.get("power_entity", ""), raw.get("included_in_load", True)
            if (not isinstance(name, str) or not 1 <= len(name.strip()) <= 80
                    or any(ord(char) < 32 or ord(char) == 127 for char in name)):
                raise ValueError("Podaj nazwę obwodu od 1 do 80 znaków.")
            if not isinstance(energy, str) or not re.fullmatch(r"sensor\.[a-z0-9_]+", energy):
                raise ValueError("Wybierz prawidłowy sensor energii.")
            if energy in seen:
                raise ValueError("Ten licznik energii jest już używany przez inny obwód.")
            if not isinstance(included, bool):
                raise ValueError("Określ, czy obwód jest już zawarty w pomiarze domu.")
            # The installation's LOAD meter includes every appliance. Keep the
            # old field readable, but never treat any channel as extra demand.
            included = True
            if not isinstance(power, str) or (power and not re.fullmatch(r"sensor\.[a-z0-9_]+", power)):
                raise ValueError("Wybierz prawidłowy sensor mocy.")
            if power:
                if power in powers:
                    raise ValueError("Ten sensor mocy jest już używany przez inny obwód.")
                powers.add(power)
            channel_id = raw.get("id") or existing.get(energy) or uuid4().hex
            if (not isinstance(channel_id, str) or not 1 <= len(channel_id) <= 128
                    or not re.fullmatch(r"[a-zA-Z0-9_.-]+", channel_id) or channel_id in ids):
                raise ValueError("Nieprawidłowy lub powtórzony identyfikator obwodu.")
            seen.add(energy)
            ids.add(channel_id)
            old = previous_by_id.get(channel_id, {})
            enabled = raw.get("enabled", old.get("enabled", True))
            if not isinstance(enabled, bool):
                raise ValueError("Stan obserwacji obwodu musi być włączony lub wyłączony.")
            value = {"id": channel_id, "name": name.strip(), "energy_entity": energy,
                     "power_entity": power, "included_in_load": included, "enabled": enabled}
            # An unrelated broken/removed meter must never prevent repairing
            # or deleting another row. Validate metadata only for changed rows.
            source_fields = ("name", "energy_entity", "power_entity", "included_in_load")
            if enabled and any(old.get(key) != value[key] for key in source_fields):
                state = self.hass.states.get(energy)
                if state is None or state.attributes.get("unit_of_measurement") not in ("Wh", "kWh"):
                    raise ValueError("Sensor energii musi istnieć i mieć jednostkę Wh lub kWh.")
                if power:
                    state = self.hass.states.get(power)
                    if state is None or state.attributes.get("unit_of_measurement") not in ("W", "kW"):
                        raise ValueError("Sensor mocy musi istnieć i mieć jednostkę W lub kW.")
            normalized.append(value)
        return normalized

    async def _commit_loads_locked(self, channels):
        """Validate and persist under _lock, before an options reload can run."""
        if self.mode != "shadow":
            raise ValueError("Przełącz EMS w tryb obserwacji przed zmianą zużyć.")
        channels = self._validate_loads(channels)
        await self._cancel_planning()
        old_options, old_due = deepcopy(self._options), self._plan_due
        invalidated = ("plan", "target_cache", "safety_raise", "load_profiles")
        previous = {key: deepcopy(self._memory[key]) for key in invalidated}
        self._planning_revision += 1
        self._options.update(extra_loads=channels, extra_loads_managed=True)
        for key in invalidated:
            self._memory[key] = {}
        self._plan_due = 0
        try:
            await self._save()
        except BaseException:
            self._options = old_options
            self._memory.update(previous)
            self._plan_due = old_due
            raise
        self.hass.config_entries.async_update_entry(self.entry, options=deepcopy(self._options))

    async def async_save_load(self, original_energy_entity, channel, *, expected_revision):
        async with self._lock:
            if self.mode != "shadow":
                raise ValueError("Przełącz EMS w tryb obserwacji przed zmianą zużyć.")
            self._check_load_revision(expected_revision)
            if not isinstance(original_energy_entity, str) or not isinstance(channel, dict):
                raise ValueError("Nieprawidłowe dane obwodu.")
            if set(channel) - {"name", "energy_entity", "power_entity", "included_in_load", "enabled"}:
                raise ValueError("Nieprawidłowe pola obwodu.")
            channels = self._configured_channels()
            value = deepcopy(channel)
            if original_energy_entity:
                index = next((i for i, item in enumerate(channels)
                              if item["energy_entity"] == original_energy_entity), None)
                if index is None:
                    raise ValueError("Ten obwód nie istnieje już na liście. Odśwież panel.")
                value["id"] = channels[index]["id"]
                value.setdefault("enabled", channels[index]["enabled"])
                channels[index] = value
            else:
                value["id"] = uuid4().hex
                channels.append(value)
            await self._commit_loads_locked(channels)
        await self.async_request_refresh()

    async def async_delete_load(self, original_energy_entity, *, expected_revision):
        async with self._lock:
            if self.mode != "shadow":
                raise ValueError("Przełącz EMS w tryb obserwacji przed zmianą zużyć.")
            self._check_load_revision(expected_revision)
            channels = self._configured_channels()
            remaining = [item for item in channels if item["energy_entity"] != original_energy_entity]
            if len(remaining) == len(channels):
                raise ValueError("Ten obwód nie istnieje już na liście. Odśwież panel.")
            await self._commit_loads_locked(remaining)
        await self.async_request_refresh()

    async def async_toggle_load(self, original_energy_entity, enabled, *, expected_revision):
        async with self._lock:
            if self.mode != "shadow":
                raise ValueError("Przełącz EMS w tryb obserwacji przed zmianą zużyć.")
            self._check_load_revision(expected_revision)
            if not isinstance(enabled, bool):
                raise ValueError("Stan obserwacji obwodu musi być włączony lub wyłączony.")
            channels = self._configured_channels()
            index = next((i for i, item in enumerate(channels)
                          if item["energy_entity"] == original_energy_entity), None)
            if index is None:
                raise ValueError("Ten obwód nie istnieje już na liście. Odśwież panel.")
            channels[index]["enabled"] = enabled
            await self._commit_loads_locked(channels)
        await self.async_request_refresh()

    def _post_save_status(self):
        return (get_post_save_status(self.hass, self.entry.entry_id)
                if isinstance(getattr(self.hass, "data", None), dict) else {"status": "idle"})

    async def async_set_mode(self, mode, *, activation_guard=None):
        if mode not in ("shadow", "active"):
            raise ValueError("Choose shadow or active")
        if mode == "shadow":
            self._cvl_stop = True
            self._balance_request = None
        # A manual stop invalidates a queued activation before waiting for its
        # lock or storage write. Cancellation never interrupts the Store itself.
        if mode == "shadow" and activation_guard is None and isinstance(getattr(self.hass, "data", None), dict):
            cancel_post_save(self.hass, self.entry.entry_id, "manual_stop")
        if mode == "active" and activation_guard is None and configuration_editing(self.hass, self.entry.entry_id):
            raise ValueError("Najpierw zakończ otwartą edycję ustawień.")
        def permitted():
            try:
                return activation_guard is None or activation_guard() is True
            except Exception:
                return False
        async with self._lock:
            startup_issue = None
            previous_mode = self.mode
            previous_intent = deepcopy(self._memory["mode_intent"])
            if mode == "shadow":
                self._balance_request = None
            if mode == "shadow" and self._memory["top_balance"]:
                # Stopping the entire EMS is not a return to its charging plan.
                # Preserve this distinction across a multi-tick restoration.
                self._memory["top_balance"].update(enabled=False, return_to_ems=False)
                await cvl.restore(self)
                await self._save()
                now = self._now()
                if await self._top_balance_tick(self._read_inputs(now), now) is not None:
                    raise ValueError("EMS przywraca nastawy TOP BALANCE. Spróbuj ponownie po zakończeniu.")
            if mode == "shadow" and self.mode == "active" and self._summer_record_active():
                now = self._now()
                await self._summer_tick(now, self._read_inputs(now), restore=True)
            if mode == "shadow" and activation_guard is not None and not permitted():
                raise ValueError("activation_cancelled")
            if mode == "active":
                if not permitted():
                    raise ValueError("activation_cancelled")
                # Explicit Start authorizes reconciliation of confirmed writable
                # settings, not bypass of safety checks. A transient measurement
                # gap queues the same write-free startup guard used on reload.
                startup_issue = self._preflight(retake=True, reconcile=activation_guard is None,
                                                wait_for_fresh=activation_guard is None and previous_mode != "active")
                if not permitted():
                    raise ValueError("activation_cancelled")
                # Only a successful explicit takeover may forget a removed
                # controller. Preserve the observed set during ordinary reloads.
                self._memory["observed_owners"] = dict.fromkeys(self._legacy_controllers(), True)
                if startup_issue is None and self.mode != "active" and self._memory["initial_charge_window"] == {}:
                    now = self._now()
                    inputs = self._read_inputs(now)
                    history = self._dispatch_history(now)
                    _, night, afternoon, deadline, _ = self._window(now)
                    if (night or afternoon) and inputs["current_a"] == 0 and history["known"] and (
                            history.get("upper_a") is None or history["upper_a"] == 0):
                        # Explicit activation may grant the one missing v16
                        # permission. Restoring an active mode never does this.
                        self._memory["initial_charge_window"] = {"version": 1,
                            "deadline": deadline.isoformat(), "at": now.timestamp(),
                            "id": uuid4().hex, "spent": False}
            elif (activation_guard is None and self.mode == "active"
                    and self._startup_control_issue is None and not self._owner_conflicts()):
                # Manual stop cleans up while we still own the hardware. An
                # internal handoff preserves TOU and the last current setting
                # until the replacement has validated and calculated its plan.
                # Finish the handoff while this controller still owns the register.
                # TOU switches belong to the user outside tariff synchronization.
                now = self._now()
                limit = self._observation_grid_limit(now)
                if limit is None:
                    self._last_error = "observation_grid_limit_unavailable"
                else:
                    await self._grid_attempt(limit, now.timestamp(), reason="mode_stop", handoff=True)
            if mode == "active":
                self._record_mode_intent("active", "manual_start" if activation_guard is None else "guarded_resume")
            elif activation_guard is None:
                # Commit STOP with the effective shadow state. Existing
                # maintenance restoration must settle before that transition.
                self._record_mode_intent("shadow", "manual_stop")
            elif self.auto_resume_requested:
                self._record_mode_intent("active", "configuration_pause")
            self._memory["mode"] = mode
            try:
                await self._save()
            except BaseException:
                if mode == "active":
                    self._memory["mode"] = "shadow" if activation_guard is not None else previous_mode
                    self._memory["mode_intent"] = previous_intent
                raise
            if activation_guard is not None and not permitted():
                self._memory["mode"] = "shadow"
                self._record_mode_intent("shadow", "activation_cancelled")
                await self._save()
                raise ValueError("activation_cancelled")
            if mode == "active" and self._last_error == "restored_active_preflight_failed":
                # An explicit, validated activation with a successful mode
                # save supersedes only this historical startup diagnostic.
                self._last_error = None
            self._startup_control_issue = startup_issue
            self._manual_start_waiting = startup_issue is not None
            self._clock_repair_candidate = None
        await self.async_request_refresh()

    async def async_record_initial_activation_pending(self, *, activation_guard):
        """Keep first-install intent across an incomplete configuration save."""
        async with self._lock:
            if (self._stopped or self.mode != "shadow" or self.auto_resume_requested
                    or self._memory.get("mode_intent", {}).get("reason") == "manual_stop"
                    or not activation_guard()):
                return
            self._record_mode_intent("active", "initial_configuration")
            await self._save()

    async def async_record_activation_block(self, reason, *, activation_guard, initial_authorized=False):
        """Persist a hard refusal, not a transient startup wait or manual STOP."""
        async with self._lock:
            if (self._stopped or self.mode != "shadow" or not (self.auto_resume_requested or initial_authorized)
                    or not activation_guard()):
                return
            # A previous owner must explicitly be released before another
            # automatic attempt. Other hard configuration refusals may be
            # retried by a subsequent intentional configuration save.
            if reason == "configuration_owner":
                self._record_mode_intent("shadow", "ownership_conflict")
            else:
                self._record_mode_intent("active", "activation_blocked")
            await self._save()

    async def async_prepare_activation(self, *, recalculate=True):
        """Prepare a saved intent using ordinary guards and a dated own plan.

        This method never activates control or writes the inverter. Forecast
        data gaps may use the same explicit conservative plan as manual control;
        invalid configuration, hardware limits and timestamps cannot qualify.
        """
        recalculated = False
        snapshot = deepcopy(self._options)
        source_snapshot = dict(self._sources)
        def verdict(reason, inputs=None):
            issues = [{"source": row["source"], "reason": row["reason"]}
                      for row in (inputs or {}).get("telemetry_details", [])
                      if row.get("valid") is False and row.get("reason")]
            return dict(ready=False, reason=reason, issues=issues, recalculated=recalculated)
        now = self._now()
        setup = self._setup_parameter_issues(now)
        if setup:
            return verdict("configuration_" + setup[0][0])
        inputs = self._read_inputs(now)
        if snapshot != self._options or source_snapshot != self._sources:
            return verdict("activation_conditions_failed")
        try:
            self._preflight(retake=True)
        except ConfigurationIssue as error:
            reason = ("waiting_for_measurements" if error.code in
                      {"configuration_measurements", "configuration_ct_measurements"} else error.code)
            return verdict(reason, inputs)
        except ValueError:
            return verdict("activation_conditions_failed", inputs)
        if self._stopped:
            return verdict("activation_conditions_failed")
        if self._custom_g11(now):
            # G11's valid saved schedule is an operator decision, not a PV
            # forecast. Forecast IO cannot delay a safe UPS activation.
            self._plan_due = 0
            return dict(ready=True, reason=None, issues=[], recalculated=False,
                        plan_source="g11_schedule", plan_reason=None)
        if recalculate:
            # A scheduled background plan might still hold an older snapshot.
            # Join/cancel it before the one deliberate post-save recalculation.
            await self._cancel_planning()
            await self._make_plan(now, inputs)
            recalculated = True
        now = self._now()
        inputs = self._read_inputs(now)
        if snapshot != self._options or source_snapshot != self._sources:
            return verdict("activation_conditions_failed")
        try:
            self._preflight(retake=True)
        except ConfigurationIssue as error:
            reason = ("waiting_for_measurements" if error.code in
                      {"configuration_measurements", "configuration_ct_measurements"} else error.code)
            return verdict(reason, inputs)
        except ValueError:
            return verdict("activation_conditions_failed", inputs)
        plan = self._memory.get("plan", {})
        generated = _stamp(plan.get("generated_at"))
        missing_forecast = {"incomplete_24h_forecast", "incomplete_48h_forecast", "invalid_forecast_row", "stale_or_discontinuous_forecast_axis",
            "invalid_aware_timestamp", "invalid_pv_p10_kw", "invalid_pv_p50_kw", "invalid_load_kw",
            "pv_p10_exceeds_p50", "forecast_capacity_mismatch", "forecast_missing_protected_window",
            "missing_next_night_or_peak_deadline"}
        deterministic = (plan.get("source") == "own_deterministic_planner" and plan.get("quality") == "valid"
                         and plan.get("status") in ("ok", "unreachable"))
        conservative = (plan.get("source") == "own_conservative_fallback" and plan.get("status") == "fallback"
                        and plan.get("quality") == "invalid" and plan.get("reason") in missing_forecast)
        if (self._stopped or generated is None or not 0 <= now.timestamp()-generated <= 300
                or not (deterministic or conservative) or self._plan_task is not None and not self._plan_task.done()):
            return verdict("waiting_for_plan")
        targets = plan.get("targets")
        deadlines = self._deadlines(now)
        key = self._target_key(now)
        if not isinstance(targets, dict) or key not in targets:
            return verdict("waiting_for_plan")
        floor = self._effective_min_soc()
        for target_key, record in targets.items():
            value = _number(record.get("soc_percent")) if isinstance(record, dict) else None
            if (value is None or not floor <= value <= self._options["grid_max_soc_percent"]
                    or target_key not in deadlines or _stamp(record.get("deadline")) != deadlines[target_key]
                    or record.get("source") not in ("own_deterministic_planner", "own_conservative_fallback")
                    or not self._pv_metadata_matches(record)
                    or self._real_tariff() and not self._tariff_metadata_matches(record, now)):
                return verdict("waiting_for_plan")
        return dict(ready=True, reason=None, issues=[], recalculated=recalculated,
                    plan_source=plan["source"], plan_reason=plan.get("reason"))

    async def async_recalculate(self):
        self._plan_due = 0
        await self.async_request_refresh()

    @property
    def top_balance_modules(self):
        return list(self._memory["top_balance_modules"].get("entities", []))

    async def async_edit_top_balance_module(self, original=None, entity=None):
        async with self._lock:
            previous = self._memory["top_balance_modules"]
            entities = self.top_balance_modules
            if original is not None and original not in entities:
                raise ValueError("Nie ma już tej encji na liście modułów. Odśwież panel.")
            if entity is not None:
                entity = entity.strip()
                if not re.fullmatch(r"sensor\.[a-z0-9_]+", entity):
                    raise ValueError("Wpisz identyfikator encji pomiaru prądu z domeny sensor.")
                if entity == original:
                    return
                if entity in entities:
                    raise ValueError("Ta encja jest już na liście modułów.")
            if original is not None:
                index = entities.index(original)
                entities[index:index + 1] = [] if entity is None else [entity]
            elif entity is not None and len(entities) < 32:
                entities.append(entity)
            else:
                raise ValueError("Lista mieści do 32 encji prądu modułów.")
            # Session capture already copied the list. Editing sources applies
            # to future sessions and cannot change an active completion check.
            self._memory["top_balance_modules"] = {"entities": entities}
            try:
                await self._save()
            except Exception as err:
                self._memory["top_balance_modules"] = previous
                raise ValueError("Nie udało się zapisać listy encji modułów.") from err

    @property
    def cvl_status(self):
        return cvl.display(self)

    async def async_configure_cvl(self, raw):
        async with self._lock:
            if (self.mode != "shadow" or self._balance_request or self._memory["top_balance"]
                    or self._memory["cvl_journal"] or self._stopped):
                raise ValueError("Zakończ sesję i przywracanie CVL. Ustaw obserwację.")
            previous = self._memory["cvl_config"]
            self._memory["cvl_config"] = cvl.configuration(self, raw)
            try:
                await self._save()
            except BaseException:
                self._memory["cvl_config"] = previous
                raise
            self._cvl_message = ""

    @property
    def top_balance_request(self):
        request = self._balance_request
        if not request:
            return None
        return {key: request[key] for key in ("target", "max_voltage_v", "end_current_a", "waiting_for", "issues")}

    def _balance_start_checks(self, request, inputs, now):
        """Validate the target against the current slot on every retry."""
        target = request["target"]
        slot = self._window(now)[4]
        soc_key = f"tou_soc_{slot}"
        actuator, gc = self._state(soc_key), self._state(f"tou_gc_{slot}")
        maximum = _number(actuator.attributes.get("max")) if actuator is not None else None
        if (target < self._effective_min_soc() or maximum is not None and target > maximum
                or inputs["soc_valid"] and inputs["soc"] >= target):
            raise ValueError("Cel SoC musi przekraczać aktualny SoC i mieścić się w zakresie falownika.")
        waiting = []
        if self._startup_control_issue:
            waiting.append("zakończenie kontroli startowej EMS")
        if not inputs["soc_valid"]:
            waiting.append("aktualny SoC baterii")
        if not inputs["telemetry_valid"]:
            waiting.append("poprawne pomiary")
        # An actual BMS veto or voltage ceiling requires the existing
        # protective handover (including an immediate stop of ongoing charge).
        if not inputs["bms_valid"]:
            waiting.append("potwierdzenie pomiarów BMS")
        if not self._clocks_ok(now):
            waiting.append("potwierdzenie godzin TOU")
        if not self._hardware_modes_ok():
            waiting.append("potwierdzenie trybu pracy falownika")
        if not self._tariff_control_ok(now):
            waiting.append("potwierdzenie ustawień taryfy")
        if maximum is None or self._measurement(soc_key, now, unit="%", low=0, high=100) is None:
            waiting.append(f"odczyt nastawy SoC w slocie {slot}")
        if gc is None or gc.state not in ("on", "off") or gc.attributes.get("restored", False):
            waiting.append(f"odczyt Grid Charge w slocie {slot}")
        for i, entity in enumerate(request.get("module_current_entities", ()), 1):
            if self._top_balance_module_currents([entity], now, starting=True) is None:
                waiting.append(f"odczyt prądu modułu {i} w A")
        request["issues"] = inputs["telemetry_issues"] if not inputs["telemetry_valid"] or not inputs["soc_valid"] else []
        request["waiting_for"] = waiting
        return slot

    async def _try_balance_start(self):
        """Run under the coordinator lock. A cancelled request cannot be replayed."""
        request = self._balance_request
        if not request:
            return
        if self._stopped or self.mode != "active" or self._owner_conflicts() or self._memory["top_balance"]:
            self._balance_request = None
            return
        now = self._now()
        inputs = self._read_inputs(now)
        try:
            slot = self._balance_start_checks(request, inputs, now)
        except ValueError:
            # A later reading or slot change may make a previously valid goal
            # impossible. Never wait for the battery to discharge and restart.
            self._balance_request = None
            return
        # Restore the independently owned summer limit before taking a TOU
        # slot, even if that slot still needs confirmation. Never restore
        # from an incomplete measurement snapshot or start in the same tick.
        if (self._summer_record_active() and inputs["telemetry_valid"] and inputs["soc_valid"]
                and not self._startup_control_issue):
            request["waiting_for"].append("potwierdzenie przywrócenia limitu ładowania Deye")
            await self._summer_tick(now, inputs, restore=True)
            return
        if request["waiting_for"]:
            return
        limits = {k: v for k, v in request.items() if k not in ("target", "waiting_for", "issues")}
        previous_result = self._memory["top_balance_result"]
        if not await self._top_balance_capture(slot, request["target"], limits,
                                              continue_charge=self._top_balance_tariff_charge(inputs, now)):
            request["waiting_for"] = [f"potwierdzenie nastaw slotu {slot}"]
            return
        if self._balance_request is not request:
            # STOP or cancellation arrived during Store I/O. No register was
            # touched, so discard the snapshot without a restoration command.
            self._memory["top_balance"] = {}
            self._memory["top_balance_result"] = previous_result
            await self._save()
            return
        self._balance_request = None

    async def async_set_top_balance(self, enabled, target=None, max_voltage_v=None, end_current_a=None,
                                    module_current_entities=None, *, use_saved_modules=False, defer_start=False):
        if enabled is False:
            self._cvl_stop = True
            if self._balance_request:
                self._balance_request = None
                if self._memory["top_balance"]:
                    # The snapshot is already being persisted. Acknowledge
                    # cancellation only after its rollback has finished.
                    async with self._lock:
                        pass
                return
            async with self._lock:
                session = self._memory["top_balance"]
                if session.get("enabled") is True:
                    session.update(enabled=False, return_to_ems=True,
                                   ended_at=self._now().isoformat(timespec="seconds"))
                    try:
                        await self._save()
                    except BaseException:
                        session["enabled"] = True
                        session.pop("return_to_ems", None)
                        session.pop("ended_at", None)
                        raise
                    await cvl.restore(self)
        elif enabled is True:
            if (self._stopped or self.mode != "active" or self._owner_conflicts()
                    or self._memory["top_balance"] or self._balance_request or self._memory["cvl_journal"]):
                raise ValueError("TOP BALANCE wymaga aktywnego EMS bez konfliktów.")
            target = _number(target)
            if target is None or not 1 <= target <= 100 or target != int(target):
                raise ValueError("Wpisz całkowity docelowy SoC od 1 do 100%.")
            limits = self._top_balance_limits(max_voltage_v, end_current_a)
            if limits is None:
                raise ValueError("Wpisz maksymalne napięcie w zakresie modelu baterii i dodatni prąd końcowy.")
            if use_saved_modules:
                module_current_entities = self.top_balance_modules
            if module_current_entities is not None:
                if (not 1 <= len(module_current_entities) <= 32
                        or len(set(module_current_entities)) != len(module_current_entities)
                        or any(not re.fullmatch(r"sensor\.[a-z0-9_]+", e) for e in module_current_entities)):
                    raise ValueError("Podaj po jednej unikalnej encji prądu dla każdego modułu baterii.")
                for entity in module_current_entities:
                    state = self.hass.states.get(entity)
                    if state is not None and (state.attributes.get("unit_of_measurement") not in (None, "A")
                            or state.attributes.get("restored", False) and state.state not in _BAD):
                        raise ValueError("Brak prawidłowego odczytu prądu w amperach dla modułu baterii.")
                limits["module_current_entities"] = list(module_current_entities)
            now = self._now()
            request = dict(target=int(target), **limits)
            self._balance_start_checks(request, self._read_inputs(now), now)
            self._cvl_stop = False
            self._cvl_message = ""
            self._balance_request = request
            # A panel acknowledgement must not await storage, a debounced
            # refresh, the coordinator lock or a service call to the inverter.
            if defer_start:
                if not request["waiting_for"]:
                    self.hass.async_create_task(self.async_request_refresh())
                return
            if request["waiting_for"] and not self._summer_record_active():
                return
            async with self._lock:
                if self._balance_request is request:
                    await self._try_balance_start()
                    if self._memory["top_balance"]:
                        now = self._now()
                        await self._top_balance_tick(self._read_inputs(now), now)
        else:
            raise ValueError("Brak polecenia TOP BALANCE.")
        await self.async_request_refresh()

    def _top_balance_limits(self, max_voltage_v, end_current_a):
        voltage, current = _number(max_voltage_v), _number(end_current_a)
        if voltage is None or current is None or not 0 < current:
            return None
        hardware = self._hardware()
        if not hardware.get("battery_min_v", 40) <= voltage <= hardware.get("battery_max_v", 65):
            return None
        return {"max_voltage_v": voltage, "end_current_a": current}

    def _top_balance_voltage(self, inputs, now):
        # Use the exact fresh reading for protection, independently of display precision.
        if inputs["voltage"] is None:
            return None
        return self._measurement("voltage", now, unit="V", age=BATTERY_VOLTAGE_MAX_AGE_SECONDS, low=0, exact=True)

    def _top_balance_module_currents(self, entities, now, *, starting=False):
        # BMS vendors use different current signs. For completion compare
        # magnitudes, and separately require measured charging of the bank to arm.
        # Startup only validates the reported entity and unit. Arming and
        # taper still require fresh readings, including upon a live handover.
        max_age = None if starting else 30
        values = [self._measurement("module_current", now, unit="A", age=max_age,
                                    exact=True, entity_id=entity) for entity in entities]
        if not values or None in values:
            return None
        return [abs(value) for value in values]

    def _top_balance_tariff_charge(self, inputs, now):
        """Only adopt an actual charge already authorized by the normal EMS."""
        target, emergency, _ = self._target(now)
        grid = self._grid_input(inputs, now, target, emergency)
        slot = self._window(now)[4]
        setting = self._measurement(f"tou_soc_{slot}", now, unit="%", low=0, high=100)
        return (grid["grid_charge_active"] and self._tariff_control_ok(now)
                and setting is not None and inputs["soc"] < setting
                and calculate_grid_charge(grid)["next_a"] > 0
                and self._top_balance_continuation_safe(inputs, grid, now))

    def _top_balance_continuation_safe(self, inputs, grid, now):
        # A stale positive register must never override a pending lower command.
        current = inputs["current_a"]
        cap = calculate_grid_charge_cap(grid)
        return (current is not None and current > 0 and grid["grid_charge_active"]
                and grid["cheap_window"] and self._tariff_control_ok(now)
                and inputs["battery_power"] is not None and inputs["battery_power"] < 0
                and inputs["grid_port_power"] is not None and inputs["grid_port_power"] > 0
                and grid["current_intent_known"] and grid["pending_current_a"] in (None, 0)
                and (grid["current_intent_virgin"] or grid["last_possible_current_a"] == current)
                and cap["telemetry_ok"] and cap["grid_within_limits"] and cap["cap_a"] > 0)

    async def _top_balance_capture(self, slot, target, limits, *, continue_charge=False):
        now = self._now()
        soc_key, gc_key = f"tou_soc_{slot}", f"tou_gc_{slot}"
        setting = self._measurement(soc_key, now, unit="%", low=0, high=100)
        actuator, gc = self._state(soc_key), self._state(gc_key)
        maximum = _number(actuator.attributes.get("max")) if actuator is not None else None
        if (setting is None or maximum is None or target > maximum or target < self._effective_min_soc()
                or gc is None or gc.state not in ("on", "off") or gc.attributes.get("restored", False)):
            return False
        # Persist the original slot and actuator identities before writing either register.
        old = self._memory["top_balance"]
        self._memory["top_balance"] = dict(enabled=True, target=target, slot=slot, soc=setting, gc=gc.state,
            current_entity=self._sources["grid_current_number"], soc_entity=self._sources[soc_key],
            gc_entity=self._sources[gc_key], **limits)
        if not old and self._memory["cvl_config"].get("write"):
            self._memory["top_balance"]["cvl_start"] = True
        if continue_charge:
            self._memory["top_balance"]["continue_charge"] = True
        previous_result = self._memory["top_balance_result"]
        self._memory["top_balance_result"] = {}
        try:
            await self._save()
        except BaseException:
            self._memory["top_balance_result"] = previous_result
            self._memory["top_balance"] = old
            raise
        return True

    def _top_balance_record_valid(self, session):
        slot = session.get("slot")
        return (type(slot) is int and 1 <= slot <= 6 and session.get("gc") in ("on", "off")
                and type(session.get("soc")) in (int, float) and 0 <= session["soc"] <= 100
                and type(session.get("target")) is int and 1 <= session["target"] <= 100
                and session.get("current_entity") == self._sources["grid_current_number"]
                and session.get("soc_entity") == self._sources[f"tou_soc_{slot}"]
                and session.get("gc_entity") == self._sources[f"tou_gc_{slot}"])

    def _top_balance_restore_gc(self, session, now):
        slot = session["slot"]
        program = self._tou_program(now)
        if self._real_tariff() and program.get("valid") is True:
            row = next((row for row in program["rows"] if row["slot"] == slot), None)
            if row is not None:
                return "on" if row["grid_charge_allowed"] else "off"
        return session["gc"]

    def _top_balance_return_plan(self, session, inputs, now):
        """Return to the live normal target with no artificial zero pulse."""
        if (session.get("enabled") is not False or session.get("return_to_ems") is not True
                or session.get("settings_hold") is True or session["slot"] != self._window(now)[4]
                or self.mode != "active" or self._startup_control_issue
                or not inputs["soc_valid"] or not self._hardware_modes_ok() or not self._clocks_ok(now)
                or not self._tariff_control_ok(now) or not self._slot_charge_eligible(now, session["slot"])):
            return None
        limits = self._top_balance_limits(session.get("max_voltage_v"), session.get("end_current_a"))
        voltage = self._top_balance_voltage(inputs, now)
        if limits is None or voltage is None or voltage >= limits["max_voltage_v"]:
            return None
        program = self._tou_program(now)
        if self._real_tariff() and (self._tou_defaults_pending(program, now)
                or self._tou_switch_mismatches(program, include_unknown=False)):
            return None

        target, emergency, _ = self._target(now)
        soc = self._measurement("soc", now, unit="%", low=0, high=100, exact=True)
        setting = self._charge_slot_soc(target, now, emergency)
        key = f"tou_soc_{session['slot']}"
        actuator = self._state(key)
        maximum = _number(actuator.attributes.get("max")) if actuator is not None else None
        if (soc is None or not soc < min(setting, target) or maximum is None
                or not self._effective_min_soc() <= setting <= min(maximum, self._options["grid_max_soc_percent"])
                or self._measurement(key, now, unit="%", low=0, high=100) is None):
            return None
        grid = self._grid_input(inputs, now, target, emergency)
        # Re-evaluate the ordinary plan/latch from live readings; this is only
        # a proposal. Regular EMS will journal policy and all later writes.
        grid["current_policy"] = update_policy(grid, self._memory["current_policy"])
        decision = calculate_grid_charge(grid)
        cap = decision["cap_a"]
        current = inputs["current_a"]
        if (not grid["cheap_window"] or not grid["grid_charge_active"]
                or not decision["telemetry_ok"] or not decision["grid_within_limits"]
                or decision["need_a"] <= 0 or decision["next_a"] <= 0 or cap <= 0
                or current is None or current <= 0
                or inputs["battery_power"] is None or inputs["battery_power"] >= 0
                or inputs["grid_port_power"] is None or inputs["grid_port_power"] <= 0):
            return None
        continuing = self._top_balance_continuation_safe(inputs, grid, now)
        # A just-reduced positive register can be visible before a fresh
        # timestamp confirms it. Hold without any further writes until ACK.
        waiting = (not continuing and current <= cap and grid["current_intent_known"]
                   and grid["last_possible_current_a"] == current and (grid["pending_current_a"] or 0) > 0)
        if not continuing and not waiting:
            return None
        return {"soc": setting, "cap_a": cap, "waiting": waiting}

    def _top_balance_zero(self, inputs, grid):
        return (inputs["current_a"] == 0 and grid["current_intent_known"]
                and grid["pending_current_a"] in (0, None))

    def _top_balance_reports_after(self, at, now, sources):
        for entity in sources:
            state = self.hass.states.get(entity)
            reported = _stamp(getattr(state, "last_reported", None) or getattr(state, "last_updated", None))
            if reported is None or not at < reported <= now.timestamp():
                return False
        return True

    def _top_balance_allows(self, session, inputs, now, entity, action, value):
        # Revalidate at dispatch because SoC, slot and headroom can change after planning.
        current_entity = self._sources["grid_current_number"]
        if entity == current_entity and action == "set_value" and value == 0:
            return True
        if action == "turn_off" and entity == session.get("gc_entity"):
            return True
        if not self._top_balance_record_valid(session):
            return False
        if (session.get("enabled") and self._memory["cvl_journal"] and not cvl.ready(self)
                and (action == "turn_on" or entity == current_entity and value > 0)):
            return False
        if session.get("settings_hold") is True:
            # Maintenance owns zero and the six charging switches. It must not
            # recreate a positive TOP BALANCE command while settings settle.
            return ((action == "turn_off" and self._reconciliation_authorized(now)
                     and entity in {self._sources[f"tou_gc_{i}"] for i in range(1, 7)})
                    or (action == "set_value" and self._tou_clock_write_allowed(inputs, now, entity, value)))
        if action in ("turn_on", "turn_off") and entity != session.get("gc_entity"):
            return self._inactive_tariff_switch_allowed(inputs, now, session, entity, action)
        slot, goal = session["slot"], session["target"]
        limits = self._top_balance_limits(session.get("max_voltage_v"), session.get("end_current_a"))
        restoring = session.get("enabled") is not True or limits is None or self._window(now)[4] != slot
        grid = self._grid_input(inputs, now, goal, True)
        zero = self._top_balance_zero(inputs, grid)
        if restoring:
            if zero:
                return ((entity == session["soc_entity"] and action == "set_value" and value == session["soc"])
                        or (entity == session["gc_entity"] and action == "turn_on" and self._top_balance_restore_gc(session, now) == "on"))
            plan = self._top_balance_return_plan(session, inputs, now)
            if plan is None or plan["waiting"]:
                return False
            # Recalculate permission after the durable attempt was saved;
            # only change the active SoC setting or reduce the current.
            current = inputs["current_a"]
            attempt = self._current_grid_attempt
            return ((entity == session["soc_entity"] and action == "set_value"
                     and value == plan["soc"] and current <= plan["cap_a"])
                    or (entity == current_entity and action == "set_value"
                        and attempt is not None and not attempt["ordinary"]
                        and 0 < value <= plan["cap_a"] and value < current))
        # Re-read voltage at dispatch so an increase already planned cannot cross the ceiling.
        voltage = self._top_balance_voltage(inputs, now)
        if voltage is None or voltage >= limits["max_voltage_v"]:
            return False
        cap = calculate_grid_charge_cap(grid)
        if not (inputs["soc_valid"] and cap["telemetry_ok"]
                and cap["grid_within_limits"] and self._hardware_modes_ok() and self._clocks_ok(now)):
            return False
        if entity == session["soc_entity"] and action == "set_value":
            state = self._state(f"tou_soc_{slot}")
            maximum = _number(state.attributes.get("max")) if state is not None else None
            continuing = (session.get("continue_charge") is True
                          and self._top_balance_continuation_safe(inputs, grid, now)
                          and inputs["current_a"] <= cap["cap_a"])
            return (zero or continuing) and value == goal and maximum is not None and goal <= maximum
        if self._measurement(f"tou_soc_{slot}", now, unit="%", low=0, high=100) != goal:
            # During a live handover the existing setting may first need a
            # protective reduction. Never increase until the new SoC is read back.
            attempt = self._current_grid_attempt
            return (session.get("continue_charge") is True
                    and self._top_balance_continuation_safe(inputs, grid, now)
                    and entity == current_entity and action == "set_value"
                    and attempt is not None and not attempt["ordinary"]
                    and 0 < value <= cap["cap_a"] and value < inputs["current_a"])
        if entity == session["gc_entity"] and action == "turn_on":
            return zero
        gc = self._state(f"tou_gc_{slot}")
        attempt = self._current_grid_attempt
        current = inputs["current_a"]
        return (entity == current_entity and action == "set_value" and current is not None
                and 0 < value <= cap["cap_a"] and gc is not None and gc.state == "on"
                and not gc.attributes.get("restored", False) and attempt is not None
                and (not attempt["ordinary"] and value < current
                     or attempt["ordinary"] and current < value
                     and (self._measurement("soc", now, unit="%", low=0, high=100, exact=True) < goal
                          or value <= self._top_balance_resume_limit(session, inputs, now))
                     and self._top_balance_dispatch_ready(inputs, now, own_attempt=attempt)
                     and value <= calculate_grid_charge_increase_cap(grid)["increase_cap_a"]))

    def _top_balance_resume_limit(self, session, inputs, now):
        # At exactly the target, a protective pause may restore only the
        # previously authorized ceiling, never start a new higher request.
        previous = _number(session.get("resume_current_a"))
        actual_soc = self._measurement("soc", now, unit="%", low=0, high=100, exact=True)
        return (previous if session.get("grid_taper_blocked") is True
                and previous is not None and 0 < previous <= 1000
                and inputs["current_a"] == 0 and actual_soc == session["target"] else 0)

    async def _top_balance_hold_taper(self, session, current):
        # Invalidate the evidence BEFORE issuing a protective zero or switch
        # off. Even a failed/uncertain write cannot authorize completion.
        previous = dict(session)
        if "charge_confirmed_at" in session and current is not None and current > 0:
            session["resume_current_a"] = current
        session["grid_taper_blocked"] = True
        session.pop("charge_request", None)
        session.pop("charge_confirmed_at", None)
        session.pop("continue_charge", None)
        if session != previous:
            try:
                await self._save()
            except Exception:
                # Keep the in-memory hold; the actuator attempt journals its
                # state before dispatch as well. Never roll back to armed.
                self._last_error = "top_balance_hold_store_failed"

    async def _top_balance_tick(self, inputs, now):
        session = self._memory["top_balance"]
        if session.get("cvl_start") or self._memory["cvl_journal"]:
            await cvl.manage(self)
            now = self._now()
            inputs = self._read_inputs(now)
        if not self._top_balance_record_valid(session):
            self._last_error = "top_balance_restore_invalid"
            return {"runtime_reason": "top_balance_restoring", "top_balance_phase": "restore_error"}
        if session.get("settings_hold") is True:
            return {"runtime_reason": "top_balance_active", "top_balance_phase": "waiting_for_settings", "next_a": 0}
        slot, goal = session["slot"], session["target"]
        active_slot = self._window(now)[4]
        # Require the actual reported SoC to reach the goal; rounding 99.96%
        # for calculations or display must not finish a 100% session.
        reached = inputs["soc_valid"] and self._measurement(
            "soc", now, unit="%", low=0, high=100, exact=True) >= goal
        limits = self._top_balance_limits(session.get("max_voltage_v"), session.get("end_current_a"))
        voltage = self._top_balance_voltage(inputs, now)
        below_ceiling = limits is not None and voltage is not None and voltage < limits["max_voltage_v"]
        battery_w = inputs["battery_power"]
        grid = self._grid_input(inputs, now, goal, True)
        cap = calculate_grid_charge_cap(grid)
        grid_limited = cap["telemetry_ok"] and (
            not cap["grid_within_limits"] or (cap["cap_a"] == 0 and cap["reason"] in (
                "load_headroom", "inverter_grid_load_headroom", "inverter_grid_headroom", "grid_headroom")))
        grid_taper_blocked = session.get("grid_taper_blocked") is True
        current = inputs["current_a"]
        request = session.get("charge_request", {})
        start_requested_at = _number(request.get("at")) if isinstance(request, dict) else None
        matching_start = (start_requested_at is not None and start_requested_at <= now.timestamp()
                          and current is not None and current > 0 and current == request.get("a"))
        confirmed_at = _number(session.get("charge_confirmed_at"))
        confirmed = confirmed_at is not None and 0 <= confirmed_at <= now.timestamp()
        threshold_w = (voltage * limits["end_current_a"]
                       if limits is not None and voltage is not None and inputs["telemetry_valid"] else None)
        module_entities = session.get("module_current_entities")
        power_sources = [self._sources["battery_power"], *(module_entities or ())]
        charging_now = threshold_w is not None and battery_w is not None and battery_w < 0
        armed_now = threshold_w is not None and battery_w is not None and -battery_w >= threshold_w
        tapered_now = threshold_w is not None and battery_w is not None and 0 <= -battery_w < threshold_w
        if module_entities is not None and limits is not None:
            limits["module_current_entities"] = module_entities
            module_currents = self._top_balance_module_currents(module_entities, now)
            # Missing reports block success. Accept either BMS current sign.
            charging_now = charging_now and module_currents is not None and max(module_currents) > 0
            armed_now = (threshold_w is not None and battery_w is not None and battery_w < 0
                         and module_currents is not None and max(module_currents) >= limits["end_current_a"])
            tapered_now = (threshold_w is not None and battery_w is not None and battery_w <= 0
                           and module_currents is not None and max(module_currents) < limits["end_current_a"])
        safe_target_readback = (self._measurement(f"tou_soc_{slot}", now, unit="%", low=0, high=100) == goal
                                and grid["grid_charge_active"])
        safe = (cvl.ready(self) and inputs["soc_valid"] and cap["telemetry_ok"]
                and cap["grid_within_limits"] and self._hardware_modes_ok() and self._clocks_ok(now))
        positive = (current is not None and current > 0 and safe_target_readback
                    and grid["current_intent_known"] and grid["pending_current_a"] in (None, 0)
                    and (grid["current_intent_virgin"] or grid["last_possible_current_a"] == current))
        # A genuine taper at the ceiling can complete before any protective
        # action, but a missing voltage or a charge interrupted by EMS cannot.
        tapered = (confirmed and slot == active_slot and safe and limits is not None
                   and voltage is not None and cap["cap_a"] > 0 and positive
                   and tapered_now and not grid_taper_blocked
                   and self._top_balance_reports_after(confirmed_at, now, power_sources))
        if session.get("enabled") is True:
            interrupted = (not safe or voltage is None or cap["cap_a"] <= 0
                           or not below_ceiling and not tapered
                           or confirmed and (not safe_target_readback or current is None or current <= 0
                                             or grid["last_possible_current_a"] == 0
                                             and not grid["current_intent_virgin"]))
            if interrupted:
                await self._top_balance_hold_taper(session, current)
                grid_taper_blocked = True
                confirmed = tapered = False
            elif grid_taper_blocked and confirmed:
                # Older persisted GRID holds used to keep the confirmation.
                # Require a completely new confirmation after upgrading.
                await self._top_balance_hold_taper(session, current)
                confirmed = False
                matching_start = False
            # A new command (or uninterrupted start adoption) and subsequent
            # reports must establish physical charging. After a hold at least
            # one module must genuinely charge at/above the taper threshold.
            start_confirmed = (not interrupted and not confirmed and slot == active_slot
                               and charging_now and matching_start and positive and below_ceiling
                               and (not grid_taper_blocked or armed_now and current <= cap["cap_a"])
                               and (session.get("continue_charge") is not True
                                    or self._top_balance_continuation_safe(inputs, grid, now)
                                    and current <= cap["cap_a"])
                               and self._top_balance_reports_after(start_requested_at, now,
                                   [self._sources["grid_current_number"], *power_sources]))
            if start_confirmed:
                previous = dict(session)
                session["grid_taper_blocked"] = False
                session["charge_confirmed_at"] = now.timestamp()
                session.pop("continue_charge", None)
                session.pop("resume_current_a", None)
                try:
                    await self._save()
                except Exception:
                    session.clear()
                    session.update(previous)
                    self._last_error = "top_balance_hold_store_failed"
                grid_taper_blocked = session.get("grid_taper_blocked") is True
        confirmed = confirmed or session.get("charge_confirmed_at") == now.timestamp()
        # Legacy sessions have no operator-approved ceiling. Restore their
        # original settings before allowing a new, voltage-limited session.
        if session.get("enabled") is True and (limits is None or tapered):
            # Record the decision before restoration, which can span several ticks
            # or a restart. Older records without a time retain an unknown time.
            session.update(enabled=False, ended_at=now.isoformat(timespec="seconds"))
            if limits is not None:
                session.update(completed=True, return_to_ems=True)
            try:
                await self._save()
            except BaseException:
                session["enabled"] = True
                session.pop("completed", None)
                session.pop("return_to_ems", None)
                session.pop("ended_at", None)
                raise
            await cvl.restore(self)
            safe = safe and not self._memory["cvl_journal"]
        restoring = session.get("enabled") is not True or slot != active_slot
        zero = self._top_balance_zero(inputs, grid)
        control = {**cap, "next_a": 0, "runtime_reason": "top_balance_restoring" if restoring else "top_balance_active"}
        # Report the step reached by this check. A prepared session can still
        # be waiting for readback before it is safe to send positive current.
        control["top_balance_phase"] = ("restoring" if restoring else
                                        "waiting_for_grid_headroom" if grid_limited else "waiting_for_safety")
        if not restoring and not below_ceiling:
            gc = self._state(f"tou_gc_{slot}")
            stopped = zero and gc is not None and gc.state == "off" and not gc.attributes.get("restored", False)
            control["top_balance_phase"] = "voltage_limit" if stopped else "voltage_stopping"
            if voltage is None:
                control["top_balance_phase"] = "waiting_for_safety"
            stop_reason = "top_balance_voltage_unavailable" if voltage is None else "top_balance_voltage"
            if not zero:
                await self._grid_attempt(0, now.timestamp(), force=True, reason=stop_reason, top_balance=True)
            if not stopped:
                await self._gc(slot, False, reason=stop_reason)
            return control
        return_plan = self._top_balance_return_plan(session, inputs, now) if restoring and safe else None
        if return_plan is not None:
            control["next_a"] = current
            if return_plan["waiting"]:
                control["top_balance_phase"] = "waiting_for_readback"
                return control
            if current > return_plan["cap_a"]:
                upper = return_plan["cap_a"]
                reduction = upper // QUANTUM_A * QUANTUM_A if upper >= QUANTUM_A else upper
                control.update(top_balance_phase="reducing_current", next_a=reduction)
                await self._grid_attempt(reduction, now.timestamp(), force=True, reason=cap["reason"], top_balance=True)
                return control
        if restoring or not safe:
            if restoring:
                stop_reason = ("top_balance_slot_transition" if slot != active_slot and session.get("enabled") is True
                               else "top_balance_completed" if session.get("completed") is True
                               else "top_balance_invalid_limits" if limits is None else "top_balance_manual_stop")
            elif grid_limited:
                stop_reason = cap["reason"]
            else:
                stop_reason = "telemetry_invalid" if not cap["telemetry_ok"] or not inputs["soc_valid"] else "top_balance_safety"
            if not zero and return_plan is None:
                await self._grid_attempt(0, now.timestamp(), force=True, reason=stop_reason, top_balance=True)
                if not safe and not restoring:
                    await self._gc(slot, False, reason=stop_reason)
                return control
            if not restoring:
                return control
        key = f"tou_soc_{slot}"
        # An authorized, already charging slot can keep its current while
        # changing only the SoC target. Cold starts and unsafe restoration retain zero.
        continuing = (not restoring and session.get("continue_charge") is True
                      and self._top_balance_continuation_safe(inputs, grid, now))
        if (not restoring and session.get("continue_charge") is True and not continuing
                and current is not None and 0 < current <= cap["cap_a"]
                and grid["grid_charge_active"] and grid["cheap_window"] and self._tariff_control_ok(now)
                and grid["current_intent_known"] and grid["last_possible_current_a"] == current and (grid["pending_current_a"] or 0) > 0):
            # The positive protective reduction is already visible, but its
            # report may precede the dispatch timestamp. Await its fresh ACK
            # rather than pulse zero or write any additional register.
            control.update(top_balance_phase="waiting_for_readback", next_a=current)
            return control
        if continuing and current > cap["cap_a"]:
            # Protect the installation before writing the new target.
            upper = cap["cap_a"]
            reduction = upper // QUANTUM_A * QUANTUM_A if upper >= QUANTUM_A else upper
            control.update(top_balance_phase="reducing_current", next_a=reduction)
            await self._grid_attempt(reduction, now.timestamp(), force=True, reason=cap["reason"], top_balance=True)
            return control
        wanted = (return_plan["soc"] if return_plan is not None else session["soc"]) if restoring else goal
        if self._measurement(key, now, unit="%", low=0, high=100) != wanted:
            if not restoring:
                control["top_balance_phase"] = "setting_target" if zero or continuing else "waiting_for_zero"
                if continuing:
                    control["next_a"] = current
            if not restoring and not zero and not continuing:
                await self._grid_attempt(0, now.timestamp(), force=True, reason="top_balance_prepare", top_balance=True)
            else:
                await self._attempt(session["soc_entity"], "set_value", wanted, now.timestamp(), cooldown=10)
            return control
        gc = self._state(f"tou_gc_{slot}")
        wanted_gc = self._top_balance_restore_gc(session, now) if restoring and return_plan is None else "on"
        if gc is None or gc.state != wanted_gc or gc.attributes.get("restored", False):
            if not restoring:
                control["top_balance_phase"] = "enabling_charge" if zero else "waiting_for_zero"
            if zero:
                await self._gc(slot, wanted_gc == "on", reason=stop_reason if restoring else "top_balance_prepare")
            else:
                await self._grid_attempt(0, now.timestamp(), force=True, reason="top_balance_prepare", top_balance=True)
            return control
        if restoring:
            # At a slot boundary, capture the next slot only after restoring the previous one.
            if session.get("enabled") is True:
                # The next slot may lack fresh readback right after a restart
                # or transition. Retain the intent and retry after zero current.
                if not await self._top_balance_capture(active_slot, goal, limits):
                    control["top_balance_phase"] = "waiting_for_slot"
                return control
            previous_result = self._memory["top_balance_result"]
            self._memory["top_balance_result"] = {
                "completed": session.get("completed") is True, "ended_at": session.get("ended_at"),
            }
            self._memory["top_balance"] = {}
            try:
                await self._save()
            except BaseException:
                self._memory["top_balance_result"] = previous_result
                self._memory["top_balance"] = session
                raise
            return None
        if not confirmed and current > 0 and not matching_start:
            if continuing:
                # The new SoC and enabled switch are now read back. Adopt the
                # positive current, but require NEW current/power/module reports
                # before arming completion; no artificial zero pulse is needed.
                previous = session.copy()
                session["charge_request"] = {"at": now.timestamp(), "a": current}
                try:
                    await self._save()
                except BaseException:
                    session.clear()
                    session.update(previous)
                    raise
                control.update(top_balance_phase="waiting_for_charge_measurement", next_a=current)
                return control
            # Unknown or inactive charging retains the cold-start handshake.
            control["top_balance_phase"] = "waiting_for_zero"
            await self._grid_attempt(0, now.timestamp(), force=True, reason="top_balance_prepare", top_balance=True)
            return control
        upper = calculate_grid_charge_increase_cap(grid)["increase_cap_a"]
        wanted = upper // QUANTUM_A * QUANTUM_A if upper >= QUANTUM_A else upper
        if reached:
            # At the SoC target maintain or reduce the current ceiling while
            # the battery tapers. Only a bounded post-hold restoration may
            # re-enable a previous ceiling at the exact target.
            wanted = min(wanted, max(current, self._top_balance_resume_limit(session, inputs, now)))
        control["next_a"] = wanted
        control["top_balance_phase"] = ("waiting_for_grid_headroom" if grid_limited else
                                        "waiting_for_taper" if reached and confirmed and not grid_taper_blocked else
                                        "waiting_for_charge_measurement" if current > 0 and not confirmed else
                                        "charging_allowed" if current > 0 else "waiting_for_headroom")
        if current > cap["cap_a"] or (grid["pending_current_a"] or 0) > cap["cap_a"]:
            ceiling = self._current_intent_ceiling(inputs, self._dispatch_history(now))
            reduction = min(wanted, ceiling) if wanted < current and grid["pending_current_a"] in (None, 0) else 0
            control["top_balance_phase"] = "reducing_current"
            await self._grid_attempt(reduction, now.timestamp(), force=True, reason=cap["reason"], top_balance=True)
        elif wanted > current and (confirmed or current == 0) and grid["pending_current_a"] in (None, 0):
            accepted = await self._grid_attempt(wanted, now.timestamp(), reason="top_balance_increase", top_balance=True)
            if current == 0:
                control["top_balance_phase"] = "current_requested" if accepted else "waiting_for_dispatch"
        elif current == 0 and (grid["pending_current_a"] or 0) > 0:
            control["top_balance_phase"] = "waiting_for_readback"
        return control

    async def _top_balance_with_reconciliation(self, inputs, now):
        session = self._memory["top_balance"]
        if not self._top_balance_record_valid(session):
            return await self._top_balance_tick(inputs, now)
        program = self._tou_program(now)
        hold = {"runtime_reason": "top_balance_active", "top_balance_phase": "waiting_for_settings", "next_a": 0}
        owned_slots = (session["slot"], self._window(now)[4])
        read_modes = self._hardware_modes_ok()
        detect_switches = read_modes and self._clocks_ok(now) and not session.get("settings_hold")
        if self._watch_tou_settings(program, now, detect=read_modes, detect_switches=detect_switches,
                                    owned_slots=owned_slots):
            await self._save()
        if await self._reconcile_hardware(now):
            return hold

        now = self._now()
        inputs = self._read_inputs(now)
        modes_ok, clocks_ok = self._hardware_modes_ok(), self._clocks_ok(now)
        if (not modes_ok or not clocks_ok) and self._reconciliation_authorized(now):
            await self._hold_balance_for_settings()
            if modes_ok and inputs["telemetry_valid"]:
                await self._sync_tou_clock_settings(self._tou_program(now), now, hold)
                return hold
        if session.get("settings_hold") is True:
            if not (modes_ok and clocks_ok and self._reconciliation_ready(now)):
                if self._reconciliation_authorized(now):
                    await self._disable_gc(reason="hardware_mode_mismatch", confirmed_only=True)
                    await self._grid_attempt(0, now.timestamp(), force=True, reason="hardware_mode_mismatch")
                return hold
            session.pop("settings_hold")
            try:
                await self._save()
            except BaseException:
                session["settings_hold"] = True
                raise

        # A session owns only its current slot (and the old slot until restored).
        # The tariff continues to own the remaining switches.
        for mismatch in self._tou_switch_mismatches(self._tou_program(now), include_unknown=False):
            slot, expected = mismatch["slot"], mismatch["expected"]
            key = f"tou_gc_{slot}"
            action = "turn_on" if expected else "turn_off"
            now = self._now()
            inputs = self._read_inputs(now)
            if self._inactive_tariff_switch_allowed(inputs, now, session, self._sources[key], action):
                await self._gc(slot, expected, reason="tariff_program_transition")
                if self._watch_setting(key, "on" if expected else "off", self._now(), detect=False):
                    await self._save()
        now = self._now()
        return await self._top_balance_tick(self._read_inputs(now), now)

    async def _save(self):
        async with self._store_lock:
            # Snapshot only after acquiring the lock. A queued forecast save
            # must include every newer quota reservation and hardware ledger.
            events = self._memory["runtime_error_history"]["events"]
            last_event = events[-1] if events else None
            mode_events = self._memory["mode_history"]["events"]
            last_mode_event = mode_events[-1] if mode_events else None
            last_stop = self._latest_charge_stop()
            writing = asyncio.create_task(self._store.async_save(self._redact(self._memory)))
            try:
                await asyncio.shield(writing)
            except asyncio.CancelledError:
                # Do not release the writer lock while the actual disk write
                # is still running; a newer ledger must be written after it.
                await writing
                raise
            # Zdarzenie dopisane podczas zapisu musi trafić do kolejnego zapisu Store.
            if ((events[-1] if events else None) is last_event
                    and (mode_events[-1] if mode_events else None) is last_mode_event):
                self._runtime_history_dirty = False
            if self._latest_charge_stop() is last_stop:
                self._charge_stop_dirty = False
            self._last_save_ts = self._now().timestamp()

    async def _cancel_planning(self):
        task = self._plan_task
        if task is not None and task is not asyncio.current_task() and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        self._plan_task = None

    def _start_planning(self, now, inputs):
        if self._stopped or self._plan_task is not None and not self._plan_task.done():
            return
        self._plan_due = now.timestamp()+300
        coroutine = self._background_plan(now, deepcopy(inputs))
        if hasattr(self.hass, "async_create_background_task"):
            self._plan_task = self.hass.async_create_background_task(coroutine, "Deye EMS forecast and plan")
        elif hasattr(self.hass, "async_create_task"):
            self._plan_task = self.hass.async_create_task(coroutine, "Deye EMS forecast and plan")
        else:  # Offline framework stub.
            self._plan_task = asyncio.create_task(coroutine, name="Deye EMS forecast and plan")

    async def _background_plan(self, now, inputs):
        try:
            await self._make_plan(now, inputs)
            await self._refresh_soc_history(now)
            try:
                await self._refresh_adaptation(now)
            except Exception:
                # Retain the last confirmed schedule on a Recorder outage.
                # This optional analysis cannot mark the normal plan failed.
                _LOGGER.debug("Nie udało się odczytać danych sezonowych PV.")
        except asyncio.CancelledError:
            raise
        except Exception as error:
            self._last_error = f"background_plan_failed:{type(error).__name__}"
            self._plan_due = self._now().timestamp()+60

    def _state(self, key):
        entity_id = self._sources.get(key)
        return self.hass.states.get(entity_id) if entity_id else None

    def _measurement(self, key, now, *, unit=None, age=None, low=None, high=None, exact=False, entity_id=None):
        # HA owns the source connection. Validate the report time published on
        # its state using the same freshness limits as other measurements.
        state = self.hass.states.get(entity_id) if entity_id is not None else self._state(key)
        if state is None or state.attributes.get("restored", False):
            return None
        value = _number(state.state)
        report = _stamp(getattr(state, "last_reported", None) or state.last_updated)
        if value is None or report is None or report > now.timestamp():
            return None
        if unit is not None and state.attributes.get("unit_of_measurement") != unit:
            return None
        if age is not None and not 0 <= now.timestamp() - report <= age:
            return None
        if low is not None and value < low or high is not None and value > high:
            return None
        # Check validity before rounding. Keep exact actuator readbacks,
        # inhibit flags and reserve limits for their safety comparisons.
        if exact or key in ("grid_current_number", "bms_blocking_charge", "battery_low_soc") or key.startswith("tou_soc_"):
            return value
        if key in ("bms_charge_current", "max_charge_current_number"):
            # Never grant more current by rounding a hardware ceiling up.
            return math.floor(Decimal(str(value)) * 100) / 100
        return round(value, 2 if unit in ('V', 'A') else 1)

    def _grid_charge_setting_limits(self, now, *, deye_live):
        """Read the independent Deye limit; never use the controlled setpoint.

        Number settings can be latched for hours. Their availability, units and
        report timestamp are checked, while native GRID and LOAD powers from
        the same inverter must establish current communication independently.
        Broad HA number ranges are only API limits, not hardware authority.
        """
        deye = self._measurement("max_charge_current_number", now, unit="A", low=0, high=1000)
        distinct = (self._sources.get("max_charge_current_number")
                    and self._sources.get("max_charge_current_number") != self._sources.get("grid_current_number"))
        # Respect the independent Deye setting without an artificial percentage reserve.
        deye_cap = math.floor(deye) if deye is not None and distinct and deye_live else None
        actuator = self._state("grid_current_number")
        actuator_cap = None
        if deye_cap is not None and actuator is not None:
            if "max" not in actuator.attributes:
                actuator_cap = deye_cap
            else:
                maximum = _number(actuator.attributes["max"])
                if maximum is not None and maximum >= 0:
                    actuator_cap = min(deye_cap, math.floor(maximum))
        return {"deye_max_charge_current_a": deye,
                "deye_grid_charge_limit_a": deye_cap,
                "grid_charge_actuator_max_a": actuator_cap,
                "grid_charge_limit_valid": deye_cap is not None and actuator_cap is not None}

    def _measurement_issue(self, key, now, *, unit=None, age=None, low=None, high=None):
        """Controlled diagnostic codes for the existing measurement validator."""
        state = self._state(key)
        if state is None:
            return "missing"
        if state.attributes.get("restored", False):
            return "restored"
        value = _number(state.state)
        report = _stamp(getattr(state, "last_reported", None) or state.last_updated)
        if value is None or report is None:
            return "invalid"
        if report > now.timestamp():
            return "future"
        if unit is not None and state.attributes.get("unit_of_measurement") != unit:
            return "wrong_unit"
        if age is not None and now.timestamp()-report > age:
            return "stale"
        if low is not None and value < low or high is not None and value > high:
            return "invalid"
        return None

    def _battery_flag(self, key, now):
        """Read a latched native fault flag, anchored by fresh battery voltage."""
        state = self._state(key)
        if state is None:
            return None, "missing"
        if state.attributes.get("restored", False):
            return None, "restored"
        report = _stamp(getattr(state, "last_reported", None) or getattr(state, "last_updated", None))
        native_text = (self._options["battery_source_profile"] == "deye"
                       and self._options.get("inverter_phases", 3) == 1
                       and str(self._sources.get(key, "")).startswith("sensor."))
        if native_text:
            # The 1P Deye device status registers decode zero as literal OK.
            # No other text grants permission. Active descriptions/Error block;
            # missing/unknown/N/A and malformed timestamp/unit stay invalid.
            value = state.state
            if (report is None or report > now.timestamp() or not isinstance(value, str)
                    or value.lower() in _BAD or value == "N/A"
                    or state.attributes.get("unit_of_measurement") not in (None, "")):
                return None, "future" if report is not None and report > now.timestamp() else "invalid"
            return value != "OK", None
        if report is None or state.state not in ("on", "off"):
            return None, "invalid"
        if report > now.timestamp():
            return None, "future"
        return state.state == "on", None

    def _same_esphome_meter(self, key, witnesses):
        """Require distinct entities from the same ESPHome device and entry."""
        ids = [self._sources.get(source) for source in (key, *witnesses)]
        if not all(ids) or len(set(ids)) != len(ids):
            return False
        try:
            from homeassistant.helpers import entity_registry as er
            registry = er.async_get(self.hass)
            entries = [registry.async_get(entity_id) for entity_id in ids]
            first = entries[0]
            return (first is not None and first.device_id and first.config_entry_id
                    and all(entry is not None and entry.platform == "esphome"
                            and entry.device_id == first.device_id
                            and entry.config_entry_id == first.config_entry_id for entry in entries))
        except (AttributeError, ImportError, KeyError, TypeError, ValueError):
            return False

    def _confirmed_older_reading(self, key, now, witnesses, *, unit, low, high):
        # A matching device can keep reporting while a single register freezes.
        # Bound this inference and keep the original timestamp for diagnostics.
        if not self._same_esphome_meter(key, witnesses):
            return None
        return self._measurement(key, now, unit=unit, age=600, low=low, high=high)

    def _read_inputs(self, now):
        try:
            hardware = self._hardware()
            hardware_valid = hardware.get("control_supported") is True
        except (ValueError, TypeError):
            hardware, hardware_valid = {}, False
        voltage_low = hardware.get("battery_min_v", 40)
        voltage_high = hardware.get("battery_max_v", 65)
        voltage = self._measurement("voltage", now, unit="V", age=BATTERY_VOLTAGE_MAX_AGE_SECONDS, low=voltage_low, high=voltage_high)
        soc = self._measurement("soc", now, unit="%", low=0, high=100)
        soc_state = self._state("soc")
        soc_at = _stamp(getattr(soc_state, "last_reported", None) or
                        getattr(soc_state, "last_updated", None))
        powers = {key: self._measurement(key, now, unit="W", age=30,
                                        low=-60000 if key.startswith("grid") else -200,
                                        high=60000)
                  for key in self._native_power_keys()}
        if self._options.get("inverter_phases", 3) == 1:
            phase = self._options.get("inverter_phase", "L1")
            for i in (1, 2, 3):
                for kind in ("grid", "load"):
                    # Aggregate readings are the physical single-phase port.
                    # Zero on the other inverter phases is structural, not a
                    # fabricated reading of the other utility CT phases.
                    powers[f"{kind}_l{i}_power"] = powers[f"{kind}_power"] if phase == f"L{i}" else 0
        inferred = set()
        grid_sum_confirmed = ()
        battery = self._measurement("battery_power", now, unit="W", age=30, low=-60000, high=60000)
        if voltage is None and self._options["battery_source_profile"] == "deye" and (
                battery is not None and powers["grid_power"] is not None):
            witnesses = ("grid_power", "battery_power")
            if self._same_esphome_meter("voltage", witnesses):
                reports = [_stamp(getattr(self._state(key), "last_reported", None) or
                                  getattr(self._state(key), "last_updated", None))
                           for key in witnesses]
                # HA deduplicates identical ESPHome values. Keep the last
                # valid voltage while fresh native power reports corroborate it.
                # Preserve the source timestamp and recheck on every cycle.
                if (None not in reports and
                        max(reports) - min(reports) <= POWER_TIME_SKEW_SECONDS):
                    voltage = self._measurement(
                        "voltage", now, unit="V", low=voltage_low, high=voltage_high)
                    if voltage is not None:
                        inferred.add("voltage")
        if self._options.get("inverter_phases", 3) == 3 and powers["load_power"] is not None:
            phases = ("load_l1_power", "load_l2_power", "load_l3_power")
            missing = [key for key in phases if powers[key] is None]
            if len(missing) == 1:
                key = missing[0]
                other = tuple(phase for phase in phases if phase != key)
                older = self._confirmed_older_reading(key, now, ("load_power", *other),
                                                     unit="W", low=-200, high=60000)
                if older is None and self._same_esphome_meter(key, ("load_power", *other)):
                    # A disconnected LOAD phase can report the same zero for days.
                    # Accept that zero only while fresh, time-aligned readings
                    # independently account for the total LOAD.
                    zero = self._measurement(key, now, unit="W", low=0, high=0)
                    reports = [_stamp(getattr(self._state(source), "last_reported", None) or
                                      getattr(self._state(source), "last_updated", None))
                               for source in ("load_power", *other)]
                    if zero == 0 and None not in reports and max(reports) - min(reports) <= POWER_TIME_SKEW_SECONDS:
                        older = zero
                if older is not None and abs(powers["load_power"] - older - sum(powers[p] for p in other)) <= 50:
                    powers[key] = older
                    inferred.add(key)
        if (self._options["topology"] != "load_with_external_ct"
                and self._options.get("inverter_phases", 3) == 3
                and powers["grid_power"] is not None):
            phases = ("grid_l1_power", "grid_l2_power", "grid_l3_power")
            missing = tuple(key for key in phases if powers[key] is None)
            if len(missing) in (1, 2):
                fresh = tuple(key for key in phases if key not in missing)
                witnesses = ("grid_power", *fresh)
                if len(missing) == 1:
                    witnesses = (*witnesses, "battery_power")
                reports = [_stamp(getattr(self._state(source), "last_reported", None) or
                                  getattr(self._state(source), "last_updated", None))
                           for source in witnesses]
                if all(at is not None and 0 <= now.timestamp() - at <= 30 for at in reports) and (
                        max(reports) - min(reports) <= POWER_TIME_SKEW_SECONDS):
                    older = {key: self._confirmed_older_reading(
                        key, now, (*witnesses, *(phase for phase in missing if phase != key)),
                        unit="W", low=-60000, high=60000) for key in missing}
                    if (None not in older.values()
                            and abs(powers["grid_power"] - sum(older.values()) - sum(powers[p] for p in fresh)) <= 50):
                        # One unknown is constrained by the phase balance. For
                        # two unknowns the same equation only confirms the sum.
                        if len(missing) == 1 and battery is not None:
                            powers.update(older)
                            inferred.update(older)
                        elif len(missing) == 2:
                            grid_sum_confirmed = missing
        # A retained voltage may also support an unchanged SoC, provided all
        # four reports belong to this inverter. Keep the old SoC age visible.
        soc_anchored = voltage is not None and (
            "voltage" not in inferred or
            self._same_esphome_meter("soc", ("voltage", "grid_power", "battery_power")))
        soc_valid = soc is not None and soc_at is not None and (
            0 <= now.timestamp() - soc_at <= 1200 or soc_anchored)
        if soc_valid and "voltage" in inferred and now.timestamp() - soc_at > 1200:
            inferred.add("soc")
        charge = self._measurement("bms_charge_current", now, unit="A", low=0, high=1000)
        # ESPHome can publish this latched flag only on change. Its available,
        # non-restored setting is anchored by the same BMS's live voltage.
        block = self._measurement("bms_blocking_charge", now, low=0, high=1000)
        # Explicit legacy numeric blocking always retains its original meaning.
        # Native Deye CCL is register 212, distinct from maximum CCL register218.
        native_battery = (self._options["battery_source_profile"] == "deye"
                          and not self._sources.get("bms_blocking_charge"))
        native_flags = {key: self._battery_flag(key, now)
                        for key in ("battery_alarm", "battery_fault")} if native_battery else {}
        limits = self._grid_charge_setting_limits(now, deye_live=all(v is not None for v in powers.values()))
        native_ccl_missing = native_battery and (not self._sources.get("bms_charge_current")
                                                  or self._state("bms_charge_current") is None)
        battery_limit_source = ("deye_setting" if native_ccl_missing else
                                "deye_bms" if native_battery else "external_bms")
        if native_battery:
            native_limit = (limits["deye_max_charge_current_a"] if limits["grid_charge_limit_valid"] else None) if native_ccl_missing else charge
            bms_valid = voltage is not None and native_limit is not None and all(
                issue is None for _, issue in native_flags.values())
            cap = native_limit if bms_valid and not any(flag for flag, _ in native_flags.values()) else 0
        else:
            bms_valid = voltage is not None and None not in (charge, block)
            cap = charge if bms_valid and block == 0 else 0
        current = self._measurement("grid_current_number", now, unit="A", low=0, high=1000)
        raw_load = powers["load_power"]
        limits["grid_charge_limit_valid"] = limits["grid_charge_limit_valid"] and current is not None
        inputs = {**powers, "soc": soc, "soc_valid": bool(soc_valid), "voltage": voltage,
                "current_a": current, "bms_cap_a": cap, "bms_valid": bms_valid,
                "battery_limit_source": battery_limit_source,
                **limits,
                "battery_power": battery,
                "outside_load_w": 0, "outside_power_valid": True, "raw_load_power": raw_load,
                "total_load_with_outside_w": raw_load,
                "telemetry_valid": voltage is not None and current is not None and
                bms_valid and hardware_valid and limits["grid_charge_limit_valid"] and all(v is not None for v in powers.values())}
        inputs["hardware_valid"] = hardware_valid
        inputs["inverter_phases"] = self._options.get("inverter_phases", 3)
        inputs["connection_phases"] = self._options.get("connection_phases", 3)
        inputs["inverter_phase"] = self._options.get("inverter_phase", "L1")
        inputs["topology"] = self._options["topology"]
        mode_state = self._state("work_mode")
        inputs["inverter_work_mode"] = (mode_state.state if mode_state is not None
            and not mode_state.attributes.get("restored", False) and mode_state.state not in _BAD else None)
        inputs["grid_port_power"] = powers["grid_power"]
        # Preserve port measurements. In Zero Export To CT the backup output
        # is derived separately from Deye total demand and branch demand.
        for i in (1, 2, 3):
            inputs[f"grid_port_l{i}_power"] = powers[f"grid_l{i}_power"]
            inputs[f"raw_load_l{i}_power"] = powers[f"load_l{i}_power"]
        ct_fault = None
        ct_phase_warning = None
        inputs["topology_error"] = None
        inputs["load_and_grid_output_w"] = None
        if self._options["topology"] == "load_with_external_ct":
            keys = (("ct_grid_power",) if self._options.get("connection_phases", 3) == 1 else
                    ("ct_grid_power", "ct_grid_l1_power", "ct_grid_l2_power", "ct_grid_l3_power"))
            ct = {key: self._measurement(key, now, unit="W", age=30, low=-60000, high=60000)
                  for key in keys}
            if self._options.get("connection_phases", 3) == 1:
                ct.update(ct_grid_l1_power=ct["ct_grid_power"], ct_grid_l2_power=0, ct_grid_l3_power=0)
            try:
                meter_keys = (*keys, *self._native_grid_keys())
                ids = [self._sources.get(key) for key in meter_keys]
                if any(not entity for entity in ids) or len(set(ids)) != len(ids):
                    raise CTBalanceError("ct_and_grid_port_require_distinct_meters",
                                         sources=[key for key, entity in zip(meter_keys, ids)
                                                  if not entity or ids.count(entity) > 1])
                reports = [_stamp(getattr(self._state(key), "last_reported", None) or
                                  getattr(self._state(key), "last_updated", None)) for key in meter_keys]
                if None in reports:
                    raise CTBalanceError("ct_report_time_missing",
                                         sources=[key for key, report in zip(meter_keys, reports) if report is None])
                skew = max(reports) - min(reports)
                if skew > POWER_TIME_SKEW_SECONDS:
                    raise CTBalanceError("ct_and_grid_port_not_synchronised", seconds=skew,
                                         limit_seconds=POWER_TIME_SKEW_SECONDS,
                                         sources=[meter_keys[reports.index(min(reports))],
                                                  meter_keys[reports.index(max(reports))]])
                aggregate_ct = inputs["inverter_phases"] == inputs["connection_phases"] == 3
                phase_report_gap = None
                if aggregate_ct:
                    # Each meter group must itself be a tight, fresh batch.
                    # Only disjoint batches justify treating cross-meter phase
                    # differences as asynchronous; coherent-time direction
                    # faults and skew beyond the normal 20 s gate stay fatal.
                    ct_reports, port_reports = reports[:len(keys)], reports[len(keys):]
                    if (all(0 <= now.timestamp() - at <= 30 for at in reports)
                            and max(ct_reports) - min(ct_reports) <= 1
                            and max(port_reports) - min(port_reports) <= 1):
                        phase_report_gap = max(min(ct_reports) - max(port_reports),
                                               min(port_reports) - max(ct_reports), 0)
                load_phases = [powers[f"load_l{i}_power"] for i in (1, 2, 3)]
                if inputs["inverter_phases"] == 1 and inputs["connection_phases"] == 3:
                    # A single-phase inverter reports consumption on its own
                    # phase. Only the utility CT sees the other two phases.
                    own_phase = int(inputs["inverter_phase"][1])
                    additional = 0
                    for i in (1, 2, 3):
                        if i != own_phase:
                            load_phases[i-1] = max(ct[f"ct_grid_l{i}_power"], 0)
                            additional += load_phases[i-1]
                    raw_load += additional
                balance = ct_load_balance(raw_load, load_phases,
                    powers["grid_power"], [powers[f"grid_l{i}_power"] for i in (1, 2, 3)],
                    ct["ct_grid_power"], [ct[f"ct_grid_l{i}_power"] for i in (1, 2, 3)],
                    aggregate=aggregate_ct, phase_report_gap_seconds=phase_report_gap)
                ct_phase_warning = balance["phase_warning"]
                inputs.update(outside_load_w=balance["outside_load_w"],
                    load_power=balance["total_load_w"], total_load_with_outside_w=balance["total_load_w"],
                    grid_power=balance["grid_w"], raw_load_power=balance["backup_load_w"],
                    load_and_grid_output_w=balance["load_and_grid_output_w"])
                for i in (1, 2, 3):
                    inputs[f"raw_load_l{i}_power"] = balance["backup_load_phases_w"][i-1]
                    inputs[f"load_l{i}_power"] = balance["total_load_phases_w"][i-1]
                    inputs[f"grid_l{i}_power"] = balance["grid_phases_w"][i-1]
            except (ValueError, TypeError) as error:
                # Keep the same fail-closed decision and attach evidence to the retained fault.
                if isinstance(error, CTBalanceError):
                    ct_fault = {"code": error.reason, **error.details}
                inputs.update(telemetry_valid=False, outside_power_valid=False,
                              outside_load_w=None, load_power=None, grid_power=None, raw_load_power=None,
                              total_load_with_outside_w=None, topology_error="invalid_ct_grid_balance")
        inputs["grid_charge_balanced"] = self._grid_charge_balanced(inputs, now)
        bound = self._soc_lower_bound()
        inputs.update(min_soc_lower_bound=bound, effective_min_soc_percent=self._effective_min_soc())
        inputs["reconciliation_telemetry_valid"] = inputs["telemetry_valid"] and bound is not None
        if bound is None or self._effective_min_soc() > self._options["grid_max_soc_percent"]:
            inputs["telemetry_valid"] = False
            inputs["grid_charge_balanced"] = None
        # A solar/local charging credit must compare the same physical instant.
        # Use the inverter GRID port, never utility CT (which includes bypass
        # loads). _measurement already validates availability, units and age.
        charge_keys = ("battery_power", *self._native_grid_keys())
        reports = [_stamp(getattr(self._state(key), "last_reported", None) or
                          getattr(self._state(key), "last_updated", None)) for key in charge_keys if key not in inferred]
        charge_ids = [self._sources.get(key) for key in charge_keys]
        inputs["charge_power_valid"] = (battery is not None and all(v is not None for v in powers.values())
            and all(charge_ids) and len(set(charge_ids)) == len(charge_ids)
            and all(at is not None and 0 <= now.timestamp() - at <= 30 for at in reports)
            and max(reports) - min(reports) <= POWER_TIME_SKEW_SECONDS)
        if not inputs["charge_power_valid"]:
            inputs["telemetry_valid"] = False
            inputs["reconciliation_telemetry_valid"] = False
            inputs["grid_charge_balanced"] = None
        # Diagnostics only: retain the validators and controller gates above.
        issues = []
        checks = {key: dict(unit="W", age=30, low=-60000 if key.startswith("grid") else -200, high=60000)
                  for key in self._native_power_keys()}
        checks.update(battery_power=dict(unit="W", age=30, low=-60000, high=60000),
                      voltage=dict(unit="V", age=BATTERY_VOLTAGE_MAX_AGE_SECONDS, low=voltage_low, high=voltage_high))
        if not native_ccl_missing:
            checks["bms_charge_current"] = dict(unit="A", low=0, high=1000)
        checks.update(grid_current_number=dict(unit="A", low=0, high=1000),
                      max_charge_current_number=dict(unit="A", low=0, high=1000),
                      battery_low_soc=dict(unit="%", low=0, high=90),
                      soc=dict(unit="%", age=None if soc_anchored else 1200, low=0, high=100))
        if not native_battery:
            checks["bms_blocking_charge"] = dict(low=0, high=1000)
        if self._options["topology"] == "load_with_external_ct":
            checks.update({key: dict(unit="W", age=30, low=-60000, high=60000) for key in keys})
        for key, validation in checks.items():
            issue = self._measurement_issue(key, now, **validation)
            if issue and key not in inferred:
                issues.append(dict(source=key, reason=issue))
        for key, (_, issue) in native_flags.items():
            if issue:
                issues.append(dict(source=key, reason=issue))
        if self._sources.get("max_charge_current_number") == self._sources.get("grid_current_number"):
            issues.append(dict(source="max_charge_current_number", reason="alias"))
        actuator = self._state("grid_current_number")
        if actuator is not None and "max" in actuator.attributes:
            maximum = _number(actuator.attributes["max"])
            if maximum is None or maximum < 0:
                issues.append(dict(source="grid_current_number", reason="invalid"))
        if not all(charge_ids) or len(set(charge_ids)) != len(charge_ids):
            issues.append(dict(source="charge_power", reason="alias"))
        # A missing or stale source already explains the failed comparison.
        # Report skew separately only when every input is individually valid.
        elif (not any(issue["source"] in charge_keys for issue in issues)
              and all(at is not None for at in reports)
              and max(reports)-min(reports) > POWER_TIME_SKEW_SECONDS):
            issues.append(dict(source="charge_power", reason="time_skew"))
        if inputs["topology_error"]:
            issues.append(dict(source="ct_balance", reason="invalid", ct_detail=ct_fault))
        elif ct_phase_warning:
            # Inform the operator that the cross-meter phase comparison was
            # skipped. Individual fresh readings and both sums stay valid.
            issues.append(dict(source="ct_balance", reason="time_skew", ct_detail=ct_phase_warning))
        if bound is None or self._effective_min_soc() > self._options["grid_max_soc_percent"]:
            issues.append(dict(source="reserve", reason="invalid"))
        if not hardware_valid:
            issues.append(dict(source="inverter_model", reason="invalid_or_unsupported"))
        inputs["telemetry_issues"] = issues
        diagnostic_checks = {**checks, **{key: {} for key in native_flags}}
        inputs["telemetry_details"], inputs["telemetry_hints"] = describe_telemetry(
            self.hass, self._sources, diagnostic_checks, issues, now,
            groups={"charge_power": charge_keys}, inferred=inferred)
        for row in inputs["telemetry_details"]:
            if row["source"] in grid_sum_confirmed:
                row["grid_sum_confirmed"] = True
        # Record whether a gap occurred before the first usable control snapshot.
        if inputs.get("telemetry_valid") is True:
            self._seen_valid_telemetry = True
        # Preserve the first detection time through repeated checks. Readings
        # may change during the same incident without making it a new fault.
        signature = tuple((i["source"], i["reason"], (i.get("ct_detail") or {}).get("code"),
                           (i.get("ct_detail") or {}).get("phase"), (i.get("ct_detail") or {}).get("meter"))
                          for i in issues)
        if issues and signature != getattr(self, "_active_telemetry_fault", None):
            kind = "runtime" if getattr(self, "_seen_valid_telemetry", False) else "startup"
            self._last_telemetry_fault = {
                "at": now.isoformat(),
                "kind": kind,
                "blocks_control": not all(inputs.get(key) is True for key in
                                          ("telemetry_valid", "soc_valid", "bms_valid")),
                "issues": deepcopy(issues),
                "details": [deepcopy(row) for row in inputs["telemetry_details"] if not row.get("valid")],
            }
        self._active_telemetry_fault = signature
        inputs["last_telemetry_fault"] = deepcopy(getattr(self, "_last_telemetry_fault", None))
        return inputs

    def _grid_charge_balanced(self, inputs, now):
        if self._options.get("inverter_phases", 3) == 1:
            return False
        flag, mode = self._state("asymmetric_phase_feeding"), self._state("work_mode")
        if (flag is None or flag.state not in ("on", "off") or flag.attributes.get("restored", False)
                or mode is None or mode.state in _BAD or mode.attributes.get("restored", False)):
            return None
        report = _stamp(getattr(flag, "last_reported", None) or getattr(flag, "last_updated", None))
        if report is None or report > now.timestamp():
            return None
        if flag.state == "off":
            return False
        expected_mode = _TOPOLOGY_WORK_MODES[self._options["topology"]]
        if mode.state != expected_mode:
            return False
        # This latched setting describes the distribution of charging import.
        # In Zero Export To CT, signed GRID flows before charging may instead describe
        # power exported to loads between the inverter and the utility meter.
        return True if inputs["telemetry_valid"] else None

    def _configured_channels(self):
        """Keep disabled rows editable. Only the receiver list defines channels."""
        channels, seen = [], set()
        for raw in self._options.get("extra_loads", []):
            if not isinstance(raw, dict):
                continue
            entity = raw.get("energy_entity")
            if not isinstance(entity, str) or not entity or entity in seen:
                continue
            seen.add(entity)
            channels.append({"id": raw.get("id") or entity,
                "name": str(raw.get("name") or entity), "energy_entity": entity,
                "power_entity": raw.get("power_entity", ""), "included_in_load": True,
                "enabled": raw.get("enabled", True) is True})
        return channels

    def _channels(self):
        """Only enabled meters are observed or separately modelled."""
        return [channel for channel in self._configured_channels() if channel["enabled"]]

    def _legacy_controllers(self):
        """Recognize the legacy EMS naming families locally, without site IDs."""
        # Limit the lookup to HA's automation index. Capacity, tariff and
        # season identify an installation, so they are read only at runtime.
        return {entity for entity in self.hass.states.async_entity_ids("automation")
                if _LEGACY_CONTROLLER.fullmatch(entity)}

    def _owner_conflicts(self, *, ignore_missing=False):
        # A previously confirmed controller can disappear before this scan.
        # Its absence still blocks writes until explicit preflight succeeds.
        owners = self._legacy_controllers()
        if not ignore_missing:
            owners.update(self._memory["observed_owners"])
        return [entity for entity in sorted(owners)
                if (state := self.hass.states.get(entity)) is None or state.state != "off"]

    def _update_solar_sell_notice(self):
        # Missing, unavailable and restored readings must not clear an observed
        # warning. Keep it across reloads until the mapped switch confirms ON.
        solar_sell = self._state("solar_sell")
        if (solar_sell is None or solar_sell.state not in ("on", "off")
                or solar_sell.attributes.get("restored", False)):
            return False
        previous = self._memory["solar_sell_notice"].get("off") is True
        off = solar_sell.state == "off"
        if off == previous:
            return False
        self._memory["solar_sell_notice"] = {"off": off}
        return True

    def _hardware_modes_ok(self):
        return not self._hardware_mode_issues()

    def _expected_hardware_settings(self):
        expected = {"work_mode": _TOPOLOGY_WORK_MODES[self._options["topology"]],
                    "energy_priority": "Load First", "tou_enabled": "on"}
        # A legacy entry without an explicit reserve still follows the physical
        # limit. A saved setup value authorizes restoring Battery Low SOC.
        if "min_soc_percent" in self.entry.options or "min_soc_percent" in self.entry.data:
            expected["battery_low_soc"] = self._options["min_soc_percent"]
        return expected

    def _setting_observation(self, key, now):
        state = self._state(key)
        if state is None or state.state in _BAD or state.attributes.get("restored", False):
            return None, None
        stamp = _stamp(getattr(state, "last_reported", None) or getattr(state, "last_updated", None))
        if stamp is None or stamp > now.timestamp():
            return None, None
        observed = self._inverter_soc_threshold() if key == "battery_low_soc" else state.state
        if key == "tou_enabled" or key.startswith("tou_gc_"):
            observed = observed if observed in ("on", "off") else None
        if key.startswith("tou_time_") and (not isinstance(state.state, str)
                or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d:00", state.state)):
            observed = None
        return observed, stamp

    def _setting_is_writable(self, key, wanted, now):
        entity = self._sources.get(key, "")
        actual, _ = self._setting_observation(key, now)
        if actual is None or actual == wanted or sum(e == entity for e in self._sources.values()) != 1:
            return False
        if key == "battery_low_soc":
            return (wanted in self.reserve_write_choices()
                    and self._options["min_soc_percent"]
                    <= self._options["grid_max_soc_percent"])
        if key == "tou_enabled":
            return entity.startswith("switch.") and actual == "off"
        choices = self._state(key).attributes.get("options")
        return entity.startswith("select.") and isinstance(choices, (list, tuple)) and wanted in choices

    def _watch_setting(self, key, wanted, now, *, detect=True):
        actual, report = self._setting_observation(key, now)
        records = self._memory["hardware_reconciliation"]
        row = records.get(key, {})
        obsolete = bool(row and (row["wanted"] != wanted or row["entity"] != self._sources.get(key)))
        if obsolete:
            del records[key]
            row = {}
        if actual is None:
            return obsolete

        startup = key in self._startup_unchecked_settings
        # A read-only pass during a TOU transition can see temporary flags.
        # Keep the startup check open until detection is allowed or the desired
        # value is observed, so such flags cannot become a lasting warning.
        if detect or actual == wanted:
            self._startup_unchecked_settings.discard(key)
        pending = row.get("status") == "pending"
        if actual == wanted:
            if pending and report >= _stamp(row["at"]):
                # TOU clocks can briefly report midnight after reconnecting.
                # Retire only the recovered slot, even outside startup. Keep
                # acknowledgements for other operator-managed settings.
                if row.get("startup") or key.startswith("tou_time_"):
                    del records[key]
                else:
                    records[key] = {**row, "status": "confirmed"}
                return True
        elif detect and not pending:
            records[key] = {"id": uuid4().hex, "at": now.isoformat(), "status": "pending",
                            "entity": self._sources[key], "actual": actual, "wanted": wanted, "startup": startup}
            return True
        return obsolete

    @property
    def hardware_notices(self):
        if self.mode != "active":
            return []
        statuses = {"pending": "Oczekiwanie na zgodny odczyt Deye.",
                    "confirmed": "Home Assistant zgłosił zgodną nastawę."}
        def display(value):
            if value in ("on", "off"):
                return "włączone" if value == "on" else "wyłączone"
            return f"{value:g}%" if isinstance(value, (int, float)) else str(value)
        notices = []
        now = self._now()
        for key, row in self._memory["hardware_reconciliation"].items():
            if row.get("dismissed") or row.get("status") not in statuses:
                continue
            actual = row["actual"]
            if row["status"] == "pending":
                actual, _ = self._setting_observation(key, now)
                if actual is None or actual == row["wanted"]:
                    continue
            label = (_HARDWARE_SETTINGS[key][0] if key in _HARDWARE_SETTINGS else
                     f"Slot TOU {key[-1]} · " + ("godzina startu" if key.startswith("tou_time_") else "doładowanie z sieci"))
            message = f"{label}. Odczytano {display(actual)}, ustawienie EMS to {display(row['wanted'])}. "
            notices.append({"id": row["id"], "entity": row["entity"], "at": row["at"],
                            "message": message + statuses[row["status"]],
                            "status": row["status"]})
            if key.startswith("tou_time_"):
                # Preserve all six clock differences in the short Recorder state
                # without asking the sensor to parse a translated sentence.
                notices[-1]["clock_summary"] = f"TOU {key[-1]} {actual[:5]}→{row['wanted'][:5]}"
        return sorted(notices, key=lambda row: row["at"], reverse=True)

    async def async_dismiss_hardware_notice(self, notice_id):
        async with self._lock:
            records = self._memory["hardware_reconciliation"]
            for key, row in records.items():
                if row.get("id") == notice_id and not row.get("dismissed"):
                    records[key] = {**row, "dismissed": True}
                    try:
                        await self._save()
                    except (OSError, HomeAssistantError):
                        records[key] = row
                        raise ValueError("Nie udało się zapisać zamknięcia komunikatu.") from None
                    break

    def _reconciliation_authorized(self, now):
        return (self.mode == "active" and not self._stopped and self._startup_control_issue is None
                and not self._owner_conflicts()
                and not configuration_requires_reload(self.hass, self.entry.entry_id, self)
                and self._tariff_control_ok(now))

    async def _hold_balance_for_settings(self):
        session = self._memory["top_balance"]
        if not session or session.get("settings_hold") is True:
            return
        previous = dict(session)
        current = self._read_inputs(self._now())["current_a"]
        if "charge_confirmed_at" in session and current is not None and current > 0:
            session["resume_current_a"] = current
        session["settings_hold"] = True
        session["grid_taper_blocked"] = True
        # A forced 0 A must not complete the session. A later positive write
        # and a new battery report will confirm charging again after the hold.
        session.pop("charge_request", None)
        session.pop("continue_charge", None)
        session.pop("charge_confirmed_at", None)
        try:
            await self._save()
        except BaseException:
            self._memory["top_balance"] = previous
            raise

    def _repairable_reserve_conflict(self, inputs, now):
        # A known physical reserve above the EMS charging ceiling blocks all
        # charging, but need not block restoring the user's saved reserve.
        # This exemption never supplies telemetry to the charging regulator.
        wanted = self._expected_hardware_settings().get("battery_low_soc")
        return (inputs.get("reconciliation_telemetry_valid") is True
                and self._effective_min_soc() > self._options["grid_max_soc_percent"]
                and wanted is not None and self._setting_is_writable("battery_low_soc", wanted, now)
                and self._memory["reserve_write_guard"].get("confirmed") is not False)

    def _reconciliation_ready(self, now):
        # Register zero and six disabled charging slots precede any mode write.
        # Current telemetry and ownership are checked again after journaling.
        return (self._reconciliation_authorized(now) and self._tou_zero_readback(
                    self._read_inputs(now), now, reserve_repair=True)
                and all(self._setting_observation(f"tou_gc_{i}", now)[0] == "off" for i in range(1, 7)))

    def _clock_values(self, now, *, fresh=False):
        observations = tuple(self._setting_observation(f"tou_time_{slot}", now) for slot in range(1, 7))
        if any(value is None or stamp is None or fresh and now.timestamp()-stamp > 30
               for value, stamp in observations):
            return None
        return tuple(value for value, _ in observations), tuple(stamp for _, stamp in observations)

    def _observed_clocks(self, now):
        """Only a complete, strictly ordered program permits charging."""
        observation = self._clock_values(now)
        if observation is None or any(a >= b for a, b in zip(observation[0], observation[0][1:])):
            return None
        return observation[0]

    def _stable_unordered_clocks(self, now):
        # A misordered preview during reconnection is not proof of an actual
        # manually changed program. With zero and all switches OFF, require two
        # independent, complete, fresh matching sets of reports before repair.
        observation = self._clock_values(now, fresh=True)
        if observation is None:
            self._clock_repair_candidate = None
            return None
        values, reports = observation
        previous = self._clock_repair_candidate
        if previous is None or previous[0] != values or now.timestamp()-previous[2] > 30:
            self._clock_repair_candidate = (values, reports, now.timestamp())
            return None
        if all(new > old for new, old in zip(reports, previous[1])):
            return values
        return None

    def _tou_clock_write_allowed(self, inputs, now, entity, value):
        rows = self._tou_program(now).get("rows", [])
        current = self._observed_clocks(now)
        if current is None and self._clock_repair_authority is not None:
            observation = self._clock_values(now, fresh=True)
            if observation is not None and observation[0] == self._clock_repair_authority:
                current = observation[0]
        if current is None or len(rows) != 6:
            return False
        index = next((i for i, row in enumerate(rows)
                      if self._sources[f"tou_time_{row['slot']}"] == entity), None)
        # Re-evaluate the exact intermediate program at dispatch. A neighbour
        # might have changed while the journal was being persisted.
        return (index is not None and value == rows[index]["time"] and value != current[index]
                and (index == 0 or current[index-1] < value)
                and (index == 5 or value < current[index+1])
                and self._reconciliation_authorized(now)
                and self._hardware_modes_ok() and self._tou_zero_readback(inputs, now)
                and all(self._setting_observation(f"tou_gc_{i}", now)[0] == "off" for i in range(1, 7)))

    async def _reconcile_hardware(self, now):
        settings = self._expected_hardware_settings()
        pending = [(key, wanted) for key, wanted in settings.items()
                   if self._setting_is_writable(key, wanted, now)]
        inputs = self._read_inputs(now)
        if (not pending or not self._reconciliation_authorized(now)
                or not (inputs["telemetry_valid"] or self._repairable_reserve_conflict(inputs, now))):
            return False
        session = self._memory["top_balance"]
        if session and not self._top_balance_record_valid(session):
            return False
        await self._hold_balance_for_settings()
        # Persist the selected tariff's restoration before disabling its slots.
        if self._real_tariff() and self._memory["applied_tou_defaults"].get("signature") != "pending":
            self._memory["applied_tou_defaults"] = {"signature": "pending"}
            await self._save()
        await self._disable_gc(reason="hardware_mode_mismatch", confirmed_only=True)
        await self._grid_attempt(0, now.timestamp(), force=True, reason="hardware_mode_mismatch")
        now = self._now()
        if self._reconciliation_ready(now):
            for key, wanted in pending:
                action = _HARDWARE_SETTINGS[key][1]
                await self._attempt(self._sources[key], action, None if action == "turn_on" else wanted,
                                    self._now().timestamp(), cooldown=60, reconciliation_key=key)
                self._watch_setting(key, wanted, self._now(), detect=False)
            await self._save()
        return True

    def _hardware_mode_issues(self, *, keys=None):
        expected_mode = self._expected_hardware_settings()["work_mode"]
        # Solar Sell enables PV export. It is advisory and never changes
        # the user-selected export policy or the charging safety checks.
        required = (("tou_enabled", "Time of Use", "on"),
                    ("energy_priority", "Energy Management Priority", "Load First"),
                    ("work_mode", "System Work Mode", expected_mode))
        issues = []
        for key, label, expected in required:
            state = self._state(key)
            if state is None:
                actual = "brak encji — sprawdź przypisanie w Źródłach"
            elif state.attributes.get("restored", False):
                actual = "stan odtworzony po restarcie — oczekiwanie na odczyt"
            elif state.state != expected:
                actual = str(state.state)
            else:
                continue
            entity = self._sources.get(key) or "nie przypisano encji"
            issues.append(f"{label} ({entity}): odczyt [{actual}], wymagane [{expected}]")
            if keys is not None:
                keys.append(key)
        return issues

    def _clocks_ok(self, now):
        program = self._tou_program(now)
        if program.get("valid") is not True:
            return False
        return self._observed_clocks(now) == tuple(row["time"] for row in program["rows"])

    def _pv_reference_capacity(self):
        # A missing override follows the installed PV power. Explicit profiles
        # keep their independently configured scaling and cache metadata.
        reference = self._options.get("pv_forecast_reference_kwp")
        if reference is None and self._options.get("pv_forecast_mode") == "specific_profile":
            return self._options.get("pv_peak_kwp")
        return reference

    def _setup_parameter_issues(self, now):
        """Missing or invalid operator parameters never authorize inverter writes.

        Availability of a previously configured sensor is a separate live
        safety check; transient measurement gaps must not remove the ability
        of a previously active regulator to issue a protective reduction.
        """
        issues = []
        def add(kind, message):
            issues.append((kind, message))
        opts = self._options
        g11 = self._g11_selected(now)
        keys = ["capacity_kwh", "min_soc_percent", "grid_max_soc_percent",
                "grid_import_limit_kw", "grid_phase_limit_kw", "inverter_max_power_kw",
                "inverter_phase_max_power_kw", "discharge_max_kw"]
        if opts.get("topology") == "load_with_external_ct":
            keys.append("combined_output_limit_kw")
        if not g11:
            keys += ["pv_peak_kwp", "winter_weather_soc_percent", "summer_morning_soc_percent",
                     "summer_export_limit_kw"]
        for key in keys:
            value = _number(opts.get(key))
            low, high = OPTION_RANGES[key][:2]
            if value is None or not low <= value <= high:
                add("pv_capacity" if key == "pv_peak_kwp" else "parameters",
                    "Uzupełnij lub popraw: " + OPTION_LABELS[key] + ".")
        if not g11 and opts.get("pv_forecast_mode") == "specific_profile":
            reference = _number(self._pv_reference_capacity())
            if reference is None or not .1 <= reference <= 1000:
                add("pv_reference", "Uzupełnij moc instalacji referencyjnej prognozy PV.")
        # A calendar can expire while an active controller still needs to
        # issue a protective zero. Calendar validity remains the existing
        # preflight/runtime guard rather than a missing configured value.
        if self._real_tariff() and (opts.get("tariff_contract_confirmed") is not True or not self._tariff_clock_explicit
                or opts.get("tariff_clock_basis") not in ("local", "fixed_cet")):
            issue = self._tariff_context(now).get("issue")
            add("tariff", "Wybierz i potwierdź operatora, taryfę oraz zegar licznika."
                + (" " + issue if issue else ""))
        if g11:
            if not self._custom_g11(now):
                add("g11_schedule", "W zakładce Harmonogram G11 uzupełnij i zapisz wszystkie sześć slotów TOU.")
            else:
                try:
                    validate_schedule(opts["g11_schedule"])
                except ValueError:
                    add("g11_schedule", "Popraw i zapisz wszystkie sześć slotów w Harmonogramie G11.")
        minimum, maximum = _number(opts.get("min_soc_percent")), _number(opts.get("grid_max_soc_percent"))
        if minimum is not None and maximum is not None and minimum > maximum:
            add("reserve_limit", "Minimalny bezpieczny SoC nie może przekraczać maksymalnego celu ładowania.")
        return issues

    def _initial_setup_pending(self):
        return (self.mode == "shadow" and bool(self._options.get("_tariff_save_id"))
            and not any(event.get("reason") in ("manual_start", "guarded_resume") and event.get("requested") == "active"
                for event in self._memory.get("mode_history", {}).get("events", [])))

    def _setup_defer_configuration_write(self):
        # A Save may complete the local configuration without programming the
        # inverter. Once complete, the normal guarded reconciliation applies
        # the saved reserve and topology; no speculative writes while waiting.
        if self._setup_parameter_issues(self._now()):
            return True
        if not self._initial_setup_pending():
            return False
        try:
            self._preflight(retake=True, reconcile=True)
        except ValueError:
            return True
        return False

    def _setup_source_blockers(self):
        # List absent sources explicitly rather than offering a generic
        # configuration error. Native Deye without a CCL sensor still uses
        # the independently read maximum setting; optional PV is not a guard.
        labels = {"soc": "SoC magazynu", "voltage": "napięcie magazynu",
            "battery_power": "moc magazynu", "grid_current_number": "Max A Grid Charge",
            "max_charge_current_number": "Max A Charge", "battery_low_soc": "Battery Low SOC",
            "work_mode": "System Work Mode", "energy_priority": "Energy Management Priority",
            "tou_enabled": "Time of Use", "bms_charge_current": "maksymalny prąd BMS",
            "bms_blocking_charge": "blokada ładowania BMS", "battery_alarm": "alarm baterii",
            "battery_fault": "błąd baterii", "grid_power": "moc portu GRID", "load_power": "moc LOAD",
            "ct_grid_power": "moc przyłącza CT"}
        required = ["soc", "voltage", "battery_power", "grid_current_number",
                    "max_charge_current_number", "battery_low_soc", "work_mode",
                    "energy_priority", "tou_enabled", *self._native_power_keys()]
        native = self._options["battery_source_profile"] == "deye" and not self._sources.get("bms_blocking_charge")
        required.extend(("battery_alarm","battery_fault") if native else ("bms_charge_current","bms_blocking_charge"))
        if self._options.get("topology") == "load_with_external_ct":
            required.append("ct_grid_power")
            if self._options.get("connection_phases",3) != 1:
                required.extend(f"ct_grid_l{i}_power" for i in range(1,4))
        for i in range(1,4):
            for source, label in (("grid","GRID"),("load","LOAD"),("ct_grid","CT")):
                labels[f"{source}_l{i}_power"] = f"moc {label} L{i}"
        for i in range(1,7):
            for key, label in (("time","godzina początku"),("soc","próg SoC"),("gc","Grid Charge")):
                name=f"tou_{key}_{i}"
                required.append(name)
                labels[name]=f"slot {i}: {label}"
        missing = [labels[key] for key in required if self._state(key) is None or self._state(key).state in _BAD]
        return ["W Źródłach danych przypisz lub sprawdź odczyt: " + ", ".join(missing) + "."] if missing else []

    def _configuration_blockers(self, now):
        issues = self._setup_parameter_issues(now)
        messages = [message for _, message in issues]
        if self.mode == "shadow" or self._startup_control_issue is not None:
            messages.extend(self._setup_source_blockers())
            try:
                self._preflight(retake=True, reconcile=True)
            except ConfigurationIssue as error:
                if error.code not in {"configuration_"+kind for kind, _ in issues}:
                    messages.append(str(error))
            except ValueError:
                messages.append("Sprawdź wymagane ustawienia i źródła danych EMS.")
        return messages

    def _preflight(self, *, retake=False, reconcile=False, wait_for_fresh=False):
        if configuration_requires_reload(self.hass, self.entry.entry_id, self):
            raise ConfigurationIssue("reload", "Zapisano nową konfigurację, ale nie została jeszcze załadowana. Ponów zapis lub przeładuj integrację przed włączeniem sterowania.")
        setup = self._setup_parameter_issues(self._now())
        if setup:
            raise ConfigurationIssue(setup[0][0], " ".join(message for _, message in setup))
        if self._real_tariff():
            context, program = self._tariff_context(self._now()), self._tou_program(self._now())
            if context.get("valid") is not True or program.get("valid") is not True:
                raise ConfigurationIssue("tariff", "Nie można włączyć sterowania: sprawdź taryfę, potwierdzenie umowy i zegar licznika. "
                                 + str(context.get("issue") or program.get("issue")))
        try:
            if self._hardware().get("control_supported") is not True:
                raise ValueError("unsupported_inverter_model")
            applied_limits(self._options)
        except (ValueError, TypeError) as error:
            raise ConfigurationIssue("hardware", "Sprawdź model falownika, liczbę faz i ograniczenia sprzętu w konfiguracji EMS.") from error
        if self._soc_lower_bound() is None:
            raise ConfigurationIssue("reserve_source", "Wymagany poprawny odczyt Battery low SOC; sprawdź przypisanie encji i jednostkę %.")
        if self._options["topology"] not in _TOPOLOGY_WORK_MODES:
            raise ConfigurationIssue("topology", "Unknown metering topology")
        now = self._now()
        reserve = self._expected_hardware_settings().get("battery_low_soc")
        if (self._effective_min_soc() > self._options["grid_max_soc_percent"]
                and not (reconcile and reserve is not None and self._setting_is_writable("battery_low_soc", reserve, now))):
            raise ConfigurationIssue("reserve_limit", "Rezerwa SoC przekracza maksymalny cel ładowania z sieci.")
        if self._owner_conflicts(ignore_missing=retake):
            raise ConfigurationIssue("owner", "Existing previous controllers must be OFF and observed controllers available")
        now = self._now()
        installed = _number(self._options.get("pv_peak_kwp"))
        if not self._custom_g11(now) and (installed is None or not .1 <= installed <= 1000):
            raise ConfigurationIssue("pv_capacity", "Enter the installed PV capacity before activating control")
        if not self._custom_g11(now) and self._options.get("pv_forecast_mode", "whole_system") == "specific_profile":
            reference = _number(self._pv_reference_capacity())
            if reference is None or not .1 <= reference <= 1000:
                raise ConfigurationIssue("pv_reference", "A specific PV profile requires its reference capacity")
        mode_keys = []
        mode_issues = self._hardware_mode_issues(keys=mode_keys)
        if mode_issues and not (reconcile and all(self._setting_is_writable(
                key, self._expected_hardware_settings()[key], now) for key in mode_keys)):
            raise ConfigurationIssue(mode_keys[0], "Nie można włączyć sterowania. " + "; ".join(mode_issues))
        writable = [self._sources.get("grid_current_number")]
        for slot in range(1, 7):
            writable += [self._sources.get(f"tou_soc_{slot}"), self._sources.get(f"tou_gc_{slot}"),
                         self._sources.get(f"tou_time_{slot}")]
        if len(set(writable)) != len(writable) or any(
                not entity_id or (state := self.hass.states.get(entity_id)) is None or
                state.state in _BAD for entity_id in writable):
            labels = ["Maksymalny prąd z sieci"] + [f"Slot {slot}: {field}" for slot in range(1, 7)
                for field in ("SoC", "Grid Charge", "godzina początku")]
            missing = [label for label, entity in zip(labels, writable) if not entity or writable.count(entity) != 1
                or (state := self.hass.states.get(entity)) is None or state.state in _BAD]
            raise ConfigurationIssue("writable_sources", "W Źródłach danych sprawdź: " + ", ".join(missing) + ".")
        inputs = self._read_inputs(now)
        details = activation_diagnostics(inputs.get("telemetry_details", []))
        issues = inputs.get("telemetry_issues", [])
        # Only known transient readback age/skew can queue manual activation.
        # Unknown, wrongly assigned, out of range, or incoherent readings still
        # reject start instead of granting unattended authority later.
        transient = bool(issues) and all(row.get("reason") in {"stale", "restored", "time_skew"}
            or (row.get("source") == "ct_balance" and (row.get("ct_detail") or {}).get("code") == "ct_and_grid_port_not_synchronised")
            for row in issues)
        if inputs.get("topology_error"):
            error = ConfigurationIssue("ct_measurements", "Topologia CT: wymagane są osobne świeże pomiary CT i portu GRID (suma i fazy), zgodne kierunki i bilans faz"
                + (f". Źródła wymagające sprawdzenia: {details}." if details else ""))
            if wait_for_fresh and transient:
                return str(error)
            raise error
        if (not (inputs["telemetry_valid"] or reconcile and self._repairable_reserve_conflict(inputs, now))
                or not inputs["soc_valid"]):
            error = ConfigurationIssue("measurements", "Nie można włączyć sterowania: wymagane są świeże, poprawne pomiary mocy i baterii. "
                "W Źródłach wybierz encje swojej instalacji oraz sprawdź jednostki i aktualność odczytów."
                + (f" Źródła wymagające sprawdzenia: {details}." if details else ""))
            if wait_for_fresh and transient:
                return str(error)
            raise error

    @staticmethod
    def _set_ordinary_positive_history(state, *, known, kind, at, previous):
        """Keep the ordinary clock in the same write-ahead record as all writes.

        The optional field is ignored by older releases. Their new writes drop
        it, while their PREPARED recovery is detected by the bound witness.
        """
        state["ordinary_positive_history"] = {
            "version": 1, "known": known, "kind": kind,
            "possible_at": at, "previous_possible_at": previous,
            "witness": {key: state.get(key) for key in
                        ("id", "attempt_at", "possible_at", "possible_a", "outcome")}}

    def _ordinary_positive_history(self, state, now):
        if "ordinary_positive_history" not in state:
            # A valid legacy zero can be later than a positive command. Using
            # the latest ANY command is a conservative migration upper bound.
            return {"known": True, "at": state["possible_at"], "kind": "legacy"}
        record = state["ordinary_positive_history"]
        def time(value):
            return value is None or (isinstance(value, (int, float)) and not isinstance(value, bool)
                                     and math.isfinite(value) and 0 <= value <= now.timestamp())
        if (not isinstance(record, dict) or type(record.get("version")) is not int or record["version"] != 1
                or not isinstance(record.get("known"), bool)
                or record.get("kind") not in ("ordinary", "safety", "legacy")
                or any(key not in record or not time(record[key]) for key in
                       ("possible_at", "previous_possible_at"))):
            return {"known": False}
        witness = record.get("witness")
        if (not isinstance(witness, dict) or not isinstance(witness.get("id"), str) or not witness["id"]
                or witness.get("outcome") not in ("prepared", "accepted", "uncertain", "not_sent")
                or witness.get("attempt_at") is None or not time(witness.get("attempt_at"))
                or "possible_at" not in witness or not time(witness["possible_at"])
                or "possible_a" not in witness
                or (witness["possible_at"] is None) != (witness["possible_a"] is None)
                or witness["possible_a"] is not None and
                    (not isinstance(witness["possible_a"], (int, float)) or isinstance(witness["possible_a"], bool)
                     or not math.isfinite(witness["possible_a"]) or not 0 <= witness["possible_a"] <= 1000)):
            return {"known": False}
        at, previous = record["possible_at"], record["previous_possible_at"]
        if (at is not None and (witness["possible_at"] is None or at > witness["possible_at"])
                or previous is not None and (at is None or previous > at)):
            return {"known": False}
        if record["known"] and (
                record["kind"] == "ordinary" and witness["outcome"] != "not_sent" and
                    (at != witness["possible_at"] or witness["possible_a"] is None or witness["possible_a"] <= 0)
                or record["kind"] == "safety" and at != previous
                or record["kind"] == "legacy" and at != witness["possible_at"]):
            return {"known": False}
        current = {key: state.get(key) for key in witness}
        if current != witness:
            # 2.1.3 can recover a newer PREPARED record without removing extra
            # fields. Its later ANY clock must replace the old ordinary clock.
            recovered_by_older_release = (
                witness["outcome"] == "prepared" and state.get("outcome") == "uncertain"
                and state.get("id") == witness["id"] and state.get("attempt_at") == witness["attempt_at"]
                and state.get("possible_a") == witness["possible_a"]
                and state.get("possible_at") is not None and witness["possible_at"] is not None
                and state["possible_at"] >= witness["possible_at"])
            if not recovered_by_older_release:
                return {"known": False}
            return {"known": record["known"], "at": state["possible_at"], "kind": "legacy"}
        return {"known": record["known"], "at": at, "previous_at": previous, "kind": record["kind"]}

    def _dispatch_history(self, now, *, own_attempt=None):
        """Keep the last possible command separate from register readback ACK."""
        epoch = now.timestamp()
        def valid_time(value):
            return (value is None or isinstance(value, (int, float)) and not isinstance(value, bool)
                    and math.isfinite(value) and 0 <= value <= epoch)
        state = self._memory.get("grid_dispatch")
        if state == {}:
            old = self._memory["ledger"].get(self._sources["grid_current_number"], {})
            if old == {}:
                return {"known": True, "possible_at": None, "possible_a": None, "upper_a": None, "not_sent_at": None,
                        "ordinary_positive_known": True, "ordinary_positive_at": None, "ordinary_kind": "legacy"}
            at, amps = (old.get("at"), old.get("a")) if isinstance(old, dict) else (None, None)
            if (isinstance(old, dict) and at is not None and valid_time(at)
                    and isinstance(amps, (int, float)) and not isinstance(amps, bool)
                    and math.isfinite(amps) and 0 <= amps <= 1000):
                return {"known": True, "possible_at": at, "possible_a": amps, "upper_a": amps, "not_sent_at": None,
                        "ordinary_positive_known": True, "ordinary_positive_at": at, "ordinary_kind": "legacy"}
            return {"known": False}
        if not isinstance(state, dict) or state.get("outcome") not in ("prepared", "accepted", "uncertain", "not_sent"):
            return {"known": False}
        if not all(key in state for key in ("possible_at", "possible_a", "not_sent_at", "attempt_at")):
            return {"known": False}
        if state["attempt_at"] is None or not all(valid_time(state.get(key)) for key in
                ("possible_at", "not_sent_at", "attempt_at", "previous_possible_at")):
            return {"known": False}
        at, amps = state["possible_at"], state["possible_a"]
        if ((at is None) != (amps is None) or amps is not None and
                (not isinstance(amps, (int, float)) or isinstance(amps, bool)
                 or not math.isfinite(amps) or not 0 <= amps <= 1000)):
            return {"known": False}
        upper = state.get("unconfirmed_upper_a", amps)
        if ((amps is None) != (upper is None) or upper is not None and
                (not isinstance(upper, (int, float)) or isinstance(upper, bool)
                 or not math.isfinite(upper) or not amps <= upper <= 1000)):
            return {"known": False}
        previous_at, previous_a = state.get("previous_possible_at"), state.get("previous_possible_a")
        previous_upper = state.get("previous_upper_a", previous_a)
        if ((previous_at is None) != (previous_a is None)
                or previous_a is not None and (not isinstance(previous_a, (int, float))
                    or isinstance(previous_a, bool) or not math.isfinite(previous_a)
                    or not 0 <= previous_a <= 1000)
                or (previous_a is None) != (previous_upper is None)
                or previous_upper is not None and (not isinstance(previous_upper, (int, float))
                    or isinstance(previous_upper, bool) or not math.isfinite(previous_upper)
                    or not previous_a <= previous_upper <= 1000)):
            return {"known": False}
        ordinary = self._ordinary_positive_history(state, now)
        if own_attempt is not None and state.get("id") == own_attempt["id"]:
            if state != own_attempt.get("prepared_record"):
                return {"known": False}
            at, amps = state.get("previous_possible_at"), state.get("previous_possible_a")
            upper = state.get("previous_upper_a", amps)
            if ordinary.get("known") is True and "previous_at" in ordinary:
                ordinary["at"] = ordinary.get("previous_at")
        return {"known": True, "possible_at": at, "possible_a": amps, "upper_a": upper,
                "not_sent_at": state["not_sent_at"], "ordinary_positive_known": ordinary.get("known") is True,
                "ordinary_positive_at": ordinary.get("at"), "ordinary_kind": ordinary.get("kind")}

    @staticmethod
    def _current_intent_ceiling(inputs, history):
        current = _number(inputs.get("current_a"))
        if (history.get("known") is not True or history.get("ordinary_positive_known") is not True
                or current is None or not 0 <= current <= 1000):
            return 0
        possible = history.get("possible_a")
        if possible is None:  # Validated virgin history, not an unknown intent.
            return current if history.get("possible_at") is None else 0
        intent = _number(possible)
        return min(current, intent) if intent is not None and 0 <= intent <= 1000 else 0

    def _command_suppressed(self, value, kind, reason):
        self._command_diagnostics["counts"]["suppressed"] += 1
        self._command_diagnostics["last_suppressed"] = {
            "at": self._now().isoformat(), "value_a": value, "kind": kind, "reason": reason}

    def _latest_charge_stop(self):
        events = self._memory["charge_stop_history"]["events"]
        return events[-1] if events else None

    def _remember_charge_stop(self, before, now, reason, action, outcome, *, at=None, retry=False):
        events = self._memory["charge_stop_history"]["events"]
        previous = events[-1] if events else {}
        slot = self._window(now)[4] if self._tou_program(now).get("valid") is True else None
        clock = self._state(f"tou_time_{slot}") if slot is not None else None
        clock_value = clock.state if clock is not None and not clock.attributes.get("restored", False) else None
        if not isinstance(clock_value, str) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d:00", clock_value):
            clock_value = None
        entity = self._sources["grid_current_number"]
        previous_at = _stamp(previous.get("at"))
        same_stop = (previous.get("slot") == slot and previous.get("reason") == reason
                     and previous_at is not None and 0 <= now.timestamp() - previous_at <= 5)
        if same_stop and action == "grid_charge" and previous.get("action") == "setpoint":
            events[-1] = {**previous, "grid_charge_off": True}
            self._charge_stop_dirty = True
            return
        joined = same_stop and action == "setpoint" and previous.get("action") == "grid_charge"
        # A retry belongs to the original stop. Preserve the measurements
        # used for that decision instead of substituting newer snapshots.
        if (retry and previous.get("action") == action and previous.get("slot") == slot
                and previous.get("reason") == reason and previous.get("setpoint_entity") == entity
                and previous.get("read_a") != 0):
            events[-1] = {**previous, "outcome": outcome}
        else:
            reports = [{key: row.get(key) for key in
                        ("source", "entity_id", "last_reported", "value", "unit", "reason",
                         "ha_last_reported", "timestamp_source", "age_seconds", "valid")}
                       for row in before.get("telemetry_details", [])]
            record = {
                "at": datetime.fromtimestamp(at, _UTC).isoformat() if at is not None else now.isoformat(),
                "reason": reason, "action": action, "outcome": outcome, "slot": slot, "slot_clock": clock_value,
                # The tariff program selects the slot. The live slot is certain only when all Deye clocks match.
                "slot_confirmed": clock_value is not None and self._clocks_ok(now),
                "soc": before["soc"] if before["soc_valid"] else None, "soc_entity": self._sources["soc"],
                "requested_a": 0 if action == "setpoint" else None,
                "before_a": before["current_a"], "read_a": 0 if action == "observed" else None,
                "read_at": datetime.fromtimestamp(at, _UTC).isoformat() if action == "observed" else None,
                "setpoint_entity": entity, "reports": reports, "grid_charge_off": action == "grid_charge" or joined,
            }
            if reason == "hardware_mode_mismatch":
                record["mode_issues"] = (previous.get("mode_issues") if joined else before.get("mode_issues"))
            if joined:
                events[-1] = record
            else:
                events.append(record)
            del events[:-5]
        self._charge_stop_dirty = True

    def _observe_charge_stop(self, now, *, observe_external=False):
        previous = self._latest_charge_stop()
        state = self._state("grid_current_number")
        report = _stamp(getattr(state, "last_reported", None) or getattr(state, "last_updated", None))
        current = self._measurement("grid_current_number", now, unit="A", low=0, high=1000)
        prior = (self.data or {}).get("inputs", {}).get("current_a")
        previous_tick = _stamp((self.data or {}).get("updated_at"))
        stop_at = _stamp(previous.get("at")) if previous else None
        own_stop = (previous and previous.get("outcome") in ("accepted", "uncertain")
                    and stop_at is not None
                    and (previous.get("read_a") != 0 or _stamp(previous.get("read_at")) == report
                         or previous_tick is not None and stop_at >= previous_tick)
                    and report is not None and 0 <= report - stop_at <= 120)
        if (observe_external and not own_stop and prior is not None and prior > 0 and current == 0
                and previous_tick is not None and report is not None and previous_tick < report <= now.timestamp()
                and (self.data or {}).get("sources", {}).get("grid_current_number") == self._sources["grid_current_number"]):
            before = self._read_inputs(now)
            self._remember_charge_stop({**before, "current_a": prior}, now, "external_zero",
                                       "observed", "observed", at=report)
            return
        if not previous or previous.get("action") != "setpoint" or previous.get("outcome") == "not_sent":
            return
        if previous.get("read_a") == 0 or previous.get("setpoint_entity") != self._sources["grid_current_number"]:
            return
        dispatch = self._memory["grid_dispatch"]
        if dispatch.get("possible_a") != 0:
            return  # A newer positive command cannot be evidence for this stop.
        if (stop_at is None or report is None or not stop_at < report <= min(now.timestamp(), stop_at + 120)
                or current is None or current == previous.get("read_a")):
            return
        self._memory["charge_stop_history"]["events"][-1] = {
            **previous, "read_a": current, "read_at": datetime.fromtimestamp(report, _UTC).isoformat()}
        self._charge_stop_dirty = True

    def _command_attempt_finished(self, value, context, reason):
        outcome = context["outcome"]
        self._command_diagnostics["counts"][outcome] += 1
        record = {"at": datetime.fromtimestamp(context.get("dispatch_at", context["prepared_at"]), _UTC).isoformat(),
                  "value_a": value, "kind": "ordinary" if context["ordinary"] else "safety",
                  "reason": reason, "outcome": outcome}
        if value == 0:
            record["stop_reason"] = charge_stop_reason(reason)
        if outcome == "not_sent":
            error = self._last_error
            record["guard"] = (error if isinstance(error, str) and re.fullmatch(r"[a-z][a-z0-9_]{0,79}", error)
                               else "service_not_sent")
        self._command_diagnostics["attempts"] = (self._command_diagnostics["attempts"] + [record])[-20:]

    def _command_readback(self, inputs, now, history):
        state = self._state("grid_current_number")
        reported = _stamp(getattr(state, "last_reported", None) or getattr(state, "last_updated", None))
        possible, at = history.get("possible_a"), history.get("possible_at")
        current = inputs.get("current_a")
        status = ("unknown" if history.get("known") is not True or current is None or possible is None
                  else "pending" if reported is None or at is None or reported < at
                  else "matched" if current == possible else "mismatch")
        self._command_diagnostics["readback"] = {"observed_at": now.isoformat(),
            "source": "home_assistant_state", "status": status,
            "value_a": current, "intent_a": possible,
            "reported_at": datetime.fromtimestamp(reported, _UTC).isoformat() if reported is not None else None,
            "physical_confirmation": False}

    def _grid_duplicate_hold(self, value, inputs, now, history):
        if history.get("known") is not True or history.get("possible_a") != value:
            return None
        at = history.get("possible_at")
        if at is None:
            return None
        state = self._state("grid_current_number")
        report = _stamp(getattr(state, "last_reported", None) or getattr(state, "last_updated", None))
        if inputs.get("current_a") == value and report is not None and at <= report <= now.timestamp():
            return "matching_ha_state"
        dispatch = self._memory["grid_dispatch"]
        outcome = dispatch.get("outcome")
        delay = 30 if outcome == "accepted" else 10 if outcome in ("prepared", "uncertain") else 0
        if 0 <= now.timestamp() - at < delay:
            return "accepted_settling" if outcome == "accepted" else "uncertain_backoff"
        return None

    def _initial_record_valid(self, record, now):
        if (not isinstance(record, dict) or record.get("version") != 1
                or not isinstance(record.get("deadline"), str)
                or not isinstance(record.get("id"), str) or not record["id"]
                or not isinstance(record.get("spent"), bool)
                or not isinstance(record.get("at"), (int, float)) or isinstance(record.get("at"), bool)
                or not math.isfinite(record["at"])
                or not 0 <= record["at"] <= now.timestamp()):
            return False
        try:
            at = datetime.fromtimestamp(record["at"], _TZ)
            _, night, afternoon, deadline, _ = self._window(at)
            if self._custom_g11(now):
                # A previous schedule can have another deadline. Its journal
                # remains evidence; _new_initial_window_proven still enforces
                # the last possible dispatch relative to the live slot start.
                old_deadline = _stamp(record["deadline"])
                return old_deadline is not None and 0 < old_deadline-record["at"] <= 25*3600
            return (night or afternoon) and record["deadline"] == deadline.isoformat()
        except (ValueError, OverflowError, OSError):
            return False

    def _new_initial_window_proven(self, now):
        _, night, afternoon, _, _ = self._window(now)
        if not (night or afternoon):
            return False
        if self._custom_g11(now):
            begin_stamp = _stamp(self._tou_program(now).get("active_start"))
            begin = datetime.fromtimestamp(begin_stamp, _TZ) if begin_stamp is not None else None
        elif self._real_tariff():
            window = self._tariff_context(now).get("charge_window") or {}
            begin_stamp = _stamp(window.get("start"))
            begin = datetime.fromtimestamp(begin_stamp, _TZ) if begin_stamp is not None else None
        elif afternoon:
            begin = now.replace(hour=13, minute=0, second=0, microsecond=0)
        else:
            # Before07:00 the night began on the previous calendar date;
            # its season, not today's month, determines21:00 versus22:00.
            begin_date = now - timedelta(days=1) if now.hour < 7 else now
            late = 21 if begin_date.month in (10, 11, 12, 1, 2, 3) else 22
            begin = begin_date.replace(hour=late, minute=0, second=0, microsecond=0)
        own = self._current_grid_attempt
        if own is not None and own["outcome"] != "not_sent":
            own = None
        history = self._dispatch_history(now, own_attempt=own)
        return history["known"] and (history.get("possible_at") is None or
                                      begin is not None and history["possible_at"] < begin.timestamp())

    def _initial_window_started(self, now):
        record = self._memory.get("initial_charge_window")
        if record == {}:
            return not self._new_initial_window_proven(now)
        if not self._initial_record_valid(record, now):
            return True  # Malformed/future permission records fail closed.
        if record["deadline"] == self._window(now)[3].isoformat():
            return record["spent"]
        return not self._new_initial_window_proven(now)

    def _prepare_initial_window(self, now):
        record = self._memory["initial_charge_window"]
        if record != {} and not self._initial_record_valid(record, now):
            return False
        if record and record["deadline"] == self._window(now)[3].isoformat():
            return False
        if not self._new_initial_window_proven(now):
            return False
        self._memory["initial_charge_window"] = {"version": 1,
            "deadline": self._window(now)[3].isoformat(), "at": now.timestamp(),
            "id": uuid4().hex, "spent": False}
        return True

    def _ordinary_dispatch_ready(self, now, *, own_attempt=None, fast=False):
        marker = self._memory.get("initial_charge_window")
        if marker != {} and not self._initial_record_valid(marker, now):
            return False
        history = self._dispatch_history(now, own_attempt=own_attempt)
        if not history["known"]:
            return False
        return (history.get("ordinary_positive_known") is True and
                dispatch_ready(now.timestamp(), history.get("possible_at"), history.get("not_sent_at"),
                               history.get("ordinary_positive_at"), fast=fast or self._fast_target_charge(now)))

    def _top_balance_dispatch_ready(self, inputs, now, *, own_attempt=None):
        if inputs["current_a"] != 0:
            return self._ordinary_dispatch_ready(now, own_attempt=own_attempt, fast=True)
        history = self._dispatch_history(now, own_attempt=own_attempt)
        if not self._top_balance_zero(inputs, self._grid_input(
                inputs, now, self._memory["top_balance"]["target"], True)):
            return False
        # A manual start with confirmed zero can skip the previous ordinary
        # increase's cadence. Keep retry/backoff for uncertain commands.
        possible_at = history.get("possible_at")
        state = self._state("grid_current_number")
        report = _stamp(getattr(state, "last_reported", None) or getattr(state, "last_updated", None))
        if (history.get("possible_a") == 0 and possible_at is not None and report is not None
                and possible_at < report <= now.timestamp()):
            possible_at = None
        return dispatch_ready(now.timestamp(), possible_at, history.get("not_sent_at"), None, fast=True)

    def _summer_limit_sample(self, now):
        """Read the real Deye total-current number, never the GRID actuator."""
        entity = self._sources.get("max_charge_current_number")
        state = self._state("max_charge_current_number")
        if (not isinstance(entity, str) or not entity.startswith("number.")
                or entity == self._sources.get("grid_current_number") or state is None):
            return None
        value = self._measurement("max_charge_current_number", now, unit="A", low=0, high=1000, exact=True)
        minimum, maximum, step = (_number(state.attributes.get(k)) for k in ("min", "max", "step"))
        report = _stamp(getattr(state, "last_reported", None) or getattr(state, "last_updated", None))
        if (None in (value, minimum, maximum, step, report) or minimum < 0 or step <= 0
                or not minimum <= value <= maximum <= 1000 or report > now.timestamp()
                or abs((value-minimum)/step-round((value-minimum)/step)) > 1e-6):
            return None
        return dict(entity=entity, value=value, minimum=minimum, maximum=maximum, step=step, report=report)

    def _summer_saved_baseline(self, sample):
        record = self._memory.get("summer_pv_limit", {})
        if not record or record.get("external") is True or sample is None:
            return None
        baseline, confirmed, pending = (_number(record.get(k)) for k in ("baseline_a", "confirmed_a", "pending_a"))
        if (record.get("entity") != sample["entity"] or baseline is None or confirmed is None
                or not sample["minimum"] <= confirmed <= baseline <= min(sample["maximum"], self._catalog_battery_cap())
                or pending is not None and not sample["minimum"] <= pending <= baseline
                or sample["value"] not in (confirmed, pending, _number(record.get("superseded_a")))):
            return None
        return baseline

    def _summer_planning_ceiling(self, now, actual):
        # The register we temporarily reduce is not its own independent
        # ceiling. Use the captured, validated original setting only while
        # this journal still owns the register.
        sample = self._summer_limit_sample(now)
        baseline = self._summer_saved_baseline(sample)
        return baseline if baseline is not None else actual

    def _summer_live_request(self, now, inputs, sample, baseline):
        """Desired PV charging cap from the current reserve path and live power.

        No grid charging or battery export is requested here. Preserve only
        energy needed by the conservative forecast, plus otherwise clipped PV.
        An invalid/missing plan means release the temporary cap, not zero PV.
        """
        if (not self._summer_policy(now) or self.mode != "active" or self._memory["top_balance"]
                or self._startup_control_issue is not None or not self._hardware_modes_ok()
                or not self._tariff_control_ok(now) or self._owner_conflicts()):
            return None
        if not (inputs.get("telemetry_valid") and inputs.get("soc_valid") and inputs.get("bms_valid")):
            return None
        solar = self._state("solar_sell")
        if solar is None or solar.state != "on" or solar.attributes.get("restored", False):
            return None
        # The existing driver must retain unmodified priority and power limits
        # whenever a positive GRID request or TOP BALANCE needs the battery.
        if inputs.get("current_a") != 0:
            return None
        target, emergency, _ = self._target(now)
        grid = self._grid_input(inputs, now, target, emergency)
        if calculate_grid_charge_demand(grid).get("need_a", 0) > 0 and grid.get("cheap_window") and emergency:
            return None
        soc, voltage, bms, grid_w, load_w = (_number(inputs.get(k)) for k in
            ("soc", "voltage", "bms_cap_a", "grid_power", "load_power"))
        if None in (soc, voltage, bms, grid_w, load_w) or voltage <= 0 or bms <= 0 or grid_w > 100:
            return None
        if soc <= self._effective_min_soc() + .1:
            return None
        pv, pv_report = self._pv_observation(now)
        actual = _number(pv.get("actual_kw"))
        if (actual is None or actual < .1 or pv.get("night") is True or pv_report is None
                or not 0 <= now.timestamp()-pv_report <= 30):
            return None
        plan = self._memory.get("plan", {})
        summer = plan.get("summer_strategy", {})
        if not isinstance(summer, dict) or summer.get("status") != "ready" or plan.get("quality") != "valid":
            return None
        generated = _stamp(summer.get("generated_at"))
        if generated is None or not 0 <= now.timestamp()-generated <= 300:
            return None
        rows, central = summer.get("risk_rows"), summer.get("rows")
        if not isinstance(rows, list) or not rows or not isinstance(central, list) or not central:
            return None
        first, expected = rows[0], central[0]
        if not isinstance(first, dict) or not isinstance(expected, dict):
            return None
        start, end = _stamp(first.get("start")), _stamp(first.get("end"))
        reserve, export_kw = _number(first.get("reserve_at_end_percent")), _number(summer.get("export_limit_kw"))
        if (None in (start, end, reserve, export_kw) or not start <= now.timestamp() < end
                or not 0 <= reserve <= 100 or export_kw <= 0):
            return None
        hours = max((end-now.timestamp())/3600, 1/60)
        required = max(0., reserve-soc)/100*self._options["capacity_kwh"]/.95/hours
        # Actual household load has priority. Capture only power which cannot
        # otherwise be sent to the grid. If the meter already sees the export
        # ceiling, the forecast may reveal clipped PV invisible to the meter.
        rated = self._effective_hardware_limits()["inverter_max_power_kw"]
        if self._options["topology"] == "load_with_external_ct":
            rated = min(rated, self._effective_hardware_limits()["combined_output_limit_kw"])
        load_kw = max(load_w/1000, 0)
        room = min(export_kw, max(rated-load_kw, 0))
        clipping = max(actual-(load_kw+room)/.96, 0.)
        forecast = _number(expected.get("pv_kw"))
        if forecast is not None and room > .1 and -grid_w/1000 >= .95*room:
            clipping = max(clipping, forecast-(load_kw+room)/.96)
        wanted = max(required, clipping)*1000/voltage
        cap = min(baseline, bms, self._catalog_battery_cap(), sample["maximum"])
        if cap < sample["minimum"]:
            return None
        # Round demand up to avoid undercharging, then independently cap it
        # down to the actual legal setting. The two bounds cannot cross.
        step, minimum = sample["step"], sample["minimum"]
        lower = minimum+math.ceil(max(0., wanted-minimum)/step-1e-9)*step
        upper = minimum+math.floor((cap-minimum)/step+1e-9)*step
        return round(min(lower, upper), 6)

    def _summer_record_active(self):
        record = self._memory.get("summer_pv_limit", {})
        return bool(record and record.get("external") is not True)

    async def _summer_observe_limit(self, now, sample):
        """Close a pending command only after a real matching HA report."""
        record = self._memory["summer_pv_limit"]
        if not record or sample is None or record.get("external") is True:
            return
        if record.get("entity") != sample["entity"]:
            record["external"] = True
            await self._save()
            return
        value, previous, pending = sample["value"], _number(record.get("confirmed_a")), _number(record.get("pending_a"))
        superseded = _number(record.get("superseded_a"))
        if pending is not None and value == pending and sample["report"] >= (_number(record.get("pending_at")) or float("inf")):
            record["confirmed_a"] = pending
            record.pop("pending_a", None)
            record.pop("pending_at", None)
            record.pop("restore", None)
            if value == _number(record.get("baseline_a")):
                if superseded is not None:
                    # An earlier write may still arrive late. Keep ownership
                    # and the original limit until a later report settles it.
                    record["settle_until"] = now.timestamp()+120
                else:
                    self._memory["summer_pv_limit"] = {}
                self._plan_due = 0
            await self._save()
        elif superseded is not None and value == superseded:
            record["confirmed_a"] = value
            record.pop("settle_until", None)
            await self._save()
        elif value == previous == _number(record.get("baseline_a")) and pending is None and superseded is not None:
            settled = _number(record.get("settle_until"))
            if settled is not None and sample["report"] >= settled and now.timestamp() >= settled:
                self._memory["summer_pv_limit"] = {}
                await self._save()
        elif value not in (previous, pending, superseded):
            # External operator/BMS configuration changes are not silently
            # overwritten or mistaken for our independently captured limit.
            record["external"] = True
            await self._save()

    def _summer_limit_write_ok(self, now, inputs, sample, value):
        record = self._memory.get("summer_pv_limit", {})
        baseline = self._summer_saved_baseline(sample)
        if (self._stopped or self.mode != "active" or self._startup_control_issue is not None
                or self._owner_conflicts() or baseline is None or sample is None
                or not inputs.get("telemetry_valid") or not inputs.get("bms_valid")
                or record.get("pending_a") != value or not sample["minimum"] <= value <= baseline
                or sample["value"] != record.get("confirmed_a")):
            return False
        if record.get("restore") is True:
            # Restore the original static hardware limit, not a grid demand;
            # BMS and the separate live GRID cap keep their existing authority.
            return value == baseline
        request = self._summer_live_request(now, inputs, sample, baseline)
        return request is not None and value == request

    async def _summer_write_limit(self, now, sample, baseline, desired, *, restore=False):
        entity = sample["entity"]
        old = deepcopy(self._memory["summer_pv_limit"])
        previous = deepcopy(self._memory["ledger"].get(entity))
        record = {**old, "entity": entity, "baseline_a": baseline,
                  "confirmed_a": sample["value"], "pending_a": desired,
                  "pending_at": now.timestamp(), "last_at": now.timestamp(), "restore": restore}
        self._memory["summer_pv_limit"] = record
        # Own persistent journal plus the common command journal BEFORE dispatch.
        self._memory["ledger"][entity] = {"at": now.timestamp(), "a": desired, "action": "set_value"}
        try:
            await self._save()
        except Exception:
            self._memory["summer_pv_limit"] = old
            if previous is None:
                self._memory["ledger"].pop(entity, None)
            else:
                self._memory["ledger"][entity] = previous
            return False
        current = self._now()
        if not self._summer_limit_write_ok(current, self._read_inputs(current),
                                           self._summer_limit_sample(current), desired):
            # No service was sent. The old state and its journal still own the
            # register; persisted pending state is safe across a failed Store.
            self._memory["summer_pv_limit"] = old
            try:
                await self._save()
            except Exception:
                self._memory["summer_pv_limit"] = record
            return False
        await self._send_service(entity, "set_value", desired)
        # Service acceptance is not register confirmation. Only an observed
        # report can settle even when the transport raised an exception.
        prepared = deepcopy(record)
        try:
            await self._summer_observe_limit(self._now(), self._summer_limit_sample(self._now()))
        except Exception:
            self._memory["summer_pv_limit"] = prepared
        return True

    async def _summer_tick(self, now, inputs, *, restore=False):
        """Reconcile the temporary PV cap, returning True while handoff waits."""
        sample = self._summer_limit_sample(now)
        saved = deepcopy(self._memory["summer_pv_limit"])
        try:
            await self._summer_observe_limit(now, sample)
        except Exception:
            self._memory["summer_pv_limit"] = saved
            self._summer_status = {"status": "restore_wait" if saved else "unavailable"}
            return bool(saved)
        record = self._memory["summer_pv_limit"]
        if record.get("external") is True:
            # Give the operator their new limit; don't recapture in this season.
            if not self._summer_policy(now):
                self._memory["summer_pv_limit"] = {}
                try:
                    await self._save()
                except Exception:
                    self._memory["summer_pv_limit"] = record
            self._summer_status = {"status": "external_override"}
            return False
        if self.mode != "active" or self._startup_control_issue is not None or self._owner_conflicts():
            self._summer_status = {"status": "restore_wait" if record else "inactive"}
            return bool(record)
        if sample is None:
            self._summer_status = {"status": "restore_wait" if record else "unavailable"}
            return bool(record)
        baseline = self._summer_saved_baseline(sample) if record else sample["value"]
        if baseline is None or baseline <= 0 or baseline > self._catalog_battery_cap():
            self._summer_status = {"status": "restore_wait" if record else "unavailable"}
            return bool(record)
        desired = None if restore else self._summer_live_request(now, inputs, sample, baseline)
        releasing = desired is None or desired >= baseline
        if releasing:
            desired = baseline
        if record.get("settle_until") is not None and sample["value"] == baseline:
            self._summer_status = {"status": "restore_wait", "baseline_a": baseline, "read_a": sample["value"]}
            return True
        if record.get("pending_a") is not None:
            pending, at = _number(record.get("pending_a")), _number(record.get("pending_at"))
            if (releasing and pending != baseline and at is not None and now.timestamp()-at >= 60
                    and sample["report"] >= at+60 and sample["value"] == record.get("confirmed_a")):
                # A restore may supersede an unacknowledged lower cap. Retain
                # the possible late value and confirm the original cap again.
                record["superseded_a"] = pending
                await self._summer_write_limit(now, sample, baseline, baseline, restore=True)
                self._summer_status = {"status": "restore_wait", "baseline_a": baseline,
                                       "requested_a": baseline, "read_a": sample["value"]}
                return self._summer_record_active()
            if (pending == desired and at is not None and
                    now.timestamp()-at >= 60 and sample["report"] >= at+60
                    and sample["value"] == record.get("confirmed_a")):
                await self._summer_write_limit(now, sample, baseline, desired, restore=releasing)
                if self._memory["summer_pv_limit"].get("pending_a") is None:
                    self._summer_status = {"status": "inactive" if releasing else "active",
                                           "baseline_a": baseline,
                                           "read_a": self._summer_limit_sample(self._now())["value"]}
                    return False
            self._summer_status = {"status": "restore_wait" if releasing else "readback_wait",
                                   "baseline_a": baseline, "requested_a": record.get("pending_a"),
                                   "read_a": sample["value"]}
            return releasing
        if desired == sample["value"]:
            if releasing and record and record.get("superseded_a") is None:
                self._memory["summer_pv_limit"] = {}
                try:
                    await self._save()
                except Exception:
                    self._memory["summer_pv_limit"] = record
                    self._summer_status = {"status": "restore_wait", "baseline_a": baseline, "read_a": sample["value"]}
                    return True
            self._summer_status = {"status": "inactive" if releasing else "active",
                                   "baseline_a": baseline, "read_a": sample["value"]}
            return False
        # Restore immediately when the reserve/season/ownership path requires
        # it. Ordinary changes are rate-limited to avoid register chatter.
        last = _number(record.get("last_at"))
        if not releasing and last is not None and now.timestamp()-last < 60:
            self._summer_status = {"status": "active", "baseline_a": baseline, "read_a": sample["value"]}
            return False
        sent = await self._summer_write_limit(now, sample, baseline, desired, restore=releasing)
        current = self._summer_limit_sample(self._now())
        self._summer_status = {"status": "restore_wait" if releasing and self._summer_record_active() else
                               "readback_wait" if self._memory["summer_pv_limit"].get("pending_a") is not None else
                               "inactive" if releasing or not sent and not self._summer_record_active() else "active",
                               "baseline_a": baseline, "requested_a": desired,
                               "read_a": current["value"] if current else None}
        return releasing and self._summer_record_active()

    def _observation_grid_limit(self, now):
        source = self._sources["max_charge_current_number"]
        destination = self._sources["grid_current_number"]
        raw = self._measurement("max_charge_current_number", now, unit="A", low=0, high=1000, exact=True)
        state = self._state("grid_current_number")
        if source == destination or raw is None or raw <= 0 or state is None:
            return None
        if self._measurement("grid_current_number", now, unit="A", low=0, high=1000, exact=True) is None:
            return None
        minimum, maximum = (_number(state.attributes.get(key)) for key in ("min", "max"))
        step = _number(state.attributes.get("step")) or 1
        if minimum is None or maximum is None or step <= 0:
            return None
        # Hand off the configured Deye limit without an artificial percentage.
        target = min(raw, maximum)
        limit = round(minimum + math.floor((target - minimum) / step + 1e-9) * step, 6)
        return limit if 0 < limit <= maximum and limit >= minimum else None

    async def _service(self, entity_id, action, value=None, *, reconciliation_key=None):
        if (self._memory["cvl_journal"] and not cvl.ready(self)
                and ((action == "turn_on" and entity_id in {self._sources.get(f"tou_gc_{i}") for i in range(1, 7)})
                     or (action == "set_value" and entity_id == self._sources.get("grid_current_number")
                         and value is not None and value > 0))):
            return False
        if reconciliation_key is not None:
            now = self._now()
            wanted = self._expected_hardware_settings().get(reconciliation_key)
            if (wanted is None or entity_id != self._sources.get(reconciliation_key)
                    or action != _HARDWARE_SETTINGS[reconciliation_key][1]
                    or ("on" if action == "turn_on" else value) != wanted
                    or (self._memory["top_balance"] and self._memory["top_balance"].get("settings_hold") is not True)
                    or not self._reconciliation_ready(now)
                    or not self._setting_is_writable(reconciliation_key, wanted, now)):
                return False
            return await self._send_service(entity_id, action, value)
        if action == "set_value" and entity_id == self._sources.get("battery_low_soc"):
            # An explicit reserve save has its own journal and confirmation.
            # Recheck the request and ownership after recording the attempt.
            guard = self._memory["reserve_write_guard"]
            if (self._stopped or self._memory["top_balance"] or self._owner_conflicts()
                    or guard.get("confirmed") is not False or value is None
                    or guard.get("target") != value
                    or guard.get("target") not in self.reserve_write_choices()):
                return False
            return await self._send_service(entity_id, action, value)
        if action == "select_option" and entity_id.startswith("select.") and entity_id == self._sources.get("work_mode"):
            # Recheck ownership after journaling. This explicit configuration
            # write is the only select action permitted while observing.
            state = self._state("work_mode")
            if (self._stopped or self.mode != "shadow" or self._memory["top_balance"] or self._owner_conflicts()
                    or value not in _TOPOLOGY_WORK_MODES.values() or state is None or state.state in _BAD
                    or state.attributes.get("restored", False) or value not in state.attributes.get("options", [])):
                return False
            return await self._send_service(entity_id, action, value)
        if self._startup_control_issue is not None:
            return False
        if (self._soc_lower_bound() is None and entity_id != self._sources["grid_current_number"]
                and action != "turn_off"):
            self._last_error = "battery_low_soc_unavailable"
            return False
        conflicts = self._owner_conflicts()
        if conflicts and self.mode == "active":
            self._memory["mode"] = "shadow"
            self._record_mode_intent("shadow", "ownership_conflict")
            self._last_error = "ownership_conflict"
            try:
                await self._save()
            except Exception:
                self._last_error = "ownership_conflict_store_failed"
            return False
        if self._stopped or self.mode != "active" or conflicts:
            return False
        # No await is allowed between these current-state checks and dispatch.
        # A slow Store/recorder call may have crossed a tariff boundary or a
        # BMS permission update since the caller calculated its request.
        now = self._now()
        inputs = self._read_inputs(now)
        if entity_id == self._sources["grid_current_number"] and (self._current_grid_attempt or {}).get("handoff"):
            # This one write transfers the configured limit to the user. Recheck
            # the physical limit after journaling, independently of tariff demand.
            if (action == "set_value" and not self._memory["top_balance"]
                    and not self._summer_record_active()
                    and value == self._observation_grid_limit(now)):
                return await self._send_service(entity_id, action, value)
            self._last_error = "observation_grid_limit_unavailable"
            return False
        if session := self._memory["top_balance"]:
            if self._top_balance_allows(session, inputs, now, entity_id, action, value):
                return await self._send_service(entity_id, action, value)
            return False
        winter, night, afternoon, _, active_slot = self._window(now)
        target, emergency, _ = self._target(now)
        floor = self._effective_min_soc()
        fast = self._fast_target_charge(now)
        allowed = (night or afternoon) and self._tariff_control_ok(now) and (winter or emergency or fast or
                   inputs["soc"] is not None and inputs["soc"] < floor)
        live_grid = self._grid_input(inputs, now, target, emergency)
        cap = calculate_grid_charge_cap(live_grid)
        live_need = calculate_grid_charge_demand(live_grid)["need_a"]
        rounded_need = math.ceil(live_need / QUANTUM_A) * QUANTUM_A
        taper = tapering(live_grid)
        hardware_target = self._charge_slot_soc(target, now, emergency)
        if entity_id == self._sources["grid_current_number"] and value > 0:
            if self._summer_record_active():
                return False  # Restore and confirm the independent total-current ceiling first.
            # Even a correct HH:MM cannot authorize charging with a future
            # or restored report. Protective zero and manual handoff stay independent.
            if not self._clocks_ok(now):
                self._last_error = "last_moment_tariff_program_guard"
                return False
            if self._real_tariff():
                slot_switch = self._state(f"tou_gc_{active_slot}")
                if (slot_switch is None or slot_switch.state != "on" or slot_switch.attributes.get("restored", False)
                        or self._tou_defaults_pending(self._tou_program(now), now)
                        or self._custom_g11(now) and not self._g11_rows_match(self._tou_program(now), now)):
                    return False
            context = self._current_grid_attempt
            available_power = (context is not None and context.get("available_power_at_proposal") is True
                               and charge_at_available_power(live_grid))
            if (context is not None and context.get("available_power_at_proposal") and not available_power
                    and inputs["current_a"] is not None and value - inputs["current_a"] > MAX_STEP_A):
                # Losing the active charge before dispatch cannot authorize a
                # cap-based jump from the newly read current.
                self._last_error = "last_moment_dispatch_guard"
                return False
            if (live_need <= 0 and not taper or inputs["current_a"] is not None
                    and value > inputs["current_a"] and value > rounded_need):
                self._last_error = "last_moment_charge_need_guard"
                return False
            if (context is not None and not context["ordinary"]
                    and value > self._current_intent_ceiling(inputs,
                        self._dispatch_history(now, own_attempt=context))):
                # A reduction prepared before Store must not become an
                # unthrottled increase after either a new register report or
                # a lower potentially sent command. Own PREPARED is excluded.
                self._last_error = "last_moment_safety_direction_guard"
                return False
            if context is not None and context["ordinary"]:
                if (context.get("positive_deadline") is not None and
                        context["positive_deadline"] != live_grid["policy_deadline"]):
                    self._last_error = "last_moment_initial_window_guard"
                    return False
                if (context.get("initial_start") is True and
                        (inputs["current_a"] != 0 or context.get("initial_deadline") != live_grid["policy_deadline"])):
                    self._last_error = "last_moment_initial_start_guard"
                    return False
                delta = abs(value - inputs["current_a"]) if inputs["current_a"] is not None else None
                starting_small = inputs["current_a"] == 0 and value > 0
                # A non-quantized inverter setting may need a smaller first
                # downward step to reach the 5 A grid. Only a live target
                # taper can bypass the ordinary deadband, never an increase.
                taper_step = taper and not fast and inputs["current_a"] is not None and value < inputs["current_a"]
                if (not self._ordinary_dispatch_ready(now, own_attempt=context, fast=available_power)
                        or inputs["current_a"] is None
                        or not (starting_small or taper_step or ordinary_change_material(
                            inputs["current_a"], value, at_available_power=available_power))
                        or delta > MAX_STEP_A and not (available_power and value > inputs["current_a"])
                        or value >= QUANTUM_A and value % QUANTUM_A != 0
                        or self._memory["current_policy"].get("stopped", True) and not taper
                        or not self._current_policy_ready(now)):
                    self._last_error = "last_moment_dispatch_guard"
                    return False
            if inputs["current_a"] is not None and value > inputs["current_a"]:
                if (self._dynamic_peak_reserve() or self._flat_tariff(now)) and not self._tariff_gc_slot_ready(now, active_slot):
                    return False
                if value > calculate_grid_charge_increase_cap(live_grid)["increase_cap_a"]:
                    self._last_error = "last_moment_grid_step_guard"
                    return False
            reducing_safely = (inputs["current_a"] is not None and 0 < value < inputs["current_a"]
                               and cap["grid_within_limits"] and value <= cap["hard_current_cap_a"])
            if not (allowed and inputs["soc_valid"] and inputs["telemetry_valid"] and
                    inputs["soc"] < (hardware_target if taper else target) and self._hardware_modes_ok()
                    and (value <= cap["cap_a"] or reducing_safely)):
                self._last_error = "last_moment_current_guard"
                return False
        if action == "turn_on":
            if self._real_tariff():
                slot = next((i for i in range(1, 7) if entity_id == self._sources[f"tou_gc_{i}"]), None)
                program = self._tou_program(now)
                if (self._tou_defaults_pending(program, now) and any(
                        row["slot"] == slot and row["grid_charge_allowed"] is True for row in program["rows"])
                        and self._hardware_modes_ok() and self._clocks_ok(now)
                        and self._tou_zero_readback(inputs, now)
                        and (not self._custom_g11(now) or self._g11_rows_match(program, now, switches=False))):
                    return await self._send_service(entity_id, action, value)
                if not self._tariff_gc_slot_ready(now, slot):
                    return False
                if self._zero_current_gc_ready(inputs, live_grid, now, slot):
                    return await self._send_service(entity_id, action, value)
                if (slot != active_slot and live_grid["ordinary_history_known"] and cap["telemetry_ok"]
                        and cap["grid_within_limits"] and inputs["current_a"] is not None
                        and inputs["current_a"] <= cap["hard_current_cap_a"]
                        and (live_grid["pending_current_a"] is None
                             or live_grid["pending_current_a"] <= cap["hard_current_cap_a"])):
                    return await self._send_service(entity_id, action, value)
            if self._memory["current_policy"].get("stopped", True):
                return False
            requested = self._memory["ledger"].get(self._sources["grid_current_number"], {}).get("a", 0)
            setting = self._measurement(f"tou_soc_{active_slot}", now, unit="%", low=0, high=100)
            rows = self._tou_program(now).get("rows", [])
            expected_time = rows[active_slot - 1].get("time") if len(rows) == 6 else None
            clock = self._state(f"tou_time_{active_slot}")
            starting = self._grid_input(inputs, now, target, emergency)
            starting["current_a"] = 0
            start_cap = calculate_grid_charge_increase_cap(starting)["increase_cap_a"]
            pending = starting["pending_current_a"]
            if not (starting["ordinary_history_known"] and self._current_policy_ready(now) and
                    entity_id == self._sources[f"tou_gc_{active_slot}"] and self._slot_charge_eligible(now, active_slot)
                    and allowed and self._hardware_modes_ok() and self._clocks_ok(now) and inputs["soc_valid"]
                    and inputs["soc"] < target and
                    live_need > 0 and requested <= rounded_need and
                    self._settled_grid(inputs, now, requested) and requested <= cap["cap_a"] and requested <= start_cap
                    and (pending is None or pending <= start_cap) and
                    self._tou_soc_matches(setting, hardware_target) and
                    clock is not None and clock.state == expected_time):
                self._last_error = "last_moment_gc_guard"
                return False
        if entity_id in [self._sources[f"tou_soc_{slot}"] for slot in range(1, 7)]:
            if value < floor or value > self._options["grid_max_soc_percent"] or not self._hardware_modes_ok():
                return False
            if self._custom_g11(now):
                program = self._tou_program(now)
                row = next((r for r in program.get("rows", []) if self._sources[f"tou_soc_{r['slot']}"] == entity_id), None)
                if (row is None or row["soc"] != value or not self._clocks_ok(now)
                        or not self._reconciliation_ready(now)):
                    return False
        if entity_id in [self._sources[f"tou_time_{slot}"] for slot in range(1, 7)]:
            if not self._tou_clock_write_allowed(inputs, now, entity_id, value):
                self._last_error = "last_moment_tariff_program_guard"
                return False
        return await self._send_service(entity_id, action, value)

    async def _send_service(self, entity_id, action, value):
        # The final common actuator boundary also protects explicit settings
        # and a stale active intent. Config completeness is not a forecast.
        if self._setup_parameter_issues(self._now()) or (self.mode == "shadow" and self._setup_defer_configuration_write()):
            return False
        domain = entity_id.split(".", 1)[0]
        data = {"entity_id": entity_id}
        if value is not None:
            data[{"time": "time", "select": "option"}.get(domain, "value")] = value
        try:
            current_attempt = self._current_grid_attempt if entity_id == self._sources["grid_current_number"] else None
            if current_attempt is not None:
                current_attempt.update(outcome="uncertain", dispatch_at=self._now().timestamp())
                if current_attempt.get("positive_deadline") is not None:
                    self._memory["initial_charge_window"] = {"version": 1,
                        "deadline": current_attempt["positive_deadline"],
                        "at": current_attempt["dispatch_at"], "id": current_attempt["id"], "spent": True}
                    self._memory["current_policy"]["initial_started"] = True
            await asyncio.wait_for(self.hass.services.async_call(
                domain, action, data, blocking=True), timeout=10)
            if current_attempt is not None:
                current_attempt["outcome"] = "accepted"
            return True
        except Exception as error:  # The persisted attempt survives transport failure.
            self._last_error = f"command_failed:{type(error).__name__}"
            if self._memory["cvl_journal"]:
                await cvl.restore(self)
            return False

    async def _attempt(self, entity_id, action, value, now_ts, *, cooldown, force=False, current_attempt=None,
                       reconciliation_key=None, clock_snapshot=None):
        old = self._memory["ledger"].get(entity_id, {})
        if not isinstance(old, dict):
            self._last_error = "invalid_attempt_ledger"
            return False
        attempted, previous = _number(old.get("at")), old.get("a")
        if attempted is not None:
            if attempted > now_ts:
                if force and value == 0 and entity_id == self._sources["grid_current_number"]:
                    attempted = None  # An invalid clock must not delay a stricter zero.
                else:
                    self._last_error = "future_attempt_ledger"
                    return False
        if attempted is not None:
            # Even safety retries must not flood the device with an identical
            # unacknowledged command. Ordinary writes have their own cooldown.
            identical = previous == value and old.get("action") == action
            if now_ts - attempted < (10 if force and identical else cooldown if not force else 0):
                return False
        if current_attempt is not None:
            previous = current_attempt["previous"]
            self._memory["grid_dispatch"] = {
                "id": current_attempt["id"], "outcome": "prepared", "attempt_at": now_ts,
                "possible_at": now_ts, "possible_a": value,
                "previous_possible_at": previous.get("possible_at"),
                "previous_possible_a": previous.get("possible_a"),
                "unconfirmed_upper_a": max(value, previous.get("upper_a") or 0),
                "previous_upper_a": previous.get("upper_a"),
                "initial_start": current_attempt.get("initial_start", False),
                "initial_deadline": current_attempt.get("initial_deadline"),
                "positive_deadline": current_attempt.get("positive_deadline"),
                "not_sent_at": previous.get("not_sent_at")}
            self._set_ordinary_positive_history(self._memory["grid_dispatch"],
                known=previous.get("known") is True and previous.get("ordinary_positive_known") is True,
                kind="ordinary" if current_attempt["ordinary"] else "safety",
                at=now_ts if current_attempt["ordinary"] else previous.get("ordinary_positive_at"),
                previous=previous.get("ordinary_positive_at"))
            current_attempt.update(prepared=True, prepared_at=now_ts,
                                   prepared_record=deepcopy(self._memory["grid_dispatch"]))
        self._memory["ledger"][entity_id] = {"at": now_ts, "a": value, "action": action}
        try:
            await self._save()  # Mandatory durable journal BEFORE every command.
        except Exception:
            self._last_error = "attempt_store_failed"
            return False
        # A saved clock attempt is not permission to execute a stale plan.
        # This guard also applies to the TOP BALANCE maintenance path.
        if clock_snapshot is not None:
            now = self._now()
            observed = self._observed_clocks(now)
            if observed is None and self._clock_repair_authority == clock_snapshot:
                raw = self._clock_values(now, fresh=True)
                observed = raw[0] if raw is not None else None
            if observed != clock_snapshot:
                self._last_error = "last_moment_tariff_program_guard"
                return False
        if reconciliation_key is not None:
            return await self._service(entity_id, action, value, reconciliation_key=reconciliation_key)
        return await self._service(entity_id, action, value)

    def _observe_reduction_readback(self, inputs):
        chain = self._grid_reduction_chain
        if chain is None:
            return
        state = self._state("grid_current_number")
        report = _stamp(getattr(state, "last_reported", None) or getattr(state, "last_updated", None))
        current = inputs["current_a"]
        if (current is not None and 0 <= current <= chain["to_a"]
                and report is not None and report >= chain["attempt_at"]):
            # A register read confirms the requested setting, never physical
            # battery current. Only this observation closes the timed chain.
            self._grid_reduction_chain = None
            self._pending_grid_reduction = None

    async def _grid_attempt(self, value, now_ts, *, force=False, reason=None, top_balance=False, handoff=False):
        value = value if handoff else int(value)
        now = self._now()
        self._observe_charge_stop(now)
        before = self._read_inputs(now)
        if reason == "hardware_mode_mismatch":
            before["mode_issues"] = self._hardware_mode_issues()
        history = self._dispatch_history(now)
        self._command_readback(before, now, history)
        self._observe_reduction_readback(before)
        if force and value > 0 and value > self._current_intent_ceiling(before, history):
            self._last_error = "safety_current_intent_guard"
            self._command_suppressed(value, "safety", "safety_current_intent_guard")
            return False
        duplicate = self._grid_duplicate_hold(value, before, now, history)
        if duplicate is not None:
            self._command_suppressed(value, "safety" if force or value == 0 else "ordinary", duplicate)
            return False
        chain = self._grid_reduction_chain
        old_ledger = deepcopy(self._memory["ledger"].get(self._sources["grid_current_number"], {}))
        ordinary = value > 0 and not force and not handoff
        target, emergency, _ = self._target(now)
        initial_grid = self._grid_input(before, now, target, emergency)
        ready = (self._top_balance_dispatch_ready(before, now) if top_balance
                 else self._ordinary_dispatch_ready(now, fast=charge_at_available_power(initial_grid))) if ordinary else True
        if not ready:
            self._command_suppressed(value, "ordinary", "ordinary_dispatch_wait")
            return False
        if value == 0 and reason == "window_or_policy_blocked":
            if not before["soc_valid"]:
                reason = "telemetry_invalid"
            elif not initial_grid["cheap_window"]:
                reason = "tariff_window_closed" if self._tou_program(now).get("valid") else "invalid_tariff_configuration"
            elif not initial_grid["winter"] and not initial_grid["emergency_allowed"]:
                reason = "summer_charge_not_needed"
        initial = ordinary and not top_balance and before["current_a"] == 0 and not self._initial_window_started(now)
        context = {"id": uuid4().hex, "ordinary": ordinary, "outcome": "not_sent", "prepared": False,
                   "previous": history, "handoff": handoff,
                   "available_power_at_proposal": ordinary and charge_at_available_power(initial_grid),
                   "initial_start": initial, "initial_permission": initial_dispatch_ready(initial_grid),
                   "initial_deadline": initial_grid["policy_deadline"] if initial else None,
                   "positive_deadline": initial_grid["policy_deadline"] if value > 0 and initial_grid["cheap_window"] and not top_balance and not handoff else None}
        if value == 0 and top_balance:
            session = self._memory["top_balance"]
            if session.get("enabled") is True and ("charge_confirmed_at" in session or "charge_request" in session):
                await self._top_balance_hold_taper(session, before["current_a"])
        if value <= 0:
            self._pending_grid_reduction = None
        self._current_grid_attempt = context
        try:
            accepted = await self._attempt(self._sources["grid_current_number"], "set_value", value,
                                           now_ts, cooldown=0 if top_balance and ordinary and before["current_a"] == 0 else 10,
                                           force=force, current_attempt=context)
        finally:
            self._current_grid_attempt = None
        if context["prepared"]:
            controlled_reason = reason if isinstance(reason, str) and re.fullmatch(r"[a-z][a-z0-9_]{0,79}", reason) else (
                "ordinary_current" if ordinary else "protective_current")
            self._command_attempt_finished(value, context, controlled_reason)
            if value == 0 and (before["current_a"] != 0 or (history.get("upper_a") or 0) > 0):
                self._remember_charge_stop(before, now, controlled_reason, "setpoint", context["outcome"],
                                           at=context.get("dispatch_at", context["prepared_at"]),
                                           retry=history.get("possible_a") == 0)
        else:
            self._command_suppressed(value, "ordinary" if ordinary else "safety", "attempt_cooldown_or_ledger")
        state = self._memory["grid_dispatch"]
        if context["prepared"] and state == context.get("prepared_record"):
            state["outcome"] = context["outcome"]
            if context["outcome"] == "not_sent":
                state.update(possible_at=context["previous"].get("possible_at"),
                             possible_a=context["previous"].get("possible_a"),
                             unconfirmed_upper_a=context["previous"].get("upper_a"), not_sent_at=self._now().timestamp())
            else:
                state.update(possible_at=context["dispatch_at"], possible_a=value)
                if top_balance:
                    session = self._memory["top_balance"]
                    if value == 0:
                        session.pop("charge_request", None)
                        session.pop("continue_charge", None)
                    elif "charge_confirmed_at" not in session and (
                            before["current_a"] == 0 or "charge_request" in session):
                        # Journal a new start or a change to an already adopted
                        # current, so later reports must match the latest intent.
                        session["charge_request"] = {"at": context["dispatch_at"], "a": value}
            previous_ordinary = context["previous"].get("ordinary_positive_at")
            self._set_ordinary_positive_history(state,
                known=context["previous"].get("known") is True and
                      context["previous"].get("ordinary_positive_known") is True,
                kind="ordinary" if context["ordinary"] else "safety",
                at=context["dispatch_at"] if context["ordinary"] and context["outcome"] != "not_sent"
                   else previous_ordinary, previous=previous_ordinary)
            try:
                await self._save()
            except Exception:
                # The durable prepared record remains conservative on restart.
                self._last_error = "grid_outcome_store_failed"
        ledger = self._memory["ledger"].get(self._sources["grid_current_number"], {})
        if accepted:
            current = before["current_a"]
            unexpected = (chain is not None and current is not None
                          and current > chain["last_observed_a"] + .01)
            if chain is not None:
                chain.update(to_a=value, attempt_at=ledger.get("at"))
            if (before["grid_charge_balanced"] is True and current is not None
                    and 0 < value < current and not unexpected):
                if chain is None:
                    chain = {"started_at": context.get("dispatch_at", self._now().timestamp()), "to_a": value,
                             "attempt_at": ledger.get("at"), "last_observed_a": current}
                    self._grid_reduction_chain = chain
                self._pending_grid_reduction = {
                    "from_a": current, "to_a": value, "last_observed_a": current,
                    "started_at": chain["started_at"], "attempt_at": ledger.get("at"),
                }
            else:
                self._pending_grid_reduction = None
        elif ledger != old_ledger:
            # A durable attempt alone proves nothing about dispatch success.
            # Keep the independent chain clock: failure is not readback ACK.
            self._pending_grid_reduction = None
        return accepted

    async def _gc(self, slot, enabled, *, reason="grid_charge_disabled"):
        key = f"tou_gc_{slot}"
        state = self._state(key)
        wanted = "on" if enabled else "off"
        if state is None or state.state == wanted:
            return
        now = self._now()
        before = None
        if not enabled and slot == self._window(now)[4] and state.state == "on":
            current = self._measurement("grid_current_number", now, unit="A", low=0, high=1000)
            if current is None or current > 0:
                before = self._read_inputs(now)
                if reason == "hardware_mode_mismatch":
                    before["mode_issues"] = self._hardware_mode_issues()
        accepted = await self._attempt(self._sources[key], "turn_on" if enabled else "turn_off", None,
                                       now.timestamp(), cooldown=10, force=not enabled)
        if before is not None and accepted:
            self._remember_charge_stop(before, now, reason, "grid_charge", "accepted")

    async def _disable_gc(self, *, reason="grid_charge_disabled", confirmed_only=False):
        for slot in range(1, 7):
            if confirmed_only and self._setting_observation(f"tou_gc_{slot}", self._now())[0] != "on":
                continue
            await self._gc(slot, False, reason=reason)

    async def _repair_floor(self, now):
        if self._custom_g11(now):
            # The custom transition verifies each slot's own effective floor;
            # a discharge slot is not the common tariff reserve.
            return
        floor = self._effective_min_soc()
        for slot in range(1, 7):
            key = f"tou_soc_{slot}"
            value = self._measurement(key, now, unit="%", low=0, high=100)
            if value is not None and value < floor:
                await self._attempt(self._sources[key], "set_value", floor, now.timestamp(),
                                    cooldown=600, force=True)
        # Protected slots are restored before selecting or persisting any plan.
        protected = ([row["slot"] for row in self._tou_program(now).get("rows", [])
                      if row["grid_charge_allowed"] is not True] if self._real_tariff() else (3, 5))
        for slot in protected:
            if not self._real_tariff():
                await self._gc(slot, False)
            key = f"tou_soc_{slot}"
            value = self._measurement(key, now, unit="%", low=0, high=100)
            if value is not None and abs(value - floor) >= 2:
                await self._attempt(self._sources[key], "set_value", floor,
                                    now.timestamp(), cooldown=600)

    def _real_tariff(self):
        return self._options.get("tariff_profile", "legacy_g13") != "legacy_g13"

    def _tariff_context(self, now):
        key = (self._options.get("tariff_profile"), self._options.get("tariff_clock_basis"),
               self._options.get("tariff_contract_confirmed"), self._tariff_clock_explicit, annual_validity_revision(), int(now.timestamp()) // 60)
        if self._tariff_runtime_cache.get("key") != key:
            self._tariff_runtime_cache = {"key": key, "context": tariff_context(now, self._calendar_options())}
        return self._tariff_runtime_cache["context"]

    def _calendar_options(self):
        if self._real_tariff() and not self._tariff_clock_explicit:
            return {k: v for k, v in self._options.items() if k != "tariff_clock_basis"}
        return self._options

    def _g11_selected(self, now):
        profile = self._options.get("tariff_profile")
        if profile == G11_PROFILE:
            return True
        meta = self._tariff_context(now).get("metadata", {}) if self._real_tariff() else {}
        return meta.get("tariff") == "G11" and meta.get("default_zone") == "flat"

    def _custom_g11(self, now):
        return self._options.get("g11_schedule") is not None and self._g11_selected(now)

    def _g11_rows_match(self, program, now, *, switches=True):
        if program.get("valid") is not True or len(program.get("rows", [])) != 6 or not self._clocks_ok(now):
            return False
        for row in program["rows"]:
            slot = row["slot"]
            value = self._measurement(f"tou_soc_{slot}", now, unit="%", low=0, high=100)
            if not self._tou_soc_matches(value, row["soc"]):
                return False
            if switches and self._setting_observation(f"tou_gc_{slot}", now)[0] != ("on" if row["grid_charge_allowed"] else "off"):
                return False
        return True

    def _g11_schedule_status(self, now):
        if not self._g11_selected(now):
            return {"available": False}
        enabled = self._custom_g11(now)
        program = self._tou_program(now) if enabled else {}
        matching = enabled and self._g11_rows_match(program, now)
        pending = enabled and (not matching or self._tou_defaults_pending(program, now))
        readback = [{"slot": i, "time": self._setting_observation(f"tou_time_{i}", now)[0],
                     "soc": self._measurement(f"tou_soc_{i}", now, unit="%", low=0, high=100),
                     "grid_charge": self._setting_observation(f"tou_gc_{i}", now)[0]} for i in range(1, 7)] if enabled else []
        return {"available": True, "configured": enabled, "valid": self._flat_tariff(now),
                "confirmed": bool(matching and not pending), "readback_matching": bool(matching), "readback": readback,
                "status": ("unconfigured" if not enabled else "invalid" if not program.get("valid") else
                           "top_balance" if self._memory["top_balance"] else "confirmed" if not pending else
                           "waiting_for_control" if self.mode != "active" else "pending"),
                "program": deepcopy(program)}

    def _tou_program(self, now):
        if self._custom_g11(now):
            if not self._flat_tariff(now):
                return {"valid": False, "issue": "invalid_tariff_configuration", "rows": [], "custom_g11": True}
            floor, ceiling = self._effective_min_soc(), self._options["grid_max_soc_percent"]
            key = (int(now.timestamp())//60, floor, ceiling, json.dumps(self._options["g11_schedule"], sort_keys=True))
            if self._tariff_runtime_cache.get("g11_key") != key:
                self._tariff_runtime_cache.update(g11_key=key, g11_program=compile_schedule(
                    self._options["g11_schedule"], now.astimezone(_TZ), floor, ceiling))
            return self._tariff_runtime_cache["g11_program"]
        if self._real_tariff():
            self._tariff_context(now)
            if "program" not in self._tariff_runtime_cache:
                self._tariff_runtime_cache["program"] = physical_tariff_tou(now, self._calendar_options())
            return self._tariff_runtime_cache["program"]
        winter = now.month in (10, 11, 12, 1, 2, 3)
        clocks = ("00:00:00", "04:00:00", "07:00:00", "13:00:00",
                  "16:00:00" if winter else "19:00:00", "21:00:00" if winter else "22:00:00")
        return {"valid": True, "rows": [dict(slot=i, time=clock, grid_charge_allowed=i not in (3, 5))
                                         for i, clock in enumerate(clocks, 1)]}

    def _tou_defaults_signature(self, program):
        rows = [(row["time"], row["grid_charge_allowed"], row.get("soc")) if program.get("custom_g11")
                else (row["time"], row["grid_charge_allowed"]) for row in program["rows"]]
        return json.dumps([self._options.get("_tariff_save_id"), self._options.get("tariff_profile"),
                           program.get("template_season"), rows])

    def _tou_defaults_pending(self, program, now):
        if program.get("valid") is not True:
            return False
        prior = self._memory["applied_tou_defaults"].get("signature")
        return (prior != self._tou_defaults_signature(program) if prior is not None else
                bool(self._options.get("_tariff_save_id")) or not self._clocks_ok(now))

    def _watch_tou_settings(self, program, now, *, detect, detect_switches=False, owned_slots=()):
        changes = []
        for row in program.get("rows", []):
            slot = row["slot"]
            changes.append(self._watch_setting(f"tou_time_{slot}", row["time"], now, detect=detect))
            allowed = row["grid_charge_allowed"]
            # Legacy slots can be armed dynamically. Only its protected slots
            # have a fixed switch target that can be compared with the setup.
            if slot not in owned_slots and (self._real_tariff() or not allowed):
                changes.append(self._watch_setting(f"tou_gc_{slot}", "on" if allowed else "off",
                                                   now, detect=detect_switches))
        return any(changes)

    def _tou_switch_mismatches(self, program, *, include_unknown=True):
        mismatches = []
        for row in program.get("rows", []):
            slot = row["slot"]
            state = self._state(f"tou_gc_{slot}")
            value = None if state is None or state.attributes.get("restored", False) else state.state
            if value not in ("on", "off"):
                if include_unknown:
                    mismatches.append({"slot": slot, "expected": row["grid_charge_allowed"], "actual": None})
            elif (value == "on") != row["grid_charge_allowed"]:
                mismatches.append({"slot": slot, "expected": row["grid_charge_allowed"], "actual": value == "on"})
        return mismatches

    def _inactive_tariff_switch_allowed(self, inputs, now, session, entity, action):
        if (not self._real_tariff() or not self._reconciliation_authorized(now)
                or not inputs["telemetry_valid"] or not self._hardware_modes_ok() or not self._clocks_ok(now)):
            return False
        active_slot = self._window(now)[4]
        row = next((row for row in self._tou_program(now)["rows"]
                    if self._sources[f"tou_gc_{row['slot']}"] == entity), None)
        if (row is None or row["slot"] in (active_slot, session["slot"])
                or action != ("turn_on" if row["grid_charge_allowed"] else "turn_off")
                or not entity.startswith("switch.") or sum(e == entity for e in self._sources.values()) != 1):
            return False
        current_switch, _ = self._setting_observation(f"tou_gc_{row['slot']}", now)
        if current_switch != ("off" if action == "turn_on" else "on"):
            return False
        if action == "turn_off" or self._tou_zero_readback(inputs, now):
            return True
        grid = self._grid_input(inputs, now, session["target"], True)
        cap = calculate_grid_charge_cap(grid)
        # A nonzero setting may be kept only when an inactive slot already
        # has the correct reserve and both the read and pending amps are safe.
        return (self._tariff_gc_slot_ready(now, row["slot"]) and grid["ordinary_history_known"]
                and cap["grid_within_limits"] and inputs["current_a"] is not None
                and inputs["current_a"] <= cap["hard_current_cap_a"]
                and (grid["pending_current_a"] or 0) <= cap["hard_current_cap_a"])

    def _tariff_control_ok(self, now):
        return not self._real_tariff() or (self._tariff_context(now).get("valid") is True
                                           and self._tou_program(now).get("valid") is True)

    def _slot_charge_eligible(self, now, slot):
        return any(row["slot"] == slot and row["grid_charge_allowed"] is True
                   for row in self._tou_program(now).get("rows", []))

    def _fast_target_charge(self, now):
        local = now.astimezone(_TZ)
        if not self._real_tariff():
            return False
        _, cheap, _, _, _ = self._window(now)
        if self._custom_g11(now):
            return cheap
        # Confirmed tariff permission comes first. The extra delivery window is
        # specific to the winter G13 preparation for the 16:00 peak.
        # The reserve ramp does not extend the operator's fast-charge window.
        winter_g13_afternoon = (local.month in (10, 11, 12, 1, 2, 3) and 13 <= local.hour < 16
                                and self._options.get("tariff_profile") == "tauron_g13_2026")
        return cheap and (local.hour >= 21 or local.hour < 7 or winter_g13_afternoon)

    def _dynamic_peak_reserve(self):
        return self._options.get("tariff_profile") in DYNAMIC_RESERVE_PROFILES

    def _flat_tariff(self, now):
        context = self._tariff_context(now) if self._real_tariff() else {}
        return (context.get("valid") is True
                and context.get("metadata", {}).get("default_zone") == "flat")

    def _charge_slot_soc(self, target, now=None, emergency=False):
        if self._dynamic_peak_reserve():
            return target
        now = now or self._now()
        if self._custom_g11(now):
            program = self._tou_program(now)
            return program["rows"][program["active_slot"]-1]["soc"] if program.get("valid") else self._effective_min_soc()
        if self._flat_tariff(now):
            # All six padded G11 slots form one continuous tariff window.
            # Hold the selected plan reserve while ordinary charging is
            # permitted; when using the battery without a charge requirement,
            # restore the effective reserve. A maximum is not a discharge floor.
            winter, cheap, _, _, _ = self._window(now)
            return (min(target, self._options["grid_max_soc_percent"])
                    if cheap and (winter or emergency or self._fast_target_charge(now))
                    else self._effective_min_soc())
        return self._options["grid_max_soc_percent"]

    def _tou_soc_matches(self, observed, expected):
        exact = self._dynamic_peak_reserve() or self._flat_tariff(self._now())
        return observed is not None and abs(observed - expected) < (0.01 if exact else 2)

    def _dynamic_slot_reserve(self, now, row, active_slot, active_target, deadlines):
        if row["slot"] == active_slot:
            return active_target
        # Program the next occurrence of an inactive low-rate slot using
        # the accepted goal for the peak it actually leads into.
        local = now.astimezone(_TZ)
        hour, minute = divmod(row["minute"], 60)
        start = local.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if start.timestamp() <= now.timestamp():
            start += timedelta(days=1)
        key = next((key for key, at in deadlines.items() if at > start.timestamp()), None)
        return self._tariff_target(now, key)[0] if key else self._options["grid_max_soc_percent"]

    def _tariff_gc_slot_ready(self, now, slot):
        if not self._real_tariff() or not self._slot_charge_eligible(now, slot):
            return False
        setting = self._measurement(f"tou_soc_{slot}", now, unit="%", low=0, high=100)
        expected = self._options["grid_max_soc_percent"]
        if self._custom_g11(now):
            program = self._tou_program(now)
            if not self._g11_rows_match(program, now, switches=False):
                return False
            expected = program["rows"][slot-1]["soc"]
        elif self._dynamic_peak_reserve():
            program = self._tou_program(now)
            expected = self._dynamic_slot_reserve(now, program["rows"][slot - 1],
                                                  program["active_slot"], self._target(now)[0], self._deadlines(now))
        elif self._flat_tariff(now):
            target, emergency, _ = self._target(now)
            expected = self._charge_slot_soc(target, now, emergency)
        return (self._tariff_control_ok(now) and self._hardware_modes_ok() and self._clocks_ok(now)
                and self._tou_soc_matches(setting, expected))

    def _zero_current_gc_ready(self, inputs, grid, now, slot):
        return (inputs["current_a"] == 0 and grid["pending_current_a"] in (None, 0)
                and grid["ordinary_history_known"] and self._tariff_gc_slot_ready(now, slot))

    def _window(self, now):
        # Configured G11 has no seasonal permission or planner dependency.
        # The charge slot's own fast/emergency permission is sufficient.
        if self._custom_g11(now):
            program = self._tou_program(now)
            if program.get("valid"):
                slot = program["active_slot"]
                return False, program["rows"][slot-1]["grid_charge_allowed"], False, datetime.fromisoformat(program["active_end"]), slot
            return False, False, False, now+timedelta(hours=1), 1
        # Only the first flag governs seasonal demand. Always derive clock
        # times and tariff eligibility from the original operator rules.
        weight = self._winter_share(now)
        winter_policy = weight > 0
        # At a flat end of the ramp the first positive fraction is tiny.
        # Keep a fresh, accepted plan until its normal replacement, otherwise
        # a change of cache label alone could request the emergency ceiling.
        plan = self._memory.get("plan", {})
        previous = _number(plan.get("winter_share"))
        generated = _stamp(plan.get("generated_at"))
        if (previous is not None and 0 <= previous <= 1 and abs(previous - weight) < .001
                and (previous > 0) != winter_policy and generated is not None
                and 0 <= now.timestamp() - generated <= 300 and plan.get("quality") == "valid"
                and plan.get("source") == "own_deterministic_planner"):
            winter_policy = previous > 0
        if self._real_tariff():
            context, program = self._tariff_context(now), self._tou_program(now)
            window = context.get("charge_window") or {}
            cheap = context.get("valid") is True and program.get("valid") is True and bool(window)
            items = tariff_target_items(now, self._calendar_options())
            end = _stamp(window.get("end"))
            deadline = (datetime.fromtimestamp(end, _TZ) if cheap and end is not None else
                        items[0]["at"].astimezone(_TZ) if items else now + timedelta(hours=1))
            return winter_policy, cheap, False, deadline, program.get("active_slot", 1)
        winter = now.month in (10, 11, 12, 1, 2, 3)
        peak, late = (16, 21) if winter else (19, 22)
        hour = now.hour + now.minute / 60 + now.second / 3600
        night = hour >= late or hour < 7
        afternoon = 13 <= hour < peak
        deadline = now.replace(hour=7 if night else peak, minute=0, second=0, microsecond=0)
        if night and hour >= late:
            deadline += timedelta(days=1)
        slot = next(i for i, end in enumerate((4, 7, 13, peak, late, 24), 1) if hour < end)
        return winter_policy, night, afternoon, deadline, slot

    def _grid_input(self, inputs, now, target, emergency, *, safety_only=False):
        limits = self._effective_hardware_limits()
        winter, night, afternoon, deadline, active_slot = self._window(now)
        ledger = self._memory["ledger"].get(self._sources["grid_current_number"], {})
        if not isinstance(ledger, dict):
            ledger = {"at": None, "a": None}
        # A newly created ledger starts at zero. Invalid persisted data remains
        # invalid and inhibits increases in the pure controller.
        own = self._current_grid_attempt
        if own is not None and own["outcome"] != "not_sent":
            own = None
        history = self._dispatch_history(now, own_attempt=own)
        self._command_readback(inputs, now, history)
        possible = history.get("possible_a")
        state = self._state("grid_current_number")
        report = _stamp(getattr(state, "last_reported", None) or getattr(state, "last_updated", None))
        confirmed = (possible is not None and inputs["current_a"] == possible and report is not None
                     and history.get("possible_at") is not None and report > history["possible_at"])
        if confirmed and self._memory["grid_dispatch"] and own is None:
            self._memory["grid_dispatch"]["unconfirmed_upper_a"] = possible
            not_sent_at = history.get("not_sent_at")
            if (self._last_error == "last_moment_dispatch_guard" and not_sent_at is not None
                    and history["possible_at"] > not_sent_at):
                self._last_error = None
        gc = self._state(f"tou_gc_{active_slot}")
        gc_report = _stamp(getattr(gc, "last_reported", None) or getattr(gc, "last_updated", None))
        charging = (gc is not None and gc.state == "on" and not gc.attributes.get("restored", False)
                    and gc_report is not None and gc_report <= now.timestamp() and inputs["telemetry_valid"])
        initial_started = self._initial_window_started(now)
        marker = self._memory.get("initial_charge_window")
        marker_valid = marker == {} or self._initial_record_valid(marker, now)
        policy = {**self._memory["current_policy"], "initial_started": initial_started}
        remaining = (deadline.timestamp() - now.timestamp()) / 3600
        if self._custom_g11(now):
            remaining = min(24, remaining)
        elif self._real_tariff():
            items = tariff_target_items(now, self._calendar_options())
            if items:
                remaining = min(24, remaining, (items[0]["at"].timestamp()-now.timestamp())/3600)
        fast = self._fast_target_charge(now)
        # For G11 the operational stop remains the accepted plan even when
        # the physical TOU threshold is relaxed for ordinary battery use.
        stop_at_plan_target = self._flat_tariff(now)
        # Deye has a global Max A Grid Charge register, not six current
        # registers. Apply the saved slot ceiling in every ordinary decision,
        # including final dispatch and handover from a stopped TOP BALANCE.
        slot_current = None
        if self._custom_g11(now) and self._memory["top_balance"].get("enabled") is not True:
            program = self._tou_program(now)
            if program.get("valid"):
                slot_current = program["rows"][active_slot-1].get("grid_current_a")
        operational_ceiling = (min(target, self._options["grid_max_soc_percent"])
                               if stop_at_plan_target else self._charge_slot_soc(target, now, emergency))
        return {"now_ts": now.timestamp(), "winter": winter, "cheap_window": night or afternoon,
                "fast_target_charge": fast,
                "use_available_power_while_charging": True,
                "tariff_window_valid": self._tariff_control_ok(now) if self._real_tariff() else False,
                "inverter_phases": self._options.get("inverter_phases", 3),
                "connection_phases": self._options.get("connection_phases", 3),
                "inverter_phase_index": {"L1": 0, "L2": 1, "L3": 2}.get(self._options.get("inverter_phase", "L1"), -1),
                "policy_deadline": deadline.isoformat(),
                "current_policy": policy, "initial_window_started": initial_started,
                "hardware_ok": self._hardware_modes_ok() and self._tariff_control_ok(now),
                "ordinary_history_known": history["known"] and history.get("ordinary_positive_known") is True and marker_valid,
                "ordinary_last_possible_ts": history.get("possible_at"),
                "ordinary_last_positive_possible_ts": history.get("ordinary_positive_at"),
                "ordinary_last_not_sent_ts": history.get("not_sent_at"),
                "current_intent_known": history.get("known") is True and history.get("ordinary_positive_known") is True,
                "current_intent_virgin": (history.get("known") is True and history.get("ordinary_positive_known") is True
                                          and history.get("possible_at") is None),
                "last_possible_current_a": history.get("possible_a"),
                "pending_current_a": None if confirmed else history.get("upper_a"),
                "grid_charge_active": bool(charging),
                "grid_charge_enabled": (gc.state == "on" if gc is not None and gc.state in ("on", "off")
                    and not gc.attributes.get("restored", False) and gc_report is not None
                    and gc_report <= now.timestamp() and inputs["telemetry_valid"] else None),
                "emergency_allowed": emergency or fast, "safety_only": safety_only,
                "soc_valid": inputs["soc_valid"], "soc": inputs["soc"], "target_soc": target,
                "remaining_h": remaining,
                "minimum_soc_percent": self._effective_min_soc(),
                # Dynamic TOU and flat-tariff ordinary regulation stop at
                # the planned target. Keep the hardware ceiling separate.
                "grid_max_soc_percent": operational_ceiling,
                "stop_at_plan_target": stop_at_plan_target,
                "configured_grid_max_soc_percent": self._options["grid_max_soc_percent"],
                "dynamic_peak_reserve": self._dynamic_peak_reserve(),
                "minimum_soc_lower_bound": self._soc_lower_bound(),
                "capacity_kwh": self._options["capacity_kwh"],
                "bms_cap_a": inputs["bms_cap_a"], "telemetry_valid": inputs["telemetry_valid"],
                "deye_cap_a": inputs["deye_grid_charge_limit_a"],
                "actuator_cap_a": inputs["grid_charge_actuator_max_a"],
                "g11_slot_current_cap_a": slot_current,
                "load_w": inputs["load_power"], "grid_w": inputs["grid_power"],
                "external_ct": self._options["topology"] == "load_with_external_ct",
                "outside_load_w": 0 if self._options["topology"] == "load_with_external_ct" else inputs["outside_load_w"],
                "load_phases_w": [inputs[f"load_l{i}_power"] for i in (1, 2, 3)],
                "grid_phases_w": [inputs[f"grid_l{i}_power"] for i in (1, 2, 3)],
                "grid_port_w": inputs["grid_port_power"],
                "grid_port_phases_w": [inputs[f"grid_port_l{i}_power"] for i in (1, 2, 3)],
                "grid_port_load_w": inputs["raw_load_power"],
                "grid_port_load_phases_w": [inputs[f"raw_load_l{i}_power"] for i in (1, 2, 3)],
                "battery_voltage_v": inputs["voltage"], "current_a": inputs["current_a"],
                "battery_power_w": inputs.get("battery_power"),
                "battery_total_cap_a": (min(inputs["bms_cap_a"], inputs["deye_max_charge_current_a"], self._catalog_battery_cap())
                    if inputs["telemetry_valid"] and inputs.get("bms_valid") is True
                    and inputs.get("grid_charge_limit_valid") is True
                    and inputs.get("bms_cap_a") is not None and inputs.get("deye_max_charge_current_a") is not None else None),
                "grid_charge_balanced": inputs.get("grid_charge_balanced"),
                "last_attempt_ts": ledger.get("at", 0), "last_attempt_a": ledger.get("a", 0),
                "total_limit_w": self._options["grid_import_limit_kw"] * 1000,
                "phase_limit_w": self._options["grid_phase_limit_kw"] * 1000,
                # In CT mode the utility supplies the branch outside LOAD.
                # Nominal conversion output (LOAD + GRID towards CT) is not
                # an import limit. Deye enforces its own hardware limits.
                # In LOAD-only topology retain the configured inverter budget.
                "inverter_grid_import_limit_w": (None if self._options["topology"] == "load_with_external_ct"
                    else limits["inverter_max_power_kw"] * 1000),
                # A three-phase GRID input uses its own sum. The asymmetric
                # output rating cannot stand in for a GRID input rating.
                "inverter_grid_phase_limit_w": (limits["inverter_phase_max_power_kw"] * 1000
                    if self._options.get("inverter_phases", 3) == 1 and self._options["topology"] == "load_only" else None),
                "conversion_total_limit_w": min(limits["inverter_max_power_kw"],
                    limits["combined_output_limit_kw"] if self._options["topology"] == "load_with_external_ct"
                    else limits["inverter_max_power_kw"]) * 1000,
                "conversion_phase_limit_w": limits["inverter_phase_max_power_kw"] * 1000,
                "charge_efficiency": .9, "charge_storage_efficiency": .95}

    def _current_policy_ready(self, now):
        return policy_ready(self._memory["current_policy"], now.timestamp())

    def _pending_reduction_ok(self, inputs, now, requested, cap):
        self._observe_reduction_readback(inputs)
        pending = self._pending_grid_reduction
        if pending is None:
            return False
        ledger = self._memory["ledger"].get(self._sources["grid_current_number"], {})
        current = inputs["current_a"]
        valid = (not self._stopped and self.mode == "active" and not self._owner_conflicts()
                 and self._hardware_modes_ok()
                 and inputs["grid_charge_balanced"] is True
                 and cap["telemetry_ok"] and cap["grid_within_limits"]
                 and 0 <= now.timestamp() - pending["started_at"] <= 30
                 and ledger.get("at") == pending["attempt_at"] and ledger.get("a") == pending["to_a"]
                 and ledger.get("action") == "set_value"
                 and current is not None and 0 < current <= pending["last_observed_a"] + .01
                 and current <= cap["hard_current_cap_a"] and 0 < requested <= cap["hard_current_cap_a"])
        if valid:
            pending["last_observed_a"] = current
            if self._grid_reduction_chain is not None:
                self._grid_reduction_chain["last_observed_a"] = current
        else:
            self._pending_grid_reduction = None
        # The separate unconfirmed chain survives expired/failed proof. Thus
        # neither a transport failure nor a new accepted retry renews 30s.
        return bool(valid)

    def _settled_grid(self, inputs, now, requested):
        requested = _number(requested)
        if requested is None:
            return False
        ledger = self._memory["ledger"].get(self._sources["grid_current_number"], {})
        if not isinstance(ledger, dict):
            return False
        at = _number(ledger.get("at"))
        state = self._state("grid_current_number")
        report = _stamp(getattr(state, "last_reported", None) or getattr(state, "last_updated", None))
        return (inputs["telemetry_valid"] and requested > 0 and at is not None and
                10 <= now.timestamp() - at and report is not None and report >= at and
                inputs["current_a"] is not None and abs(inputs["current_a"] - requested) < .01)

    def _tou_zero_readback(self, inputs, now, *, reserve_repair=False):
        """HA zero after the last possible intent, with live communication.

        Settings may stay latched for hours. Their report must follow our last
        possible zero/attempt, while power telemetry independently stays fresh.
        This is an HA setting observation, never a physical battery ACK.
        """
        if (not (inputs["telemetry_valid"] or reserve_repair and self._repairable_reserve_conflict(inputs, now))
                or self._measurement("grid_current_number", now, unit="A", low=0, high=1000) != 0):
            return False
        state = self._state("grid_current_number")
        report = _stamp(getattr(state, "last_reported", None) or getattr(state, "last_updated", None))
        history = self._dispatch_history(now)
        possible_at = history.get("possible_at")
        if (history.get("known") is not True or history.get("ordinary_positive_known") is not True
                or history.get("possible_a") != 0 or possible_at is None or report is None or report < possible_at):
            return False
        ledger = self._memory["ledger"].get(self._sources["grid_current_number"], {})
        if not isinstance(ledger, dict) or ledger.get("action") != "set_value":
            return False
        attempted = _number(ledger.get("at"))
        if attempted is None or not 0 <= attempted <= now.timestamp():
            return False
        dispatch = self._memory["grid_dispatch"]
        if dispatch and attempted != dispatch.get("attempt_at"):
            return False
        if dispatch and dispatch.get("outcome") == "not_sent":
            # A certainly-unsent retry creates no new possible command. Do
            # not demand a new echo that identical-state dedupe cannot cause.
            return True
        return ledger.get("a") == 0 and report >= attempted

    async def _sync_tou_clock_settings(self, program, now, control):
        sync_needed = self._tou_defaults_pending(program, now)
        saved = self._memory["applied_tou_defaults"]
        if self._real_tariff() and not saved.get("signature"):
            saved["signature"] = "pending"
            await self._save()
        elif self._real_tariff() and not sync_needed:
            self._memory["applied_tou_defaults"] = {"signature": "pending"}
            await self._save()
        # Updating a sorted circular program is a transition, not six
        # independent clock writes. Confirm GC OFF and the HA zero
        # setpoint after the latest attempt; service acceptance is not ACK.
        await self._disable_gc(reason="tariff_program_transition", confirmed_only=True)
        await self._grid_attempt(0, now.timestamp(), force=True, reason="tariff_program_transition")
        if any((state := self._state(f"tou_gc_{i}")) is None or state.state != "off"
               or state.attributes.get("restored", False) for i in range(1, 7)):
            self._clock_repair_candidate = None
            control["runtime_reason"] = "waiting_tou_charge_off_readback"
            return
        observed_at = self._now()
        if not self._tou_zero_readback(self._read_inputs(observed_at), observed_at):
            self._clock_repair_candidate = None
            control["runtime_reason"] = "waiting_tou_zero_current_readback"
            return
        old = self._observed_clocks(observed_at)
        wanted = tuple(row["time"] for row in program["rows"])
        if old is None:
            raw = self._stable_unordered_clocks(observed_at)
            if raw is None:
                control["runtime_reason"] = ("waiting_tou_clock_repair_readback" if self._clock_repair_candidate
                                             else "invalid_tou_clock_readback")
                return
            # Repair at most one confirmed misplaced slot per tick, using
            # only its final tariff value. Never introduce a new local ordering
            # violation or write guessed temporary hours. An irreparable layout
            # stays safely stopped and requires attention.
            index = next((i for i in range(6) if raw[i] != wanted[i]
                and (i == 0 or raw[i-1] < wanted[i])
                and (i == 5 or wanted[i] < raw[i+1])), None)
            if index is None:
                control["runtime_reason"] = "invalid_tou_clock_readback"
                return
            self._clock_repair_authority = raw
            try:
                await self._attempt(self._sources[f"tou_time_{index+1}"], "set_value", wanted[index],
                                    self._now().timestamp(), cooldown=600, clock_snapshot=raw)
            finally:
                self._clock_repair_authority = None
                self._clock_repair_candidate = None
            control["runtime_reason"] = ("tariff_program_updated" if self._clocks_ok(self._now())
                                         else "waiting_tou_clock_repair_readback")
            return
        self._clock_repair_candidate = None
        # Move earlier clocks from the left and later ones from the right.
        # No later step may rely on an unconfirmed intermediate schedule.
        order = [i for i in range(6) if wanted[i] < old[i]] + [i for i in reversed(range(6)) if wanted[i] > old[i]]
        for index in order:
            entity = self._sources[f"tou_time_{index+1}"]
            clock = wanted[index]
            await self._attempt(entity, "set_value", clock, self._now().timestamp(), cooldown=600,
                                clock_snapshot=old)
            current = self._observed_clocks(self._now())
            if current is None:
                control["runtime_reason"] = "invalid_tou_clock_readback"
                return
            old = old[:index] + (clock,) + old[index+1:]
            if current != old:
                control["runtime_reason"] = "waiting_tou_clock_readback"
                return
        control["runtime_reason"] = ("tariff_program_updated" if self._clocks_ok(self._now())
                                     else "waiting_tou_clock_readback")

    async def _sync_g11_program(self, program, now, control):
        """Zero -> all GC off -> ordered clocks -> six SoC readbacks -> GC.

        Switch writes cannot arm a slot until all its new settings are observed.
        An incomplete transaction stays pending across restart/telemetry loss.
        """
        if self._memory["applied_tou_defaults"].get("signature") != "pending":
            self._memory["applied_tou_defaults"] = {"signature": "pending"}
            await self._save()
        await self._grid_attempt(0, now.timestamp(), force=True, reason="tariff_program_transition")
        now = self._now()
        if not self._g11_rows_match(program, now, switches=False):
            await self._disable_gc(reason="tariff_program_transition", confirmed_only=True)
            if not self._reconciliation_ready(self._now()):
                control["runtime_reason"] = "waiting_tou_zero_current_readback"
                return
            if not self._clocks_ok(self._now()):
                await self._sync_tou_clock_settings(program, self._now(), control)
                return
            for row in program["rows"]:
                slot = row["slot"]
                current = self._measurement(f"tou_soc_{slot}", self._now(), unit="%", low=0, high=100)
                if current is None:
                    continue
                if not self._tou_soc_matches(current, row["soc"]):
                    await self._attempt(self._sources[f"tou_soc_{slot}"], "set_value", row["soc"], self._now().timestamp(), cooldown=60, force=current < self._effective_min_soc())
            control["runtime_reason"] = "waiting_g11_soc_readback"
            return
        # Disallowed slots must turn OFF even when the zero acknowledgement is
        # delayed. Never arm a charging slot until the complete safe readback.
        for row in program["rows"]:
            if not row["grid_charge_allowed"]:
                await self._gc(row["slot"], False, reason="tariff_program_transition")
        now = self._now()
        if not self._tou_zero_readback(self._read_inputs(now), now):
            control["runtime_reason"] = "waiting_tou_zero_current_readback"
            return
        if any(self._setting_observation(f"tou_gc_{row['slot']}", now)[0] != "off"
               for row in program["rows"] if not row["grid_charge_allowed"]):
            control["runtime_reason"] = "waiting_tou_charge_off_readback"
            return
        for row in program["rows"]:
            if row["grid_charge_allowed"]:
                await self._gc(row["slot"], True, reason="tariff_program_transition")
        now = self._now()
        live = self._tou_program(now)
        if self._tou_defaults_signature(live) != self._tou_defaults_signature(program) or not self._g11_rows_match(live, now):
            control["runtime_reason"] = "waiting_tou_charge_defaults"
            return
        self._memory["applied_tou_defaults"] = {"signature": self._tou_defaults_signature(live)}
        try:
            await self._save()
        except BaseException:
            self._memory["applied_tou_defaults"] = {"signature": "pending"}
            raise
        control["runtime_reason"] = "tariff_program_updated"

    async def _run_driver(self, inputs, control, target, emergency, now):
        winter, night, afternoon, _, active_slot = self._window(now)
        hardware_target = self._charge_slot_soc(target, now, emergency)
        program = self._tou_program(now)
        if program.get("valid") is not True:
            if not self._real_tariff() or self._custom_g11(now):
                await self._disable_gc(reason="invalid_tariff_configuration")
            await self._grid_attempt(0, now.timestamp(), force=True, reason="invalid_tariff_configuration")
            control["runtime_reason"] = program.get("issue") or "invalid_tariff_configuration"
            return
        sync_needed = self._real_tariff() and self._tou_defaults_pending(program, now)
        if self._custom_g11(now) and (sync_needed or not self._g11_rows_match(program, now)):
            await self._sync_g11_program(program, now, control)
            control["next_a"] = 0
            return
        if (self._real_tariff() and not sync_needed and self._tou_switch_mismatches(program, include_unknown=False)):
            self._memory["applied_tou_defaults"] = {"signature": "pending"}
            await self._save()
            sync_needed = True
        if self._real_tariff() and not sync_needed and not self._memory["applied_tou_defaults"]:
            self._memory["applied_tou_defaults"] = {"signature": self._tou_defaults_signature(program)}
            await self._save()
        if not self._clocks_ok(now):
            await self._sync_tou_clock_settings(program, now, control)
            return  # Fresh control/SoC observations are required after conversion.
        if sync_needed:
            await self._grid_attempt(0, now.timestamp(), force=True, reason="tariff_program_transition")
            now = self._now()
            if not self._tou_zero_readback(self._read_inputs(now), now):
                control["runtime_reason"] = "waiting_tou_zero_current_readback"
                return
            targets = program["rows"]
            for row in targets:
                await self._gc(row["slot"], row["grid_charge_allowed"], reason="tariff_program_transition")
            # Clock telemetry may have changed during asynchronous switch calls.
            if not self._clocks_ok(self._now()):
                control["runtime_reason"] = "invalid_tou_clock_readback"
                return
            if self._tou_switch_mismatches({"rows": targets}):
                control["runtime_reason"] = "waiting_tou_charge_defaults"
                return
            previous = self._memory["applied_tou_defaults"]
            self._memory["applied_tou_defaults"] = {"signature": self._tou_defaults_signature(program)}
            try:
                await self._save()
            except Exception:
                self._memory["applied_tou_defaults"] = previous
                raise
            control["runtime_reason"] = "tariff_program_updated"
            return
        floor = self._effective_min_soc()
        dynamic_reserve = self._dynamic_peak_reserve()
        plan_tou = dynamic_reserve or self._flat_tariff(now)
        deadlines = self._deadlines(now) if dynamic_reserve else {}
        arm_before_start = (self._real_tariff() and control.get("write") and not control.get("safety")
                            and inputs["current_a"] is not None
                            and (inputs["current_a"] == 0 or plan_tou)
                            and control.get("next_a", 0) > inputs["current_a"])
        if control.get("write") and not arm_before_start:
            await self._grid_attempt(control["next_a"], now.timestamp(), force=control.get("safety", False),
                                     reason=control.get("reason"))
        times = [row["time"] for row in program["rows"]]
        for slot in range(1, 7):
            if self._custom_g11(now):
                value = program["rows"][slot-1]["soc"]
            elif dynamic_reserve:
                row = program["rows"][slot - 1]
                value = (self._dynamic_slot_reserve(now, row, active_slot, target, deadlines)
                         if row["grid_charge_allowed"] else floor)
            elif self._real_tariff():
                value = hardware_target if self._slot_charge_eligible(now, slot) else floor
            else:
                value = hardware_target if (night and slot in (1, 2, 6) or afternoon and slot == 4) else floor
            old = self._measurement(f"tou_soc_{slot}", now, unit="%", low=0, high=100)
            if old is not None and not self._tou_soc_matches(old, value):
                await self._attempt(self._sources[f"tou_soc_{slot}"], "set_value", value,
                                    now.timestamp(), cooldown=60 if plan_tou else 600, force=old < floor)
        if arm_before_start and (not plan_tou or self._tariff_gc_slot_ready(self._now(), active_slot)):
            await self._grid_attempt(control["next_a"], now.timestamp(), reason=control.get("reason"))
        # Re-read settings after commands; they remain readbacks of registers,
        # not a claim that the inverter has physically delivered the energy.
        observed = self._read_inputs(self._now())
        ready = self._settled_grid(observed, self._now(), control.get("next_a", 0))
        soc_read = self._measurement(f"tou_soc_{active_slot}", self._now(), unit="%", low=0, high=100)
        clock_read = self._state(f"tou_time_{active_slot}")
        ready = (ready and inputs["soc_valid"] and self._tou_soc_matches(soc_read, hardware_target)
                 and clock_read is not None and clock_read.state == times[active_slot - 1]
                 and control.get("telemetry_ok", False) and self._hardware_modes_ok() and self._clocks_ok(self._now()))
        current_winter, current_night, current_afternoon, _, live_slot = self._window(self._now())
        slot_open = (current_night or current_afternoon) and self._tariff_control_ok(self._now())
        permitted = slot_open and (current_winter or emergency or self._fast_target_charge(self._now())
                                   or observed["soc"] is not None and observed["soc"] < floor)
        active_gc = self._state(f"tou_gc_{active_slot}")
        observed_grid = self._grid_input(observed, self._now(), target, emergency)
        cap = calculate_grid_charge_cap(observed_grid)
        observed_need = calculate_grid_charge_demand(observed_grid)["need_a"]
        taper = tapering(observed_grid)
        observed_rounded_need = math.ceil(observed_need / QUANTUM_A) * QUANTUM_A
        pending_a = observed_grid["pending_current_a"]
        potential_hard_safe = pending_a is None or pending_a <= cap["hard_current_cap_a"]
        potential_plan_safe = pending_a is None or pending_a <= cap["cap_a"]
        ready = (ready and observed_grid["ordinary_history_known"] and
                 (taper or observed_need > 0 and control.get("next_a", 0) <= observed_rounded_need)
                 and cap["grid_within_limits"] and observed["soc_valid"]
                 and (taper or not self._memory["current_policy"].get("stopped", True))
                 and potential_hard_safe and potential_plan_safe
                 and observed["soc"] < (hardware_target if taper else target) and observed["current_a"] is not None
                 and 0 < observed["current_a"] <= cap["hard_current_cap_a"]
                 and 0 < control.get("next_a", 0) <= cap["cap_a"])
        readback_ready = ready
        ready = ready and self._current_policy_ready(self._now())
        pending_reduction = self._pending_reduction_ok(
            observed, self._now(), control.get("next_a", 0), cap)
        # Keep an enabled charger armed while a safe setting settles. Initial
        # enabling still requires readback; continuing is a separate decision.
        continuing = (observed_grid["ordinary_history_known"] and
                      active_gc is not None and active_gc.state == "on" and permitted and (taper or observed_need > 0) and
                      (taper or not self._memory["current_policy"].get("stopped", True)) and
                      potential_hard_safe and
                      observed["telemetry_valid"] and observed["soc_valid"] and
                      observed["soc"] < (hardware_target if taper else target) and
                      ((observed["current_a"] is not None and 0 < observed["current_a"] <= cap["cap_a"]
                        and 0 < control.get("next_a", 0) <= cap["cap_a"] and potential_plan_safe)
                       or pending_reduction) and cap["grid_within_limits"] and
                      self._tou_soc_matches(soc_read, hardware_target) and
                      clock_read is not None and clock_read.state == times[active_slot - 1] and
                      self._hardware_modes_ok() and self._clocks_ok(self._now()))
        if self._real_tariff():
            # The plan controls amperage. Short-lived changes to demand or its
            # readback cannot revoke a physically safe active slot.
            continuing = (
                active_gc is not None and active_gc.state == "on" and not active_gc.attributes.get("restored", False)
                and observed_grid["ordinary_history_known"] and potential_hard_safe
                and cap["telemetry_ok"] and cap["grid_within_limits"] and observed["soc_valid"]
                and observed["current_a"] is not None and observed["current_a"] <= cap["hard_current_cap_a"]
                and self._tou_soc_matches(soc_read, hardware_target)
                and self._hardware_modes_ok() and self._clocks_ok(self._now()))
        idle = self._zero_current_gc_ready(observed, observed_grid, self._now(), active_slot)
        enabled = idle or permitted and ready or continuing and (permitted or self._real_tariff() and slot_open)
        for slot in range(1, 7):
            eligible = self._slot_charge_eligible(self._now(), slot)
            if not self._real_tariff():
                reason = "tariff_window_closed" if not slot_open else control.get("reason", "grid_charge_disabled")
                await self._gc(slot, bool(enabled and slot == active_slot == live_slot and eligible), reason=reason)
        control["setting_settled"] = bool(readback_ready)
        control["reduction_pending"] = pending_reduction
        control["actual_battery_w"] = observed["battery_power"]
        control["read_setting_a"] = observed["current_a"]
        control.update(describe_current_wait(observed_grid))
        if permitted and control.get("next_a", 0) > 0 and not readback_ready:
            control["runtime_reason"] = "waiting_setting_readback"

    def _history_zones(self, start, now):
        """Use time-specific EMS permission, independent of today's switch state."""
        options = self._calendar_options()
        if self._g11_selected(now):
            zones = []
            cursor = start
            while cursor.timestamp() < now.timestamp():
                program = compile_schedule(options.get("g11_schedule"), cursor, 0, 100)
                if not program["valid"] or not tariff_context(cursor, options).get("valid"):
                    return []
                end = datetime.fromisoformat(program["active_end"]).astimezone(_TZ)
                if end.timestamp() <= cursor.timestamp():
                    return []
                allowed = program["rows"][program["active_slot"]-1]["grid_charge_allowed"]
                zones.append((cursor.timestamp(), end.timestamp(), allowed))
                cursor = end
            return zones
        profile = options.get("tariff_profile", "legacy_g13")
        if self._real_tariff() and (options.get("tariff_contract_confirmed") is not True
                                   or "tariff_clock_basis" not in options):
            return []
        return [(row["start_ts"], row["end_ts"], row["grid_charge_allowed"])
                for row in intervals_between(start, now, profile, options.get("tariff_clock_basis", "local"))
                if row["within_validity"]]

    async def _charge_trace(self, recorder, read, start, now, samples, trace):
        # Never sum phases into totals. The inverter GRID port is the AC
        # boundary even on a single-phase inverter with a three-phase CT.
        keys = ["battery_power", "grid_power", "load_power", "pv_power"]
        if self._options.get("topology") == "load_with_external_ct":
            # LOAD on 1F covers only the inverter phase. A whole-house CT
            # would attribute consumers on the other two phases to that port.
            if self._options.get("inverter_phases") == 1 and self._options.get("connection_phases") == 3:
                phase = self._options.get("inverter_phase", "L1").lower()
                keys.append(f"ct_grid_{phase}_power")
            else:
                keys.append("ct_grid_power")
        entities = [self._sources.get(key) for key in keys]
        if not all(entities) or len(set(entities)) != len(entities):
            return trace
        zones = self._history_zones(start, now)
        trace = timeline_samples(start, now, samples, [t for a, b, _ in zones for t in (a, b)])
        # Reuse closed intervals for this mapping only. Do not publish raw
        # power history or block the safety loop on Recorder I/O.
        setting_entity = self._sources.get("grid_current_number")
        signature = (tuple(entities), setting_entity, self._sources.get("soc"), self._options.get("tariff_profile"),
                     self._options.get("tariff_clock_basis"), str(self._options.get("g11_schedule")))
        saved = getattr(self, "_charge_trace_cache", {})
        cache = saved.get("rows", {}) if signature == saved.get("signature") else {}
        # Retry absent evidence when the next Recorder block closes, not on every poll.
        retry = saved.get("retry", {}) if signature == saved.get("signature") else {}
        pending, updated, deferred = [], {}, {}
        for before, after in zip(trace, trace[1:]):
            if (after["gap_before"] or before["soc"] is None or after["soc"] is None
                    or after["soc"] <= before["soc"]):
                continue
            a, b = _stamp(before["at"]), _stamp(after["at"])
            allowed = next((v for left, right, v in zones if left <= a < b <= right), None)
            key = (a, b, allowed)
            if key in cache and cache[key]:
                updated[key] = cache[key]
                after["charge_before"] = cache[key]
            elif now.timestamp() < retry.get(key, 0):
                deferred[key] = retry[key]
            else:
                pending.append((key, after))
        if pending:
            def collect():
                # Exclude HA's synthetic initial states. A value held from
                # before the query does not confirm a fresh synchronized frame.
                records = read(self.hass, datetime.fromtimestamp(pending[0][0][0], _UTC),
                               datetime.fromtimestamp(pending[-1][0][1], _UTC), entity_ids=entities,
                               include_start_time_state=False, significant_changes_only=False)
                # A recorded number is held until its next change. Unlike power
                # sensors, the starting snapshot is required: 0 A may stay unchanged
                # for hours. Never substitute the live setpoint for past history.
                setting_records = []
                if setting_entity and setting_entity not in entities:
                    try:
                        setting_records = read(self.hass, datetime.fromtimestamp(pending[0][0][0], _UTC),
                                               datetime.fromtimestamp(pending[-1][0][1], _UTC),
                                               entity_ids=[setting_entity], include_start_time_state=True,
                                               significant_changes_only=False).get(setting_entity, [])
                    except (ValueError, TypeError, KeyError, RuntimeError):
                        pass
                rows = annotate_charging(trace, zones, entities, records, setting_records)
                missing = {after["at"]: key for key, after in pending if key[1] <= now.timestamp()-300}
                gaps = [r for r in rows if r["at"] in missing and not r.get("charge_before")]
                if gaps:
                    try:
                        from homeassistant.components.recorder.statistics import statistics_during_period
                        stats = statistics_during_period(
                            self.hass, datetime.fromtimestamp(missing[gaps[0]["at"]][0], _UTC),
                            datetime.fromtimestamp(missing[gaps[-1]["at"]][1], _UTC),
                            set(entities), "5minute", {"power": "W"}, {"mean", "min", "max"})
                        stats = stats.get("statistics", stats)
                        for row in gaps:
                            code = statistical_origin(stats, entities, *missing[row["at"]], setting_records)
                            if code:
                                row["charge_before"] = code
                    except (ImportError, ValueError, TypeError, KeyError, RuntimeError):
                        pass  # Keep confirmed state-history labels on older Recorder versions.
                return rows

            result = await asyncio.wait_for(recorder.async_add_executor_job(collect), 10)
            codes = {row["at"]: row.get("charge_before") for row in result}
            for key, after in pending:
                code = codes.get(after["at"])
                if code:
                    after["charge_before"] = code
                if code and key[1] <= now.timestamp() - 60:
                    updated[key] = code
                elif not code and key[1] <= now.timestamp()-60:
                    deferred[key] = now.timestamp()//300*300+300
        self._charge_trace_cache = {"signature": signature, "rows": updated, "retry": deferred}
        return trace

    async def _refresh_soc_history(self, now):
        """Observation only: Recorder work stays outside the control loop."""
        source = self._sources.get("soc")
        try:
            from homeassistant.components.recorder import get_instance
            from homeassistant.components.recorder.history import get_significant_states
            start = now.astimezone(_TZ).replace(hour=0, minute=0, second=0, microsecond=0)
            # Until 07:00 the evening belongs to the same chart. Keep the
            # midnight boundary as well for the separate tariff detail rows.
            if now.astimezone(_TZ).hour < 7:
                start -= timedelta(hours=8)
            job = partial(get_significant_states, self.hass, start.astimezone(_UTC),
                          now.astimezone(_UTC), entity_ids=[source],
                          include_start_time_state=True, significant_changes_only=False)
            records = await asyncio.wait_for(get_instance(self.hass).async_add_executor_job(job), 10)
            samples = []
            for state in records.get(source, []):
                value = _number(state.state)
                valid = (value is not None and 0 <= value <= 100 and
                         state.attributes.get("unit_of_measurement") == "%" and
                         not state.attributes.get("restored"))
                samples.append((state.last_updated.isoformat(), round(value, 1) if valid else None))
            trace = timeline_samples(start, now, samples)
            try:
                trace = await self._charge_trace(get_instance(self.hass), get_significant_states,
                                                 start, now, samples, trace)
            except Exception:
                # Preserve the SoC graph when optional history is unavailable.
                _LOGGER.debug("Brak potwierdzenia źródła ładowania w historii.")
            if not self._stopped and source == self._sources.get("soc"):
                self._soc_history = {"source": source, "through": now.isoformat(), "samples": samples,
                                     "trace": trace}
        except Exception:
            # Missing/excluded Recorder history must never affect charging.
            pass

    def _off_inverter_phase_ct_sources(self):
        if (self._options["topology"] == "load_with_external_ct" and
                self._options["inverter_phases"] == 1 and self._options["connection_phases"] == 3):
            return tuple(self._sources[f"ct_grid_l{i}_power"]
                         for i in (1, 2, 3) if self._options["inverter_phase"] != f"L{i}")
        return ()

    async def _recorder_statistics(self, now, load_entity):
        """Read recorder in its executor; never run database work on HA's loop."""
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.statistics import statistics_during_period
        job = partial(statistics_during_period, self.hass,
                      start_time=(now - timedelta(days=42)).replace(minute=0, second=0, microsecond=0).astimezone(_UTC),
                      end_time=now.astimezone(_UTC), statistic_ids={load_entity, *(c["energy_entity"] for c in self._channels()),
                                     *self._off_inverter_phase_ct_sources()},
                      period="hour", units={"power": "W", "energy": "kWh"}, types={"mean", "change"})
        return await get_instance(self.hass).async_add_executor_job(job)

    def _record_slot_measurements(self, now, inputs):
        self._memory["slot_measurements"] = update_slot_measurements(
            self._memory["slot_measurements"], {"at": now,
                "battery_w": inputs["battery_power"], "grid_w": inputs["grid_power"],
                "telemetry_valid": inputs["telemetry_valid"] and inputs["battery_power"] is not None and inputs["grid_power"] is not None},
                self._calendar_options() if self._real_tariff() else None)

    async def _solcast_fetch_json(self, url, *, headers, params):
        """HA HTTP boundary: fixed official host, TLS, no redirects or key URL."""
        parsed = urlsplit(url)
        if (parsed.scheme != "https" or parsed.hostname != "api.solcast.com.au" or
                parsed.port not in (None, 443) or parsed.username or parsed.password or
                parsed.query or parsed.fragment or not parsed.path.startswith("/rooftop_sites") or
                any(str(key).lower() in ("api_key", "apikey", "token") for key in params)):
            raise ValueError("Invalid Solcast request destination")
        from homeassistant.helpers.aiohttp_client import async_get_clientsession
        session = async_get_clientsession(self.hass)
        async with session.get(url, headers=headers, params=params, ssl=True,
                               allow_redirects=False, timeout=20) as response:
            data = await response.json(content_type=None)
            return {"status": response.status, "data": data,
                    "headers": {"Retry-After": response.headers.get("Retry-After", "")}}

    async def _persist_solcast(self, state):
        if not isinstance(state, dict):
            raise ValueError("Invalid Solcast cache")
        self._memory["solcast_cache"] = self._redact(state)
        await self._save()  # Client must await this BEFORE making its request.

    def _forecast_context(self):
        config = self._options.get("solcast", {})
        return {"provider": "solcast_api" if self._solcast_configured() else "ha_entities",
                "configuration_generation": config.get("config_generation"),
                "resource_ids": sorted(config.get("resource_ids", [])),
                "dampening_factor": config.get("dampening_factor", 1),
                "hourly_factors": config.get("hourly_factors")}

    def _ensure_forecast_context(self):
        context = self._redact(self._forecast_context())
        previous = self._memory["solcast_context"]
        if previous != context and (previous or self._solcast_configured()):
            self._memory["forecast_cache"] = {}
            self._memory["target_cache"] = {}
            self._memory["safety_raise"] = {}
            self._memory["plan"] = {}
            # Ownership of a credential budget is conservative: changing site
            # config never grants a new daily request quota.
            self._memory["solcast_cache"].pop("per_site", None)
            self._memory["solcast_cache"].pop("sites", None)
            self._solcast_client = None
            generation = context.get("configuration_generation")
            if (self._solcast_configured() and generation and
                    generation != previous.get("configuration_generation") and
                    generation != self._memory["solcast_seed"].get("generation")):
                self._seed_imported_quota()
                self._memory["solcast_seed"] = {"generation": generation,
                    "utc_day": self._now().astimezone(_UTC).date().isoformat()}
        self._memory["solcast_context"] = context

    def _seed_imported_quota(self):
        """A re-import may raise today's known usage, never grant new calls."""
        initial = _number(self._options["solcast"].get("initial_requests_used"))
        quota = self._memory["solcast_cache"].get("quota")
        if initial is None or int(initial) != initial or not 0 <= initial <= 1000 or not isinstance(quota, dict):
            return
        now = self._now()
        for label, zone in (("utc", _UTC), ("warsaw", _TZ)):
            old = quota.get(label)
            if not isinstance(old, dict) or not isinstance(old.get("day"), str):
                continue
            used = _number(old.get("used"))
            day = now.astimezone(zone).date().isoformat()
            if used is None or used < 0 or int(used) != used or old["day"] > day:
                continue  # The client rejects future/corrupt records unchanged.
            quota[label] = {"day": day, "used": max(int(used), int(initial)) if old["day"] == day else int(initial)}

    async def _direct_solar_periods(self, now):
        if self._solcast_client is None:
            factory = self._solcast_factory
            if factory is None:
                from .solcast import SolcastClient
                factory = SolcastClient
            self._solcast_client = factory(self._solcast_fetcher, self._persist_solcast,
                                          state=deepcopy(self._memory["solcast_cache"]))
        try:
            result = await self._solcast_client.async_forecast(self._options["solcast"], now)
        except Exception as error:
            self._solcast_status = {"status": "unavailable", "reason": f"client_{type(error).__name__}"}
            return []
        if not isinstance(result, dict):
            self._solcast_status = {"status": "unavailable", "reason": "invalid_client_result"}
            return []
        self._solcast_status = self._redact({key: result[key] for key in
            ("status", "reason", "quota", "sites", "source", "forecast_summary") if key in result})
        summary = result.get("forecast_summary") or {}
        self._capture_season_forecast(result.get("season_periods", []), now, summary.get("source_updated_at"))
        return result.get("periods", [])

    async def _load_profile(self, now):
        signature = {"load": self._sources["load_power"], "channels": self._channels()}
        if self._options["topology"] == "load_with_external_ct":
            signature["load_scope"] = "deye_total_in_zero_export_to_ct"
        off_phase_sources = self._off_inverter_phase_ct_sources()
        if off_phase_sources:
            signature["off_phase_ct"] = list(off_phase_sources)
        try:
            stats = await asyncio.wait_for(self._statistics_provider(
                now, self._sources["load_power"]), timeout=15)
            if isinstance(stats, dict) and isinstance(stats.get("statistics"), dict):
                stats = stats["statistics"]

            def hourly(items, field, scale=1):
                output = {}
                for item in items:
                    start, end, value = _stamp(item.get("start")), _stamp(item.get("end")), _number(item.get(field))
                    if None not in (start, end, value) and 3599 <= end-start <= 3601 and (
                            now.timestamp()-43*86400 <= start < end <= now.timestamp()) and value >= 0:
                        if start in output:
                            raise ValueError("duplicate_hourly_statistics")
                        output[start] = (start, end, value*scale)
                return output

            # Deye LOAD history already reports household demand in Zero Export To CT.
            load = hourly(stats.get(self._sources["load_power"], []), "mean")
            for source in off_phase_sources:
                phase = hourly(stats.get(source, []), "mean")
                load = {at: (*row[:2], row[2] + phase[at][2])
                        for at, row in load.items() if at in phase}
            rows = list(load.values())
            if not rows or now.timestamp()-max(x[1] for x in rows) > 10800:
                raise ValueError("load_statistics_missing")
            channels = []
            for channel in self._channels():
                state = self.hass.states.get(channel["energy_entity"])
                unit_ok = (state is not None and not state.attributes.get("restored", False) and
                           state.attributes.get("unit_of_measurement") in ("Wh", "kWh") and _number(state.state) is not None)
                # Recorder supplies energy changes in kWh. Each complete hour turns that into mean W.
                values = hourly(stats.get(channel["energy_entity"], []), "change", 1000) if unit_ok else {}
                channels.append({**channel, "values": values})
            def estimate(samples, reference, recent):
                if len(reference) < 3 or len(recent) < 2:
                    return sum(samples) / len(samples), 1.0
                baseline = sum(samples[i] for i in reference) / len(reference)
                latest = sum(samples[i] for i in recent) / len(recent)
                # Dampen the recent shift and bound its influence on the established baseline.
                # A small absolute allowance lets a new load emerge from a near-zero baseline.
                limit = max(100.0, baseline * .30)
                correction = max(-limit, min(limit, (latest - baseline) * .5))
                forecast = max(0.0, baseline + correction)
                return forecast, forecast / baseline if baseline else 1.0

            by_hour = [[] for _ in range(24)]
            for row in rows:
                local = datetime.fromtimestamp(row[0], _TZ)
                by_hour[local.hour].append((row, local.date(), local.weekday() >= 5))
            recent_start = now.astimezone(_TZ).date() - timedelta(days=6)
            profiles, trends = {}, {channel["energy_entity"]: [] for channel in channels}
            profile_hours = {channel["energy_entity"]: set() for channel in channels}
            load_trends = []
            for weekend in (False, True):
                values = []
                for candidates in by_hour:
                    matched = [x for x in candidates if x[2] == weekend]
                    use = matched if len({x[1] for x in matched}) >= 3 else candidates
                    if len({x[1] for x in use}) < 3:
                        raise ValueError("load_hour_history_insufficient")
                    # Accept meters independently. An unavailable meter stays in
                    # aggregate demand and cannot block a usable meter in this hour.
                    included = []
                    aligned = [(item, item[0][2]) for item in use]
                    for channel in channels:
                        covered = []
                        for item, remaining in aligned:
                            sample = channel["values"].get(item[0][0])
                            if sample is not None and sample[2] <= remaining:
                                covered.append((item, remaining - sample[2]))
                        if len({item[1] for item, _ in covered}) >= 3:
                            included.append(channel)
                            aligned = covered
                    use = [item for item, _ in aligned]
                    # One sample per local date avoids overweighting the repeated autumn DST hour.
                    days = {}
                    for row, date, _ in use:
                        samples = [channel["values"][row[0]][2] for channel in included]
                        days.setdefault(date, []).append([row[2] - sum(samples), *samples])
                    series = list(zip(*(tuple(sum(column) / len(column) for column in zip(*day))
                                        for day in days.values())))
                    reference = [i for i, date in enumerate(days) if date < recent_start]
                    recent = [i for i, date in enumerate(days) if date >= recent_start]
                    parts = [estimate(samples, reference, recent) for samples in series]
                    load_trends.append(parts[0][1])
                    for channel, (_, ratio) in zip(included, parts[1:]):
                        entity = channel["energy_entity"]
                        trends[entity].append(ratio)
                        profile_hours[entity].update(item[0][0] for item in use)
                    values.append(sum(forecast for forecast, _ in parts) / 1000)
                profiles[str(weekend)] = values

            ratios = {entity: sum(items) / len(items) for entity, items in trends.items() if items}
            result = {"profiles": profiles, "through": max(x[1] for x in rows),
                      "signature": signature,
                      "load_trend_ratio": sum(load_trends) / len(load_trends),
                      "extra_loads": [{k: c[k] for k in ("name", "energy_entity", "included_in_load")}
                          | {"used": c["energy_entity"] in ratios,
                             "trend_ratio": ratios.get(c["energy_entity"], 1.0),
                             "available_hours": len(c["values"]),
                             "used_hours": len(profile_hours[c["energy_entity"]]),
                             "profile_hours": len(trends[c["energy_entity"]]),
                             "reason": "profile_applied_once" if c["energy_entity"] in ratios else "whole_load_fallback"}
                          for c in channels]}
            self._memory["load_profiles"] = result
            return result
        except Exception as error:
            previous = self._memory.get("load_profiles", {})
            through = _number(previous.get("through"))
            if (through is not None and 0 <= now.timestamp()-through <= 10800 and previous.get("profiles")
                    and previous.get("signature") == signature):
                return {**previous, "cached": True}
            self._last_error = f"load_profile_unavailable:{type(error).__name__}"
            return {}

    async def _solar_points(self, now):
        self._ensure_forecast_context()
        requested_context = self._forecast_context()
        live, bad = {}, False
        groups = []
        if self._solcast_configured():
            identity = self._season_source()
            groups.append(await self._direct_solar_periods(now))
            if identity != self._season_source():
                self._season_forecast = {}
            if requested_context != self._forecast_context() or self._stopped:
                self._solcast_status = {"status": "unavailable", "reason": "configuration_changed"}
                return {}
        else:
            self._solcast_status = {"status": "ha_entities", "configured": False}
            daily, stamps = [], []
            for key in ("pv_today", "pv_tomorrow", "pv_day3"):
                state = self._state(key)
                if state is not None:
                    rows = state.attributes.get("detailedForecast", [])
                    groups.append(rows)
                    stamp = _stamp(getattr(state, "last_updated", None))
                    if (key != "pv_today" and stamp and 0 <= now.timestamp()-stamp <= 86400
                            and state.state not in ("unknown", "unavailable")
                            and not state.attributes.get("restored") and isinstance(rows, list) and rows):
                        daily.extend(rows)
                        stamps.append(stamp)
            self._capture_season_forecast(daily, now, min(stamps, default=None))
        if not self._solcast_configured():
            self._solcast_status["forecast_summary"] = forecast_summary([row for group in groups if isinstance(group, list) for row in group], now)
        for periods in groups:
            if not isinstance(periods, list):
                bad = True
                continue
            for row in periods:
                at = _stamp(row.get("period_start")) if isinstance(row, dict) else None
                p10, p50 = (_number(row.get("pv_estimate10")), _number(row.get("pv_estimate"))) if isinstance(row, dict) else (None, None)
                if None in (at, p10, p50) or at % 1800 or not 0 <= p10 <= p50:
                    bad = True
                    continue
                value = {"p10": p10, "p50": p50}
                if str(int(at)) in live and live[str(int(at))] != value:
                    bad = True
                live[str(int(at))] = value
        start = int(now.timestamp() // 1800) * 1800
        saved = self._memory.get("forecast_cache", {})
        saved = {k: v for k, v in saved.items() if _number(k) is not None and
                 start <= float(k) <= start + 3 * 86400 and isinstance(v, dict)}
        # Invalid current rows cannot poison an already validated dated cache.
        if not bad:
            saved.update(live)
        saved = {k: v for k, v in saved.items() if start <= float(k) <= start + 3 * 86400}
        self._memory["forecast_cache"] = saved
        return saved

    async def _read_planning_inputs(self):
        """Let startup sources settle without blocking setup or control refreshes."""
        loop = asyncio.get_running_loop()
        try:
            while True:
                inputs = self._read_inputs(self._now())
                remaining = self._startup_plan_deadline - loop.time()
                if (remaining <= 0 or
                        (inputs["soc_valid"] and inputs["telemetry_valid"] and inputs["bms_valid"]
                         and all(inputs[key] is not None for key in (
                             "bms_cap_a", "deye_max_charge_current_a",
                             "deye_grid_charge_limit_a", "grid_charge_actuator_max_a")))):
                    return inputs
                self._waiting_for_plan_inputs = True
                await asyncio.sleep(min(5, remaining))
        finally:
            self._waiting_for_plan_inputs = False

    def _pv_measurement_context(self):
        return [self._sources.get("pv_power"), self._options.get("pv_peak_kwp"),
                self._options.get("pv_forecast_mode"), self._options.get("pv_forecast_reference_kwp")]

    def _pv_observation(self, now):
        state = self._state("pv_power")
        unit = state.attributes.get("unit_of_measurement") if state is not None else None
        # Preserve small readings and compare thresholds before display rounding.
        power = (self._measurement("pv_power", now, unit=unit, age=90, low=0, exact=True)
                 if unit in ("W", "kW") else None)
        actual = power / 1000 if power is not None and unit == "W" else power
        # A constant 0 W may stop generating reports overnight. Show the last
        # valid timestamp separately, never as fresh PV or shortfall evidence.
        previous = {}
        if power is None and unit in ("W", "kW"):
            last = self._measurement("pv_power", now, unit=unit, low=0, exact=True)
            if last is not None:
                stamp = _stamp(getattr(state, "last_reported", None) or state.last_updated)
                previous = {"last_kw": last / 1000 if unit == "W" else last,
                            "last_at": datetime.fromtimestamp(stamp, _TZ).isoformat()}
        report = _stamp(getattr(state, "last_reported", None) or state.last_updated) if power is not None else None
        installed = _number(self._options.get("pv_peak_kwp"))
        specific = self._options.get("pv_forecast_mode") == "specific_profile"
        capacity = _number(self._pv_reference_capacity()) if specific else installed
        # Show both source scenarios for this half-hour on the installed PV
        # scale. The plan may already have zeroed both after a shortfall.
        slot = int(now.timestamp() // 1800) * 1800
        point = self._memory["forecast_cache"].get(str(slot), {})
        def scaled_forecast(key):
            estimate = _number(point.get(key)) if isinstance(point, dict) else None
            return (estimate * installed / capacity
                    if installed and installed > 0 and capacity and capacity > 0
                    and estimate is not None and 0 <= estimate <= 1.5 * capacity else None)

        expected = scaled_forecast("p50")
        conservative = scaled_forecast("p10")
        if expected is not None and conservative is not None and conservative > expected:
            conservative = None
        # P50 remains the reference for detection and recovery.
        significant = expected is not None and expected >= max(.3, .10 * installed)
        comparable = significant and actual is not None
        sun = self.hass.states.get("sun.sun")
        return {
            **previous, "actual_kw": actual, "expected_p10_kw": conservative, "expected_kw": expected,
            "significant": significant,
            "night": sun is not None and sun.state == "below_horizon" and not sun.attributes.get("restored", False),
            "below_threshold": comparable and actual <= .10 * expected,
            "recovery_threshold_met": comparable and actual >= .35 * expected,
        }, report

    def _update_pv_shortfall(self, now):
        context = self._pv_measurement_context()
        previous = self._memory["pv_shortfall"]
        if previous.get("context") != context:
            self._pv_evidence = None
            self._memory["pv_shortfall"] = {"context": context}
            if previous.get("active") is True:
                self._plan_due = 0
                self._planning_revision += 1
        active = self._memory["pv_shortfall"].get("active") is True
        observation, report = self._pv_observation(now)
        # Use separate entry and recovery thresholds to avoid toggling the
        # forecast on marginal production. Weak daylight or a confirmed night
        # supplies no evidence, even if the provider places PV after sunset.
        qualifies = not observation["night"] and observation["recovery_threshold_met" if active else "below_threshold"]
        if not qualifies:
            self._pv_evidence = None
            return observation
        if self._pv_evidence is None:
            self._pv_evidence = (report, report)
        first, last = self._pv_evidence
        if report < last or report - last > 90:
            first = report
        self._pv_evidence = (first, report)
        # Count a continuous run of fresh source reports, never a frozen zero.
        # Keep the conclusion across darkness and restarts until daylight recovery.
        if report - first >= 1800:
            self._memory["pv_shortfall"]["active"] = not active
            self._pv_evidence = None
            self._plan_due = 0
            self._planning_revision += 1
        return observation

    async def _make_plan(self, now, inputs):
        revision = self._planning_revision
        share = self._winter_share(now)
        options = deepcopy(self._options)
        sources = dict(self._sources)
        profiles = await self._load_profile(now)
        points = await self._solar_points(now)
        rows = []
        start = int(now.timestamp() // 1800) * 1800
        # Real tariffs need complete protected windows. Use available contiguous
        # forecast for up to 48 hours without any extra provider request; the
        # historical 24-hour minimum and legacy profile remain unchanged.
        for index in range(96 if self._real_tariff() else 48):
            at = start + index * 1800
            when = datetime.fromtimestamp(at, _TZ)
            point = points.get(str(at))
            profile = profiles.get("profiles", {}).get(str(when.weekday() >= 5))
            if point is None or not isinstance(profile, list) or len(profile) != 24:
                if index < 48:
                    rows = []
                break
            rows.append({"timestamp": when.isoformat(), "pv_p10_kw": point.get("p10"),
                         "pv_p50_kw": point.get("p50"), "load_kw": profile[when.hour]})
        config = {key: self._options.get(key) for key in (
                    "capacity_kwh", "winter_weather_soc_percent", "summer_morning_soc_percent",
                    "discharge_max_kw", "grid_max_soc_percent",
                    "pv_peak_kwp", "pv_forecast_reference_kwp", "pv_forecast_mode",
                    "tariff_profile", "tariff_clock_basis", "tariff_contract_confirmed")}
        config["pv_forecast_reference_kwp"] = self._pv_reference_capacity()
        if self._real_tariff() and not self._tariff_clock_explicit:
            config.pop("tariff_clock_basis", None)
        hardware_limits = self._effective_hardware_limits()
        rated = hardware_limits["inverter_max_power_kw"]
        if self._options["topology"] == "load_with_external_ct":
            rated = min(rated, hardware_limits["combined_output_limit_kw"])
        # Hardware limits can change while slow history/PV reads are awaited.
        # They inform planning; the service path independently rechecks them.
        charging_inputs = await self._read_planning_inputs()
        # General Deye/BMS current limits cover PV and grid together. The
        # grid-only register must not cap PV a second time.
        total_caps = [charging_inputs["bms_cap_a"], self._summer_planning_ceiling(
            self._now(), charging_inputs["deye_max_charge_current_a"]), self._catalog_battery_cap()]
        grid_plan_cap = charging_inputs["deye_grid_charge_limit_a"]
        grid_plan_actuator_cap = charging_inputs["grid_charge_actuator_max_a"]
        baseline = self._summer_saved_baseline(self._summer_limit_sample(self._now()))
        if baseline is not None:
            grid_plan_cap = math.floor(baseline)
            actuator = self._state("grid_current_number")
            actuator_max = _number(actuator.attributes.get("max")) if actuator is not None else None
            grid_plan_actuator_cap = min(grid_plan_cap, math.floor(actuator_max)) if actuator_max is not None else grid_plan_cap
        grid_caps = [charging_inputs["bms_cap_a"], grid_plan_cap, grid_plan_actuator_cap, self._catalog_battery_cap()]
        valid = charging_inputs["telemetry_valid"] and charging_inputs["bms_valid"]
        config["battery_charge_max_a"] = (min(total_caps) if valid
                                           and all(value is not None for value in total_caps) else None)
        config["grid_current_max_a"] = (min(grid_caps) if valid
                                        and all(value is not None for value in grid_caps) else None)
        if self._custom_g11(now):
            config["g11_schedule"] = deepcopy(self._options["g11_schedule"])
        config["winter_share"] = share
        config["summer_period"] = self._summer_policy(now)
        config["battery_voltage_v"] = charging_inputs["voltage"]
        # Match the live controller's AC/DC and stored-energy assumptions.
        config["eta_ac_dc"] = .9
        config["eta_charge"] = .95
        config["discharge_max_kw"] = min(hardware_limits["discharge_max_kw"], rated)
        config.update({"minimum_soc_percent": self._effective_min_soc(),
                "grid_max_soc_percent": self._options["grid_max_soc_percent"],
                  "minimum_soc_lower_bound": self._soc_lower_bound() if self._soc_lower_bound() is not None else 40,
                  "grid_import_max_kw": self._options["grid_import_limit_kw"],
                  "grid_import_through_inverter": self._options["topology"] == "load_only",
                  "inverter_max_kw": rated, "grid_export_max_kw": min(
                      self._options["summer_export_limit_kw"] if config["summer_period"] else 9, rated)})
        soc_inputs = inputs if inputs["soc_valid"] else charging_inputs
        shortfall = self._memory["pv_shortfall"]
        pv_shortfall = (shortfall.get("active") is True
                        and shortfall.get("context") == self._pv_measurement_context())
        plan = self._planner({"now": now, "soc_percent": soc_inputs["soc"], "soc_valid": soc_inputs["soc_valid"],
                              "forecast": rows, "config": config,
                              "pv_shortfall": pv_shortfall,
                              "maintenance_active": bool(self._memory.get("top_balance")),
                              "retained_targets": self._memory["target_cache"]})
        plan["winter_share"] = share
        if pv_shortfall and plan.get("quality") == "valid":
            plan["pv_shortfall"] = True
        async with self._lock:
            if (self._stopped or revision != self._planning_revision or options != self._options or sources != self._sources
                    or (share > 0) != (self._winter_share(self._now()) > 0)):
                self._plan_due = 0
                self._last_error = "stale_planning_snapshot"
                return plan
            old_plan = self._memory["plan"]
            old_cache = deepcopy(self._memory["target_cache"])
            old_raise = deepcopy(self._memory["safety_raise"])
            self._memory["plan"] = plan
            accepted_now = self._now()
            self._accept_targets(plan, accepted_now)
            if plan.get("quality") == "valid" and plan.get("source") == "own_deterministic_planner":
                for key, record in plan.get("targets", {}).items():
                    if not isinstance(record, dict) or key not in self._deadlines(accepted_now):
                        continue
                    if self._live_record(plan, key, accepted_now):
                        # A shortage at another deadline must not invalidate this target.
                        minimum_soc = _number(record.get("projected_p10_minimum_soc_percent"))
                        reserve_risk = (minimum_soc is not None and minimum_soc <= self._effective_min_soc() + .01
                                        and (_number(record.get("projected_p10_protected_import_kwh")) or 0) > .005)
                        if (record.get("unreachable") is False or plan.get("status") == "ok"
                                or self._real_tariff() and not reserve_risk):
                            self._memory["safety_raise"].pop(key, None)
                        elif plan.get("status") == "unreachable":
                            # A higher target helps only with an energy shortage at the reserve.
                            self._memory["safety_raise"][key] = {**record,
                                "generated_at": plan["generated_at"], "deadline": record["deadline"]}
            try:
                await self._save()
            except BaseException as error:
                self._memory["plan"] = old_plan
                self._memory["target_cache"] = old_cache
                self._memory["safety_raise"] = old_raise
                if not isinstance(error, asyncio.CancelledError):
                    self._last_error = "plan_store_failed"
                raise
            self._plan_due = now.timestamp() + 300
        return plan

    def _deadlines(self, now):
        if self._real_tariff():
            return {item["key"]: item["at"].timestamp() for item in tariff_target_items(now, self._calendar_options())}
        peak = 16 if now.month in (10, 11, 12, 1, 2, 3) else 19
        return {key: (at if at > now else at + timedelta(days=1)).timestamp()
                for key, hour in (("night", 7), ("peak", peak))
                for at in [now.replace(hour=hour, minute=0, second=0, microsecond=0)]}

    def _accept_targets(self, plan, now):
        if self._custom_g11(now):
            return  # Forecasts never enter the G11 actuator target cache.
        statuses = ("ok", "unreachable") if self._real_tariff() else ("ok",)
        if (plan.get("status") not in statuses or plan.get("quality") != "valid" or
                plan.get("source") != "own_deterministic_planner"):
            return
        generated = _stamp(plan.get("generated_at"))
        if generated is None or not 0 <= now.timestamp() - generated <= 900:
            return
        deadlines = self._deadlines(now)
        # Recheck the installation's current ceiling on both acceptance and
        # reuse. A cached 100% target must expire if the user lowers the limit.
        for key, record in plan.get("targets", {}).items():
            if not isinstance(record, dict):
                continue
            value, deadline = _number(record.get("soc_percent")), _stamp(record.get("deadline"))
            if (key in deadlines and value is not None and self._effective_min_soc() <= value <= self._options["grid_max_soc_percent"]
                    and deadline == deadlines[key] and record.get("unreachable") is False
                    and record.get("source") == "own_deterministic_planner" and self._pv_metadata_matches(record)
                    and (not self._real_tariff() or self._tariff_metadata_matches(record, now))):
                self._memory["target_cache"][key] = {**record, "soc_percent": value,
                    "deadline": datetime.fromtimestamp(deadline, _TZ).isoformat(),
                    "accepted_at": generated, "season": plan.get("season"),
                    "source": "own_deterministic_planner", "generated_at": plan["generated_at"]}

    def _target(self, now):
        if self._custom_g11(now):
            program = self._tou_program(now)
            if program.get("valid"):
                row = program["rows"][program["active_slot"]-1]
                return row["soc"], row["grid_charge_allowed"], "g11_schedule"
            return self._effective_min_soc(), False, "invalid_tariff_configuration"
        if self._real_tariff():
            return self._tariff_target(now)
        winter, night, _, _, _ = self._window(now)
        key = "night" if night else "peak"
        saved = self._memory["target_cache"].get(key, {})
        if not isinstance(saved, dict):
            saved = {}
        value = _number(saved.get("soc_percent"))
        deadline, accepted = _stamp(saved.get("deadline")), _stamp(saved.get("generated_at"))
        floor = self._effective_min_soc()
        generated = datetime.fromtimestamp(accepted, _TZ) if accepted is not None else None
        summer_normal = not winter and value == floor and saved.get("emergency") is False
        valid_cache = (None not in (value, deadline, accepted) and floor <= value <= self._options["grid_max_soc_percent"] and
                deadline == self._deadlines(now)[key] and 0 <= now.timestamp() - accepted <= 86400
                and accepted < deadline and self._deadlines(generated)[key] == deadline
                and (self._winter_share(generated) > 0) == winter
                and saved.get("season") == ("winter" if winter else "summer")
                and saved.get("source") == "own_deterministic_planner" and saved.get("unreachable") is False
                and self._pv_metadata_matches(saved)
                and isinstance(saved.get("emergency"), bool) and isinstance(saved.get("grid_charge_allowed"), bool)
                and (winter or saved["emergency"] is (not summer_normal)))
        # Without a verified forecast, a summer preference cannot justify
        # grid charging. The existing reserve remains the emergency floor.
        # TOU stores the hard charge ceiling, not the planned SoC target.
        fallback = floor if self._summer_policy(now) else seasonal_fallback(self._winter_share(now),
            self._options["grid_max_soc_percent"], self._options["winter_weather_soc_percent"], floor)
        selected, emergency, source = (value, saved.get("emergency") is True, "dated_cache") if valid_cache else (
            fallback, not winter, "winter_fallback" if winter else "summer_emergency_fallback")
        plan = self._memory.get("plan", {})
        live = self._live_record(plan, key, now)
        if live and plan.get("status") == "ok" and valid_cache:
            source = "own_plan"
        raised = self._memory["safety_raise"].get(key, {})
        if isinstance(raised, dict):
            raised_value, raised_deadline = _number(raised.get("soc_percent")), _stamp(raised.get("deadline"))
            generated = _stamp(raised.get("generated_at"))
            if (raised_value is not None and selected < raised_value <= self._options["grid_max_soc_percent"] and
                    raised_deadline == self._deadlines(now)[key] and generated is not None and
                    0 <= now.timestamp()-generated <= 86400 and
                    raised.get("source") == "own_deterministic_planner" and self._pv_metadata_matches(raised)):
                return raised_value, not winter, "unreachable_plan_raise"
        return selected, emergency, source

    def _activity_charge(self, plan, now):
        """Display only. An eligible window alone does not imply a grid charge."""
        rows = plan.get("rows")
        if not isinstance(rows, list) or self._custom_g11(now) or plan.get("status") not in ("ok", "unreachable"):
            return None
        starts = [at for row in rows if isinstance(row, dict) and row.get("protected") is False
                  and (_number(row.get("grid_charge_kw")) or 0) > 0
                  and (at := _stamp(row.get("timestamp"))) is not None and at > now.timestamp()]
        if not starts:
            return None
        start = min(starts)
        # Match the simulation's first deadline strictly after this interval.
        deadlines = self._deadlines(now)
        key = min((k for k, end in deadlines.items() if end > start), key=deadlines.get, default=None)
        record = self._live_record(plan, key, now) if key is not None else None
        if not record or record.get("grid_charge_allowed") is not True:
            return None
        at = datetime.fromtimestamp(start, _TZ)
        return at.strftime("%H:%M" if at.date() == now.date() else "%d.%m, godz. %H:%M"), _number(record["soc_percent"])

    def _live_record(self, plan, key, now):
        if not isinstance(plan, dict) or plan.get("source") != "own_deterministic_planner" or plan.get("quality") != "valid":
            return None
        if plan.get("season") != ("winter" if self._window(now)[0] else "summer"):
            return None
        generated = _stamp(plan.get("generated_at"))
        targets = plan.get("targets")
        record = targets.get(key) if isinstance(targets, dict) else None
        if generated is None or not 0 <= now.timestamp()-generated <= 300 or not isinstance(record, dict):
            return None
        value = _number(record.get("soc_percent"))
        if (value is None or not self._effective_min_soc() <= value <= self._options["grid_max_soc_percent"] or
                key not in self._deadlines(now) or _stamp(record.get("deadline")) != self._deadlines(now)[key] or
                record.get("source") != "own_deterministic_planner" or not self._pv_metadata_matches(record)):
            return None
        if self._real_tariff() and not self._tariff_metadata_matches(record, now):
            return None
        return record

    def _tariff_metadata_matches(self, record, now):
        identity = tariff_identity(self._options, self._tariff_context(now))
        return all(record.get(key) == value for key, value in identity.items())

    def _target_key(self, now):
        if not self._real_tariff():
            return "night" if self._window(now)[1] else "peak"
        deadlines = self._deadlines(now)
        return min(deadlines, key=deadlines.get) if deadlines else None

    def _tariff_target(self, now, key=None):
        floor = self._effective_min_soc()
        if not self._tariff_control_ok(now):
            return floor, False, "invalid_tariff_configuration"
        key = self._target_key(now) if key is None else key
        winter = self._window(now)[0]
        cache = self._memory["target_cache"].get(key, {})
        value, created, deadline = _number(cache.get("soc_percent")), _stamp(cache.get("generated_at")), _stamp(cache.get("deadline"))
        valid = (key is not None and value is not None and floor <= value <= self._options["grid_max_soc_percent"]
                 and created is not None and 0 <= now.timestamp()-created <= 86400
                 and deadline == self._deadlines(now)[key] and created < deadline
                 and cache.get("source") == "own_deterministic_planner" and cache.get("unreachable") is False
                 and cache.get("season") == ("winter" if winter else "summer")
                 and isinstance(cache.get("emergency"), bool) and isinstance(cache.get("grid_charge_allowed"), bool)
                 and self._pv_metadata_matches(cache) and self._tariff_metadata_matches(cache, now))
        live = self._live_record(self._memory.get("plan", {}), key, now) if key is not None else None
        fallback = floor if self._summer_policy(now) else seasonal_fallback(self._winter_share(now),
            self._options["grid_max_soc_percent"], self._options["winter_weather_soc_percent"], floor)
        # A live record at the same deadline does not prove it supplied the cached target.
        live_accepted = (live is not None and live.get("unreachable") is False
                         and created == _stamp(self._memory["plan"].get("generated_at"))
                         and value == _number(live.get("soc_percent")))
        selected, emergency, source = (value, cache["emergency"], "own_plan" if live_accepted else "dated_cache") if valid else (
            fallback, not winter, "winter_fallback" if winter else "summer_emergency_fallback")
        raised = self._memory["safety_raise"].get(key, {})
        rv, generated = _number(raised.get("soc_percent")), _stamp(raised.get("generated_at"))
        if (key is not None and rv is not None and selected < rv <= self._options["grid_max_soc_percent"]
                and _stamp(raised.get("deadline")) == self._deadlines(now)[key]
                and generated is not None and 0 <= now.timestamp()-generated <= 86400
                and raised.get("source") == "own_deterministic_planner"
                and self._pv_metadata_matches(raised) and self._tariff_metadata_matches(raised, now)):
            return rv, not winter, "unreachable_plan_raise"
        return selected, emergency, source

    def _pv_metadata_matches(self, record):
        mode = self._options.get("pv_forecast_mode", "whole_system")
        if record.get("pv_forecast_mode") != mode:
            return False
        installed = _number(self._options.get("pv_peak_kwp"))
        if installed is None or installed != _number(record.get("pv_peak_kwp")):
            return False
        reference = self._pv_reference_capacity()
        if mode == "whole_system" and reference is None:
            return "pv_forecast_reference_kwp" in record and record["pv_forecast_reference_kwp"] is None
        return _number(reference) is not None and _number(reference) == _number(record.get("pv_forecast_reference_kwp"))

    async def _async_update_data(self):
        try:
            return await self._update_with_cvl()
        except BaseException:
            if self._memory["cvl_journal"]:
                async with self._lock:
                    await cvl.restore(self)
            raise

    async def _update_with_cvl(self):
        async with self._lock:
            if self._stopped:
                return self.data
            now = self._now()
            if self.mode == "active" and self._setup_parameter_issues(now) and not self._memory["top_balance"]:
                self._memory["mode"] = "shadow"
                self._record_mode_intent("active", "activation_blocked")
                self._startup_control_issue = None
                await self._save()
            initial_record_changed = self._prepare_initial_window(now)
            bound = self._soc_lower_bound()
            guard = self._memory["soc_floor_guard"]
            if bound is not None and bound != guard.get("lower_bound"):
                self._memory["soc_floor_guard"] = {"lower_bound": bound}
                if guard.get("lower_bound") is not None:
                    self._memory["plan"] = {}
                    self._memory["target_cache"] = {}
                    self._memory["safety_raise"] = {}
                    self._plan_due = 0
            # PV power has its own forecast context. An optional PV source
            # added by an update must not look like a changed actuator mapping.
            context = {"topology": self._options["topology"],
                       "sources": {key: value for key, value in self._sources.items() if key != "pv_power"},
                       "combined_output_limit_kw": self._options["combined_output_limit_kw"]}
            hardware_context = {key: self._options[key] for key in
                                ("inverter_model", "inverter_phases", "connection_phases", "inverter_phase")}
            if hardware_context != {"inverter_model": "custom", "inverter_phases": 3,
                                    "connection_phases": 3, "inverter_phase": "L1"}:
                # Leave legacy context byte-for-byte compatible at migration.
                # A later explicit hardware choice invalidates old forecasts
                # and targets, without resetting Solcast request accounting.
                context["hardware"] = hardware_context
            if self._real_tariff():
                context["tariff"] = {key: self._options.get(key) for key in
                    ("tariff_profile", "tariff_clock_basis", "tariff_contract_confirmed")}
            previous_context = self._memory["metering_context"]
            previous_sources = previous_context.get("sources")
            if isinstance(previous_sources, dict) and "pv_power" in previous_sources:
                # Normalize stores written by 2.9.0 without dropping any real
                # source changes or altering a deliberately saved observation mode.
                previous_context = {**previous_context, "sources": {
                    key: value for key, value in previous_sources.items() if key != "pv_power"}}
            if context["topology"] == "load_with_external_ct":
                context["load_scope"] = "deye_total"
                if previous_context == {k: v for k, v in context.items() if k != "load_scope"}:
                    # Drop estimates made with the old LOAD contract while
                    # keeping the acknowledged installation and control mode.
                    self._memory["plan"] = {}
                    self._memory["target_cache"] = {}
                    self._memory["load_profiles"] = {}
                    self._memory["safety_raise"] = {}
                    self._plan_due = 0
                    previous_context = context
            if context != previous_context:
                if previous_context or self._options["topology"] == "load_with_external_ct":
                    # A compatible metadata revision invalidates the plan,
                    # not the operator's authority. A real tariff, mapping or
                    # hardware change must pass the approved settings flow.
                    compatible = bool(previous_context) and all(
                        context.get(k) == previous_context.get(k)
                        for k in ("topology", "sources", "hardware", "combined_output_limit_kw", "tariff"))
                    if self.mode == "active" and compatible and not self._owner_conflicts():
                        self._record_mode_intent("active", "metering_context_recheck")
                        self._check_startup_control(initial=True)
                    elif self.mode == "active":
                        self._memory["mode"] = "shadow"
                        self._record_mode_intent("shadow", "metering_context_changed")
                    self._memory["plan"] = {}
                    self._memory["target_cache"] = {}
                    self._memory["safety_raise"] = {}
                    self._memory["load_profiles"] = {}
                    self._memory["current_policy"] = {}
                    if context.get("tariff") != previous_context.get("tariff"):
                        self._memory["initial_charge_window"] = {}
                    self._plan_due = 0
            if context != self._memory["metering_context"]:
                self._memory["metering_context"] = deepcopy(context)
            self._ensure_forecast_context()
            inputs = self._read_inputs(now)
            pv_observation = self._update_pv_shortfall(now)
            self._record_slot_measurements(now, inputs)
            if self.mode == "active" and self._startup_control_issue is not None:
                self._check_startup_control()
            conflicts = self._owner_conflicts()
            if self.mode == "active" and conflicts and (self._startup_control_issue is None or self._manual_start_waiting):
                # A new owner invalidates the operator's queued Start. Do not
                # wait for the other controller to disappear and then take over.
                self._memory["mode"] = "shadow"
                self._record_mode_intent("shadow", "ownership_conflict")
                self._manual_start_waiting = False
                self._startup_control_issue = None
                self._last_error = "ownership_conflict"
                await self._save()
            if self._startup_control_issue is None:
                self._manual_start_waiting = False
            active = self.mode == "active" and self._startup_control_issue is None
            floor = self._effective_min_soc()
            top_control = None
            reconciling = False
            program = self._tou_program(now)
            if self.mode == "active" and not conflicts and self._options["topology"] in _TOPOLOGY_WORK_MODES:
                hardware_changes = [self._watch_setting(key, wanted, now)
                                    for key, wanted in self._expected_hardware_settings().items()]
                if any(hardware_changes):
                    await self._save()
            if self._memory["cvl_journal"] and (not active or not self._memory["top_balance"].get("enabled")
                    or not self._hardware_modes_ok() or not self._clocks_ok(now)
                    or not self._top_balance_record_valid(self._memory["top_balance"])
                    or self._summer_record_active()):
                await cvl.restore(self)
            if self._balance_request:
                await self._try_balance_start()
            if self._memory["top_balance"] and active and self._summer_record_active():
                await self._summer_tick(now, inputs, restore=True)
            if self._memory["top_balance"] and self._summer_record_active():
                top_control = {"runtime_reason": "summer_limit_restoring", "next_a": 0}
            elif self._memory["top_balance"]:
                top_control = (await self._top_balance_with_reconciliation(inputs, now) if active
                               else {"runtime_reason": "top_balance_restoring", "next_a": 0,
                                     "top_balance_phase": "waiting_for_safety"})
            elif active and not self._balance_request:
                # Sample the original slot settings before a maintenance pause
                # can turn them off. Readbacks close the same notices below.
                modes_match = self._hardware_modes_ok()
                if self._watch_tou_settings(program, now, detect=modes_match,
                        detect_switches=modes_match and (not self._real_tariff() or not self._tou_defaults_pending(program, now))):
                    await self._save()
                reconciling = await self._reconcile_hardware(now)
            safety_grid = self._grid_input(inputs, now, floor, False, safety_only=True)
            safety = self._controller(safety_grid)
            modes_ok = self._hardware_modes_ok()
            if top_control is not None or reconciling:
                pass
            elif active and self._balance_request and inputs["current_a"] == 0:
                # A pending start at confirmed zero must not prepare slots or
                # open charging. Keep all live protective reductions below.
                pass
            elif active and not modes_ok:
                if not self._real_tariff():
                    await self._disable_gc(reason="hardware_mode_mismatch")
                await self._grid_attempt(0, now.timestamp(), force=True, reason="hardware_mode_mismatch")
            elif active:
                if safety.get("write"):
                    await self._grid_attempt(safety["next_a"], now.timestamp(), force=True, reason=safety.get("reason"))
                _, night, afternoon, _, slot = self._window(now)
                unsafe_charge = not inputs["telemetry_valid"] and not self._zero_current_gc_ready(inputs, safety_grid, now, slot)
                if not (night or afternoon) or unsafe_charge:
                    if not self._real_tariff():
                        await self._disable_gc(reason="telemetry_invalid" if unsafe_charge else "tariff_window_closed")
                await self._repair_floor(now)
            plan = self._memory.get("plan", {})
            if now.timestamp() >= self._plan_due:
                self._start_planning(now, inputs)
            # Forecast network/database IO runs in a separate task. Safety and
            # the actuator always use a new local state snapshot every tick.
            now = self._now()
            inputs = self._read_inputs(now)
            target, emergency, target_source = self._target(now)
            previous_policy = self._memory["current_policy"]
            policy = update_policy(self._grid_input(inputs, now, target, emergency), previous_policy)
            self._memory["current_policy"] = policy
            # Persist latch transitions before any hardware action. Store failure
            # blocks ordinary starts; stopping and immediate safety remain allowed.
            if initial_record_changed or any(previous_policy.get(k) != policy.get(k) for k in ("deadline", "stopped")):
                try:
                    await self._save()
                except Exception:
                    self._memory["current_policy"] = {**policy, "stopped": True, "observed_at": None}
                    self._last_error = "current_policy_store_failed"
            request_grid = self._grid_input(inputs, now, target, emergency)
            control = self._controller(request_grid)
            control.update(describe_current_wait(request_grid))
            modes_ok = self._hardware_modes_ok()
            if top_control is not None or reconciling or not modes_ok:
                if active and self._summer_record_active():
                    await self._summer_tick(now, inputs, restore=True)
                elif not self._summer_record_active():
                    self._summer_status = {"status": "inactive"}
            if top_control is not None:
                # TOP BALANCE supplies its own decision, while the shared input
                # still has the validated switch readback for the current slot.
                control = {**top_control, "grid_charge_enabled": request_grid["grid_charge_enabled"]}
            elif self.mode == "active" and self._startup_control_issue is not None:
                control["runtime_reason"] = "waiting_for_startup_control"
            elif self._balance_request and inputs["current_a"] == 0:
                control.update(runtime_reason="top_balance_pending", next_a=0, write=False)
            elif reconciling:
                control.update(runtime_reason="correcting_inverter_settings", next_a=0)
            elif active and not modes_ok:
                if not self._real_tariff():
                    await self._disable_gc(reason="hardware_mode_mismatch")
                await self._grid_attempt(0, now.timestamp(), force=True, reason="hardware_mode_mismatch")
                control["runtime_reason"] = "hardware_mode_mismatch"
            elif active:
                releasing = await self._summer_tick(now, inputs, restore=control.get("next_a", 0) > 0)
                if not releasing:
                    await self._run_driver(inputs, control, target, emergency, now)
                else:
                    control["runtime_reason"] = "summer_limit_restoring"
                observed_at = self._now()
                if self._watch_tou_settings(self._tou_program(observed_at), observed_at, detect=False):
                    await self._save()
            if not active and self._summer_record_active():
                await self._summer_tick(self._now(), self._read_inputs(self._now()), restore=True)
            active = self.mode == "active" and self._startup_control_issue is None
            target_key = self._target_key(now)
            target_deadline = (datetime.fromtimestamp(self._deadlines(now)[target_key], _TZ).isoformat()
                               if target_key is not None else None)
            if self._custom_g11(now):
                program = self._tou_program(now)
                target_deadline = program.get("active_end")
                target_key = f"g11_slot_{program['active_slot']}" if program.get("valid") else None
            public_plan = deepcopy(plan)
            public_plan["tariff_slot_targets"] = ([] if self._custom_g11(now) else remember_tariff_slot_targets(now,
                {**self._options, "_soc_source": self._sources.get("soc")},
                tariff_slot_targets(now, self._options, public_plan,
                    inputs["soc"] if inputs["soc_valid"] else None, floor),
                self._memory["tariff_slot_history"]))
            history = self._soc_history if self._soc_history.get("source") == self._sources.get("soc") else {}
            # The trace is display-only, never a fallback for live telemetry.
            public_plan["soc_trace"] = history.get("trace", [])
            public_plan["tariff_slot_targets"] = add_actual_soc(public_plan["tariff_slot_targets"], history)
            self._observe_charge_stop(self._now(), observe_external=True)
            if self._update_solar_sell_notice() or self._charge_stop_dirty or now.timestamp()-self._last_save_ts >= 60:
                try:
                    await self._save()
                except Exception:
                    self._last_error = "periodic_store_failed"
            panel_options = self.options
            configuration_notice = (SOLAR_SELL_OFF_MESSAGE
                if self._memory["solar_sell_notice"].get("off") is True else None)
            # Report confirmed differences also in observation, without creating
            # a persistent correction notice or issuing commands in that mode.
            tou_mismatches = [row for row in self._tou_switch_mismatches(
                self._tou_program(now), include_unknown=False)
                if self._real_tariff() and row["slot"] != self._memory["top_balance"].get("slot")]
            tou_notice = None
            if tou_mismatches:
                slots = ", ".join(str(row["slot"]) for row in tou_mismatches)
                tou_notice = f"Grid Charge różni się od ustawień wybranej taryfy. Sloty TOU: {slots}."
            planning = self._plan_task is not None and not self._plan_task.done()
            sequence = getattr(self, "_runtime_error_sequence", 0)
            code = runtime_message(self._last_error)[0] if self._last_error else None
            # History retains old events. Keep a live occurrence only if it
            # was observed again or its specific blocking condition persists.
            ongoing = ((code == "battery_low_soc_unavailable" and bound is None)
                       or (code == "ownership_conflict" and bool(conflicts))
                       or (code == "restored_active_preflight_failed" and self._startup_control_issue is not None)
                       or (code == "top_balance_restore_invalid" and control.get("top_balance_phase") == "restore_error"))
            current_error = self._last_error if (
                ongoing or sequence != getattr(self, "_published_error_sequence", 0)) else None
            self._published_error_sequence = sequence
            control["summer_control"] = deepcopy(self._summer_status)
            if self._custom_g11(now) and top_control is None:
                live_program = self._tou_program(now)
                if live_program.get("valid"):
                    control["g11_slot"] = deepcopy(live_program["rows"][live_program["active_slot"]-1])
            return {"mode": self.mode, "owner": {"active": active, "conflicts": self._owner_conflicts()},
                    "configuration_blockers": self._configuration_blockers(now),
                    "status": control.get("runtime_reason", "active" if active else "shadow"),
                    "error": self._last_error, "conflicts": conflicts,
                    "current_error": current_error,
                    "runtime_activity": runtime_activity(self.mode, control, inputs, planning=planning,
                        next_charge=self._activity_charge(plan, now) if active and not top_control
                        and control.get("current_hold_reason") == "tariff_window_closed"
                        and inputs["soc_valid"] and inputs["telemetry_valid"] else None),
                    "hardware_notices": self.hardware_notices,
                    "configuration_notice": configuration_notice,
                    "runtime_notice": runtime_notice(self.mode, control, inputs),
                    "runtime_error_history": deepcopy(self._memory["runtime_error_history"]["events"]),
                    "startup_control_issue": self._startup_control_issue if self.mode == "active" else None,
                    "mode_intent": deepcopy(self._memory["mode_intent"]),
                    "mode_history": deepcopy(self._memory["mode_history"].get("events", [])),
                    "top_balance": {key: self._memory["top_balance"].get(key) for key in ("enabled", "target", "max_voltage_v", "end_current_a", "module_current_entities")},
                    "top_balance_completed": self._memory["top_balance_result"].get("completed") is True,
                    "top_balance_ended_at": self._memory["top_balance_result"].get("ended_at"),
                    "inputs": inputs, "plan": public_plan, "pv_observation": pv_observation,
                    "summer_control": deepcopy(self._summer_status),
                    "tariff_calendar": panel_options["tariff_calendar"],
                    "physical_tou": panel_options.get("physical_tou", {}),
                    "tou_switch_mismatches": tou_mismatches,
                    "tou_switch_notice": tou_notice,
                    "hardware_profile": panel_options["hardware_profile"],
                    "effective_hardware_limits": panel_options["effective_hardware_limits"],
                    "panel_configuration": {key: panel_options.get(key) for key in (
                        "topology", "min_soc_lower_bound", "entity_prefix", "battery_source_profile")},
                    "command_diagnostics": deepcopy(self._command_diagnostics),
                    "current_mode_issues": self._hardware_mode_issues(),
                    "charge_stop_events": [{**deepcopy(row), "reason_code": row.get("reason"),
                                            "reason": charge_stop_reason(row.get("reason"))}
                                           for row in self._memory["charge_stop_history"]["events"]],
                    "control": {**control, "target_soc": target,
                        "target_source": target_source, "deadline": target_deadline,
                        "target_deadline": target_deadline, "target_key": target_key,
                        "requested_a": control.get("next_a"), "read_setting_a": inputs["current_a"],
                        "actual_battery_w": inputs["battery_power"]},
                    "slot_measurements": deepcopy(self._memory["slot_measurements"]),
                    "profiles": deepcopy(self._memory["load_profiles"]),
                    "effective_loads": self.effective_loads, "loads_revision": self.loads_revision,
                    "planning": planning,
                    "waiting_for_plan_inputs": self._waiting_for_plan_inputs,
                    "post_save_activation": self._post_save_status(),
                    "solcast": {**self._redact(self._solcast_status),
                        "api_configured": bool(self._options.get("solcast", {}).get("api_key")),
                        "api_enabled": self._solcast_configured()},
                    "settings": self.options, "sources": dict(self._sources),
                    "updated_at": now.isoformat(), "physical_confirmation": False}
