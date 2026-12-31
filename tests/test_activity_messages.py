"""Display-only G13 regression with the actual calendar, simulator and coordinator."""
from copy import deepcopy
from datetime import datetime, timedelta
import unittest

from test_tariff_runtime import Harness, PLAN, TZ, options, request, runtime


async def morning():
    profile="tauron_g13_2026"
    h=Harness(when=datetime(2026,12,30,8,45,tzinfo=TZ),options={**options(profile),"grid_max_soc_percent":85,"winter_weather_soc_percent":85})
    for row in h.co._tou_program(h.now)["rows"]:
        i=row["slot"]
        h.set(f"tou_time_{i}",row["time"])
        h.set(f"tou_gc_{i}","on" if row["grid_charge_allowed"] else "off")
    h.set("soc",78,"%")
    h.set("battery_power",2410,"W")
    for name,power in [("load",2325),("grid",13)]:
        h.set(name+"_power",power,"W")
        for i in range(1,4):
            h.set(f"{name}_l{i}_power",power//3,"W")
    h.active()
    value=request(h.now.isoformat(),profile,soc=78,load=2.41)
    value["config"].update(pv_forecast_reference_kwp=None,grid_max_soc_percent=85,winter_weather_soc_percent=85)
    plan=PLAN(value)
    h.co._memory["plan"]=plan
    h.co._accept_targets(plan,h.now)
    d=await h.tick()
    return h, plan, d


class ActivityTests(unittest.IsolatedAsyncioTestCase):
    async def test_live_g13_and_missing_plan(self):
        h, plan, data = await morning()
        self.assertEqual(data["control"]["current_hold_reason"], "tariff_window_closed")
        self.assertEqual(data["runtime_activity"], "Dom zasilany z magazynu. Planowane ładowanie z sieci od 13:00, do 85% SoC.")
        self.assertEqual(next(iter(plan["targets"].values()))["deadline"][11:16], "16:00")
        before = deepcopy(plan)
        for changes in ({"rows": []}, {"targets": {}}, {"quality": "invalid"},
                        {"generated_at": (h.now - timedelta(seconds=301)).isoformat()},
                        {"rows": [dict(r, grid_charge_kw=0) for r in plan["rows"]]},
                        {"rows": [dict(r, protected=True) for r in plan["rows"]]}):
            self.assertIsNone(h.co._activity_charge({**plan, **changes}, h.now))
        self.assertEqual(plan, before)
        h.co._memory["plan"] = {}
        self.assertEqual((await h.tick())["runtime_activity"], "Dom zasilany z magazynu.")

    async def test_no_false_discharge_or_announcement_on_lost_telemetry(self):
        h, _, data = await morning()
        for patch in (dict(battery_power=0), dict(battery_power=-500), dict(grid_power=-300),
                      dict(load_power=None), dict(grid_power=2400), dict(battery_power=None)):
            activity = runtime.runtime_activity("active", data["control"], {**data["inputs"], **patch})
            self.assertNotIn("zasilany z magazynu", activity)
        h.set("battery_power", 2410, "W", age=100)
        activity = (await h.tick())["runtime_activity"]
        self.assertNotIn("zasilany z magazynu", activity)
        self.assertNotIn("Planowane ładowanie", activity)

    async def test_slot_and_protection_take_precedence(self):
        _, _, data = await morning()
        for patch, expected in (({"g11_slot": dict(slot=2, grid_charge_allowed=False, soc=40)}, "G11 · slot 2"),
                                ({"runtime_reason": "invalid_tou_clock_readback"}, "wstrzymane"),
                                ({"top_balance_phase": "waiting_for_zero"}, "TOP BALANCE")):
            activity = runtime.runtime_activity("active", {**data["control"], **patch}, data["inputs"],
                                                next_charge=("13:00", 85))
            self.assertIn(expected, activity)
            self.assertNotIn("Planowane ładowanie", activity)
