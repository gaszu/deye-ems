"""One boundary for both cost reports: CT at the service entrance or GRID with LOAD-only.

Exact import counters are preferred. Signed power averages can hide import and
export within a band, so the positive-power fallback is explicitly an estimate.
Never use a GRID-port counter to represent a site with an external CT.
"""
from datetime import datetime, timedelta, timezone
from math import isfinite


def _prefix(entity):
    for suffix in ("_internal_ct_power", "_external_ct_power", "_grid_power", "_power"):
        if entity.endswith(suffix):
            return entity[:-len(suffix)]
    return entity


def _valid_counter(hass, entity):
    state = hass.states.get(entity)
    return bool(state and entity.startswith("sensor.") and
                state.attributes.get("unit_of_measurement") in ("Wh", "kWh", "MWh") and
                state.attributes.get("state_class") == "total_increasing")


def import_sources(co, hass, requested=""):
    """Read configuration, not the current browser's selected tariff or season.

    A user-specified external utility meter is an explicit declaration of its
    position. Known inverter GRID counters are incompatible with CT topology.
    Discover standard sibling counters only for the corresponding boundary.
    """
    sources = co._sources
    ct = co.options.get("topology") == "load_with_external_ct"
    boundary = sources.get("ct_grid_power" if ct else "grid_power") or ""
    work_mode = hass.states.get(sources.get("work_mode") or "")
    mode = getattr(work_mode, "state", None)
    if mode in ("Zero Export To CT", "Zero Export To Load") and (mode == "Zero Export To CT") != ct:
        raise ValueError("Tryb falownika nie zgadza się z konfiguracją EMS. Sprawdź Zero Export To CT/Load.")
    grid = sources.get("grid_power") or ""
    prefix = _prefix(boundary)
    grid_prefix = _prefix(grid)
    candidates = []
    if boundary:
        root = boundary.removesuffix("_power")
        if ct:
            candidates += [root + s for s in ("_import_energy", "_energy_import", "_energy_bought",
                                              "_total_energy_import", "_daily_energy_bought")]
            # If CT and GRID are from different devices, an ordinary import
            # counter on the mapped CT meter can cover the whole installation.
            if prefix != grid_prefix:
                candidates += [prefix+s for s in ("_total_energy_import", "_energy_import",
                                                   "_total_energy_bought", "_daily_energy_bought")]
        else:
            candidates += [prefix+s for s in ("_total_energy_bought", "_daily_energy_bought",
                                              "_total_energy_import", "_energy_import")]
            candidates += [root+s for s in ("_energy_import", "_import_energy")]
    def compatible(entity):
        if not _valid_counter(hass, entity):
            return False
        if not ct:
            return True
        if entity in candidates:
            return True
        if grid_prefix and entity.startswith(grid_prefix+"_"):
            return False
        # Reject renamed GRID siblings when the registry establishes a shared
        # device; an explicitly CT-named sibling has already been accepted.
        try:
            from homeassistant.helpers import entity_registry as er
            registry = er.async_get(hass)
            a, b = registry.async_get(entity), registry.async_get(grid)
            if a and b and a.device_id and a.device_id == b.device_id:
                return False
        except (AttributeError, ImportError, RuntimeError):
            pass
        return True
    ordered = list(dict.fromkeys(x for x in [requested, *candidates] if x and compatible(x)))
    return boundary, ordered, "CT" if ct else "GRID"


def _indexed(rows, key):
    result = {}
    for row in rows:
        try:
            ts = row["start"]
            ts = int(ts.timestamp() if isinstance(ts, datetime) else ts)
            value = row[key]
            if type(value) in (float, int) and isfinite(value):
                result[ts] = value
        except (KeyError, ValueError, TypeError, OverflowError):
            continue
    return result


def import_deltas(rows, start, end):
    sums = _indexed(rows, "sum")
    return {t:sums[t]-sums[t-3600] for t in range(start,end,3600)
            if t in sums and t-3600 in sums and sums[t]>=sums[t-3600]>=0}


def power_deltas(short, hourly, start, end):
    """Use complete five-minute bands first; old hourly means are estimates."""
    small, large = _indexed(short, "mean"), _indexed(hourly, "mean")
    results = {}
    for t in range(start,end,3600):
        times = range(t,t+3600,300)
        if all(x in small for x in times):
            results[t] = sum(max(small[x],0) for x in times)/12000
        elif t in large:
            results[t] = max(large[t],0)/1000
    return results


def collect_import(hass, read, start, end, boundary, candidates, label):
    """Read only one consistent source; don't splice unrelated counters."""
    begin = datetime.fromtimestamp(start, timezone.utc)
    stop = datetime.fromtimestamp(end, timezone.utc)
    best = {}
    actual_source = None
    # A recent period with an unavailable meter is not a confirmed zero.
    recent = end >= int(datetime.now(timezone.utc).timestamp())-7200
    if recent:
        candidates = [e for e in candidates if getattr(hass.states.get(e),"state",None) not in ("unknown","unavailable")]
    recent_power = None
    if candidates and boundary and end-start >= 6*3600:
        recent_power = read(hass,stop-timedelta(hours=6),stop,{boundary},"hour",{"power":"W"},{"mean"}).get(boundary,[])
        lower = power_deltas([],recent_power,end-6*3600,end)
    else:
        lower = {}
    if candidates:
        stats = read(hass,begin-timedelta(hours=1),stop,set(candidates),"hour",{"energy":"kWh"},{"sum"})
        for entity in candidates:
            delta = import_deltas(stats.get(entity,[]),start,end)
            # Signed hourly mean is a lower bound on positive import. A
            # frozen or implausibly low meter contradicting six measured
            # hours must not win merely because Recorder repeated its sum.
            if len(lower)==6 and all(t in delta for t in lower):
                minimum=sum(lower.values())
                recorded=sum(delta[t] for t in lower)
                if minimum>0.3 and recorded+max(.3,.1*minimum)<minimum:
                    continue
            if len(delta)>len(best):
                best,actual_source=delta,entity
        if len(best)==(end-start)//3600:
            return best,dict(import_source=actual_source,import_boundary=label,import_estimated=False)
    if boundary:
        # Keep the fallback read bounded to the requested history. Missing
        # positive power is not replaced with zero; hourly estimates are used
        # only where short statistics are no longer retained.
        short_begin = max(begin,stop-timedelta(days=31))
        small=read(hass,short_begin,stop,{boundary},"5minute",{"power":"W"},{"mean"}).get(boundary,[])
        large=read(hass,begin,stop,{boundary},"hour",{"power":"W"},{"mean"}).get(boundary,[])
        estimate=power_deltas(small,large,start,end)
        if len(estimate)>len(best):
            return estimate,dict(import_source=boundary,import_boundary=label,import_estimated=True)
    return best,dict(import_source=actual_source,import_boundary=label,import_estimated=False)
