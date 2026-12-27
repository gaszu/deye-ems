"""Synthetic PV seasons. No HA connection, network or inverter commands."""
from datetime import date, datetime, timedelta
import unittest
from unittest.mock import AsyncMock

from test_runtime import Harness, runtime, TZ

pv = runtime.seasonal
DATES = runtime.DEFAULT_SEASON_DATES
TODAY = date(2027, 3, 1)
DAY = timedelta(days=1)


def daily(today=TODAY, scale=1, recent=12, older=8):
    return {(today-i*DAY).isoformat(): scale * (recent if i <= 7 else older) for i in range(1, 43)}


def version(today=TODAY, values=(12,)*7):
    timestamp = datetime(today.year, today.month, today.day, 3, tzinfo=TZ).isoformat()
    return dict(issued_at=timestamp, observed_at=timestamp, context="site",
                daily_kwh={(today+i*DAY).isoformat(): n for i, n in enumerate(values, 1)})


def sample(scale=1):
    return pv.evidence(daily(scale=scale), version(values=(12*scale,)*7), [], TODAY, "site")


def hourly(day, watts=1000):
    return [{"start": t*1000, "end": (t+3600)*1000, "mean": watts}
            for t in range(pv._midnight(day), pv._midnight(day+DAY), 3600)]


def advance(state, start, count, evidence, dates=DATES):
    for i in range(count):
        state = pv.decide(state, dates, start+DAY*i, evidence, "site")
    return state


class EvidenceTests(unittest.TestCase):
    def test_dst_hourly_statistics_reject_gaps_duplicates_and_invalid_units(self):
        for d, length in ((date(2026, 3, 29), 23), (date(2026, 10, 25), 25)):
            rows = hourly(d)
            self.assertEqual(pv.production_days(rows, d+DAY, 3), {d.isoformat(): length})
            for bad in (rows[1:], rows+rows[:1], hourly(d, -10), hourly(d, 9000), hourly(d, float("nan"))):
                self.assertEqual(pv.production_days(bad, d+DAY, 3), {})
            self.assertEqual(pv.production_days(hourly(d, 0), d+DAY, 3)[d.isoformat()], 0)

    def test_full_forecast_scaled_once_partial_and_stale_days_rejected(self):
        d = date(2026, 10, 25)
        now = datetime(2026, 10, 24, 10, tzinfo=TZ)
        rows = [dict(period_start=t, pv_estimate=1., pv_estimate10=.2)
                for t in range(pv._midnight(d), pv._midnight(d+DAY), 1800)]
        result = pv.forecast_version(rows, now, now, 12, 4)
        self.assertEqual(result["daily_kwh"], {d.isoformat(): 75})
        self.assertFalse(pv.forecast_version(rows[:-1], now, now, 12, 4))
        self.assertFalse(pv.forecast_version(rows, now, now-2*DAY, 12, 4))
        self.assertFalse(pv.forecast_version(rows, now, now+DAY, 12, 4))

    def test_different_sizes_same_relative_trend(self):
        for scale in (.25, 1., 8.):
            self.assertEqual(pv.proposal("summer", sample(scale)), -21)
            self.assertEqual(pv.proposal("spring", sample(scale)), -21)
            self.assertEqual(pv.proposal("autumn", sample(scale)), 21)
            self.assertEqual(pv.proposal("winter", sample(scale)), 21)

    def test_four_cloudy_days_and_rebound_do_not_trigger_a_change(self):
        for length in range(1, 5):
            for after in range(16):
                days = daily(recent=8)
                for j in range(length):
                    days[(TODAY-(after+j+1)*DAY).isoformat()] = .1
                for forecast in ({}, version(values=(.1,)*7), version(values=(12,)*7)):
                    result = pv.evidence(days, forecast, [], TODAY, "site")
                    self.assertGreaterEqual(pv.proposal("winter", result), 0)
                    self.assertLessEqual(pv.proposal("summer", result), 0)
                    for season in ("spring", "autumn"):
                        self.assertEqual(pv.proposal(season, result), 0, (length, after, season))

    def test_zero_reference_missing_measurements_or_forecast_reversal(self):
        for days in ({}, daily(scale=0), dict(list(daily().items())[:20])):
            self.assertEqual(pv.proposal("summer", pv.evidence(days, version(), [], TODAY, "site")), 0)
        for forecast in (version(values=(1, 1)), version(values=(15, 15, 12, 10, 10))):
            self.assertEqual(pv.proposal("spring", pv.evidence(daily(), forecast, [], TODAY, "site")), 0)
        for forecast in ({}, version(values=(1,)), version(today=TODAY-3*DAY)):
            self.assertEqual(pv.proposal("summer", pv.evidence(daily(), forecast, [], TODAY, "site")), -7)

    def test_archived_versions_are_site_specific_day_ahead_and_bounded(self):
        history = [version(TODAY-i*DAY, (24,)) for i in range(2, 6)]
        wrong = dict(history[-1], context="another")
        late = dict(history[-1], observed_at=version()["observed_at"])
        r = pv.evidence(daily(), version(), history[:2]*8+[wrong, late], TODAY, "site")
        self.assertEqual((r["matches"], r["correction"]), (2, 1.))
        r = pv.evidence(daily(), version(), history, TODAY, "site")
        self.assertEqual((r["matches"], r["correction"], r["forecast_kwh"]), (4, .75, 9.))


    def test_daily_archive_freezes_latest_day_ahead_and_rotates_calendar_days(self):
        target = TODAY - DAY
        issued = target - DAY
        a = version(issued, (20,))
        a["daily_p10_kwh"] = {target.isoformat(): 15.}
        b = dict(a, issued_at=datetime(issued.year, issued.month, issued.day, 18, tzinfo=TZ).isoformat(),
                 observed_at=datetime(issued.year, issued.month, issued.day, 18, tzinfo=TZ).isoformat(),
                 daily_kwh={target.isoformat(): 10.}, daily_p10_kwh={target.isoformat(): 6.})
        late = dict(b, observed_at=datetime(target.year, target.month, target.day, 1, tzinfo=TZ).isoformat(),
                    daily_kwh={target.isoformat(): 999.})
        unrelated = dict(b, context="other", daily_kwh={target.isoformat(): 666.})
        days = {target.isoformat(): 8, (TODAY-2*DAY).isoformat(): 0}
        archive = pv.rolling_archive({}, days, [a, late, unrelated, b], TODAY, "site", pv.DEFAULT_RETENTION)
        self.assertEqual(len(archive["days"]), 42)
        row = archive["days"][target.isoformat()]
        self.assertEqual((row["actual_kwh"], row["p50_kwh"], row["p10_kwh"], row["error_kwh"]), (8, 10, 6, -2))
        self.assertEqual(archive["days"][(TODAY-2*DAY).isoformat()]["actual_kwh"], 0)
        self.assertIsNone(archive["days"][(TODAY-3*DAY).isoformat()]["actual_kwh"])
        later = pv.rolling_archive(archive, {}, [], TODAY+DAY, "site", {"measurements": 21, "forecasts": 3})
        self.assertEqual(len(later["days"]), 21)
        self.assertEqual(later["days"][target.isoformat()], row)
        self.assertNotIn((TODAY-42*DAY).isoformat(), later["days"])
        later = pv.rolling_archive(later, {}, [], TODAY+4*DAY, "site", {"measurements": 21, "forecasts": 3})
        self.assertNotIn("p50_kwh", later["days"][target.isoformat()])
        changed = pv.rolling_archive(archive, {}, [], TODAY, "replacement", pv.DEFAULT_RETENTION)
        self.assertFalse(pv.archive_measurements(changed))
        self.assertFalse(pv.archive_versions(changed, "replacement"))

    def test_archive_display_bounds_completeness_and_preserves_zero(self):
        retention = {"measurements": 21, "forecasts": 3}
        zero, missing, old = ((TODAY-i*DAY).isoformat() for i in (1, 2, 4))
        archive = {"schema": 1, "as_of": TODAY.isoformat(), "context": "site",
                   "days": {zero: {"actual_kwh": 0, "p50_kwh": 0, "p10_kwh": 0},
                            missing: {"p50_kwh": 4, "p10_kwh": 5},
                            old: {"actual_kwh": 6, "p50_kwh": 7}}}
        display = pv.archive_display(archive, "site", retention)
        self.assertEqual(len(display["days"]), 21)
        self.assertEqual(display["actual_days"], 2)
        self.assertEqual(display["forecast_days"], 2)
        self.assertEqual(display["p10_days"], 1)
        self.assertEqual(display["matched_days"], 1)
        self.assertEqual(display["days"][-1]["actual_kwh"], 0)
        self.assertIsNone(display["days"][-2]["actual_kwh"])
        self.assertIsNone(display["days"][-4]["p50_kwh"])
        self.assertNotIn("context", display)
        self.assertIsNone(pv.archive_display(archive, "other", retention))
        self.assertIsNone(pv.archive_display({}, "site", retention))

    def test_retention_rejects_nonintegers_and_out_of_range(self):
        for invalid in (None, {}, {"measurements":20,"forecasts":21}, {"measurements":43,"forecasts":21},
                        {"measurements":42,"forecasts":2}, {"measurements":42,"forecasts":22},
                        {"measurements":42.0,"forecasts":3}, {"measurements":True,"forecasts":3}):
            with self.assertRaises(ValueError):
                pv.validate_retention(invalid)
        self.assertEqual(pv.validate_retention({"measurements":21,"forecasts":3}), {"measurements":21,"forecasts":3})


class DecisionTests(unittest.TestCase):
    def test_restart_gap_and_reversal_cannot_supply_votes(self):
        state = advance({}, TODAY, 2, sample())
        self.assertFalse(state["shifts"])
        self.assertEqual(advance(state, TODAY+DAY, 1, sample()), state)
        self.assertFalse(advance(state, TODAY+3*DAY, 1, sample())["shifts"])
        self.assertFalse(advance(state, TODAY+2*DAY, 1, {})["shifts"])
        self.assertEqual(advance(state, TODAY+2*DAY, 1, sample())["shifts"], {"2027-04-01": -21})

    def test_short_lull_does_not_cancel_an_already_confirmed_shift(self):
        start = date(2027, 2, 20)
        state = advance({}, start, 3, sample())
        self.assertEqual(state["shifts"]["2027-04-01"], -21)
        for i in range(1, 5):
            today = start + (2+i)*DAY
            days = daily(today)
            for k in range(i):
                days[(today-(k+1)*DAY).isoformat()] = .1
            mixed = pv.evidence(days, version(today, (.1,)*7), [], today, "site")
            state = advance(state, today, 1, mixed)
            self.assertEqual(state["shifts"]["2027-04-01"], -21)

    def test_freeze_and_monotonic_ramp_even_if_data_disappears(self):
        state = advance({}, TODAY, 3, sample())
        state = advance(state, TODAY+3*DAY, 15, {})
        shifts = pv.offsets(state, DATES, TODAY+17*DAY)
        self.assertEqual(shifts, (("2027-04-01", -21),))
        center = datetime(2027, 3, 11, tzinfo=TZ)
        weights = [runtime.winter_share(DATES, center+i*DAY, shifts) for i in range(-9, 10)]
        self.assertEqual(weights, sorted(weights, reverse=True))
        self.assertEqual((weights[2], weights[9], weights[16]), (1, .5, 0))
        self.assertEqual(runtime.season_calendar(DATES, center, shifts)["period"], "summer")
        self.assertEqual(runtime.season_calendar(DATES, center, shifts)["dates"], DATES)

    def test_delayed_transition_and_limits_on_neighbours(self):
        low = pv.evidence(daily(recent=.2), version(values=(.2,)*7), [], TODAY, "site")
        delayed = advance({}, TODAY, 3, low)
        shifts = pv.offsets(delayed, DATES, TODAY)
        self.assertEqual(shifts, (("2027-04-01", 21),))
        self.assertEqual(runtime.winter_share(DATES, datetime(2027, 4, 10, tzinfo=TZ), shifts), 1)
        close = dict(DATES, summer="04-04")
        state = advance({}, TODAY, 3, low, close)
        self.assertEqual(state["shifts"], {"2027-04-01": 1, "2027-04-04": 1})
        self.assertFalse(pv.offsets(dict(delayed, shifts={"2027-04-01": 99}), DATES, TODAY))
        self.assertFalse(pv.offsets(delayed, close, TODAY))

    def test_no_backdating_or_crossing_new_year(self):
        state = advance({}, date(2027, 3, 20), 3, sample())
        self.assertEqual(state["shifts"]["2027-04-01"], -2)
        dates = dict(DATES, spring="01-08")
        shifted = advance({}, date(2026, 12, 4), 3, sample(), dates)
        offsets = pv.offsets(shifted, dates, date(2027, 1, 3))
        self.assertEqual(offsets, (("2027-01-08", -21),))
        at = datetime(2026, 12, 20, tzinfo=TZ)
        self.assertEqual(runtime.season_calendar(dates, at, offsets)["period"], "spring")
        self.assertEqual(runtime.winter_share(dates, at, offsets), 1)


class RuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def test_daily_storage_restore_and_independence_from_battery_and_tariff(self):
        for capacity, kwp in ((9, 3), (112, 28)):
            h = Harness(when=datetime(2027, 3, 1, 4, tzinfo=TZ), options={
                "pv_peak_kwp": kwp, "capacity_kwh": capacity})
            c = h.co
            source = c._season_source()
            c._options["capacity_kwh"] = capacity * 2
            self.assertEqual(source, c._season_source())
            for i in range(3):
                h.now = datetime(2027, 3, 1+i, 4, tzinfo=TZ)
                rows = [r for j in range(1, 43)
                        for r in hourly(h.now.date()-j*DAY, kwp*(100 if j <= 7 else 50))]
                c._read_season_history = AsyncMock(return_value=(rows, [], []))
                c._season_forecast = dict(version(h.now.date(), (kwp*2.4,)*7), context=source)
                await c._refresh_adaptation(h.now)
                await c._refresh_adaptation(h.now)
                self.assertEqual(c._read_season_history.await_count, 1)
            self.assertEqual(c.season_calendar["adaptation"]["shift"], -21)
            c._adaptive_shifts = ()
            c._restore_adaptation()
            h.now = datetime(2027, 3, 11, tzinfo=TZ)
            self.assertEqual(c._winter_share(h.now), .5)
            tariff = c._tou_program(h.now)
            c._options["pv_peak_kwp"] = kwp*2
            c._restore_adaptation()
            self.assertEqual(c._winter_share(h.now), 1)
            self.assertEqual(c._tou_program(h.now), tariff)
            self.assertFalse(h.calls)

    async def test_same_forecast_is_not_recorded_again_on_each_refresh(self):
        h = Harness(when=datetime(2027, 3, 1, 4, tzinfo=TZ), options={"capacity_kwh": 12})
        rows = [dict(period_start=t, pv_estimate=1., pv_estimate10=.2)
                for t in range(pv._midnight(TODAY+DAY), pv._midnight(TODAY+3*DAY), 1800)]
        h.co._capture_season_forecast(rows, h.now, h.now)
        before = h.co.season_forecast
        self.assertEqual(h.co.tomorrow_pv, 24)
        h.co._capture_season_forecast(rows, h.now+timedelta(minutes=5), h.now)
        self.assertIs(h.co.season_forecast, before)
        rows[-1]["pv_estimate"] = 2.
        h.co._capture_season_forecast(rows, h.now+timedelta(minutes=10), h.now)
        self.assertEqual(h.co.tomorrow_pv, 24)
        self.assertNotEqual(h.co.season_forecast["daily_kwh"], before["daily_kwh"])

    async def test_database_snapshot_survives_fifteen_day_purge_and_restart(self):
        h = Harness(when=datetime(2027, 3, 1, 4, tzinfo=TZ))
        context = h.co._season_source()
        versions = [dict(version(TODAY-i*DAY, (12,)), context=context) for i in range(2, 23)]
        saved = pv.rolling_archive({}, daily(), versions, TODAY, context, pv.DEFAULT_RETENTION)
        self.assertEqual(len(pv.archive_versions(saved, context)), 21)
        # Simulate Recorder retaining only the latest archive row and 15 days
        # of raw state history. All earlier valid day-ahead pairs still exist.
        h.now = datetime(2027, 3, 2, 4, tzinfo=TZ)
        recent = [r for j in range(1, 16) for r in hourly(h.now.date()-j*DAY, 500)]
        raw = [dict(version(h.now.date()-i*DAY, (12,)), context=context) for i in range(2, 16)]
        h.co._read_season_history = AsyncMock(return_value=(recent, raw, [saved]))
        await h.co._refresh_adaptation(h.now)
        new_archive = h.co.season_archive
        self.assertEqual(len(pv.archive_measurements(new_archive)), 42)
        self.assertEqual(len(pv.archive_versions(new_archive, context)), 21)
        self.assertNotIn((h.now.date()-43*DAY).isoformat(), new_archive["days"])
        self.assertNotIn("season_archive", h.co._memory)
        self.assertEqual(h.co.season_calendar["adaptation"]["matches"], 21)
        self.assertFalse(h.calls)
        # Restart during the same day. Recover the snapshot without voting twice.
        restarted = Harness(when=h.now)
        restarted.co._memory["season_adaptation"] = dict(h.co._memory["season_adaptation"])
        restarted.co._read_season_history = AsyncMock(return_value=(recent, raw, [saved, new_archive]))
        await restarted.co._refresh_adaptation(restarted.now)
        self.assertEqual(restarted.co.season_archive, new_archive)
        self.assertEqual(restarted.co._memory["season_adaptation"]["votes"], h.co._memory["season_adaptation"]["votes"])
        self.assertFalse(restarted.calls)

    async def test_retention_settings_saved_without_reloading_or_inverter_calls(self):
        h = Harness(when=datetime(2027, 3, 1, 4, tzinfo=TZ))
        c = h.co
        c._season_archive = pv.rolling_archive({}, daily(), [], TODAY, c._season_source(), pv.DEFAULT_RETENTION)
        before = dict(c._memory)
        await c.async_save_season_retention({"measurements": 28, "forecasts": 14})
        self.assertEqual(c.season_calendar["retention"], {"measurements":28,"forecasts":14})
        self.assertEqual(len(c.season_archive["days"]), 28)
        self.assertEqual(c._memory, before)
        self.assertFalse(h.calls)
        changed = dict(DATES, spring="02-17")
        await c.async_save_season_dates(changed)
        restored = Harness(when=h.now).co
        restored._season_store = c._season_store
        await restored.async_initialize()
        self.assertEqual(restored.season_calendar["retention"], {"measurements":28,"forecasts":14})
        self.assertEqual(restored.season_calendar["dates"], changed)
        c._season_store.fail = True
        with self.assertRaises(ValueError):
            await c.async_save_season_retention({"measurements":21,"forecasts":3})
        self.assertEqual(c.season_calendar["retention"], {"measurements":28,"forecasts":14})

    async def test_failed_recorder_read_keeps_previous_archive(self):
        h = Harness(when=datetime(2027, 3, 1, 4, tzinfo=TZ))
        c = h.co
        saved = pv.rolling_archive({}, daily(TODAY-DAY), [], TODAY-DAY, c._season_source(), pv.DEFAULT_RETENTION)
        c._season_archive = saved
        c._read_season_history = AsyncMock(side_effect=OSError("database unavailable"))
        with self.assertRaises(OSError):
            await c._refresh_adaptation(h.now)
        self.assertEqual(c.season_archive, saved)
        self.assertFalse(h.calls)

    async def test_old_history_cannot_overwrite_changed_configuration(self):
        h = Harness(when=datetime(2027, 3, 1, 4, tzinfo=TZ), options={"capacity_kwh": 12})
        async def change(*_):
            h.co._options["pv_peak_kwp"] = 2.
            return [], [], []
        h.co._read_season_history = change
        await h.co._refresh_adaptation(h.now)
        self.assertEqual(h.co._memory["season_adaptation"], {})
        self.assertFalse(h.calls)
