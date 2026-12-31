"""Authenticated admin API for the bundled panel; no generic service proxy."""
import asyncio
from datetime import datetime, timedelta, timezone
from functools import partial
import re

import probatio as vol
from homeassistant.components import websocket_api
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry
from .const import DOMAIN, DEFAULT_OPTIONS, DEFAULT_SOURCES, VERSION, active_source
from .updates import DATA_UPDATES
from .appearance import DATA_APPEARANCE
from .tariff_calendar import calendar_operators, calendar_profiles
from .tariff_settings import selectable_tariffs
from .tariff_costs import compare_import, periods
from .post_save import post_save_status, cancel_all_post_save, get_post_save_manager
from .runtime_messages import CONFIGURATION_MESSAGES, ConfigurationIssue


def _coordinator(hass):
    entries = hass.data.get(DOMAIN, {})
    return next(iter(entries.values())) if entries else None


def _payload(coordinator, updates=None):
    options = coordinator.options
    hass = getattr(coordinator, "hass", None)
    completion = post_save_status(hass, coordinator.entry.entry_id) if hass is not None else {
        "status": "idle", "reason": None, "issues": [], "updated_at": None,
        "plan_source": None, "plan_reason": None}
    data = coordinator.data or {}
    # Overlay the live request even when the last completed poll predates Start.
    request = getattr(coordinator, "top_balance_request", None)
    status_cvl = getattr(coordinator, "cvl_status", None)
    if status_cvl:
        data = {**data, "cvl": status_cvl}
    if request:
        data = {**data, "top_balance_request": request}
    return {"entry_id": coordinator.entry.entry_id, "mode": coordinator.mode, "data": data,
        "backend_version": VERSION,
        "hardware_notices": getattr(coordinator, "hardware_notices", []),
        "season_calendar": getattr(coordinator, "season_calendar", None),
        "top_balance_modules": getattr(coordinator, "top_balance_modules", []),
        "post_save_activation": completion,
        "updates": updates.status if updates is not None else {
            "status": "not_checked", "latest_version": None, "checked_at": None,
            "retry_at": None, "reason": None, "release_url": None, "marketplace_url": "/marketplace", "stale": False},
        "effective_loads": coordinator.effective_loads, "loads_revision": coordinator.loads_revision,
        "options": {**{k: options.get(k, v) for k, v in DEFAULT_OPTIONS.items()},
                    **{k: options.get(k) for k in (
                        "min_soc_lower_bound", "min_soc_bound_valid", "effective_min_soc_percent", "min_soc_inverter_threshold",
                        "min_soc_write_min", "min_soc_write_max", "min_soc_write_step",
                        "hardware_profile", "effective_hardware_limits", "tariff_calendar", "physical_tou", "g11_schedule_status", "entity_prefix")}},
        "sources": {key: value for key, value in {**DEFAULT_SOURCES, **options.get("sources", {})}.items()
                    if active_source(key, options)}}


def _panel_payload(hass, coordinator):
    result = _payload(coordinator, hass.data.get(DATA_UPDATES))
    result["price_catalog"] = getattr(hass.data.get("deye_ems_prices"), "table", {})
    manager = hass.data.get(DATA_APPEARANCE)
    result["appearance"] = {"color_scheme": getattr(manager, "color_scheme", "royal")}
    registry = entity_registry.async_get(hass)
    prefix = f"{coordinator.entry.entry_id}_"
    # The registry returns actual entity IDs, including names changed by the user.
    result["history_entities"] = {
        row.unique_id.removeprefix(prefix): row.entity_id
        for row in entity_registry.async_entries_for_config_entry(registry, coordinator.entry.entry_id)
        if row.platform == DOMAIN and row.disabled_by is None and row.unique_id.startswith(prefix)
    }
    return result


@websocket_api.websocket_command({vol.Required("type"): "deye_ems/status", vol.Optional("edit_id"): str})
@websocket_api.require_admin
@websocket_api.async_response
async def status(hass, connection, msg):
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "Deye EMS is not loaded")
        return
    payload = _panel_payload(hass, coordinator)
    if msg.get("edit_id"):
        # A browser can reconnect with an ID from a retired coordinator.
        # Report validity without creating any edit or changing control mode.
        payload["configuration_edit_valid"] = get_post_save_manager(hass).touch_edit(coordinator, msg["edit_id"])
    connection.send_result(msg["id"], payload)


@websocket_api.websocket_command({vol.Required("type"): "deye_ems/tariff_catalog"})
@websocket_api.require_admin
@websocket_api.async_response
async def tariff_catalog(hass, connection, msg):
    """Embedded public rules only; no source, device, history or network calls."""
    connection.send_result(msg["id"], {"backend_version": VERSION,
        "operators": [row for row in calendar_operators() if row["operator_id"] == "tauron_dystrybucja"],
        "profiles": selectable_tariffs(calendar_profiles())})


@websocket_api.websocket_command({vol.Required("type"): "deye_ems/ems_savings",
    vol.Required("entity"): str, vol.Required("slots"): [dict], vol.Optional("hours"): int,
    vol.Optional("start_date"): str, vol.Optional("end_date"): str,
    vol.Required("prices"): dict})
@websocket_api.require_admin
@websocket_api.async_response
async def ems_savings(hass, connection, msg):
    co = _coordinator(hass)
    try:
        from .ems_savings import compare
        entity = msg["entity"]
        state = hass.states.get(entity) if re.fullmatch(r"sensor\.[a-z0-9_]+", entity) else None
        if (not state or state.attributes.get("unit_of_measurement") not in ("kWh", "Wh", "MWh")
                or state.attributes.get("state_class") != "total_increasing"):
            raise ValueError("Wybierz rosnący licznik importu w porównaniu taryf.")
        result = await compare(co, hass, msg)
    except ValueError as err:
        connection.send_error(msg["id"], "invalid_request", str(err))
        return
    except Exception:
        connection.send_error(msg["id"], "history_unavailable", "Historia porównania TOU jest niedostępna.")
        return
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command({vol.Required("type"): "deye_ems/tariff_costs",
    vol.Required("entity"): str, vol.Required("rates"): dict, vol.Optional("year"): str})
@websocket_api.require_admin
@websocket_api.async_response
async def tariff_costs(hass, connection, msg):
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "Deye EMS nie jest załadowany.")
        return
    try:
        entity = msg["entity"].strip()
        state = hass.states.get(entity) if re.fullmatch(r"sensor\.[a-z0-9_]+", entity) else None
        if (state is None or state.attributes.get("unit_of_measurement") not in ("kWh", "Wh", "MWh")
                or state.attributes.get("state_class") != "total_increasing"):
            raise ValueError("Wybierz rosnący licznik energii pobranej z sieci w Wh, kWh lub MWh.")
        basis = coordinator.options.get("tariff_clock_basis", "local")
        now = datetime.now(timezone.utc)
        if msg.get("year") not in (None, str(periods(now, basis)[1].year)):
            raise ValueError("Zmieniono rok rozliczenia. Odśwież stawki.")
        compare_import([], msg["rates"], now, basis)
        # Another tab may submit a different meter or rates while Recorder
        # is busy. Older replies must not replace the latest history series.
        coordinator.tariff_cost_request = getattr(coordinator, "tariff_cost_request", 0) + 1
        request = coordinator.tariff_cost_request
        _, start, end = periods(now, basis)
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.statistics import statistics_during_period
        job = partial(statistics_during_period, hass, start.astimezone(timezone.utc) - timedelta(hours=1), end,
                      {entity}, "hour", {"energy": "kWh"}, {"sum"})
        stats = await asyncio.wait_for(get_instance(hass).async_add_executor_job(job), 20)
        result = compare_import(stats.get(entity, []), msg["rates"], now, basis)
        if request == coordinator.tariff_cost_request:
            coordinator.tariff_cost_history = result
    except ValueError as err:
        connection.send_error(msg["id"], "invalid_request", str(err))
        return
    except Exception:
        connection.send_error(msg["id"], "history_unavailable", "Nie udało się odczytać godzinowej historii importu.")
        return
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command({vol.Required("type"): "deye_ems/command",
    vol.Required("command"): vol.In(("recalculate", "mode", "option", "load_save", "load_delete", "load_toggle", "season_dates", "season_retention", "check_updates", "top_balance", "cvl_config", "top_balance_module", "dismiss_hardware_notice", "edit_begin", "edit_end", "edit_validate", "color_scheme", "g11_schedule")),
    vol.Optional("edit_id"): str,
    vol.Optional("notice_id"): str,
    vol.Optional("g11_schedule"): [dict],
    vol.Optional("season_dates"): dict,
    vol.Optional("season_retention"): dict,
    vol.Optional("mode"): vol.In(("shadow", "active")),
    vol.Optional("original_energy_entity"): str, vol.Optional("channel"): dict,
    vol.Optional("expected_loads_revision"): str,
    vol.Optional("enabled"): bool,
    vol.Optional("max_voltage_v"): vol.Any(float, int),
    vol.Optional("end_current_a"): vol.Any(float, int),
    vol.Optional("cvl_config"): dict,
    vol.Optional("module_current_entities"): [str],
    vol.Optional("original_module_entity"): str, vol.Optional("module_entity"): str,
    vol.Optional("key"): str, vol.Optional("value"): vol.Any(float, int, str, type(None))})
@websocket_api.require_admin
@websocket_api.async_response
async def command(hass, connection, msg):
    if msg["command"] == "mode" and msg.get("mode") == "shadow":
        # Revoke waiting activation even while the config entry is reloading.
        cancel_all_post_save(hass)
    coordinator = _coordinator(hass)
    if coordinator is None:
        connection.send_error(msg["id"], "not_loaded", "Deye EMS is not loaded")
        return
    try:
        if msg["command"] in ("option", "load_save", "load_delete", "load_toggle", "season_dates", "season_retention", "top_balance_module", "g11_schedule"):
            if not get_post_save_manager(hass).allows_edit(coordinator, msg.get("edit_id")):
                raise ValueError("Sesja edycji wygasła lub została przerwana. Otwórz ją ponownie.")
        if msg["command"] in ("edit_begin", "edit_end", "edit_validate"):
            edit_id = msg.get("edit_id")
            if not isinstance(edit_id, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{8,100}", edit_id):
                raise ValueError("Nieprawidłowa sesja edycji EMS.")
            manager = get_post_save_manager(hass)
            if msg["command"] == "edit_begin":
                await manager.begin_edit(coordinator, edit_id)
            elif msg["command"] == "edit_end":
                manager.finish_edit(coordinator, edit_id)
            elif not manager.allows_edit(coordinator, edit_id):
                raise ValueError("Sesja edycji wygasła lub została przerwana.")
        elif msg["command"] == "color_scheme":
            manager = hass.data.get(DATA_APPEARANCE)
            if manager is None:
                raise ValueError("Ustawienia kolorystyki są niedostępne.")
            await manager.async_set_color_scheme(msg.get("value"))
        elif msg["command"] == "check_updates":
            updates = hass.data.get(DATA_UPDATES)
            if updates is None:
                raise ValueError("Sprawdzanie aktualizacji nie jest jeszcze dostępne. Odśwież panel.")
            try:
                await updates.async_check()
            except Exception:
                # Unexpected failures must not echo HTTP bodies or credentials.
                connection.send_error(msg["id"], "update_check_failed", "Nie udało się sprawdzić aktualizacji.")
                return
        elif msg["command"] == "recalculate":
            await coordinator.async_recalculate()
        elif msg["command"] == "mode":
            if msg["mode"] == "active" and get_post_save_manager(hass).is_editing(coordinator.entry.entry_id):
                raise ValueError("Najpierw zakończ otwartą edycję ustawień.")
            await coordinator.async_set_mode(msg["mode"])
        elif msg["command"] == "cvl_config":
            await coordinator.async_configure_cvl(msg["cvl_config"])
        elif msg["command"] == "top_balance":
            await coordinator.async_set_top_balance(msg.get("enabled"), msg.get("value"),
                                                   msg.get("max_voltage_v"), msg.get("end_current_a"),
                                                   msg.get("module_current_entities"),
                                                   use_saved_modules="module_current_entities" not in msg, defer_start=True)
        elif msg["command"] == "top_balance_module":
            await coordinator.async_edit_top_balance_module(msg.get("original_module_entity"), msg.get("module_entity"))
        elif msg["command"] == "load_save":
            await coordinator.async_save_load(msg.get("original_energy_entity", ""), msg.get("channel"),
                expected_revision=msg.get("expected_loads_revision"))
        elif msg["command"] == "load_delete":
            await coordinator.async_delete_load(msg.get("original_energy_entity", ""),
                expected_revision=msg.get("expected_loads_revision"))
        elif msg["command"] == "load_toggle":
            await coordinator.async_toggle_load(msg.get("original_energy_entity", ""), msg.get("enabled"),
                expected_revision=msg.get("expected_loads_revision"))
        elif msg["command"] == "g11_schedule":
            await coordinator.async_save_g11_schedule(msg.get("g11_schedule"))
        elif msg["command"] == "season_dates":
            await coordinator.async_save_season_dates(msg.get("season_dates"))
        elif msg["command"] == "season_retention":
            await coordinator.async_save_season_retention(msg.get("season_retention"))
        elif msg["command"] == "dismiss_hardware_notice":
            await coordinator.async_dismiss_hardware_notice(msg["notice_id"])
        else:
            await coordinator.async_set_option(msg["key"], msg["value"])
    except ConfigurationIssue as err:
        connection.send_error(msg["id"], err.code, CONFIGURATION_MESSAGES[err.code])
        return
    except (ValueError, KeyError, HomeAssistantError) as err:
        connection.send_error(msg["id"], "invalid_request", str(err))
        return
    connection.send_result(msg["id"], _panel_payload(hass, coordinator))


@callback
def async_register(hass):
    websocket_api.async_register_command(hass, status)
    websocket_api.async_register_command(hass, command)
    websocket_api.async_register_command(hass, tariff_catalog)
    websocket_api.async_register_command(hass, tariff_costs)
    websocket_api.async_register_command(hass, ems_savings)

