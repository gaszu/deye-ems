"""Recorder entities for values calculated by the EMS dashboard."""

from datetime import datetime, timezone

from homeassistant.components.sensor import SensorEntity

from homeassistant.helpers import entity_registry as er

from .const import DOMAIN
from .entity import DeyeEMSEntity

FORECAST_COLUMNS = (
    ("timestamp", "Termin", None), ("pv_kw", "Moc PV", "kW"),
    ("load_kw", "Moc domu", "kW"), ("soc_percent", "SoC", "%"),
    ("grid_import_kw", "Pobór z sieci", "kW"),
)
SOLCAST_COLUMNS = (("p10_kwh", "P10"), ("p50_kwh", "P50"))
SOLCAST_COUNTERS = (("used", "Wykorzystane zapytania Solcast"),
                    ("limit", "Limit zapytań Solcast"),
                    ("remaining", "Pozostałe zapytania Solcast"))
SCALAR_VALUES = (
    ("inverter_label", "Zapisany model falownika", None, ("hardware_profile", "label")),
    ("solcast_setup", "Konfiguracja Solcast", None, ("solcast_settings", "setup")),
    ("solcast_feed", "Źródło i stan prognozy PV", None, ("solcast_settings", "feed")),
    ("solcast_source_updated", "Aktualizacja źródła prognozy PV", None, ("solcast_settings", "updated_at")),
    ("entity_prefix", "Prefiks encji Deye", None, ("source_config", "entity_prefix")),
    ("battery_source_profile", "Źródło danych baterii", None, ("source_config", "battery_source_profile")),
    # Keep the existing P50 key so Recorder history survives the upgrade.
    ("forecast_pv_current", "Bieżąca prognoza PV P50", "kW", ("pv_observation", "expected_kw")),
    ("forecast_pv_current_p10", "Bieżąca prognoza PV P10", "kW", ("pv_observation", "expected_p10_kw")),
    ("pv_surplus_credit_w", "Nadwyżka PV do ładowania", "W", ("control", "pv_surplus_credit_w")),
    ("net_grid_need_w", "Wyliczona potrzeba doładowania z sieci", "W", ("control", "net_grid_need_w")),
    ("battery_bms_cap", "Limit prądu BMS", "A", ("inputs", "bms_cap_a")),
    ("battery_charge_amps", "Aktualny prąd ładowania baterii", "A", ("inputs", "battery_charge_amps")),
    ("grid_charge_enabled", "Doładowanie z sieci", None, ("control", "grid_charge_enabled")),
    ("command_read_value", "Nastawa odczytana z Home Assistanta", "A", ("readback", "value_a")),
    ("command_intent_value", "Żądana nastawa z ostatniego odczytu", "A", ("readback", "intent_a")),
    ("command_read_at", "Czas sprawdzenia nastawy", None, ("readback", "at")),
    ("hardware_rated_power_kw", "Moc katalogowa falownika", "kW", ("hardware_profile", "rated_power_kw")),
    ("hardware_phase_max_power_kw", "Moc katalogowa na fazę", "kW", ("hardware_profile", "phase_max_power_kw")),
    ("hardware_max_charge_current_a", "Katalogowy maksymalny prąd ładowania", "A", ("hardware_profile", "max_charge_current_a")),
    ("hardware_battery_min_v", "Katalogowe minimalne napięcie baterii", "V", ("hardware_profile", "battery_min_v")),
    ("hardware_battery_max_v", "Katalogowe maksymalne napięcie baterii", "V", ("hardware_profile", "battery_max_v")),
    ("hardware_grid_passthrough_a", "Przepustowość GRID do LOAD", "A", ("hardware_profile", "grid_passthrough_a")),
    ("effective_inverter_max_power_kw", "Skuteczna moc falownika", "kW", ("effective_hardware_limits", "inverter_max_power_kw")),
    ("effective_inverter_phase_max_power_kw", "Skuteczna moc falownika na fazę", "kW", ("effective_hardware_limits", "inverter_phase_max_power_kw")),
    ("saved_tariff", "Zapisana taryfa", None, ("tariff_calendar", "tariff")),
    ("configured_topology", "Zapisany układ EMS", None, ("panel_configuration", "topology")),
    ("inverter_work_mode", "Odczyt trybu falownika", None, ("inputs", "inverter_work_mode")),
    ("minimum_soc_bound", "Minimalna dopuszczalna rezerwa", "%", ("panel_configuration", "min_soc_lower_bound")),
    ("engine_mode", "Tryb pracy EMS", None, ("snapshot", "mode")),
    ("engine_snapshot_at", "Ostatni odczyt silnika", None, ("snapshot", "updated_at")),
    ("engine_telemetry_valid", "Kontrola pomiarów EMS", None, ("inputs", "telemetry_valid")),
    ("engine_bms_valid", "Stan odczytu BMS", None, ("inputs", "bms_valid")),
    ("engine_top_balance", "Stan TOP BALANCE", None, ("top_balance", "enabled")),
    ("engine_plan_state", "Stan planu", None, ("snapshot", "overview_plan_state")),
    ("engine_plan_generated_at", "Czas obliczenia planu", None, ("plan", "generated_at")),
    ("engine_target_source", "Źródło bieżącego celu SoC", None, ("control", "target_source")),
    ("engine_tariff_zone", "Aktualna strefa taryfy", None, ("tariff_calendar", "current_zone")),
    ("engine_tariff_next_change", "Następna zmiana strefy", None, ("tariff_calendar", "next_change")),
    ("engine_command_read_status", "Zgodność nastawy w HA", None, ("readback", "status")),
    ("engine_next_current_change", "Najwcześniejsza zmiana prądu", None, ("control", "next_current_change_at")),
    ("selected_soc_deadline", "Termin następnego celu SoC", None, ("control", "target_deadline")),
    ("esp_connections", "Nawiązane połączenia ESPHome", None, ("report_stream", "connected_providers")),
    ("esp_providers", "Dostępne połączenia ESPHome", None, ("report_stream", "providers")),
    ("esp_bindings", "Przypisane źródła ESPHome", None, ("report_stream", "bindings")),
    ("esp_verified", "Potwierdzone źródła ESPHome", None, ("report_stream", "verified_sources")),
)
TARGET_COLUMNS = (("soc_percent", "Cel SoC", "%"), ("deadline", "Termin celu", None),
                  ("projected_p10_deadline_soc_percent", "Prognozowany SoC P10", "%"),
                  ("projected_p50_deadline_soc_percent", "Prognozowany SoC P50", "%"),
                  ("projected_p10_protected_import_kwh", "Niedobór według prognozy P10", "kWh"))
PROFILE_COLUMNS = (("used_hours", "Wykorzystane godziny"), ("available_hours", "Dostępne godziny"),
                   ("profile_hours", "Godziny własnego profilu"))
SLOT_COLUMNS = (("charge_target_soc_percent", "Cel ładowania", "%"), ("reserve_soc_percent", "Rezerwa", "%"),
                ("actual_soc_end_percent", "Rzeczywisty SoC", "%"),
                ("projected_soc_start_percent", "Prognozowany początkowy SoC", "%"),
                ("projected_soc_end_percent", "Prognozowany końcowy SoC", "%"),
                ("deadline", "Termin celu", None), ("projection_from", "Początek prognozy", None),
                ("end", "Koniec przedziału", None), ("zone", "Strefa", None),
                ("interval", "Przedział", None), ("grid_charge_allowed", "Zgoda na doładowanie", None))
CALENDAR_COLUMNS = (("interval", "Przedział"), ("zone", "Strefa"),
                    ("grid_charge_allowed", "Ładowanie z sieci"), ("reason", "Reguła"))
TELEMETRY_COLUMNS = (("entity_id", "Encja źródłowa", None), ("value", "Odczyt", None),
                     ("last_reported", "Czas raportu", None), ("age_seconds", "Wiek odczytu", "s"),
                     ("max_age_seconds", "Dopuszczalny wiek odczytu", "s"), ("reason", "Wynik kontroli", None))
TELEMETRY_REASONS = {"missing": "Brak odczytu", "restored": "Odczyt przywrócony po uruchomieniu",
                     "wrong_unit": "Błędna jednostka", "invalid": "Nieprawidłowa wartość",
                     "future": "Czas odczytu w przyszłości", "stale": "Odczyt starszy niż dopuszczalny limit",
                     "time_skew": "Odczyty pochodzą z różnych chwil", "alias": "Powtórzone przypisanie encji"}
TARIFF_REASONS = {"winter": "Sezon zimowy", "summer": "Sezon letni", "weekend": "Weekend",
                  "weekday": "Dzień roboczy", "workday": "Dzień roboczy", "holiday": "Święto",
                  "all_day": "Cała doba", "virtual_checkpoint": "Planistyczny punkt kontrolny"}
TOU_COLUMNS = (("slot", "Numer wpisu"), ("time", "Godzina"),
               ("zone", "Strefa"), ("grid_charge_allowed", "Ładowanie z sieci"))
COMMAND_COLUMNS = (("at", "Czas", None), ("value_a", "Nastawa", "A"),
                   ("kind", "Rodzaj", None), ("reason", "Powód", None), ("outcome", "Wynik", None))
COMMAND_KINDS = {"ordinary": "Nastawa zwykła", "safety": "Nastawa ochronna"}
COMMAND_OUTCOMES = {"accepted": "HA przyjął polecenie", "uncertain": "Brak potwierdzenia przyjęcia",
                    "not_sent": "Polecenie nie zostało wysłane"}
COMMAND_REASONS = {"scheduled_setpoint": "Wyliczona bieżąca nastawa prądu",
                   "ordinary_current": "Zwykła nastawa prądu", "protective_current": "Ochronna nastawa prądu",
                   "matching_ha_state": "Pominięto zapis, ponieważ Home Assistant już pokazuje żądaną nastawę",
                   "accepted_settling": "Oczekiwanie na odczyt przyjętej nastawy",
                   "uncertain_backoff": "Przerwa po niepewnej próbie",
                   "safety_current_intent_guard": "Zachowanie niższego żądania ochronnego",
                   "ordinary_dispatch_wait": "Odstęp między zwykłymi nastawami",
                   "attempt_cooldown_or_ledger": "Przerwa lub kontrola historii"}
ZONE_LABELS = {"off_peak": "Poza szczytem", "morning_peak": "Szczyt przedpołudniowy",
               "afternoon_peak": "Szczyt popołudniowy", "peak": "Szczyt",
               "cheap": "Poza szczytem", "protected": "Chronione okno",
               "night": "Noc", "day": "Dzień", "flat": "Strefa całodobowa",
               "low": "Strefa niższa", "high": "Strefa wyższa", "normal": "Strefa podstawowa",
               "day_offpeak": "Dzienna strefa pozaszczytowa", "day_peak": "Dzienna strefa szczytowa"}


def build_history_entities(coordinator, entry):
    # A fixed identity per forecast position and column keeps rolling plans
    # comparable without creating new entities for every forecast timestamp.
    result = [PanelHistorySensor(coordinator, entry, f"forecast_{index}_{key}",
                f"Prognoza {index + 1} · {label}", unit, ("forecast", index, key))
              for index in range(24) for key, label, unit in FORECAST_COLUMNS]
    result.extend(PanelHistorySensor(coordinator, entry, f"chart_{index}_soc_percent",
                    f"Punkt wykresu {index + 1} · SoC", "%", ("chart", index, "soc_percent"))
                  for index in range(1, 48, 2))
    result.extend(PanelHistorySensor(coordinator, entry, f"solcast_{day}_{key}",
                    f"Solcast {label} · {caption}", "kWh", ("solcast", day, key))
                  for day, caption in (("today", "dziś"), ("tomorrow", "jutro"))
                  for key, label in SOLCAST_COLUMNS)
    result.extend(PanelHistorySensor(coordinator, entry, f"solcast_quota_{key}",
                    label, None, ("quota", key)) for key, label in SOLCAST_COUNTERS)
    result.extend(PanelHistorySensor(coordinator, entry, f"tou_{slot}_{key}",
                    f"TOU {slot} · {label}", None, ("tou", slot, key))
                  for slot in range(1, 7) for key, label in TOU_COLUMNS)
    result.extend(PanelHistorySensor(coordinator, entry, f"command_{index}_{key}",
                    f"Zapis do falownika {index + 1} · {label}", unit, ("command", index, key))
                  for index in range(5) for key, label, unit in COMMAND_COLUMNS)
    result.extend(PanelHistorySensor(coordinator, entry, f"command_count_{key}",
                    label, None, ("command_count", key)) for key, label in (
                        ("accepted", "Usługi zapisu przyjęte przez HA"), ("uncertain", "Zapisy o niepewnym wyniku"),
                        ("not_sent", "Niewysłane zapisy"), ("suppressed", "Pominięte zapisy")))
    result.extend(PanelHistorySensor(coordinator, entry, key, label, unit, ("scalar", *source))
                  for key, label, unit, source in SCALAR_VALUES)
    # Recorder keeps each period and metric distinct. Never mix monetary
    # differences with percentage savings or substitute zero for missing data.
    for period, name in (("month", "miesiąc"), ("year", "rok")):
        fields = [("kwh", "Import", "kWh"), ("hours", "Dostępne godziny", "h"),
                  ("expected_hours", "Oczekiwane godziny", "h")]
        for tariff in ("G13", "G11", "G12", "G12w"):
            fields.append(("cost_"+tariff, "Koszt "+tariff, "PLN"))
            if tariff != "G13":
                fields.extend((("diff_"+tariff, "Różnica wobec "+tariff, "PLN"),
                               ("pct_"+tariff, "Zmiana wobec "+tariff, "%")))
        result.extend(PanelHistorySensor(coordinator, entry, f"tariff_cost_{period}_{key}",
                      f"G13 · {name} · {label}", unit, ("tariff_cost", period, key))
                      for key, label, unit in fields)
    result.append(PanelHistorySensor(coordinator, entry, "tou_period",
                                    "Okres godzin TOU", None, ("tou_period", 0)))
    result.append(PanelHistorySensor(coordinator, entry, "charge_stop_event",
                                    "Zatrzymanie doładowania", None, ("charge_stop", 0, "timestamp")))
    return result


def _timestamp(value):
    if not isinstance(value, str):
        return None
    try:
        stamp = datetime.fromisoformat(value)
    except ValueError:
        return None
    return stamp if stamp.tzinfo is not None else None


def _model_targets(snapshot):
    plan = snapshot.get("plan", {})
    if plan.get("quality") != "valid":
        return []
    return sorted((row for row in plan.get("targets", {}).values() if row and _timestamp(row.get("deadline")) is not None),
                  key=lambda row: _timestamp(row["deadline"]))[:24]


def _tariff_slots(snapshot):
    rows = snapshot.get("plan", {}).get("tariff_slot_targets", [])[:96]
    return sorted((row for row in rows if _timestamp(row.get("start")) is not None and _timestamp(row.get("end")) is not None),
                  key=lambda row: _timestamp(row["start"]))


def register_variable_history_entities(coordinator, entry, async_add_entities):
    """Keep stable identities for the positions and sources actually shown."""
    registered = set()

    def sync():
        snapshot = coordinator.data or {}
        calendar = snapshot.get("tariff_calendar", {})
        new = []
        for day, label in (("yesterday", "Wczoraj"), ("today", "Dziś"), ("tomorrow", "Jutro")):
            for index, _ in enumerate(calendar.get(day, [])[:48]):
                position = (day, index)
                if position in registered:
                    continue
                registered.add(position)
                new.extend(PanelHistorySensor(coordinator, entry, f"calendar_{day}_{index}_{key}",
                           f"Taryfa · {label} {index + 1} · {caption}", None,
                           ("calendar", day, index, key)) for key, caption in CALENDAR_COLUMNS)
        for row in snapshot.get("inputs", {}).get("telemetry_details", [])[:80]:
            source = row["source"]
            position = ("telemetry", source)
            if position in registered or not source.isidentifier():
                continue
            registered.add(position)
            display_name = row.get("entity_id") or source.replace("_", " ")
            new.extend(PanelHistorySensor(coordinator, entry, f"diagnostic_{source}_{key}",
                       f"Diagnostyka {display_name} · {label}", unit, ("telemetry", source, key))
                       for key, label, unit in TELEMETRY_COLUMNS)
        for index, _ in enumerate(_model_targets(snapshot)):
            position = ("target", index)
            if position in registered:
                continue
            registered.add(position)
            new.extend(PanelHistorySensor(coordinator, entry, f"target_{index}_{key}",
                       f"Cel modelowy {index + 1} · {label}", unit, ("target", index, key))
                       for key, label, unit in TARGET_COLUMNS)
        for index, _ in enumerate(_tariff_slots(snapshot)):
            position = ("slot", index)
            if position in registered:
                continue
            registered.add(position)
            new.extend(PanelHistorySensor(coordinator, entry, f"tariff_slot_{index}_{key}",
                       f"Plan taryfy {index + 1} · {label}", unit, ("slot", index, key))
                       for key, label, unit in SLOT_COLUMNS)
        for load in coordinator.effective_loads:
            identifier = load["id"]
            position = ("load_profile", identifier)
            if position in registered:
                continue
            registered.add(position)
            new.extend(PanelHistorySensor(coordinator, entry, f"load_profile_{identifier}_{key}",
                       f"{load['name']} · {label}", "h", ("load_profile", identifier, key))
                       for key, label in PROFILE_COLUMNS)
        if new:
            async_add_entities(new)

    sync()
    entry.async_on_unload(coordinator.async_add_listener(sync))


# Timestamp states are stored as timezone-aware values for the native HA history dialog.
SUMMARY_TIMESTAMPS = {"updated_at", "generated_at", "next_change", "next_current_change_at"}


def _is_table_history_sensor(key):
    """Identify generated table cells without including summary sensors."""
    if key.startswith(("forecast_", "chart_", "tou_", "calendar_", "diagnostic_", "charge_stop_",
                       "target_", "tariff_slot_", "tariff_cost_", "load_profile_")):
        return True
    # The command rows have a numeric index. Keep command counters and
    # readback summaries visible.
    return key.startswith("command_") and key.removeprefix("command_").partition("_")[0].isdigit()


def async_hide_legacy_history_sensors(hass, entry):
    """Keep Recorder data and entity IDs while applying the new visibility default."""
    registry = er.async_get(hass)
    prefix = f"{entry.entry_id}_"
    for row in er.async_entries_for_config_entry(registry, entry.entry_id):
        # Respect existing visibility, disabling and explicit UI organization.
        if (row.platform == DOMAIN and row.domain == "sensor" and row.unique_id.startswith(prefix)
                and _is_table_history_sensor(row.unique_id.removeprefix(prefix))
                and row.hidden_by is None and row.disabled_by is None
                and not (row.name or row.area_id or row.labels or row.categories)):
            registry.async_update_entity(row.entity_id, hidden_by=er.RegistryEntryHider.INTEGRATION)


class PanelHistorySensor(DeyeEMSEntity, SensorEntity):
    def __init__(self, coordinator, entry, key, name, unit, source):
        super().__init__(coordinator, entry, key, name)
        self._attr_native_unit_of_measurement = unit
        self.source = source
        # Hidden entities continue updating and the panel can open their
        # native history by entity ID, including any previously renamed ID.
        if _is_table_history_sensor(key):
            self._attr_entity_registry_visible_default = False
            # HA's device page also lists hidden entities. Keep these records
            # on the integration without adding them to the main EMS device.
            self._attr_device_info = None
        if source[-1] in {"timestamp", "at", "last_reported", "deadline", "target_deadline", "projection_from", "end"} | SUMMARY_TIMESTAMPS:
            self._attr_device_class = "timestamp"

    def _value_precision(self):
        unit = self._attr_native_unit_of_measurement
        if self.source[0] == "telemetry" and self.source[-1] == "value":
            # The diagnostic row can show the raw reading even if the unit is
            # wrong. Use the displayed unit for history without relabeling it.
            unit = next((row.get("unit") for row in self.snapshot.get("inputs", {}).get("telemetry_details", [])
                         if row["source"] == self.source[1]), None)
        return 2 if unit in ("A", "V", "PLN") else 1

    @property
    def suggested_display_precision(self):
        # Home Assistant treats precision as a numeric state declaration.
        # Text and timestamp history must keep their native representation.
        return self._value_precision() if type(self.native_value) in (int, float) else None

    @property
    def native_value(self):
        value = self._history_value()
        return round(value, self._value_precision()) if isinstance(value, float) else value

    @property
    def extra_state_attributes(self):
        if self.source[0] == "charge_stop":
            events = self.snapshot.get("charge_stop_events", [])
            if events:
                # All stops share one Recorder entity. The event timestamp
                # identifies the row and its attributes retain its context.
                return {key: events[-1].get(key) for key in
                        ("reason", "slot", "slot_clock", "slot_confirmed", "soc", "requested_a", "before_a", "read_a", "read_at",
                         "action", "outcome", "reports")}
        return None

    def _history_value(self):
        kind, location, *fields = self.source
        if kind == "tariff_cost":
            row = getattr(self.coordinator, "tariff_cost_history", {}).get(location, {})
            if not row.get("hours"):
                return None
            key = fields[0]
            if key in ("kwh", "hours", "expected_hours"):
                return row.get(key)
            metric, tariff = key.split("_")
            cost = row["costs"][tariff]
            if metric == "cost":
                return cost
            delta = row["savings"][tariff]
            if metric == "diff":
                return delta
            return 100 * delta / cost if cost > 0 else None
        if kind == "tou_period":
            program = self.snapshot.get("physical_tou", {})
            return ({"winter": "Godziny zimowe", "summer": "Godziny letnie"}.get(program.get("template_season"))
                    if program.get("valid") is True else None)
        if kind == "charge_stop":
            events = self.snapshot.get("charge_stop_events", [])
            return _timestamp(events[-1].get("at")) if events else None
        if kind in {"forecast", "chart"}:
            rows = self.snapshot.get("plan", {}).get("rows", [])
            index, key = location * 2 if kind == "forecast" else location, fields[0]
            value = rows[index].get(key) if index < len(rows) else None
            return _timestamp(value) if key == "timestamp" else value
        if kind == "scalar":
            key = fields[0]
            if location == "solcast_settings":
                # Keep the saved switch, delivery state and retrieval time separate.
                # Cached periods do not confirm a successful request on this cycle.
                api = self.snapshot.get("solcast") or {}
                enabled = api.get("api_enabled") is True
                ha = api.get("status") == "ha_entities"
                if key == "updated_at":
                    return _timestamp((api.get("forecast_summary") or {}).get("source_updated_at")) if enabled or ha else None
                if key == "setup":
                    if enabled:
                        return "Pobieranie włączone"
                    if api.get("api_configured") is True:
                        return "Pobieranie wyłączone"
                    if ha:
                        return "Prognoza z Home Assistanta"
                    return "Brak połączenia z Solcast" if api.get("api_configured") is False else None
                if not enabled:
                    return "Encje Home Assistanta" if ha else "Brak danych"
                return {"ok": "Pobrano z Solcast", "cached": "Z ostatniego pobrania",
                        "unavailable": "Prognoza niedostępna"}.get(api.get("status"), "Oczekiwanie na pobranie")
            if location == "source_config":
                # Record only applied configuration. Wizard drafts never reach Recorder.
                value = self.snapshot.get("panel_configuration", {}).get(key)
                if key == "battery_source_profile":
                    return {"deye": "Deye", "yambms": "YamBMS", "manual": "Ręczne przypisanie"}.get(value)
                return value
            if location == "readback":
                readback = self.snapshot.get("command_diagnostics", {}).get("readback", {}) or {}
                if key == "at":
                    stamp = readback.get("observed_at")
                    return _timestamp(stamp)
                if key == "status":
                    return {"unknown": "Brak ustalonej zgodności", "pending": "Oczekiwanie na nowszy odczyt HA",
                            "matched": "Odczyt HA zgodny z żądaniem", "mismatch": "Odczyt HA różny od żądania"}.get(readback.get(key))
                return readback.get(key)
            if location == "report_stream":
                section = self.snapshot.get("inputs", {}).get("report_stream", {})
            else:
                section = self.snapshot if location == "snapshot" else self.snapshot.get(location, {})
            if location == "tariff_calendar" and key == "tariff":
                # Keep the operator in Recorder so equivalent tariff names remain distinguishable.
                tariff = section.get("tariff") or section.get("label")
                return " · ".join(filter(None, (section.get("operator_label"), tariff))) if tariff else None
            if key == "battery_charge_amps":
                watts, voltage = section.get("battery_power"), section.get("voltage")
                return max(0, -watts / voltage) if watts is not None and voltage and voltage > 0 else None
            if key == "overview_plan_state":
                plan = section.get("plan") or {}
                if section.get("planning") is True:
                    return "Przeliczanie"
                if plan.get("status") == "fallback" or plan.get("source") == "own_conservative_fallback":
                    return "Plan zachowawczy"
                if plan.get("quality") == "valid" and plan.get("status") == "unreachable":
                    return "Plan wyliczony · ryzyko niedoboru"
                return "Gotowy" if plan.get("quality") == "valid" else "Oczekiwanie na plan"
            value = section.get(key)
            if key == "target_deadline" or key in SUMMARY_TIMESTAMPS:
                return _timestamp(value)
            if key == "current_zone":
                return (section.get("current_interval") or {}).get("zone_label")
            if key == "telemetry_valid":
                return {True: "Pomiary poprawne", False: "Wymagają uwagi"}.get(value)
            if key == "bms_valid":
                return {True: "Odczyt poprawny", False: "Brak poprawnego odczytu"}.get(value)
            if location == "top_balance":
                return {True: "W toku", False: "Przywracanie nastaw", None: "Nieaktywny"}.get(value)
            if key == "target_source":
                return {"own_plan": "Bieżący plan", "own_deterministic_planner": "Bieżący plan",
                        "dated_cache": "Ostatni poprawny plan", "dated_cache_with_retained_raise": "Plan z dodatkowym zapasem",
                        "unreachable_plan_raise": "Podwyższony zapas", "winter_fallback": "Zapas na zimę",
                        "summer_emergency_fallback": "Awaryjne doładowanie"}.get(value)
            if key == "mode":
                return {"active": "Sterowanie aktywne", "shadow": "Obserwacja"}.get(value)
            if key == "topology":
                return {"load_only": "Zero Export To Load", "load_with_external_ct": "Zero Export To CT"}.get(value)
            if key == "grid_charge_enabled" and type(value) is bool:
                return "Włączone" if value else "Wyłączone"
            return value
        if kind == "target":
            rows = _model_targets(self.snapshot)
            value = rows[location].get(fields[0]) if location < len(rows) else None
            return _timestamp(value) if fields[0] == "deadline" else value
        if kind == "slot":
            rows = _tariff_slots(self.snapshot)
            if location >= len(rows):
                return None
            row, key = rows[location], fields[0]
            value = row.get(key)
            if key in {"deadline", "projection_from", "end"}:
                return _timestamp(value)
            if key == "zone":
                return row.get("zone_label") or ZONE_LABELS.get(value, "Niepotwierdzona strefa")
            if key == "interval":
                return f"{row['start']} – {row['end']}"
            if key == "grid_charge_allowed":
                return ("Możliwe doładowanie z sieci" if value is True else "Bez doładowania z sieci"
                        if value is False else "Zgoda na doładowanie niepotwierdzona")
            return value
        if kind == "load_profile":
            load = next((load for load in self.coordinator.effective_loads if load["id"] == location), {})
            rows = self.snapshot.get("profiles", {}).get("extra_loads", [])
            row = next((row for row in rows if row.get("energy_entity") == load.get("energy_entity")), {})
            return row.get(fields[0])
        if kind == "telemetry":
            rows = self.snapshot.get("inputs", {}).get("telemetry_details", [])
            row = next((row for row in rows if row["source"] == location), {})
            if not row:
                return None
            key = fields[0]
            value = row.get(key)
            if key == "last_reported":
                return _timestamp(value)
            if key == "reason":
                return "Prawidłowy" if row.get("valid") else TELEMETRY_REASONS.get(value, "Wymaga sprawdzenia")
            return value
        if kind in {"command", "command_count"}:
            trace = self.snapshot.get("command_diagnostics", {})
            if kind == "command_count":
                return trace.get("counts", {}).get(location)
            rows = sorted(reversed(trace.get("attempts", [])[-20:]), key=lambda row: row["at"], reverse=True)
            if location >= len(rows):
                return None
            key = fields[0]
            value = rows[location].get(key)
            if key == "at":
                return _timestamp(value)
            if key == "kind":
                return COMMAND_KINDS.get(value)
            if key == "outcome":
                return COMMAND_OUTCOMES.get(value)
            if key == "reason":
                return rows[location].get("stop_reason") or COMMAND_REASONS.get(value, "Silnik nie podał szczegółowej przyczyny")
            return value
        if kind in {"tou", "calendar"}:
            key = fields[-1]
            if kind == "tou":
                program = self.snapshot.get("physical_tou", {})
                rows = program.get("rows", []) if program.get("valid") else []
                row = next((row for row in rows if row.get("slot") == location), {})
            else:
                rows = self.snapshot.get("tariff_calendar", {}).get(location, [])
                index = fields[0]
                row = rows[index] if index < len(rows) else {}
            if not row:
                return None
            if key == "zone":
                return row.get("zone_label") or ZONE_LABELS.get(row.get("zone"), "Niepotwierdzona strefa")
            if key == "grid_charge_allowed":
                if type(row.get(key)) is not bool:
                    return "Niepotwierdzone"
                return "Dozwolone według polityki EMS" if row[key] else "Zablokowane"
            if key == "reason":
                reason = row.get(key) or ""
                return TARIFF_REASONS.get(reason, "Święto" if reason.startswith("holiday:") else "Reguła operatora / profilu")
            if key == "interval":
                if not (row.get("start") and row.get("end")):
                    return None
                return f"{row['start']} – {row['end']}"
            return row.get(key)
        solcast = self.snapshot.get("solcast", {})
        if kind == "solcast":
            summary = solcast.get("forecast_summary", {})
            row = summary.get(location, {})
            today = self.coordinator._now().date().isoformat()
            return row.get(fields[0]) if summary.get("date") == today and row.get("complete") else None
        quota = solcast.get("quota", {})
        utc = quota.get("utc", {})
        used, limit = utc.get("used"), quota.get("limit")
        today = self.coordinator._now().astimezone(timezone.utc).date().isoformat()
        if (utc.get("day") != today or type(used) is not int or type(limit) is not int
                or used < 0 or limit <= 0 or solcast.get("reason") in
                {"invalid_quota_state", "clock_moved_backwards"}):
            return None
        return {"used": used, "limit": limit, "remaining": max(limit - used, 0)}[location]
