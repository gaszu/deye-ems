"""CT at the utility boundary, a passive branch, then the inverter GRID port.

Both meters use positive import towards the house/inverter. Thus branch demand
is CT minus GRID-port power, even while the inverter supplies that branch.
Deye reports total household demand on its LOAD registers in this mode.
No physical limiter or service calls are implemented by this calculation.
"""
import math

from .telemetry_diagnostics import POWER_TIME_SKEW_SECONDS


class CTBalanceError(ValueError):
    """Preserve the rejected comparison for operator diagnostics."""
    def __init__(self, reason, **details):
        super().__init__(reason)
        self.reason = reason
        self.details = details


def ct_load_balance(load, load_phases, port, port_phases, ct, ct_phases, *, aggregate=False,
                    phase_report_gap_seconds=None):
    if any(not isinstance(v, (list, tuple)) or len(v) != 3
           for v in (load_phases, port_phases, ct_phases)):
        raise ValueError("invalid_ct_measurements")
    meters = {"LOAD": (load, load_phases), "GRID": (port, port_phases), "CT": (ct, ct_phases)}
    for meter, (total, phases) in meters.items():
        for phase, value in zip(("total", "L1", "L2", "L3"), (total, *phases)):
            if (not isinstance(value, (float, int)) or isinstance(value, bool)
                    or not math.isfinite(value) or abs(value) > 60000):
                raise CTBalanceError("invalid_ct_measurements", meter=meter, phase=phase)
    for phase, value in zip(("total", "L1", "L2", "L3"), (load, *load_phases)):
        if value < -200:
            raise CTBalanceError("invalid_load_measurements", phase=phase, value_w=value)
    for meter, (total, phases) in meters.items():
        phase_sum = sum(phases)
        limit = max(300, .1 * max(abs(total), abs(phase_sum)))
        if abs(total - phase_sum) > limit:
            raise CTBalanceError("inconsistent_phase_totals", meter=meter, total_w=total,
                                 sum_w=phase_sum, limit_w=limit)
    branch = [a-b for a, b in zip(ct_phases, port_phases)]
    phase_warning = None
    # In a three-phase aggregate layout, two individually coherent but
    # non-overlapping meter reports can disagree on the distribution of the
    # same total power. A phase difference from different instants is not
    # evidence of reversed CT wiring. The totals and their direction remain
    # mandatory, and phase-specific layouts never use this fallback.
    separated = (aggregate and isinstance(phase_report_gap_seconds, (int, float))
                 and not isinstance(phase_report_gap_seconds, bool)
                 and 1 < phase_report_gap_seconds <= POWER_TIME_SKEW_SECONDS)
    for phase, ct_value, port_value in zip(("total", "L1", "L2", "L3"), (ct, *ct_phases), (port, *port_phases)):
        if ct_value-port_value < -200:
            if separated and phase != "total":
                if phase_warning is None:
                    phase_warning = dict(code="ct_phase_reports_asynchronous", phase=phase,
                        ct_w=ct_value, grid_w=port_value, difference_w=ct_value-port_value,
                        seconds=phase_report_gap_seconds, total_ct_w=ct, total_grid_w=port)
                continue
            raise CTBalanceError("negative_outside_load_check_ct_direction", phase=phase,
                                 ct_w=ct_value, grid_w=port_value, difference_w=ct_value-port_value)
    # Phase reports still independently validate each meter's total. The
    # three-phase controller budgets from the dedicated totals afterwards.
    outside = max(ct-port, 0) if aggregate else max(ct-port, sum(max(v, 0) for v in branch), 0)
    # The LOAD registers already include the branch. Remove it only when
    # estimating demand on the physical backup output for the inverter budget.
    total_load = max(load, 0) if aggregate else max(load, sum(max(v, 0) for v in load_phases), 0)
    if outside - total_load > max(300, .1 * max(outside, total_load)):
        raise CTBalanceError("ct_branch_exceeds_total_load", branch_w=outside, total_w=total_load)
    backup_load = max(total_load - outside, 0)
    # Do not allocate an asynchronous branch subtraction to individual
    # phases. Use the already validated household phase values conservatively;
    # only the independent aggregate backup estimate is authoritative here.
    backup_phases = ([max(value, 0) for value in load_phases] if phase_warning else
                     [max(value - max(branch_w, 0), 0) for value, branch_w in zip(load_phases, branch)])
    port_export = max(-port, 0) if aggregate else max(-port, sum(max(-v, 0) for v in port_phases), 0)
    return {"outside_load_w": outside,
            "total_load_w": total_load,
            "total_load_phases_w": [max(v, 0) for v in load_phases],
            "backup_load_w": backup_load, "backup_load_phases_w": backup_phases,
            "load_and_grid_output_w": backup_load + port_export,
            "grid_w": ct, "grid_phases_w": list(ct_phases),
            "phase_warning": phase_warning}
