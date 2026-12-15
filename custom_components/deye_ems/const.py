"""User-editable defaults for the independent Deye EMS engine."""
DOMAIN = "deye_ems"
VERSION = "3.3.0"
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
    "reserve_margin_soc_percent": 5.0,
    "winter_weather_soc_percent": 75.0,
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
    "reserve_margin_soc_percent": (0, 10, 1, "%"),
    "winter_weather_soc_percent": (45, 95, 1, "%"),
    "discharge_max_kw": (.1, 12, .1, "kW"),
    "grid_max_soc_percent": (45, 95, 1, "%"),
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
    "reserve_margin_soc_percent": "Dodatkowy bufor prognozy",
    "winter_weather_soc_percent": "Zimowy cel przy słabej prognozie PV",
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
    "pv_today": "sensor.solcast_pv_forecast_prognoza_na_dzisiaj",
    "pv_tomorrow": "sensor.solcast_pv_forecast_prognoza_na_jutro",
    "pv_day3": "sensor.solcast_pv_forecast_prognoza_na_dzien_3",
    # Optional receivers belong to the installation, never to package defaults.
    "pc_energy_total": "",
    "pc_energy_today": "",
    "pc_energy_yesterday": "",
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


def battery_source_profile(data, options):
    """Old explicit battery mappings retain their original permission contract."""
    profile = options.get("battery_source_profile", data.get("battery_source_profile"))
    if profile in BATTERY_SOURCE_PROFILES:
        return profile
    saved = {**data.get("sources", {}), **options.get("sources", {})}
    return "manual" if any(saved.get(key) for key in BATTERY_SOURCE_KEYS) else "deye"


OWNER_ENTITIES = (
    "automation.ems_sterowanie_popoludniowe_magazynu_66kwh_g13_zima",
    "automation.ems_sterowanie_ladowaniem_nocnym_magazynu_66kwh_g13_zima",
    "automation.ems_sterowanie_tou_deye_66kwh_g13_lato",
    "automation.ems_sterowanie_tou_deye_66kwh_g13_zima",
    "automation.ems_sterowanie_ladowaniem_magazynu_66kwh_g13",
    "automation.ems_sterowanie_popoludniowe_magazynu_66kwh_g13",
    "automation.ems_sterowanie_popoludniowe_magazynu_66kwh_g13_zima_old",
    "automation.ems_emhass_sterowanie_produkcyjne",
    "automation.ems_emhass_ochrona_wlasciciela",
    "automation.ems_emhass_plan_shadow_co_5_minut",
)
LEGACY_OWNERS = OWNER_ENTITIES
