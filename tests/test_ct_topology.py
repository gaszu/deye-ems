"""CT metering separates public-grid exchange from the inverter GRID port."""
from copy import deepcopy
from datetime import datetime, timedelta
import unittest
from unittest.mock import AsyncMock, patch

from test_runtime import Harness, SOURCES, TZ, runtime
import test_runtime as fixtures
import test_installable as boundary


def ct_harness(*, when=None, **options):
    h = Harness(when=when, options={"topology": "load_with_external_ct", "inverter_max_power_kw": 10,
                         "extra_loads_managed": True, "extra_loads": [], **options})
    h.set("work_mode", "Zero Export To CT")
    h.set("load_power", 5000, "W")
    h.set("grid_power", -2000, "W")
    h.set("ct_grid_power", 0, "W")
    for i, load, port in ((1, 3000, -2000), (2, 1000, 0), (3, 1000, 0)):
        h.set(f"load_l{i}_power", load, "W")
        h.set(f"grid_l{i}_power", port, "W")
        h.set(f"ct_grid_l{i}_power", 0, "W")
    return h


class CTTopology(unittest.IsolatedAsyncioTestCase):
    def test_ct_keeps_separate_aggregate_headroom_with_an_asymmetric_branch(self):
        h = ct_harness()
        h.set("asymmetric_phase_feeding", "on")
        h.set("load_power", 3104, "W")
        h.set("grid_power", 4966, "W")
        h.set("ct_grid_power", 4966, "W")
        h.set("grid_current_number", 35, "A")
        for i, load, port in ((1, 143, 1651), (2, 2581, 1662), (3, 380, 1653)):
            h.set(f"load_l{i}_power", load, "W")
            h.set(f"grid_l{i}_power", port, "W")
            h.set(f"ct_grid_l{i}_power", port, "W")
        inputs = h.co._read_inputs(h.now)
        self.assertIs(inputs["grid_charge_balanced"], True)
        grid = h.co._grid_input(inputs, h.now, 75, False)
        cap = runtime.calculate_grid_charge_increase_cap(grid)
        watts_per_amp = grid["battery_voltage_v"] / grid.get("charge_efficiency", .9)
        self.assertGreater(cap["increase_cap_a"], 70)
        self.assertLessEqual(cap["increase_cap_a"] * watts_per_amp, 10000)
        h.set("ct_grid_l2_power", 4550, "W")
        h.set("ct_grid_power", 7854, "W")
        grid = h.co._grid_input(h.co._read_inputs(h.now), h.now, 75, False)
        cap = runtime.calculate_grid_charge_increase_cap(grid)
        self.assertEqual(cap["connection_step_headroom_a"], int((12000 - 7854) / watts_per_amp))
        self.assertIsNone(cap["port_step_headroom_a"])
        self.assertGreater(cap["increase_cap_a"], 70)
        self.assertEqual(runtime.calculate_grid_charge_cap(grid)["phase_model"], "aggregate_ct")
        h.set("grid_l2_power", 2000, "W")
        h.set("grid_power", 5304, "W")
        self.assertIs(h.co._read_inputs(h.now)["grid_charge_balanced"], True)

    def test_grid_export_to_ct_branch_consumes_the_shared_conversion_budget(self):
        h = ct_harness()
        h.set("grid_current_number", 35, "A")
        h.set("load_power", 3000, "W")
        for export in (6000, 7000, 10000):
            with self.subTest(export=export):
                h.set("load_power", 3000 + export, "W")
                h.set("grid_power", -export, "W")
                for i in (1, 2, 3):
                    h.set(f"grid_l{i}_power", -export / 3, "W")
                    h.set(f"load_l{i}_power", 1000 + export / 3, "W")
                grid = h.co._grid_input(h.co._read_inputs(h.now), h.now, 75, False)
                cap = runtime.calculate_grid_charge_cap(grid)
                self.assertTrue(cap["telemetry_ok"])
                headroom = max(10000 - 3000 - export, 0)
                self.assertEqual(cap["converter_cap_a"], int(headroom / cap["power_per_a_w"]))
                self.assertLessEqual(cap["cap_a"], cap["converter_cap_a"])
                if headroom == 0:
                    result = runtime.calculate_grid_charge({**grid, "safety_only": True})
                    self.assertEqual(result["next_a"], 0)
                    self.assertTrue(result["write"])

    async def test_connection_limit_can_exceed_inverter_rating_without_raising_converter_cap(self):
        h = ct_harness()
        await h.co.async_set_option("grid_import_limit_kw", 16)
        await h.co.async_set_option("grid_phase_limit_kw", 7)
        # The14kW utility import includes5kW of the passive CT branch;
        # only9kW traverses the10kW inverter's GRID port.
        h.set("grid_power", 9000, "W")
        h.set("ct_grid_power", 14000, "W")
        for i in (1, 2, 3):
            h.set(f"grid_l{i}_power", 3000, "W")
            h.set(f"ct_grid_l{i}_power", 14000/3, "W")
        inputs = h.co._read_inputs(h.now)
        self.assertTrue(inputs["telemetry_valid"])
        g = h.co._grid_input(inputs, h.now, 85, False)
        cap = runtime.calculate_grid_charge_cap(g)
        self.assertEqual(g["total_limit_w"], 16000)
        self.assertEqual(g["conversion_total_limit_w"], 10000)
        self.assertIsNone(g["inverter_grid_import_limit_w"])
        self.assertFalse(cap["inverter_port_limit_applies"])
        self.assertIsNone(cap["inverter_port_within_limits"])
        self.assertTrue(cap["grid_within_limits"])
        self.assertGreater(cap["cap_a"], 0)
        low = runtime.calculate_grid_charge_cap({**g, "total_limit_w": 10000})
        self.assertFalse(low["grid_within_limits"])
        self.assertLess(low["cap_a"], cap["cap_a"])

    def test_ct_native_import_above_conversion_rating_uses_utility_budget(self):
        h = ct_harness(grid_import_limit_kw=20)
        h.set("load_power", 14000, "W")
        h.set("grid_power", 11000, "W")
        h.set("ct_grid_power", 14000, "W")
        for i in (1, 2, 3):
            h.set(f"load_l{i}_power", 14000/3, "W")
            h.set(f"grid_l{i}_power", 11000/3, "W")
            h.set(f"ct_grid_l{i}_power", 14000/3, "W")
        h.set("grid_current_number", 0, "A")
        inputs = h.co._read_inputs(h.now)
        self.assertTrue(inputs["telemetry_valid"])
        self.assertAlmostEqual(inputs["outside_load_w"], 3000)
        self.assertAlmostEqual(inputs["raw_load_power"], 11000)
        g = h.co._grid_input(inputs, h.now, 85, False)
        cap = runtime.calculate_grid_charge_cap(g)
        self.assertFalse(cap["inverter_port_limit_applies"])
        self.assertEqual(cap["connection_grid_excess_w"], 0)
        self.assertEqual(cap["inverter_port_excess_w"], 0)
        self.assertGreater(runtime.calculate_grid_charge_increase_cap(g)["increase_cap_a"], 0)
        # When configured as LOAD-only, the whole load is behind the inverter.
        # The same 14 kW native import cannot leave additional grid room.
        load_only = {**g, "external_ct": False,
                     "inverter_grid_import_limit_w": 10000,
                     "grid_port_w": 14000, "grid_port_load_w": 14000,
                     "grid_port_phases_w": [14000/3]*3,
                     "grid_port_load_phases_w": [14000/3]*3}
        self.assertEqual(runtime.calculate_grid_charge_increase_cap(load_only)["increase_cap_a"], 0)

    async def test_work_mode_switches_in_both_directions_even_if_ems_already_has_target(self):
        h = ct_harness()
        entity = h.co._sources["work_mode"]
        options = {"options": ["Selling First", "Zero Export To CT", "Zero Export To Load"]}
        h.set("work_mode", "Zero Export To Load", attributes=options)
        for topology, mode in (("load_with_external_ct", "Zero Export To CT"),
                               ("load_only", "Zero Export To Load")):
            with self.subTest(topology=topology):
                await h.co.async_set_option("topology", topology)
                self.assertEqual(h.calls[-1], ("select", "select_option", {"entity_id": entity, "option": mode}))
                self.assertEqual(h.states[entity].state, mode)
                self.assertEqual(h.entry.options["topology"], topology)
                self.assertEqual(h.co.mode, "shadow")
                h.advance(11)
        self.assertEqual(len(h.calls), 2)

    async def test_missing_work_mode_confirmation_keeps_saved_layout(self):
        h = ct_harness()
        h.set("work_mode", "Zero Export To CT", attributes={"options": ["Zero Export To Load", "Zero Export To CT"]})
        h.hass.services.async_call = AsyncMock()
        with patch.object(runtime.asyncio, "sleep", new_callable=AsyncMock):
            with self.assertRaisesRegex(ValueError, "nie zgłosiła"):
                await h.co.async_set_option("topology", "load_only")
        h.hass.services.async_call.assert_awaited_once()
        self.assertEqual(h.co.options["topology"], "load_with_external_ct")
        self.assertEqual(h.co.mode, "shadow")

    async def test_saved_ct_selection_survives_coordinator_reload_and_activation(self):
        h = ct_harness()
        h.entry.options = {**h.entry.options, "topology": "load_only"}
        h.co._options["topology"] = "load_only"
        await h.co.async_set_option("topology", "load_with_external_ct")
        self.assertEqual(h.entry.options["topology"], "load_with_external_ct")
        self.assertEqual(h.calls, [])
        await h.co.async_shutdown()
        h.co = fixtures.Coordinator(h.hass, h.entry, store=h.store, clock=lambda: h.now,
                                    statistics_provider=h.statistics)
        await h.co.async_initialize()
        h.co._plan_due = h.now.timestamp()+10000
        await h.co.async_request_refresh()
        self.assertEqual(h.co.options["topology"], "load_with_external_ct")
        self.assertEqual(h.co._hardware_mode_issues(), [])
        await h.co.async_set_mode("active")
        self.assertEqual(h.co.mode, "active")

    def test_inverter_exports_to_cwu_while_ct_reports_zero_import(self):
        h = ct_harness()
        inputs = h.co._read_inputs(h.now)
        self.assertTrue(inputs["telemetry_valid"])
        self.assertEqual(inputs["grid_power"], 0)
        self.assertEqual(inputs["grid_port_power"], -2000)
        self.assertEqual(inputs["outside_load_w"], 2000)
        self.assertEqual(inputs["load_power"], 5000)
        self.assertEqual(inputs["raw_load_power"], 3000)
        self.assertEqual(inputs["load_and_grid_output_w"], 5000)
        self.assertFalse(inputs["grid_charge_balanced"])
        g = h.co._grid_input(inputs, h.now, 85, False)
        self.assertEqual(g["load_w"], 5000)
        self.assertEqual(g["outside_load_w"], 0)  # already included once
        self.assertEqual(sum(g["load_phases_w"]), 5000)
        h.set("asymmetric_phase_feeding", "on")
        inputs = h.co._read_inputs(h.now)
        self.assertIs(inputs["grid_charge_balanced"], True)
        grid = h.co._grid_input(inputs, h.now, 85, False)
        limit = runtime.calculate_grid_charge_cap(grid)
        self.assertGreater(limit["cap_a"], 0)
        self.assertLessEqual(limit["cap_a"] * limit["power_per_a_w"], 10000 - 3000 - 2000)

    def test_backup_only_source_cannot_pass_as_total_demand(self):
        h = ct_harness()
        h.set("load_power", 100, "W")
        for phase in (1, 2, 3):
            h.set(f"load_l{phase}_power", 100 / 3, "W")
        inputs = h.co._read_inputs(h.now)
        self.assertFalse(inputs["telemetry_valid"])
        self.assertIsNone(inputs["raw_load_power"])

    def test_ct_import_is_not_confused_with_inverter_port_import(self):
        h = ct_harness()
        h.set("grid_power", 1000, "W")
        h.set("grid_l1_power", 1000, "W")
        h.set("ct_grid_power", 3000, "W")
        h.set("ct_grid_l1_power", 3000, "W")
        inputs = h.co._read_inputs(h.now)
        self.assertEqual(inputs["outside_load_w"], 2000)
        self.assertEqual(inputs["grid_power"], 3000)
        self.assertEqual(inputs["grid_port_power"], 1000)

    def test_ct_work_mode_requires_explicit_ct_topology(self):
        h = ct_harness()
        h.co._preflight()
        h.co._options["topology"] = "load_only"
        with self.assertRaisesRegex(ValueError, "Zero Export To Load"):
            h.co._preflight()
        self.assertEqual(h.calls, [])

    def test_ct_sequential_power_reports_keep_twenty_second_boundary(self):
        for skew, valid in ((10.5, True), (20, True), (20.001, False), (31, False)):
            with self.subTest(skew=skew):
                h = ct_harness()
                h.set("ct_grid_l1_power", 0, "W", age=skew)
                self.assertEqual(h.co._read_inputs(h.now)["telemetry_valid"], valid)

    def test_missing_stale_restored_wrong_unit_and_swapped_ct_fail_closed(self):
        for mutation in ("missing", "stale", "restored", "unit", "direction", "same_meter", "skew"):
            with self.subTest(mutation=mutation):
                h = ct_harness()
                if mutation == "missing":
                    del h.states[SOURCES["ct_grid_l1_power"]]
                elif mutation == "stale":
                    h.set("ct_grid_l1_power", 0, "W", age=31)
                elif mutation == "restored":
                    h.set("ct_grid_l1_power", 0, "W", attributes={"restored": True})
                elif mutation == "unit":
                    h.set("ct_grid_l1_power", 0, "kW")
                elif mutation == "direction":
                    h.set("grid_l1_power", 2000, "W")
                    h.set("grid_power", 2000, "W")
                elif mutation == "same_meter":
                    h.co._sources["ct_grid_power"] = h.co._sources["grid_power"]
                else:
                    h.set("ct_grid_l1_power", 0, "W", age=21)
                self.assertFalse(h.co._read_inputs(h.now)["telemetry_valid"])
                with self.assertRaisesRegex(ValueError, "Topologia CT"):
                    h.co._preflight()

    def test_legacy_aliases_cannot_feed_port_limit_in_ct_mode(self):
        legacy = {key: f"sensor.deye_inverter_{key}" for key in
                  ("grid_power", "grid_l1_power", "grid_l2_power", "grid_l3_power")}
        h = ct_harness(sources=legacy)
        h.set("grid_power", 6000, "W")
        h.set("ct_grid_power", 13000, "W")
        h.set("load_power", 10000, "W")
        for phase, port, utility in ((1, 2000, 4400), (2, 2000, 4300), (3, 2000, 4300)):
            h.set(f"grid_l{phase}_power", port, "W")
            h.set(f"ct_grid_l{phase}_power", utility, "W")
            h.set(f"load_l{phase}_power", 1000 + utility - port, "W")
            h.set_entity(legacy[f"grid_l{phase}_power"], utility, "W")
        h.set_entity(legacy["grid_power"], 13000, "W")
        inputs = h.co._read_inputs(h.now)
        self.assertTrue(inputs["telemetry_valid"])
        self.assertEqual(inputs["grid_port_power"], 6000)
        self.assertEqual(inputs["grid_power"], 13000)
        self.assertEqual(inputs["outside_load_w"], 7000)
        self.assertEqual(h.co._options["sources"]["grid_power"], legacy["grid_power"])
        self.assertEqual(h.co.options["sources"]["grid_power"], "sensor.deye_inverter_internal_ct_power")
        del h.states[h.co._sources["grid_power"]]
        self.assertFalse(h.co._read_inputs(h.now)["telemetry_valid"])

    def test_custom_ct_port_mapping_and_load_defaults_are_preserved(self):
        manual = "sensor.independent_grid_port_meter"
        h = Harness(options={"topology": "load_with_external_ct",
                             "sources": {"grid_power": manual}})
        self.assertEqual(h.co._sources["grid_power"], manual)
        load = Harness(options={"sources": {"grid_power": "sensor.deye_inverter_grid_power"}})
        self.assertEqual(load.co._sources["grid_power"], "sensor.deye_inverter_internal_ct_power")
        for key in ("ct_grid_power", "ct_grid_l1_power", "ct_grid_l2_power", "ct_grid_l3_power"):
            load.states.pop(load.co._sources[key], None)
        self.assertTrue(load.co._read_inputs(load.now)["telemetry_valid"])

    def test_negative_branch_on_one_phase_cannot_be_hidden_by_other_phases(self):
        with self.assertRaises(runtime.CTBalanceError) as caught:
            runtime.ct_load_balance(3000, [1000]*3, 0, [500, -500, 0], 2000, [0, 2000, 0])
        self.assertEqual(caught.exception.reason, "negative_outside_load_check_ct_direction")
        self.assertEqual(caught.exception.details,
                         dict(phase="L1", ct_w=0, grid_w=500, difference_w=-500))

    def _staggered_ct(self, h, gap=6):
        # Synthetic rapid redistribution across phases. Separate report groups
        # are individually coherent; their aggregate import is nearly equal.
        h.set("load_power", 4400, "W")
        h.set("grid_power", 7760, "W")
        h.set("ct_grid_power", 7800, "W", age=gap)
        h.set("battery_power", -4400, "W")
        for i, load, port in ((1, 100, 3200), (2, 2300, 3200), (3, 2000, 1360)):
            h.set(f"load_l{i}_power", load, "W")
            h.set(f"grid_l{i}_power", port, "W")
            h.set(f"ct_grid_l{i}_power", 2600, "W", age=gap)

    def test_ct_disjoint_phase_reports_preserve_independent_three_phase_budgets(self):
        h = ct_harness()
        self._staggered_ct(h)
        h.set("grid_current_number", 70, "A")
        inputs = h.co._read_inputs(h.now)
        self.assertTrue(inputs["telemetry_valid"])
        self.assertIsNone(inputs["topology_error"])
        self.assertEqual(inputs["grid_port_power"], 7760)
        self.assertEqual(inputs["grid_power"], 7800)
        self.assertEqual(inputs["outside_load_w"], 40)
        self.assertEqual(inputs["raw_load_power"], 4360)
        self.assertEqual(inputs["raw_load_l1_power"], 100)  # no unverified branch subtraction
        detail = next(i["ct_detail"] for i in inputs["telemetry_issues"] if i["source"] == "ct_balance")
        self.assertEqual(detail["code"], "ct_phase_reports_asynchronous")
        self.assertEqual(detail["seconds"], 6)
        self.assertEqual(detail["difference_w"], -600)
        self.assertFalse(inputs["last_telemetry_fault"]["blocks_control"])
        grid = h.co._grid_input(inputs, h.now, 85, False)
        cap = runtime.calculate_grid_charge_cap(grid)
        self.assertTrue(cap["grid_within_limits"])
        self.assertGreaterEqual(cap["cap_a"], 70)
        for limit in ("total_limit_w", "inverter_grid_import_limit_w"):
            reduced = runtime.calculate_grid_charge_cap({**grid, limit: 5000})
            self.assertFalse(reduced["grid_within_limits"])
            self.assertLess(reduced["cap_a"], 70)
        self.assertEqual(runtime.calculate_grid_charge_cap({**grid, "bms_cap_a": 0})["cap_a"], 0)

    def test_ct_disagreement_still_blocks_when_totals_or_report_groups_are_invalid(self):
        for fault in ("simultaneous", "overlapping", "too_old", "incoherent_group",
                      "negative_total", "bad_sum", "missing", "single_phase"):
            with self.subTest(fault=fault):
                if fault == "single_phase":
                    with self.assertRaises(runtime.CTBalanceError):
                        runtime.ct_load_balance(3000, [1000]*3, 0, [500,-500,0],
                                                2000, [0,2000,0], phase_report_gap_seconds=6)
                    continue
                h = ct_harness()
                self._staggered_ct(h, gap={"simultaneous":0,"overlapping":1,"too_old":21}.get(fault, 6))
                if fault == "incoherent_group":
                    h.set("ct_grid_l3_power", 2600, "W", age=2)
                elif fault == "negative_total":
                    h.set("ct_grid_power", 7200, "W", age=6)
                    for i in range(1,4):
                        h.set(f"ct_grid_l{i}_power", 2400, "W", age=6)
                elif fault == "bad_sum":
                    h.set("ct_grid_power", 9800, "W", age=6)
                elif fault == "missing":
                    del h.states[h.co._sources["ct_grid_l1_power"]]
                self.assertFalse(h.co._read_inputs(h.now)["telemetry_valid"])

    async def test_staggered_ct_reports_do_not_zero_running_grid_charge(self):
        from test_tariff_runtime import options
        h = ct_harness(when=datetime(2026, 12, 22, 13, 30, tzinfo=TZ),
                       winter_weather_soc_percent=85, **options("tauron_g13_2026"))
        h.set("soc", 25, "%")
        h.set("load_power", 1800, "W")
        h.set("grid_power", 1800, "W")
        h.set("ct_grid_power", 1800, "W")
        for i in range(1,4):
            h.set(f"load_l{i}_power", 600, "W")
            h.set(f"grid_l{i}_power", 600, "W")
            h.set(f"ct_grid_l{i}_power", 600, "W")
        for row in h.co._tou_program(h.now)["rows"]:
            h.set(f"tou_time_{row['slot']}", row["time"])
            h.set(f"tou_gc_{row['slot']}", "on" if row["grid_charge_allowed"] else "off")
            h.set(f"tou_soc_{row['slot']}", 95, "%", attributes={"max": 100})
        await h.tick()
        h.active()
        await h.tick()
        for i in range(3):
            h.advance(10)
            await h.tick()
        self.assertGreater(h.current_calls()[-1], 0)
        before = len(h.current_calls())
        for _ in range(6):
            h.advance(10)
            self._staggered_ct(h)
            await h.tick()
            self.assertTrue(h.co.data["inputs"]["telemetry_valid"])
            self.assertFalse(h.co.data["inputs"]["last_telemetry_fault"]["blocks_control"])
        self.assertTrue(all(value > 0 for value in h.current_calls()[before:]))
        self.assertGreater(float(h.co._state("grid_current_number").state), 0)

        # A true coherent total overload must still cause a protective reduction.
        h.advance(10)
        self._staggered_ct(h)
        h.set("ct_grid_power", 13700, "W", age=6)
        for i in range(1,4):
            h.set(f"ct_grid_l{i}_power", 13700/3, "W", age=6)
        h.set("load_power", 10000, "W")
        for i in range(1,4):
            h.set(f"load_l{i}_power", 10000/3, "W")
        previous = float(h.co._state("grid_current_number").state)
        await h.tick()
        self.assertLess(float(h.co._state("grid_current_number").state), previous)

        # Real BMS prohibition still stops; after recovery, even consistently
        # staggered phase reports must allow autonomous restart in this window.
        h.advance(10)
        self._staggered_ct(h)
        h.set("bms_charge_current", 0, "A")
        await h.tick()
        self.assertEqual(float(h.co._state("grid_current_number").state), 0)
        h.set("bms_charge_current", 108, "A")
        for _ in range(24):
            h.advance(10)
            h.set("load_power", 2000, "W")
            h.set("grid_power", 2100, "W")
            h.set("ct_grid_power", 2140, "W", age=6)
            h.set("battery_power", 0, "W")
            for i, load, port, ct in ((1,100,1200,700), (2,1200,600,700), (3,700,300,740)):
                h.set(f"load_l{i}_power", load, "W")
                h.set(f"grid_l{i}_power", port, "W")
                h.set(f"ct_grid_l{i}_power", ct, "W", age=6)
            await h.tick()
            self.assertTrue(h.co.data["inputs"]["telemetry_valid"])
            if float(h.co._state("grid_current_number").state) > 0:
                break
        self.assertGreater(float(h.co._state("grid_current_number").state), 0)
        self.assertEqual(h.co.mode, "active")

    async def test_profile_does_not_add_external_branch_to_deye_total(self):
        h = ct_harness()
        async def provider(*args):
            rows = fixtures.ProfilesAndCache().rows
            return {SOURCES["load_power"]: rows(h.now, 5000),
                    SOURCES["ct_grid_power"]: rows(h.now, 0),
                    h.co._sources["grid_power"]: rows(h.now, -2000)}
        h.co._statistics_provider = provider
        result = await h.co._load_profile(h.now)
        self.assertTrue(result["profiles"])
        self.assertTrue(all(abs(v-5) < 1e-9 for profile in result["profiles"].values() for v in profile))
        h.co._statistics_provider = lambda *args: None

    async def test_deye_total_profile_does_not_require_branch_history(self):
        h = ct_harness()
        async def provider(*args):
            return {SOURCES["load_power"]: fixtures.ProfilesAndCache().rows(h.now, 3000)}
        h.co._statistics_provider = provider
        self.assertTrue((await h.co._load_profile(h.now))["profiles"])

    async def test_new_topology_invalidates_old_plan_and_never_auto_resumes(self):
        h = ct_harness()
        h.co._memory["mode"] = "active"
        h.co._memory["plan"] = {"status": "old"}
        h.co._memory["target_cache"] = {"night": {"soc_percent": 75}}
        await h.tick()
        self.assertEqual(h.co.mode, "shadow")
        self.assertEqual(h.co._memory["target_cache"], {})
        self.assertEqual(h.calls, [])

    async def test_plan_receives_one_shared_ten_kw_converter_limit(self):
        h = ct_harness()
        seen = []
        def planner(data):
            seen.append(data["config"])
            return {"status": "invalid", "targets": {}}
        h.co._planner = planner
        await h.co._make_plan(h.now, h.co._read_inputs(h.now))
        self.assertEqual(seen[0]["inverter_max_kw"], 10)
        self.assertLessEqual(seen[0]["discharge_max_kw"], 10)

    async def test_topology_flow_requires_observation(self):
        flow = boundary.Installation().flow()["DeyeEMSOptionsFlow"]()
        flow.config_entry = type("Entry", (), {"runtime_data": type("Runtime", (), {
                                                   "mode": "active", "reserve_write_choices": lambda self: ()})(),
                                               "options": {}, "data": {}})()
        result = await flow.async_step_topology({"topology": "load_with_external_ct"})
        self.assertEqual(result["reason"], "stop_before_mapping")
        result = await flow.async_step_parameters({"combined_output_limit_kw": 9})
        self.assertEqual(result["data"]["combined_output_limit_kw"], 9)
        h = ct_harness()
        h.active()
        with self.assertRaises(ValueError):
            await h.co.async_set_option("combined_output_limit_kw", 9)


    async def test_number_settings_stage_values_without_hot_applying_safety_limits(self):
        h = ct_harness()
        h.active()
        old_limit = h.co.options["combined_output_limit_kw"]
        await h.co.async_set_option("combined_output_limit_kw", 9, from_number_entity=True)
        self.assertEqual(h.co.entry.options["combined_output_limit_kw"], 9)
        self.assertEqual(h.co.options["combined_output_limit_kw"], old_limit)
        await h.co.async_set_option("grid_import_limit_kw", 8, from_number_entity=True)
        self.assertEqual(h.co.entry.options["combined_output_limit_kw"], 9)
        self.assertEqual(h.co.entry.options["grid_import_limit_kw"], 8)
        with self.assertRaises(ValueError):
            await h.co.async_set_option("combined_output_limit_kw", -1, from_number_entity=True)
        self.assertEqual(h.co.entry.options["combined_output_limit_kw"], 9)
        self.assertEqual(h.co.mode, "active")
        self.assertFalse(h.calls)
