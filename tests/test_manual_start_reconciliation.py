"""An explicit start may repair settings; positive charging stays fail-closed."""
from datetime import datetime, timedelta
import unittest
from test_runtime import Harness, SOURCES, OWNERS
from test_stable_tou import options, CAL


class ManualStartReconciliation(unittest.IsolatedAsyncioTestCase):
    async def test_manual_start_reconciles_all_repairable_settings_before_tou(self):
        h = Harness(when=datetime(2026, 12, 27, 22, 10, tzinfo=CAL.WARSAW),
                    options={**options("tauron_g13_2026"), "min_soc_percent": 20})
        h.set("work_mode", "Selling First", attributes={"options": ["Selling First", "Zero Export To Load"]})
        h.set("energy_priority", "Battery First", attributes={"options": ["Battery First", "Load First"]})
        h.set("tou_enabled", "off")
        h.set("battery_low_soc", 5, "%")
        h.set("grid_current_number", 40, "A")
        h.set("soc", 10, "%")
        for slot, hour in enumerate((0, 3, 6, 9, 12, 18), 1):
            h.set(f"tou_time_{slot}", f"{hour:02}:00:00")
            h.set(f"tou_gc_{slot}", "on")
        # Each critical write must follow confirmed zero and all off; a positive
        # write cannot slip between a successful setting service and readback.
        safe_keys={SOURCES[k] for k in ("work_mode","energy_priority","tou_enabled","battery_low_soc")}
        clock_keys={SOURCES[f"tou_time_{i}"] for i in range(1,7)}
        async def watched(domain, action, data, **kw):
            if data["entity_id"] in safe_keys|clock_keys:
                self.assertEqual(h.co._state("grid_current_number").state,"0")
                self.assertTrue(all(h.co._state(f"tou_gc_{i}").state=="off" for i in range(1,7)))
            if data["entity_id"]==SOURCES["grid_current_number"] and data.get("value",0)>0:
                self.assertTrue(h.co._clocks_ok(h.now))
                self.assertTrue(h.co._hardware_modes_ok())
                self.assertEqual(h.co._state("battery_low_soc").state,"20")
                self.assertFalse(h.co._tou_switch_mismatches(h.co._tou_program(h.now)))
                self.assertTrue(h.co._read_inputs(h.now)["telemetry_valid"])
            await h.call(domain, action, data, **kw)
        h.hass.services.async_call=watched
        await h.co.async_set_mode("active")
        self.assertEqual(h.co.mode,"active")
        self.assertEqual(h.store.saved["mode"],"active")
        for _ in range(10):
            h.advance(10)
            await h.tick()
        self.assertTrue(h.co._hardware_modes_ok())
        self.assertTrue(h.co._clocks_ok(h.now))
        self.assertFalse(h.co._tou_switch_mismatches(h.co._tou_program(h.now)))
        self.assertEqual(h.co._state("battery_low_soc").state,"20")
        self.assertTrue(any(x[2]["entity_id"] in clock_keys for x in h.calls))
        self.assertIn(0,h.current_calls())

    async def test_manual_start_waits_for_transient_reports_and_stop_cancels(self):
        for cancel in (False, True):
            with self.subTest(cancel=cancel):
                h=Harness()
                h.set("battery_power",0,"W",age=31)
                await h.co.async_set_mode("active")
                self.assertEqual(h.co.mode,"active")
                self.assertIsNotNone(h.co._startup_control_issue)
                self.assertEqual(h.co.data["control"]["runtime_reason"],"waiting_for_startup_control")
                self.assertEqual(h.calls,[])
                if cancel:
                    await h.co.async_set_mode("shadow")
                h.advance(10)
                await h.tick()
                self.assertIsNone(h.co._startup_control_issue)
                self.assertEqual(h.co.mode,"shadow" if cancel else "active")
                if cancel:self.assertEqual(h.calls,[])

    async def test_accumulated_invalid_clock_values_repair_after_two_fresh_batches(self):
        h=Harness(when=datetime(2026,12,27,22,10,tzinfo=CAL.WARSAW), options=options("tauron_g13_2026"))
        # All six actual register values are syntactically valid but duplicate.
        for i in range(1,7):
            h.set(f"tou_time_{i}","00:00:00")
            h.set(f"tou_gc_{i}","on")
        h.set("grid_current_number",20,"A")
        await h.co.async_set_mode("active")
        self.assertEqual(h.co.mode,"active")
        self.assertFalse(any(d=="time" for d,_,_ in h.calls))
        self.assertTrue(all(h.co._state(f"tou_gc_{i}").state=="off" for i in range(1,7)))
        self.assertEqual(h.co._state("grid_current_number").state,"0")
        for _ in range(16):
            h.advance(10)
            await h.tick()
            if h.co._clocks_ok(h.now):break
            self.assertFalse(any(a>0 for a in h.current_calls()))
            self.assertTrue(all(h.co._state(f"tou_gc_{i}").state=="off" for i in range(1,7)))
        self.assertTrue(h.co._clocks_ok(h.now))
        self.assertTrue(any(d=="time" for d,_,_ in h.calls))

    async def test_new_owner_cancels_pending_manual_start(self):
        h=Harness()
        h.set("battery_power",0,"W",age=31)
        await h.co.async_set_mode("active")
        self.assertIsNotNone(h.co._startup_control_issue)
        h.set_entity(OWNERS[0],"on")
        h.advance(10)
        await h.tick()
        self.assertEqual(h.co.mode,"shadow")
        self.assertEqual(h.calls,[])
        h.set_entity(OWNERS[0],"off")
        await h.tick()
        self.assertEqual(h.co.mode,"shadow")
        self.assertEqual(h.calls,[])

    async def test_unordered_clocks_do_not_use_duplicate_cached_report(self):
        h=Harness(when=datetime(2026,12,27,22,10,tzinfo=CAL.WARSAW), options=options("tauron_g13_2026"))
        for i in range(1,7):h.set(f"tou_time_{i}","00:00:00")
        await h.co.async_set_mode("active")
        h.now+=timedelta(seconds=5)  # No new reports from the inverter.
        await h.tick()
        self.assertFalse(any(domain=="time" for domain,_,_ in h.calls))
        h.advance(5)  # All six actual settings now get another report.
        await h.tick()
        self.assertEqual(sum(domain=="time" for domain,_,_ in h.calls),1)
        self.assertFalse(any(a>0 for a in h.current_calls()))

    async def test_repairable_reserve_above_ceiling_does_not_authorize_positive_current(self):
        h=Harness(options={"min_soc_percent":20,"grid_max_soc_percent":75})
        h.set("battery_low_soc",85,"%")
        self.assertFalse(h.co._read_inputs(h.now)["telemetry_valid"])
        await h.co.async_set_mode("active")
        self.assertEqual(h.co.mode,"active")
        self.assertEqual(h.co._state("battery_low_soc").state,"20")
        self.assertFalse(any(a>0 for a in h.current_calls()))
