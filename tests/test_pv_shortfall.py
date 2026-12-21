"""Synthetic measurements exercise detection and recovery without device writes."""
from datetime import datetime
import unittest

from test_runtime import Harness, TZ


class PVShortfallTests(unittest.TestCase):
    def setUp(self):
        self.h = Harness(when=datetime(2026, 11, 30, 11, 0, tzinfo=TZ))
        self.co = self.h.co

    def sample(self, power, *, unit="W", forecast=5, **kwargs):
        slot = int(self.h.now.timestamp() // 1800) * 1800
        self.co._memory["forecast_cache"][str(slot)] = {"p10": forecast / 2, "p50": forecast}
        self.h.set("pv_power", power, unit, **kwargs)
        return self.co._update_pv_shortfall(self.h.now)

    def active(self):
        return self.co._memory["pv_shortfall"].get("active", False)

    def test_last_valid_power_is_for_display_only(self):
        for power, unit, expected in ((0, "W", 0), (600, "W", .6), (1.2, "kW", 1.2)):
            sample = self.sample(power, age=120, unit=unit)
            self.assertIsNone(sample["actual_kw"])
            self.assertEqual(sample["last_kw"], expected)
            self.assertEqual(datetime.fromisoformat(sample["last_at"]).timestamp(), self.h.now.timestamp()-120)
            self.assertFalse(sample["below_threshold"])
            self.assertFalse(sample["recovery_threshold_met"])
        for invalid in (self.sample("unavailable"), self.sample(0, age=-15),
                        self.sample(0, age=120, attributes={"restored": True}), self.sample(0, unit="A")):
            self.assertNotIn("last_kw", invalid)
        self.assertNotIn("last_kw", self.sample(0, age=90))

    def test_detection_night_retention_and_daylight_recovery(self):
        for _ in range(30):
            self.sample(0)
            self.h.advance(60)
        self.assertFalse(self.active())
        self.sample(0)
        self.assertTrue(self.active())
        self.assertEqual(self.co._plan_due, 0)
        self.h.advance(12 * 3600)
        self.h.set_entity("sun.sun", "below_horizon")
        night = self.sample(0, forecast=0)
        self.assertTrue(self.active())
        self.assertTrue(night["night"])
        self.assertEqual(night["actual_kw"], 0)
        self.assertEqual(night["expected_kw"], 0)
        self.assertFalse(night["significant"])
        self.h.advance(12 * 3600)
        self.h.set_entity("sun.sun", "above_horizon")
        for _ in range(31):
            self.sample(2, unit="kW")
            self.h.advance(60)
        self.assertFalse(self.active())
        self.assertEqual(self.h.calls, [])

    def test_sun_below_horizon_prevents_false_shortfall_even_with_positive_forecast(self):
        self.h.set_entity("sun.sun", "below_horizon")
        for _ in range(31):
            comparison = self.sample(0, forecast=5)
            self.h.advance(60)
        self.assertTrue(comparison["night"])
        self.assertEqual(comparison["expected_kw"], 5)
        self.assertEqual(comparison["actual_kw"], 0)
        self.assertFalse(self.active())

    def test_exposes_both_source_forecasts_and_compares_p50_with_fresh_measurement(self):
        self.co._memory["plan"] = {"quality": "valid", "pv_shortfall": True, "rows": [{"pv_kw": 0.0}]}
        comparison = self.sample(250, forecast=5)
        self.assertEqual(comparison["actual_kw"], .25)
        self.assertEqual(comparison["expected_p10_kw"], 2.5)
        self.assertEqual(comparison["expected_kw"], 5)
        self.assertTrue(comparison["below_threshold"])
        low_power = self.sample(.04, unit="kW", forecast=.1)
        self.assertEqual(low_power["actual_kw"], .04)
        self.assertFalse(low_power["significant"])
        stale = self.sample(250, forecast=5, age=120)
        self.assertIsNone(stale["actual_kw"])
        self.assertEqual(stale["expected_p10_kw"], 2.5)
        self.assertEqual(stale["expected_kw"], 5)
        self.assertFalse(stale["below_threshold"])
        self.h.advance(1800)
        self.h.set("pv_power", 0, "W")
        next_interval = self.co._update_pv_shortfall(self.h.now)
        self.assertIsNone(next_interval["expected_kw"])
        self.assertIsNone(next_interval["expected_p10_kw"])
        self.assertEqual(next_interval["actual_kw"], 0)

    def test_gaps_restored_and_stale_zero_cannot_complete_evidence(self):
        for _ in range(29):
            self.sample(0)
            self.h.advance(60)
        self.sample(0, attributes={"restored": True})
        self.h.advance(120)
        self.sample(0, age=120)
        self.h.advance(60)
        self.sample(0)
        self.assertFalse(self.active())

    def test_specific_profile_compares_against_installed_capacity(self):
        self.co._options.update(pv_forecast_mode="specific_profile", pv_forecast_reference_kwp=10)
        for _ in range(31):
            comparison = self.sample(800)
            self.h.advance(60)
        self.assertTrue(self.active())
        self.assertEqual(comparison["expected_kw"], 10)
        self.assertEqual(comparison["expected_p10_kw"], 5)
        self.assertEqual(comparison["actual_kw"], .8)
        self.co._sources["pv_power"] = "sensor.different_inverter"
        self.co._update_pv_shortfall(self.h.now)
        self.assertFalse(self.active())
