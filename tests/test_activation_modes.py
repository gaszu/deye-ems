"""Activation reports actual mapped mode mismatches without changing hardware."""
import unittest
from test_runtime import Harness, SOURCES


class ActivationModes(unittest.IsolatedAsyncioTestCase):
    async def test_each_unrepairable_mode_names_entity_actual_and_expected(self):
        # Unavailable switch and selectors without a supported option remain blockers.
        cases = (("tou_enabled", "unavailable", "on"),
                 ("energy_priority", "Battery First", "Load First"),
                 ("work_mode", "Selling First", "Zero Export To Load"))
        for key, actual, expected in cases:
            with self.subTest(key=key):
                h = Harness()
                h.set(key, actual)
                with self.assertRaises(ValueError) as error:
                    await h.co.async_set_mode("active")
                message = str(error.exception)
                self.assertIn(SOURCES[key], message)
                self.assertIn(f"odczyt [{actual}]", message)
                self.assertIn(f"wymagane [{expected}]", message)
                self.assertEqual(h.co.mode, "shadow")
                self.assertEqual(h.calls, [])

    def test_missing_restored_and_unavailable_are_distinguished_and_all_reported(self):
        h = Harness()
        del h.states[SOURCES["work_mode"]]
        h.set("tou_enabled", "on", attributes={"restored": True})
        h.set("energy_priority", "unavailable")
        issues = h.co._hardware_mode_issues()
        self.assertEqual(len(issues), 3)
        self.assertIn("brak encji", issues[2])
        self.assertIn("stan odtworzony", issues[0])
        self.assertIn("unavailable", issues[1])
        self.assertFalse(h.co._hardware_modes_ok())
        self.assertEqual(h.calls, [])

    def test_other_instance_mappings_are_used_instead_of_default_entity_ids(self):
        h = Harness(initial={"sources": {"work_mode": "select.second_inverter_mode"}})
        h.set("work_mode", "Selling First")
        message = h.co._hardware_mode_issues()[0]
        self.assertIn("select.second_inverter_mode", message)
        self.assertNotIn(SOURCES["work_mode"], message)

    async def test_solar_sell_off_allows_activation_without_enabling_export(self):
        h = Harness()
        h.set("solar_sell", "off")
        await h.co.async_set_mode("active")
        self.assertEqual(h.co.mode, "active")
        self.assertTrue(h.co._hardware_modes_ok())
        self.assertEqual(h.co._state("solar_sell").state, "off")
        entities = [data["entity_id"] for _, _, data in h.calls]
        self.assertIn(SOURCES["grid_current_number"], entities)
        self.assertNotIn(SOURCES["solar_sell"], entities)

    async def test_solar_sell_notice_survives_reload_until_confirmed_on(self):
        h = Harness()
        h.set("solar_sell", "off")
        self.assertTrue(h.co._update_solar_sell_notice())
        await h.co._save()
        h.co._memory["solar_sell_notice"] = {}
        h.set("solar_sell", "unavailable")
        await h.co.async_initialize()
        self.assertFalse(h.co._update_solar_sell_notice())
        self.assertTrue(h.co._memory["solar_sell_notice"]["off"])
        h.set("solar_sell", "on", attributes={"restored": True})
        self.assertFalse(h.co._update_solar_sell_notice())
        self.assertTrue(h.co._memory["solar_sell_notice"]["off"])
        h.set("solar_sell", "on")
        self.assertTrue(h.co._update_solar_sell_notice())
        self.assertFalse(h.co._memory["solar_sell_notice"]["off"])

    def test_matching_modes_have_no_issues(self):
        h = Harness()
        self.assertEqual(h.co._hardware_mode_issues(), [])
        self.assertTrue(h.co._hardware_modes_ok())
