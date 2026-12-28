"""Load-priority grid-charge limiter and deadline current ramp.

No Home Assistant calls.  This standalone standard-library module is bundled with the HA integration.
Measurements and the attempt ledger must
come from a single validated snapshot.  A proposed value is not a device ACK.

The two explicit three-phase topologies use dedicated aggregate meters and
the total inverter rating. With external CT, utility and inverter GRID use
distinct meters, and LOAD includes the passive branch only in the utility
budget. Single-phase layouts retain their phase-specific checks. LOAD budgets ignore PV so
a sudden loss of PV cannot create additional charging headroom.
``load_w`` and ``load_phases_w`` are native LOAD measurements. Optional
``outside_load_w`` is additional demand outside LOAD: added once to the total
and conservatively once to each candidate phase budget, never to measured GRID.
Measured battery charging minus all positive native GRID import gives a
conservative credit for local/PV surplus. It is not an exact PV-source meter.
The current register is never treated as actual grid charging power.
"""
from __future__ import annotations

import math


ORDINARY_INTERVAL_SECONDS = 600
ORDINARY_RETRY_BACKOFF_SECONDS = 60
ORDINARY_DEADBAND_A = 5
ORDINARY_MAX_STEP_A = 20
# Measurement attribution and aggregate feedback cross independent W/V
# sensors. These deadbands do not relax any configured current/GRID cap.
PV_CREDIT_TOLERANCE_W = 200
BATTERY_POWER_TOLERANCE_W = 200


def _number(value):
    return (not isinstance(value, bool) and isinstance(value, (int, float))
            and math.isfinite(value))


def _vector(value):
    return (isinstance(value, (list, tuple)) and len(value) == 3
            and all(_number(v) for v in value))


def _phase_configuration(g):
    """Validate the physical layout; omitted values retain the 1.x contract.

    Three-element vectors are retained at the boundary, including for a
    single-phase inverter. The caller puts its native port/LOAD measurements
    at the actual utility phase index and zeroes the other two positions.
    Utility CT vectors may still contain all three phases.
    """
    inverter = g.get("inverter_phases", 3)
    connection = g.get("connection_phases", 3)
    index = g.get("inverter_phase_index", 0)
    if (type(inverter) is not int or inverter not in (1, 3)
            or type(connection) is not int or connection not in (1, 3)
            or type(index) is not int or index not in (0, 1, 2)
            or inverter > connection or connection == 1 and index != 0):
        return None
    return inverter, connection, index


def calculate_grid_charge_cap(g: dict) -> dict:
    """Return an instantaneous upper bound; never grant a time-based override."""
    layout = _phase_configuration(g)
    single = layout is not None and layout[0] == 1
    balanced = not single and g.get("grid_charge_balanced") is True
    aggregate = layout is not None and layout[:2] == (3, 3) and isinstance(g.get("external_ct"), bool)
    phase_model = (("aggregate_ct" if g["external_ct"] else "aggregate_load") if aggregate
                   else "single_phase" if single
                   else "balanced" if balanced else "conservative")
    result = dict(cap_a=0, planning_cap_a=0, bms_cap_a=0, converter_cap_a=0,
                  deye_cap_a=0, actuator_cap_a=0, inverter_port_planning_cap_a=0,
                  inverter_port_excess_w=None, connection_grid_excess_w=None,
                  inverter_port_within_limits=False,
                  hard_current_cap_a=0, feedback_cap_a=0,
                  battery_charge_excess_a=None, pv_surplus_credit_w=None,
                  grid_excess_w=None, grid_within_limits=False,
                  phase_model=phase_model,
                  telemetry_ok=False, reason="telemetry_invalid", power_per_a_w=0.0)
    values = [g.get(k) for k in ("load_w", "grid_w", "battery_voltage_v", "current_a")]
    loads, grids = g.get("load_phases_w"), g.get("grid_phases_w")
    port, port_load = g.get("grid_port_w"), g.get("grid_port_load_w")
    ports, port_loads = g.get("grid_port_phases_w"), g.get("grid_port_load_phases_w")
    battery = g.get("battery_power_w")
    battery_total = g.get("battery_total_cap_a")
    if not (layout is not None and g.get("telemetry_valid") is True and all(_number(v) for v in values)
            and all(_number(v) for v in (port, port_load, battery, battery_total))
            and _vector(loads) and _vector(grids) and _vector(ports) and _vector(port_loads)):
        return result
    if single:
        _, connection, index = layout
        # Non-connected native phases cannot silently become charging
        # headroom. Missing/unknown data must be rejected, never zero-filled
        # here. Only the coordinator can construct structural zeroes.
        native_vectors = (ports, port_loads)
        utility_vectors = (grids, loads) if connection == 1 else ()
        if any(vector[i] != 0 for vector in (*native_vectors, *utility_vectors)
               for i in range(3) if i != index):
            return result
    load, grid, voltage, current = values
    if not (-200 <= load <= 60000 and -60000 <= grid <= 60000
            and all(-200 <= v <= 30000 for v in loads)
            and all(-30000 <= v <= 30000 for v in grids)
            and -60000 <= port <= 60000 and -200 <= port_load <= 60000
            and all(-30000 <= v <= 30000 for v in ports)
            and all(-200 <= v <= 30000 for v in port_loads)
            and -60000 <= battery <= 60000 and 0 <= battery_total <= 1000
            and 40 <= voltage <= 65 and 0 <= current <= 1000):
        return result
    total = g.get("total_limit_w", 12000)
    phase = g.get("phase_limit_w", 5000)
    eta = g.get("charge_efficiency", .9)
    storage_eta = g.get("charge_storage_efficiency", .95)
    bms = g.get("bms_cap_a", 0)
    deye, actuator = g.get("deye_cap_a"), g.get("actuator_cap_a")
    slot_current = g.get("g11_slot_current_cap_a")
    if slot_current is not None and (not _number(slot_current) or not 0 <= slot_current <= 1000):
        return result
    slot_cap = math.floor(slot_current) if slot_current is not None else 1000
    outside = g.get("outside_load_w", 0)
    converter_total = g.get("conversion_total_limit_w", 12000)
    converter_phase = g.get("conversion_phase_limit_w", 5000)
    port_total = g.get("inverter_grid_import_limit_w")
    # In Zero Export To CT the inverter's nominal conversion rating is not
    # a limit on utility import. Only an independently known import limit
    # may constrain the native port. A missing key is still invalid.
    port_limited = not (g.get("external_ct") is True
                        and "inverter_grid_import_limit_w" in g and port_total is None)
    # The asymmetric output rating is not a phase rating for GRID import.
    # Both mapped three-phase topologies use the native GRID sum.
    port_phase = g.get("inverter_grid_phase_limit_w")
    if port_limited and not aggregate and not (_number(port_phase) and 0 < port_phase <= 500000):
        return result
    if not (all(_number(v) for v in (total, phase, eta, bms, outside,
                                     converter_total, converter_phase, deye, actuator,
                                     storage_eta))
            and 0 < total <= 30000 and 0 < phase <= 15000
            and .5 <= eta <= 1 and 0 <= bms <= 1000 and 0 <= outside <= 60000
            and .5 <= storage_eta <= 1
            and 0 <= deye <= 1000 and 0 <= actuator <= 1000
            and (not port_limited or _number(port_total) and 0 < port_total <= 1000000)
            and 0 < converter_total <= 1000000 and 0 < converter_phase <= 500000):
        return result
    per_amp = voltage / eta
    # Dedicated sums are authoritative for each three-phase boundary.
    # In CT mode load_w already includes the branch between GRID and CT.
    whole_load = max(load, sum(max(v, 0) for v in loads), 0) + outside
    phase_load = max(loads[layout[2]], 0) if single else max(max(loads), 0)
    native_load = max(port_load, sum(max(v, 0) for v in port_loads), 0)
    if aggregate:
        whole_load = max(load, 0) + outside
        native_load = max(port_load, 0)
    load_budget = total - whole_load
    if not balanced and not aggregate:
        load_budget = min(load_budget, phase - phase_load - outside)
    measured_grid = grid if aggregate else max(grid, sum(grids))
    grid_excess = max(measured_grid - total, 0)
    if not aggregate and not balanced:
        grid_excess = max(grid_excess, max(grids) - phase)
    other_phase_excess = (max((grids[i] - phase
                              for i in range(3) if i != layout[2]), default=0)
                          if single and layout[1] == 3 else 0)
    # The inverter GRID port is a separate bottleneck from the utility CT.
    # Only native LOAD traverses that port when utility power supplies LOAD;
    # passive loads between CT and GRID are already in the utility budget.
    native_phase_load = max(port_loads[layout[2]], 0) if single else max(max(port_loads), 0)
    # Use the exact configured connection and native Deye power limits.
    # Limit enforcement and live overload feedback remain independent.
    measured_port = port if aggregate else max(port, sum(ports))
    port_excess = 0
    port_budget = None
    if port_limited:
        port_budget = port_total - native_load
        port_excess = max(measured_port - port_total, 0)
        if not balanced and not aggregate:
            port_budget = min(port_budget, port_phase - native_phase_load)
            port_excess = max(port_excess, max(ports) - port_phase)
    excess = max(grid_excess, port_excess)
    load_cap = math.floor(max(load_budget, 0) / per_amp)
    port_cap = math.floor(max(port_budget, 0) / per_amp) if port_limited else load_cap
    # Deye enforces its phase limits in hardware in the three-phase topologies.
    # Elsewhere the phase-derived budget competes with the total inverter cap.
    conversion_budget = converter_total if aggregate else (3 if balanced else 1) * converter_phase
    converter_budget = min(converter_total, max(0, conversion_budget))
    if g.get("external_ct") is True:
        port_export = max(-port, 0) if aggregate else max(-port, sum(max(-p, 0) for p in ports), 0)
        if port_export > 0:
            # Supplying LOAD and the branch upstream of GRID consumes the
            # same conversion budget even while utility CT shows no import.
            converter_budget = min(converter_budget, max(converter_total - native_load - port_export, 0))
    converter_cap = math.floor(converter_budget / per_amp)
    deye_cap, actuator_cap, bms_cap = (math.floor(v) for v in (deye, actuator, bms))
    total_battery_cap = min(battery_total, bms)
    hard_cap = min(deye_cap, actuator_cap, bms_cap, converter_cap, slot_cap,
                   math.floor(total_battery_cap))
    feedback_cap = math.floor(max(current - excess / per_amp, 0)) if excess > 0 else hard_cap
    if other_phase_excess > 0:
        # A single-phase charger cannot remedy overload on another phase.
        # Stop optional charging conservatively rather than attributing that
        # phase's W to a fictitious partial charger-current correction.
        feedback_cap = 0
    charging_w = max(-battery, 0)
    # Positive GRID can feed LOAD directly and free PV for the battery. Credit
    # only charging that remains after subtracting every possible imported W,
    # at unity conversion. Never subtract register A*V or use utility CT here.
    pv_credit = max(charging_w - max(measured_port, 0) - PV_CREDIT_TOLERANCE_W, 0)
    # This diagnostic is actionable excess beyond the power-measurement
    # deadband. The register's hard current caps above remain exact.
    battery_excess_a = max(charging_w - total_battery_cap * voltage - BATTERY_POWER_TOLERANCE_W, 0) / voltage
    if battery_excess_a > 0:
        # A physical aggregate overcurrent authorizes reduction only. An
        # inactive/zero register cannot acquire current from battery feedback.
        battery_feedback = max(current - math.ceil(battery_excess_a), 0)
        feedback_cap = min(feedback_cap, math.floor(battery_feedback))
    cap = max(0, min(hard_cap, load_cap, port_cap, feedback_cap))
    reason = ("bms_blocked" if bms < 1 else
              "battery_charge_headroom" if battery_excess_a > 0 else
              "connection_other_phase_headroom" if other_phase_excess > 0 else
              "inverter_grid_headroom" if port_excess > grid_excess else
              "grid_headroom" if grid_excess > 0 else
              "g11_slot_current_cap" if slot_current is not None and slot_cap <= min(deye_cap, actuator_cap, bms_cap, converter_cap, load_cap, port_cap, total_battery_cap) else
              "deye_charge_cap" if deye_cap <= min(actuator_cap, bms_cap, converter_cap, load_cap, port_cap) else
              "actuator_cap" if actuator_cap <= min(bms_cap, converter_cap, load_cap, port_cap) else
              "converter_cap" if converter_cap < min(bms_cap, load_cap, port_cap) else
              "inverter_grid_load_headroom" if port_cap < min(bms_cap, load_cap) else
              "load_headroom" if load_cap < bms_cap else "bms_cap")
    return dict(cap_a=cap, planning_cap_a=max(0, min(deye_cap, actuator_cap, load_cap, port_cap, slot_cap)),
                deye_cap_a=deye_cap, actuator_cap_a=actuator_cap,
                bms_cap_a=bms_cap, feedback_cap_a=feedback_cap,
                converter_cap_a=max(0, converter_cap),
                inverter_port_planning_cap_a=port_cap,
                hard_current_cap_a=max(0, hard_cap),
                battery_charge_excess_a=round(battery_excess_a, 6),
                pv_surplus_credit_w=round(pv_credit, 6),
                grid_excess_w=round(excess, 6), grid_within_limits=excess == 0,
                connection_grid_excess_w=round(grid_excess, 6),
                inverter_port_excess_w=round(port_excess, 6),
                inverter_port_limit_applies=port_limited,
                inverter_port_within_limits=port_excess == 0 if port_limited else None,
                phase_model=phase_model,
                telemetry_ok=True, reason=reason, power_per_a_w=round(per_amp, 6))


def calculate_grid_charge_increase_cap(g: dict) -> dict:
    """Bound an increase by measured GRID headroom, in addition to full caps.

    ``current_a`` is the baseline of the incremental request, not power that
    can be added back to GRID headroom. A caller enabling previously inactive
    grid charging must supply a zero baseline so the entire setting fits.
    Register acknowledgement alone does not prove physical charger power.
    """
    cap = calculate_grid_charge_cap(g)
    if not cap["telemetry_ok"]:
        return dict(increase_cap_a=0, grid_step_headroom_a=0,
                    telemetry_ok=False, reason="telemetry_invalid")
    layout = _phase_configuration(g)
    single = layout[0] == 1
    aggregate = layout[:2] == (3, 3) and isinstance(g.get("external_ct"), bool)
    measured_grid = g["grid_w"] if aggregate else max(g["grid_w"], sum(g["grid_phases_w"]))
    measured_port = g["grid_port_w"] if aggregate else max(g["grid_port_w"], sum(g["grid_port_phases_w"]))
    total_available = g.get("total_limit_w", 12000) - measured_grid
    phase_available = (g.get("phase_limit_w", 5000)
                       - (g["grid_phases_w"][layout[2]] if single else max(g["grid_phases_w"])))
    port_limited = cap["inverter_port_limit_applies"]
    port_available = g["inverter_grid_import_limit_w"] - measured_port if port_limited else None
    balanced = not single and g.get("grid_charge_balanced") is True
    # Compare each aggregate meter with its own limit before any increase.
    connection_available = total_available
    if not aggregate and not balanced:
        connection_available = min(total_available, phase_available)
    if port_limited and not balanced and not aggregate:
        native_phase_power = g["grid_port_phases_w"][layout[2]] if single else max(g["grid_port_phases_w"])
        port_available = min(port_available, g["inverter_grid_phase_limit_w"] - native_phase_power)
    available = max(0, min(connection_available, port_available) if port_limited else connection_available)
    per_amp = g["battery_voltage_v"] / g.get("charge_efficiency", .9)
    delta = math.floor(available / per_amp)
    return dict(increase_cap_a=max(0, min(cap["cap_a"], math.floor(g["current_a"] + delta))),
                grid_step_headroom_a=delta, telemetry_ok=True,
                connection_step_headroom_a=max(0, math.floor(connection_available / per_amp)),
                port_step_headroom_a=max(0, math.floor(port_available / per_amp)) if port_limited else None,
                reason="grid_step_headroom")


def _ordinary_history(g, now):
    """Accept only an explicitly validated dispatch history from the caller."""
    keys = ("ordinary_last_possible_ts", "ordinary_last_not_sent_ts")
    if (g.get("ordinary_history_known") is not True or not _number(now) or now <= 0
            or not all(key in g for key in keys)):
        return None
    possible, not_sent = (g[key] for key in keys)
    if any(value is not None and not (_number(value) and 0 <= value <= now)
           for value in (possible, not_sent)):
        return None
    return possible, not_sent


def _protective_ceiling(g, current, current_ok):
    """A stale register cannot undo a lower potentially dispatched intent.

    Runtime supplies the validated POSSIBLE intent, separately from the upper
    bound of older unconfirmed writes. Older pure callers retain their dated
    attempt ledger as a conservative intent bound.
    """
    if not current_ok:
        return 0
    now = g.get("now_ts")
    if not _number(now) or now <= 0 or any(
            value is not None and (not _number(value) or not 0 <= value <= now)
            for value in (g.get("last_attempt_ts"), g.get("ordinary_last_possible_ts"),
                          g.get("ordinary_last_not_sent_ts"), g.get("ordinary_last_positive_possible_ts"))):
        return 0
    if any(key in g for key in ("current_intent_known", "current_intent_virgin", "last_possible_current_a")):
        if g.get("current_intent_known") is not True or "last_possible_current_a" not in g:
            return 0
        intent = g.get("last_possible_current_a")
        if intent is None:
            return current if g.get("current_intent_virgin") is True else 0
    else:
        now, at, intent = (g.get(key) for key in ("now_ts", "last_attempt_ts", "last_attempt_a"))
        if not (g.get("ordinary_history_known") is True and _number(now) and now > 0
                and _number(at) and 0 <= at <= now):
            return 0
    if not _number(intent) or not 0 <= intent <= 1000:
        return 0
    return min(current, intent)


def _protective_setting(ceiling, cap):
    # Quantize only a cap that actually requires a reduction. Rounding an
    # already safe current would create another unnecessary setting change.
    if ceiling > cap:
        cap = math.floor(cap / 5) * 5 if cap >= 5 else math.floor(cap)
    return math.floor(min(ceiling, cap))


def charge_at_available_power(g):
    """Use the available cap in priority windows and during an armed charge."""
    current = g.get("current_a")
    soc, target = g.get("soc"), g.get("target_soc")
    policy = g.get("current_policy")
    battery, voltage, grid = (g.get(key) for key in ("battery_power_w", "battery_voltage_v", "grid_port_w"))
    # An enabled slot and a positive register alone are not charging evidence.
    live_charge = (all(_number(value) for value in (battery, voltage, grid)) and 40 <= voltage <= 65
                   and battery < -voltage and grid > 0)
    continuing = (g.get("use_available_power_while_charging") is True and g.get("grid_charge_active") is True
                  and _number(current) and current > 0 and _number(soc) and _number(target) and soc < target
                  and isinstance(policy, dict) and policy.get("stopped") is False and live_charge)
    return (g.get("cheap_window") is True and (g.get("fast_target_charge") is True or
            continuing))


def calculate_grid_charge(g: dict, *, ordinary_policy=None) -> dict:
    """Propose a bounded setting; persist its ledger before attempting a write.

    Required snapshot fields are described by the cap function and integration
    coordinator snapshot builder. ``cheap_window`` denotes a validated current tariff window,
    not a forecast for a future slot. ``emergency_allowed`` is the summer plan's
    permission. Below the configured minimum (default 40%) is itself a
    cheap-window reserve emergency. This minimum is a reserve floor, not a
    weather-dependent charging target.

    The timing below describes the default proposal policy in this function.
    The running EMS schedules ordinary dispatch through scheduled_current,
    including its distinct overnight interval.

    An unknown/future history or attempt ledger prevents ordinary changes.
    The dispatch clock includes every potentially sent current setting,
    including safety reductions. Ordinary writes require 600 seconds since
    that dispatch, 60 seconds since a certainly not-sent attempt, and at least
    5 A of actual setting change, except a safe nonzero start from zero. A
    step is at most 20 A. A readback different
    from the last attempt can only retry that proposal, never stack another
    increase. Only a validated virgin history may start immediately.
    The caller must supply fresh telemetry (<=30 s, proper units, not restored).
    """
    cap = calculate_grid_charge_cap(g)
    current = g.get("current_a")
    current_ok = _number(current) and 0 <= current <= 1000
    current = current if current_ok else 0
    pending = g.get("pending_current_a")
    pending_ok = pending is None or (_number(pending) and 0 <= pending <= 1000)
    # An inactive charger may add the entire register setting when enabled.
    # Reduce a pre-existing high setting to that absolute start budget first.
    if cap["telemetry_ok"] and g.get("grid_charge_active") is not True:
        start_cap = calculate_grid_charge_increase_cap({**g, "current_a": 0})["increase_cap_a"]
        if start_cap < cap["cap_a"]:
            cap = dict(cap, cap_a=start_cap, reason="grid_start_headroom")
    pending_unsafe = pending_ok and pending is not None and pending > cap["cap_a"]
    now = g.get("now_ts")
    attempted_at, attempted_a = g.get("last_attempt_ts"), g.get("last_attempt_a")
    ledger_ok = (all(_number(v) for v in (now, attempted_at, attempted_a))
                 and now > 0 and 0 <= attempted_at <= now and 0 <= attempted_a <= 1000)
    age = now - attempted_at if ledger_ok else -1
    protective_ceiling = _protective_ceiling(g, current, current_ok)
    if g.get("safety_only") is True:
        candidate = _protective_setting(protective_ceiling, cap["cap_a"]) if current_ok and pending_ok else 0
        same_attempt = ledger_ok and abs(attempted_a - candidate) < .01
        change = not current_ok or not pending_ok or pending_unsafe or abs(current - candidate) >= .01
        return dict(cap, need_a=0, next_a=candidate,
                    write=change and (not same_attempt or age >= 10), safety=True,
                    reason="safety_" + cap["reason"] if change else "safety_hold",
                    unreachable=False, gap_kwh=0, projected_soc=None,
                    total_charge_pace_w=None, net_grid_need_w=None,
                    net_grid_need_status="safety_only")
    soc, target, hours = g.get("soc"), g.get("target_soc"), g.get("remaining_h")
    capacity = g.get("capacity_kwh", 66)
    minimum = g.get("minimum_soc_percent", 40)
    lower_bound = g.get("minimum_soc_lower_bound", 40)
    soc_ok = (g.get("soc_valid") is True
              and all(_number(v) for v in (soc, target, hours, capacity, minimum, lower_bound))
              and 0 <= soc <= 100 and 5 <= lower_bound <= minimum <= 90
              and minimum <= target <= 100 and 0 < hours <= 24
              and 1 <= capacity <= 1000)
    allowed = (g.get("cheap_window") is True and soc_ok
               and (g.get("winter") is True or g.get("emergency_allowed") is True or soc < minimum))
    gap = max((target - soc) * capacity / 100, 0) if soc_ok else 0
    voltage = g.get("battery_voltage_v")
    storage_eta = g.get("charge_storage_efficiency", .95)
    power_valid = (_number(voltage) and 40 <= voltage <= 65
                   and _number(storage_eta) and .5 <= storage_eta <= 1)
    scheduled_pace = gap * 1000 / hours / storage_eta if allowed and power_valid else 0
    total_pace = scheduled_pace
    if allowed and power_valid and cap["telemetry_ok"]:
        # A regular window can wait for PV before starting. During an armed
        # charge use the safe cap when PV still leaves scheduled demand.
        pv_covers_plan = total_pace <= cap["pv_surplus_credit_w"]
        priority = g.get("fast_target_charge") is True
        if (soc < minimum or gap > 0 and charge_at_available_power(g)
                and (priority or not pv_covers_plan)):
            total_pace = max(total_pace, min(g["battery_total_cap_a"], g["bms_cap_a"]) * voltage)
    net_need = (max(total_pace - cap["pv_surplus_credit_w"], 0)
                if cap["telemetry_ok"] else None)
    need = math.ceil(net_need / voltage) if allowed and power_valid and net_need is not None else 0
    wanted = min(cap["cap_a"], need)
    # Running at the cap is a rate decision. Judge reachability against the
    # actual energy gap and remaining time, with the same live PV credit.
    unreachable = (allowed and power_valid and cap["telemetry_ok"]
                   and scheduled_pace > cap["cap_a"] * voltage + cap["pv_surplus_credit_w"])
    projected = (min(100, soc + cap["cap_a"] * voltage / 1000 * hours * storage_eta / (capacity / 100))
                 if soc_ok and power_valid else None)
    # Missing demand is not a measured zero. Report which prerequisite was
    # unavailable, independently of the actuator's later stop/hold reason.
    net_status = ("telemetry_invalid" if not cap["telemetry_ok"] else
                  "battery_power_inputs_invalid" if not power_valid else
                  "soc_invalid" if g.get("soc_valid") is not True or not _number(soc) or not 0 <= soc <= 100 else
                  "deadline_invalid" if not _number(hours) or not 0 < hours <= 24 else
                  "target_invalid" if not soc_ok else "calculated")
    result = dict(cap, need_a=need, next_a=current, write=False, safety=False,
                  unreachable=bool(unreachable),
                  gap_kwh=round(gap, 6), projected_soc=round(projected, 3) if projected is not None else None,
                  total_charge_pace_w=round(total_pace, 6) if power_valid and soc_ok else None,
                  net_grid_need_w=round(net_need, 6) if net_need is not None and power_valid and soc_ok else None,
                  net_grid_need_status=net_status)
    # No charge, a failed snapshot and lower load/BMS limits take precedence
    # over all time/ramp gates. Identical failed writes are retried, not flooded.
    force_zero = not allowed or (need == 0 and g.get("taper_to_zero") is not True) or not cap["telemetry_ok"] or not pending_ok
    safety = (not current_ok or current > cap["cap_a"] or current > protective_ceiling
              or pending_unsafe or force_zero)
    if safety:
        candidate = 0 if force_zero or not current_ok else _protective_setting(protective_ceiling, cap["cap_a"])
        same_attempt = ledger_ok and abs(attempted_a - candidate) < .01
        change = (not current_ok or not pending_ok or pending_unsafe
                  or (force_zero and pending is not None and pending > 0)
                  or abs(current - candidate) >= .01)
        result.update(next_a=candidate, safety=True,
                      write=change and (not same_attempt or age >= 10),
                      reason=("pending_current_invalid" if not pending_ok else
                              "telemetry_invalid" if not cap["telemetry_ok"] else
                              "window_or_policy_blocked" if not allowed else
                              cap["reason"] if need == 0 and gap > 0 and
                                  (cap["cap_a"] == 0 or cap["battery_charge_excess_a"] > 0) else
                              "pv_covers_charge_need" if need == 0 and gap > 0 and cap["pv_surplus_credit_w"] > 0 else
                              "target_reached" if need == 0 else cap["reason"]))
        return result
    history = _ordinary_history(g, now)
    if history is None:
        result["reason"] = "dispatch_history_unknown"
        return result
    possible, not_sent = history
    first_attempt = (attempted_at is None and attempted_a is None and possible is None)
    if not (ledger_ok or first_attempt):
        result["reason"] = "ledger_missing_or_future"
        return result
    if ordinary_policy is not None:
        return ordinary_policy(g, result)
    unconfirmed = ledger_ok and abs(current - attempted_a) >= .01
    if possible is not None and now - possible < ORDINARY_INTERVAL_SECONDS:
        result["reason"] = "awaiting_readback" if unconfirmed else "ramp_wait"
        return result
    if not_sent is not None and now - not_sent < ORDINARY_RETRY_BACKOFF_SECONDS:
        result["reason"] = "dispatch_retry_wait"
        return result
    if unconfirmed:
        wanted = min(attempted_a, wanted)
    difference = wanted - current
    starting = current == 0 and difference > 0
    if abs(difference) < ORDINARY_DEADBAND_A and not starting:
        result["reason"] = "deadband"
        return result
    candidate = (min(wanted, current + ORDINARY_MAX_STEP_A) if difference > 0
                 else max(wanted, current - ORDINARY_MAX_STEP_A))
    if difference > 0:
        increase = calculate_grid_charge_increase_cap(g)
        result.update(increase)
        candidate = min(candidate, increase["increase_cap_a"])
    candidate = math.floor(candidate) if difference > 0 else math.ceil(candidate)
    # Test the final setting difference as well: GRID clipping to 1--4 A must
    # not turn a large requested increase into another small ordinary write.
    if (abs(candidate - current) < ORDINARY_DEADBAND_A
            and not (starting and candidate > 0)):
        result["reason"] = "grid_step_headroom" if difference > 0 else "deadband"
        return result
    result.update(next_a=candidate, write=True,
                  reason="retry_unconfirmed" if unconfirmed else
                         "ramp_up" if difference > 0 else "ramp_down")
    return result


