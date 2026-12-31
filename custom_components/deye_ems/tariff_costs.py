"""Read-only comparison of one metered import profile under TAURON tariffs."""
from datetime import datetime, timezone
from math import isfinite

from .tariff_calendar import _clock, polish_holiday

RATES = {"G11": ("flat",), "G12": ("low", "high"),
         "G12w": ("low", "high"), "G13": ("low", "morning", "evening")}


def billing_zone(tariff, local):
    """Apply billing zones independently of the EMS control calendar."""
    hour = local.hour
    if tariff == "G11":
        return "flat"
    free = local.weekday() >= 5 or bool(polish_holiday(local.date()))
    if tariff == "G13":
        if free:
            return "low"
        winter = local.month <= 3 or local.month >= 10
        start, end = (16, 21) if winter else (19, 22)
        return "morning" if 7 <= hour < 13 else "evening" if start <= hour < end else "low"
    return "low" if (tariff == "G12w" and free or hour < 6 or 13 <= hour < 15 or hour >= 22) else "high"


def periods(now, basis):
    local = now.astimezone(_clock(basis))
    month = local.replace(day=1, hour=0, minute=0, second=0, microsecond=0, fold=0)
    year = month.replace(month=1)
    end = now.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    return month, year, end


def compare_import(rows, rates, now, basis, *, import_samples=None):
    if not isinstance(rates, dict) or set(rates) != set(RATES):
        raise ValueError("Uzupełnij stawki brutto dla wszystkich czterech taryf.")
    for tariff, zones in RATES.items():
        values = rates[tariff]
        if (not isinstance(values, dict) or set(values) != set(zones)
                or any(type(value) not in (int, float) or not isfinite(value) or not 0 <= value <= 100
                       for value in values.values())):
            raise ValueError("Podaj poprawne stawki brutto w zł/kWh dla wszystkich stref.")
    month, year, end = periods(now, basis)
    clock = _clock(basis)
    totals = {}
    for row in rows:
        try:
            start = row["start"]
            # Recorder versions expose either epoch seconds or UTC datetimes.
            stamp = start.timestamp() if isinstance(start, datetime) else float(start)
            value = row["sum"]
            if (isinstance(value, (float, int)) and isfinite(value) and value >= 0
                    and stamp % 3600 == 0 and year.timestamp() - 3600 <= stamp < end.timestamp()):
                totals[stamp] = value
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
    # An increment after a Recorder gap spans unknown tariff hours. Exclude
    # it instead of assigning the entire amount to the first recorded hour.
    samples = {stamp: value - totals[stamp - 3600] for stamp, value in totals.items()
               if stamp - 3600 in totals and value >= totals[stamp - 3600]}
    if import_samples is not None:
        samples = import_samples
    result = {}
    for name, begin in (("month", month), ("year", year)):
        selected = [(stamp, kwh) for stamp, kwh in samples.items() if stamp >= begin.timestamp()]
        costs = dict.fromkeys(RATES, 0.0)
        for stamp, kwh in selected:
            local = datetime.fromtimestamp(stamp, clock)
            for tariff in rates:
                costs[tariff] += kwh * rates[tariff][billing_zone(tariff, local)]
        result[name] = {
            "hours": len(selected), "expected_hours": max(0, int((end.timestamp()-begin.timestamp())/3600)),
            "kwh": sum(kwh for _, kwh in selected), "costs": costs,
            "savings": {tariff: costs[tariff]-costs["G13"] for tariff in RATES if tariff != "G13"},
        }
    return result
