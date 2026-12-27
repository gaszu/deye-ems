"""Live limits replace retired writable current and charging-power parameters."""
from datetime import datetime
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from test_installable import load, C
from test_runtime import Harness


class Base:
    available = True
    def __init__(self, coordinator, entry, key, name):
        self.coordinator = coordinator
    @property
    def snapshot(self):
        return self.coordinator.data


class CurrentLimitInterface(unittest.IsolatedAsyncioTestCase):
    async def test_legacy_option_cannot_override_automatic_hardware_limit(self):
        h = Harness(options={"grid_current_max_a": 108, "charge_max_kw": 5.3})
        for key in ("grid_current_max_a", "charge_max_kw", "reserve_margin_soc_percent"):
            with self.subTest(key=key):
                self.assertNotIn(key, C["DEFAULT_OPTIONS"])
                self.assertNotIn(key, C["OPTION_RANGES"])
                self.assertNotIn(key, C["OPTION_LABELS"])
                with self.assertRaisesRegex(ValueError, "Unknown EMS setting"):
                    await h.co.async_set_option(key, 500)
        self.assertEqual(h.calls, [])

    def test_cleanup_removes_old_pump_fields_and_unresolved_forecast_defaults_only(self):
        registry = SimpleNamespace(async_get=lambda entity: entity.endswith("_na_jutro") or None)
        prepare = load("__init__.py", {**C, "__name__": "offline_setup",
            "er": SimpleNamespace(async_get=lambda _: registry)})["_prepare_entry"]
        old = {"pv_today": "sensor.solcast_pv_forecast_prognoza_na_dzisiaj",
               "pv_tomorrow": "sensor.solcast_pv_forecast_prognoza_na_jutro",
               "pv_day3": "sensor.solcast_pv_forecast_prognoza_na_dzien_3"}
        receivers = [{"id": "manual", "energy_entity": "sensor.heating"}]
        saved = {"pc_energy_total": "sensor.heating", "pc_energy_today": "sensor.day",
                 "pc_energy_yesterday": "sensor.prior", "load_power": "sensor.house", **old}
        entry = SimpleNamespace(data={"sources": saved}, options={"extra_loads": receivers,
            "sources": {**saved, "pv_tomorrow": "sensor.custom"}})
        update = Mock(side_effect=lambda item, **fields: item.__dict__.update(fields))
        hass = SimpleNamespace(config_entries=SimpleNamespace(async_update_entry=update),
            states=SimpleNamespace(get=lambda entity: entity == old["pv_day3"] or None))
        self.assertFalse(prepare(hass, entry))
        expected = {**old, "pv_today": "", "load_power": "sensor.house"}
        self.assertEqual(entry.data["sources"], expected)
        self.assertEqual(entry.options["sources"], {**expected, "pv_tomorrow": "sensor.custom"})
        self.assertEqual(entry.options["extra_loads"], receivers)
        self.assertFalse(prepare(hass, entry))
        self.assertEqual(update.call_count, 1)

    def test_setup_removes_only_the_forecast_margin_and_consumes_install_intent_once(self):
        prepare = load("__init__.py", {**C, "__name__": "offline_setup"})["_prepare_entry"]
        key = "reserve_margin_soc_percent"
        for new in (False, True):
            for field in ("data", "options", "both"):
                data = {"sources": {"soc": "sensor.site_soc"}}
                options = {"min_soc_percent": 37, "winter_weather_soc_percent": 82}
                entry = SimpleNamespace(data=dict(data), options=dict(options))
                if new:
                    entry.data["activate_after_install"] = True
                if field != "data":
                    entry.options[key] = 8
                if field != "options":
                    entry.data[key] = 5
                update = Mock(side_effect=lambda item, **fields: item.__dict__.update(fields))
                hass = SimpleNamespace(config_entries=SimpleNamespace(async_update_entry=update))
                self.assertIs(prepare(hass, entry), new)
                self.assertEqual((entry.data, entry.options), (data, options))
                self.assertFalse(prepare(hass, entry))
                self.assertEqual(update.call_count, 1)

    async def test_remove_owned_margin_only_and_disable_unrelated_legacy_limits(self):
        keys = ("grid_current_max_a", "charge_max_kw", "reserve_margin_soc_percent")
        for key in keys:
          for disabled, owner in ((None, "entry"), ("user", "entry"),
                                  ("integration", "entry"), (None, "other")):
            with self.subTest(key=key, disabled=disabled, owner=owner):
                target = f"number.entry_{key}"
                records = {f"number.entry_{k}": SimpleNamespace(config_entry_id="entry", disabled_by="user")
                           for k in keys}
                margin_id = "number.entry_reserve_margin_soc_percent"
                if key != "reserve_margin_soc_percent":
                    records.pop(margin_id)
                records[target] = SimpleNamespace(config_entry_id=owner, disabled_by=disabled)
                registry = SimpleNamespace(async_get_entity_id=Mock(side_effect=lambda domain, platform, uid:f"number.{uid}"),
                    async_get=Mock(side_effect=records.get),
                    async_remove=Mock(side_effect=records.pop), async_update_entity=Mock())
                module = load("number.py", {**C, "NumberEntity": type("NumberEntity", (), {}),
                    "NumberMode": SimpleNamespace(BOX="box"), "DeyeEMSEntity": Base,
                    "EntityCategory": SimpleNamespace(CONFIG="config"),
                    "er": SimpleNamespace(async_get=lambda _:registry,
                        RegistryEntryDisabler=SimpleNamespace(INTEGRATION="integration"))})
                added = Mock()
                await module["async_setup_entry"](object(), SimpleNamespace(entry_id="entry", runtime_data=object()), added)
                if owner == "entry" and target == margin_id:
                    registry.async_remove.assert_called_once_with(margin_id)
                    self.assertNotIn(margin_id, records)
                else:
                    registry.async_remove.assert_not_called()
                if target != margin_id and owner == "entry" and disabled is None:
                    registry.async_update_entity.assert_called_once_with(target, disabled_by="integration")
                else:
                    registry.async_update_entity.assert_not_called()
                for old_key in keys:
                    registry.async_get_entity_id.assert_any_call("number", C["DOMAIN"], f"entry_{old_key}")
                    self.assertNotIn(old_key, [e.key for e in added.call_args.args[0]])
                self.assertIn("discharge_max_kw", [e.key for e in added.call_args.args[0]])

    async def test_missing_retired_numbers_do_not_create_or_modify_registry_entries(self):
        registry = SimpleNamespace(async_get_entity_id=Mock(return_value=None),
            async_get=Mock(), async_update_entity=Mock())
        module = load("number.py", {**C, "NumberEntity": type("NumberEntity", (), {}),
            "NumberMode": SimpleNamespace(BOX="box"), "DeyeEMSEntity": Base,
            "EntityCategory": SimpleNamespace(CONFIG="config"),
            "er": SimpleNamespace(async_get=lambda _:registry,
                RegistryEntryDisabler=SimpleNamespace(INTEGRATION="integration"))})
        added = Mock()
        await module["async_setup_entry"](object(), SimpleNamespace(entry_id="entry", runtime_data=object()), added)
        registry.async_get.assert_not_called()
        registry.async_update_entity.assert_not_called()
        self.assertTrue(added.called)

    def test_season_diagnostics_have_independent_recorder_values(self):
        module = load("sensor.py", {"DeyeEMSEntity": Base, "SensorEntity": type("SensorEntity", (), {}),
            "EntityCategory": SimpleNamespace(DIAGNOSTIC="diagnostic")})
        adaptation = dict(nominal="Lato · 01.04.2027", effective="18.03.2027", shift=-14,
                          evaluated="2027-03-10", status="Potwierdzono korektę terminu.",
                          previous_kwh=12.4, recent_kwh=19.6, trend_percent=36., reference_kwh=20.,
                          forecast_days=2, forecast_kwh=20.1, complete_days=41, forward_percent=None,
                          matches=10, correction=.875, forecast_error_kwh=-2.4)
        co = SimpleNamespace(data={}, tomorrow_pv=20.2, season_archive={"as_of":"2027-03-10","days":{}}, season_forecast={"daily_kwh": {"2027-03-11": 20.2}},
            season_calendar={"period": "spring", "next_period": "summer", "next_date": "2027-03-18",
                             "winter_percent": 37.5, "adaptation": adaptation,
            "dates": {"winter": "11-15", "spring": "02-15", "autumn": "10-01", "summer": "04-01"}})
        values = {row[0]: module["DeyeEMSSensor"](co, object(), *row).native_value
                  for row in module["DESCRIPTIONS"] if row[0].startswith(("season_", "winter_"))}
        self.assertEqual(values, {"winter_percent": 37.5, "season_period": "Wiosna",
            "season_next_period": "Lato", "season_next_date": "2027-03-18",
            "season_start_winter": "15.11", "season_start_spring": "15.02",
            "season_start_autumn": "01.10", "season_start_summer": "01.04", "season_forecast": 20.2, "season_archive":"2027-03-10",
            **{"season_"+k: v for k, v in adaptation.items()}})
        sensor = module["DeyeEMSSensor"](co, object(), "season_forecast", "PV", "kWh")
        before = sensor.extra_state_attributes
        co.season_forecast = {"daily_kwh": {"2027-03-11": 20.2, "2027-03-12": 10.}}
        self.assertEqual(sensor.native_value, 20.2)
        self.assertNotEqual(before, sensor.extra_state_attributes)
        self.assertEqual(sensor.extra_state_attributes["version"], co.season_forecast)
        archived = module["DeyeEMSSensor"](co, object(), "season_archive", "Archive", None)
        self.assertEqual(archived.extra_state_attributes["archive"], co.season_archive)

    def test_read_only_sensor_has_no_numeric_fallback_when_limit_invalid(self):
        module = load("sensor.py", {"DeyeEMSEntity": Base, "SensorEntity": type("SensorEntity", (), {}),
            "EntityCategory": SimpleNamespace(DIAGNOSTIC="diagnostic")})
        coordinator = SimpleNamespace(data={"inputs": {"grid_charge_limit_valid": True,
            "deye_max_charge_current_a": 200, "deye_grid_charge_limit_a": 200}}, options={"sources": {}})
        sensor = module["DeyeEMSSensor"](coordinator, object(), "deye_grid_charge_limit", "Limit", "A")
        self.assertTrue(sensor.available)
        self.assertEqual(sensor.native_value, 200)
        self.assertEqual(sensor.extra_state_attributes["deye_max_charge_current_a"], 200)
        self.assertEqual(sensor.extra_state_attributes["fraction"], 1.0)
        coordinator.data["inputs"]["grid_charge_limit_valid"] = False
        self.assertFalse(sensor.available)
        self.assertIsNone(sensor.native_value)

    async def test_table_history_visibility_migrates_existing_entries_once(self):
        def row(key, **overrides):
            fields = {
                "entity_id": f"sensor.{key}", "unique_id": f"entry_{key}",
                "platform": C["DOMAIN"], "domain": "sensor", "hidden_by": None,
                "disabled_by": None, "name": None, "area_id": None, "labels": (), "categories": {},
            }
            return SimpleNamespace(**(fields | overrides))

        entries = [
            row("forecast_0_pv_kw"),
            row("diagnostic_battery_last_reported", entity_id="sensor.history_alias"),
            row("chart_1_soc_percent", hidden_by="user"),
            row("calendar_today_0_interval", disabled_by="user"),
            row("command_0_kind", labels={"favorite"}),
            row("target_0_deadline", name="My target"),
            row("tou_1_zone", platform="other"),
            row("tariff_slot_0_zone", unique_id="another_tariff_slot_0_zone"),
            row("load_profile_heat_pump_used_hours", area_id="office"),
            row("command_count_accepted"), row("measurement_soc"),
        ]
        registry = SimpleNamespace(async_update_entity=Mock())
        er = SimpleNamespace(async_get=lambda _: registry, RegistryEntryHider=SimpleNamespace(INTEGRATION="integration"),
                             async_entries_for_config_entry=Mock(return_value=entries))
        history = load("panel_history.py", {"DeyeEMSEntity": Base, "SensorEntity": type("SensorEntity", (), {}),
                                           "DOMAIN": C["DOMAIN"], "er": er})
        module = load("__init__.py", {**C, "__name__": "offline_integration",
                                     "async_hide_legacy_history_sensors": history["async_hide_legacy_history_sensors"]})
        entry = SimpleNamespace(entry_id="entry", version=1, minor_version=1)
        hass = SimpleNamespace(config_entries=SimpleNamespace(
            async_update_entry=Mock(side_effect=lambda item, **fields: item.__dict__.update(fields))))

        self.assertTrue(await module["async_migrate_entry"](hass, entry))
        er.async_entries_for_config_entry.assert_called_once_with(registry, "entry")
        self.assertEqual(registry.async_update_entity.call_count, 2)
        registry.async_update_entity.assert_any_call("sensor.forecast_0_pv_kw", hidden_by="integration")
        registry.async_update_entity.assert_any_call("sensor.history_alias", hidden_by="integration")
        self.assertTrue(await module["async_migrate_entry"](hass, entry))
        hass.config_entries.async_update_entry.assert_called_once_with(entry, minor_version=C["CONFIG_ENTRY_MINOR_VERSION"])
        self.assertEqual(registry.async_update_entity.call_count, 2)

        sensor = history["PanelHistorySensor"]
        cell = sensor(None, entry, "forecast_0_pv_kw", "Forecast", "kW", ("forecast", 0, "pv_kw"))
        summary = sensor(None, entry, "command_count_accepted", "Command count", None, ("command_count", "accepted"))
        self.assertFalse(cell._attr_entity_registry_visible_default)
        self.assertIsNone(cell._attr_device_info)
        self.assertFalse(hasattr(summary, "_attr_entity_registry_visible_default"))

    def test_message_history_preserves_complete_notices_and_clock_values(self):
        bindings = {"datetime": datetime, "DeyeEMSEntity": Base, "SensorEntity": type("SensorEntity", (), {}),
                    "EntityCategory": SimpleNamespace(DIAGNOSTIC="diagnostic")}
        diagnostic = load("sensor.py", bindings)["DeyeEMSSensor"]
        h = Harness()
        h.active()
        for row in h.co._tou_program(h.now)["rows"]:
            key = f"tou_time_{row['slot']}"
            h.set(key, "00:01:00")
            h.co._watch_setting(key, row["time"], h.now)
        rows = h.co.hardware_notices
        activity = "Doładowanie wstrzymane. Sprawdź dostępność i kolejność sześciu godzin TOU w Home Assistant."
        h.co.data = {"hardware_notices": rows, "runtime_activity": activity}
        item = diagnostic(h.co, object(), "runtime_message", "Komunikat", None)
        self.assertEqual(len(rows), 6)
        self.assertLessEqual(len(item.native_value), 255)
        for i in range(1, 7):
            self.assertIn(f"TOU {i} 00:01→", item.native_value)
        self.assertEqual(item.extra_state_attributes["komunikaty"], [activity, *(r["message"] for r in rows)])
        h.co.data = {"runtime_notice": "A" * 255}
        self.assertEqual(item.native_value, "A" * 255)
        self.assertIsNone(item.extra_state_attributes)
        h.co.data = {"runtime_notice": "B" * 256}
        self.assertNotIn("BBB", item.native_value)
        self.assertEqual(item.extra_state_attributes["komunikaty"], ["B" * 256])
        h.co.data = {}
        self.assertEqual(item.native_value, "Brak komunikatów")
        self.assertIsNone(item.extra_state_attributes)

    def test_configuration_failure_does_not_replace_current_activity_in_native_message(self):
        bindings = {"datetime": datetime, "DeyeEMSEntity": Base, "SensorEntity": type("SensorEntity", (), {}),
                    "EntityCategory": SimpleNamespace(DIAGNOSTIC="diagnostic")}
        bindings["CONFIGURATION_MESSAGES"] = load("runtime_messages.py", {})["CONFIGURATION_MESSAGES"]
        diagnostic = load("sensor.py", bindings)["DeyeEMSSensor"]
        coordinator = SimpleNamespace(data={"post_save_activation": {"status": "blocked",
            "reason": "configuration_pause_failed"}, "runtime_activity": "EMS czeka na okno taryfy."})
        item = diagnostic(coordinator, object(), "runtime_message", "Komunikat", None)
        self.assertIn("EMS czeka na okno taryfy.", item.native_value)
        self.assertIn("Nie udało się przejść do obserwacji", item.native_value)
        coordinator.data["post_save_activation"] = {"status": "idle"}
        self.assertEqual(item.native_value, "EMS czeka na okno taryfy.")

    def test_numeric_precision_is_never_declared_for_text_or_timestamp(self):
        bindings = {"datetime": datetime, "DeyeEMSEntity": Base, "SensorEntity": type("SensorEntity", (), {}),
                    "EntityCategory": SimpleNamespace(DIAGNOSTIC="diagnostic")}
        diagnostic = load("sensor.py", bindings)["DeyeEMSSensor"]
        history = load("panel_history.py", bindings)["PanelHistorySensor"]
        coordinator = SimpleNamespace(data={"status": "active", "control": {
            "cap_a": 23.45, "target_deadline": "2026-12-03T22:00:00+01:00"},
            "mode": "active", "inputs": {"report_stream": {"providers": 2}}})
        for sensor, expected in (
                (diagnostic(coordinator, object(), "runtime_message", "Komunikat", None), "Brak komunikatów"),
                (diagnostic(coordinator, object(), "status", "Stan", None), "active"),
                (history(coordinator, object(), "engine_mode", "Tryb", None, ("scalar", "snapshot", "mode")),
                 "Sterowanie aktywne"),
                (history(coordinator, object(), "deadline", "Termin", None, ("scalar", "control", "target_deadline")),
                 None)):
            self.assertIsNone(sensor.suggested_display_precision)
            if expected is not None:
                self.assertEqual(sensor.native_value, expected)
            else:
                self.assertEqual(sensor.native_value.isoformat(), "2026-12-03T22:00:00+01:00")
        coordinator.data["runtime_notice"] = "Doładowanie wstrzymane"
        message = diagnostic(coordinator, object(), "runtime_message", "Komunikat", None)
        self.assertEqual(message.native_value, "Doładowanie wstrzymane")
        self.assertIsNone(message.suggested_display_precision)
        current = diagnostic(coordinator, object(), "charge_cap", "Prąd", "A")
        counter = history(coordinator, object(), "providers", "Połączenia", None,
                          ("scalar", "report_stream", "providers"))
        self.assertEqual(current.suggested_display_precision, 2)
        self.assertEqual(current.native_value, 23.45)
        self.assertEqual(counter.suggested_display_precision, 1)
        self.assertEqual(counter.native_value, 2)
