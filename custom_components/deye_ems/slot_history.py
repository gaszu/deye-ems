"""Display-only historical SoC, with no interpolation over missing states."""
from bisect import bisect_left, bisect_right
from datetime import datetime


def add_actual_soc(rows, history):
    """State held by HA at each boundary, independently of saved forecasts."""
    def stamp(value):
        try:
            at = datetime.fromisoformat(value)
            return at.timestamp() if at.tzinfo is not None else None
        except (ValueError, TypeError):
            return None

    through = stamp(history.get("through"))
    # Duplicate timestamps follow Recorder order, even for a transition to None.
    samples = sorted(((at, value) for raw, value in history.get("samples", [])
                      if (at := stamp(raw)) is not None), key=lambda item: item[0])
    times = [at for at, _ in samples]

    def value_at(raw):
        at = stamp(raw)
        if at is None or through is None or at > through:
            return None
        index = bisect_right(times, at) - 1
        value = samples[index][1] if index >= 0 else None
        return value if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 100 else None

    return [{**row, "actual_soc_start_percent": value_at(row["start"]),
             "actual_soc_end_percent": value_at(row["end"]),
             "actual_soc_source": "ha_recorder"} for row in rows]


def timeline_samples(start, through, samples, cuts=()):
    """Bound the public trace independently of Recorder reporting frequency.

    Read the state held at quarter hours, not the next sample. Keep explicit
    unavailability even if a sensor drops and recovers within the same bucket.
    Walk by epoch so both occurrences of a repeated local hour survive.
    """
    begin, stop = int(start.timestamp()), through.timestamp()
    states = {}
    for stamp, value in samples:
        at = datetime.fromisoformat(stamp).timestamp()
        if at <= stop:
            states[at] = value
    ordered = sorted(states)
    result = []
    pos, held = 0, None
    for at in sorted({*range(begin, int(stop), 900), stop, *(t for t in cuts if begin < t < stop)}):
        gap = False
        while pos < len(ordered) and ordered[pos] <= at:
            held = states[ordered[pos]]
            gap |= held is None
            pos += 1
        result.append({"at": datetime.fromtimestamp(at, through.tzinfo).isoformat(),
                       "soc": held, "gap_before": gap})
    return result


def charge_origin(battery, port, load, pv, utility=None):
    """Conservative power balance in W; positive permission is not proof of charging."""
    from math import isfinite
    if any(type(v) not in (int, float) or not isfinite(v) or abs(v) > 1000000
           for v in (battery, port, load, pv, utility if utility is not None else port)):
        return None
    if pv < 0 or load < 0:
        return None
    if battery >= 0:
        return "idle"
    if utility is not None:
        # CT mode LOAD includes the passive branch. Subtract it once to
        # reconcile with the inverter port, just as ct_load_balance does.
        branch = utility-port
        if branch < -50 or branch > load+50:
            return None
        load = max(0, load-max(0, branch))
    charge = -battery
    # Meter noise and conversion losses must not become a second source.
    # A large residual could be an unmetered generator or a mismatched sensor.
    margin = max(100, .03 * charge)
    if charge < 100 or abs(port + pv - load - charge) > max(150, .12 * (load + charge)):
        return None
    if port <= 50 and pv >= charge - margin and pv > 50:
        return "pv"
    # Only the port surplus after backup demand can charge the battery.
    net = port - load
    if net <= margin:
        return None
    if pv == 0 and net >= charge - margin:
        return "grid"
    # Require both an AC surplus and DC charging beyond that surplus.
    # Import alone while PV can cover charging is inconclusive.
    if pv > margin and charge > pv + margin and charge > net + 50:
        return "mixed"
    return None


def _power_series(states):
    """Retain invalid transitions. Never slide a later report backwards."""
    from math import isfinite
    samples = {}
    for state in states:
        stamp = state.last_updated
        if stamp.tzinfo is None:
            continue
        value = None
        scale = {"W": 1, "kW": 1000}.get(state.attributes.get("unit_of_measurement"))
        if scale and not state.attributes.get("restored"):
            try:
                watts = float(state.state) * scale
                if isfinite(watts):
                    value = watts
            except (TypeError, ValueError, OverflowError):
                pass
        samples[stamp.timestamp()] = value
    return sorted(samples), samples


def _setting_series(states):
    """Recorder's held grid-charge limit; zero A is a prohibition, not a power reading."""
    from math import isfinite
    samples = {}
    for state in states:
        stamp = state.last_updated
        if stamp.tzinfo is None:
            continue
        value = None
        if state.attributes.get("unit_of_measurement") == "A" and not state.attributes.get("restored"):
            try:
                current = float(state.state)
                if isfinite(current) and current >= 0:
                    value = current
            except (TypeError, ValueError, OverflowError):
                pass
        samples[stamp.timestamp()] = value
    return sorted(samples), samples


def _zero_setting(series, start, end):
    """True for confirmed zero throughout, False for no zero, None for partial zero.

    A missing/invalid state never proves zero. A change at the right boundary
    belongs to the next interval. No use of the live setting in past history.
    """
    times, samples = series
    index = bisect_right(times, start)-1
    values = ([samples[times[index]]] if index >= 0 else [None])
    values += [samples[t] for t in times[bisect_right(times, start):bisect_left(times, end)]]
    if all(v == 0 for v in values):
        return True
    if any(v == 0 for v in values):
        return None
    return False


def _pv_without_grid(battery, pv):
    """Measured charging and PV confirm the only enabled charging source.

    A contradictory sample or missing PV remains unknown; transient GRID/CT
    imports for loads are irrelevant while the historical inverter limit is zero.
    """
    from math import isfinite
    if any(type(v) not in (int, float) or not isfinite(v) or abs(v) > 1000000
           for v in (battery, pv)) or pv < 0:
        return None
    if battery >= 0:
        return "idle"
    charge = -battery
    return "pv" if charge >= 100 and pv > 50 and pv >= charge-max(100, .03*charge) else None


def _origin_between(series, start, end, allowed, setting=((), {})):
    # Evaluate every recorded battery report. Require coverage at both
    # edges and reject gaps, stale channels and asynchronous snapshots.
    times = series[0][0]
    stamps = times[bisect_left(times, start):bisect_left(times, end)]
    if len(stamps) < 2 or end - stamps[-1] > 60:
        return None
    found = set()
    last = start
    count = covered = energy = confirmed = grid_count = 0
    for stamp, until in zip(stamps, stamps[1:]+[end]):
        seconds = min(60, until-stamp)
        watts = max(0, -(series[0][1][stamp] or 0))
        energy += watts*seconds
        if stamp - last > 60:
            return None
        values = []
        # Device channels arrive in arbitrary order. Match the nearest
        # report in this same interval, never across a zone boundary.
        zero = _zero_setting(setting, stamp, min(until, end))
        channels = (series[0], series[3]) if zero is True else series
        for times, samples in channels:
            i = bisect_left(times, stamp)
            nearest = min((t for t in times[max(0, i-1):i+1] if start <= t < end),
                          key=lambda t: abs(t-stamp), default=None)
            if nearest is None or abs(nearest-stamp) > 10 or samples[nearest] is None:
                break
            values.append(samples[nearest])
        origin = (None if zero is None or len(values) != len(channels) else
                  _pv_without_grid(*values) if zero is True else charge_origin(*values))
        if origin is None:
            # With a confirmed 0 A register, conflicting measured frames do not
            # create a second charging source. They still break power evidence
            # if a channel is missing. Count energy/time only when confirmed.
            if zero is True and len(values) == len(channels):
                last = stamp
            continue
        covered += seconds
        confirmed += watts*seconds
        if origin != "idle":
            count += 1
            found.add(origin)
            grid_count += origin in ("grid", "mixed")
        last = stamp
    if count < 2 or covered < .75*(end-start) or confirmed < .75*energy or end-last > 60:
        return None
    if found == {"pv"}:
        return "pv"
    # One isolated AC imbalance cannot label a full quarter hour as grid
    # charging. An ambiguous real import remains unclassified, not invented PV.
    if grid_count < 2:
        return None
    if type(allowed) is not bool:
        return None
    return ("grid" if found == {"grid"} else "mixed") + ("_allowed" if allowed else "_forbidden")


def annotate_charging(trace, zones, entities, records, setting_records=()):
    """Called in the Recorder worker. Only short source codes leave this layer."""
    if not all(entities) or len(set(entities)) != len(entities):
        return trace
    series = [_power_series(records.get(entity, [])) for entity in entities]
    setting = _setting_series(setting_records)
    result = [dict(row) for row in trace]
    for before, after in zip(result, result[1:]):
        if (after["gap_before"] or before["soc"] is None or after["soc"] is None
                or after["soc"] <= before["soc"]):
            continue
        start, end = (datetime.fromisoformat(row["at"]).timestamp() for row in (before, after))
        allowed = next((permission for a, b, permission in zones if a <= start < end <= b), None)
        source = _origin_between(series, start, end, allowed, setting)
        if source:
            after["charge_before"] = source
    return result

def statistical_origin(stats, entities, start, end, allowed, setting_records=()):
    """Only whole, aligned 5-minute windows converted to W by Recorder."""
    from math import isfinite
    if start % 300 or end % 300 or end <= start:
        return None
    setting = _setting_series(setting_records)
    channels = []
    for entity in entities:
        frames = {}
        for row in stats.get(entity, ()):
            a, b = row.get("start"), row.get("end")
            a, b = (v.timestamp() if isinstance(v, datetime) else v for v in (a, b))
            if not isinstance(a, (float, int)) or not start <= a < end:
                continue
            values = [row.get(k) for k in ("min", "mean", "max")]
            if (a in frames or b != a+300 or a % 300 or
                    not all(type(x) in (int, float) and isfinite(x) for x in values)
                    or not values[0] <= values[1] <= values[2]):
                return None
            frames[a] = values
        channels.append(frames)
    found = set()
    for t in range(int(start), int(end), 300):
        zero = _zero_setting(setting, t, t+300)
        if zero is None:
            return None
        selected = (channels[0], channels[3]) if zero is True else channels
        if any(t not in c for c in selected):
            return None
        frame = [c[t] for c in selected]
        # Do not combine separate charging and discharging events into a mix.
        if frame[0][2] > 100 or any(v[0] < 0 for v in (frame[1:] if zero is True else frame[2:4])):
            return None
        origin = (_pv_without_grid if zero is True else charge_origin)(*(v[1] for v in frame))
        if origin is None:
            return None
        if origin != "idle":
            found.add(origin)
    if found == {"pv"}:
        return "pv"
    if found and type(allowed) is bool:
        return ("grid" if found == {"grid"} else "mixed") + ("_allowed" if allowed else "_forbidden")
    return None
