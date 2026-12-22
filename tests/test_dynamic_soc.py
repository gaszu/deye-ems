"""Reserve uses the exact inverter threshold without an extra margin."""
import unittest
from unittest.mock import AsyncMock, patch

from test_runtime import Harness, SOURCES, runtime
import test_installable as boundary
import test_planner as planner_tests


class DynamicSOC(unittest.IsolatedAsyncioTestCase):
    async def test_full_grid_ceiling_is_opt_in_and_does_not_change_reserve(self):
        h = Harness()
        key = "grid_max_soc_percent"
        self.assertEqual(h.co.options[key], 95)
        before = h.co.options["min_soc_percent"]
        flow = boundary.Installation().flow()["DeyeEMSOptionsFlow"]()
        flow.config_entry = h.entry
        h.entry.runtime_data = h.co
        flow.hass = h.hass
        form = await flow.async_step_parameters()
        selector = next(v for k, v in form["data_schema"].items() if k.key == key)
        self.assertEqual(selector["args"][0]["max"], 100)
        for limit in (96, 100, 91):
            await h.co.async_set_option(key, limit)
            self.assertEqual(h.co.options[key], limit)
            self.assertEqual(h.co.options["min_soc_percent"], before)
        for limit in (101, 100.1, 44):
            with self.assertRaises(ValueError):
                await h.co.async_set_option(key, limit)
        self.assertEqual(h.co.options[key], 91)
        self.assertEqual(h.calls, [])

    def test_planner_validates_fifteen_percent_only_with_explicit_lower_bound(self):
        data = planner_tests.fixture()
        data["config"].update(minimum_soc_percent=15, minimum_soc_lower_bound=15)
        self.assertEqual(planner_tests.plan_energy(data)["quality"], "valid")
        data["config"]["minimum_soc_percent"] = 14
        self.assertEqual(planner_tests.plan_energy(data)["quality"], "invalid")

    async def test_panel_save_updates_inverter_threshold_and_reserve(self):
        h = Harness()
        h.set("battery_low_soc", 35, "%")
        await h.co.async_set_option("min_soc_percent", 30)
        self.assertEqual(h.calls, [("number", "set_value", {"entity_id": SOURCES["battery_low_soc"], "value": 30})])
        self.assertEqual(h.entry.options["min_soc_percent"], 30)
        self.assertEqual(h.co.options["min_soc_inverter_threshold"], 30)
        self.assertEqual(h.co.options["min_soc_lower_bound"], 30)
        self.assertEqual(h.co.options["effective_min_soc_percent"], 30)
        await h.co.async_set_option("min_soc_percent", 30)
        self.assertEqual(len(h.calls), 1)

    async def test_number_save_confirms_threshold_before_persisting_changed_options(self):
        h = Harness(options={"min_soc_percent": 40})
        h.set("battery_low_soc", 35, "%")
        await h.co.async_set_option("min_soc_percent", 30, from_number_entity=True)
        self.assertEqual(h.calls[0][2]["value"], 30)
        self.assertEqual(h.entry.options["min_soc_percent"], 30)
        self.assertEqual(h.co._effective_min_soc(), 40)

    async def test_write_failures_and_late_report_keep_previous_effective_floor(self):
        for transport_error in (True, False):
            with self.subTest(transport_error=transport_error):
                h = Harness(options={"min_soc_percent": 20})
                h.set("battery_low_soc", 35, "%")
                if transport_error:
                    h.fail_service = True
                else:
                    h.hass.services.async_call = AsyncMock()
                with patch("asyncio.sleep", new=AsyncMock()):
                    with self.assertRaises(ValueError) as raised:
                        await h.co.async_set_option("min_soc_percent", 30)
                self.assertEqual(raised.exception.code, "configuration_reserve_write" if transport_error
                                 else "configuration_reserve_readback")
                self.assertEqual(h.entry.options["min_soc_percent"], 20)
                h.set("battery_low_soc", 30, "%")
                self.assertEqual(h.co._effective_min_soc(), 35)
                self.assertFalse(h.store.saved["reserve_write_guard"]["confirmed"])

    async def test_range_step_and_top_balance_reject_writes(self):
        h = Harness()
        h.set("battery_low_soc", 10, "%", attributes={"min": 0, "max": 80, "step": 5})
        self.assertEqual(h.co.reserve_write_choices(), tuple(range(5, 81, 5)))
        with self.assertRaises(ValueError):
            await h.co.async_set_option("min_soc_percent", 14)
        h.co._memory["top_balance"] = {"status": "active"}
        with self.assertRaises(ValueError):
            await h.co.async_set_option("min_soc_percent", 15)
        self.assertEqual(h.calls, [])

    async def test_threshold_rise_raises_effective_floor_and_protected_tou(self):
        h = Harness(options={"min_soc_percent": 15})
        h.active()
        h.set("battery_low_soc", 20, "%")
        for slot in (3, 5):
            h.set(f"tou_soc_{slot}", 15, "%")
        self.assertEqual(h.co._effective_min_soc(), 20)
        await h.co._repair_floor(h.now)
        for slot in (3, 5):
            self.assertEqual(h.states[SOURCES[f"tou_soc_{slot}"]].state, "20")
        self.assertEqual(h.co.options["min_soc_percent"], 15)

    async def test_planner_receives_low_reserve_and_explicit_validated_lower_bound(self):
        h = Harness(options={"min_soc_percent": 15})
        seen = []
        def planner(inputs):
            seen.append(inputs["config"])
            return {"status": "invalid", "targets": {}}
        h.co._planner = planner
        await h.co._make_plan(h.now, h.co._read_inputs(h.now))
        self.assertEqual(seen[0]["minimum_soc_percent"], 15)
        self.assertEqual(seen[0]["minimum_soc_lower_bound"], 10)
        g = h.co._grid_input(h.co._read_inputs(h.now), h.now, 20, False)
        g["soc"] = 17
        decision = runtime.calculate_grid_charge(g)
        self.assertNotEqual(decision["reason"], "window_or_policy_blocked")
        self.assertGreater(decision["need_a"], 0)

    async def test_unavailable_or_restored_threshold_blocks_activation_and_save(self):
        for state, attributes in (("unavailable", {}), ("10", {"restored": True}), ("91", {})):
            with self.subTest(state=state, attributes=attributes):
                h = Harness(options={"min_soc_percent": 15})
                h.set("battery_low_soc", state, "%", attributes=attributes)
                self.assertFalse(h.co.options["min_soc_bound_valid"])
                with self.assertRaises(ValueError):
                    h.co._preflight()
                with self.assertRaises(ValueError):
                    await h.co.async_set_option("min_soc_percent", 15)

    async def test_lost_threshold_does_not_lower_tou_and_stops_grid_charging(self):
        h = Harness(options={"min_soc_percent": 15})
        h.active()
        h.co._memory["soc_floor_guard"] = {"lower_bound": 55}
        h.set("grid_current_number", 30, "A")
        h.set("tou_gc_6", "on")
        h.set("tou_soc_3", 60, "%")
        h.set("battery_low_soc", "unavailable", "%")
        await h.tick()
        self.assertEqual(h.co._effective_min_soc(), 55)
        self.assertEqual(h.current_calls(), [0])
        self.assertEqual(h.states[SOURCES["tou_gc_6"]].state, "off")
        self.assertEqual(h.states[SOURCES["tou_soc_3"]].state, "60")

    async def test_upgrade_keeps_user_reserve_and_rejects_buffered_cache(self):
        h = Harness(options={"min_soc_percent": 37, "reserve_margin_soc_percent": 8})
        self.assertNotIn("reserve_margin_soc_percent", h.co.options)
        h.store.saved = {"mode": "shadow", "soc_floor_guard": {"lower_bound": 37},
                         "plan": {"quality": "valid"}, "target_cache": {"night": {"soc_percent": 45}},
                         "safety_raise": {"night": 45}}
        h.set("battery_low_soc", 32, "%")
        await h.co.async_initialize()
        self.assertEqual(h.co._expected_hardware_settings()["battery_low_soc"], 37)
        self.assertEqual(h.co._effective_min_soc(), 37)
        self.assertEqual(h.entry.options["min_soc_percent"], 37)
        self.assertEqual(h.co.mode, "shadow")
        for key in ("plan", "target_cache", "safety_raise"):
            self.assertEqual(h.co._memory[key], {})
        self.assertFalse(h.calls)
        await h.co.async_shutdown()

    async def test_target_matches_reserve_at_supported_upper_boundary(self):
        h = Harness(options={"min_soc_percent": 40, "grid_max_soc_percent": 90})
        h.set("battery_low_soc", 40, "%", attributes={"min": 5, "max": 90, "step": 1})
        await h.co.async_set_option("min_soc_percent", 90)
        self.assertEqual(h.co._effective_min_soc(), 90)
        self.assertEqual(h.calls[0][2]["value"], 90)

    async def test_native_flow_confirms_new_threshold_and_rejects_invalid_save(self):
        h = Harness()
        h.set("battery_low_soc", 35, "%", attributes={"min": 0, "max": 85, "step": 5})
        flow = boundary.Installation().flow()["DeyeEMSOptionsFlow"]()
        flow.config_entry = h.entry
        h.entry.runtime_data = h.co
        flow.hass = h.hass
        form = await flow.async_step_parameters()
        selector = next(v for k, v in form["data_schema"].items() if k.key == "min_soc_percent")
        self.assertEqual(selector["args"][0]["min"], 5)
        result = await flow.async_step_parameters({"min_soc_percent": 30})
        self.assertEqual(result["type"], "create_entry")
        self.assertEqual(h.calls[0][2]["value"], 30)
        result = await flow.async_step_parameters({"min_soc_percent": 29})
        self.assertEqual(result["errors"]["min_soc_percent"], "reserve_outside_inverter_range")

    def test_fractional_threshold_rounds_up_and_prefix_includes_low_soc(self):
        h = Harness()
        h.set("battery_low_soc", 10.2, "%")
        self.assertEqual(h.co._soc_lower_bound(), 11)
        values = boundary.Installation().flow()
        _, mapping = values["_deye_prefix_sources"]("second_")
        self.assertEqual(mapping["battery_low_soc"], "number.second_battery_low_soc")
