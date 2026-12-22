"""Simulation only: the EMS reserve can change while the OSD clock stays fixed."""
import asyncio
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import unittest

from test_runtime import Harness, runtime, TZ
from test_tariff_runtime import PLAN, options, request
from test_planner import fixture

DATES = runtime.DEFAULT_SEASON_DATES
PROFILE = "tauron_g13_2026"


def at(month, day, hour=0, year=2026):
    return datetime(year, month, day, hour, tzinfo=TZ)


def scenario(now, share, *, real=True, soc=85, load=.5):
    args = {"now": now.isoformat(), "soc": soc, "load": load, "pv": 0}
    value = request(profile=PROFILE, **args) if real else fixture(**args)
    value["config"].update(capacity_kwh=48, minimum_soc_percent=35, minimum_soc_lower_bound=15,
                           grid_max_soc_percent=85, winter_weather_soc_percent=75,
                           winter_share=share)
    return value


def first(plan):
    return min(plan["targets"].values(), key=lambda row: row["deadline"])


class CalendarTests(unittest.TestCase):
    def test_calendar_keeps_period_distinct_from_effective_reserve(self):
        for day, period, weight in ((at(11, 14, 23), "autumn", 100), (at(11, 15), "winter", 100),
                (at(1, 1), "winter", 100), (at(2, 15), "spring", 100), (at(4, 1), "summer", 50),
                (at(7, 1), "summer", 0), (at(10, 1), "autumn", 50)):
            info = runtime.season_calendar(DATES, day.astimezone(timezone.utc))
            self.assertEqual((info["period"], info["winter_percent"]), (period, weight))

    def test_next_period_uses_future_shifted_boundaries_only(self):
        shifts = (("2027-02-15", -7), ("2027-04-01", -14))
        for now, expected in (
            (at(12, 22), ("winter", "spring", "2027-02-08")),
            (at(2, 8, year=2027), ("spring", "summer", "2027-03-18")),
            (at(3, 18, year=2027), ("summer", "autumn", "2027-10-01")),
            (at(3, 21, year=2027), ("summer", "autumn", "2027-10-01")),
        ):
            info = runtime.season_calendar(DATES, now.astimezone(timezone.utc), shifts)
            self.assertEqual((info["period"], info["next_period"], info["next_date"]), expected)
        # A separate October reserve ramp must not replace the user's season.
        dates = dict(DATES, autumn="10-20")
        info = runtime.season_calendar(dates, at(9, 28), (("2026-10-01", -7),))
        self.assertEqual(info["next_date"], "2026-10-20")

    def test_two_week_transitions_are_monotonic_and_observe_warsaw_dst(self):
        for center, increasing in ((at(4, 1), False), (at(10, 1), True)):
            start, end = center - timedelta(days=7), center + timedelta(days=7)
            weights = [runtime.winter_share(DATES, datetime.fromtimestamp(t, TZ))
                       for t in range(int(start.timestamp()), int(end.timestamp())+1, 3600)]
            self.assertEqual(weights, sorted(weights, reverse=not increasing))
            self.assertEqual((min(weights), max(weights)), (0., 1.))
            self.assertEqual(runtime.winter_share(DATES, center), .5)
            self.assertLess(max(abs(a-b) for a, b in zip(weights, weights[1:])), .005)

    def test_custom_boundaries_merge_and_short_windows_do_not_overlap(self):
        dates = runtime.validate_season_dates(dict(autumn="09-01", winter="09-15", spring="05-01", summer="06-01"))
        for day, value in ((at(9, 15), .5), (at(10, 1), 1.), (at(2, 29, year=2028), 1.),
                           (at(4, 1), 1.), (at(5, 1), .5), (at(5, 8), 0.)):
            self.assertEqual(runtime.winter_share(dates, day), value)
        short = runtime.validate_season_dates(dict(autumn="05-01", winter="06-01", spring="06-03", summer="07-01"))
        self.assertEqual([runtime.winter_share(short, at(6, d)) for d in (1, 2, 3, 4)], [.5, 1., .5, 0.])

    def test_numeric_reserve_blend_does_not_change_physical_intervals(self):
        for real in (False, True):
            results = [PLAN(scenario(at(4, 1, 1), w, real=real)) for w in (0, .5, 1)]
            self.assertEqual([first(p)["soc_percent"] for p in results], [35, 55, 75])
            self.assertEqual([first(p)["grid_charge_allowed"] for p in results], [False, True, True])
            intervals = [[(r["deadline"], r["protected_until"]) for r in p["targets"].values()] for p in results]
            self.assertEqual(intervals[0], intervals[1])
            self.assertEqual(intervals[1], intervals[2])
            self.assertIn("19:00", intervals[1][1][0])

    def test_protected_energy_is_never_blended_away(self):
        for real in (False, True):
            goals = [first(PLAN(scenario(at(4, 1, 1), w, real=real, soc=36, load=2)))
                     for w in (0, .01, .5, 1)]
            self.assertTrue(goals[0]["emergency"])
            self.assertGreater(goals[0]["soc_percent"], 40)
            self.assertTrue(all(g["grid_charge_allowed"] and goals[0]["soc_percent"] <= g["soc_percent"] <= 85
                                for g in goals))

    def test_no_forecast_retains_conservative_targets_and_valid_low_transition_cache(self):
        for real in (False, True):
            for weight, expected in ((0., 85), (.5, 80), (1., 75)):
                inputs = scenario(at(4, 1, 1), weight, real=real)
                inputs["forecast"] = []
                self.assertEqual(first(PLAN(inputs))["soc_percent"], expected)
            inputs = scenario(at(4, 1, 1), .05, real=real)
            plan = PLAN(inputs)
            self.assertEqual(first(plan)["soc_percent"], 37)
            inputs.update(forecast=[], retained_targets=plan["targets"])
            self.assertEqual(first(PLAN(inputs))["selection_source"], "validated_cache")


class SeasonRuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_and_legacy_tariff_clocks_and_program_are_independent(self):
        for cfg in ({}, options(PROFILE)):
            h = Harness(when=at(5, 5, 14), options=cfg)
            co = h.co
            before = deepcopy(co._tou_program(h.now))
            window = co._window(h.now)
            self.assertFalse(window[0])
            co._memory["target_cache"] = {"old": {"soc_percent": 85}}
            co._memory["safety_raise"] = {"old": {"soc_percent": 85}}
            await co.async_save_season_dates(dict(DATES, spring="05-20", summer="06-01"))
            self.assertEqual(co._window(h.now)[1:], window[1:])
            self.assertTrue(co._window(h.now)[0])
            self.assertFalse(co._fast_target_charge(h.now))
            self.assertEqual(before, co._tou_program(h.now))
            self.assertEqual(co._memory["target_cache"], {})
            self.assertEqual(co._memory["safety_raise"], {})
            self.assertEqual(co._plan_due, 0)
            self.assertEqual(h.calls, [])

    async def test_date_edit_invalidates_slow_calculation_and_survives_restart(self):
        h = Harness(when=at(5, 5, 1), options=options(PROFILE))
        co = h.co
        started, resume = asyncio.Event(), asyncio.Event()
        async def slow_profile(now):
            started.set()
            await resume.wait()
            return {}
        co._load_profile = slow_profile
        co._memory["season_context"] = {k: DATES[k] for k in ("winter", "spring")}
        old = deepcopy(co._memory)
        old["plan"] = {"obsolete": True}
        task = asyncio.create_task(co._make_plan(h.now, co._read_inputs(h.now)))
        await asyncio.wait_for(started.wait(), 2)
        await co.async_save_season_dates(dict(DATES, spring="05-20", summer="06-01"))
        resume.set()
        await task
        self.assertEqual(co._memory["plan"], {})
        self.assertEqual(co._last_error, "stale_planning_snapshot")
        restarted = Harness(when=h.now, options=options(PROFILE))
        restarted.co._season_store = co._season_store
        restarted.store.saved = old
        await restarted.co.async_initialize()
        self.assertEqual(restarted.co.season_calendar["winter_percent"], 100)
        self.assertEqual(restarted.co._memory["plan"], {})
        self.assertEqual(h.calls + restarted.calls, [])

    async def test_runtime_supplies_same_share_and_fallback_for_both_planners(self):
        for cfg in ({}, options(PROFILE)):
            h = Harness(when=at(4, 1), options=cfg)
            co = h.co
            seen = []
            def capture(inputs):
                seen.append(inputs["config"]["winter_share"])
                return PLAN({**inputs, "forecast": []})
            co._planner = capture
            plan = await co._make_plan(h.now, co._read_inputs(h.now))
            self.assertEqual(seen, [.5])
            self.assertEqual(co._target(h.now)[0], first(plan)["soc_percent"])
            self.assertEqual(h.calls, [])


    async def test_flat_endpoint_waits_for_next_plan_without_a_fallback_spike(self):
        for day in (at(9, 24), at(4, 8)):
            now = day + timedelta(seconds=20)
            h = Harness(when=now)
            co = h.co
            before = day - timedelta(seconds=20)
            share = runtime.winter_share(DATES, before)
            co._memory["plan"] = {"generated_at": before.isoformat(), "winter_share": share,
                                  "source": "own_deterministic_planner", "quality": "valid"}
            self.assertEqual(co._window(now)[0], share > 0)
            self.assertNotEqual(co._window(now + timedelta(minutes=6))[0], share > 0)

    async def test_edit_without_a_policy_change_keeps_accepted_targets(self):
        h = Harness(when=at(12, 12))
        co = h.co
        await co.async_initialize()
        co._memory["target_cache"] = {"night": {"soc_percent": 65}}
        await co.async_save_season_dates(dict(DATES, winter="12-15"))
        self.assertEqual(co.season_calendar["period"], "autumn")
        self.assertEqual(co._memory["target_cache"]["night"]["soc_percent"], 65)
        self.assertEqual(h.calls, [])
