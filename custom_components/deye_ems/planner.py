"""Deterministic Deye energy planning, independent of HA and EMHASS.

``plan_energy`` accepts ``now`` (aware datetime or ISO string), ``soc_percent``,
and exactly 48 chronological half-hour ``forecast`` records with ``timestamp``,
``pv_p10_kw``, ``pv_p50_kw`` and ``load_kw``. The demand forecast already
includes separately modelled devices, including a heat pump if configured.
The planner consumes that total directly.
The first timestamp is the Unix half-hour containing now. Explicit offsets
disambiguate DST. A dated Solcast cache is acceptable when it covers this axis;
retrieval age alone never makes a covered forecast stale.

Default ``pv_forecast_mode=whole_system`` preserves site-specific source kW
exactly. Only explicit ``specific_profile`` mode normalizes by the source's
``pv_forecast_reference_kwp`` and multiplies by installed ``pv_peak_kwp``.
The runtime must not scale source powers a second time. Installed capacity is
required; a reference capacity is required only for explicit normalization.

Optional inputs: ``soc_valid`` (runtime freshness verdict), ``retained_targets``
(night/peak numbers or records containing soc_percent), and ``config`` using
DEFAULTS keys. The coordinator supplies a winter_share from 0 to 1 for the
current planning cycle. Standalone callers without a calendar keep the legacy
month selector. With ``pv_shortfall=True``, both valid PV scenarios contribute
zero energy until measured production recovers. Runtime owns entity/unit/restored/freshness checks. Optional
``soc_updated_at`` is checked when supplied, with a fresh same-BMS
``voltage_updated_at`` serving only as a communication anchor.
Projection requires live ``battery_charge_max_a`` (total Deye/BMS ceiling),
``grid_current_max_a`` (separate grid-only ceiling), and battery voltage.
The obsolete fixed ``charge_max_kw`` option is ignored, including saved values.

Outputs: status ok/unreachable/fallback, quality valid/invalid, generated_at,
season, targets night/peak, central projection rows and p10/p50 metrics.
They are model predictions and requested deadline targets, never device ACKs.
Invalid inputs return explicit fallback targets and EMPTY projections.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import math
from zoneinfo import ZoneInfo

# Resolve the tariff timezone at import, before planning on the event loop.
_WARSAW = ZoneInfo("Europe/Warsaw")
_ZONES = {"Europe/Warsaw": _WARSAW, "UTC": timezone.utc}

if __package__:
    from .g11_schedule import compile_schedule
    from .tariff_calendar import (calendar_context, describe_calendar, intervals_between,
        STABLE_TAURON_PROFILES, stable_tou_template, stable_tou_intervals)


# Keep the voltage report window aligned with the runtime safety checks.
BATTERY_VOLTAGE_MAX_AGE_SECONDS = 240

DEFAULTS = {
    "timezone": "Europe/Warsaw", "capacity_kwh": 66.0,
    "minimum_soc_percent": 40.0,
    "minimum_soc_lower_bound": 40.0,
    "winter_weather_soc_percent": 75.0,
    "summer_morning_soc_percent": 40.0,
    "grid_max_soc_percent": 95.0,
    "battery_charge_max_a": None, "grid_current_max_a": None,
    "battery_voltage_v": None,
    "discharge_max_kw": 10.0, "grid_import_max_kw": 12.0,
    "grid_export_max_kw": 9.0, "inverter_max_kw": 12.0,
    "grid_import_through_inverter": True,
    "eta_charge": .95, "eta_discharge": .95,
    "eta_ac_dc": .96, "eta_dc_ac": .96,
    "pv_peak_kwp": None, "pv_forecast_reference_kwp": None,
    "pv_forecast_mode": "whole_system",
}
TOLERANCE_KWH = .005


def _value(value, name, low=0, high=None):
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value) or value < low
            or high is not None and value > high):
        raise ValueError("invalid_" + name)
    return float(value)


def _time(value, zone):
    try:
        dt = value if isinstance(value, datetime) else datetime.fromisoformat(value)
        if dt.tzinfo is None or dt.utcoffset() is None:
            raise ValueError
        return dt.astimezone(zone)
    except (ValueError, TypeError, AttributeError):
        raise ValueError("invalid_aware_timestamp") from None


def _settings(raw, *, target_only=False):
    if not isinstance(raw, dict):
        raise ValueError("invalid_config")
    # Legacy margin_soc_percent is intentionally outside the allowlist.
    cfg = dict(DEFAULTS, **{k: v for k, v in raw.items() if k in DEFAULTS})
    try:
        cfg["zone"] = _ZONES[cfg["timezone"]]
    except (ValueError, TypeError, KeyError):
        raise ValueError("invalid_timezone") from None
    if type(cfg["grid_import_through_inverter"]) is not bool:
        raise ValueError("invalid_grid_import_topology")
    for key in DEFAULTS:
        if key not in ("timezone", "pv_forecast_mode", "grid_import_through_inverter"):
            if key in ("battery_voltage_v", "battery_charge_max_a", "grid_current_max_a") and cfg[key] is None and target_only:
                # Fallback may choose a reserve target without inventing
                # measured voltage/current. It returns no energy projection.
                continue
            if key in ("pv_peak_kwp", "pv_forecast_reference_kwp"):
                if cfg[key] is not None:
                    cfg[key] = _value(cfg[key], key, .1, 1000)
                continue
            cfg[key] = _value(cfg[key], key)
    if cfg["pv_forecast_mode"] not in ("whole_system", "specific_profile"):
        raise ValueError("invalid_pv_forecast_mode")
    if not (1 <= cfg["capacity_kwh"] <= 1000
            and 5 <= cfg["minimum_soc_lower_bound"] <= cfg["minimum_soc_percent"] <= 90
            and cfg["minimum_soc_percent"] <= cfg["grid_max_soc_percent"] <= 100
            and 45 <= cfg["winter_weather_soc_percent"] <= 100
            and 5 <= cfg["summer_morning_soc_percent"] <= 100
            and (target_only and cfg["battery_charge_max_a"] is None
                 or cfg["battery_charge_max_a"] is not None and 0 <= cfg["battery_charge_max_a"] <= 1000)
            and (target_only and cfg["grid_current_max_a"] is None
                 or cfg["grid_current_max_a"] is not None and 0 <= cfg["grid_current_max_a"] <= 1000)
            and (target_only and cfg["battery_voltage_v"] is None
                 or cfg["battery_voltage_v"] is not None and 40 <= cfg["battery_voltage_v"] <= 65)):
        raise ValueError("invalid_soc_configuration")
    for key in ("eta_charge", "eta_discharge", "eta_ac_dc", "eta_dc_ac"):
        if not .01 <= cfg[key] <= 1:
            raise ValueError("invalid_" + key)
    if not (0 <= cfg["discharge_max_kw"] <= 100
            and 0 < cfg["grid_import_max_kw"] <= 100
            and 0 <= cfg["grid_export_max_kw"] <= 100
            and 0 < cfg["inverter_max_kw"] <= 100):
        raise ValueError("invalid_power_configuration")
    # Both current inputs are validated live limits, never the old fixed kW
    # option. Total charging shares the Deye/BMS budget between PV and grid;
    # the separate grid setting may impose a lower grid-only ceiling.
    # These are DC terminal powers. Conversion and storage efficiencies are
    # each applied exactly once in _simulate. Target-only fallback invents no
    # measured current or voltage and returns no energy projection.
    cfg["battery_charge_max_kw"] = (min(cfg["inverter_max_kw"],
                                        cfg["battery_voltage_v"] * cfg["battery_charge_max_a"] / 1000)
                                    if cfg["battery_voltage_v"] is not None and cfg["battery_charge_max_a"] is not None else 0.)
    cfg["grid_charge_max_kw"] = (min(cfg["battery_charge_max_kw"],
                                     cfg["battery_voltage_v"] * cfg["grid_current_max_a"] / 1000)
                                 if cfg["battery_voltage_v"] is not None and cfg["grid_current_max_a"] is not None else 0.)
    cfg["summer_period"] = raw.get("summer_period") is True
    if "winter_share" in raw:
        cfg["winter_share"] = _value(raw["winter_share"], "winter_share", 0, 1)
    return cfg


def _winter(dt):
    return dt.month in (10, 11, 12, 1, 2, 3)


def _share(dt, cfg):
    # A single snapshot applies to the whole plan. The OSD clock below still
    # determines the real start and end of each protected interval.
    return cfg.get("winter_share", float(_winter(dt)))


def _winter_policy(dt, cfg):
    return _share(dt, cfg) > 0


def _summer_enabled(now, cfg):
    # The calendar period and winter weight are distinct; never apply summer
    # export priorities during a spring/autumn transition or winter ramp.
    return cfg.get("summer_period") is True and _share(now, cfg) == 0


def _summer_rows(rows, now, cfg):
    """Select the remaining forecast up to the next evidenced PV start.

    Do not invent a sunrise from a fixed tariff clock or from a flat/missing
    forecast. A sustained low-production interval must precede the next rise.
    """
    darkness = 0.
    threshold = max(.05, cfg["pv_peak_kwp"] * .005)
    selected = []
    for row in rows:
        start = max(now.timestamp(), row["epoch"])
        end = row.get("end_epoch", row["epoch"] + 1800)
        if end <= start:
            continue
        hours = (end - start) / 3600
        if row["pv_p50_kw"] > threshold and darkness >= 1.:
            return selected, datetime.fromtimestamp(start, cfg["zone"])
        darkness = darkness + hours if row["pv_p50_kw"] <= threshold else 0.
        selected.append((row, start, end, hours))
    return [], None


def _summer_flows(row, cfg, quantile):
    pv = row[quantile]
    served = min(row["load_kw"], pv * cfg["eta_dc_ac"], cfg["inverter_max_kw"])
    surplus = max(pv - served / cfg["eta_dc_ac"], 0.)
    deficit = max(row["load_kw"] - served, 0.)
    discharge = min(deficit / cfg["eta_dc_ac"], cfg["discharge_max_kw"],
                    max(cfg["inverter_max_kw"] - served, 0.) / cfg["eta_dc_ac"])
    export_limit = min(cfg["grid_export_max_kw"], max(cfg["inverter_max_kw"] - served, 0.))
    return served, surplus, deficit, discharge, export_limit


def _summer_projection(selected, soc, cfg, needs, quantile, *, optimize):
    """Evaluate one PV-only scenario, preserving power and energy balances.

    Use the conservative backward reserve for both quantiles; surplus which
    cannot be exported is captured before deferring discretionary charging.
    Never discharge to export or schedule grid charging to reach morning SoC.
    """
    capacity = cfg["capacity_kwh"]
    floor = cfg["minimum_soc_percent"] / 100 * capacity
    energy = soc / 100 * capacity
    totals = dict(import_kwh=0., export_kwh=0., curtailed_kwh=0., throughput_kwh=0.,
                  grid_charge_kwh=0., minimum_soc_percent=soc)
    output = []
    for i, (row, start, end, hours) in enumerate(selected):
        served, surplus, deficit, discharge_max, export_limit = _summer_flows(row, cfg, quantile)
        available = min(surplus, cfg["battery_charge_max_kw"],
                        max(capacity - energy, 0.) / cfg["eta_charge"] / hours)
        if optimize:
            # Required energy at the end of this interval includes future P10
            # demand. Clipping is captured without reducing feasible PV export.
            needed = max(needs[i+1] - energy, 0.) / cfg["eta_charge"] / hours
            clipped = max(surplus - export_limit / cfg["eta_dc_ac"], 0.)
            pv_charge = min(available, max(needed, clipped))
        else:
            pv_charge = available
        energy += pv_charge * cfg["eta_charge"] * hours
        discharge = min(discharge_max, max(energy - floor, 0.) * cfg["eta_discharge"] / hours)
        energy -= discharge / cfg["eta_discharge"] * hours
        imported = max(deficit - discharge * cfg["eta_dc_ac"], 0.)
        exported = min(max(surplus - pv_charge, 0.) * cfg["eta_dc_ac"], export_limit)
        curtailed = max(surplus - pv_charge - exported / cfg["eta_dc_ac"], 0.)
        totals["import_kwh"] += imported * hours
        totals["export_kwh"] += exported * hours
        totals["curtailed_kwh"] += curtailed * hours
        totals["throughput_kwh"] += (pv_charge + discharge) * hours
        final_soc = energy / capacity * 100
        totals["minimum_soc_percent"] = min(totals["minimum_soc_percent"], final_soc)
        output.append(dict(start=datetime.fromtimestamp(start, cfg["zone"]).isoformat(),
                           end=datetime.fromtimestamp(end, cfg["zone"]).isoformat(),
                           duration_h=hours, pv_kw=row[quantile], load_kw=row["load_kw"],
                           soc_percent=final_soc, reserve_at_end_percent=needs[i+1] / capacity * 100,
                           pv_charge_kw=pv_charge, battery_discharge_kw=discharge,
                           grid_import_kw=imported, grid_export_kw=exported, curtailed_kw=curtailed))
    totals["morning_soc_percent"] = energy / capacity * 100
    return totals, output


def _summer_strategy(rows, now, soc, cfg):
    """Forecast PV allocation; live coordinator independently enacts it.

    The planner cannot assume that writing a Deye grid-current register limits
    solar charging, or use a mutable total charge register as its own safety
    ceiling. Forecast flows remain a simulation, separate from actual register readbacks.
    """
    if not _summer_enabled(now, cfg):
        return None
    target = max(cfg["minimum_soc_percent"], cfg["summer_morning_soc_percent"])
    base = dict(status="unavailable", configured_morning_soc_percent=cfg["summer_morning_soc_percent"],
                effective_morning_soc_percent=target, reserve_soc_percent=cfg["minimum_soc_percent"],
                export_limit_kw=cfg["grid_export_max_kw"],
                mode="simulation", generated_at=now.isoformat())
    selected, dawn = _summer_rows(rows, now, cfg)
    if not selected or dawn is None:
        return {**base, "reason": "summer_dawn_not_confirmed"}
    capacity = cfg["capacity_kwh"]
    floor = cfg["minimum_soc_percent"] / 100 * capacity
    needs = [0.] * (len(selected)+1)
    needs[-1] = target / 100 * capacity
    for i in range(len(selected)-1, -1, -1):
        row, _, _, hours = selected[i]
        _, surplus, _, discharge, _ = _summer_flows(row, cfg, "pv_p10_kw")
        debit = discharge / cfg["eta_discharge"] * hours
        credit = min(surplus, cfg["battery_charge_max_kw"]) * cfg["eta_charge"] * hours
        needs[i] = max(floor, needs[i+1] + debit - credit)
    base10, _ = _summer_projection(selected, soc, cfg, needs, "pv_p10_kw", optimize=False)
    base50, _ = _summer_projection(selected, soc, cfg, needs, "pv_p50_kw", optimize=False)
    p10, risk_rows = _summer_projection(selected, soc, cfg, needs, "pv_p10_kw", optimize=True)
    p50, projection = _summer_projection(selected, soc, cfg, needs, "pv_p50_kw", optimize=True)
    # Reserve and zero-import priorities outrank extra export. If the cautious
    # scenario cannot reach the target, keep all available PV instead of
    # pretending a discretionary allocation is physically possible.
    reachable = p10["morning_soc_percent"] + .01 >= target
    safe = (reachable and p10["import_kwh"] <= base10["import_kwh"] + TOLERANCE_KWH
            and p50["import_kwh"] <= base50["import_kwh"] + TOLERANCE_KWH
            and p10["minimum_soc_percent"] + .01 >= cfg["minimum_soc_percent"])
    if not safe:
        p10, risk_rows = _summer_projection(selected, soc, cfg, needs, "pv_p10_kw", optimize=False)
        p50, projection = _summer_projection(selected, soc, cfg, needs, "pv_p50_kw", optimize=False)
    return {**base, "status": "ready" if safe else "reserve_priority",
            "reason": "summer_export_plan" if safe else "summer_reserve_priority",
            "morning_deadline": dawn.isoformat(), "p10": p10, "p50": p50,
            "baseline_p10": base10, "baseline_p50": base50, "rows": projection,
            "risk_rows": risk_rows, "target_reachable_p10": p10["morning_soc_percent"] + .01 >= target,
            "recommended_pv_charge_kw": risk_rows[0]["pv_charge_kw"] if safe else None}


def seasonal_fallback(share, maximum, weather, minimum):
    """No forecast: interpolate between the existing conservative targets."""
    winter = min(maximum, max(weather, minimum))
    if share == 1:
        return winter
    if share == 0:
        return maximum
    return min(maximum, math.ceil(maximum + share * (winter - maximum) - 1e-7))


def _protected(dt):
    return 7 <= dt.hour < 13 or (16 <= dt.hour < 21 if _winter(dt)
                                 else 19 <= dt.hour < 22)


def _deadlines(now, zone):
    result = []
    for day in range(4):
        date = now.date() + timedelta(days=day)
        afternoon = 16 if date.month in (10, 11, 12, 1, 2, 3) else 19
        for key, hour in (("night", 7), ("peak", afternoon)):
            at = datetime.combine(date, datetime.min.time(), tzinfo=zone).replace(hour=hour)
            if at.timestamp() > now.timestamp():
                end = at.replace(hour=13 if key == "night" else 21 if _winter(at) else 22)
                result.append({"key": key, "at": at, "end": end})
    return sorted(result, key=lambda item: item["at"].timestamp())


def _forecast(inputs, now, cfg, *, extended=False):
    installed, reference = cfg["pv_peak_kwp"], cfg["pv_forecast_reference_kwp"]
    specific = cfg["pv_forecast_mode"] == "specific_profile"
    if installed is None or specific and reference is None:
        raise ValueError("pv_capacity_missing")
    rows = inputs.get("forecast")
    if not isinstance(rows, (list, tuple)) or not (48 <= len(rows) <= 96 if extended else len(rows) == 48):
        raise ValueError("incomplete_24h_forecast")
    start = int(now.timestamp() // 1800) * 1800
    result = []
    for i, row in enumerate(rows):
        try:
            if not isinstance(row, dict):
                raise ValueError("invalid_forecast_row")
            at = _time(row.get("timestamp"), cfg["zone"])
            if abs(at.timestamp() - (start + i * 1800)) > .1:
                raise ValueError("stale_or_discontinuous_forecast_axis")
            p10 = _value(row.get("pv_p10_kw"), "pv_p10_kw", high=1000)
            p50 = _value(row.get("pv_p50_kw"), "pv_p50_kw", high=1000)
            load = _value(row.get("load_kw"), "load_kw", high=1000)
            if p10 > p50 + 1e-7:
                raise ValueError("pv_p10_exceeds_p50")
            if p50 > (reference if specific else installed) * 1.5 + 1e-7:
                raise ValueError("forecast_capacity_mismatch")
            # A correctly configured site-specific source already embeds capacity.
            # Normalize only when the user explicitly selects specific-profile mode.
            if specific:
                p10, p50 = p10 / reference * installed, p50 / reference * installed
            if inputs.get("pv_shortfall") is True:
                # Validate the unadjusted forecast first. The shortage affects the
                # energy balance without masking broken source data or its units.
                p10 = p50 = 0.
            result.append({"timestamp": at.isoformat(), "epoch": at.timestamp(),
                           "pv_p10_kw": p10, "pv_p50_kw": p50, "load_kw": load})
        except (ValueError, KeyError, TypeError):
            if extended and i >= 48:
                break
            raise
    return result


def _prefix_need(rows, item, cfg):
    debt = maximum = 0.
    begin, end = item["at"].timestamp(), item["end"].timestamp()
    for row in rows:
        hours = max(0., min(row.get("end_epoch", row["epoch"] + 1800), end) - max(row["epoch"], begin)) / 3600
        deficit = row["load_kw"] / cfg["eta_dc_ac"] - row["pv_p10_kw"]
        debt += (deficit / cfg["eta_discharge"] if deficit >= 0 else
                 -min(-deficit, cfg["battery_charge_max_kw"]) * cfg["eta_charge"]) * hours
        maximum = max(maximum, debt)
    return maximum


def _weather(rows, item, cfg):
    begin = item["at"].timestamp()
    horizon_end = rows[-1].get("end_epoch", rows[-1]["epoch"] + 1800)
    end = item["end"].timestamp()
    if item.get("virtual_checkpoint"):
        end = min(end, horizon_end)
    clear = cfg["minimum_soc_percent"]
    # This is the weather preference, not permission to exceed the grid
    # ceiling. Apply that ceiling to the final target after blending.
    weak = max(cfg["winter_weather_soc_percent"], clear)
    if end <= begin or end > horizon_end:
        return weak, None, "tail_conservative_weather"
    pv = load = 0.
    for row in rows:
        hours = max(0., min(row.get("end_epoch", row["epoch"] + 1800), end) - max(row["epoch"], begin)) / 3600
        pv += row["pv_p50_kw"] * cfg["eta_dc_ac"] * hours
        load += row["load_kw"] * hours
    coverage = pv / load if load > 0 else 1.
    strength = min(1., max(0., (coverage - .5) / .5))
    return weak - (weak - clear) * strength, coverage, "weather_and_protected_energy"


def _seasonal_target(rows, item, cfg, energy, observation, *, operator):
    """Blend only the optional energy above the common P10 requirement."""
    share = _share(item["at"], cfg)
    floor = cfg["minimum_soc_percent"]
    imported = observation["protected_import_kwh"] > TOLERANCE_KWH
    # Only an actual projected deficit calls for reserve recovery.
    # The configured floor already includes the user’s entire reserve.
    risk = imported or observation["minimum_soc_percent"] < floor - 1e-7
    # A predicted deficit must be covered in full even on the first transition
    # day. Only the extra winter reserve is weighted, before rounding once.
    base = energy if risk else floor
    if share > 0:
        weather, coverage, reason = _weather(rows, item, cfg)
        required = math.ceil(base + share * (max(energy, weather) - base) - 1e-7)
        return required, False, True, weather, coverage, reason, share
    reason = ("predicted_protected_import" if imported and not operator else
              "predicted_buffer_deficit" if risk else "solar_reserve_sufficient")
    required = math.ceil(energy - 1e-7) if risk else floor
    return required, risk, risk, None, None, reason, share


def _simulate(rows, now, soc, cfg, targets=None, quantile="pv_p10_kw"):
    energy = soc / 100 * cfg["capacity_kwh"]
    floor = cfg["minimum_soc_percent"] / 100 * cfg["capacity_kwh"]
    totals = dict(import_kwh=0., export_kwh=0., protected_import_kwh=0.,
                  grid_charge_kwh=0., throughput_kwh=0., curtailed_kwh=0.,
                  grid_limit_excess_kwh=0., minimum_soc_percent=soc,
                  maximum_soc_percent=soc)
    output, observations = [], {}
    for row in rows:
        ts = max(row["epoch"], now.timestamp())
        row_end = row.get("end_epoch", row["epoch"] + 1800)
        hours = (row_end - ts) / 3600
        if hours <= 0:
            continue
        dt = datetime.fromtimestamp(ts, cfg["zone"])
        protected = row.get("tariff_protected", _protected(dt))
        forthcoming = next((t for t in targets or [] if t["at"].timestamp() > ts), None)
        charge_allowed = (not protected and forthcoming is not None
                          and forthcoming["grid_charge_allowed"])
        threshold = (forthcoming["soc_percent"] / 100 * cfg["capacity_kwh"]
                     if charge_allowed else floor)
        custom_slot = "g11_soc" in row
        if custom_slot:
            # This is the client's physical TOU threshold, including when
            # Grid Charge is OFF. It is not a forecast-derived reserve.
            charge_allowed = row["g11_charge"]
            threshold = row["g11_soc"] / 100 * cfg["capacity_kwh"]
        before = energy
        pv = row[quantile]
        pv_load = min(row["load_kw"], pv * cfg["eta_dc_ac"], cfg["inverter_max_kw"])
        surplus = max(pv - pv_load / cfg["eta_dc_ac"], 0.)
        pv_charge = min(surplus, cfg["battery_charge_max_kw"],
                        max(cfg["capacity_kwh"] - energy, 0.) / cfg["eta_charge"] / hours)
        energy += pv_charge * cfg["eta_charge"] * hours
        deficit = max(row["load_kw"] - pv_load, 0.)
        discharge = min(deficit / cfg["eta_dc_ac"], cfg["discharge_max_kw"],
                        max(energy - threshold, 0.) * cfg["eta_discharge"] / hours,
                        max(cfg["inverter_max_kw"] - pv_load, 0.) / cfg["eta_dc_ac"])
        energy -= discharge / cfg["eta_discharge"] * hours
        grid_load = max(deficit - discharge * cfg["eta_dc_ac"], 0.)
        grid_charge = 0.
        if charge_allowed:
            remaining = hours if custom_slot else (forthcoming["at"].timestamp() - ts) / 3600
            paced = max(threshold - energy, 0.) / cfg["eta_charge"] / remaining
            # CT household load may exceed inverter output power: the utility
            # feeds the external branch directly. Only in LOAD-only mode is
            # every imported household watt routed through the inverter.
            conversion_room = (max(cfg["inverter_max_kw"] - grid_load, 0.)
                               if cfg["grid_import_through_inverter"] else cfg["inverter_max_kw"])
            # A slot sets a grid-only ceiling; PV still uses the total BMS/Deye budget.
            slot_amps = row.get("g11_grid_current_a") if custom_slot else None
            slot_kw = (slot_amps * cfg["battery_voltage_v"] / 1000
                       if slot_amps is not None else cfg["grid_charge_max_kw"])
            grid_charge = min(paced, cfg["grid_charge_max_kw"], slot_kw,
                              max(cfg["battery_charge_max_kw"] - pv_charge, 0.),
                              max(cfg["grid_import_max_kw"] - grid_load, 0.) * cfg["eta_ac_dc"],
                              conversion_room * cfg["eta_ac_dc"])
            energy += grid_charge * cfg["eta_charge"] * hours
        imported = grid_load + grid_charge / cfg["eta_ac_dc"]
        exported = min(max(surplus - pv_charge, 0.) * cfg["eta_dc_ac"],
                       cfg["grid_export_max_kw"], max(cfg["inverter_max_kw"] - pv_load, 0.))
        totals["import_kwh"] += imported * hours
        totals["export_kwh"] += exported * hours
        totals["protected_import_kwh"] += imported * hours if protected else 0.
        totals["grid_charge_kwh"] += grid_charge * hours
        totals["throughput_kwh"] += (pv_charge + grid_charge + discharge) * hours
        totals["curtailed_kwh"] += max(surplus - pv_charge - exported / cfg["eta_dc_ac"], 0.) * hours
        totals["grid_limit_excess_kwh"] += max(imported - cfg["grid_import_max_kw"], 0.) * hours
        final_soc = energy / cfg["capacity_kwh"] * 100
        totals["minimum_soc_percent"] = min(totals["minimum_soc_percent"], final_soc)
        totals["maximum_soc_percent"] = max(totals["maximum_soc_percent"], final_soc)
        output.append(dict(timestamp=row["timestamp"], duration_h=hours,
                           pv_kw=pv, load_kw=row["load_kw"], soc_percent=final_soc,
                           grid_import_kw=imported, grid_export_kw=exported,
                           grid_charge_kw=grid_charge, pv_charge_kw=pv_charge,
                           battery_discharge_kw=discharge, protected=protected))
        if "tariff_protected" in row:
            output[-1].update(timestamp=datetime.fromtimestamp(ts, cfg["zone"]).isoformat(),
                              end=datetime.fromtimestamp(row_end, cfg["zone"]).isoformat(),
                              soc_start_percent=before / cfg["capacity_kwh"] * 100)
        for target in targets or []:
            key = target["at"].isoformat()
            observed = observations.setdefault(key, {"deadline_soc_percent": None,
                                                     "minimum_soc_percent": 100.,
                                                     "protected_import_kwh": 0.})
            if abs(row_end - target["at"].timestamp()) < .1:
                observed["deadline_soc_percent"] = final_soc
            if target["at"].timestamp() <= row["epoch"] < target["end"].timestamp():
                observed["minimum_soc_percent"] = min(observed["minimum_soc_percent"],
                                                        before / cfg["capacity_kwh"] * 100, final_soc)
                observed["protected_import_kwh"] += imported * hours
    totals["final_soc_percent"] = energy / cfg["capacity_kwh"] * 100
    totals["zero_import_feasible"] = totals["import_kwh"] <= TOLERANCE_KWH
    return totals, output, observations


def _public(target):
    return {k: v for k, v in target.items() if k not in ("at", "end", "key")}


def _cache_time(value, zone):
    if not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value):
        try:
            return datetime.fromtimestamp(value, zone)
        except (ValueError, OverflowError, OSError):
            raise ValueError("invalid_cache_timestamp") from None
    return _time(value, zone)


def _cached_target(record, item, now, cfg):
    """Accept only original, dated own-plan records for this exact target."""
    if (not isinstance(record, dict) or record.get("source") != "own_deterministic_planner"
            or record.get("unreachable") is not False):
        return None
    try:
        if record.get("pv_forecast_mode") != cfg["pv_forecast_mode"]:
            return None
        for key in ("pv_peak_kwp", "pv_forecast_reference_kwp"):
            if key == "pv_forecast_reference_kwp" and cfg[key] is None and cfg["pv_forecast_mode"] == "whole_system":
                if key not in record or record[key] is not None:
                    return None
                continue
            if cfg[key] is None or _value(record.get(key), "cached_" + key, .1, 1000) != cfg[key]:
                return None
        percent = _value(record.get("soc_percent"), "cached_soc_percent",
                         cfg["minimum_soc_percent"], cfg["grid_max_soc_percent"])
        deadline = _cache_time(record.get("deadline"), cfg["zone"])
        created = _cache_time(record.get("generated_at"), cfg["zone"])
        if (deadline.timestamp() != item["at"].timestamp()
                or not 0 <= now.timestamp() - created.timestamp() <= 86400
                or created.timestamp() >= deadline.timestamp()
                or record.get("season") != ("winter" if _winter_policy(now, cfg) else "summer")
                or _winter_policy(created, cfg) != _winter_policy(now, cfg)):
            return None
        origin = next(t for t in _deadlines(created, cfg["zone"]) if t["key"] == item["key"])
        if origin["at"].timestamp() != deadline.timestamp():
            return None
        expected_emergency = not _winter_policy(now, cfg) and percent > cfg["minimum_soc_percent"]
        if (record.get("emergency") is not expected_emergency
                or record.get("grid_charge_allowed") is not (_winter_policy(now, cfg) or expected_emergency)):
            return None
        result = dict(record)
        result.update(selection_source="validated_cache", reason="dated_same_deadline_cache")
        return result
    except (ValueError, TypeError, StopIteration):
        return None


def _fallback(now, cfg, inputs, reason):
    winter = _winter_policy(now, cfg)
    retained = inputs.get("retained_targets", {})
    targets = {}
    for item in _deadlines(now, cfg["zone"]):
        key = item["key"]
        if key in targets:
            continue
        prior = retained.get(key) if isinstance(retained, dict) else None
        cached = _cached_target(prior, item, now, cfg)
        if cached is not None:
            targets[key] = cached
            if len(targets) == 2:
                break
            continue
        # A caller may retain an actual winter hardware setting as a number.
        # It can only raise the conservative fallback; it is never a cache.
        if isinstance(prior, dict):
            prior = None
        if isinstance(prior, bool) or not isinstance(prior, (int, float)) or not math.isfinite(prior):
            prior = 0
        percent = cfg["minimum_soc_percent"] if _summer_enabled(now, cfg) else seasonal_fallback(_share(now, cfg), cfg["grid_max_soc_percent"],
            max(cfg["winter_weather_soc_percent"], prior), cfg["minimum_soc_percent"])
        targets[key] = dict(soc_percent=percent, deadline=item["at"].isoformat(),
                            protected_until=item["end"].isoformat(), emergency=not winter,
                            grid_charge_allowed=True, unreachable=True,
                            required_soc_percent=None, reason="unverified_fallback",
                            source="own_conservative_fallback", generated_at=now.isoformat(),
                            pv_peak_kwp=cfg["pv_peak_kwp"],
                            pv_forecast_reference_kwp=cfg["pv_forecast_reference_kwp"],
                            pv_forecast_mode=cfg["pv_forecast_mode"],
                            season="winter" if winter else "summer",
                            selection_source="conservative_fallback")
        if len(targets) == 2:
            break
    nearest = min(targets.values(), key=lambda t: _cache_time(t["deadline"], cfg["zone"]).timestamp())
    return dict(status="fallback", quality="invalid", reason=reason,
                source="own_conservative_fallback", generated_at=now.isoformat(),
                season="winter" if winter else "summer", targets=targets, rows=[],
                p10=None, p50=None, unreachable=True,
                summer_emergency_window=None if winter else dict(
                    active=not _protected(now) and nearest["emergency"], deadline=nearest["deadline"],
                    soc_percent=nearest["soc_percent"], reason=nearest["reason"]),
                assumptions=["Fallback is not a forecast or confirmation of feasibility"])


def plan_energy(inputs: dict) -> dict:
    """Build reproducible deadline decisions and physical forward projections.

    It is a forecast-based receding-horizon heuristic, not global optimization.
    Forward rows pace grid charging to the deadline; a separate live controller
    must apply AC/phase/BMS limits and verify all hardware writes.
    """
    if not isinstance(inputs, dict):
        inputs = {}
    if isinstance(inputs.get("config"), dict) and inputs["config"].get("tariff_profile", "legacy_g13") != "legacy_g13":
        if inputs["config"].get("g11_schedule") is not None:
            return _plan_g11(inputs)
        return _plan_tariff(inputs)
    try:
        cfg = _settings(inputs.get("config", {}))
        now = _time(inputs.get("now"), cfg["zone"])
    except ValueError as exc:
        try:
            safe_config = {}
            raw_config = inputs.get("config", {})
            if isinstance(raw_config, dict):
                for name, lo, hi in (("winter_share", 0, 1), ("minimum_soc_percent", 5, 90),
                                     ("minimum_soc_lower_bound", 5, 90),
                                     ("winter_weather_soc_percent", 45, 100),
                                     ("grid_max_soc_percent", 45, 100),
                                     ("pv_peak_kwp", .1, 1000),
                                     ("pv_forecast_reference_kwp", .1, 1000)):
                    value = raw_config.get(name)
                    if (not isinstance(value, bool) and isinstance(value, (float, int))
                            and math.isfinite(value) and lo <= value <= hi):
                        safe_config[name] = value
            if isinstance(raw_config, dict):
                safe_config["summer_period"] = raw_config.get("summer_period") is True
            cfg = _settings(safe_config, target_only=True)
            now = _time(inputs.get("now"), cfg["zone"])
        except ValueError:
            return dict(status="fallback", quality="invalid", reason="invalid_clock",
                        source="own_conservative_fallback", generated_at=None,
                        season=None, targets={}, rows=[], p10=None, p50=None,
                        unreachable=True, summer_emergency_window=None)
        return _fallback(now, cfg, inputs, str(exc))
    try:
        soc = _value(inputs.get("soc_percent"), "soc_percent", high=100)
        if inputs.get("soc_valid", True) is not True:
            raise ValueError("invalid_soc_freshness")
        if "soc_updated_at" in inputs:
            age = now.timestamp() - _time(inputs["soc_updated_at"], cfg["zone"]).timestamp()
            voltage_age = (now.timestamp() - _time(inputs["voltage_updated_at"], cfg["zone"]).timestamp()
                           if "voltage_updated_at" in inputs else float("inf"))
            if age < 0 or not (age <= 1200 or 0 <= voltage_age <= BATTERY_VOLTAGE_MAX_AGE_SECONDS):
                raise ValueError("stale_soc_without_bms_communication")
        if inputs.get("load_includes_heatpump", True) is not True:
            raise ValueError("load_must_include_heatpump_once")
        rows = _forecast(inputs, now, cfg)
        horizon_end = rows[-1]["epoch"] + 1800
        all_items = [t for t in _deadlines(now, cfg["zone"])
                     if t["end"].timestamp() <= horizon_end]
        if not all_items:
            raise ValueError("forecast_missing_protected_window")
        season_winter = _winter_policy(now, cfg)
        # Solar-only observations deliberately precede emergency intervention.
        observation_items = [dict(t, soc_percent=cfg["minimum_soc_percent"], grid_charge_allowed=False)
                             for t in all_items]
        base10, base_rows10, observed = _simulate(rows, now, soc, cfg, observation_items)
        base50, _, _ = _simulate(rows, now, soc, cfg, observation_items, "pv_p50_kw")
        targets = []
        for item in all_items:
            need = _prefix_need(rows, item, cfg)
            energy_target = cfg["minimum_soc_percent"] + need / cfg["capacity_kwh"] * 100
            observation = observed[item["at"].isoformat()]
            required, emergency, allowed, weather, coverage, reason, share = _seasonal_target(
                rows, item, cfg, energy_target, observation, operator=False)
            target = dict(item, winter_share=share, soc_percent=min(required, cfg["grid_max_soc_percent"]),
                          required_soc_percent=required, deadline=item["at"].isoformat(),
                          protected_until=item["end"].isoformat(), emergency=emergency,
                          grid_charge_allowed=allowed, unreachable=required > cfg["grid_max_soc_percent"],
                          reason=reason, weather_target_percent=weather, pv_coverage=coverage,
                          maximum_prefix_deficit_kwh=need, generated_at=now.isoformat(),
                          pv_peak_kwp=cfg["pv_peak_kwp"],
                          pv_forecast_reference_kwp=cfg["pv_forecast_reference_kwp"],
                          pv_forecast_mode=cfg["pv_forecast_mode"],
                          season="winter" if _winter_policy(now, cfg) else "summer",
                          source="own_deterministic_planner", selection_source="live_plan")
            targets.append(target)
        risk, _, checked = _simulate(rows, now, soc, cfg, targets)
        central, projection, _ = _simulate(rows, now, soc, cfg, targets, "pv_p50_kw")
        public = {}
        for target in targets:
            obs = checked[target["at"].isoformat()]
            deadline_soc = obs["deadline_soc_percent"]
            if target["grid_charge_allowed"] and (deadline_soc is None or deadline_soc + .01 < target["soc_percent"]):
                target["unreachable"] = True
                target["reason"] = "target_unreachable_before_deadline"
            if obs["protected_import_kwh"] > TOLERANCE_KWH:
                target["unreachable"] = True
                target["reason"] = "protected_energy_or_power_deficit"
            target["projected_p10_deadline_soc_percent"] = deadline_soc
            target["projected_p10_protected_import_kwh"] = obs["protected_import_kwh"]
            if target["key"] not in public:
                public[target["key"]] = _public(target)
        unreachable = (any(t["unreachable"] for t in public.values())
                       or risk["protected_import_kwh"] > TOLERANCE_KWH
                       or risk["grid_limit_excess_kwh"] > TOLERANCE_KWH)
        nearest = min(public.values(), key=lambda t: _time(t["deadline"], cfg["zone"]).timestamp())
        return dict(status="unreachable" if unreachable else "ok", quality="valid",
                    reason="forecast_energy_or_power_deficit" if unreachable else "planned",
                    source="own_deterministic_planner", generated_at=now.isoformat(),
                    season="winter" if season_winter else "summer", targets=public,
                    rows=projection, p10=risk, p50=central,
                    forecast_normalization=dict(installed_kwp=cfg["pv_peak_kwp"],
                        reference_kwp=cfg["pv_forecast_reference_kwp"],
                        mode=cfg["pv_forecast_mode"],
                        factor=(cfg["pv_peak_kwp"] / cfg["pv_forecast_reference_kwp"]
                                if cfg["pv_forecast_mode"] == "specific_profile" else 1.),
                        input_unit="whole_system_kw"),
                    warnings=(["pv_reference_differs_whole_system_not_scaled"]
                              if cfg["pv_forecast_mode"] == "whole_system" and cfg["pv_forecast_reference_kwp"] is not None
                              and cfg["pv_forecast_reference_kwp"] != cfg["pv_peak_kwp"] else []),
                    baseline_p10=base10, baseline_p50=base50,
                    summer_strategy=_summer_strategy(rows, now, soc, cfg),
                    unreachable=unreachable, summer_emergency_window=None if season_winter else dict(
                        active=not _protected(now) and nearest["emergency"],
                        deadline=nearest["deadline"], soc_percent=nearest["soc_percent"],
                        reason=nearest["reason"]),
                    assumptions=["Deterministic P10/P50 scenarios, not a statistical guarantee",
                                 "PV serves LOAD then battery to physical100% then surplus export",
                                 "Grid charge only in cheap windows; no grid charging for export",
                                 "Phase LOAD is not forecast; live AC/phase/BMS limits and device ACK belong to the controller",
                                 "Grid DC charging power uses live battery voltage times the validated dynamic current limit; AC/DC and storage efficiencies each apply once",
                                 "Without a future split between native LOAD and the branch between GRID and external CT in Zero Export To CT, the entire forecast house demand conservatively reserves inverter GRID-import headroom",
                                 "Whole-system PV is unchanged; only explicit specific-profile mode normalizes by reference then multiplies by installed kWp; raw peak1.5x nominal is a sanity assumption",
                                 "Beyond complete24h weather coverage, winter tail uses the configured weak-PV target conservatively"])
    except (ValueError, TypeError, KeyError, OverflowError) as exc:
        return _fallback(now, cfg, inputs, str(exc))


def tariff_context(now, options):
    """Fail-closed calendar boundary; a bad real profile never becomes legacy."""
    try:
        return calendar_context(now, options)
    except (ValueError, TypeError, KeyError, OverflowError):
        return dict(valid=False, issue="invalid_tariff_configuration", metadata={},
                    current_interval=None, charge_window=None, next_charge_window=None,
                    protected_windows=[], deadlines=[], next_deadline=None)


def tariff_identity(options, context):
    metadata = context.get("metadata", {})
    return dict(tariff_profile=options.get("tariff_profile", "legacy_g13"),
                tariff_clock_basis=options.get("tariff_clock_basis", "local"),
                tariff_version=metadata.get("version"))


def tariff_target_items(now, options, *, horizon_end=None):
    """Reserve deadlines are the starts of complete noncheap periods.

    An all-cheap period still needs an outage/weather reserve. Its explicitly
    labelled next-07:00 checkpoint belongs to the planner, not to the OSD.
    """
    context = tariff_context(now, options)
    if context.get("valid") is not True:
        return []
    result = []
    for row in context.get("protected_windows", []):
        at, end = _time(row["start"], now.tzinfo), _time(row["end"], now.tzinfo)
        if at.timestamp() <= now.timestamp():
            continue
        if horizon_end is not None and end.timestamp() > horizon_end:
            continue
        result.append(dict(key=f"tariff_{int(at.timestamp())}", at=at, end=end,
                           virtual_checkpoint=False))
    result.sort(key=lambda item: item["at"].timestamp())
    if horizon_end is None:
        result = result[:4]
    # During a long all-cheap weekend, the next real deadline can fall outside
    # the 24-hour forecast. Do not invent post-horizon energy to size its reserve.
    if not result or (horizon_end is None and result[0]["at"].timestamp() - now.timestamp() > 86400):
        at = now.replace(hour=7, minute=0, second=0, microsecond=0)
        if at.timestamp() <= now.timestamp():
            at += timedelta(days=1)
        result.insert(0, dict(key=f"tariff_{int(at.timestamp())}", at=at,
                              end=at + timedelta(days=1), virtual_checkpoint=True))
    return result


def physical_tariff_tou(now, options):
    """Compile one circular day to six strictly increasing Deye start clocks.

    Operator intervals remain separate. Identical first/last classes are one
    circular interval, so six transitions do not become seven at midnight.
    Padding splits only an existing interval and never changes eligibility.
    """
    context = tariff_context(now, options)
    if context.get("valid") is not True:
        return dict(valid=False, issue=context.get("issue") or "invalid_tariff", rows=[])
    try:
        profile_id = options.get("tariff_profile", "legacy_g13")
        if profile_id in STABLE_TAURON_PROFILES:
            return dict(valid=True, issue=None,
                **stable_tou_template(now, profile_id, options.get("tariff_clock_basis", "local")),
                **tariff_identity(options, context))
        day = describe_calendar(now, options.get("tariff_profile", "legacy_g13"),
                                options.get("tariff_clock_basis", "local"))["today"]
        rows = []
        for row in day:
            at = _time(row["start"], now.tzinfo)
            minute = at.hour * 60 + at.minute
            kind = (row["zone"], row.get("tier"), row["grid_charge_allowed"])
            if rows and rows[-1]["kind"] == kind:
                continue
            rows.append(dict(minute=minute, kind=kind))
        if len(rows) > 1 and rows[0]["kind"] == rows[-1]["kind"]:
            rows.pop(0)
        if not rows or len(rows) > 6 or len({r["minute"] for r in rows}) != len(rows):
            raise ValueError("tariff_exceeds_six_tou_slots")
        while len(rows) < 6:
            ordered = sorted(rows, key=lambda r: r["minute"])
            spans = [((ordered[(i + 1) % len(ordered)]["minute"] - r["minute"]) % 1440 or 1440, r)
                     for i, r in enumerate(ordered)]
            length, largest = max(spans, key=lambda pair: (pair[0], -pair[1]["minute"]))
            if length < 2:
                raise ValueError("tariff_exceeds_six_tou_slots")
            rows.append(dict(minute=(largest["minute"] + length // 2) % 1440,
                             kind=largest["kind"], padding=True))
        rows.sort(key=lambda r: r["minute"])
        output = [dict(slot=index, time=f"{r['minute']//60:02}:{r['minute']%60:02}:00",
                       zone=r["kind"][0], tier=r["kind"][1], grid_charge_allowed=r["kind"][2],
                       padding=r.get("padding", False), minute=r["minute"])
                  for index, r in enumerate(rows, 1)]
        minute = now.hour * 60 + now.minute + now.second / 60
        active = next((r["slot"] for r in reversed(output) if r["minute"] <= minute), 6)
        return dict(valid=True, issue=None, rows=output, active_slot=active,
                    **tariff_identity(options, context))
    except (ValueError, TypeError, KeyError, OverflowError) as error:
        return dict(valid=False, issue=str(error), rows=[])


def _tariff_forecast(rows, now, options):
    result = []
    for row in rows:
        begin = max(row["epoch"], now.timestamp())
        end = row["epoch"] + 1800
        if begin >= end:
            continue
        intervals = intervals_between(datetime.fromtimestamp(begin, now.tzinfo),
                datetime.fromtimestamp(end, now.tzinfo), options["tariff_profile"],
                options.get("tariff_clock_basis", "local"))
        if any(interval.get("within_validity", True) is not True for interval in intervals):
            if row["epoch"] >= int(now.timestamp() // 1800) * 1800 + 86400:
                break
            raise ValueError("tariff_forecast_outside_validity")
        for interval in intervals:
            a, b = interval["start_ts"], interval["end_ts"]
            result.append({**row, "epoch": a, "end_epoch": b,
                           "timestamp": datetime.fromtimestamp(a, now.tzinfo).isoformat(),
                           "tariff_protected": interval["grid_charge_allowed"] is not True})
    return result


def _tariff_cache(record, item, now, cfg, identity):
    if (not isinstance(record, dict) or any(record.get(k) != v for k, v in identity.items())
            or record.get("source") != "own_deterministic_planner"
            or record.get("unreachable") is not False):
        return None
    try:
        value = _value(record.get("soc_percent"), "cached_soc", cfg["minimum_soc_percent"], cfg["grid_max_soc_percent"])
        created = _time(record.get("generated_at"), now.tzinfo)
        deadline = _time(record.get("deadline"), now.tzinfo)
        if (deadline.timestamp() != item["at"].timestamp() or not 0 <= now.timestamp() - created.timestamp() <= 86400
                or created.timestamp() >= deadline.timestamp() or record.get("protected_until") != item["end"].isoformat()
                or record.get("season") != ("winter" if _winter_policy(now, cfg) else "summer")
                or record.get("pv_forecast_mode") != cfg["pv_forecast_mode"]
                or any(record.get(key) != cfg[key] for key in ("pv_peak_kwp", "pv_forecast_reference_kwp"))
                or not isinstance(record.get("emergency"), bool)
                or not isinstance(record.get("grid_charge_allowed"), bool)):
            return None
        return {**record, "selection_source": "validated_cache"}
    except (ValueError, TypeError, KeyError):
        return None


def tariff_slot_targets(now, options, plan, soc, reserve):
    """Dated slot rows with nullable forecasts and existing, shared plan goals."""
    try:
        calendar = describe_calendar(now, options.get("tariff_profile", "legacy_g13"),
                                     options.get("tariff_clock_basis", "local"))
        intervals = [*calendar["today"], *calendar["tomorrow"]]
        if options.get("tariff_profile") in STABLE_TAURON_PROFILES:
            intervals = [row for day in (calendar["today"], calendar["tomorrow"]) if day
                for row in stable_tou_intervals(_time(day[0]["start"], now.tzinfo),
                    _time(day[-1]["end"], now.tzinfo), options["tariff_profile"],
                    options.get("tariff_clock_basis", "local"))]
    except (ValueError, TypeError, KeyError):
        return []
    targets = sorted((t for t in plan.get("targets", {}).values() if isinstance(t, dict)),
                     key=lambda t: _time(t["deadline"], now.tzinfo).timestamp())
    projection = plan.get("rows", []) if plan.get("quality") == "valid" else []
    def projected(at):
        if not projection:
            return None
        if at == now.timestamp() and isinstance(soc, (int, float)) and not isinstance(soc, bool):
            return soc
        for row in projection:
            a = _time(row["timestamp"], now.tzinfo).timestamp()
            b = a + row["duration_h"] * 3600
            if a <= at <= b and row.get("soc_start_percent") is not None:
                return row["soc_start_percent"] + (row["soc_percent"] - row["soc_start_percent"]) * (at-a)/(b-a)
        return None
    result = []
    for interval in intervals:
        start, end = _time(interval["start"], now.tzinfo).timestamp(), _time(interval["end"], now.tzinfo).timestamp()
        past = end <= now.timestamp()
        begin = max(now.timestamp(), start)
        selected = next((t for t in targets if _time(t["deadline"], now.tzinfo).timestamp() >= begin), None)
        a, b = (None, None) if past else (projected(begin), projected(end))
        if start <= now.timestamp() < end and soc is None:
            a = b = None
        fallback = plan.get("quality") != "valid"
        result.append(dict(**{key: interval[key] for key in ("slot", "slot_time") if key in interval},
            start=interval["start"], end=interval["end"], zone=interval["zone"],
            tier=interval.get("tier"), grid_charge_allowed=interval["grid_charge_allowed"],
            charge_target_soc_percent=(selected.get("soc_percent") if selected and not past
                                       and interval["grid_charge_allowed"] else None),
            reserve_soc_percent=reserve, projected_soc_start_percent=a,
            projected_soc_end_percent=b, projection_from=None if past or a is None else datetime.fromtimestamp(begin, now.tzinfo).isoformat(),
            deadline=selected.get("deadline") if selected and not past else None,
            quality="past" if past else "fallback" if fallback and selected else "forecast" if a is not None and b is not None else "unavailable",
            reason="past_interval" if past else "conservative_target_no_projection" if fallback and selected else
                   "forecast_projection" if a is not None and b is not None else "outside_complete_forecast"))
    return result


def remember_tariff_slot_targets(now, options, rows, history):
    """Retain the last actual calculation per dated interval, never backfill."""
    context = [options.get("tariff_profile", "legacy_g13"), options.get("tariff_clock_basis", "local"), options.get("_soc_source")]
    if history.get("context") != context:
        history.clear()
        history.update(context=context, slots={})
    stored = history.setdefault("slots", {})
    allowed = ("charge_target_soc_percent", "reserve_soc_percent", "projected_soc_start_percent",
               "projected_soc_end_percent", "projection_from", "deadline")
    result = []
    keep = set()
    for row in rows[:96]:
        key = row["start"] + "/" + row["end"]
        keep.add(key)
        saved = stored.get(key)
        if row["quality"] == "past":
            if isinstance(saved, dict) and saved.get("grid_charge_allowed") == row.get("grid_charge_allowed"):
                row = {**row, **{k: saved.get(k) for k in allowed},
                       "quality": "historical", "calculated_at": saved.get("calculated_at"),
                       "reason": "saved_calculation"}
        elif row["quality"] in ("forecast", "fallback"):
            stored[key] = {**{k: row.get(k) for k in allowed},
                           "grid_charge_allowed": row.get("grid_charge_allowed"),
                           "calculated_at": now.isoformat()}
        result.append(row)
    history["slots"] = {k: v for k, v in stored.items() if k in keep}
    return result


def _plan_g11(inputs):
    """Display-only projection of the saved repeating schedule, P10/P50.

    No optimized target or virtual 07:00 checkpoint is created. Missing
    forecasts yield no projection and cannot remove the user's schedule.
    """
    raw = inputs["config"]
    now = None
    try:
        now = _time(inputs.get("now"), _ZONES[raw.get("timezone", "Europe/Warsaw")])
        context = tariff_context(now, raw)
        meta = context.get("metadata", {})
        if context.get("valid") is not True or meta.get("tariff") != "G11" or meta.get("default_zone") != "flat":
            raise ValueError("invalid_g11_schedule")
        cfg = _settings(raw)
        soc = _value(inputs.get("soc_percent"), "soc_percent", high=100)
        if inputs.get("soc_valid", True) is not True:
            raise ValueError("invalid_soc_freshness")
        rows = []
        for forecast in _forecast(inputs, now, cfg, extended=True):
            begin, end = max(forecast["epoch"], now.timestamp()), forecast["epoch"]+1800
            while begin < end:
                instant = datetime.fromtimestamp(begin, cfg["zone"])
                program = compile_schedule(raw["g11_schedule"], instant, cfg["minimum_soc_percent"], cfg["grid_max_soc_percent"])
                if program.get("valid") is not True:
                    raise ValueError("invalid_g11_schedule")
                slot = program["rows"][program["active_slot"]-1]
                boundary = min(end, datetime.fromisoformat(program["active_end"]).timestamp())
                if boundary <= begin:
                    raise ValueError("invalid_g11_clock")
                rows.append({**forecast, "epoch": begin, "end_epoch": boundary,
                    "timestamp": instant.isoformat(), "tariff_protected": not slot["grid_charge_allowed"],
                    "g11_soc": slot["soc"], "g11_charge": slot["grid_charge_allowed"],
                    "g11_grid_current_a": slot.get("grid_current_a")})
                begin = boundary
        if not rows:
            raise ValueError("incomplete_24h_forecast")
        p10, conservative, _ = _simulate(rows, now, soc, cfg)
        p50, projection, _ = _simulate(rows, now, soc, cfg, quantile="pv_p50_kw")
        for row, low in zip(projection, conservative):
            row["soc_p10_percent"] = low["soc_percent"]
            row["soc_p10_start_percent"] = low["soc_start_percent"]
        return dict(status="ok", quality="valid", source="g11_schedule_forecast", reason="g11_schedule_projection",
                    generated_at=now.isoformat(), season="winter" if _winter_policy(now, cfg) else "summer",
                    targets={}, rows=projection, p10=p10, p50=p50, tariff_slot_targets=[], unreachable=False,
                    maintenance_active=inputs.get("maintenance_active") is True,
                    assumptions=["User-owned G11 schedule; forecast is not a command", "Live BMS and GRID limits take precedence"])
    except (ValueError, KeyError, TypeError, OverflowError) as error:
        return dict(status="unavailable", quality="invalid", source="g11_schedule_forecast", reason=str(error),
                    generated_at=now.isoformat() if now else None, targets={}, rows=[], p10=None, p50=None,
                    tariff_slot_targets=[], unreachable=False)


def _plan_tariff(inputs):
    raw = inputs.get("config", {})
    try:
        now = _time(inputs.get("now"), _ZONES[raw.get("timezone", "Europe/Warsaw")])
    except (ValueError, TypeError, KeyError):
        return dict(status="fallback", quality="invalid", reason="invalid_clock", generated_at=None,
                    source="own_conservative_fallback", targets={}, rows=[], p10=None, p50=None,
                    tariff_slot_targets=[], unreachable=True)
    context = tariff_context(now, raw)
    identity = tariff_identity(raw, context)
    try:
        cfg = _settings(raw)
    except ValueError:
        try:
            cfg = _settings(raw, target_only=True)
        except ValueError:
            cfg = _settings({}, target_only=True)
    def fallback(reason):
        targets = {}
        if context.get("valid") is True:
            for item in tariff_target_items(now, raw):
                cached = _tariff_cache(inputs.get("retained_targets", {}).get(item["key"]), item, now, cfg, identity)
                targets[item["key"]] = cached or dict(soc_percent=cfg["minimum_soc_percent"] if _summer_enabled(now, cfg) else seasonal_fallback(_share(now, cfg),
                    cfg["grid_max_soc_percent"], cfg["winter_weather_soc_percent"],
                    cfg["minimum_soc_percent"]), deadline=item["at"].isoformat(),
                    protected_until=item["end"].isoformat(), virtual_checkpoint=item["virtual_checkpoint"],
                    emergency=not _winter_policy(now, cfg), grid_charge_allowed=True, unreachable=True,
                    source="own_conservative_fallback", reason="unverified_fallback", generated_at=now.isoformat(),
                    season="winter" if _winter_policy(now, cfg) else "summer", **identity,
                    **{k: cfg[k] for k in ("pv_forecast_mode", "pv_peak_kwp", "pv_forecast_reference_kwp")})
        result = dict(status="fallback", quality="invalid", reason=reason, generated_at=now.isoformat(),
            source="own_conservative_fallback", season="winter" if _winter_policy(now, cfg) else "summer",
            targets=targets, rows=[], p10=None, p50=None, unreachable=True,
            summer_emergency_window=None, **identity)
        result["tariff_slot_targets"] = tariff_slot_targets(now, raw, result, inputs.get("soc_percent"), cfg["minimum_soc_percent"])
        return result
    if context.get("valid") is not True:
        return fallback(context.get("issue") or "invalid_tariff_configuration")
    try:
        cfg = _settings(raw)
        soc = _value(inputs.get("soc_percent"), "soc_percent", high=100)
        if inputs.get("soc_valid", True) is not True:
            raise ValueError("invalid_soc_freshness")
        if "soc_updated_at" in inputs:
            age = now.timestamp() - _time(inputs["soc_updated_at"], cfg["zone"]).timestamp()
            voltage_age = (now.timestamp() - _time(inputs["voltage_updated_at"], cfg["zone"]).timestamp()
                           if "voltage_updated_at" in inputs else float("inf"))
            if age < 0 or not (age <= 1200 or 0 <= voltage_age <= BATTERY_VOLTAGE_MAX_AGE_SECONDS):
                raise ValueError("stale_soc_without_bms_communication")
        if inputs.get("load_includes_heatpump", True) is not True:
            raise ValueError("load_must_include_heatpump_once")
        rows = _tariff_forecast(_forecast(inputs, now, cfg, extended=True), now, raw)
        horizon = rows[-1]["end_epoch"]
        items = tariff_target_items(now, raw, horizon_end=horizon)
        baseline_items = [dict(t, soc_percent=cfg["minimum_soc_percent"], grid_charge_allowed=False) for t in items]
        base10, _, observed = _simulate(rows, now, soc, cfg, baseline_items)
        base50, _, _ = _simulate(rows, now, soc, cfg, baseline_items, "pv_p50_kw")
        targets = []
        for item in items:
            need = _prefix_need(rows, item, cfg)
            energy = cfg["minimum_soc_percent"] + need/cfg["capacity_kwh"]*100
            observation = observed[item["at"].isoformat()]
            required, emergency, allowed, weather, coverage, reason, share = _seasonal_target(
                rows, item, cfg, energy, observation, operator=True)
            targets.append(dict(item, winter_share=share, soc_percent=min(required, cfg["grid_max_soc_percent"]),
                required_soc_percent=required, deadline=item["at"].isoformat(), protected_until=item["end"].isoformat(),
                emergency=emergency, grid_charge_allowed=allowed,
                unreachable=required>cfg["grid_max_soc_percent"], reason=reason,
                weather_target_percent=weather, pv_coverage=coverage, maximum_prefix_deficit_kwh=need,
                source="own_deterministic_planner", selection_source="live_plan", generated_at=now.isoformat(),
                season="winter" if _winter_policy(now, cfg) else "summer", **identity,
                **{k: cfg[k] for k in ("pv_forecast_mode", "pv_peak_kwp", "pv_forecast_reference_kwp")}))
        risk, conservative_projection, checked = _simulate(rows, now, soc, cfg, targets)
        central, projection, central_checked = _simulate(rows, now, soc, cfg, targets, "pv_p50_kw")
        for central_row, conservative_row in zip(projection, conservative_projection):
            central_row["soc_p10_percent"] = conservative_row["soc_percent"]
            central_row["soc_p10_start_percent"] = conservative_row.get("soc_start_percent")
        public = {}
        for target in targets:
            obs = checked[target["at"].isoformat()]
            reached = obs["deadline_soc_percent"]
            if target["grid_charge_allowed"] and (reached is None or reached + .01 < target["soc_percent"]):
                target.update(unreachable=True, reason="target_unreachable_before_deadline")
            if obs["protected_import_kwh"] > TOLERANCE_KWH:
                target.update(unreachable=True, reason="protected_energy_or_power_deficit")
            central_obs = central_checked[target["at"].isoformat()]
            target.update(projected_p10_deadline_soc_percent=reached,
                          projected_p10_protected_import_kwh=obs["protected_import_kwh"],
                          projected_p10_minimum_soc_percent=obs["minimum_soc_percent"],
                          projected_p50_deadline_soc_percent=central_obs["deadline_soc_percent"],
                          projected_p50_protected_import_kwh=central_obs["protected_import_kwh"])
            public[target["key"]] = _public(target)
        # A future protected window that extends past the validated forecast
        # has no complete reserve target. Keep its illustrative energy in the
        # total projection but never classify that incomplete tail as a failed goal.
        tail = next((window for window in context.get("protected_windows", [])
                     if now.timestamp() < window["start_ts"] < horizon < window["end_ts"]), None)
        decision_end = tail["start_ts"] if tail else horizon
        covered_rows = [r for r in conservative_projection
                        if _time(r["timestamp"], cfg["zone"]).timestamp() < decision_end]
        protected_import = sum(r["grid_import_kw"] * r["duration_h"] for r in covered_rows if r["protected"])
        grid_excess = sum(max(r["grid_import_kw"] - cfg["grid_import_max_kw"], 0) * r["duration_h"] for r in covered_rows)
        coverage = dict(forecast_until=datetime.fromtimestamp(horizon, cfg["zone"]).isoformat(),
                        decision_until=datetime.fromtimestamp(decision_end, cfg["zone"]).isoformat(),
                        complete_targets=len(public), p10_protected_import_kwh=protected_import,
                        p10_grid_limit_excess_kwh=grid_excess,
                        partial_protected_window={k: tail[k] for k in ("start", "end")} if tail else None,
                        p10_tail_protected_import_kwh=max(0., risk["protected_import_kwh"]-protected_import))
        unreachable = (any(t["unreachable"] for t in public.values())
                       or protected_import > TOLERANCE_KWH or grid_excess > TOLERANCE_KWH)
        summary = list(public.values())
        result = dict(status="unreachable" if unreachable else "ok", quality="valid", reason="forecast_energy_or_power_deficit" if unreachable else "planned",
            source="own_deterministic_planner", generated_at=now.isoformat(), season="winter" if _winter_policy(now, cfg) else "summer",
            targets=public, target_summary={"night": summary[0], "peak": summary[min(1,len(summary)-1)]} if summary else {},
            rows=projection, p10=risk, p50=central, baseline_p10=base10, baseline_p50=base50,
            forecast_coverage=coverage, maintenance_active=inputs.get("maintenance_active") is True,
            summer_strategy=_summer_strategy(rows, now, soc, cfg),
            unreachable=bool(unreachable), summer_emergency_window=None,
            assumptions=["Tariff eligibility is separate from BMS, reserve and physical device acknowledgement",
                         "A virtual weather checkpoint is a planning boundary, not an operator tariff slot"], **identity)
        result["tariff_slot_targets"] = tariff_slot_targets(now, raw, result, soc, cfg["minimum_soc_percent"])
        return result
    except (ValueError, TypeError, KeyError, OverflowError) as error:
        return fallback(str(error))
