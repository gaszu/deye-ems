"""Calendar renewal regression: forecast and actual eligibility cross New Year offline."""
from datetime import datetime
import unittest

from test_tariff_runtime import PLAN, GLOBALS, request, options, Harness, TZ
from test_tariff_catalog import context, preview, CAL

RENEWED = tuple("tauron_" + name + "_2026" for name in
                ("g11", "g12", "g12w", "g13", "g12as", "g13s"))
BASES = ("local", "fixed_cet")
BOUNDARIES = ("2026-12-30T23:00:00+00:00", "2026-12-30T23:30:00+00:00",
              "2026-12-31T22:59:00+00:00", "2026-12-31T23:00:00+00:00")


class TariffRolloverTests(unittest.TestCase):
    def test_forecast_and_current_calendar_valid_across_both_cutovers(self):
        # The planner looks ahead 48 half-hours, so its first affected refresh
        # precedes the runtime validity boundary by almost a day.
        for profile in RENEWED:
            for basis in BASES:
                for now in BOUNDARIES:
                    with self.subTest(profile=profile, basis=basis, now=now):
                        data = request(now=now, profile=profile, soc=60, load=.8, pv=.1)
                        data["config"].update(options(profile, basis))
                        plan = PLAN(data)
                        self.assertEqual(plan["quality"], "valid", plan.get("reason"))
                        self.assertTrue(plan["rows"])
                        self.assertTrue(context(now, profile, tariff_clock_basis=basis)["valid"])
                        program = GLOBALS["physical_tariff_tou"](datetime.fromisoformat(now), options(profile,basis))
                        self.assertTrue(program["valid"], program)
                        self.assertEqual(len(program["rows"]), 6)

    def test_charging_continues_across_midnight_without_changing_g13_target_window(self):
        for basis in BASES:
            h = Harness(when=datetime(2026, 12, 31, 23, 59, tzinfo=TZ),
                        options=options("tauron_g13_2026", basis))
            before = h.co._window(h.now)
            after = h.co._window(datetime(2027, 1, 1, 0, 0, tzinfo=TZ))
            self.assertTrue(before[1])
            self.assertTrue(after[1])
            self.assertEqual(before[3], after[3])
            self.assertEqual(after[3], datetime(2027, 1, 1, 7, tzinfo=TZ))
            self.assertEqual(h.calls, [])

    def test_g13_every_day_control_and_g12w_holiday_overlay(self):
        for basis in BASES:
            for day in ("2027-01-01", "2027-01-02", "2027-01-03", "2027-01-04"):
                for hour, allowed in ((6,True),(7,False),(13,True),(16,False),(21,True)):
                    with self.subTest(basis=basis, day=day, hour=hour):
                        stamp = f"{day}T{hour:02d}:00:00+01:00"
                        self.assertEqual(preview(stamp,"tauron_g13_2026",basis)["current_interval"]["grid_charge_allowed"], allowed)
                        self.assertEqual(len(CAL.stable_tou_template(datetime.fromisoformat(stamp),"tauron_g13_2026",basis)["rows"]),6)
                stamp=f"{day}T08:00:00+01:00"
                self.assertEqual(preview(stamp,"tauron_g12w_2026",basis)["current_interval"]["grid_charge_allowed"],day!="2027-01-04")

    def test_renewal_does_not_remove_expiry_or_extend_unverified_profiles(self):
        for basis in BASES:
            for profile in RENEWED:
                invalid = context("2028-01-01T00:00:00+01:00",profile,tariff_clock_basis=basis)
                self.assertEqual(invalid["issue"], "tariff_outside_validity")
                self.assertIsNone(invalid["charge_window"])
            for profile in ("energa_g12_2026", "enea_g12w_2026", "pge_g11_2026", "pge_ek_g12_2026"):
                self.assertEqual(context("2027-01-01T00:00:00+01:00",profile,tariff_clock_basis=basis)["issue"],
                                 "tariff_outside_validity")
