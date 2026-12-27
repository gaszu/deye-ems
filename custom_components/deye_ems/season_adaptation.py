"""Local PV evidence for the EMS calendar. Never issue commands or edit tariffs."""
from datetime import date, datetime, timedelta
from math import isfinite
from statistics import median
from functools import lru_cache
from zoneinfo import ZoneInfo


ZONE = ZoneInfo("Europe/Warsaw")
MAX_SHIFT = 21
HALF_RAMP = 7
DAY = timedelta(days=1)
DEFAULT_RETENTION = {"measurements": 42, "forecasts": 21}
RETENTION_LIMITS = {"measurements": (21, 42), "forecasts": (3, 21)}


def validate_retention(value):
    """Retention is a local calendar window, not a Recorder purge request."""
    if not isinstance(value, dict) or set(value) != set(RETENTION_LIMITS):
        raise ValueError("Uzupełnij oba okresy retencji danych sezonowych.")
    if any(type(value[k]) is not int or not low <= value[k] <= high
           for k, (low, high) in RETENTION_LIMITS.items()):
        raise ValueError("Retencja pomiarów: 21–42 dni; prognoz: 3–21 dni (liczby całkowite).")
    return dict(value)


def _number(value):
    return type(value) in (int, float) and isfinite(value)


def _stamp(value):
    if _number(value):
        # Recorder APIs may return seconds or milliseconds since the epoch.
        return value / 1000 if value > 1e11 else value
    try:
        dt = datetime.fromisoformat(value) if isinstance(value, str) else value
        return dt.timestamp() if dt.tzinfo is not None else None
    except (AttributeError, ValueError, OverflowError, OSError):
        return None


def _midnight(day):
    return int(datetime(day.year, day.month, day.day, tzinfo=ZONE).timestamp())


def _complete(points, first, count, seconds):
    """Integrate only complete local days, including 23 or 25 hours at DST."""
    result = {}
    for i in range(count):
        day = first + i * DAY
        values = [points.get(t) for t in range(_midnight(day), _midnight(day + DAY), seconds)]
        if values and all(_number(v) for v in values):
            result[day.isoformat()] = round(sum(values) * seconds / 3600, 4)
    return result


def production_days(rows, today, kwp, retention=42):
    """An hourly mean in W over one hour becomes kWh after division by 1000."""
    points = {}
    if not _number(kwp) or kwp <= 0:
        return {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        start, end, watts = _stamp(row.get("start")), _stamp(row.get("end")), row.get("mean")
        if start is None or start % 3600:
            continue
        # A duplicate, a gap or an invalid interval invalidates this day.
        valid = (start not in points and end == start + 3600 and _number(watts)
                 and 0 <= watts <= 1500 * kwp)
        points[start] = watts / 1000 if valid else None
    return _complete(points, today - retention * DAY, retention, 3600)


def forecast_version(rows, now, issued, kwp, reference):
    """Snapshot P50 for complete future days before the 72 h planner truncation."""
    stamp = _stamp(issued)
    if (stamp is None or not 0 <= now.timestamp() - stamp <= 86400
            or not all(_number(v) and v > 0 for v in (kwp, reference))):
        return {}
    points, low_points = {}, {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        at = _stamp(row.get("period_start"))
        if at is None or at % 1800:
            continue
        p50, p10 = row.get("pv_estimate"), row.get("pv_estimate10")
        valid = _number(p50) and _number(p10) and 0 <= p10 <= p50 <= 1.5 * reference
        value, low = (p50 * kwp / reference, p10 * kwp / reference) if valid else (None, None)
        # A conflicting duplicate invalidates both quantiles for the period.
        if at in points and (points[at] != value or low_points[at] != low):
            value = low = None
        points[at], low_points[at] = value, low
    first = now.astimezone(ZONE).date() + DAY
    daily = _complete(points, first, 7, 1800)
    if not daily:
        return {}
    low_daily = _complete(low_points, first, 7, 1800)
    return {"issued_at": datetime.fromtimestamp(stamp, ZONE).isoformat(),
            "observed_at": now.astimezone(ZONE).isoformat(), "daily_kwh": daily,
            "daily_p10_kwh": {day: low_daily[day] for day in daily if day in low_daily}}


def _day_ahead(versions, today, context, retention):
    """Choose one genuine D-1 vintage for each completed target day."""
    matched = {}
    for v in versions:
        if not isinstance(v, dict) or v.get("context") != context:
            continue
        issued, seen = _stamp(v.get("issued_at")), _stamp(v.get("observed_at"))
        if issued is None or seen is None or not _midnight(today-(retention+1)*DAY) <= issued <= seen < _midnight(today):
            continue
        target = datetime.fromtimestamp(issued, ZONE).date() + DAY
        if not today-retention*DAY <= target < today or seen >= _midnight(target):
            continue
        key = target.isoformat()
        values = v.get("daily_kwh")
        if not isinstance(values, dict):
            continue
        p50 = values.get(key)
        if not _number(p50) or p50 < 0:
            continue
        low_values = v.get("daily_p10_kwh")
        p10 = low_values.get(key) if isinstance(low_values, dict) else None
        p10 = p10 if _number(p10) and 0 <= p10 <= p50 else None
        old = matched.get(key)
        # Equal issue times are not extra evidence. Prefer an already frozen
        # row; permit migration of a valid P10 only with matching P50.
        if old is not None and (issued < old[0] or issued == old[0] and
                (old[1]["p50_kwh"] != p50 or old[1]["p10_kwh"] is not None or p10 is None)):
            continue
        matched[key] = (issued, {"p50_kwh": p50, "p10_kwh": p10,
            "issued_at": datetime.fromtimestamp(issued, ZONE).isoformat(),
            "observed_at": datetime.fromtimestamp(seen, ZONE).isoformat()})
    return {key: v[1] for key, v in matched.items()}


def archive_versions(archive, context):
    """Reconstruct evidence from the single compact Recorder snapshot."""
    if not isinstance(archive, dict) or archive.get("schema") != 1 or archive.get("context") != context:
        return []
    rows = archive.get("days")
    if not isinstance(rows, dict):
        return []
    return [{"context": context, "issued_at": row.get("issued_at"),
             "observed_at": row.get("observed_at"), "daily_kwh": {day: row.get("p50_kwh")},
             "daily_p10_kwh": {day: row.get("p10_kwh")}}
            for day, row in rows.items() if isinstance(row, dict) and "p50_kwh" in row]


def rolling_archive(previous, days, versions, today, context, retention):
    """Bound the latest Recorder record by target date, never delete HA rows."""
    retention = validate_retention(retention)
    valid = (isinstance(previous, dict) and previous.get("schema") == 1
             and previous.get("context") == context and isinstance(previous.get("days"), dict)
             and isinstance(previous.get("as_of"), str) and previous["as_of"] <= today.isoformat())
    old = previous["days"] if valid else {}
    by_day = _day_ahead([*archive_versions(previous if valid else {}, context), *versions],
                        today, context, retention["forecasts"])
    result = {}
    for i in range(retention["measurements"], 0, -1):
        key = (today-i*DAY).isoformat()
        prior = old.get(key, {})
        measured = days.get(key)
        # A missing hourly day can still have a validated earlier daily total
        # in the Recorder archive. Never manufacture a zero for missing data.
        if not _number(measured) and isinstance(prior, dict):
            measured = prior.get("actual_kwh")
        row = {"actual_kwh": measured if _number(measured) and measured >= 0 else None}
        if key in by_day:
            row.update(by_day[key])
            if row["actual_kwh"] is not None:
                row["error_kwh"] = round(row["actual_kwh"] - row["p50_kwh"], 4)
        result[key] = row
    return {"schema": 1, "as_of": today.isoformat(), "context": context,
            "retention": retention, "days": result}



def archive_display(archive, context, retention):
    """Expose only bounded daily totals and completeness, not source identity or raw forecasts."""
    if (not isinstance(archive, dict) or archive.get("schema") != 1
            or archive.get("context") != context or not isinstance(archive.get("days"), dict)):
        return None
    try:
        until = date.fromisoformat(archive["as_of"])
        retention = validate_retention(retention)
    except (KeyError, TypeError, ValueError):
        return None
    rows = []
    for i in range(retention["measurements"], 0, -1):
        key = (until-i*DAY).isoformat()
        stored = archive["days"].get(key, {})
        if not isinstance(stored, dict):
            stored = {}
        def total(name):
            value = stored.get(name)
            return value if _number(value) and value >= 0 else None
        actual = total("actual_kwh")
        forecast = total("p50_kwh") if i <= retention["forecasts"] else None
        low = total("p10_kwh") if forecast is not None else None
        if low is not None and low > forecast:
            low = None
        rows.append({"date": key, "actual_kwh": actual, "p50_kwh": forecast, "p10_kwh": low})
    # Zero is a complete measured day, not a missing reading. A comparison
    # requires both values from the same day inside the shorter forecast window.
    return {"days": rows, "actual_days": sum(r["actual_kwh"] is not None for r in rows),
            "forecast_days": sum(r["p50_kwh"] is not None for r in rows),
            "p10_days": sum(r["p10_kwh"] is not None for r in rows),
            "matched_days": sum(r["actual_kwh"] is not None and r["p50_kwh"] is not None for r in rows)}


def archive_measurements(archive):
    return {key: row["actual_kwh"] for key, row in archive.get("days", {}).items()
            if isinstance(row, dict) and _number(row.get("actual_kwh"))}


def latest_archive(snapshots, today, context):
    """Ignore old-schema or changed-source records and future dates."""
    chosen = {}
    for a in snapshots:
        if not isinstance(a, dict) or a.get("schema") != 1 or a.get("context") != context or not isinstance(a.get("days"), dict):
            continue
        try:
            as_of = date.fromisoformat(a.get("as_of"))
        except (TypeError, ValueError):
            continue
        if as_of <= today and a["as_of"] >= chosen.get("as_of", ""):
            chosen = a
    return chosen


def _calibration(days, versions, today, context, retention=21):
    """Use one real frozen day-ahead forecast per day, never a hindsight revision."""
    pairs = [(days[day], row["p50_kwh"]) for day, row in
             _day_ahead(versions, today, context, retention).items() if day in days]
    matched = [(actual, forecast) for actual, forecast in pairs if forecast > 0]
    # Limit forecast correction to the seasonal signal. Do not rescale the
    # actual energy plan or apply site-specific Solcast factors a second time.
    factor = min(1.25, max(.75, median(actual/forecast for actual, forecast in matched))) if len(matched) >= 3 else 1.
    error = round(sum(actual - forecast for actual, forecast in pairs) / len(pairs), 3) if pairs else None
    return factor, len(matched), error


def evidence(days, version, history, today, context, retention=21):
    """Compare equal periods on this site's scale, without using battery size."""
    recent = [days[d.isoformat()] for i in range(1, 8) if (d := today - i * DAY).isoformat() in days]
    previous = [days[d.isoformat()] for i in range(8, 15) if (d := today - i * DAY).isoformat() in days]
    issued = _stamp(version.get("issued_at"))
    future = []
    if (version.get("context") == context and issued is not None
            and _midnight(today - DAY) <= issued < _midnight(today + DAY)):
        for i in range(1, 8):
            value = version.get("daily_kwh", {}).get((today + i * DAY).isoformat())
            if not _number(value) or value < 0:
                break
            future.append(value)
    factor, matches, error = _calibration(days, history, today, context, retention)
    summary = {"complete_days": len(days), "forecast_days": len(future), "matches": matches,
               "correction": round(factor, 3), "forecast_error_kwh": error, "evaluated": today.isoformat()}
    if len(days) < 21 or min(len(recent), len(previous)) < 5 or not any(
            (today - i * DAY).isoformat() in days for i in (1, 2)):
        return dict(summary, status="Za mało pełnych dni produkcji PV.")
    # P75 of the local distribution is less sensitive to an isolated clear day
    # than a maximum. An all-zero reference cannot establish a relative trend.
    ref = sorted(days.values())[int(.75 * (len(days) - 1))]
    if ref <= 0:
        return dict(summary, status="Brak dodatniego poziomu odniesienia PV.")
    early, late = sum(previous) / len(previous), sum(recent) / len(recent)
    projection = sum(future) / len(future) * factor if len(future) >= 2 else None
    # Seven overlapping rolling means would amplify a single bad day. Require
    # five distinct days to support the signal, even across a week boundary.
    paired = [(days[a], days[b]) for i in range(1, 8)
              if (a := (today - i * DAY).isoformat()) in days
              and (b := (today - (7 + i) * DAY).isoformat()) in days]
    forward = None
    if len(future) >= 4:
        half = len(future) // 2
        forward = round(100 * factor * (sum(future[-half:]) - sum(future[:half])) / (half * ref), 1)
    return dict(summary, reference_kwh=ref, recent_kwh=round(late, 3), previous_kwh=round(early, 3),
                paired=[(a / ref, (a-b) / ref) for a, b in paired],
                forward_percent=forward,
                forecast_kwh=round(projection, 3) if projection is not None else None,
                trend_percent=round(100 * (late - early) / ref, 1),
                status=("Historia produkcji i prognoza PV." if projection is not None else
                        "Brak pełnej prognozy. Decyzja na podstawie historii produkcji PV."))


def proposal(season, sample):
    """Negative days bring a boundary forward. Weather alone cannot move it."""
    ref = sample.get("reference_kwh")
    if not ref:
        return 0
    level = sample["recent_kwh"] / ref
    change = sample["trend_percent"] / 100
    projected = sample.get("forecast_kwh")
    # Positive signal means earlier arrival of this specific season. Spring
    # and autumn need a trend. Summer and winter require a sustained level.
    def signal(value, trend):
        if season == "spring":
            return trend if value >= .35 else min(trend, value - .35)
        if season == "autumn":
            return -trend
        if season == "summer":
            return min(value - .75, .45 + trend)
        return min(.35 - value, .45 - trend)

    measured = signal(level, change)
    if abs(measured) < .10:
        return 0
    if sum(signal(a, b) * (1 if measured > 0 else -1) >= .10
           for a, b in sample["paired"]) < 5:
        return 0
    if projected is None:
        return -7 if measured > 0 else 7
    predicted = signal(projected / ref, (projected - sample["previous_kwh"]) / ref)
    if measured * predicted <= 0 or abs(predicted) < .05:
        return 0
    # A reversal within a longer forecast vetoes a premature transition.
    forward = sample.get("forward_percent")
    rising = season in ("spring", "summer")
    if forward is not None and (forward if rising else -forward) * (1 if measured > 0 else -1) <= -15:
        return 0
    strength = min(abs(measured), abs(predicted))
    days = 21 if strength >= .30 else 14 if strength >= .20 else 7
    return -days if measured > 0 else days



@lru_cache(maxsize=16)
def _boundaries(year, dates):
    # The legacy winter reserve also has two real boundaries. Move coincident
    # dates together. Limit both neighbours symmetrically to preserve order.
    labels = {"04-01": "summer", "10-01": "autumn", **{md: k for k, md in dates}}
    events = sorted(date.fromisoformat(f"{y}-{md}") for y in range(year-2, year+3) for md in labels)
    return tuple((d, labels[d.strftime("%m-%d")], min(MAX_SHIFT, (min(d-a, b-d).days-1)//2))
                 for a, d, b in zip(events, events[1:], events[2:]) if abs(d.year-year) <= 1)


def offsets(state, dates, today):
    """Accept only valid signed day counts for this configuration and year."""
    stored = state.get("shifts")
    if not isinstance(stored, dict) or state.get("dates") != dates:
        return ()
    return tuple((d.isoformat(), n) for d, _, limit in _boundaries(today.year, tuple(sorted(dates.items())))
                 if type(n := stored.get(d.isoformat())) is int and 0 < abs(n) <= limit)


def decide(previous, dates, today, sample, context):
    """Commit a small, restart-safe snapshot once per local calendar day."""
    if previous.get("dates") != dates or previous.get("context") != context:
        previous = {}
    if previous.get("day") == today.isoformat():
        return previous
    shifts = dict(offsets(previous, dates, today))
    old = previous.get("votes") if previous.get("day") == (today-DAY).isoformat() else None
    votes = {}
    for d, season, limit in _boundaries(today.year, tuple(sorted(dates.items()))):
        key = d.isoformat()
        left = (d-today).days
        current = shifts.get(key, 0)
        if left < -42 or left > 42:
            shifts.pop(key, None)
            continue
        if left + current <= HALF_RAMP or not limit:
            continue
        proposed = max(-limit, min(limit, proposal(season, sample)))
        # Require three independent daily evaluations. A restart, missing day
        # or reversal cannot confirm an earlier vote. A few overcast days
        # can break a trend. Neutral evidence must not undo a confirmed date.
        prior = old.get(key) if isinstance(old, dict) else None
        if not isinstance(prior, list) or not all(type(v) is int and abs(v) <= limit for v in prior):
            prior = []
        votes[key] = (prior + [proposed])[-3:]
        if len(votes[key]) < 3:
            continue
        low, high = min(votes[key]), max(votes[key])
        if low <= 0 <= high:
            continue
        confirmed = low if low > 0 else high
        # Never backdate a newly shifted ramp into the current day. Once its
        # first midnight arrives the entire transition is immutable.
        confirmed = max(confirmed, HALF_RAMP + 1 - left)
        if confirmed:
            shifts[key] = confirmed
        else:
            shifts.pop(key, None)
    return {"day": today.isoformat(), "dates": dict(dates), "context": context,
            "shifts": shifts, "votes": votes,
            "sample": {k: v for k, v in sample.items() if k != "paired"}}


def describe(state, dates, today, shifts):
    """Show the active transition through its last day, then the next one."""
    sample = state.get("sample")
    result = dict(sample) if isinstance(sample, dict) else {}
    names = {"spring": "Wiosna", "summer": "Lato", "autumn": "Jesień", "winter": "Zima"}
    for d, season, _ in _boundaries(today.year, tuple(sorted(dates.items()))):
        shift = dict(shifts).get(d.isoformat(), 0)
        at = d + DAY * shift
        if at + HALF_RAMP * DAY <= today:
            continue
        label = names[season] if dates[season] == d.strftime("%m-%d") else "Zmiana zapasu"
        status = result.get("status", "Oczekiwanie na dzienną analizę PV.")
        if at <= today + HALF_RAMP * DAY:
            note = "Termin zablokowany na czas przejścia."
        elif shift:
            note = "Potwierdzono korektę terminu."
        elif (d-today).days > 42:
            note = "Poza okresem oceny najbliższej zmiany."
        else:
            note = "Brak potwierdzonej korekty terminu."
        return dict(result, nominal=f"{label} · {d:%d.%m.%Y}", effective=f"{at:%d.%m.%Y}",
                    shift=shift, status=f"{status} {note}")
    return result
