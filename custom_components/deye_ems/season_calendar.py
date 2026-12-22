"""Editable EMS calendar and smooth winter reserve, independent of OSD time bands."""
from datetime import date, datetime, timedelta
from functools import lru_cache
import re
from zoneinfo import ZoneInfo


WARSAW = ZoneInfo("Europe/Warsaw")
HALF_WINDOW = timedelta(days=7)

DEFAULT_SEASON_DATES = {"autumn": "10-01", "winter": "11-15", "spring": "02-15", "summer": "04-01"}


def validate_season_dates(value):
    """Require four distinct dates in cyclic order in every calendar year."""
    if not isinstance(value, dict) or set(value) != DEFAULT_SEASON_DATES.keys():
        raise ValueError("Uzupełnij wszystkie cztery daty rozpoczęcia okresów.")
    for day in value.values():
        try:
            if not isinstance(day, str) or re.fullmatch(r"[0-9]{2}-[0-9]{2}", day) is None:
                raise ValueError
            # A recurring date must exist in a non-leap year as well.
            date.fromisoformat(f"2001-{day}")
        except ValueError as error:
            raise ValueError("Wybierz prawidłowy dzień i miesiąc. 29 lutego nie może być coroczną datą.") from error
    chronological = sorted(value, key=value.get)
    first = chronological.index("autumn")
    if len(set(value.values())) != 4 or chronological[first:] + chronological[:first] != list(DEFAULT_SEASON_DATES):
        raise ValueError("Daty muszą być różne i zachować kolejność: wiosna, lato, jesień, zima.")
    return {season: value[season] for season in DEFAULT_SEASON_DATES}


def _winter_day(day, start, end):
    """The selected winter extends the previous Oct–Mar policy where needed."""
    md = day.strftime("%m-%d")
    selected = start <= md < end if start < end else md >= start or md < end
    return selected or day.month >= 10 or day.month <= 3


@lru_cache(maxsize=32)
def _windows(year, start, end, shifts=()):
    # Merge the two winter intervals BEFORE smoothing. A boundary inside a
    # continuous winter must not produce an artificial reduction in reserve.
    edges = []
    for y in range(year - 2, year + 3):
        for md in sorted({start, end, "04-01", "10-01"}):
            day = date.fromisoformat(f"{y:04d}-{md}")
            after = _winter_day(day, start, end)
            if after != _winter_day(day - timedelta(days=1), start, end):
                # Shift only real edges of the merged policy. A moved
                # label inside winter must not create another reserve ramp.
                moved = day + timedelta(days=dict(shifts).get(day.isoformat(), 0))
                edges.append((datetime(moved.year, moved.month, moved.day, tzinfo=WARSAW), after))
    windows = []
    for (prev, _), (at, rising), (following, _) in zip(edges, edges[1:], edges[2:]):
        # A short user-defined period must still reach its full value. Adjacent
        # ramps can meet at the midpoint but may never overlap.
        half = min(HALF_WINDOW, (at - prev) / 2, (following - at) / 2)
        windows.append(((at - half).timestamp(), at.timestamp(), (at + half).timestamp(), rising))
    return windows


def winter_share(value, now, shifts=()):
    """Weight for the optional reserve only. Never change tariff or BMS limits."""
    local = now.astimezone(WARSAW)
    start, end = value["winter"], value["spring"]
    stamp = local.timestamp()
    for left, middle, right, rising in _windows(local.year, start, end, shifts):
        if stamp < left:
            return float(not rising)
        if left <= stamp <= right:
            # Use elapsed seconds on each side so the centre remains at local
            # midnight even across a 23/25-hour day. Smoothstep has flat ends.
            x = ((stamp - left) / (middle - left) / 2 if stamp <= middle
                 else .5 + (stamp - middle) / (right - middle) / 2)
            weight = x * x * (3 - 2 * x)
            return weight if rising else 1 - weight
    return float(_winter_day(local, start, end))


def season_calendar(value, now, shifts=()):
    """Expose the editable period separately from the weight used by planning."""
    day = now.astimezone(WARSAW).date()
    delta = dict(shifts)
    events = [(d + timedelta(days=delta.get(d.isoformat(), 0)), season)
              for y in range(day.year - 2, day.year + 3) for season, md in value.items()
              for d in (date.fromisoformat(f"{y}-{md}"),)]
    current = max(event for event in events if event[0] <= day)[1]
    # The PV assessment may still describe a boundary that just passed, or
    # a reserve-only change. The next season is always a future calendar
    # event. Include a second future year for December dates shifted to January.
    next_date, next_period = min(event for event in events if event[0] > day)
    return {"dates": dict(value), "period": current, "control_enabled": True,
            "next_period": next_period, "next_date": next_date.isoformat(),
            "winter_percent": round(winter_share(value, now, shifts) * 100, 1)}
