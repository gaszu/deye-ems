"""Exercise telemetry decisions and their diagnostic explanations."""
from copy import deepcopy
from datetime import timedelta, timezone
import json
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch

from test_runtime import Harness, runtime

diag = SimpleNamespace(_UTC=timezone.utc, activation_diagnostics=runtime.activation_diagnostics)


def registry_stubs(module):
    helpers = ModuleType("homeassistant.helpers")
    helpers.entity_registry = module
    return {"homeassistant": ModuleType("homeassistant"), "homeassistant.helpers": helpers,
            "homeassistant.helpers.entity_registry": module}


def by_source(inputs):
    return {row["source"]: row for row in inputs["telemetry_details"]}


class TelemetryDiagnostics(unittest.IsolatedAsyncioTestCase):
    async def test_older_readings_are_used_while_the_same_inverter_is_reporting(self):
        h = Harness(options={"battery_source_profile": "deye"})
        device = SimpleNamespace(platform="esphome", device_id="test-device", config_entry_id="test-entry")
        registry = SimpleNamespace(async_get=lambda entity: device)
        with patch.dict(sys.modules, registry_stubs(SimpleNamespace(async_get=lambda hass: registry))):
            h.set("load_power", 1200, "W")
            h.set("load_l3_power", 0, "W", age=524)
            h.set("voltage", 52.55, "V", age=315)
            inputs = h.co._read_inputs(h.now)
            self.assertTrue(inputs["telemetry_valid"])
            self.assertEqual((inputs["load_l3_power"], inputs["voltage"]), (0, 52.55))
            rows = by_source(inputs)
            self.assertTrue(rows["load_l3_power"]["older_reading_accepted"])
            self.assertTrue(rows["voltage"]["older_reading_accepted"])
            self.assertEqual(rows["load_l3_power"]["age_seconds"], 524)
            h.set("load_power", 1300, "W")
            self.assertIsNone(h.co._read_inputs(h.now)["load_l3_power"])
            h.set("battery_power", 600, "W", age=31)
            self.assertIsNone(h.co._read_inputs(h.now)["voltage"])
            h.set("battery_power", 600, "W")
            h.set("load_power", 1200, "W")
            h.set("load_l3_power", 0, "W", age=601)
            h.set("voltage", 52.55, "V", age=601)
            retained = h.co._read_inputs(h.now)
            self.assertEqual(retained["load_l3_power"], 0)
            self.assertEqual(retained["voltage"], 52.55)
            h.set("load_l3_power", 0, "W", age=86400)
            self.assertEqual(h.co._read_inputs(h.now)["load_l3_power"], 0)
            h.set("load_l1_power", 600, "W", age=21)
            self.assertIsNone(h.co._read_inputs(h.now)["load_l3_power"])
            h.set("load_l1_power", 600, "W")
            h.set("load_power", 1300, "W")
            self.assertIsNone(h.co._read_inputs(h.now)["load_l3_power"])
            h.set("load_l3_power", 100, "W", age=601)
            self.assertIsNone(h.co._read_inputs(h.now)["load_l3_power"])

    async def test_grid_phase_uses_fresh_same_device_balance(self):
        h = Harness()
        device = SimpleNamespace(platform="esphome", device_id="test-device", config_entry_id="test-entry")
        registry = SimpleNamespace(async_get=lambda entity: device)
        with patch.dict(sys.modules, registry_stubs(SimpleNamespace(async_get=lambda hass: registry))):
            for stale_phase in (1, 2, 3):
                with self.subTest(stale_phase=stale_phase):
                    for phase, value in enumerate((400, 500, 300), 1):
                        h.set(f"grid_l{phase}_power", value, "W", age=175 if phase == stale_phase else 0)
                    h.set("grid_power", 1200, "W")
                    source = f"grid_l{stale_phase}_power"
                    inputs = h.co._read_inputs(h.now)
                    self.assertTrue(inputs["charge_power_valid"])
                    self.assertTrue(inputs["telemetry_valid"])
                    self.assertTrue(by_source(inputs)[source]["older_reading_accepted"])
                    h.set("grid_power", 1200, "W", age=21)
                    self.assertFalse(h.co._read_inputs(h.now)["charge_power_valid"])
                    h.set("grid_power", 1400, "W")
                    self.assertIsNone(h.co._read_inputs(h.now)[source])
            h.set("grid_power", 1200, "W")
            h.set("grid_l1_power", 400, "W", age=175)
            inputs = h.co._read_inputs(h.now)
            self.assertFalse(inputs["charge_power_valid"])
            rows = by_source(inputs)
            for source, value in (("grid_l1_power", 400), ("grid_l3_power", 300)):
                self.assertTrue(rows[source]["grid_sum_confirmed"])
                self.assertFalse(rows[source]["valid"])
                self.assertEqual((rows[source]["value"], rows[source]["age_seconds"]), (value, 175))
            h.set("grid_power", 1400, "W")
            self.assertFalse(any(row.get("grid_sum_confirmed") for row in h.co._read_inputs(h.now)["telemetry_details"]))

    async def test_idle_load_phase_accepts_small_difference_from_reported_total(self):
        h = Harness()
        device = SimpleNamespace(platform="esphome", device_id="test-device", config_entry_id="test-entry")
        registry = SimpleNamespace(async_get=lambda entity: device)
        for key, value, age in (("load_power", 186, 3), ("load_l1_power", 189, 3),
                                ("load_l2_power", 12, 3), ("load_l3_power", 0, 973)):
            h.set(key, value, "W", age=age)
        with patch.dict(sys.modules, registry_stubs(SimpleNamespace(async_get=lambda hass: registry))):
            inputs = h.co._read_inputs(h.now)
            self.assertTrue(inputs["telemetry_valid"])
            self.assertEqual(inputs["load_l3_power"], 0)
            detail = by_source(inputs)["load_l3_power"]
            self.assertEqual(detail["age_seconds"], 973)
            self.assertTrue(detail["older_reading_accepted"])

    async def test_voltage_and_current_keep_hundredths_without_raising_bms_limit(self):
        h = Harness()
        h.set("voltage", 54.956, "V")
        h.set("bms_charge_current", 108.129, "A")
        inputs = h.co._read_inputs(h.now)
        self.assertEqual(inputs["voltage"], 54.96)
        self.assertEqual(inputs["bms_cap_a"], 108.12)
        self.assertEqual(h.co._top_balance_voltage(inputs, h.now), 54.956)

    async def test_stale_voltage_explains_actual_age_and_existing_limit(self):
        h = Harness()
        h.set("voltage", 54, "V", age=240)
        boundary = h.co._read_inputs(h.now)
        self.assertTrue(boundary["telemetry_valid"])
        self.assertEqual(h.co._top_balance_voltage(boundary, h.now), 54)
        h.set("voltage", 54, "V", age=241)
        inputs = h.co._read_inputs(h.now)
        row = by_source(inputs)["voltage"]
        self.assertEqual((row["age_seconds"], row["max_age_seconds"]), (241, 240))
        self.assertEqual((row["value"], row["unit"], row["reason"], row["valid"]),
                         (54, "V", "stale", False))
        self.assertEqual(row["last_reported"],
                         (h.now-timedelta(seconds=241)).astimezone(diag._UTC).isoformat())
        self.assertFalse(inputs["telemetry_valid"])
        with self.assertRaisesRegex(ValueError, r"voltage.*241 s.*240 s"):
            h.co._preflight()
        self.assertEqual(h.calls, [])

    async def test_missing_future_restored_wrong_unit_and_invalid_values(self):
        for reason in ("missing", "future", "restored", "wrong_unit", "invalid"):
            with self.subTest(reason=reason):
                h = Harness()
                if reason == "missing":
                    h.states.pop(h.co._sources["grid_power"])
                elif reason == "future":
                    h.set("grid_power", 1800, "W", age=-3)
                elif reason == "restored":
                    h.set("grid_power", 1800, "W", attributes={"restored": True})
                elif reason == "wrong_unit":
                    h.set("grid_power", 1.8, "kW")
                else:
                    h.set("grid_power", "unknown", "W")
                inputs = h.co._read_inputs(h.now)
                row = by_source(inputs)["grid_power"]
                self.assertEqual(row["reason"], reason)
                self.assertFalse(row["valid"])
                self.assertFalse(inputs["telemetry_valid"])
                if reason == "future":
                    self.assertEqual(row["age_seconds"], -3)
                if reason == "wrong_unit":
                    self.assertEqual((row["unit"], row["expected_unit"]), ("kW", "W"))
                with self.assertRaises(ValueError):
                    h.co._preflight()
                self.assertEqual(h.calls, [])

    async def test_ct_activation_error_also_explains_stale_sensor_age(self):
        h = Harness(options={"topology": "load_with_external_ct"})
        h.set("work_mode", "Zero Export To CT")
        h.set("ct_grid_power", 2800, "W", age=35)
        for i in (1, 2, 3):
            h.set(f"ct_grid_l{i}_power", 2800/3, "W")
        inputs = h.co._read_inputs(h.now)
        self.assertEqual(inputs["topology_error"], "invalid_ct_grid_balance")
        self.assertFalse(inputs["telemetry_valid"])
        with self.assertRaisesRegex(ValueError, r"Topologia CT:.*ct_grid_power.*35 s.*30 s"):
            h.co._preflight()
        self.assertEqual(h.calls, [])

    async def test_bogus_provider_state_unit_and_attributes_never_leak(self):
        secret = "synthetic_secret_bad_sensor_payload"
        h = Harness()
        h.set("grid_power", secret, secret, attributes={"provider_response": secret})
        inputs = h.co._read_inputs(h.now)
        encoded = json.dumps(inputs["telemetry_details"])
        self.assertNotIn(secret, encoded)
        row = by_source(inputs)["grid_power"]
        self.assertIsNone(row["value"])
        self.assertIsNone(row["unit"])
        with self.assertRaises(ValueError) as raised:
            h.co._preflight()
        self.assertNotIn(secret, str(raised.exception))
        # Even finite numeric values outside the expected range are not echoed.
        h.set("grid_power", 123456789012345, "W")
        self.assertIsNone(by_source(h.co._read_inputs(h.now))["grid_power"]["value"])

    async def test_old_battery_report_explains_missing_power_comparison(self):
        h = Harness()
        h.set("battery_power", 29, "W", age=74.2)
        inputs = h.co._read_inputs(h.now)
        self.assertFalse(inputs["charge_power_valid"])
        self.assertIn({"source": "battery_power", "reason": "stale"}, inputs["telemetry_issues"])
        self.assertNotIn({"source": "charge_power", "reason": "time_skew"}, inputs["telemetry_issues"])
        # A new report with the same value restores validity, just as a change does.
        for power in (29, -320):
            h.set("battery_power", power, "W")
            current = h.co._read_inputs(h.now)
            self.assertTrue(current["charge_power_valid"])
            self.assertEqual(current["battery_power"], power)

    async def test_last_fault_remains_available_after_valid_measurements_return(self):
        h = Harness()
        h.set("battery_power", 0, "W", age=21)
        failed = h.co._read_inputs(h.now)
        self.assertFalse(failed["telemetry_valid"])
        fault = failed["last_telemetry_fault"]
        self.assertIn({"source": "charge_power", "reason": "time_skew"}, fault["issues"])
        self.assertTrue(fault["blocks_control"])
        repeated = h.co._read_inputs(h.now + timedelta(seconds=1))
        self.assertEqual(repeated["last_telemetry_fault"]["at"], fault["at"])
        h.set("battery_power", 0, "W")
        healthy = h.co._read_inputs(h.now)
        self.assertTrue(healthy["telemetry_valid"])
        self.assertEqual(healthy["last_telemetry_fault"], fault)

    async def test_alias_and_coherence_rows_do_not_weaken_original_guards(self):
        h = Harness()
        h.co._sources["max_charge_current_number"] = h.co._sources["grid_current_number"]
        inputs = h.co._read_inputs(h.now)
        self.assertEqual(by_source(inputs)["max_charge_current_number"]["reason"], "alias")
        self.assertFalse(inputs["telemetry_valid"])
        h = Harness()
        h.set("grid_power", 1800, "W", age=21)
        inputs = h.co._read_inputs(h.now)
        rows = by_source(inputs)
        self.assertTrue(rows["grid_power"]["valid"])
        self.assertEqual((rows["charge_power"]["reason"], rows["charge_power"]["observed_time_skew_seconds"],
                          rows["charge_power"]["max_time_skew_seconds"]), ("time_skew", 21, 20))
        self.assertFalse(inputs["charge_power_valid"])
        self.assertFalse(inputs["telemetry_valid"])
        self.assertIn("21 s, dopuszczalne 20 s", diag.activation_diagnostics(inputs["telemetry_details"]))

    async def test_latched_sources_show_age_without_inventing_expiry(self):
        h = Harness()
        h.set("bms_charge_current", 108, "A", age=3600)
        h.set("bms_blocking_charge", 0, age=3600)
        rows = by_source(h.co._read_inputs(h.now))
        for key in ("bms_charge_current", "bms_blocking_charge"):
            self.assertTrue(rows[key]["valid"])
            self.assertEqual(rows[key]["age_seconds"], 3600)
            self.assertIsNone(rows[key]["max_age_seconds"])

    async def test_esphome_hint_requires_real_registry_platform_and_failure(self):
        h = Harness()
        module = ModuleType("homeassistant.helpers.entity_registry")
        module.async_get = lambda hass: SimpleNamespace(async_get=lambda entity:
            SimpleNamespace(platform="esphome"))
        with patch.dict(sys.modules, registry_stubs(module)):
            self.assertEqual(h.co._read_inputs(h.now)["telemetry_hints"], [])
            h.set("voltage", 54, "V", age=241)
            inputs = h.co._read_inputs(h.now)
            row = by_source(inputs)["voltage"]
            self.assertEqual(row["platform"], "esphome")
            self.assertEqual(len(inputs["telemetry_hints"]), 1)
            hint = inputs["telemetry_hints"][0]
            self.assertEqual((hint["provider"], hint["reason"], hint["sources"]),
                             ("esphome", "stale", ["voltage"]))
            self.assertIn("raportowania encji ESPHome w Home Assistant", hint["message"])
            self.assertFalse(inputs["telemetry_valid"])
        # An ESPHome-looking entity name alone is not provider evidence.
        self.assertTrue(all(hint["provider"] == "generic"
                            for hint in h.co._read_inputs(h.now)["telemetry_hints"]))

    async def test_registry_failure_is_optional_and_cannot_interrupt_control(self):
        h = Harness()
        h.set("voltage", 54, "V", age=241)
        module = ModuleType("homeassistant.helpers.entity_registry")
        module.async_get = lambda hass: (_ for _ in ()).throw(AssertionError("synthetic_registry_failure"))
        with patch.dict(sys.modules, registry_stubs(module)):
            inputs = h.co._read_inputs(h.now)
            self.assertFalse(inputs["telemetry_valid"])
            self.assertIsNone(by_source(inputs)["voltage"]["platform"])
            self.assertTrue(all(hint["provider"] == "generic" for hint in inputs["telemetry_hints"]))

    async def test_diagnostics_leave_inputs_settings_and_controller_output_unchanged(self):
        enabled, disabled = Harness(), Harness()
        before_options, before_memory = deepcopy(enabled.co._options), deepcopy(enabled.co._memory)
        with patch.object(runtime, "describe_telemetry", return_value=([], [])):
            baseline = disabled.co._read_inputs(disabled.now)
        observed = enabled.co._read_inputs(enabled.now)
        pruned = {key: value for key, value in observed.items()
                  if key not in ("telemetry_details", "telemetry_hints")}
        expected = {key: value for key, value in baseline.items()
                    if key not in ("telemetry_details", "telemetry_hints")}
        self.assertEqual(pruned, expected)
        first = enabled.co._grid_input(observed, enabled.now, 75, False)
        second = disabled.co._grid_input(baseline, disabled.now, 75, False)
        self.assertEqual(enabled.co._controller(first), disabled.co._controller(second))
        self.assertEqual(enabled.co._options, before_options)
        self.assertEqual(enabled.co._memory, before_memory)
        self.assertEqual(enabled.calls, [])

