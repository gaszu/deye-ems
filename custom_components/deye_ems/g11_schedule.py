"""User-owned, repeating six-slot G11 schedule. No HA or actuator I/O."""
from datetime import datetime, timedelta
import math
import re

G11_PROFILE = "tauron_g11_2026"


def validate_schedule(value, floor=0, ceiling=100):
    """Strictly validate the submitted register representation before saving."""
    if not isinstance(value, list) or len(value) != 6:
        raise ValueError("Harmonogram G11 musi zawierać dokładnie sześć slotów.")
    if not 0 <= floor <= ceiling <= 100:
        raise ValueError("Sprawdź minimalną rezerwę i maksymalny cel EMS.")
    result = []
    previous = -1
    for i, row in enumerate(value):
        if not isinstance(row, dict) or not {"time", "mode", "soc"} <= set(row) <= {"time", "mode", "soc", "grid_current_a"}:
            raise ValueError("Nieprawidłowy format slotu G11.")
        clock, mode, soc = row["time"], row["mode"], row["soc"]
        if not isinstance(clock, str) or re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", clock) is None:
            raise ValueError("Wpisz godziny w formacie HH:MM.")
        hour, minute = map(int, clock.split(":"))
        start = hour * 60 + minute
        if (i == 0 and start != 0) or start <= previous:
            raise ValueError("Slot 1 musi zaczynać się o 00:00, a kolejne godziny muszą rosnąć.")
        if mode not in ("charge", "discharge") or type(soc) is not int or not floor <= soc <= ceiling:
            raise ValueError(f"Slot {i+1}: wybierz tryb i całkowity SoC w zakresie {floor:g}–{ceiling:g}%.")
        # Missing current means the original automatic grid-current policy.
        # Discharge slots cannot store an active charging limit.
        amps = row.get("grid_current_a")
        if "grid_current_a" in row and (mode != "charge" or type(amps) is not int or not 0 <= amps <= 1000):
            raise ValueError(f"Slot {i+1}: prąd ładowania z sieci musi być liczbą całkowitą od 0 do 1000 A w trybie ładowania.")
        saved = dict(time=clock, mode=mode, soc=soc)
        if amps is not None:
            saved["grid_current_a"] = amps
        result.append(saved)
        previous = start
    return result


def _index(rows, now):
    minute = now.hour * 60 + now.minute
    return next(i for i in reversed(range(6)) if rows[i]["minute"] <= minute)


def compile_schedule(value, now, floor, ceiling):
    """Keep the persisted choice separate from the effective safety-clamped TOU.

    The clock is Deye's local wall clock, not the operator's tariff clock.
    On a DST transition a discontinuous/repeated hour can change the active
    slot before its nominal end; scan only transition days in elapsed time.
    """
    try:
        saved = validate_schedule(value)
        if not 0 <= floor <= ceiling <= 100 or math.ceil(floor) > math.floor(ceiling):
            raise ValueError("invalid_g11_limits")
        rows = []
        for i, row in enumerate(saved):
            hour, minute = map(int, row["time"].split(":"))
            effective = min(max(row["soc"], math.ceil(floor)), math.floor(ceiling))
            rows.append(dict(slot=i+1, time=row["time"]+":00", minute=hour*60+minute,
                             zone="flat", tier=0, grid_charge_allowed=row["mode"] == "charge",
                             soc=effective, requested_soc=row["soc"], mode=row["mode"],
                             grid_current_a=row.get("grid_current_a")))
        now = now.astimezone(now.tzinfo)
        index = _index(rows, now)
        start = now.replace(hour=rows[index]["minute"]//60, minute=rows[index]["minute"]%60, second=0, microsecond=0)
        end = (now.replace(hour=rows[index+1]["minute"]//60, minute=rows[index+1]["minute"]%60, second=0, microsecond=0)
               if index < 5 else now.replace(hour=0, minute=0, second=0, microsecond=0)+timedelta(days=1))
        day = now.replace(hour=0, minute=0, second=0, microsecond=0)
        if day.utcoffset() != (day+timedelta(days=1)).utcoffset():
            epoch = int(now.timestamp()//60)*60
            # Slot boundaries are minute-aligned; detect real transitions in
            # either direction rather than guessing a nonexistent/repeated time.
            for i in range(1, 1501):
                candidate = datetime.fromtimestamp(epoch+i*60, now.tzinfo)
                if _index(rows, candidate) != index:
                    end = candidate
                    break
            for i in range(1, 1501):
                candidate = datetime.fromtimestamp(epoch-i*60, now.tzinfo)
                if _index(rows, candidate) != index:
                    start = datetime.fromtimestamp(candidate.timestamp()+60, now.tzinfo)
                    break
        return dict(valid=True, issue=None, custom_g11=True, rows=rows, active_slot=index+1,
                    active_start=start.isoformat(), active_end=end.isoformat(),
                    clamped=any(r["soc"] != r["requested_soc"] for r in rows))
    except (ValueError, TypeError, KeyError, OverflowError):
        return dict(valid=False, issue="invalid_g11_schedule", custom_g11=True, rows=[])
