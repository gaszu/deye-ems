"""Conservative summer PV allocation: synthetic forecasts, never live writes."""
from datetime import datetime
import unittest
from zoneinfo import ZoneInfo
from test_planner import fixture, plan_energy


def summer_case(*, soc=50, load=.8, pv=10, target=40, export_limit=5, capacity=20):
    inputs = fixture(now="2026-07-10T09:00:00+02:00", soc=soc, load=load)
    inputs["config"].update(summer_period=True, summer_morning_soc_percent=target,
        minimum_soc_percent=20, minimum_soc_lower_bound=20, capacity_kwh=capacity,
        grid_export_max_kw=export_limit)
    for row in inputs["forecast"]:
        hour = datetime.fromisoformat(row["timestamp"]).astimezone(ZoneInfo("Europe/Warsaw")).hour
        p50 = pv if 9 <= hour < 18 else 1 if 6 <= hour < 9 else 0
        row.update(pv_p50_kw=p50, pv_p10_kw=p50 * .8)
    return inputs


class SummerStrategyTests(unittest.TestCase):
    def test_sunny_day_captures_clipping_instead_of_displacing_export(self):
        plan = plan_energy(summer_case())["summer_strategy"]
        self.assertEqual(plan["status"], "ready")
        self.assertEqual(plan["mode"], "simulation")
        self.assertEqual(plan["morning_deadline"], "2026-07-11T06:00:00+02:00")
        self.assertGreaterEqual(plan["p10"]["morning_soc_percent"], 40)
        for q in ("p10", "p50"):
            self.assertEqual(plan[q]["import_kwh"], 0)
            self.assertEqual(plan[q]["grid_charge_kwh"], 0)
            self.assertGreater(plan[q]["export_kwh"], plan["baseline_"+q]["export_kwh"])
            self.assertLess(plan[q]["curtailed_kwh"], plan["baseline_"+q]["curtailed_kwh"])

    def test_cloudy_day_keeps_all_pv_and_does_not_invent_zero_import(self):
        plan = plan_energy(summer_case(soc=30, load=2, pv=2))["summer_strategy"]
        self.assertEqual(plan["status"], "reserve_priority")
        self.assertIsNone(plan["recommended_pv_charge_kw"])
        self.assertEqual(plan["p10"], plan["baseline_p10"])
        self.assertGreater(plan["p10"]["import_kwh"], 0)
        self.assertEqual(plan["p10"]["grid_charge_kwh"], 0)
        self.assertFalse(plan["target_reachable_p10"])

    def test_configured_target_is_not_a_new_safety_floor(self):
        inputs = summer_case(target=5)
        result = plan_energy(inputs)
        plan = result["summer_strategy"]
        self.assertEqual(plan["configured_morning_soc_percent"], 5)
        self.assertEqual(plan["effective_morning_soc_percent"], 20)
        self.assertEqual(plan["reserve_soc_percent"], 20)
        self.assertGreaterEqual(plan["p10"]["minimum_soc_percent"], 20)
        high = plan_energy(summer_case(target=90))["summer_strategy"]
        self.assertEqual(high["status"], "reserve_priority")
        self.assertEqual(high["effective_morning_soc_percent"], 90)
        self.assertFalse(high["target_reachable_p10"])
        self.assertEqual(high["p10"]["grid_charge_kwh"], 0)

    def test_no_battery_export_and_conservation(self):
        config = summer_case()
        r = plan_energy(config)["summer_strategy"]
        for row in r["rows"]:
            self.assertGreaterEqual(row["grid_export_kw"], 0)
            self.assertLessEqual(row["grid_export_kw"], 5)
            if row["battery_discharge_kw"] > 0:
                self.assertEqual(row["grid_export_kw"], 0)
            pv = row["pv_kw"]
            served = min(row["load_kw"], pv * .96, 12.)
            self.assertAlmostEqual(pv, served/.96 + row["pv_charge_kw"] +
                                   row["grid_export_kw"]/.96 + row["curtailed_kw"])

    def test_dawn_not_invented_for_flat_or_missing_forecast(self):
        inputs = summer_case()
        for row in inputs["forecast"]:
            row.update(pv_p50_kw=2, pv_p10_kw=1)
        plan = plan_energy(inputs)["summer_strategy"]
        self.assertEqual(plan["status"], "unavailable")
        self.assertEqual(plan["reason"], "summer_dawn_not_confirmed")
        self.assertNotIn("recommended_pv_charge_kw", plan)
        inputs["forecast"] = []
        fallback = plan_energy(inputs)
        self.assertEqual(fallback["quality"], "invalid")
        self.assertTrue(all(x["soc_percent"] == 20 for x in fallback["targets"].values()))

    def test_strategy_only_applies_in_full_summer_period(self):
        inputs = summer_case()
        inputs["config"]["winter_share"] = .1
        self.assertIsNone(plan_energy(inputs)["summer_strategy"])
        inputs["config"]["winter_share"] = 0
        inputs["config"]["summer_period"] = False
        self.assertIsNone(plan_energy(inputs)["summer_strategy"])

    def test_real_operator_calendar_uses_the_same_strategy(self):
        from test_tariff_runtime import PLAN, options
        inputs = summer_case()
        inputs["config"].update(options("tauron_g13_2026"))
        plan = PLAN(inputs)
        self.assertEqual(plan["quality"], "valid")
        strategy = plan["summer_strategy"]
        self.assertEqual(strategy["status"], "ready")
        self.assertEqual(strategy["p10"]["import_kwh"], 0)
        self.assertGreater(strategy["p50"]["export_kwh"], strategy["baseline_p50"]["export_kwh"])
        inputs["forecast"] = []
        fallback = PLAN(inputs)
        self.assertEqual(fallback["quality"], "invalid")
        self.assertTrue(all(x["soc_percent"] == 20 for x in fallback["targets"].values()))

    def test_partial_interval_and_editable_target(self):
        inputs = summer_case(pv=4, export_limit=9, target=40, soc=80, load=.3)
        low = plan_energy(inputs)["summer_strategy"]
        inputs["config"]["summer_morning_soc_percent"] = 70
        high = plan_energy(inputs)["summer_strategy"]
        self.assertNotEqual(low["effective_morning_soc_percent"], high["effective_morning_soc_percent"])
        self.assertGreaterEqual(high["p50"]["morning_soc_percent"], low["p50"]["morning_soc_percent"])
        inputs["now"] = "2026-07-10T09:15:00+02:00"
        partial = plan_energy(inputs)["summer_strategy"]
        self.assertEqual(partial["rows"][0]["duration_h"], .25)


if __name__ == "__main__":
    unittest.main()
