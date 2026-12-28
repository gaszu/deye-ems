import unittest
from unittest.mock import AsyncMock

from test_runtime import Harness


class StartupControl(unittest.IsolatedAsyncioTestCase):
    async def test_pv_source_upgrade_keeps_saved_mode_but_real_mapping_change_stops(self):
        for includes_pv in (False, True):
            with self.subTest(includes_pv=includes_pv):
                h = Harness()
                sources = dict(h.co._sources)
                if includes_pv:
                    sources["pv_power"] = "sensor.previous_pv_power"
                else:
                    sources.pop("pv_power")
                context = {"topology": "load_only", "sources": sources,
                           "combined_output_limit_kw": h.co._options["combined_output_limit_kw"]}
                h.store.saved = {"mode": "active", "metering_context": context}
                h.co._run_driver = AsyncMock()
                await h.co.async_initialize()
                await h.co.async_request_refresh()
                self.assertEqual(h.co.mode, "active")
                self.assertTrue(h.co.data["owner"]["active"])
                self.assertNotIn("pv_power", h.co._memory["metering_context"]["sources"])
                h.co._sources["grid_current_number"] = "number.other_grid_current"
                await h.co.async_request_refresh()
                self.assertEqual(h.co.mode, "shadow")
                self.assertFalse(h.co.data["owner"]["active"])

    async def test_saved_active_waits_without_writes_then_recovers_automatically(self):
        h = Harness()
        h.store.saved = {"mode": "active"}
        h.set("voltage", "unavailable", "V")
        h.co._run_driver = AsyncMock()
        await h.co.async_initialize()
        await h.co.async_request_refresh()
        self.assertEqual(h.co.mode, "active")
        self.assertEqual(h.store.saved["mode"], "active")
        self.assertFalse(h.co.data["owner"]["active"])
        self.assertEqual(h.co.data["status"], "waiting_for_startup_control")
        self.assertTrue(h.co.data["startup_control_issue"])
        self.assertFalse(await h.co._service(h.co._sources["grid_current_number"], "set_value", 10))
        self.assertEqual(h.calls, [])
        h.co._run_driver.assert_not_awaited()

        h.set("voltage", 54, "V")
        await h.co.async_request_refresh()
        self.assertEqual(h.co.mode, "active")
        self.assertTrue(h.co.data["owner"]["active"])
        self.assertIsNone(h.co.data["startup_control_issue"])
        h.co._run_driver.assert_awaited_once()

    async def test_manual_stop_cancels_startup_resume_and_survives_restart(self):
        h = Harness()
        h.store.saved = {"mode": "active"}
        h.set("voltage", "unavailable", "V")
        await h.co.async_initialize()
        await h.co.async_set_mode("shadow")
        h.set("voltage", 54, "V")
        await h.co.async_initialize()
        await h.co.async_request_refresh()
        self.assertEqual(h.co.mode, "shadow")
        self.assertEqual(h.store.saved["mode"], "shadow")
        self.assertFalse(h.co.data["owner"]["active"])
        self.assertEqual(h.calls, [])

    async def test_restart_during_edit_recovers_intent_but_waits_for_fresh_measurement(self):
        old = Harness()
        old.active()
        await old.co.async_set_mode("shadow", activation_guard=lambda: True)
        self.assertEqual(old.store.saved["mode"], "shadow")
        self.assertEqual(old.store.saved["mode_intent"]["reason"], "configuration_pause")
        self.assertEqual(old.store.saved["mode_intent"]["requested"], "active")
        h = Harness()
        h.store.saved = old.store.saved
        h.set("voltage", "unavailable", "V")
        h.co._run_driver = AsyncMock()
        await h.co.async_initialize()
        await h.co.async_request_refresh()
        self.assertEqual(h.co.mode, "active")
        self.assertFalse(h.co.data["owner"]["active"])
        self.assertEqual(h.co.data["status"], "waiting_for_startup_control")
        self.assertEqual(h.co.data["mode_history"][-1]["reason"], "startup_preflight_blocked")
        self.assertIn("at", h.co.data["mode_history"][-1])
        self.assertEqual(h.calls, [])
        h.co._run_driver.assert_not_awaited()
        h.set("voltage", 54, "V")
        await h.co.async_request_refresh()
        self.assertTrue(h.co.data["owner"]["active"])
        self.assertEqual(h.co.data["mode_history"][-1]["reason"], "startup_preflight_ready")
        h.co._run_driver.assert_awaited_once()

    async def test_stop_during_edit_persists_across_restart(self):
        old = Harness()
        old.active()
        await old.co.async_set_mode("shadow", activation_guard=lambda: True)
        await old.co.async_set_mode("shadow")
        h = Harness()
        h.store.saved = old.store.saved
        h.co._run_driver = AsyncMock()
        await h.co.async_initialize()
        await h.co.async_request_refresh()
        self.assertEqual(h.co.mode, "shadow")
        self.assertFalse(h.co.auto_resume_requested)
        self.assertEqual(h.co.data["mode_intent"]["reason"], "manual_stop")
        self.assertEqual(h.calls, [])
        h.co._run_driver.assert_not_awaited()

    async def test_conflict_on_paused_restart_never_reacquires_when_owner_disappears(self):
        from test_runtime import OWNERS
        old = Harness()
        old.active()
        await old.co.async_set_mode("shadow", activation_guard=lambda: True)
        h = Harness()
        h.store.saved = old.store.saved
        h.set_entity(OWNERS[0], "on")
        h.co._run_driver = AsyncMock()
        await h.co.async_initialize()
        await h.co.async_request_refresh()
        self.assertEqual(h.co.mode, "shadow")
        self.assertEqual(h.co.data["mode_intent"]["reason"], "ownership_conflict")
        h.set_entity(OWNERS[0], "off")
        await h.co.async_request_refresh()
        self.assertEqual(h.co.mode, "shadow")
        h.co._run_driver.assert_not_awaited()
        self.assertEqual(h.calls, [])

    async def test_terminal_activation_refusal_cannot_be_reawakened_by_restart(self):
        old = Harness()
        old.active()
        await old.co.async_set_mode("shadow", activation_guard=lambda: True)
        await old.co.async_record_activation_block("configuration_hardware", activation_guard=lambda: True)
        h = Harness()
        h.store.saved = old.store.saved
        h.co._run_driver = AsyncMock()
        await h.co.async_initialize()
        await h.co.async_request_refresh()
        self.assertEqual(h.co.mode, "shadow")
        self.assertEqual(h.co.data["mode_intent"]["reason"], "activation_blocked")
        self.assertEqual(h.calls, [])
        h.co._run_driver.assert_not_awaited()

    async def test_compatible_legacy_context_metadata_rechecks_guard_only(self):
        h = Harness()
        h.co._run_driver = AsyncMock()
        await h.co.async_request_refresh()
        h.active()
        h.co._memory["metering_context"]["retired_metadata"] = True
        h.set("voltage", "unavailable", "V")
        await h.co.async_request_refresh()
        self.assertEqual(h.co.mode, "active")
        self.assertFalse(h.co.data["owner"]["active"])
        self.assertEqual(h.co.data["mode_intent"]["reason"], "metering_context_recheck")
        self.assertEqual(h.calls, [])
        h.co._run_driver.assert_not_awaited()

    async def test_cancelled_reload_ticket_overrides_old_edit_intent(self):
        old = Harness()
        old.active()
        await old.co.async_set_mode("shadow", activation_guard=lambda: True)
        h = Harness()
        h.store.saved = old.store.saved
        h.co._post_save_status = lambda: {"status": "cancelled", "reason": "activation_cancelled"}
        await h.co.async_initialize()
        self.assertEqual(h.co.mode, "shadow")
        self.assertEqual(h.store.saved["mode_intent"]["reason"], "manual_stop")
        self.assertEqual(h.calls, [])
