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
    """Conservative power balance in W. No switch, setpoint or forecast is evidence."""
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


def _origin_between(series, start, end, allowed):
    # Evaluate every recorded battery report. Require coverage at both
    # edges and reject gaps, stale channels and asynchronous snapshots.
    times = series[0][0]
    stamps = times[bisect_left(times, start):bisect_left(times, end)]
    if len(stamps) < 2 or end - stamps[-1] > 60:
        return None
    found = set()
    last = start
    count = covered = energy = confirmed = 0
    for stamp, until in zip(stamps, stamps[1:]+[end]):
        seconds = min(60, until-stamp)
        watts = max(0, -(series[0][1][stamp] or 0))
        energy += watts*seconds
        if stamp - last > 60:
            return None
        values = []
        # Device channels arrive in arbitrary order. Match the nearest
        # report in this same interval, never across a zone boundary.
        for times, samples in series:
            i = bisect_left(times, stamp)
            nearest = min((t for t in times[max(0, i-1):i+1] if start <= t < end),
                          key=lambda t: abs(t-stamp), default=None)
            if nearest is None or abs(nearest-stamp) > 10 or samples[nearest] is None:
                break
            values.append(samples[nearest])
        origin = charge_origin(*values) if len(values) == len(series) else None
        if origin is None:
            continue
        covered += seconds
        confirmed += watts*seconds
        if origin != "idle":
            count += 1
            found.add(origin)
        last = stamp
    if count < 2 or covered < .75*(end-start) or confirmed < .75*energy or end-last > 60:
        return None
    if found == {"pv"}:
        return "pv"
    if type(allowed) is not bool:
        return None
    return ("grid" if found == {"grid"} else "mixed") + ("_allowed" if allowed else "_forbidden")


def annotate_charging(trace, zones, entities, records):
    """Called in the Recorder worker. Only short source codes leave this layer."""
    if not all(entities) or len(set(entities)) != len(entities):
        return trace
    series = [_power_series(records.get(entity, [])) for entity in entities]
    result = [dict(row) for row in trace]
    for before, after in zip(result, result[1:]):
        if (after["gap_before"] or before["soc"] is None or after["soc"] is None
                or after["soc"] <= before["soc"]):
            continue
        start, end = (datetime.fromisoformat(row["at"]).timestamp() for row in (before, after))
        allowed = next((permission for a, b, permission in zones if a <= start < end <= b), None)
        source = _origin_between(series, start, end, allowed)
        if source:
            after["charge_before"] = source
    return result

def statistical_origin(stats, entities, start, end, allowed):
    """Only whole, aligned 5-minute windows converted to W by Recorder."""
    from math import isfinite
    if start % 300 or end % 300 or end <= start:
        return None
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
        if any(t not in c for c in channels):
            return None
        frame = [c[t] for c in channels]
        # Do not combine separate charging and discharging events into a mix.
        if frame[0][2] > 100 or frame[2][0] < 0 or frame[3][0] < 0:
            return None
        origin = charge_origin(*(v[1] for v in frame))
        if origin is None:
            return None
        if origin != "idle":
            found.add(origin)
    if found == {"pv"}:
        return "pv"
    if found and type(allowed) is bool:
        return ("grid" if found == {"grid"} else "mixed") + ("_allowed" if allowed else "_forbidden")
    return None
