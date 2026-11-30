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
        self.co._update_pv_shortfall(self.h.now)

    def active(self):
        return self.co._memory["pv_shortfall"].get("active", False)

    def test_detection_night_retention_and_daylight_recovery(self):
        for _ in range(30):
            self.sample(0)
            self.h.advance(60)
        self.assertFalse(self.active())
        self.sample(0)
        self.assertTrue(self.active())
        self.assertEqual(self.co._plan_due, 0)
        self.h.advance(12 * 3600)
        self.sample(0, forecast=0)
        self.assertTrue(self.active())
        self.h.advance(12 * 3600)
        for _ in range(31):
            self.sample(2, unit="kW")
            self.h.advance(60)
        self.assertFalse(self.active())
        self.assertEqual(self.h.calls, [])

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
            self.sample(800)
            self.h.advance(60)
        self.assertTrue(self.active())
        self.co._sources["pv_power"] = "sensor.different_inverter"
        self.co._update_pv_shortfall(self.h.now)
        self.assertFalse(self.active())
