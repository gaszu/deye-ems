"""Synthetic full-summer runtime; no real Home Assistant or inverter writes."""
from datetime import datetime, timedelta
from copy import deepcopy
import unittest
from test_runtime import Harness, TZ, SOURCES


def scenario():
    h = Harness(when=datetime(2026, 7, 10, 12, 0, tzinfo=TZ),
                options={"summer_export_limit_kw": 5})
    h.set("max_charge_current_number", 120, "A", attributes={"min": 0, "max": 240, "step": 1})
    h.set("grid_power", -4500, "W")
    for i in (1, 2, 3):
        h.set(f"grid_l{i}_power", -1500, "W")
    h.set("pv_power", 8000, "W")
    h.set("battery_power", -1500, "W")
    h.active()
    renew(h)
    return h


def renew(h, *, reserve=49, forecast=8, status="ready"):
    h.co._memory["plan"] = {"quality": "valid", "summer_strategy": {
        "status": status, "generated_at": h.now.isoformat(), "export_limit_kw": 5,
        "risk_rows": [{"start": h.now.isoformat(), "end": (h.now+timedelta(minutes=30)).isoformat(),
                       "reserve_at_end_percent": reserve}],
        "rows": [{"pv_kw": forecast, "start": h.now.isoformat(), "end": (h.now+timedelta(minutes=30)).isoformat()}]}}


def writes(h):
    return [data["value"] for _, action, data in h.calls
            if action == "set_value" and data["entity_id"] == SOURCES["max_charge_current_number"]]


class SummerControl(unittest.IsolatedAsyncioTestCase):
    async def drive(self, h, *, restore=False):
        return await h.co._summer_tick(h.now, h.co._read_inputs(h.now), restore=restore)

    async def test_real_runtime_retains_original_limit_and_exports_surplus(self):
        h = scenario()
        await h.tick()
        self.assertEqual(writes(h), [17])
        self.assertEqual(h.co._memory["summer_pv_limit"]["baseline_a"], 120)
        self.assertEqual(h.co._summer_planning_ceiling(h.now, 17), 120)
        self.assertEqual(h.co.data["summer_control"]["read_a"], 17)
        self.assertEqual(h.store.saved["summer_pv_limit"]["confirmed_a"], 17)
        self.assertFalse(any(c[2].get("entity_id")==SOURCES["grid_current_number"] and c[2].get("value",0)>0 for c in h.calls))
        h.advance(60)
        renew(h, reserve=55)
        await self.drive(h)
        # A bigger reserve requirement must recover the original independent
        # ceiling, never get stuck at the dynamic 17 A readback.
        self.assertGreater(writes(h)[-1], 17)
        self.assertLessEqual(writes(h)[-1], 120)

    async def test_leaving_summer_or_invalid_plan_restores_static_limit(self):
        for season_exit in (False, True):
            h = scenario()
            await self.drive(h)
            if season_exit:
                h.advance(100*86400)
                self.assertFalse(h.co._summer_policy(h.now))
            else:
                h.advance(301)
            self.assertFalse(await self.drive(h))
            self.assertEqual(writes(h), [17,120])
            self.assertEqual(h.co._memory["summer_pv_limit"], {})
            self.assertFalse(h.co._summer_record_active())

    async def test_no_write_in_winter_spring_or_observation(self):
        for date in (datetime(2026, 1, 10, 12, tzinfo=TZ), datetime(2026, 3, 10, 12,tzinfo=TZ),
                     datetime(2026,10,10,12,tzinfo=TZ)):
            h=scenario()
            h.advance((date-h.now).total_seconds())
            renew(h)
            await self.drive(h)
            self.assertEqual(writes(h), [])
        h=scenario()
        h.co._memory["mode"]="shadow"
        await self.drive(h)
        self.assertEqual(writes(h), [])

    async def test_bms_or_import_risk_never_keeps_optional_restriction(self):
        h = scenario()
        await self.drive(h)
        h.advance(60)
        h.set("grid_power",300,"W")
        for i in (1,2,3): h.set(f"grid_l{i}_power",100,"W")
        await self.drive(h)
        self.assertEqual(writes(h),[17,120])
        h=scenario()
        h.set("bms_charge_current",0,"A")
        await self.drive(h)
        self.assertEqual(writes(h),[])

    async def test_operator_override_is_not_overwritten(self):
        h=scenario()
        await self.drive(h)
        h.advance(60)
        h.set("max_charge_current_number",90,"A",attributes={"min":0,"max":240,"step":1})
        renew(h)
        await self.drive(h)
        self.assertEqual(writes(h),[17])
        self.assertTrue(h.co._memory["summer_pv_limit"]["external"])
        self.assertEqual(h.co._summer_status["status"],"external_override")

    async def test_transport_failure_waits_for_readback_and_retries_only_same_limit(self):
        h=scenario()
        h.fail_service=True
        await self.drive(h)
        self.assertEqual(writes(h),[17])
        self.assertEqual(h.co._memory["summer_pv_limit"]["pending_a"],17)
        self.assertEqual(h.states[SOURCES["max_charge_current_number"]].state,"120")
        h.advance(20)
        renew(h)
        await self.drive(h)
        self.assertEqual(writes(h),[17])
        h.fail_service=False
        h.advance(60)
        renew(h)
        await self.drive(h)
        self.assertEqual(writes(h),[17,17])
        self.assertEqual(h.co._memory["summer_pv_limit"]["confirmed_a"],17)

    async def test_restart_continues_existing_baseline_and_restores_before_handoff(self):
        h=scenario()
        await self.drive(h)
        saved=deepcopy(h.store.saved["summer_pv_limit"])
        h.co._memory["summer_pv_limit"]=saved
        h.advance(60)
        self.assertFalse(await self.drive(h,restore=True))
        self.assertEqual(writes(h),[17,120])
        self.assertEqual(h.co._memory["summer_pv_limit"],{})

    async def test_adjusted_summer_dates_govern_the_actuator(self):
        h=scenario()
        h.co._season_dates = {"winter":"11-15","spring":"02-15","summer":"07-15","autumn":"10-01"}
        self.assertFalse(h.co._summer_policy(h.now))
        await self.drive(h)
        self.assertEqual(writes(h),[])
        h.co._adaptive_shifts=(("2026-07-15",-7),)
        self.assertTrue(h.co._summer_policy(h.now))
        await self.drive(h)
        self.assertEqual(writes(h),[17])

    async def test_uncertain_reduction_superseded_by_restore(self):
        h=scenario()
        h.fail_service=True
        await self.drive(h)
        h.advance(61)
        h.fail_service=False
        self.assertTrue(await self.drive(h,restore=True))
        self.assertEqual(writes(h),[17,120])
        self.assertEqual(h.co._memory["summer_pv_limit"]["superseded_a"],17)
        # A late response remains an owned reduction, not a new baseline.
        h.advance(10)
        h.set("max_charge_current_number",17,"A",attributes={"min":0,"max":240,"step":1})
        await self.drive(h,restore=True)
        self.assertEqual(writes(h),[17,120,120])
        self.assertEqual(h.co._memory["summer_pv_limit"]["baseline_a"],120)
        h.advance(121)
        self.assertFalse(await self.drive(h,restore=True))
        self.assertEqual(h.co._memory["summer_pv_limit"],{})

    async def test_top_balance_restores_total_limit_before_session(self):
        h=scenario()
        await self.drive(h)
        # The real TOP BALANCE entry restores the complete static cap first.
        h.advance(60)
        try:
            await h.co.async_set_top_balance(True,target=100,max_voltage_v=56,end_current_a=2)
        except ValueError:
            # Other fixture-specific TOP BALANCE prerequisites can reject start.
            pass
        self.assertEqual(writes(h)[:2],[17,120])
        self.assertFalse(h.co._summer_record_active())

    async def test_user_stop_restores_original_limit_and_no_shadow_writes(self):
        h=scenario()
        await self.drive(h)
        h.advance(60)
        await h.co.async_set_mode("shadow")
        self.assertEqual(writes(h),[17,120])
        self.assertEqual(h.co.mode,"shadow")
        renew(h)
        await self.drive(h)
        self.assertEqual(writes(h),[17,120])

    async def test_storage_and_last_moment_measurement_change_cannot_dispatch(self):
        h=scenario()
        h.store.fail=True
        await self.drive(h)
        self.assertEqual(writes(h),[])
        self.assertEqual(h.co._memory["summer_pv_limit"],{})
        h=scenario()
        def invalidate():
            h.store.on_save=None
            h.set("pv_power",0,"W")
        h.store.on_save=invalidate
        await self.drive(h)
        self.assertEqual(writes(h),[])
        self.assertEqual(h.co._memory["summer_pv_limit"],{})

    async def test_stale_pv_or_solar_sell_off_restores_limit(self):
        for changed in ("pv","solar_sell"):
            h=scenario()
            await self.drive(h)
            h.advance(60)
            renew(h)
            if changed=="pv":
                h.set("pv_power",8000,"W",age=40)
            else:
                h.set("solar_sell","off")
            await self.drive(h)
            self.assertEqual(writes(h),[17,120])

    async def test_missing_setpoint_range_never_writes(self):
        h=scenario()
        h.set("max_charge_current_number",120,"A")
        await self.drive(h)
        self.assertEqual(writes(h),[])

    async def test_zero_allowed_pv_limit_is_restored_on_night(self):
        h=scenario()
        h.set("pv_power",5000,"W")
        renew(h,reserve=40,forecast=5)
        await self.drive(h)
        self.assertEqual(writes(h),[0])
        h.advance(60)
        h.set("pv_power",0,"W")
        await self.drive(h)
        self.assertEqual(writes(h),[0,120])
