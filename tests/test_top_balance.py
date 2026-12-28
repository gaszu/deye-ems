"""TOP BALANCE uses real coordinator guards with an offline inverter."""
from datetime import datetime, timedelta
import unittest
from unittest.mock import AsyncMock

from test_runtime import Harness, TZ


class TopBalance(unittest.IsolatedAsyncioTestCase):
    def prepare(self):
        h = Harness(when=datetime(2026, 11, 10, 17, tzinfo=TZ))
        h.set("tou_soc_5", 40, "%", attributes={"max": 100})
        h.active()
        return h

    async def wait_for_charge_request(self, h):
        for _ in range(6):
            if h.co._memory["top_balance"].get("charge_request"):
                return
            h.advance(10)
            await h.tick()
        self.fail("TOP BALANCE never requested positive current")

    async def test_protected_slot_and_startup_zero_cannot_complete_top_balance(self):
        h = self.prepare()
        modules = ["sensor.module_one_current", "sensor.module_two_current"]
        h.set("grid_current_number", 60, "A")
        h.set("tou_gc_5", "on")
        h.set("battery_power", -2800, "W")
        for entity in modules:
            h.set_entity(entity, 25, "A")

        await h.co.async_set_top_balance(True, 100, 56, 2, modules)
        self.assertEqual(h.current_calls(), [0])
        self.assertNotIn("charge_confirmed_at", h.co._memory["top_balance"])
        h.advance(10)
        h.set("battery_power", 0, "W")
        for entity in modules:
            h.set_entity(entity, 0, "A")
        await h.tick()
        self.assertTrue(h.co._memory["top_balance"]["enabled"])
        self.assertFalse(h.co.data["top_balance_completed"])

        await self.wait_for_charge_request(h)
        # A low charging current can confirm startup, but the same reports
        # must not serve as proof of the later taper.
        h.set("battery_power", -90, "W")
        for entity in modules:
            h.set_entity(entity, 1, "A")
        await h.tick()
        self.assertNotIn("charge_confirmed_at", h.co._memory["top_balance"])
        h.advance(10)
        await h.tick()
        self.assertEqual(h.store.saved["top_balance"]["charge_confirmed_at"], h.now.timestamp())
        await h.tick()
        self.assertTrue(h.co._memory["top_balance"]["enabled"])
        h.advance(10)
        h.set("battery_power", 0, "W")
        for entity in modules:
            h.set_entity(entity, 0, "A")
        await h.tick()
        self.assertFalse(h.co._memory["top_balance"].get("enabled", False))

    async def running_tariff_charge(self, topology="load_only", profile="tauron_g13_2026"):
        from test_tariff_runtime import options
        selected = {**options(profile), "topology": topology, "winter_weather_soc_percent": 75}
        if profile == "tauron_g11_2026":
            selected["g11_schedule"] = [dict(time=time,mode="charge",soc=75)
                for time in ("00:00","04:00","07:00","13:00","16:00","21:00")]
        h = Harness(options=selected)
        if topology == "load_with_external_ct":
            h.set("work_mode", "Zero Export To CT")
            h.set("ct_grid_power", 1800, "W")
            for phase in range(1, 4):
                h.set(f"ct_grid_l{phase}_power", 600, "W")
        for row in h.co._tou_program(h.now)["rows"]:
            h.set(f"tou_time_{row['slot']}", row["time"])
            h.set(f"tou_gc_{row['slot']}", "on" if row["grid_charge_allowed"] else "off")
            h.set(f"tou_soc_{row['slot']}", row.get("soc",95), "%", attributes={"max": 100})
        if profile=="tauron_g11_2026":
            h.co._memory["applied_tou_defaults"]={"signature":h.co._tou_defaults_signature(h.co._tou_program(h.now))}
        h.set("soc", 40, "%")
        await h.tick()
        h.active()
        await h.tick()
        h.advance(10)
        h.set("battery_power", -2500, "W")
        self.assertGreater(h.current_calls()[-1], 0)
        return h

    async def test_allowed_tariff_charge_adopted_without_zero_in_both_topologies(self):
        for topology in ("load_only", "load_with_external_ct"):
            with self.subTest(topology=topology):
                h = await self.running_tariff_charge(topology)
                modules = ["sensor.first_current", "sensor.second_current"]
                for entity in modules:
                    h.set_entity(entity, 20, "A")
                before = h.current_calls()[:]
                start_index = len(h.calls)
                await h.co.async_set_top_balance(True, 100, 56, 2, modules)
                self.assertEqual(h.current_calls(), before)
                self.assertEqual(float(h.co._state("tou_soc_6").state), 100)
                self.assertEqual(h.co._state("tou_gc_6").state, "on")
                self.assertNotIn("charge_confirmed_at", h.co._memory["top_balance"])
                await h.tick()  # No fresh reports yet.
                self.assertNotIn("charge_confirmed_at", h.co._memory["top_balance"])
                h.advance(10)
                await h.tick()
                self.assertIn("charge_confirmed_at", h.store.saved["top_balance"])
                self.assertTrue(all(value > 0 for value in h.current_calls()))
                self.assertFalse(any(action == "turn_off" for _, action, _ in h.calls[start_index:]))
                h.advance(10)
                h.set("battery_power", -100, "W")
                for entity in modules:
                    h.set_entity(entity, 1, "A")
                await h.tick()
                self.assertFalse(h.co._memory["top_balance"].get("enabled", False))

    async def test_handover_reduces_to_new_positive_bms_cap_without_zero(self):
        h = await self.running_tariff_charge()
        initial = h.current_calls()[-1]
        h.set("bms_charge_current", 65, "A")
        await h.co.async_set_top_balance(True, 100, 56, 2)
        for _ in range(5):
            h.advance(10)
            await h.tick()
        self.assertGreater(initial, 65)
        self.assertTrue(all(0 < value <= 65 for value in h.current_calls()[1:]))
        self.assertGreater(len(h.current_calls()), 1)
        self.assertEqual(float(h.co._state("tou_soc_6").state), 100)
        self.assertIn("charge_confirmed_at", h.co._memory["top_balance"])

    async def test_handover_can_increase_to_available_cap_without_zero(self):
        h = await self.running_tariff_charge()
        h.set("bms_charge_current", 50, "A")
        h.advance(10)
        await h.tick()
        lower = h.current_calls()[-1]
        self.assertLessEqual(lower, 50)
        h.advance(10)
        h.set("battery_power", -1800, "W")
        await h.co.async_set_top_balance(True, 100, 56, 2)
        h.advance(10)
        await h.tick()
        h.set("bms_charge_current", 108, "A")
        h.advance(600)
        await h.tick()
        self.assertGreater(h.current_calls()[-1], lower)
        self.assertTrue(all(value > 0 for value in h.current_calls()))

    async def test_positive_register_without_physical_charge_is_not_adopted(self):
        h = await self.running_tariff_charge()
        h.set("battery_power", 0, "W")
        await h.co.async_set_top_balance(True, 100, 56, 2)
        self.assertEqual(h.current_calls()[-1], 0)
        self.assertNotIn("continue_charge", h.co._memory["top_balance"])
        self.assertNotIn("charge_confirmed_at", h.co._memory["top_balance"])

    async def test_handover_does_not_bypass_voltage_stop(self):
        h = await self.running_tariff_charge()
        h.set("voltage", 56, "V")
        await h.co.async_set_top_balance(True, 100, 56, 2)
        self.assertEqual(h.current_calls()[-1], 0)
        self.assertEqual(h.co._state("tou_gc_6").state, "off")
        self.assertNotIn("charge_confirmed_at", h.co._memory["top_balance"])

    async def test_handover_does_not_adopt_stale_positive_readback_after_stop(self):
        h = await self.running_tariff_charge()
        await h.co._grid_attempt(0, h.now.timestamp(), force=True)
        h.advance(10)
        h.set("grid_current_number", 25, "A")  # Old value after a stop command.
        await h.co.async_set_top_balance(True, 100, 56, 2)
        self.assertNotIn("continue_charge", h.co._memory["top_balance"])
        self.assertNotIn("charge_confirmed_at", h.co._memory["top_balance"])
        self.assertEqual(h.current_calls()[-1], 0)

    async def test_protected_slot_charges_then_restores_at_100_percent(self):
        h = self.prepare()
        await h.co.async_set_top_balance(True, 100, 56.0, 2.0)
        for _ in range(6):
            h.advance(10)
            await h.tick()
        self.assertEqual(h.co._state("tou_gc_5").state, "on")
        self.assertEqual(float(h.co._state("tou_soc_5").state), 100)
        self.assertGreater(h.current_calls()[-1], 10)
        h.set("soc", 100, "%")
        h.set("battery_power", -160, "W")
        await h.tick()
        self.assertTrue(h.co._memory["top_balance"]["enabled"])
        self.assertEqual(h.co.data["control"]["top_balance_phase"], "waiting_for_taper")
        self.assertIs(h.co.data["control"]["grid_charge_enabled"], True)
        h.set("battery_power", -100, "W")
        for _ in range(6):
            h.advance(10)
            await h.tick()
        self.assertEqual(h.current_calls()[-1], 0)
        self.assertEqual(h.co._state("tou_gc_5").state, "off")
        self.assertEqual(float(h.co._state("tou_soc_5").state), 40)
        self.assertEqual(h.co._memory["top_balance"], {})

    async def test_grid_pause_does_not_finish_and_recovery_allows_natural_taper(self):
        h = self.prepare()
        modules = ["sensor.first_current", "sensor.second_current"]
        for entity in modules:
            h.set_entity(entity, 5, "A")
        await h.co.async_set_top_balance(True, 100, 56, 2, modules)
        await self.wait_for_charge_request(h)
        h.advance(10)
        h.set("battery_power", -540, "W")
        await h.tick()
        self.assertIn("charge_confirmed_at", h.co._memory["top_balance"])
        h.advance(10)
        h.set("grid_power", 13000, "W")
        for i, power in enumerate((4300, 4300, 4400), 1):
            h.set(f"grid_l{i}_power", power, "W")
        h.set("battery_power", 0, "W")
        for entity in modules:
            h.set_entity(entity, 0, "A")
        await h.tick()
        self.assertTrue(h.store.saved["top_balance"]["grid_taper_blocked"])
        self.assertTrue(h.co._memory["top_balance"]["enabled"])
        h.advance(30)
        h.set("grid_power", 1800, "W")
        for i in range(1, 4):
            h.set(f"grid_l{i}_power", 600, "W")
        await h.tick()
        self.assertTrue(h.co._memory["top_balance"]["enabled"])
        for _ in range(3):
            h.advance(10)
            await h.tick()
        self.assertGreater(h.current_calls()[-1], 0)
        h.set("battery_power", -540, "W")
        for entity in modules:
            h.set_entity(entity, 5, "A")
        await h.tick()
        self.assertFalse(h.co._memory["top_balance"]["grid_taper_blocked"])
        h.set("battery_power", -155, "W")
        for entity in modules:
            h.set_entity(entity, 1.5, "A")
        for _ in range(5):
            h.advance(10)
            await h.tick()
        self.assertTrue(h.co.data["top_balance_completed"])

    async def test_safety_pause_cannot_complete_at_target_and_restarts_under_live_cap(self):
        for fault in ("stale_voltage", "voltage_ceiling", "bms_zero"):
            with self.subTest(fault=fault):
                h = self.prepare()
                modules = ["sensor.first_current", "sensor.second_current", "sensor.third_current"]
                for entity in modules:
                    h.set_entity(entity, 5, "A")
                await h.co.async_set_top_balance(True, 100, 56, 2, modules)
                await self.wait_for_charge_request(h)
                h.advance(10)
                h.set("battery_power", -800, "W")
                await h.tick()
                old_current = h.current_calls()[-1]
                self.assertIn("charge_confirmed_at", h.store.saved["top_balance"])
                h.advance(10)
                h.set("soc", 100, "%")
                if fault == "stale_voltage":
                    h.set("voltage", 55.21, "V", age=248)
                elif fault == "voltage_ceiling":
                    h.set("voltage", 56, "V")
                else:
                    h.set("bms_charge_current", 0, "A")
                index = len(h.store.history)
                await h.tick()
                self.assertEqual(h.current_calls()[-1], 0)
                self.assertTrue(h.store.saved["top_balance"]["grid_taper_blocked"])
                self.assertNotIn("charge_confirmed_at", h.store.saved["top_balance"])
                self.assertEqual(h.store.saved["top_balance"]["resume_current_a"], old_current)
                # The durable hold must already exist before the zero write.
                self.assertTrue(h.store.history[index]["top_balance"]["grid_taper_blocked"])
                h.advance(10)
                h.set("battery_power", 0, "W")
                for entity in modules:
                    h.set_entity(entity, 0, "A")
                h.set("voltage", 55.21, "V")
                h.set("bms_charge_current", 35, "A")
                # Restart between protective stop and renewed measurements.
                h.co = type(h.co)(h.hass, h.entry, store=h.store, clock=lambda: h.now,
                                  statistics_provider=h.statistics)
                await h.co.async_initialize()
                for _ in range(8):
                    h.advance(10)
                    await h.tick()
                    self.assertTrue(h.co._memory["top_balance"]["enabled"])
                    self.assertNotIn("charge_confirmed_at", h.co._memory["top_balance"])
                self.assertGreater(h.current_calls()[-1], 0)
                self.assertLessEqual(h.current_calls()[-1], min(old_current, 35))
                # After the restart, low readings in the absence of confirmed
                # resumed charging cannot be accepted as natural taper.
                h.advance(10)
                h.set("battery_power", -80, "W")
                for entity in modules:
                    h.set_entity(entity, 0.5, "A")
                await h.tick()
                self.assertTrue(h.co._memory["top_balance"]["grid_taper_blocked"])
                h.advance(10)
                h.set("battery_power", -500, "W")
                for entity in modules:
                    h.set_entity(entity, 3, "A")
                await h.tick()
                self.assertFalse(h.store.saved["top_balance"]["grid_taper_blocked"])
                self.assertIn("charge_confirmed_at", h.store.saved["top_balance"])
                h.advance(10)
                h.set("battery_power", -150, "W")
                for entity in modules:
                    h.set_entity(entity, 0.9, "A")
                for _ in range(6):
                    h.advance(10)
                    await h.tick()
                self.assertTrue(h.co.data["top_balance_completed"])

    async def test_recovery_at_target_never_restores_current_above_target_or_with_stale_voltage(self):
        h = self.prepare()
        await h.co.async_set_top_balance(True, 99, 56, 2)
        await self.wait_for_charge_request(h)
        h.advance(10)
        h.set("battery_power", -500, "W")
        await h.tick()
        h.advance(10)
        h.set("soc", 99, "%")
        h.set("voltage", 55.21, "V", age=248)
        await h.tick()
        self.assertEqual(h.current_calls()[-1], 0)
        first = len(h.current_calls())
        for _ in range(4):
            h.advance(10)
            h.set("voltage", 55.21, "V", age=248)
            await h.tick()
        h.set("soc", 100, "%")
        h.set("voltage", 55.21, "V")
        for _ in range(5):
            h.advance(10)
            await h.tick()
        self.assertTrue(h.co._memory["top_balance"]["enabled"])
        self.assertFalse(any(value > 0 for value in h.current_calls()[first:]))

    async def test_manual_command_prepares_slot_before_requesting_refresh(self):
        h = self.prepare()
        h.co.async_request_refresh = AsyncMock()
        await h.co.async_set_top_balance(True, 100, 56.0, 2.0)
        self.assertEqual(float(h.co._state("tou_soc_5").state), 100)
        self.assertFalse(h.current_calls())
        h.co.async_request_refresh.assert_awaited_once()
        self.assertEqual(h.co._state("tou_gc_5").state, "off")
        next_check = await h.co._top_balance_tick(h.co._read_inputs(h.now), h.now)
        self.assertEqual(next_check["top_balance_phase"], "enabling_charge")
        self.assertFalse(h.current_calls())

    async def test_manual_start_skips_ordinary_cadence_after_confirmed_zero(self):
        h = Harness(options={"winter_weather_soc_percent": 75})
        h.set("tou_soc_6", 95, "%", attributes={"max": 100})
        h.set("soc", 40, "%")
        h.active()
        await h.tick()
        previous = h.current_calls()[-1]
        self.assertGreater(previous, 0)
        h.advance(5)
        await h.co._grid_attempt(0, h.now.timestamp(), force=True)
        h.advance(5)
        start = h.now
        await h.co.async_set_top_balance(True, 100, 56.0, 2.0)
        for _ in range(3):
            h.advance(10)
            await h.tick()
        self.assertLess((h.now - start).total_seconds(), 120)
        self.assertEqual(h.current_calls()[-2], 0)
        self.assertGreater(h.current_calls()[-1], 0)

    async def test_manual_command_requests_current_immediately_when_prepared(self):
        h = self.prepare()
        h.set("tou_soc_5", 100, "%", attributes={"max": 100})
        h.set("tou_gc_5", "on")
        h.co.async_request_refresh = AsyncMock()
        await h.co.async_set_top_balance(True, 100, 56.0, 2.0)
        self.assertGreater(h.current_calls()[-1], 0)
        h.co.async_request_refresh.assert_awaited_once()

    async def test_rejects_goal_above_actuator_limit(self):
        h = self.prepare()
        h.set("tou_soc_5", 40, "%", attributes={"max": 95})
        with self.assertRaisesRegex(ValueError, "falownik"):
            await h.co.async_set_top_balance(True, 100, 56.0, 2.0)
        self.assertFalse(h.calls)

    async def test_manual_stop_recalculates_charge_from_live_soc(self):
        h = Harness(options={"winter_weather_soc_percent": 75})
        h.set("tou_soc_6", 95, "%", attributes={"max": 100})
        h.set("soc", 66, "%")
        h.active()
        await h.co.async_set_top_balance(True, 100, 56.0, 2.0)
        for _ in range(6):
            h.advance(10)
            await h.tick()
        self.assertEqual(h.co._state("tou_gc_6").state, "on")
        await h.co.async_set_top_balance(False)
        for _ in range(6):
            h.advance(10)
            await h.tick()
        self.assertEqual(h.co._memory["top_balance"], {})
        self.assertEqual(float(h.co._state("tou_soc_6").state), 95)
        self.assertLess(h.co.data["control"]["target_soc"], 100)
        h.advance(600)
        await h.tick()
        self.assertGreater(h.current_calls()[-1], 0)

    async def test_stop_returns_to_live_target_without_zero_both_topologies(self):
        for topology in ("load_only", "load_with_external_ct"):
            with self.subTest(topology=topology):
                h = await self.running_tariff_charge(topology)
                await h.co.async_set_top_balance(True, 100, 56, 2)
                h.advance(10)
                await h.tick()
                # The old 75% setpoint is now below SoC, but the live plan
                # calls for 90%. Restoring 75% would interrupt the charge.
                h.co._options["winter_weather_soc_percent"] = 90
                h.set("soc", 80, "%")
                first = len(h.calls)
                await h.co.async_set_top_balance(False)
                for _ in range(4):
                    h.advance(10)
                    await h.tick()
                self.assertEqual(h.co._memory["top_balance"], {})
                self.assertEqual(float(h.co._state("tou_soc_6").state), 90)
                self.assertEqual(h.co.data["control"]["target_soc"], 90)
                self.assertEqual(h.co._state("tou_gc_6").state, "on")
                self.assertTrue(all(value > 0 for value in h.current_calls()))
                self.assertFalse(any(action == "turn_off" for _, action, _ in h.calls[first:]))

    async def test_g11_top_balance_uses_its_own_goal_then_returns_to_saved_slot(self):
        h = await self.running_tariff_charge(profile="tauron_g11_2026")
        slot=h.co._tou_program(h.now)["active_slot"]
        self.assertEqual(float(h.co._state(f"tou_soc_{slot}").state),75)
        await h.co.async_set_top_balance(True,100,56,2)
        h.advance(10)
        await h.tick()
        self.assertEqual(float(h.co._state(f"tou_soc_{slot}").state),100)
        h.co._options["winter_weather_soc_percent"]=86
        h.set("soc",70,"%")
        await h.co.async_set_top_balance(False)
        for _ in range(4):
            h.advance(10)
            await h.tick()
        self.assertEqual(h.co._memory["top_balance"],{})
        self.assertEqual(float(h.co._state(f"tou_soc_{slot}").state),75)
        self.assertTrue(all(value>0 for value in h.current_calls()))

    async def test_stop_reduces_current_to_available_bms_limit_without_zero(self):
        h = await self.running_tariff_charge()
        await h.co.async_set_top_balance(True, 100, 56, 2)
        h.advance(10)
        await h.tick()
        h.set("bms_charge_current", 65, "A")
        await h.co.async_set_top_balance(False)
        for _ in range(5):
            h.advance(10)
            await h.tick()
        self.assertEqual(h.co._memory["top_balance"], {})
        self.assertGreater(h.current_calls()[0], 65)
        self.assertTrue(all(0 < value <= 65 for value in h.current_calls()[1:]))
        self.assertGreater(len(h.current_calls()), 1)
        self.assertEqual(h.co._state("tou_gc_6").state, "on")

    async def test_stop_at_normal_target_or_protection_uses_zero(self):
        for reason in ("target", "voltage", "bms", "grid"):
            with self.subTest(reason=reason):
                h = await self.running_tariff_charge()
                await h.co.async_set_top_balance(True, 100, 56, 2)
                h.advance(10)
                await h.tick()
                if reason == "target":
                    h.set("soc", 75, "%")
                elif reason == "voltage":
                    h.set("voltage", 56, "V")
                elif reason == "bms":
                    h.set("bms_charge_current", 0, "A")
                else:
                    h.set("grid_power", 13000, "W")
                    for i, power in enumerate((4300, 4300, 4400), 1):
                        h.set(f"grid_l{i}_power", power, "W")
                await h.co.async_set_top_balance(False)
                self.assertEqual(h.current_calls()[-1], 0)

    async def test_stop_in_protected_slot_uses_zero(self):
        h = self.prepare()
        await h.co.async_set_top_balance(True, 100, 56, 2)
        await self.wait_for_charge_request(h)
        h.advance(10)
        h.set("battery_power", -700, "W")
        await h.tick()
        self.assertGreater(h.current_calls()[-1], 0)
        await h.co.async_set_top_balance(False)
        for _ in range(5):
            h.advance(10)
            await h.tick()
        self.assertEqual(h.current_calls()[-1], 0)
        self.assertEqual(h.co._state("tou_gc_5").state, "off")
        self.assertEqual(h.co._memory["top_balance"], {})

    async def test_stopping_entire_ems_is_not_live_top_balance_return(self):
        h = await self.running_tariff_charge()
        await h.co.async_set_top_balance(True, 100, 56, 2)
        h.advance(10)
        await h.tick()
        with self.assertRaisesRegex(ValueError, "przywraca nastawy"):
            await h.co.async_set_mode("shadow")
        self.assertIs(h.store.saved["top_balance"]["return_to_ems"], False)
        self.assertEqual(h.current_calls()[-1], 0)

    async def test_automatic_completion_returns_to_normal_need_without_zero(self):
        h = await self.running_tariff_charge()
        await h.co.async_set_top_balance(True, 100, 56, 2)
        h.advance(10)
        await h.tick()
        self.assertIn("charge_confirmed_at", h.co._memory["top_balance"])
        h.advance(10)
        h.set("battery_power", -90, "W")
        await h.tick()
        for _ in range(5):
            h.advance(10)
            await h.tick()
        self.assertTrue(h.co.data["top_balance_completed"])
        self.assertEqual(h.co._memory["top_balance"], {})
        self.assertEqual(float(h.co._state("tou_soc_6").state), 75)
        self.assertTrue(all(value > 0 for value in h.current_calls()))

    async def test_stop_revalidates_ordinary_target_after_journal(self):
        h = await self.running_tariff_charge()
        await h.co.async_set_top_balance(True, 100, 56, 2)
        h.advance(10)
        await h.tick()
        # The target changes after the preparation is durable, before the
        # service call: do not send the obsolete live-return target.
        entity = h.co._sources["tou_soc_6"]
        def after_save():
            record = h.store.saved["ledger"].get(entity, {})
            if h.store.saved["top_balance"].get("enabled") is False and record.get("a") == 75:
                h.set("soc", 75, "%")
                h.store.on_save = None
        h.store.on_save = after_save
        first = len(h.calls)
        await h.co.async_set_top_balance(False)
        self.assertFalse(any(data.get("entity_id")==entity and data.get("value")==75
                             for _,_,data in h.calls[first:]))
        h.advance(10)
        await h.tick()
        self.assertEqual(h.current_calls()[-1], 0)

    async def test_slot_transition_restores_old_slot_before_arming_new_one(self):
        h = Harness(when=datetime(2026, 11, 10, 20, 58, tzinfo=TZ))
        h.set("tou_soc_5", 40, "%", attributes={"max": 100})
        h.set("tou_soc_6", 95, "%", attributes={"max": 100})
        h.active()
        await h.co.async_set_top_balance(True, 100, 56.0, 2.0)
        for _ in range(6):
            h.advance(10)
            await h.tick()
        self.assertEqual(h.co._state("tou_gc_5").state, "on")
        h.advance(60)
        for _ in range(10):
            h.advance(10)
            await h.tick()
        self.assertEqual(h.co._state("tou_gc_5").state, "off")
        self.assertEqual(float(h.co._state("tou_soc_5").state), 40)
        self.assertEqual(h.co._state("tou_gc_6").state, "on")
        self.assertEqual(float(h.co._state("tou_soc_6").state), 100)

    async def test_saved_session_survives_reload_and_finishes_below_soc_goal(self):
        h = self.prepare()
        await h.co.async_set_top_balance(True, 100, 56.0, 2.0)
        for _ in range(6):
            h.advance(10)
            await h.tick()

        h.set("battery_power", -160, "W")
        await h.tick()

        h.co = type(h.co)(h.hass, h.entry, store=h.store, clock=lambda: h.now,
                          statistics_provider=h.statistics)
        await h.co.async_initialize()
        self.assertTrue(h.co._memory["top_balance"]["enabled"])
        self.assertEqual(h.co._memory["top_balance"]["target"], 100)
        h.set("soc", 99.96, "%")
        await h.tick()
        self.assertTrue(h.co._memory["top_balance"]["enabled"])
        self.assertEqual(float(h.co._state("tou_soc_5").state), 100)

        h.set("soc", 97, "%")
        h.set("battery_power", 0, "W")
        expected_end = (h.now + timedelta(seconds=10)).isoformat(timespec="seconds")
        for _ in range(6):
            h.advance(10)
            await h.tick()
        self.assertEqual(h.co._memory["top_balance"], {})
        self.assertEqual(h.store.saved["top_balance_result"], {"completed": True, "ended_at": expected_end})
        self.assertEqual(float(h.co._state("tou_soc_5").state), 40)

    async def test_waits_for_next_slot_readback_without_discarding_intent(self):
        h = Harness(when=datetime(2026, 11, 10, 20, 58, tzinfo=TZ))
        h.set("tou_soc_5", 40, "%", attributes={"max": 100})
        h.set("tou_soc_6", 95, "%", attributes={"max": 100})
        h.active()
        await h.co.async_set_top_balance(True, 100, 56.0, 2.0)
        for _ in range(6):
            h.advance(10)
            await h.tick()
        h.set("tou_soc_6", "unavailable", "%", attributes={"max": 100})
        for _ in range(10):
            h.advance(10)
            await h.tick()
        self.assertEqual(float(h.co._state("tou_soc_5").state), 40)
        self.assertTrue(h.co._memory["top_balance"]["enabled"])
        self.assertEqual(h.co._memory["top_balance"]["slot"], 5)
        h.set("tou_soc_6", 95, "%", attributes={"max": 100})
        for _ in range(8):
            h.advance(10)
            await h.tick()
        self.assertEqual(h.co._memory["top_balance"]["slot"], 6)
        self.assertEqual(float(h.co._state("tou_soc_6").state), 100)

    async def test_voltage_ceiling_stops_grid_charge_without_finishing(self):
        h = self.prepare()
        h.set("tou_soc_5", 100, "%", attributes={"max": 100})
        h.set("tou_gc_5", "on")
        await h.co.async_set_top_balance(True, 100, 55.0, 3.0)
        self.assertGreater(h.current_calls()[-1], 0)
        h.advance(10)
        h.set("voltage", 55.0, "V")
        h.set("battery_power", 0, "W")
        await h.tick()
        self.assertEqual(h.current_calls()[-1], 0)
        self.assertEqual(h.co._state("tou_gc_5").state, "off")
        self.assertEqual(h.co.data["control"]["top_balance_phase"], "voltage_stopping")
        h.advance(10)
        await h.tick()
        self.assertEqual(h.co.data["control"]["top_balance_phase"], "voltage_limit")
        self.assertIs(h.co.data["control"]["grid_charge_enabled"], False)
        self.assertTrue(h.co._memory["top_balance"]["enabled"])

    async def test_configured_taper_ignores_discharge_and_completes_below_threshold(self):
        h = self.prepare()
        await h.co.async_set_top_balance(True, 100, 56.0, 3.0)
        for _ in range(6):
            h.advance(10)
            await h.tick()
        h.set("soc", 100, "%")
        for power in (0, -162, 75):
            h.set("battery_power", power, "W")
            await h.tick()
            self.assertTrue(h.co._memory["top_balance"]["enabled"])
        h.set("battery_power", -135, "W")
        for _ in range(6):
            h.advance(10)
            await h.tick()
        self.assertEqual(h.co._memory["top_balance"], {})
        self.assertTrue(h.co.data["top_balance_completed"])

    async def test_old_session_populates_list_only_if_list_has_never_been_saved(self):
        h = self.prepare()
        entity = "sensor.existing_module_current"
        h.set_entity(entity, 0, "A")
        await h.co.async_set_top_balance(True, 100, 56.0, 2.0, [entity])
        h.store.saved.pop("top_balance_modules")
        h.co = type(h.co)(h.hass, h.entry, store=h.store, clock=lambda: h.now,
                          statistics_provider=h.statistics)
        await h.co.async_initialize()
        self.assertEqual(h.co.top_balance_modules, [entity])
        await h.co.async_edit_top_balance_module(entity)
        h.co = type(h.co)(h.hass, h.entry, store=h.store, clock=lambda: h.now,
                          statistics_provider=h.statistics)
        await h.co.async_initialize()
        self.assertEqual(h.co.top_balance_modules, [])

    async def test_saved_modules_survive_reload_and_edits_do_not_change_active_session(self):
        h = self.prepare()
        first, second, replacement = "sensor.first_current", "sensor.second_current", "sensor.replacement_current"
        await h.co.async_edit_top_balance_module(entity=first)
        await h.co.async_edit_top_balance_module(entity=second)
        with self.assertRaisesRegex(ValueError, "już na liście"):
            await h.co.async_edit_top_balance_module(entity=second)
        h.co = type(h.co)(h.hass, h.entry, store=h.store, clock=lambda: h.now,
                          statistics_provider=h.statistics)
        await h.co.async_initialize()
        self.assertEqual(h.co.top_balance_modules, [first, second])
        h.active()
        for entity in (first, second):
            h.set_entity(entity, 0, "A")
        await h.co.async_set_top_balance(True, 100, 56.0, 2.0, use_saved_modules=True)
        await h.co.async_edit_top_balance_module(first, replacement)
        await h.co.async_edit_top_balance_module(second)
        self.assertEqual(h.co.top_balance_modules, [replacement])
        self.assertEqual(h.store.saved["top_balance"]["module_current_entities"], [first, second])
        self.assertEqual(h.store.saved["top_balance_modules"]["entities"], [replacement])

    async def test_start_accepts_stale_currents_with_nonzero_grid_setting(self):
        h = self.prepare()
        first, second = "sensor.idle_module", "sensor.active_module"
        for value, unit, attrs in [(24, "mA", {}), (24, "A", {"restored": True})]:
            h.set_entity(second, -0.114, "A", age=25)
            h.set_entity(first, value, unit, age=1222, attributes=attrs)
            with self.assertRaisesRegex(ValueError, "Brak prawidłowego odczytu"):
                await h.co.async_set_top_balance(True, 100, 56, 2, [first, second])
        self.assertFalse(h.calls)
        h.set_entity(first, 24, "A", age=128)
        h.set_entity(second, -18, "A", age=125)
        h.set("grid_current_number", 63, "A")
        await h.co.async_set_top_balance(True, 100, 56, 2, [first, second])
        self.assertTrue(h.co._memory["top_balance"]["enabled"])
        # Older startup readings cannot confirm charging or completion.
        self.assertIsNone(h.co._top_balance_module_currents([first, second], h.now))
        self.assertNotIn("charge_confirmed_at", h.co._memory["top_balance"])

    async def test_module_taper_requires_every_fresh_reading_strictly_below_threshold(self):
        h = self.prepare()
        modules = ["sensor.module_one_current", "sensor.module_two_current"]
        for entity in modules:
            h.set_entity(entity, 0, "A")
        await h.co.async_set_top_balance(True, 100, 56.0, 2.0, modules)
        self.assertNotIn("charge_confirmed_at", h.co._memory["top_balance"])
        await self.wait_for_charge_request(h)
        h.advance(10)
        h.set("battery_power", -320, "W")
        h.set_entity(modules[0], -3, "A")
        h.set_entity(modules[1], 3, "A")
        await h.tick()
        self.assertIn("charge_confirmed_at", h.co._memory["top_balance"])
        h.advance(10)
        h.set("battery_power", -185, "W")
        h.set_entity(modules[0], -1.9, "A")
        for value, age in [(2, 0), (1.9, 31), ("unavailable", 0)]:
            h.set_entity(modules[1], value, "A", age=age)
            await h.tick()
            self.assertTrue(h.co._memory["top_balance"]["enabled"])
        h.set_entity(modules[1], 1.9, "A")
        await h.tick()
        self.assertFalse(h.co._memory["top_balance"].get("enabled", False))

    async def test_voltage_limit_is_required_before_any_actuator_write(self):
        h = self.prepare()
        with self.assertRaisesRegex(ValueError, "maksymalne napięcie"):
            await h.co.async_set_top_balance(True, 100, None, 2.0)
        self.assertFalse(h.calls)

    async def test_real_taper_finishes_at_voltage_ceiling_in_both_topologies(self):
        for topology in ("load_only", "load_with_external_ct"):
            with self.subTest(topology=topology):
                if topology == "load_only":
                    h = self.prepare()
                else:
                    from test_ct_topology import ct_harness
                    h = ct_harness()
                    h.set("tou_soc_6", 40, "%", attributes={"max": 100})
                    await h.tick()  # Initialize the metering context before taking control.
                    h.active()
                await h.co.async_set_top_balance(True, 100, 55.2, 2.0)
                await self.wait_for_charge_request(h)
                h.advance(10)
                h.set("battery_power", -160, "W")
                await h.co._top_balance_tick(h.co._read_inputs(h.now), h.now)
                self.assertIn("charge_confirmed_at", h.co._memory["top_balance"])
                h.advance(10)
                h.set("soc", 97, "%")
                h.set("voltage", 55.2, "V")
                h.set("battery_power", 0, "W")
                await h.co._top_balance_tick(h.co._read_inputs(h.now), h.now)
                self.assertFalse(h.co._memory["top_balance"].get("enabled", False))
