"""Validate and describe the editable annual calendar independently of EMS control."""
from datetime import date
import re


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


def season_calendar(value, today):
    """Report the calendar period only. No planner or regulator reads it."""
    day = today.strftime("%m-%d")
    ordered = sorted(value, key=value.get)
    current = next((season for season in reversed(ordered) if value[season] <= day), ordered[-1])
    return {"dates": dict(value), "period": current, "control_enabled": False}
