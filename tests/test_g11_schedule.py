"""User G11 schedule is the sole ordinary control authority once saved."""
from copy import deepcopy
from datetime import datetime
import unittest
from unittest.mock import patch
from test_runtime import Harness, runtime, TZ, SOURCES
from test_tariff_runtime import options, request

SCHEDULE = [dict(time=time, mode=mode, soc=soc) for time,mode,soc in (
    ("00:00","charge",80),("06:15","discharge",30),("09:00","discharge",20),
    ("13:00","charge",90),("16:00","discharge",40),("21:00","charge",80))]


def harness(hour=17, *, month=12, schedule=SCHEDULE, profile="tauron_g11_2026"):
    return Harness(when=datetime(2026,month,28,hour,20,tzinfo=TZ), options={**options(profile),
        "min_soc_percent":10,"grid_max_soc_percent":100,"g11_schedule":deepcopy(schedule)})


def confirm(h):
    program=h.co._tou_program(h.now)
    for r in program["rows"]:
        i=r["slot"];h.set(f"tou_time_{i}",r["time"]);h.set(f"tou_soc_{i}",r["soc"],"%");h.set(f"tou_gc_{i}","on" if r["grid_charge_allowed"] else "off")
    h.co._memory["applied_tou_defaults"]={"signature":h.co._tou_defaults_signature(program)}


class G11Schedule(unittest.IsolatedAsyncioTestCase):
    def test_strict_validation_and_effective_limits(self):
        self.assertEqual(runtime.validate_schedule(SCHEDULE,10,100),SCHEDULE)
        for bad in (SCHEDULE[:-1], [{**SCHEDULE[0],"time":"00:01"},*SCHEDULE[1:]], [SCHEDULE[0],{**SCHEDULE[1],"time":"00:00"},*SCHEDULE[2:]],
                    [{**SCHEDULE[0],"soc":True},*SCHEDULE[1:]], [{**SCHEDULE[0],"soc":101},*SCHEDULE[1:]],
                    [{**SCHEDULE[0],"mode":"other"},*SCHEDULE[1:]]):
            with self.assertRaises(ValueError): runtime.validate_schedule(bad,10,100)
        h=harness();h.co._options["min_soc_percent"]=35;h.co._options["grid_max_soc_percent"]=85
        program=h.co._tou_program(h.now)
        self.assertEqual([r["soc"] for r in program["rows"]],[80,35,35,85,40,80]);self.assertTrue(program["clamped"])
        self.assertEqual(h.co._options["g11_schedule"],SCHEDULE)

    def test_own_schedule_and_actual_slot_deadline_year_round(self):
        for month in (1,7,12):
            for hour, target, allowed, slot in ((1,80,True,1),(7,30,False,2),(11,20,False,3),(14,90,True,4),(17,40,False,5),(23,80,True,6)):
                h=harness(hour,month=month)
                self.assertEqual(h.co._target(h.now),(target,allowed,"g11_schedule"))
                self.assertEqual(h.co._window(h.now)[1],allowed);self.assertEqual(h.co._window(h.now)[4],slot)
                self.assertEqual(h.co._fast_target_charge(h.now),allowed)
                self.assertFalse(h.co._summer_policy(h.now))
                grid=h.co._grid_input(h.co._read_inputs(h.now),h.now,target,allowed)
                self.assertEqual(grid["cheap_window"],allowed);self.assertEqual(grid["grid_max_soc_percent"],target)
                self.assertEqual(grid["policy_deadline"],h.co._tou_program(h.now)["active_end"])
        self.assertFalse(harness(profile="tauron_g13_2026").co._custom_g11(datetime(2026,12,28,12,tzinfo=TZ)))

    async def test_g11_identical_control_year_round_with_yambms(self):
        rows=deepcopy(SCHEDULE);rows[0]["grid_current_a"]=60
        traces=[]
        for month in (1, 4, 7, 10, 12):
            h=harness(1,month=month,schedule=rows)
            h.co._options["battery_source_profile"]="yambms"
            confirm(h);h.active();h.set("soc",40,"%");h.set("grid_current_number",60,"A")
            # No access to seasonal policy is necessary to resolve the active slot.
            with patch.object(h.co,"_winter_share",side_effect=AssertionError("season consulted")):
                self.assertEqual(h.co._window(h.now)[0:3],(False,True,False))
                self.assertFalse(h.co._summer_policy(h.now))
                self.assertEqual(h.co._target(h.now),(80,True,"g11_schedule"))
            h.set("bms_charge_current",25,"A")
            await h.tick();self.assertEqual(h.current_calls(),[25])
            h.advance(15);h.set("bms_blocking_charge",1)
            await h.tick();self.assertEqual(h.current_calls(),[25,0])
            self.assertEqual(h.co._target(h.now),(80,True,"g11_schedule"))
            traces.append(h.current_calls())
            for key, value, unit in (("bms_charge_current","unavailable","A"),("bms_charge_current",0,"A")):
                blocked=harness(1,month=month,schedule=rows);confirm(blocked);blocked.active()
                blocked.co._options["battery_source_profile"]="yambms"
                blocked.set("soc",40,"%");blocked.set("grid_current_number",60,"A")
                blocked.set(key,value,unit)
                await blocked.tick();self.assertEqual(blocked.current_calls(),[0])
        self.assertTrue(all(trace==traces[0] for trace in traces))

    def test_optional_grid_current_saved_and_validated(self):
        rows=deepcopy(SCHEDULE);rows[0]["grid_current_a"]=35;rows[3]["grid_current_a"]=0
        self.assertEqual(runtime.validate_schedule(rows),rows)
        for value in (True, -1, 1001, 1.5, "35", None):
            bad=deepcopy(rows);bad[0]["grid_current_a"]=value
            with self.assertRaises(ValueError):runtime.validate_schedule(bad)
        bad=deepcopy(rows);bad[1]["grid_current_a"]=20
        with self.assertRaises(ValueError):runtime.validate_schedule(bad)
        h=harness(1,schedule=rows)
        self.assertEqual(h.co._tou_program(h.now)["rows"][0]["grid_current_a"],35)
        self.assertIsNone(h.co._tou_program(h.now)["rows"][5]["grid_current_a"])
        self.assertEqual(h.co._grid_input(h.co._read_inputs(h.now),h.now,80,True)["g11_slot_current_cap_a"],35)
        default=harness(1)
        self.assertIsNone(default.co._grid_input(default.co._read_inputs(default.now),default.now,80,True)["g11_slot_current_cap_a"])
        unrelated=harness(1,schedule=rows,profile="tauron_g13_2026")
        self.assertIsNone(unrelated.co._grid_input(unrelated.co._read_inputs(unrelated.now),unrelated.now,80,True)["g11_slot_current_cap_a"])

    async def test_grid_current_limit_is_applied_and_lower_slot_reduces_immediately(self):
        rows=deepcopy(SCHEDULE);rows[0]["grid_current_a"]=35
        rows[1].update(mode="charge",soc=80,grid_current_a=15)
        h=harness(1,schedule=rows);confirm(h);h.set("soc",40,"%")
        await h.co.async_set_mode("active")
        for _ in range(5):
            await h.tick();h.advance(120)
            if any(v>0 for v in h.current_calls()):break
        self.assertTrue(any(v>0 for v in h.current_calls()),(h.current_calls(),h.co.data["control"]))
        self.assertTrue(all(v<=35 for v in h.current_calls()),h.current_calls())
        h.advance((6*3600+15*60)-(h.now.hour*3600+h.now.minute*60+h.now.second))
        await h.tick()
        self.assertLessEqual(h.current_calls()[-1],15,h.current_calls())
        self.assertEqual(h.co._state("grid_current_number").state,str(h.current_calls()[-1]))
        self.assertEqual(h.co._tou_program(h.now)["active_slot"],2)

    async def test_zero_slot_current_and_top_balance_override(self):
        rows=deepcopy(SCHEDULE);rows[3]["grid_current_a"]=0
        h=harness(14,schedule=rows);confirm(h);h.active();h.set("soc",40,"%");h.set("grid_current_number",80,"A")
        await h.tick()
        self.assertEqual(h.current_calls()[-1],0)
        self.assertEqual(h.co._grid_input(h.co._read_inputs(h.now),h.now,90,True)["g11_slot_current_cap_a"],0)
        h.co._memory["top_balance"]={"target":100,"enabled":True}
        self.assertIsNone(h.co._grid_input(h.co._read_inputs(h.now),h.now,100,True)["g11_slot_current_cap_a"])
        h.co._memory["top_balance"]["enabled"]=False
        self.assertEqual(h.co._grid_input(h.co._read_inputs(h.now),h.now,90,True)["g11_slot_current_cap_a"],0)

    async def test_top_balance_return_reinstates_slot_current_before_handoff(self):
        rows=deepcopy(SCHEDULE);rows[3]["grid_current_a"]=15
        h=harness(14,schedule=rows);confirm(h)
        for row in h.co._tou_program(h.now)["rows"]:
            h.set(f"tou_soc_{row['slot']}",row["soc"],"%",attributes={"max":100})
        h.active();h.set("soc",40,"%")
        await h.co.async_set_top_balance(True,100,56,2)
        for _ in range(10):
            h.advance(15);await h.tick()
            if any(v>15 for v in h.current_calls()):break
        self.assertTrue(any(v>15 for v in h.current_calls()),h.current_calls())
        h.set("battery_power",-2500,"W")
        h.advance(15);await h.tick()
        before=len(h.current_calls())
        await h.co.async_set_top_balance(False)
        for _ in range(12):
            h.advance(15);await h.tick()
            if not h.co._memory["top_balance"]:break
        self.assertEqual(h.co._memory["top_balance"],{})
        self.assertTrue(h.current_calls()[before:])
        self.assertTrue(all(v<=15 for v in h.current_calls()[before:]),h.current_calls())
        self.assertLessEqual(float(h.co._state("grid_current_number").state),15)

    def test_planner_respects_grid_only_current_limit(self):
        rows=deepcopy(SCHEDULE);rows[0]["grid_current_a"]=10;rows[3]["grid_current_a"]=0
        data=request(now="2026-12-28T01:00:00+01:00",profile="tauron_g11_2026",load=2,pv=0,soc=40)
        data["config"].update(g11_schedule=rows,minimum_soc_percent=10,minimum_soc_lower_bound=10,grid_max_soc_percent=100)
        plan=runtime.plan_energy(data);self.assertEqual(plan["quality"],"valid",plan)
        first=plan["rows"][0];self.assertGreater(first["grid_charge_kw"],0)
        self.assertLessEqual(first["grid_charge_kw"],10*data["config"]["battery_voltage_v"]/1000+1e-8)
        self.assertTrue(all(r["grid_charge_kw"]==0 for r in plan["rows"] if 13<=datetime.fromisoformat(r["timestamp"]).hour<16))

    async def test_complete_reprogramming_while_active_then_no_model_overwrite(self):
        h=harness();h.active();h.set("grid_current_number",108,"A")
        for i in range(1,7):h.set(f"tou_gc_{i}","on");h.set(f"tou_soc_{i}",95,"%")
        for i in range(8):
            await h.tick();h.advance(65)
            if h.co._g11_schedule_status(h.now)["confirmed"]:break
        status=h.co._g11_schedule_status(h.now)
        self.assertTrue(status["confirmed"],(status,h.co.data["status"],h.calls))
        self.assertEqual([h.co._state(f"tou_time_{i}").state for i in range(1,7)],[r["time"]+":00" for r in SCHEDULE])
        self.assertEqual([float(h.co._state(f"tou_soc_{i}").state) for i in range(1,7)],[r["soc"] for r in SCHEDULE])
        self.assertEqual([h.co._state(f"tou_gc_{i}").state for i in range(1,7)],["on","off","off","on","off","on"])
        self.assertTrue(h.current_calls() and all(v==0 for v in h.current_calls()))
        on_index=next(i for i,(_,a,_) in enumerate(h.calls) if a=="turn_on")
        soc_indices=[i for i,(_,a,d) in enumerate(h.calls) if a=="set_value" and d["entity_id"] in [SOURCES[f"tou_soc_{slot}"] for slot in range(1,7)]]
        self.assertLess(max(soc_indices),on_index)
        before=deepcopy(h.calls);h.co._memory["target_cache"]={"fake":{"soc_percent":100}}
        await h.tick();self.assertEqual(h.calls,before)

    async def test_discharge_slot_stops_current_even_below_reserve(self):
        h=harness();confirm(h);h.active();h.set("soc",8,"%");h.set("grid_current_number",108,"A")
        await h.tick();self.assertEqual(h.current_calls(),[0]);self.assertEqual(h.co._state("tou_gc_5").state,"off")
        self.assertEqual(h.co.data["control"]["target_soc"],40)

    async def test_charge_slot_stops_at_user_target_and_not_plan(self):
        h=harness(14);confirm(h);h.active();h.set("soc",90,"%");h.set("grid_current_number",108,"A")
        await h.tick();self.assertEqual(h.current_calls(),[0]);self.assertEqual(h.co.data["control"]["target_soc"],90)
        self.assertEqual(h.co._state("tou_gc_4").state,"on")

    async def test_slot_status_explains_actual_87_percent_and_next_midnight_goal(self):
        rows=deepcopy(SCHEDULE)
        rows[0].update(soc=90,grid_current_a=100)
        rows[5].update(soc=60,grid_current_a=60)
        h=harness(23,schedule=rows);confirm(h);h.active();h.set("soc",87,"%")
        h.co._memory["target_cache"]={"old":{"soc_percent":86}}
        await h.tick()
        self.assertEqual(h.co.data["control"]["target_soc"],60)
        self.assertEqual(h.co.data["control"]["next_a"],0)
        self.assertIn("G11 · slot 6: SoC 87%, cel slotu 60%.",h.co.data["runtime_activity"])
        self.assertIn("0 A",h.co.data["runtime_activity"])
        h.advance((24*3600)-(h.now.hour*3600+h.now.minute*60+h.now.second)+120)
        for _ in range(5):
            await h.tick()
            if any(v>0 for v in h.current_calls()):break
            h.advance(120)
        self.assertEqual(h.co.data["control"]["target_soc"],90)
        self.assertIn("G11 · slot 1: SoC 87%, cel slotu 90%.",h.co.data["runtime_activity"])
        self.assertTrue(any(v>0 for v in h.current_calls()),(h.current_calls(),h.co.data["control"]))

    def test_below_slot_target_hysteresis_is_not_achievement(self):
        slot={"slot":6,"soc":60,"grid_charge_allowed":True}
        control={"g11_slot":slot,"current_hold_reason":"target_reached","reason":"target_hysteresis"}
        inputs={"soc":58,"soc_valid":True,"telemetry_valid":True,"current_a":0}
        message=runtime.runtime_activity("active",control,inputs)
        self.assertIn("SoC 58%, cel slotu 60%",message)
        self.assertIn("histerezą",message)
        self.assertNotIn("osiągnięty",message)
        inputs["soc_valid"]=False
        self.assertIn("brak potwierdzonego odczytu SoC",runtime.runtime_activity("active",control,inputs))

    async def test_no_positive_current_until_every_slot_matches(self):
        h=harness(14);confirm(h);h.active();h.set("tou_soc_6",99,"%")
        h.fail_service=True
        await h.tick();self.assertTrue(all(v==0 for v in h.current_calls()));self.assertFalse(h.co._g11_schedule_status(h.now)["confirmed"])

    async def test_explicit_save_validates_mode_tariff_and_persists_without_writes_in_shadow(self):
        h=harness(schedule=None)
        await h.co.async_save_g11_schedule(SCHEDULE)
        self.assertEqual(h.entry.options["g11_schedule"],SCHEDULE);self.assertEqual(h.calls,[])
        self.assertEqual(h.co._g11_schedule_status(h.now)["status"],"waiting_for_control")
        other=harness(profile="tauron_g13_2026",schedule=None)
        with self.assertRaises(ValueError):await other.co.async_save_g11_schedule(SCHEDULE)

    def test_display_planner_projects_user_slots_without_target_cache(self):
        data=request(now="2026-12-28T01:00:00+01:00",profile="tauron_g11_2026",load=2,pv=0,soc=60)
        data["config"].update(g11_schedule=SCHEDULE,minimum_soc_percent=10,minimum_soc_lower_bound=10,grid_max_soc_percent=100)
        plan=runtime.plan_energy(data)
        self.assertEqual(plan["quality"],"valid",plan);self.assertEqual(plan["source"],"g11_schedule_forecast");self.assertEqual(plan["targets"],{})
        self.assertTrue(any(r["grid_charge_kw"]>0 for r in plan["rows"] if not r["protected"]))
        self.assertTrue(all(r["grid_charge_kw"]==0 for r in plan["rows"] if r["protected"]))
        self.assertTrue(any(datetime.fromisoformat(r["timestamp"]).minute==15 for r in plan["rows"]))

    async def test_charging_starts_only_after_confirmed_saved_program_in_summer(self):
        h=harness(14,month=7);confirm(h)
        h.set("soc",55,"%")
        await h.co.async_set_mode("active")
        for _ in range(5):
            await h.tick();h.advance(120)
            if any(v>0 for v in h.current_calls()):break
        self.assertTrue(any(v>0 for v in h.current_calls()),(h.current_calls(),h.co.data["control"],h.co._memory["initial_charge_window"]))
        self.assertTrue(h.co._g11_schedule_status(h.now)["confirmed"])
        self.assertEqual(h.co._target(h.now),(90,True,"g11_schedule"))
        h.advance(2*3600)
        await h.tick();self.assertEqual(h.current_calls()[-1],0)
        self.assertEqual(h.co._target(h.now),(40,False,"g11_schedule"));self.assertEqual(h.co._state("tou_gc_5").state,"off")

    async def test_g11_without_forecast_can_activate_but_not_without_telemetry(self):
        h=harness(14);confirm(h);h.co._options["pv_peak_kwp"]=None
        result=await h.co.async_prepare_activation();self.assertTrue(result["ready"],result);self.assertEqual(result["plan_source"],"g11_schedule")
        h.set("voltage",54,"V",age=9999);result=await h.co.async_prepare_activation();self.assertFalse(result["ready"])

    async def test_protective_off_is_not_waiting_for_a_failed_zero_ack(self):
        h=harness();confirm(h);h.active();h.set("tou_gc_5","on");h.set("grid_current_number",108,"A")
        original=h.call
        async def service(domain,action,data,**kwargs):
            if data["entity_id"]==SOURCES["grid_current_number"]:raise OSError("zero command not received")
            await original(domain,action,data,**kwargs)
        h.hass.services.async_call=service
        await h.tick();self.assertEqual(h.co._state("tou_gc_5").state,"off")
        self.assertFalse(h.co._g11_schedule_status(h.now)["confirmed"])

    def test_dst_transition_clock(self):
        from zoneinfo import ZoneInfo
        tz=ZoneInfo("Europe/Warsaw")
        rows=deepcopy(SCHEDULE);rows[1]["time"]="02:15";rows[2]["time"]="02:45"
        for now in (datetime(2026,3,29,1,55,tzinfo=tz),datetime(2026,10,25,2,50,tzinfo=tz,fold=0),datetime(2026,10,25,2,20,tzinfo=tz,fold=1)):
            program=runtime.compile_schedule(rows,now,10,100)
            self.assertTrue(program["valid"]);end=datetime.fromisoformat(program["active_end"])
            self.assertGreater(end.timestamp(),now.timestamp())
            self.assertNotEqual(runtime.compile_schedule(rows,end.astimezone(tz),10,100)["active_slot"],program["active_slot"])

    async def test_top_balance_overrides_discharge_slot_and_restores_exact_user_settings(self):
        h=harness();confirm(h)
        for row in h.co._tou_program(h.now)["rows"]:
            h.set(f"tou_soc_{row['slot']}",row["soc"],"%",attributes={"max":100})
        h.active();await h.co.async_set_top_balance(True,100,56,2)
        for _ in range(8):
            h.advance(15);await h.tick()
            if h.co._state("tou_gc_5").state=="on" and float(h.co._state("tou_soc_5").state)==100:break
        self.assertEqual(h.co._state("tou_gc_5").state,"on");self.assertEqual(float(h.co._state("tou_soc_5").state),100)
        self.assertEqual(h.co._g11_schedule_status(h.now)["status"],"top_balance")
        await h.co.async_set_top_balance(False)
        for _ in range(10):
            h.advance(15);await h.tick()
            if not h.co._memory["top_balance"]:break
        self.assertEqual(h.co._memory["top_balance"],{})
        self.assertEqual(h.co._state("tou_gc_5").state,"off");self.assertEqual(float(h.co._state("tou_soc_5").state),40)
        self.assertEqual(h.co._options["g11_schedule"],SCHEDULE)
