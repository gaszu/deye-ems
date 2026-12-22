"""Display-only historical SoC, with no interpolation over missing states."""
from bisect import bisect_right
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


def timeline_samples(start, through, samples):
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
    for at in [*range(begin, int(stop), 900), stop]:
        gap = False
        while pos < len(ordered) and ordered[pos] <= at:
            held = states[ordered[pos]]
            gap |= held is None
            pos += 1
        result.append({"at": datetime.fromtimestamp(at, through.tzinfo).isoformat(),
                       "soc": held, "gap_before": gap})
    return result
