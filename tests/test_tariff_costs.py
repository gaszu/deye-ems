from datetime import datetime
import unittest

from pathlib import Path
from unittest.mock import patch
from types import ModuleType
import runpy
import sys

from test_installable import CALENDAR

package = ModuleType("offline_costs")
with patch.dict(sys.modules, {"offline_costs": package, "offline_costs.tariff_calendar": CALENDAR}):
    module = runpy.run_path(
        str(Path(__file__).parents[1] / "custom_components/deye_ems/tariff_costs.py"),
        run_name="offline_costs.tariff_costs")
billing_zone, compare_import = module["billing_zone"], module["compare_import"]
WARSAW = CALENDAR.WARSAW


class TariffCosts(unittest.TestCase):
    def test_bill_calendar_differs_from_ems_on_weekends(self):
        saturday = datetime(2026, 12, 12, 18, tzinfo=WARSAW)
        self.assertEqual(["high", "low", "low"],
                         [billing_zone(tariff, saturday) for tariff in ("G12", "G12w", "G13")])

    def test_same_import_for_every_tariff_and_gap_is_not_priced(self):
        rates = {"G11": {"flat": 1}, "G12": {"low": 0.5, "high": 1.5},
                 "G12w": {"low": 0.5, "high": 1.5},
                 "G13": {"low": 0.5, "morning": 2, "evening": 3}}
        now = datetime(2026, 12, 11, 19, 30, tzinfo=WARSAW)
        start = datetime(2026, 12, 11, 15, tzinfo=WARSAW).timestamp()
        rows = [{"start": start + hour*3600, "sum": total}
                for hour, total in ((0, 10), (1, 13), (3, 21))]
        result = compare_import(rows, rates, now, "local")["month"]
        self.assertEqual(result["hours"], 1)
        self.assertEqual(result["kwh"], 3)
        self.assertEqual(result["costs"]["G13"], 9)
        self.assertEqual(result["savings"]["G11"], -6)
