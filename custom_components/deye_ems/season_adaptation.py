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


def production_days(rows, today, kwp):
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
    return _complete(points, today - 42 * DAY, 42, 3600)


def forecast_version(rows, now, issued, kwp, reference):
    """Snapshot P50 for complete future days before the 72 h planner truncation."""
    stamp = _stamp(issued)
    if (stamp is None or not 0 <= now.timestamp() - stamp <= 86400
            or not all(_number(v) and v > 0 for v in (kwp, reference))):
        return {}
    points = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        at = _stamp(row.get("period_start"))
        if at is None or at % 1800:
            continue
        p50, p10 = row.get("pv_estimate"), row.get("pv_estimate10")
        valid = _number(p50) and _number(p10) and 0 <= p10 <= p50 <= 1.5 * reference
        value = p50 * kwp / reference if valid else None
        points[at] = value if at not in points or points[at] == value else None
    daily = _complete(points, now.astimezone(ZONE).date() + DAY, 7, 1800)
    if not daily:
        return {}
    return {"issued_at": datetime.fromtimestamp(stamp, ZONE).isoformat(),
            "observed_at": now.astimezone(ZONE).isoformat(), "daily_kwh": daily}


def _calibration(days, versions, today, context):
    """Use one real day-ahead forecast per day, never a hindsight revision."""
    matched = {}
    for v in versions:
        if not isinstance(v, dict) or v.get("context") != context:
            continue
        issued, seen = _stamp(v.get("issued_at")), _stamp(v.get("observed_at"))
        if issued is None or seen is None or not _midnight(today - 10 * DAY) <= issued <= seen < _midnight(today):
            continue
        day = datetime.fromtimestamp(issued, ZONE).date() + DAY
        if seen >= _midnight(day) or day.isoformat() not in days or not isinstance(v.get("daily_kwh"), dict):
            continue
        forecast = v["daily_kwh"].get(day.isoformat())
        if _number(forecast) and forecast > 0 and issued > matched.get(day, (0,))[0]:
            matched[day] = (issued, days[day.isoformat()] / forecast)
    # Limit forecast correction to the seasonal signal. Do not rescale the
    # actual energy plan or apply site-specific Solcast factors a second time.
    factor = min(1.25, max(.75, median(v[1] for v in matched.values()))) if len(matched) >= 3 else 1.
    return factor, len(matched)


def evidence(days, version, history, today, context):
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
    factor, matches = _calibration(days, history, today, context)
    summary = {"complete_days": len(days), "forecast_days": len(future), "matches": matches,
               "correction": round(factor, 3), "evaluated": today.isoformat()}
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
