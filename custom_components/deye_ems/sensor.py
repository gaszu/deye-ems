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
        return (2 if self._attr_native_unit_of_measurement in ('A', 'V') else 1) if type(self.native_value) in (int, float) else None

    @property
    def native_value(self):
        value = self._diagnostic_value()
        return round(value, 2 if self._attr_native_unit_of_measurement in ('A', 'V') else 1) if isinstance(value, float) else value

    def _diagnostic_value(self):
        plan, control = self.snapshot.get("plan", {}), self.snapshot.get("control", {})
        if self.key == "status":
            return self.snapshot.get("status", "starting")
        if self.key == "runtime_message":
            # Recorder stores the same Polish states the native history shows.
            code = self.snapshot.get("current_error", self.snapshot.get("error"))
            runtime = runtime_message(code)[1] if code else self.snapshot.get("runtime_notice")
            configuration_notice = " ".join(filter(None, (
                *(row["message"] for row in self.snapshot.get("hardware_notices", [])),
                self.snapshot.get("tou_switch_notice"), self.snapshot.get("configuration_notice"),
            )))
            if configuration_notice:
                # The configuration block takes precedence in Recorder; keep
                # the actionable message intact within HA's state length.
                runtime = (configuration_notice + (" " + runtime if runtime else ""))[:255]
            save = self.snapshot.get("post_save_activation", {})
            if save.get("status") == "blocked":
                configuration = {
                    **CONFIGURATION_MESSAGES,
                    "configuration_pause_failed": "Nie udało się przejść do obserwacji przed przeładowaniem konfiguracji. Sprawdź diagnostykę i ponów zapis.",
                    "configuration_reload_failed": "Nie udało się załadować zapisanej konfiguracji. EMS pozostaje w obserwacji.",
                    "activation_conditions_failed": "Warunki automatycznego włączenia nie są spełnione. EMS pozostaje w obserwacji.",
                    "activation_failed": "Nie udało się bezpiecznie włączyć sterowania. Sprawdź diagnostykę.",
                }.get(save.get("reason"), "Nie można automatycznie włączyć sterowania. EMS pozostaje w obserwacji.")
                return (configuration + (" " + runtime if runtime else ""))[:255]
            activity = self.snapshot.get("runtime_activity")
            return " | ".join(part for part in (activity, runtime) if part)[:255] or "Brak komunikatów"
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

