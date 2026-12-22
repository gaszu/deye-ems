"""Use one reserve value for Deye and EMS, respecting the device step."""
import math

MIN_RESERVE = 5  # Absolute minimum accepted by EMS, never added to a reading.


def reserve_lower_bound(low_soc):
    if (not isinstance(low_soc, (float, int)) or isinstance(low_soc, bool)
            or not math.isfinite(low_soc) or not 0 <= low_soc <= 90):
        raise ValueError("Battery low SOC musi być poprawnym odczytem od 0 do 90%.")
    return max(MIN_RESERVE, math.ceil(low_soc))


def reserve_bound_from_state(state):
    if (state is None or isinstance(state.state, bool) or state.attributes.get("restored", False)
            or state.attributes.get("unit_of_measurement") != "%"):
        return None
    try:
        return reserve_lower_bound(float(state.state))
    except (ValueError, TypeError):
        return None


def writable_reserves(state):
    """Whole-percent reserves represented exactly by the assigned number."""
    if reserve_bound_from_state(state) is None:
        return ()
    try:
        minimum, maximum, step = (float(state.attributes.get(key, default))
                                  for key, default in (("min", 0), ("max", 85), ("step", 1)))
    except (ValueError, TypeError):
        return ()
    if not all(map(math.isfinite, (minimum, maximum, step))) or step <= 0:
        return ()
    return tuple(value for value in range(MIN_RESERVE, 91)
                 if minimum <= value <= maximum
                 and abs(math.remainder(value - minimum, step)) <= min(1e-8, step * 1e-8))
