"""Translate between the EMS reserve and the inverter low-SoC threshold."""
import math

RESERVE_MARGIN = 5


def reserve_lower_bound(low_soc):
    if (not isinstance(low_soc, (float, int)) or isinstance(low_soc, bool)
            or not math.isfinite(low_soc) or not 0 <= low_soc <= 85):
        raise ValueError("Battery low SOC musi być poprawnym odczytem od 0 do 85%.")
    return math.ceil(low_soc + RESERVE_MARGIN)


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
    return tuple(value + RESERVE_MARGIN for value in range(86)
                 if minimum <= value <= maximum
                 and abs(math.remainder(value - minimum, step)) <= min(1e-8, step * 1e-8))
