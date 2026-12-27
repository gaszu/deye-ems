"""Small diagnostic states. Full 24-hour rows are served over authenticated WS."""
from homeassistant.components.sensor import SensorEntity
from homeassistant.const import EntityCategory
from .entity import DeyeEMSEntity
from .panel_history import build_history_entities, register_variable_history_entities
from .runtime_messages import CONFIGURATION_MESSAGES, runtime_message
from .telemetry import build_entities

DESCRIPTIONS = (
    ("status", "Stan silnika", None),
    ("runtime_message", "Komunikat silnika", None),
    ("season_period", "Okres EMS", None),
    ("season_next_period", "Sezony · następny okres EMS", None),
    ("season_next_date", "Sezony · początek następnego okresu", None),
    ("season_forecast", "Sezony · prognoza PV na jutro", "kWh"),
    ("season_archive", "Sezony · dzienne archiwum PV", None),
    ("season_matches", "Sezony · dopasowane dni prognozy i uzysku", "dni"),
    ("season_correction", "Sezony · współczynnik kalibracji prognozy", None),
    ("season_forecast_error_kwh", "Sezony · średni błąd prognozy PV", "kWh"),
    ("season_nominal", "Sezony · termin bazowy", None),
    ("season_effective", "Sezony · termin po korekcie", None),
    ("season_shift", "Sezony · przesunięcie", "dni"),
    ("season_evaluated", "Sezony · dzień analizy", None),
    ("season_status", "Sezony · ocena terminu", None),
    ("season_recent_kwh", "Sezony · średnia dobowa PV z ostatniego tygodnia", "kWh"),
    ("season_previous_kwh", "Sezony · średnia dobowa PV z poprzedniego tygodnia", "kWh"),
    ("season_reference_kwh", "Sezony · poziom odniesienia PV", "kWh"),
    ("season_trend_percent", "Sezony · zmiana produkcji PV", "%"),
    ("season_complete_days", "Sezony · pełne dni pomiarów", "dni"),
    ("season_forecast_kwh", "Sezony · średnia dobowa prognozy PV", "kWh"),
    ("season_forecast_days", "Sezony · pełne dni prognozy", "dni"),
    ("season_forward_percent", "Sezony · trend w prognozie", "%"),
    ("winter_percent", "Udział reguł zimowych", "%"),
    *((f"season_start_{k}", name, None) for k, name in (
        ("autumn", "Początek jesieni"), ("winter", "Początek zimy"),
        ("spring", "Początek wiosny"), ("summer", "Początek lata"))),
    ("plan", "Jakość planu", None),
    ("night_soc", "Modelowy cel SoC noc", "%"),
    ("peak_soc", "Modelowy cel SoC popołudnie", "%"),
    ("selected_soc", "Wybrany cel SoC", "%"),
    ("charge_cap", "Dostępny prąd ładowania", "A"),
    ("deye_grid_charge_limit", "Automatyczny limit ładowania z sieci", "A"),
    ("charge_request", "Żądany prąd ładowania", "A"),
    ("decision_reason", "Przyczyna regulacji", None),
)


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([DeyeEMSSensor(entry.runtime_data, entry, *d) for d in DESCRIPTIONS]
        + build_entities(entry.runtime_data, entry) + build_history_entities(entry.runtime_data, entry))
    register_variable_history_entities(entry.runtime_data, entry, async_add_entities)


class DeyeEMSSensor(DeyeEMSEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator, entry, key, name, unit):
        super().__init__(coordinator, entry, key, name)
        self.key = key
        self._attr_native_unit_of_measurement = unit
        self._attr_icon = "mdi:solar-power"

    @property
    def available(self):
        return super().available and (self.key != "deye_grid_charge_limit" or
                                      self.snapshot.get("inputs", {}).get("grid_charge_limit_valid") is True)

    @property
    def suggested_display_precision(self):
        # Home Assistant treats precision as a numeric state declaration.
        # Text and timestamp history must keep their native representation.
        return (3 if self.key == 'season_correction' else 2 if self._attr_native_unit_of_measurement in ('A', 'V') else 1) if type(self.native_value) in (int, float) else None

    @property
    def native_value(self):
        value = self._diagnostic_value()
        return round(value, 3 if self.key == 'season_correction' else 2 if self._attr_native_unit_of_measurement in ('A', 'V') else 1) if isinstance(value, float) else value

    def _message_state(self):
        data = self.snapshot
        code = data.get("current_error", data.get("error"))
        save = data.get("post_save_activation", {})
        blocked = save.get("status") == "blocked"
        activity = data.get("runtime_activity")
        save_notice = None
        if blocked:
            save_notice = {
                **CONFIGURATION_MESSAGES,
                "configuration_pause_failed": "Nie udało się przejść do obserwacji przed przeładowaniem konfiguracji. Sprawdź diagnostykę i ponów zapis.",
                "configuration_reload_failed": "Nie udało się załadować zapisanej konfiguracji. EMS pozostaje w obserwacji.",
                "activation_conditions_failed": "Warunki automatycznego włączenia nie są spełnione. EMS pozostaje w obserwacji.",
                "activation_failed": "Nie udało się bezpiecznie włączyć sterowania. Sprawdź diagnostykę.",
            }.get(save.get("reason"), "Nie można automatycznie włączyć sterowania. EMS pozostaje w obserwacji.")
        rows = data.get("hardware_notices", [])
        runtime = runtime_message(code)[1] if code else data.get("runtime_notice")
        # Keep the current activity even if a separate settings operation failed.
        other = list(filter(None, (save_notice, data.get("tou_switch_notice"), data.get("configuration_notice"), runtime)))
        details = [row["message"] for row in rows] + other
        full = " | ".join(filter(None, (activity, " ".join(details))))
        if len(full) <= 255:
            return full or "Brak komunikatów", None

        # Use complete clauses only. Slot numbers and both times remain visible
        # even when multiple clocks lose their values in the same HA update.
        attrs = {"komunikaty": list(filter(None, [activity, *details]))}
        parts = [row.get("clock_summary") or row["message"] for row in rows]
        parts = list(filter(None, [activity, *parts, *other]))
        suffix = "Pełna treść w atrybucie komunikaty."
        selected = []
        for part in parts:
            if len(" | ".join([*selected, part, suffix])) <= 255:
                selected.append(part)
        return " | ".join([*selected, suffix]), attrs

    def _diagnostic_value(self):
        plan, control = self.snapshot.get("plan", {}), self.snapshot.get("control", {})
        if self.key == "status":
            return self.snapshot.get("status", "starting")
        if self.key == "runtime_message":
            return self._message_state()[0]
        # Recorder stores the calendar label and the effective contribution
        # separately: the latter is a policy weight, never a battery SoC.
        if self.key == "winter_percent":
            return self.coordinator.season_calendar["winter_percent"]
        if self.key in ("season_period", "season_next_period"):
            period = self.coordinator.season_calendar.get(self.key.removeprefix("season_"))
            return {"winter": "Zima", "autumn": "Jesień", "spring": "Wiosna",
                    "summer": "Lato"}.get(period)
        if self.key == "season_next_date":
            return self.coordinator.season_calendar.get("next_date")
        if self.key.startswith("season_start_"):
            md = self.coordinator.season_calendar["dates"][self.key.removeprefix("season_start_")]
            return f"{md[3:]}.{md[:2]}"
        if self.key == "season_forecast":
            return self.coordinator.tomorrow_pv
        if self.key == "season_archive":
            return self.coordinator.season_archive.get("as_of")
        if self.key.startswith("season_"):
            return self.coordinator.season_calendar.get("adaptation", {}).get(self.key.removeprefix("season_"))
        if self.key == "plan":
            return plan.get("status", "waiting")
        if self.key in ("night_soc", "peak_soc"):
            return plan.get("targets", {}).get("night" if self.key == "night_soc" else "peak", {}).get("soc_percent")
        if self.key == "charge_cap":
            return control.get("cap_a")
        if self.key == "deye_grid_charge_limit":
            inputs = self.snapshot.get("inputs", {})
            return inputs.get("deye_grid_charge_limit_a") if inputs.get("grid_charge_limit_valid") else None
        if self.key == "selected_soc":
            return control.get("target_soc")
        if self.key == "charge_request":
            return control.get("next_a")
        return control.get("reason", self.snapshot.get("reason", "waiting"))

    @property
    def extra_state_attributes(self):
        if self.key == "season_forecast":
            # Recorder must retain revisions even if two forecasts agree on
            # tomorrow but differ on subsequent days. No site IDs or keys.
            return {"version": self.coordinator.season_forecast}
        if self.key == "season_archive":
            # A fresh state contains the entire bounded daily table. Recorder
            # can purge older state rows without losing the dates in this one.
            return {"archive": self.coordinator.season_archive}
        if self.key == "runtime_message":
            # Preserve the complete messages in Recorder when the state is compact.
            return self._message_state()[1]
        if self.key == "deye_grid_charge_limit":
            inputs = self.snapshot.get("inputs", {})
            return {"deye_max_charge_current_a": inputs.get("deye_max_charge_current_a"),
                    "fraction": 0.95, "source_entity": self.coordinator.options.get("sources", {}).get("max_charge_current_number")}
        if self.key == "plan":
            p = self.snapshot.get("plan", {})
            return {key: p[key] for key in ("generated_at", "quality", "reason", "source", "season", "targets") if key in p}
        if self.key == "status":
            return {"mode": self.coordinator.mode, "execution_confirmed": False}
        return None

