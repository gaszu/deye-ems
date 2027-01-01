"""User-editable defaults for the independent Deye EMS engine."""
DOMAIN = "deye_ems"
VERSION = "5.2.5"
CONFIG_ENTRY_MINOR_VERSION = 2
PANEL_TAG = "deye-ems-panel-standalone"
PANEL_MODULE_PATH = "/deye_ems_static/deye-ems-panel.js"
PANEL_MODULE_URL = f"{PANEL_MODULE_PATH}?v={VERSION}"
PLATFORMS = ["sensor", "binary_sensor", "number", "select", "button", "update"]

DEFAULT_OPTIONS = {
    # Existing installations retain their original daily schedule until a
    # separately confirmed operator/tariff selection in observation mode.
    "tariff_profile": "legacy_g13",
    "tariff_clock_basis": "local",
    "tariff_contract_confirmed": False,
    # No automatic migration: G11 cannot control until the user saves six slots.
    "g11_schedule": None,
    # Existing entries keep their explicitly configured limits and mappings.
    "inverter_model": "custom",
    "inverter_phases": 3,
    "connection_phases": 3,
    "inverter_phase": "L1",
    "battery_source_profile": "deye",
    "topology": "load_only",
    "combined_output_limit_kw": 10.0,
    "capacity_kwh": 66.0,
    "pv_peak_kwp": None,
    "pv_forecast_reference_kwp": None,
    "pv_forecast_mode": "whole_system",
    "min_soc_percent": 40.0,
    "winter_weather_soc_percent": 75.0,
    "summer_morning_soc_percent": 40.0,
    "summer_export_limit_kw": 9.0,
    "grid_import_limit_kw": 12.0,
    "grid_phase_limit_kw": 5.0,
    "inverter_max_power_kw": 12.0,
    "inverter_phase_max_power_kw": 5.0,
    "discharge_max_kw": 10.0,
    "grid_max_soc_percent": 95.0,
    "update_seconds": 10,
    "extra_loads": [],
}

OPTION_RANGES = {
    "combined_output_limit_kw": (.1, 1000, .1, "kW"),
    "min_soc_percent": (5, 90, 1, "%"),
    "capacity_kwh": (1, 1000, .1, "kWh"),
    "pv_peak_kwp": (.1, 1000, .1, "kWp"),
    "pv_forecast_reference_kwp": (.1, 1000, .1, "kWp"),
    "grid_import_limit_kw": (1, 30, .1, "kW"),
    "grid_phase_limit_kw": (.5, 15, .1, "kW"),
    "inverter_max_power_kw": (.1, 1000, .1, "kW"),
    "inverter_phase_max_power_kw": (.1, 500, .1, "kW"),
    "winter_weather_soc_percent": (45, 100, 1, "%"),
    "summer_morning_soc_percent": (5, 100, 1, "%"),
    "summer_export_limit_kw": (.1, 100, .1, "kW"),
    "discharge_max_kw": (.1, 12, .1, "kW"),
    # The grid ceiling may reach full SoC. The weather target and saved
    # installation defaults remain independent of this selectable upper bound.
    "grid_max_soc_percent": (45, 100, 1, "%"),
}
OPTION_LABELS = {
    "combined_output_limit_kw": "Wspólny limit modelowy LOAD i odbiorów przed GRID",
    "min_soc_percent": "Minimalny bezpieczny SoC",
    "capacity_kwh": "Pojemność magazynu",
    "pv_peak_kwp": "Zainstalowana moc PV",
    "pv_forecast_reference_kwp": "Moc instalacji referencyjnej prognozy",
    "grid_import_limit_kw": "Moc przyłącza — maksymalny pobór z sieci",
    "grid_phase_limit_kw": "Limit importu przyłącza — na fazę",
    "inverter_max_power_kw": "Moc falownika — łącznie",
    "inverter_phase_max_power_kw": "Dopuszczalna moc falownika na fazę",
    "winter_weather_soc_percent": "Zimowy cel przy słabej prognozie PV",
    "summer_morning_soc_percent": "Letni cel SoC przed produkcją PV",
    "summer_export_limit_kw": "Modelowy letni limit eksportu PV",
    "discharge_max_kw": "Modelowy limit rozładowania baterii",
    "grid_max_soc_percent": "Maksymalny cel doładowania z sieci",
}
DEFAULT_SOURCES = {
    "battery_low_soc": "number.deye_inverter_battery_low_soc",
    "ct_grid_power": "sensor.deye_inverter_external_ct_power",
    "ct_grid_l1_power": "sensor.deye_inverter_external_ct_l1_power",
    "ct_grid_l2_power": "sensor.deye_inverter_external_ct_l2_power",
    "ct_grid_l3_power": "sensor.deye_inverter_external_ct_l3_power",
    "soc": "sensor.deye_inverter_battery_bms_soc",
    "voltage": "sensor.deye_inverter_battery_voltage",
    "bms_charge_current": "sensor.deye_inverter_battery_bms_charging_current",
    "bms_blocking_charge": "",
    "battery_alarm": "binary_sensor.deye_inverter_battery_alarm",
    "battery_fault": "binary_sensor.deye_inverter_battery_fault",
    "battery_power": "sensor.deye_inverter_battery_power",
    "grid_power": "sensor.deye_inverter_internal_ct_power",
    "load_power": "sensor.deye_inverter_load_power",
    "grid_current_number": "number.deye_inverter_maximum_battery_grid_charge_current",
    "max_charge_current_number": "number.deye_inverter_maximum_battery_charge_current",
    "pv_power": "sensor.deye_inverter_pv_power",
    # Direct Solcast needs no HA entities. Local forecast sources are opt-in.
    "pv_today": "",
    "pv_tomorrow": "",
    "pv_day3": "",
    "solar_sell": "switch.deye_inverter_solar_sell",
    "tou_enabled": "switch.deye_inverter_time_of_use",
    "energy_priority": "select.deye_inverter_energy_management_priority",
    "work_mode": "select.deye_inverter_system_work_mode",
    "asymmetric_phase_feeding": "switch.deye_inverter_asymmetric_phase_feeding",
}
for _phase in range(1, 4):
    DEFAULT_SOURCES[f"grid_l{_phase}_power"] = f"sensor.deye_inverter_internal_ct_l{_phase}_power"
    DEFAULT_SOURCES[f"load_l{_phase}_power"] = f"sensor.deye_inverter_load_l{_phase}_power"
for _slot in range(1, 7):
    DEFAULT_SOURCES[f"tou_soc_{_slot}"] = f"number.deye_inverter_time_of_use_{_slot}_soc"
    DEFAULT_SOURCES[f"tou_gc_{_slot}"] = f"switch.deye_inverter_time_of_use_{_slot}_grid_charge"
    DEFAULT_SOURCES[f"tou_time_{_slot}"] = f"time.deye_inverter_time_of_use_{_slot}_start"

BATTERY_SOURCE_KEYS = ("soc", "voltage", "bms_charge_current", "bms_blocking_charge",
                       "battery_alarm", "battery_fault")
BATTERY_SOURCE_PROFILES = ("deye", "yambms", "manual")
YAMBMS_SOURCES = {
    "soc": "sensor.yambms_1_battery_soc",
    "voltage": "sensor.yambms_1_total_voltage",
    "bms_charge_current": "sensor.yambms_1_max_charge_current",
    "bms_blocking_charge": "sensor.yambms_1_bms_blocking_charge",
    "battery_alarm": "", "battery_fault": "",
}


def active_source(key, config):
    """Single-phase ports use totals even when wired to physical L2 or L3."""
    if key == "asymmetric_phase_feeding" or key.startswith(("grid_l", "load_l")):
        return config.get("inverter_phases", 3) not in (1, "1")
    if key.startswith("ct_grid_l"):
        return config.get("connection_phases", 3) not in (1, "1")
    return True


def wizard_sources(data, options, get_state=None, *, alternatives=None):
    """Return only saved assignments still linked to an explicit wizard choice."""
    config = {**data, **options}
    saved = {**data.get("sources", {}), **options.get("sources", {})}
    prefix = config.get("entity_prefix")
    profile = config.get("battery_source_profile")
    expected = {}
    if isinstance(prefix, str) and prefix.rstrip("_"):
        prefix = prefix.rstrip("_") + "_"
        for key, value in DEFAULT_SOURCES.items():
            if ".deye_inverter_" in value:
                expected[key] = value.replace(".deye_inverter_", "." + prefix, 1)
    # A battery profile has priority over the inverter prefix. An old entry
    # without a selected profile must not lose control of manual BMS mappings.
    if profile != "deye":
        for key in BATTERY_SOURCE_KEYS:
            expected.pop(key, None)
        if profile == "yambms":
            expected.update(YAMBMS_SOURCES)
    if config.get("topology") != "load_with_external_ct":
        expected = {k: v for k, v in expected.items() if not k.startswith("ct_grid")}
    # An empty slot, custom ID or mere suggestion is not a confirmed binding.
    result = {k for k, entity in expected.items() if entity and active_source(k, config) and saved.get(k) == entity}
    if prefix and profile == "deye" and config.get("inverter_phases") == 1:
        aliases = {"soc": f"sensor.{prefix}battery", "battery_alarm": f"sensor.{prefix}device_alarm",
                   "battery_fault": f"sensor.{prefix}device_fault",
                   **{f"tou_gc_{i}": f"switch.{prefix}time_of_use_{i}_charge_enable" for i in range(1, 7)}}
        # A non-existent generic mapping with an actual 1P alternative still
        # needs confirmation in the existing correction form. A temporarily
        # unavailable entity is present in HA and stays protected.
        if get_state:
            for k, alias in aliases.items():
                if k in result and get_state(saved[k]) is None and get_state(alias) is not None:
                    result.discard(k)
                    if alternatives is not None:
                        alternatives.append(k)
        result.update(k for k, entity in aliases.items() if saved.get(k) == entity)
    solcast = config.get("solcast") or {}
    if solcast.get("api_key") and solcast.get("enabled", True) is not False:
        # Keep manual HA mappings dormant while the direct API supplies PV.
        result.update(("pv_today", "pv_tomorrow", "pv_day3"))
    return result


def battery_source_profile(data, options):
    """Old explicit battery mappings retain their original permission contract."""
    profile = options.get("battery_source_profile", data.get("battery_source_profile"))
    if profile in BATTERY_SOURCE_PROFILES:
        return profile
    saved = {**data.get("sources", {}), **options.get("sources", {})}
    return "manual" if any(saved.get(key) for key in BATTERY_SOURCE_KEYS) else "deye"
