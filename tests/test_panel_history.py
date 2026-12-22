"""Check that independent history entities read the panel's rolling snapshot."""

from datetime import datetime, timezone
from types import SimpleNamespace
import unittest

from test_installable import load


class Entity:
    def __init__(self, coordinator, entry, key, name):
        self.coordinator, self.key = coordinator, key

    @property
    def snapshot(self):
        return self.coordinator.data


MODULE = load("panel_history.py", {"DeyeEMSEntity": Entity, "SensorEntity": object,
                                   "datetime": datetime, "timezone": timezone})


class PanelHistoryTests(unittest.TestCase):
    def test_solcast_saved_settings_do_not_imply_a_live_fetch(self):
        stamp = "2026-12-22T01:00:00+01:00"
        api = {"api_configured": True, "api_enabled": True, "status": "cached",
               "forecast_summary": {"source_updated_at": stamp}}
        co = SimpleNamespace(data={"solcast": api})
        sensors = {s.key: s for s in MODULE["build_history_entities"](co, object())}
        self.assertEqual(sensors["solcast_setup"].native_value, "Pobieranie włączone")
        self.assertEqual(sensors["solcast_source_updated"].native_value, datetime.fromisoformat(stamp))
        self.assertEqual(sensors["solcast_feed"].native_value, "Z ostatniego pobrania")
        api.update(api_enabled=False, status="ha_entities", forecast_summary={})
        self.assertEqual(sensors["solcast_setup"].native_value, "Pobieranie wyłączone")
        self.assertEqual(sensors["solcast_feed"].native_value, "Encje Home Assistanta")
        self.assertIsNone(sensors["solcast_source_updated"].native_value)

    def test_source_settings_have_distinct_histories_for_applied_values(self):
        co = SimpleNamespace(data={"panel_configuration": {"entity_prefix": "test_", "battery_source_profile": "yambms"}})
        sensors = {s.key: s for s in MODULE["build_history_entities"](co, object())}
        self.assertEqual(sensors["entity_prefix"].native_value, "test_")
        self.assertEqual(sensors["battery_source_profile"].native_value, "YamBMS")
        co.data["panel_configuration"]["battery_source_profile"] = "manual"
        self.assertEqual(sensors["battery_source_profile"].native_value, "Ręczne przypisanie")

    def test_automatic_tariff_costs_and_tou_hours_have_separate_histories(self):
        co = SimpleNamespace(data={"physical_tou": {"valid": True, "template_season": "winter"}},
                             tariff_cost_history={"month": {"kwh": 30, "hours": 3, "expected_hours": 7,
                                "costs": {"G13": 25.56, "G11": 40, "G12": 0},
                                "savings": {"G11": 14.44, "G12": -25.56}}})
        sensors = {s.key: s for s in MODULE["build_history_entities"](co, object())}
        self.assertEqual(sensors["tou_period"].native_value, "Godziny zimowe")
        co.data["physical_tou"]["template_season"] = "summer"
        self.assertEqual(sensors["tou_period"].native_value, "Godziny letnie")
        self.assertEqual(sensors["tariff_cost_month_cost_G13"].native_value, 25.56)
        self.assertEqual(sensors["tariff_cost_month_diff_G11"].native_value, 14.44)
        self.assertEqual(sensors["tariff_cost_month_pct_G11"].native_value, 36.1)
        self.assertIsNone(sensors["tariff_cost_month_pct_G12"].native_value)
        self.assertIsNone(sensors["tariff_cost_year_kwh"].native_value)

    def test_forecast_cells_use_distinct_columns_and_the_visible_row_order(self):
        now = datetime(2026, 11, 28, 15, tzinfo=timezone.utc)
        coordinator = SimpleNamespace(data={"plan": {"rows": [
            {"timestamp": now.isoformat(), "pv_kw": 1.5, "load_kw": 3.2},
            {"pv_kw": 9}, {"pv_kw": 2.5}]}})
        entities = {item.key: item for item in MODULE["build_history_entities"](coordinator, object())}
        self.assertEqual(entities["forecast_0_timestamp"].native_value, now)
        self.assertEqual(entities["forecast_0_pv_kw"].native_value, 1.5)
        self.assertEqual(entities["forecast_0_load_kw"].native_value, 3.2)
        self.assertEqual(entities["forecast_1_pv_kw"].native_value, 2.5)
        self.assertIsNone(entities["forecast_2_pv_kw"].native_value)

    def test_current_pv_preserves_p50_history_and_reports_p10_independently(self):
        readings = {"expected_kw": 4.0, "expected_p10_kw": 2.0}
        coordinator = SimpleNamespace(data={"pv_observation": readings})
        entities = {item.key: item for item in MODULE["build_history_entities"](coordinator, object())}
        self.assertEqual(entities["forecast_pv_current"].native_value, 4)
        self.assertEqual(entities["forecast_pv_current_p10"].native_value, 2)
        readings["expected_p10_kw"] = None
        self.assertIsNone(entities["forecast_pv_current_p10"].native_value)
        self.assertEqual(entities["forecast_pv_current"].native_value, 4)

    def test_solcast_quota_and_forecast_use_independent_validated_values(self):
        now = datetime(2026, 11, 28, 15, tzinfo=timezone.utc)
        coordinator = SimpleNamespace(_now=lambda: now, data={"solcast": {
            "quota": {"utc": {"day": "2026-11-28", "used": 3}, "limit": 8},
            "forecast_summary": {"date": "2026-11-28", "today": {"complete": True, "p10_kwh": 1.2}}}})
        entities = {item.key: item for item in MODULE["build_history_entities"](coordinator, object())}
        self.assertEqual(entities["solcast_quota_remaining"].native_value, 5)
        self.assertEqual(entities["solcast_today_p10_kwh"].native_value, 1.2)
        coordinator.data["solcast"]["reason"] = "clock_moved_backwards"
        self.assertIsNone(entities["solcast_quota_remaining"].native_value)

    def test_new_calendar_positions_keep_existing_entities_and_sources(self):
        added, listeners, unsubscribers = [], [], []
        row = {"start": "2026-11-28T13:00:00+01:00", "end": "2026-11-28T16:00:00+01:00",
               "zone": "low", "reason": "winter", "grid_charge_allowed": True}
        coordinator = SimpleNamespace(data={"tariff_calendar": {"today": [row]}}, effective_loads=[],
                                      async_add_listener=lambda listener: listeners.append(listener) or object())
        entry = SimpleNamespace(async_on_unload=unsubscribers.append)
        MODULE["register_variable_history_entities"](coordinator, entry, added.extend)
        self.assertEqual(len(added), 4)
        listeners[0]()
        self.assertEqual(len(added), 4)
        coordinator.data["tariff_calendar"]["today"].append(dict(row))
        listeners[0]()
        self.assertEqual(len(added), 8)
        self.assertEqual(next(item.native_value for item in added if item.key == "calendar_today_1_zone"),
                         "Strefa niższa")
