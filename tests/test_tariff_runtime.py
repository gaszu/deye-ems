"""Real operator calendars drive planning, TOU and safety without live I/O."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
import unittest
from unittest.mock import patch

from test_runtime import Harness, runtime, TZ
from test_planner import fixture

PLAN = runtime.plan_energy
GLOBALS = PLAN.__globals__
calendar_profiles = runtime.describe_calendar.__globals__["calendar_profiles"]


def options(profile="enea_g12w_2026", basis="local"):
    return {"tariff_profile": profile, "tariff_clock_basis": basis,
            "tariff_contract_confirmed": True}


def request(now="2026-11-10T01:00:00+01:00", profile="enea_g12w_2026", **kwargs):
    value = fixture(now=now, **kwargs)
    value["config"].update(options(profile))
    return value


class PerDeadlineAcceptance(unittest.TestCase):
    def test_full_grid_target_survives_acceptance_but_not_a_lower_ceiling(self):
        for profile in ("legacy_g13", "tauron_g13_2026"):
            h = Harness(options={**options(profile), "grid_max_soc_percent": 100})
            key = h.co._target_key(h.now)
            record = {"deadline": datetime.fromtimestamp(h.co._deadlines(h.now)[key], TZ).isoformat(),
                      "soc_percent": 100, "source": "own_deterministic_planner", "unreachable": False,
                      "emergency": False, "grid_charge_allowed": True}
            plan = {"status": "ok", "quality": "valid", "source": "own_deterministic_planner",
                    "generated_at": h.now.isoformat(), "season": "winter", "targets": {key: record}}
            with patch.object(h.co, "_pv_metadata_matches", return_value=True), patch.object(
                    h.co, "_tariff_metadata_matches", return_value=True):
                h.co._accept_targets(plan, h.now)
                h.co._memory["plan"] = plan
                self.assertEqual(h.co._target(h.now), (100, False, "own_plan"))
                h.co._options["grid_max_soc_percent"] = 91
                self.assertIsNone(h.co._live_record(plan, key, h.now))
                self.assertLessEqual(h.co._target(h.now)[0], 91)

    def test_weak_pv_can_request_full_charge_but_grid_ceiling_still_wins(self):
        for profile in ("legacy_g13", "tauron_g13_2026"):
            data = request(profile=profile, load=.3, pv=0, soc=95)
            for limit in (100, 85):
                with self.subTest(profile=profile, limit=limit):
                    data["config"].update(winter_weather_soc_percent=100, grid_max_soc_percent=limit)
                    plan = PLAN(data)
                    self.assertEqual(plan["quality"], "valid")
                    self.assertEqual(next(iter(plan["targets"].values()))["soc_percent"], limit)
                    self.assertEqual(runtime.seasonal_fallback(1, limit, 100, 37), limit)
            data["config"]["winter_weather_soc_percent"] = 101
            self.assertEqual(PLAN(data)["quality"], "invalid")

    def test_ceiling_is_not_a_forced_target_in_either_planner(self):
        for profile in ("legacy_g13", "tauron_g13_2026"):
            data = request(profile=profile, load=2.1, soc=96)
            data["config"]["capacity_kwh"] = 12
            for limit in (95, 96, 99, 100):
                data["config"]["grid_max_soc_percent"] = limit
                plan = PLAN(data)
                self.assertEqual(plan["quality"], "valid")
                self.assertEqual(next(iter(plan["targets"].values()))["soc_percent"], limit)
            data["config"]["grid_max_soc_percent"] = 101
            self.assertEqual(PLAN(data)["quality"], "invalid")
            data = request(profile=profile, load=.2, pv=1)
            data["config"]["grid_max_soc_percent"] = 100
            self.assertLess(next(iter(PLAN(data)["targets"].values()))["soc_percent"], 100)

    def test_dynamic_slot_target_and_system_maximum_stop_with_distinct_reasons(self):
        h = Harness(when=datetime(2026, 12, 22, 0, 3, tzinfo=TZ),
                    options={**options("tauron_g13_2026"), "grid_max_soc_percent": 95})
        grid = h.co._grid_input(h.co._read_inputs(h.now), h.now, 75, False)
        self.assertEqual(grid["grid_max_soc_percent"], 75)
        self.assertEqual(grid["configured_grid_max_soc_percent"], 95)
        for soc, reason in ((75, "target_reached"), (85, "target_reached"), (95, "maximum_soc_reached")):
            result = runtime.calculate_grid_charge({**grid, "soc": soc})
            self.assertEqual((result["next_a"], result["reason"]), (0, reason))
        self.assertEqual(h.calls, [])

    def test_flat_tariff_uses_plan_stop_and_plan_tou_target(self):
        h = Harness(when=datetime(2026, 12, 28, 17, 20, tzinfo=TZ),
                    options={**options("tauron_g11_2026"), "grid_max_soc_percent": 100})
        g = h.co._grid_input(h.co._read_inputs(h.now), h.now, 86, False)
        self.assertEqual(h.co._charge_slot_soc(86), 86)
        self.assertEqual(g["grid_max_soc_percent"], 86)
        self.assertEqual(g["configured_grid_max_soc_percent"], 100)
        self.assertTrue(g["stop_at_plan_target"])
        for soc in (86, 87, 100):
            out = runtime.calculate_grid_charge({**g, "soc": soc, "current_a": 108,
                "grid_charge_active": True, "current_policy": {**g["current_policy"], "stopped": True}})
            self.assertEqual((out["next_a"], out["write"], out["safety"]), (0, True, True))
            self.assertEqual(out["reason"], "maximum_soc_reached" if soc == 100 else "target_reached")

        # A late lower SoC report must not restart a charge while its zero
        # command is still settling; the existing 5 p.p. latch remains active.
        lower = runtime.calculate_grid_charge({**g, "soc": 85, "current_a": 108,
            "grid_charge_active": True, "current_policy": {**g["current_policy"], "stopped": True}})
        self.assertEqual((lower["next_a"], lower["write"], lower["reason"]), (0, True, "target_hysteresis"))

    def test_unreachable_evening_does_not_block_reachable_morning(self):
        h = Harness(options=options("tauron_g13_2026"))
        now = h.now
        deadlines = {"morning": now.timestamp()+3600, "evening": now.timestamp()+7200}
        targets = {key: {"deadline": datetime.fromtimestamp(deadline, TZ).isoformat(),
                         "soc_percent": 51 if key == "morning" else 85,
                         "source": "own_deterministic_planner",
                         "unreachable": key == "evening"}
                   for key, deadline in deadlines.items()}
        plan = {"status": "unreachable", "quality": "valid", "source": "own_deterministic_planner",
                "generated_at": now.isoformat(), "season": "winter", "targets": targets}
        with patch.object(h.co, "_deadlines", return_value=deadlines), \
             patch.object(h.co, "_pv_metadata_matches", return_value=True), \
             patch.object(h.co, "_tariff_metadata_matches", return_value=True):
            h.co._accept_targets(plan, now)
        self.assertEqual(h.co._memory["target_cache"]["morning"]["soc_percent"], 51)
        self.assertNotIn("evening", h.co._memory["target_cache"])


class FlatTariffRuntime(unittest.IsolatedAsyncioTestCase):
    @staticmethod
    def slots(soc, mode="charge"):
        return [dict(time=time, mode=mode, soc=soc)
                for time in ("00:00","04:00","07:00","13:00","16:00","21:00")]

    async def test_g11_at_86_percent_stops_108_a_and_corrects_all_tou_slots(self):
        h = Harness(when=datetime(2026, 12, 28, 17, 20, tzinfo=TZ),
                    options={**options("tauron_g11_2026"), "grid_max_soc_percent": 100,
                             "min_soc_percent": 10, "capacity_kwh": 52, "g11_schedule": self.slots(86)})
        for row in h.co._tou_program(h.now)["rows"]:
            h.set(f"tou_time_{row['slot']}", row["time"])
            h.set(f"tou_gc_{row['slot']}", "on")
            h.set(f"tou_soc_{row['slot']}", 100, "%")
        h.set("grid_current_number", 108, "A")
        h.set("soc", 86, "%")
        h.set("battery_power", -5500, "W")
        h.set("grid_power", 6433, "W")
        h.set("load_power", 520, "W")
        for i in range(1, 4):
            h.set(f"grid_l{i}_power", 6433/3, "W")
            h.set(f"load_l{i}_power", 520/3, "W")
        h.active()
        for _ in range(8):
            await h.tick();h.advance(65)
            if h.co._g11_schedule_status(h.now)["confirmed"]:break
        self.assertTrue(h.co._g11_schedule_status(h.now)["confirmed"])
        self.assertTrue(h.current_calls() and all(v==0 for v in h.current_calls()))
        self.assertEqual(h.co.data["control"]["target_soc"],86)
        self.assertEqual([float(h.co._state(f"tou_soc_{i}").state) for i in range(1,7)],[86]*6)
        self.assertTrue(all(h.co._state(f"tou_gc_{i}").state=="on" for i in range(1,7)))
        h.set("soc",85,"%");h.set("battery_power",0,"W");h.set("grid_power",520,"W")
        for i in range(1,4): h.set(f"grid_l{i}_power",520/3,"W")
        await h.tick()
        self.assertTrue(all(v==0 for v in h.current_calls()))
        # A stale planner value is never authority for changing the saved slots.
        h.co._memory["target_cache"]={"fake":{"soc_percent":80}}
        h.advance(60);await h.tick()
        self.assertEqual([float(h.co._state(f"tou_soc_{i}").state) for i in range(1,7)],[86]*6)

    async def test_g11_target_readback_precedes_any_positive_increase(self):
        for confirmed in (True,False):
            with self.subTest(confirmed=confirmed):
                h = Harness(when=datetime(2026,12,28,17,20,tzinfo=TZ),
                            options={**options("tauron_g11_2026"),"grid_max_soc_percent":100,
                                     "min_soc_percent":10,"capacity_kwh":52,"g11_schedule":self.slots(86)})
                for row in h.co._tou_program(h.now)["rows"]:
                    h.set(f"tou_time_{row['slot']}",row["time"])
                    h.set(f"tou_gc_{row['slot']}","on");h.set(f"tou_soc_{row['slot']}",100,"%")
                h.set("soc",50,"%");h.set("grid_current_number",0,"A")
                slot=h.co._tou_program(h.now)["active_slot"]
                active_entity=h.co._sources[f"tou_soc_{slot}"]
                current_entity=h.co._sources["grid_current_number"]
                if not confirmed:
                    async def delayed(domain,action,data,**kw):
                        if data["entity_id"]==active_entity:
                            h.calls.append((domain,action,deepcopy(data)));return
                        await h.call(domain,action,data,**kw)
                    h.hass.services.async_call=delayed
                await h.co.async_set_mode("active")
                for _ in range(8):
                    h.advance(120);await h.tick()
                    if any(v>0 for v in h.current_calls()):break
                writes=[(d["entity_id"],d.get("value")) for _,_,d in h.calls]
                self.assertIn((active_entity,86),writes)
                if confirmed:
                    self.assertTrue(any(v>0 for v in h.current_calls()),writes)
                    self.assertLess(writes.index((active_entity,86)),next(i for i,row in enumerate(writes) if row[0]==current_entity and row[1]>0))
                else:self.assertFalse(any(v>0 for v in h.current_calls()),writes)

    async def test_g11_normal_summer_discharge_uses_reserve_not_maximum(self):
        h=Harness(when=datetime(2026,7,10,12,tzinfo=TZ),
                  options={**options("tauron_g11_2026"),"grid_max_soc_percent":100,"min_soc_percent":10,
                           "g11_schedule":self.slots(10,"discharge")})
        for row in h.co._tou_program(h.now)["rows"]:
            h.set(f"tou_time_{row['slot']}",row["time"])
            h.set(f"tou_gc_{row['slot']}","on");h.set(f"tou_soc_{row['slot']}",100,"%")
        h.set("soc",60,"%");h.active()
        for _ in range(8):
            await h.tick();h.advance(65)
            if h.co._g11_schedule_status(h.now)["confirmed"]:break
        self.assertEqual([float(h.co._state(f"tou_soc_{i}").state) for i in range(1,7)],[10]*6)
        self.assertFalse(any(v>0 for v in h.current_calls()))

    def test_g11_requires_exact_active_slot_target(self):
        h = Harness(when=datetime(2026, 12, 28, 17, 20, tzinfo=TZ),
                    options={**options("tauron_g11_2026"), "grid_max_soc_percent":100})
        for row in h.co._tou_program(h.now)["rows"]:
            h.set(f"tou_time_{row['slot']}",row["time"])
            h.set(f"tou_gc_{row['slot']}","on")
        slot=h.co._tou_program(h.now)["active_slot"]
        with patch.object(h.co,"_target",return_value=(86,False,"own_plan")):
            h.set(f"tou_soc_{slot}",87,"%")
            self.assertFalse(h.co._tariff_gc_slot_ready(h.now,slot))
            h.set(f"tou_soc_{slot}",86,"%")
            self.assertTrue(h.co._tariff_gc_slot_ready(h.now,slot))

    def test_flat_policy_not_applied_to_weekend_multizone_or_legacy(self):
        for profile in ("tauron_g12w_2026", "tauron_g13_2026", "legacy_g13"):
            with self.subTest(profile=profile):
                h = Harness(when=datetime(2026, 12, 27, 17, tzinfo=TZ),
                            options={**options(profile), "grid_max_soc_percent": 100})
                grid = h.co._grid_input(h.co._read_inputs(h.now), h.now, 86, False)
                self.assertFalse(grid["stop_at_plan_target"])
                self.assertEqual(grid["grid_max_soc_percent"], h.co._charge_slot_soc(86))


class OperatorPlanner(unittest.TestCase):
    def _father_like_forecast(self, hours, soc=45):
        value = request(now="2026-12-27T18:28:00+01:00", profile="tauron_g13_2026", soc=soc, load=2)
        value["config"].update(capacity_kwh=17, minimum_soc_percent=5, minimum_soc_lower_bound=5,
                               grid_max_soc_percent=95, winter_weather_soc_percent=95)
        base = datetime.fromisoformat(value["forecast"][0]["timestamp"])
        for i in range(48, hours*2):
            stamp = base + timedelta(minutes=30*i)
            value["forecast"].append(dict(timestamp=stamp.isoformat(), pv_p10_kw=0, pv_p50_kw=0, load_kw=2))
        return value

    def test_extended_forecast_covers_next_afternoon_and_does_not_count_partial_tail_as_failed_goal(self):
        short = PLAN(self._father_like_forecast(24))
        self.assertEqual(short["quality"], "valid")
        self.assertEqual(short["status"], "ok")
        self.assertEqual(short["forecast_coverage"]["complete_targets"], 1)
        self.assertGreater(short["forecast_coverage"]["p10_tail_protected_import_kwh"], 0)
        self.assertEqual(short["forecast_coverage"]["p10_protected_import_kwh"], 0)
        extended = PLAN(self._father_like_forecast(48))
        self.assertEqual(extended["quality"], "valid")
        self.assertEqual(extended["forecast_coverage"]["complete_targets"], 3)
        peak = next(t for t in extended["targets"].values() if t["deadline"] == "2026-12-28T16:00:00+01:00")
        self.assertEqual(peak["soc_percent"], 95)
        self.assertFalse(peak["unreachable"])
        self.assertEqual(extended["forecast_coverage"]["forecast_until"], "2026-12-29T18:00:00+01:00")
        self.assertTrue(all(r["grid_charge_kw"] == 0 for r in extended["rows"] if r["protected"]))
        self.assertTrue(all("soc_p10_percent" in r for r in extended["rows"]))

    def test_missing_optional_forecast_truncates_without_guessing_and_current_deficit_stays_visible(self):
        value = self._father_like_forecast(48, soc=5)
        value["forecast"][52]["pv_p50_kw"] = None
        result = PLAN(value)
        self.assertEqual(result["quality"], "valid")
        self.assertEqual(result["forecast_coverage"]["forecast_until"], "2026-12-28T20:00:00+01:00")
        self.assertGreater(result["forecast_coverage"]["p10_protected_import_kwh"], 0)
        self.assertEqual(result["status"], "unreachable")
        self.assertEqual(len(result["targets"]), 1)
        value["forecast"][4]["pv_p50_kw"] = None
        self.assertEqual(PLAN(value)["quality"], "invalid")

    def test_enea_weekday_midday_is_protected_and_never_grid_charges(self):
        result = PLAN(request(soc=45, load=1))
        self.assertEqual(result["quality"], "valid")
        midday = [r for r in result["rows"] if datetime.fromisoformat(r["timestamp"]).date().isoformat() == "2026-11-10"
                  and datetime.fromisoformat(r["timestamp"]).hour == 13]
        self.assertTrue(midday)
        self.assertTrue(all(r["protected"] and r["grid_charge_kw"] == 0 for r in midday))
        self.assertTrue(all(k.startswith("tariff_") for k in result["targets"]))
        self.assertEqual(next(iter(result["targets"].values()))["deadline"], "2026-11-10T06:00:00+01:00")

    def test_g11_has_weather_checkpoint_without_inventing_operator_boundary(self):
        result = PLAN(request(profile="pge_g11_2026"))
        self.assertEqual(result["quality"], "valid")
        target = next(iter(result["targets"].values()))
        self.assertTrue(target["virtual_checkpoint"])
        self.assertEqual(datetime.fromisoformat(target["deadline"]).hour, 7)
        self.assertTrue(all(not r["protected"] for r in result["rows"]))
        self.assertTrue(all(r["zone"] == "flat" for r in result["tariff_slot_targets"]))

    def test_weekend_is_contiguous_not_a_fake_midnight_deadline(self):
        now = datetime(2026, 11, 14, 12, tzinfo=TZ)
        context = GLOBALS["tariff_context"](now, options())
        self.assertEqual(datetime.fromisoformat(context["charge_window"]["end"]).astimezone(TZ).isoformat(),
                         "2026-11-16T06:00:00+01:00")
        result = PLAN(request(now=now.isoformat()))
        self.assertEqual(result["quality"], "valid")
        self.assertTrue(next(iter(result["targets"].values()))["virtual_checkpoint"])

    def test_fractional_first_row_has_real_remaining_duration_and_start_soc(self):
        result = PLAN(request(now="2026-11-10T01:29:00+01:00"))
        self.assertEqual(result["quality"], "valid")
        self.assertAlmostEqual(result["rows"][0]["duration_h"], 1/60)
        self.assertEqual(result["rows"][0]["soc_start_percent"], 75)
        current = next(r for r in result["tariff_slot_targets"] if r["projection_from"] == "2026-11-10T01:29:00+01:00")
        self.assertEqual(current["projected_soc_start_percent"], 75)
        self.assertIsNotNone(current["projected_soc_end_percent"])

    def test_past_protected_and_fallback_slot_semantics_are_not_fake_zeroes(self):
        value = request(now="2026-11-10T14:05:00+01:00")
        result = PLAN(value)
        past = [r for r in result["tariff_slot_targets"] if r["quality"] == "past"]
        self.assertTrue(past)
        self.assertTrue(all(r["projected_soc_start_percent"] is None and r["projected_soc_end_percent"] is None for r in past))
        protected = [r for r in result["tariff_slot_targets"] if not r["grid_charge_allowed"]]
        self.assertTrue(all(r["charge_target_soc_percent"] is None and r["reserve_soc_percent"] == 40 for r in protected))
        value["forecast"] = []
        fallback = PLAN(value)
        self.assertEqual(fallback["quality"], "invalid")
        self.assertTrue(any(r["quality"] == "fallback" for r in fallback["tariff_slot_targets"]))
        self.assertTrue(all(r["projected_soc_start_percent"] is None and r["projected_soc_end_percent"] is None
                            for r in fallback["tariff_slot_targets"]))

    def test_unconfirmed_expired_blocked_and_unknown_never_become_legacy(self):
        for profile, when, ack in (("enea_g12w_2026", "2026-11-10T01:00:00+01:00", False),
                                  ("enea_g12w_2026", "2027-01-10T01:00:00+01:00", True),
                                  ("pge_g12e_2026", "2026-11-10T01:00:00+01:00", True),
                                  ("not_a_profile", "2026-11-10T01:00:00+01:00", True)):
            with self.subTest(profile=profile, when=when):
                value = request(now=when, profile=profile)
                value["config"]["tariff_contract_confirmed"] = ack
                result = PLAN(value)
                self.assertEqual(result["quality"], "invalid")
                self.assertEqual(result["targets"], {})
                self.assertEqual(result["rows"], [])

    def test_every_supported_profile_has_exact_six_slot_eligibility(self):
        now = datetime(2026, 11, 10, 12, tzinfo=TZ)
        for metadata in calendar_profiles():
            if metadata["profile_id"] == "legacy_g13" or not metadata["supported"]:
                continue
            profile = metadata["profile_id"]
            with self.subTest(profile=profile):
                program = GLOBALS["physical_tariff_tou"](now, options(profile))
                self.assertTrue(program["valid"], program)
                self.assertEqual(len(program["rows"]), 6)
                clocks = [r["minute"] for r in program["rows"]]
                self.assertEqual(clocks, sorted(set(clocks)))
                day = runtime.describe_calendar(now, profile)["today"]
                for minute in range(1440):
                    instant = now.replace(hour=minute//60, minute=minute%60, second=0).timestamp()
                    logical = next(r for r in day if datetime.fromisoformat(r["start"]).timestamp() <= instant < datetime.fromisoformat(r["end"]).timestamp())
                    physical = next((r for r in reversed(program["rows"]) if r["minute"] <= minute), program["rows"][-1])
                    self.assertEqual(physical["grid_charge_allowed"], logical["grid_charge_allowed"])
                    self.assertEqual(physical["zone"], logical["zone"])

    def test_six_cyclic_changes_are_not_seven_hardware_slots(self):
        now = datetime(2026, 1, 12, 12, tzinfo=TZ)
        program = GLOBALS["physical_tariff_tou"](now, options("enea_g13active_2026"))
        self.assertTrue(program["valid"])
        self.assertEqual(len(runtime.describe_calendar(now, "enea_g13active_2026")["today"]), 7)
        self.assertEqual([r["time"] for r in program["rows"]],
                         ["06:00:00", "07:00:00", "10:00:00", "15:00:00", "20:00:00", "23:00:00"])

    def test_more_than_six_cyclic_changes_are_rejected_not_truncated(self):
        now = datetime(2026, 11, 10, 12, tzinfo=TZ)
        rows = [dict(start=now.replace(hour=i*3, minute=0).isoformat(),
                     zone=str(i%2), tier=i%2, grid_charge_allowed=i%2 == 0) for i in range(8)]
        with patch.dict(GLOBALS, describe_calendar=lambda *a: {"today": rows}):
            result = GLOBALS["physical_tariff_tou"](now, options())
        self.assertFalse(result["valid"])
        self.assertEqual(result["issue"], "tariff_exceeds_six_tou_slots")
        self.assertEqual(result["rows"], [])

    def test_fixed_cet_program_displays_shifted_summer_clocks(self):
        now = datetime(2026, 7, 10, 12, tzinfo=TZ)
        program = GLOBALS["physical_tariff_tou"](now, options("pge_g12_2026", "fixed_cet"))
        self.assertTrue(program["valid"])
        clocks = {r["time"] for r in program["rows"]}
        self.assertTrue({"07:00:00", "16:00:00", "18:00:00", "23:00:00"} <= clocks)

    def test_summer_grid_stays_emergency_only_for_an_operator_profile(self):
        result = PLAN(request(now="2026-07-10T01:00:00+02:00", profile="pge_g11_2026", soc=95, load=.2, pv=3))
        self.assertEqual(result["quality"], "valid")
        self.assertTrue(all(not t["emergency"] and t["soc_percent"] == 40 for t in result["targets"].values()))
        self.assertEqual(result["p10"]["grid_charge_kwh"], 0)
        self.assertGreater(result["p10"]["export_kwh"], 0)

    def test_optional_soc_age_anchor_is_not_lost_on_real_tariff_path(self):
        value = request()
        value["soc_updated_at"] = "2026-11-09T20:00:00+01:00"
        self.assertEqual(PLAN(value)["reason"], "stale_soc_without_bms_communication")
        value["voltage_updated_at"] = value["now"]
        self.assertEqual(PLAN(value)["quality"], "valid")

    def test_missing_current_soc_is_not_replaced_by_an_old_projection(self):
        value = request()
        plan = PLAN(value)
        now = datetime.fromisoformat(value["now"]) + timedelta(minutes=5)
        rows = GLOBALS["tariff_slot_targets"](now, value["config"], plan, None, 40)
        current = next(r for r in rows if datetime.fromisoformat(r["start"]).timestamp() <= now.timestamp()
                       < datetime.fromisoformat(r["end"]).timestamp())
        self.assertIsNone(current["projected_soc_start_percent"])
        self.assertIsNone(current["projected_soc_end_percent"])
        self.assertIsNone(current["projection_from"])


class OperatorRuntime(unittest.IsolatedAsyncioTestCase):
    async def test_top_balance_repairs_either_work_mode_and_resumes_same_session(self):
        modes = ["Zero Export To Load", "Zero Export To CT"]
        for topology, mode in zip(("load_only", "load_with_external_ct"), modes):
            with self.subTest(topology=topology):
                h = Harness(options={**options("tauron_g13_2026"), "topology": topology})
                h.set("work_mode", mode, attributes={"options": modes})
                h.set("ct_grid_power", 1800, "W")
                for row in h.co._tou_program(h.now)["rows"]:
                    h.set(f"tou_time_{row['slot']}", row["time"])
                    h.set(f"tou_gc_{row['slot']}", "on" if row["grid_charge_allowed"] else "off")
                h.set("tou_soc_6", 50, "%", attributes={"max": 100})
                await h.tick()
                h.active()
                await h.co.async_set_top_balance(True, 100, 56, 2)
                for _ in range(6):
                    h.advance(10)
                    await h.tick()
                    if h.current_calls() and h.current_calls()[-1] > 0:
                        break
                self.assertGreater(h.current_calls()[-1], 0)
                h.set("battery_power", -2200, "W")
                h.advance(10)
                await h.tick()
                self.assertIn("charge_confirmed_at", h.co._memory["top_balance"])
                h.set("work_mode", modes[1-modes.index(mode)], attributes={"options": modes})
                h.set("battery_power", 0, "W")
                first = len(h.calls)
                await h.tick()
                writes = h.calls[first:]
                zero = next(i for i, (_, action, data) in enumerate(writes)
                            if action == "set_value" and data.get("value") == 0)
                change = next(i for i, (_, action, _) in enumerate(writes) if action == "select_option")
                self.assertLess(zero, change)
                self.assertEqual(h.co._state("work_mode").state, mode)
                session = h.co._memory["top_balance"]
                self.assertTrue(session["enabled"])
                self.assertTrue(any(record["top_balance"].get("settings_hold") for record in h.store.history))
                self.assertEqual(session["target"], 100)
                self.assertNotIn("charge_confirmed_at", session)
                self.assertFalse(h.co.data["top_balance_completed"])
                for _ in range(10):
                    h.advance(10)
                    await h.tick()
                    if h.current_calls()[-1] > 0:
                        break
                self.assertGreater(h.current_calls()[-1], 0)
                self.assertNotIn("settings_hold", h.co._memory["top_balance"])
                self.assertTrue(h.co._memory["top_balance"]["enabled"])

    async def test_top_balance_keeps_inactive_grid_charge_synced_with_tariff(self):
        h = Harness(when=datetime(2026, 11, 10, 17, tzinfo=TZ), options=options("tauron_g13_2026"))
        program = h.co._tou_program(h.now)
        for row in program["rows"]:
            h.set(f"tou_time_{row['slot']}", row["time"])
            h.set(f"tou_gc_{row['slot']}", "on" if row["grid_charge_allowed"] else "off")
        h.set("tou_soc_5", 40, "%", attributes={"max": 100})
        h.active()
        h.set("grid_current_number", 40, "A")
        await h.co.async_set_top_balance(True, 100, 56, 2)
        h.set("tou_gc_1", "off")
        h.set("tou_gc_3", "on")
        h.advance(10)
        await h.tick()
        self.assertEqual(h.co._state("tou_gc_1").state, "on")
        self.assertEqual(h.co._state("tou_gc_3").state, "off")
        self.assertTrue(h.co._memory["top_balance"]["enabled"])
        self.assertEqual(h.co._memory["top_balance"]["slot"], 5)
        for slot in (1, 3):
            self.assertEqual(h.store.saved["hardware_reconciliation"][f"tou_gc_{slot}"]["status"], "confirmed")

    async def test_top_balance_repairs_a_mismatched_tou_clock_at_zero(self):
        h = Harness(when=datetime(2026, 11, 10, 17, tzinfo=TZ), options=options("tauron_g13_2026"))
        for row in h.co._tou_program(h.now)["rows"]:
            h.set(f"tou_time_{row['slot']}", row["time"])
            h.set(f"tou_gc_{row['slot']}", "on" if row["grid_charge_allowed"] else "off")
        h.set("tou_soc_5", 40, "%", attributes={"max": 100})
        h.active()
        await h.co.async_set_top_balance(True, 100, 56, 2)
        h.set("tou_time_2", "04:05:00")
        await h.tick()
        self.assertEqual(h.current_calls(), [0])
        self.assertEqual(h.co._state("tou_time_2").state, "04:00:00")
        self.assertTrue(h.co._memory["top_balance"]["enabled"])

    async def test_g12_afternoon_uses_available_cap_after_a_safe_start(self):
        h = Harness(when=datetime(2026, 11, 10, 13, tzinfo=TZ), options=options("tauron_g12_2026"))
        for row in h.co._tou_program(h.now)["rows"]:
            h.set(f"tou_time_{row['slot']}", row["time"])
            h.set(f"tou_gc_{row['slot']}", "on" if row["grid_charge_allowed"] else "off")
        h.active()
        self.assertFalse(h.co._fast_target_charge(h.now))
        await h.tick()
        self.assertEqual(h.current_calls(), [10])
        h.set("battery_power", -500, "W")
        h.advance(119)
        await h.tick()
        self.assertEqual(h.current_calls(), [10])
        h.advance(1)
        await h.tick()
        self.assertEqual(h.current_calls(), [10, 105])
        h.set("soc", h.co._target(h.now)[0], "%")
        await h.tick()
        self.assertEqual(h.current_calls()[-1], 0)

    async def test_priority_windows_charge_at_safe_cap_then_hold_at_zero(self):
        for hour, end in ((13, datetime(2026, 11, 10, 16, tzinfo=TZ)),
                          (21, datetime(2026, 11, 11, 7, tzinfo=TZ))):
            with self.subTest(hour=hour):
                h = Harness(when=datetime(2026, 11, 10, hour, tzinfo=TZ), options=options("tauron_g13_2026"))
                for row in h.co._tou_program(h.now)["rows"]:
                    h.set(f"tou_time_{row['slot']}", row["time"])
                    h.set(f"tou_gc_{row['slot']}", "on" if row["grid_charge_allowed"] else "off")
                h.active()
                slot = h.co._window(h.now)[4]
                gc = f"tou_gc_{slot}"
                await h.tick()
                initial = h.current_calls()[-1]
                expected_soc = h.co._target(h.now)[0]
                self.assertEqual(float(h.co._state(f"tou_soc_{slot}").state), expected_soc)
                self.assertLess(expected_soc, h.co.options["grid_max_soc_percent"])
                reserve_write = next(i for i, (_, _, d) in enumerate(h.calls)
                                     if d["entity_id"] == h.co._sources[f"tou_soc_{slot}"])
                current_write = next(i for i, (_, _, d) in enumerate(h.calls)
                                     if d["entity_id"] == h.co._sources["grid_current_number"])
                self.assertLess(reserve_write, current_write)
                self.assertGreater(initial, 10)
                h.advance(10)
                await h.tick()
                self.assertEqual(h.co._state(gc).state, "on")
                target = h.co._target(h.now)[0]
                h.set("soc", target, "%")
                h.advance(10)
                await h.tick()
                self.assertEqual(h.current_calls()[-1], 0)
                self.assertEqual(h.co._state(gc).state, "on")
                h.set("soc", target - 4, "%")
                h.advance(120)
                await h.tick()
                self.assertEqual(h.current_calls(), [initial, 0])
                self.assertEqual(h.co._state(gc).state, "on")
                h.set("load_power", "unavailable", "W")
                h.advance(10)
                await h.tick()
                self.assertEqual(h.co._state(gc).state, "on")
                h.set("load_power", 1800, "W")
                h.set("soc", target - 5, "%")
                h.advance(10)
                await h.tick()
                self.assertGreater(h.current_calls()[-1], 10)
                self.assertEqual([action for _, action, data in h.calls
                                  if data["entity_id"] == h.co._sources[gc]], [])
                h.advance(int((end - h.now).total_seconds()))
                await h.tick()
                self.assertEqual(h.current_calls()[-1], 0)
                self.assertEqual([h.co._state(f"tou_gc_{i}").state for i in range(1, 7)],
                                 ["on" if h.co._slot_charge_eligible(h.now, i) else "off" for i in range(1, 7)])


    async def test_g13_cheap_slots_get_their_own_peak_goal(self):
        h = Harness(when=datetime(2026, 11, 10, 4, 30, tzinfo=TZ), options=options("tauron_g13_2026"))
        program = h.co._tou_program(h.now)
        targets = {key: (62 if datetime.fromtimestamp(at, TZ).hour == 7 else 73)
                   for key, at in h.co._deadlines(h.now).items()}
        active_key = h.co._target_key(h.now)
        h.set("soc", 87, "%")
        for row in program["rows"]:
            h.set(f"tou_time_{row['slot']}", row["time"])
            h.set(f"tou_gc_{row['slot']}", "on" if row["grid_charge_allowed"] else "off")
        h.active()
        with patch.object(h.co, "_tariff_target", side_effect=lambda now, key=None:
                          (targets[key or active_key], False, "own_plan")):
            await h.tick()
        by_clock = {row["time"]: float(h.co._state(f"tou_soc_{row['slot']}").state)
                    for row in program["rows"]}
        self.assertEqual(by_clock["04:00:00"], 62)
        self.assertEqual(by_clock["13:00:00"], 73)
        self.assertEqual(by_clock["21:00:00"], 62)
        self.assertEqual(by_clock["07:00:00"], h.co._effective_min_soc())
        self.assertFalse(any(h.current_calls()))

    async def test_tauron_g12_and_g12w_stage_distinct_reserves_for_06_and_15(self):
        for profile in ("tauron_g12_2026", "tauron_g12w_2026"):
            with self.subTest(profile=profile):
                h = Harness(when=datetime(2026, 11, 10, 4, 30, tzinfo=TZ), options=options(profile))
                program = h.co._tou_program(h.now)
                targets = {key: (62 if datetime.fromtimestamp(at, TZ).hour == 6 else 73)
                           for key, at in h.co._deadlines(h.now).items()}
                active_key = h.co._target_key(h.now)
                h.set("soc", 87, "%")
                for row in program["rows"]:
                    h.set(f"tou_time_{row['slot']}", row["time"])
                    h.set(f"tou_gc_{row['slot']}", "on" if row["grid_charge_allowed"] else "off")
                h.active()
                with patch.object(h.co, "_tariff_target", side_effect=lambda now, key=None:
                                  (targets[key or active_key], False, "own_plan")):
                    await h.tick()
                by_clock = {row["time"]: float(h.co._state(f"tou_soc_{row['slot']}").state)
                            for row in program["rows"]}
                self.assertEqual(by_clock["04:00:00"], 62)
                self.assertEqual(by_clock["13:00:00"], 73)
                self.assertEqual(by_clock["22:00:00"], 62)
                self.assertEqual(by_clock["15:00:00"], h.co._effective_min_soc())
                self.assertFalse(any(h.current_calls()))

    async def test_g12w_sunday_night_uses_monday_peak_and_confirmed_slot_readback(self):
        h = Harness(when=datetime(2026, 11, 15, 23, tzinfo=TZ), options=options("tauron_g12w_2026"))
        program = h.co._tou_program(h.now)
        slot = program["active_slot"]
        self.assertTrue(all(row["grid_charge_allowed"] for row in program["rows"]))
        self.assertEqual(datetime.fromtimestamp(h.co._deadlines(h.now)[h.co._target_key(h.now)], TZ),
                         datetime(2026, 11, 16, 6, tzinfo=TZ))
        for row in program["rows"]:
            h.set(f"tou_time_{row['slot']}", row["time"])
            h.set(f"tou_gc_{row['slot']}", "on")
        h.active()
        with patch.object(h.co, "_tariff_target", return_value=(67, False, "own_plan")):
            h.set(f"tou_soc_{slot}", 66, "%")
            self.assertFalse(h.co._tariff_gc_slot_ready(h.now, slot))
            await h.tick()
            self.assertTrue(h.co._tariff_gc_slot_ready(h.now, slot))
            self.assertEqual(float(h.co._state(f"tou_soc_{slot}").state), 67)

    def test_dynamic_reserve_includes_previously_saved_tauron_zone_profiles(self):
        for profile in ("tauron_g12as_2026", "tauron_g13s_2026", "tauron_g11_2026", "pge_g12_2026"):
            with self.subTest(profile=profile):
                h = Harness(options=options(profile))
                planned_tou = profile in ("tauron_g12as_2026", "tauron_g13s_2026", "tauron_g11_2026")
                expected = 65 if planned_tou else h.co.options["grid_max_soc_percent"]
                self.assertEqual(h.co._charge_slot_soc(65), expected)

    async def test_winter_and_summer_program_every_grid_charge_flag_during_peak(self):
        for month in (7, 11):
            with self.subTest(month=month):
                h = Harness(when=datetime(2026, month, 10, 10, tzinfo=TZ), options=options("tauron_g13_2026"))
                program = h.co._tou_program(h.now)
                for row in program["rows"]:
                    h.set(f"tou_time_{row['slot']}", row["time"])
                h.co._options["_tariff_save_id"] = "explicit-tariff-selection"
                h.active()
                await h.tick()
                self.assertFalse(h.co._slot_charge_eligible(h.now, h.co._window(h.now)[4]))
                for row in program["rows"]:
                    self.assertEqual(h.co._state(f"tou_gc_{row['slot']}").state,
                                     "on" if row["grid_charge_allowed"] else "off")
                self.assertFalse(any(h.current_calls()))

    async def test_active_runtime_restores_tariff_grid_charge_and_keeps_notice(self):
        h = Harness(when=datetime(2026, 9, 30, 12, tzinfo=TZ), options=options("tauron_g13_2026"))
        for row in h.co._tou_program(h.now)["rows"]:
            h.set(f"tou_time_{row['slot']}", row["time"])
            h.set(f"tou_gc_{row['slot']}", "on" if row["grid_charge_allowed"] else "off")
        h.active()
        await h.tick()
        row = next(row for row in h.co._tou_program(h.now)["rows"] if row["grid_charge_allowed"])
        slot = row["slot"]
        h.set(f"tou_gc_{slot}", "off")
        await h.tick()
        self.assertFalse(h.co.data["tou_switch_mismatches"])
        self.assertEqual(h.co._state(f"tou_gc_{slot}").state, "on")
        self.assertIn(f"Slot TOU {slot}", h.co.data["hardware_notices"][0]["message"])
        h.co._options["_tariff_save_id"] = "saved-again"
        h.advance(60)
        await h.tick()
        self.assertEqual(h.co._state(f"tou_gc_{slot}").state, "on")
        self.assertFalse(h.co.data["tou_switch_mismatches"])
        self.assertIsNone(h.co.data["tou_switch_notice"])
        h.set(f"tou_gc_{slot}", "off")
        h.advance(86400)
        await h.tick()
        h.advance(15)
        await h.tick()
        self.assertTrue(h.co._clocks_ok(h.now))
        self.assertFalse(h.co.data["tou_switch_mismatches"])
        self.assertIsNone(h.co.data["tou_switch_notice"])

    async def test_top_balance_restores_tariff_default_for_protected_slot(self):
        h = Harness(when=datetime(2026, 11, 10, 17, tzinfo=TZ), options=options("tauron_g13_2026"))
        program = h.co._tou_program(h.now)
        slot = program["active_slot"]
        self.assertFalse(h.co._slot_charge_eligible(h.now, slot))
        for row in program["rows"]:
            h.set(f"tou_time_{row['slot']}", row["time"])
        h.set(f"tou_gc_{slot}", "on")
        h.set(f"tou_soc_{slot}", 40, "%", attributes={"max": 100})
        h.active()
        await h.co.async_set_top_balance(True, 100, 56.0, 2.0)
        await h.co.async_set_top_balance(False)
        for _ in range(3):
            h.advance(10)
            await h.tick()
        self.assertEqual(h.co._memory["top_balance"], {})
        self.assertEqual(h.co._state(f"tou_gc_{slot}").state, "off")

    async def test_real_window_does_not_use_old_midday_or_old_night_boundaries(self):
        for hour, expected in ((13, False), (20, False), (21, True), (5, True), (6, False)):
            h = Harness(when=datetime(2026, 11, 10, hour, tzinfo=TZ), options=options())
            self.assertEqual(h.co._window(h.now)[1], expected)
            g = h.co._grid_input(h.co._read_inputs(h.now), h.now, 75, False)
            self.assertEqual(g["cheap_window"], expected)

    async def test_invalid_profile_blocks_preflight_and_any_positive_service(self):
        h = Harness(options={**options(), "tariff_contract_confirmed": False})
        with self.assertRaisesRegex(ValueError, "taryf"):
            await h.co.async_set_mode("active")
        h.co._memory["mode"] = "active"
        accepted = await h.co._service(h.co._sources["grid_current_number"], "set_value", 20)
        self.assertFalse(accepted)
        self.assertEqual(h.calls, [])
        self.assertEqual(h.co._target(h.now), (40, False, "invalid_tariff_configuration"))

    async def test_all_cheap_contiguous_window_keeps_one_initial_permission(self):
        h = Harness(when=datetime(2026, 11, 14, 23, 59, tzinfo=TZ), options=options())
        deadline = h.co._window(h.now)[3]
        h.now += timedelta(minutes=2)
        self.assertEqual(h.co._window(h.now)[3], deadline)
        self.assertEqual(deadline, datetime(2026, 11, 16, 6, tzinfo=TZ))
        g = h.co._grid_input(h.co._read_inputs(h.now), h.now, 75, False)
        self.assertLessEqual(g["remaining_h"], 24)
        self.assertEqual(g["policy_deadline"], deadline.isoformat())

    async def test_merged_defaults_do_not_count_as_explicit_clock_confirmation(self):
        raw = options()
        del raw["tariff_clock_basis"]
        h = Harness(options=raw)
        self.assertEqual(h.co._options["tariff_clock_basis"], "local")
        self.assertFalse(h.co._tariff_context(h.now)["valid"])
        with self.assertRaisesRegex(ValueError, "tariff_clock_confirmation_required"):
            h.co._preflight()

    async def test_clock_conversion_preserves_strict_order_and_never_charges_during_conversion(self):
        h = Harness(when=datetime(2026, 1, 12, 5, tzinfo=TZ), options=options("enea_g13active_2026"))
        original = h.call
        seen = []
        async def call(domain, action, data, **kw):
            await original(domain, action, data, **kw)
            if data["entity_id"] in [h.co._sources[f"tou_time_{i}"] for i in range(1,7)]:
                clocks = [h.co._state(f"tou_time_{i}").state for i in range(1,7)]
                seen.append(clocks)
                self.assertEqual(clocks, sorted(set(clocks)))
        h.hass.services.async_call = call
        h.active()
        await h.tick()
        self.assertTrue(seen)
        self.assertTrue(h.co._clocks_ok(h.now))
        self.assertFalse(any(action == "turn_on" for _,action,_ in h.calls))
        self.assertFalse(any(v > 0 for v in h.current_calls()))

    async def test_unconfirmed_clock_write_stops_before_the_next_clock(self):
        h = Harness(when=datetime(2026, 1, 12, 5, tzinfo=TZ), options=options("enea_g13active_2026"))
        async def queued(domain, action, data, **kw):
            h.calls.append((domain,action,deepcopy(data)))
        h.hass.services.async_call = queued
        h.active()
        await h.tick()
        writes = [data for _,_,data in h.calls if data["entity_id"] in
                  [h.co._sources[f"tou_time_{i}"] for i in range(1,7)]]
        self.assertEqual(len(writes), 1)
        self.assertEqual(h.co.data["status"], "waiting_tou_clock_readback")
        self.assertFalse(any(action == "turn_on" for _,action,_ in h.calls))

    async def test_profile_change_invalidates_plan_without_reserve_or_source_change(self):
        h = Harness()
        await h.tick()
        floor, sources = h.co._options["min_soc_percent"], deepcopy(h.co._sources)
        h.co._memory.update(mode="active", target_cache={"night": {}}, plan={"old": True})
        h.co._options.update(options())
        await h.tick()
        self.assertEqual(h.co.mode, "shadow")
        self.assertEqual(h.co._memory["target_cache"], {})
        self.assertEqual(h.co._sources, sources)
        self.assertEqual(h.co._options["min_soc_percent"], floor)

    async def test_tariff_settings_cannot_bypass_confirmed_observation_wizard(self):
        h = Harness()
        for key, value in options().items():
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "kreator"):
                await h.co.async_set_option(key, value)


class OperatorSlotMeter(unittest.TestCase):
    def test_enea_boundary_splits_actual_energy_and_persists_identity(self):
        update = runtime.update_slot_measurements
        def sample(at):
            return dict(at=at, battery_w=3600, grid_w=7200, telemetry_valid=True)
        m = update({}, sample("2026-11-10T20:59:55+01:00"), options())
        m = update(m, sample("2026-11-10T21:00:05+01:00"), options())
        rows = list(m["slots"].values())
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(r["seconds_valid"] == 5 for r in rows))
        self.assertTrue(all(r["profile_id"] == "enea_g12w_2026" and r["tariff_version"] for r in rows))
        self.assertAlmostEqual(sum(r["grid_import_kwh"] for r in rows), .02)

    def test_gap_and_unconfirmed_profile_never_manufacture_observed_energy(self):
        update = runtime.update_slot_measurements
        a = dict(at="2026-11-10T20:59:40+01:00", battery_w=3600, grid_w=7200, telemetry_valid=True)
        b = {**a, "at": "2026-11-10T21:00:20+01:00"}
        m = update(update({}, a, options()), b, options())
        self.assertEqual(sum(r["grid_import_kwh"] for r in m["slots"].values()), 0)
        self.assertEqual(m["reason"], "gap_above_30s")
        m = update(m, {**b, "at": "2026-11-10T21:00:30+01:00"}, {**options(), "tariff_contract_confirmed": False})
        self.assertIsNone(m["previous"])
        self.assertEqual(m["reason"], "invalid_tariff_configuration")

    def test_json_restart_keeps_identity_and_does_not_lose_a_valid_interval(self):
        update = runtime.update_slot_measurements
        a = dict(at="2026-11-10T20:00:00+01:00", battery_w=3600, grid_w=7200, telemetry_valid=True)
        m = json.loads(json.dumps(update({}, a, options())))
        m = update(m, {**a,"at":"2026-11-10T20:00:10+01:00"}, options())
        self.assertAlmostEqual(sum(r["grid_import_kwh"] for r in m["slots"].values()), .02)
