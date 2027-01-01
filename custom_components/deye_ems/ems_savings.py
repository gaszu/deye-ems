"""Read-only TOU estimate from Home Assistant Recorder; no duplicate recording."""
import asyncio
from datetime import date, datetime, time, timezone, timedelta
import hashlib
import json
from math import isfinite

from .g11_schedule import validate_schedule
from .tariff_calendar import WARSAW, _clock
from .tariff_costs import RATES, billing_zone

AC_TO_DC = .90
STORAGE_EFFICIENCY = .95


def observe(co):
    d, o = co.data, co._options
    i, c = d["inputs"], d["tariff_calendar"]
    if not (d["owner"]["active"] and i["telemetry_valid"] and i["soc_valid"] and c.get("valid", c.get("within_validity"))):
        return None
    tariff = c["tariff"]
    if tariff == "legacy_g13":
        tariff = "G13"
    elif c["operator"] != "tauron_dystrybucja":
        return None
    if tariff not in RATES:
        return None
    h = d["effective_hardware_limits"]
    n = i["inverter_phases"]
    load = i["load_power"]/1000
    phases = [load] if n == 1 else [i[f"load_l{k}_power"]/1000 for k in (1, 2, 3)]
    if n == 1 and i["connection_phases"] == 3:
        if o["topology"] != "load_with_external_ct":
            return None  # unmetered parallel loads
        phases = [i[f"load_{i['inverter_phase'].lower()}_power"]/1000]
    config = [o.get(k) for k in ("capacity_kwh", "pv_peak_kwp", "inverter_model",
              "grid_import_limit_kw", "grid_phase_limit_kw", "topology", "tariff_profile",
              "inverter_phase", "connection_phases", "inverter_phases", "tariff_clock_basis")]
    fingerprint = hashlib.sha256(json.dumps([config, h, co._sources], sort_keys=True).encode()).hexdigest()
    voltage = i["voltage"]/1000
    rating = min(h["inverter_max_power_kw"], h["combined_output_limit_kw"],
                 h["inverter_phase_max_power_kw"]*n)
    # Conservative symmetric charging headroom on the most loaded phase.
    headroom = max(0, min(o["grid_import_limit_kw"]-load,
        (o["grid_phase_limit_kw"]-max(phases))*n, rating-i["raw_load_power"]/1000,
        (h["inverter_phase_max_power_kw"]-max(phases))*n))
    values = [i["soc"], d["pv_observation"]["actual_kw"], load, o["capacity_kwh"],
              voltage, min(i["bms_cap_a"], i["deye_max_charge_current_a"], co._catalog_battery_cap())*voltage,
              i["grid_charge_actuator_max_a"]*voltage, headroom, rating,
              min(rating, h["discharge_max_kw"]), co._effective_min_soc(), sum(phases)]
    if not all(type(v) in (int, float) and isfinite(v) and v >= 0 for v in values):
        return None
    if not 0 < values[3] or not voltage or rating <= 0 or values[0] > 100:
        return None
    return [fingerprint, tariff, c["clock_basis"], *values]


async def attach_history(hass, entry, co):
    # Keep the existing storage file untouched for rollback. Recorder is the
    # sole source of comparison history; never load or append the old minutes.
    co.savings_lock = asyncio.Lock()


def comparison_period(msg, now):
    """Local calendar dates, elapsed UTC hours (including both DST folds)."""
    end_now = int(now.timestamp()) // 3600 * 3600
    if "start_date" not in msg and "end_date" not in msg:
        hours = msg.get("hours")
        if type(hours) is not int or hours not in (1, 6, 12, 24, 48):
            raise ValueError("Wybierz daty od i do.")
        return end_now-hours*3600, end_now
    try:
        start = date.fromisoformat(msg["start_date"])
        end = date.fromisoformat(msg["end_date"])
        if start.isoformat() != msg["start_date"] or end.isoformat() != msg["end_date"]:
            raise ValueError
    except (ValueError, KeyError, TypeError) as exc:
        raise ValueError("Wybierz poprawne daty od i do.") from exc
    today = now.astimezone(WARSAW).date()
    if start > end or end > today or (end-start).days >= 31:
        raise ValueError("Wybierz okres do 31 dni, nie później niż dziś.")
    left = int(datetime.combine(start, time.min, WARSAW).timestamp())
    right = min(end_now, int(datetime.combine(end+timedelta(days=1), time.min, WARSAW).timestamp()))
    if left >= right:
        raise ValueError("W wybranym okresie nie ma jeszcze pełnej godziny.")
    return left, right


def _stamp(value):
    return value.timestamp() if isinstance(value, datetime) else float(value)


def _num(value):
    try:
        v = float(value)
        return v if isfinite(v) else None
    except (TypeError, ValueError, OverflowError):
        return None


def _index(stats, entity, field):
    result = {}
    for row in stats.get("statistics", stats).get(entity, []):
        try:
            value = _num(row.get(field))
            stamp = _stamp(row["start"])
            if value is not None and isfinite(stamp):
                result[stamp] = value
        except (ValueError, KeyError, TypeError, OverflowError):
            continue
    return result


def _state_at(states, end, unit, low, high, *, max_age=7200):
    """Use a genuine Recorder observation, not a future or restored value."""
    before = [(s.last_updated.timestamp(), s) for s in states if s.last_updated.timestamp() <= end]
    if not before:
        return None
    stamp, state = max(before, key=lambda pair: pair[0])
    value = _num(state.state)
    if (end-stamp > max_age or state.attributes.get("restored") or
            state.attributes.get("unit_of_measurement") != unit or value is None or not low <= value <= high):
        return None
    return value



def history_soc_sources(co):
    """Use the configured Deye's historical SoC, not the live external BMS.

    Never silently select another inverter by a generic entity name. The
    mapped inverter power entity confirms the prefix, including older entries.
    """
    sources = co._sources
    prefix = co._options.get("entity_prefix")
    if isinstance(prefix,str) and prefix.rstrip("_"):
        prefix = prefix.rstrip("_")+"_"
    else:
        prefix = None
    inferred = []
    for key,suffix in (("battery_power","battery_power"),("grid_power","internal_ct_power"),
                       ("load_power","load_power"),("pv_power","pv_power")):
        entity=sources.get(key) or ""
        if entity.startswith("sensor.") and entity.endswith("_"+suffix):
            value=entity[7:-len(suffix)]
            if value not in inferred:
                inferred.append(value)
    if prefix not in inferred:
        prefix=inferred[0] if len(inferred)==1 else None
    if not prefix:
        # A manually named Deye SoC is an established binding only in a Deye profile.
        selected=sources.get("soc")
        return [selected] if co._options.get("battery_source_profile")=="deye" and selected else []
    candidates=[f"sensor.{prefix}battery_bms_soc"]
    if co._options.get("inverter_phases")==1:
        candidates.append(f"sensor.{prefix}battery")
    selected=sources.get("soc")
    if selected in candidates:
        candidates.remove(selected);candidates.insert(0,selected)
    return candidates


def history_soc_boundary(hass, read_states, read_stats, entity, stamp):
    boundary=datetime.fromtimestamp(stamp,timezone.utc)
    try:
        history=read_states(hass,boundary-timedelta(hours=2),boundary+timedelta(seconds=1),
                            entity_ids=[entity],include_start_time_state=False,significant_changes_only=False)
        value=_state_at(history.get(entity,[]),stamp,"%",0,100)
    except (ValueError,TypeError,KeyError,AttributeError,RuntimeError):
        value=None
    if value is not None:
        return value,"measurement"
    # Recorder may have purged raw states while retaining statistics. A mean
    # of the preceding complete band is an approximate boundary value only.
    for period,seconds in (("5minute",300),("hour",3600)):
        try:
            stats=read_stats(hass,boundary-timedelta(seconds=seconds),boundary,{entity},period,{}, {"mean"})
            value=_index(stats,entity,"mean").get(stamp-seconds)
        except (ValueError,TypeError,KeyError,AttributeError,RuntimeError):
            continue
        if value is not None and 0 <= value <= 100:
            return value,period
    return None,None


def history_soc_pair(hass,read_states,read_stats,candidates,start,end):
    """Use one consistent Deye sensor for both boundaries, prefer actual states."""
    best=None
    missing=[start,end]
    for entity in candidates:
        pair=[history_soc_boundary(hass,read_states,read_stats,entity,stamp) for stamp in (start,end)]
        gaps=[stamp for stamp,(value,_) in zip((start,end),pair) if value is None]
        if not gaps:
            estimated=sum(kind!="measurement" for _,kind in pair)
            if best is None or estimated<best[0]:
                best=(estimated,entity,pair)
            if not estimated:
                break
        elif len(gaps)<len(missing):
            missing=gaps
    if best is None:
        dates=", ".join(datetime.fromtimestamp(stamp,WARSAW).strftime("%d.%m.%Y %H:%M") for stamp in missing)
        raise ValueError("Brakuje historii SoC falownika Deye dla: "+dates+". Wybierz okres z dostępnymi pomiarami.")
    estimated,entity,pair=best
    return pair[0][0],pair[1][0],dict(soc_history_source=entity,soc_history_estimated=bool(estimated),
                                    soc_history_start_kind=pair[0][1],soc_history_end_kind=pair[1][1])

def _held_state(states, start, end, expected):
    """Recorder's state at start plus every recorded change in the interval.

    This is evidence of the selected mode, not proof of inverter execution.
    HA provides the initial held state when include_start_time_state=True.
    Missing, restored or unavailable states cannot establish this evidence.
    """
    relevant = sorted(((r.last_updated.timestamp(),r) for r in states
                       if r.last_updated.timestamp() < end),key=lambda p:p[0])
    before = [r for t,r in relevant if t <= start]
    if not before:
        return False
    return all(r.state == expected and not r.attributes.get("restored")
               for r in [before[-1],*(r for t,r in relevant if t > start)])


def _mode_entities(hass, co):
    from homeassistant.helpers import entity_registry as er
    from .const import DOMAIN
    registry = er.async_get(hass)
    prefix=co.entry.entry_id
    return (registry.async_get_entity_id("select",DOMAIN,f"{prefix}_mode"),
            registry.async_get_entity_id("binary_sensor",DOMAIN,f"{prefix}_telemetry"))


def recorder_rows(powers, start, end, step, *, config, initial, final, limits=None):
    """Keep the proven physics model, using historical average power bands.

    Current configuration is a counterfactual assumption, not historical fact.
    Missing power periods are never silently zero-filled or interpolated.
    """
    rows = {}
    limits = limits or {}
    for t in range(start, end, step):
        if any(t not in values for values in powers.values()):
            raise ValueError("Brakuje pomiarów domu lub PV w wybranym okresie.")
        m = {key: values[t] / 1000 for key, values in powers.items()}
        if any(v < 0 for key, v in m.items() if not key.startswith(("grid", "ct"))):
            raise ValueError("W historii są nieprawidłowe pomiary mocy.")
        n, phases = config["n"], config["phases"]
        load, backup = m["load"], m["load"]
        connected = load
        phase_load = [m[f"load{i}"] for i in range(1,4)] if n == 3 else [load]
        if config["topology"] == "load_with_external_ct":
            if n == 1 and phases == 3:
                own = config["phase"]
                outside = sum(max(0,m[f"ct{i}"]) for i in range(1,4) if i != own)
                if any(m[f"ct{i}"] < -.2 for i in range(1,4) if i != own):
                    raise ValueError("Historia obciążenia pozostałych faz jest niejednoznaczna.")
                load += outside
                backup = max(0,connected-max(0,m[f"ct{own}"]-m["grid"]))
            else:
                branch = m["ct"]-m["grid"]
                if branch < -.3 or branch > load+max(.3,.1*load):
                    raise ValueError("Historia liczników GRID i CT jest niespójna.")
                backup = max(0,load-max(0,branch))
        if n == 3 and abs(sum(phase_load)-connected) > max(.3,.1*connected):
            raise ValueError("Historia obciążenia faz jest niespójna.")
        rating = config["rated"]
        head = max(0,min(config["grid"]-load,
                         (config["phase_grid"]-max(phase_load))*n,
                         rating-backup,(config["phase_rating"]-max(phase_load))*n))
        volts = limits.get("voltage", {}).get(t)
        voltage = volts/1000 if volts is not None and volts > 0 else config["voltage"]
        cap = min(config["charge_a"], limits.get("bms", {}).get(t,config["charge_a"]))
        if cap < 0 or voltage <= 0:
            raise ValueError("Nieprawidłowy limit magazynu w historii.")
        charge = cap*voltage
        grid_charge = config["grid_charge_a"]*voltage
        # Stamp the measured power band into the established minute model;
        # this is a simulation average, not minute-resolution measurement.
        for minute in range(t,min(t+step,end),60):
            rows[str(minute)] = ["recorder-estimate",config["tariff"],config["basis"],initial,m["pv"],load,
                config["capacity"],voltage,charge,grid_charge,head,
                rating,config["discharge"],config["floor"],connected,final]
    return rows


def _configuration(co):
    d, o = co.data, co._options
    i, c = d.get("inputs",{}), d.get("tariff_calendar",{})
    tariff = c.get("tariff")
    if tariff == "legacy_g13":
        tariff = "G13"
    elif c.get("operator") != "tauron_dystrybucja":
        raise ValueError("Porównanie jest dostępne dla taryf TAURON.")
    if tariff not in RATES:
        raise ValueError("Wybierz taryfę do porównania.")
    n, phases = o["inverter_phases"],o["connection_phases"]
    topology = o["topology"]
    if n == 1 and phases == 3 and topology != "load_with_external_ct":
        raise ValueError("Brakuje pomiaru poboru domu na wszystkich fazach.")
    h = co._effective_hardware_limits()
    voltage = (_num(i.get("voltage")) or 0)/1000
    bms = _num(i.get("bms_cap_a"))
    max_a = _num(i.get("deye_max_charge_current_a"))
    grid_a = _num(i.get("grid_charge_actuator_max_a"))
    if not voltage or any(v is None or v<0 for v in (bms,max_a,grid_a)):
        raise ValueError("Brakuje danych o aktualnych limitach magazynu.")
    cap = min(bms,max_a,co._catalog_battery_cap())*voltage
    rating = min(h["inverter_max_power_kw"],h["combined_output_limit_kw"],h["inverter_phase_max_power_kw"]*n)
    cfg = dict(tariff=tariff,basis=c.get("clock_basis","local"),n=n,phases=phases,phase=int(o["inverter_phase"][1]),
        topology=topology,capacity=o["capacity_kwh"],voltage=voltage,charge=cap,grid_charge=grid_a*voltage,
        charge_a=min(bms,max_a,co._catalog_battery_cap()),grid_charge_a=grid_a,
        rated=rating,discharge=min(rating,h["discharge_max_kw"]),floor=co._effective_min_soc(),
        grid=o["grid_import_limit_kw"],phase_grid=o["grid_phase_limit_kw"],phase_rating=h["inverter_phase_max_power_kw"])
    if not all(isfinite(v) and v>=0 for v in (cfg[k] for k in ("capacity","charge","grid_charge","rated","discharge","floor","grid","phase_grid","phase_rating"))) or cfg["capacity"]<=0 or cfg["rated"]<=0 or cfg["floor"]>100:
        raise ValueError("Uzupełnij konfigurację magazynu i falownika.")
    keys = {"pv":"pv_power","load":"load_power"}
    if n==3:
        keys.update({f"load{i}":f"load_l{i}_power" for i in range(1,4)})
    if topology=="load_with_external_ct":
        keys["grid"]="grid_power"
        if n==1 and phases==3:
            keys.update({f"ct{i}":f"ct_grid_l{i}_power" for i in range(1,4)})
        else:
            keys["ct"]="ct_grid_power"
    sources={k:co._sources.get(v) for k,v in keys.items()}
    if not all(sources.values()) or len(set(sources.values()))!=len(sources):
        raise ValueError("Uzupełnij źródła pomiarów PV i domu.")
    return cfg,sources,co._sources.get("soc"),{k:co._sources.get(v) for k,v in (("voltage","voltage"),("bms","bms_charge_current"))}


def simulate(rows, totals, end, hours, slots, prices, *, import_samples=None):
    if type(hours) is not int or not 1 <= hours <= 745:
        raise ValueError("Wybierz okres do 31 dni.")
    try:
        slots = validate_schedule(slots)
    except ValueError as exc:
        raise ValueError(str(exc).replace("G11", "TOU")) from exc
    if any(s["mode"] == "charge" and "grid_current_a" not in s for s in slots):
        raise ValueError("Podaj maksymalny prąd ładowania z sieci.")
    start = end-hours*3600
    history = [rows.get(str(t)) for t in range(start,end,60)]
    present = sum(bool(r) for r in history)
    if present != len(history):
        raise ValueError("Brakuje pomiarów w wybranym okresie.")
    if any(row[:3]!=history[0][:3] for row in history):
        raise ValueError("W tym okresie zmieniono instalację, źródła lub taryfę.")
    _, tariff, basis, soc, _, _, capacity = history[0][:7]
    storage = soc*capacity/100
    actual = model = measured = estimated = 0.
    for k,row in enumerate(history):
        t = start+k*60
        wall = datetime.fromtimestamp(t,WARSAW).strftime("%H:%M")
        slot = next(s for s in reversed(slots) if s["time"] <= wall)
        if k%60 == 0:
            local = datetime.fromtimestamp(t,_clock(basis))
            price = prices.get(str(local.year),{}).get(tariff+":"+billing_zone(tariff,local))
            if type(price) not in (float,int) or not 0 <= price <= 100:
                raise ValueError(f"Brak stawki dla {tariff} na {local.year}.")
            if import_samples is not None:
                if t not in import_samples:
                    raise ValueError("Brakuje historii poboru z sieci w wybranym okresie.")
                delta = import_samples[t]
            else:
                if t not in totals or t-3600 not in totals or totals[t]<totals[t-3600]:
                    raise ValueError("Brak pełnej godzinowej historii licznika importu.")
                delta = totals[t]-totals[t-3600]
            measured += delta
            actual += delta*price
        pv, load, _, volts, cap, grid, head, rated, discharge, floor, connected, _ = row[4:]
        target = max(floor,slot["soc"])*capacity/100
        solar = min(pv*.96,load,connected,rated)
        surplus = min(max(0,pv-solar/.96),cap,max(0,capacity-storage)*60/.95)
        storage += surplus*.95/60
        draw = min(max(0,storage-target)*60*.95, discharge, rated-solar,
                   max(0,min(connected,load)-solar))
        storage -= draw/60/.95
        extra = 0
        if slot["mode"] == "charge":
            extra = min(head, min(grid,volts*slot["grid_current_a"],cap-surplus,
                        max(0,target-storage)*60/STORAGE_EFFICIENCY)/AC_TO_DC)
            storage += extra*AC_TO_DC*STORAGE_EFFICIENCY/60
        imported = (load-solar-draw+extra)/60
        estimated += imported
        model += imported*price
    final = history[-1][-1]
    actual_stored = final*capacity/100
    gap = storage-actual_stored
    # Compare both variants at the greater closing reserve. Assign the same
    # replacement price to the missing stored energy, regardless of which
    # variant ran down the battery. This is a valuation, not a future charge.
    if abs(gap) < 1e-6:
        gap = 0.
    year = datetime.fromtimestamp(end-1,_clock(basis)).year
    zone = "flat" if tariff == "G11" else "low"
    rate = prices.get(str(year),{}).get(tariff+":"+zone)
    if type(rate) not in (int,float) or not isfinite(rate) or not 0 <= rate <= 100:
        if gap:
            raise ValueError(f"Brak stawki uzupełnienia energii dla {tariff} na {year}.")
        rate = None
    replacement_kwh = abs(gap)/(AC_TO_DC*STORAGE_EFFICIENCY)
    replacement_cost = replacement_kwh*rate if gap else 0.
    actual_adjusted = actual + (replacement_cost if gap > 0 else 0.)
    model_adjusted = model + (replacement_cost if gap < 0 else 0.)
    return dict(start=start,end=end,minutes=present,tariff=tariff,actual=actual,model=model,
                measured=measured,estimated=estimated,initial=soc,final=final,capacity=capacity,
                simulated=storage*100/capacity,gap=gap,actual_stored_kwh=actual_stored,
                simulated_stored_kwh=storage,replacement_kwh=replacement_kwh,
                replacement_cost=replacement_cost,replacement_rate=rate,replacement_year=year,
                replacement_side="ems" if gap > 0 else "tou" if gap < 0 else None,
                actual_adjusted=actual_adjusted,model_adjusted=model_adjusted,
                raw_difference=model-actual,difference=model_adjusted-actual_adjusted,
                savings=model_adjusted-actual_adjusted)


def measured_soc_hours(states, start, end, config):
    """Actual Deye states at hourly boundaries; reject implausible changes.

    A retained hourly mean is not a boundary measurement. An impossible
    jump is not silently interpolated, and a bad reading is not carried
    forward as the initial SoC of another segment.
    """
    readings = []
    trusted = None
    # Generous physical bound, including quantization and conversion losses.
    max_kw = max(config["rated"], config["charge"], config["discharge"]) * 1.5
    for state in sorted(states, key=lambda r: r.last_updated.timestamp()):
        stamp = state.last_updated.timestamp()
        value = _num(state.state)
        valid = (value is not None and 0 <= value <= 100
                 and not state.attributes.get("restored")
                 and state.attributes.get("unit_of_measurement") == "%")
        if valid and trusted is not None:
            elapsed = max(0, stamp-trusted[0])
            possible = 3 + max_kw*elapsed/3600/config["capacity"]*100
            valid = abs(value-trusted[1]) <= possible
        if valid:
            trusted = (stamp, value)
        readings.append((stamp, value if valid else None))
    # A bad observation within an hour makes that entire hour ineligible.
    # An observation exactly at the boundary belongs to both adjacent hours.
    result = {}
    index = 0
    held = None
    for t in range(start, end, 3600):
        while index < len(readings) and readings[index][0] <= t:
            held = readings[index]
            index += 1
        initial = held
        # HA records changed values, not every report. A held valid SoC
        # can last many hours. The interval separately requires historical
        # telemetry=on and complete power measurements; age alone would
        # hide a real failure to charge (e.g. a battery held at 40%).
        valid = bool(initial and initial[1] is not None)
        while index < len(readings) and readings[index][0] <= t+3600:
            held = readings[index]
            valid = valid and held[1] is not None
            index += 1
        if valid and held and held[1] is not None:
            result[t] = (initial[1], held[1])
    return result


def compare_valid_hours(start, end, cfg, slots, prices, *, samples, import_info,
                        short, hourly, short_limits, hourly_limits, mode_states,
                        telemetry_states, soc_hours, soc_source):
    """Count complete valid hours, then simulate contiguous segments separately."""
    # Validate user input even when no historical measurement qualifies.
    slots = validate_schedule(slots)
    if any(s["mode"] == "charge" and "grid_current_a" not in s for s in slots):
        raise ValueError("Podaj maksymalny prąd ładowania z sieci.")
    excluded = dict(mode=0, telemetry=0, soc=0, measurements=0)
    segments = []
    current = None
    for t in range(start,end,3600):
        if not _held_state(mode_states,t,t+3600,"Sterowanie"):
            excluded["mode"] += 1
        elif not _held_state(telemetry_states,t,t+3600,"on"):
            excluded["telemetry"] += 1
        elif t not in soc_hours:
            excluded["soc"] += 1
        elif t not in samples or not isfinite(samples[t]) or samples[t] < 0:
            excluded["measurements"] += 1
        else:
            rows = None
            # A partial fine-grained hour is not rescued by an average
            # that may conceal the gap. Old hourly data is usable when
            # five-minute statistics for the hour no longer exist.
            has_short = any(tick in values for values in short.values()
                            for tick in range(t,t+3600,300))
            powers,step,limits = ((short,300,short_limits) if has_short
                                  else (hourly,3600,hourly_limits))
            if powers:
                try:
                    rows = recorder_rows(powers,t,t+3600,step,config=cfg,
                            initial=soc_hours[t][0],final=soc_hours[t][1],limits=limits)
                except ValueError:
                    pass
            if rows is None:
                excluded["measurements"] += 1
            else:
                if current is None or current["end"] != t:
                    current = dict(start=t,end=t,rows={},resolution=5)
                    segments.append(current)
                current["end"] = t+3600
                current["rows"].update(rows)
                current["resolution"] = max(current["resolution"],step//60)
                continue
        current = None

    total = (end-start)//3600
    included = total-sum(excluded.values())
    result = dict(start=start,end=end,tariff=cfg["tariff"],hours=included,
                  expected_hours=total,included_hours=included,excluded_hours=total-included,
                  excluded_reasons=excluded,segment_count=len(segments),minutes=included*60,
                  historical_assumptions=True,ems_active_verified=bool(included),active=bool(included),
                  soc_history_source=soc_source,soc_history_estimated=False,**import_info)
    if not included:
        return dict(result,actual=None,model=None,actual_adjusted=None,model_adjusted=None,
                    difference=None,savings=None,message="Brak pełnych godzin z poprawnymi danymi i włączonym sterowaniem EMS.")
    outcomes = [simulate(seg["rows"],{},seg["end"],(seg["end"]-seg["start"])//3600,
                         slots,prices,import_samples=samples) for seg in segments]
    sum_fields = ("actual","model","measured","estimated","actual_adjusted","model_adjusted",
                  "raw_difference","difference","replacement_kwh","replacement_cost")
    result.update({k:sum(r[k] for r in outcomes) for k in sum_fields})
    result.update(resolution_minutes=max(s["resolution"] for s in segments),
                  replacement_ems_cost=sum(r["replacement_cost"] for r in outcomes if r["replacement_side"]=="ems"),
                  replacement_tou_cost=sum(r["replacement_cost"] for r in outcomes if r["replacement_side"]=="tou"),
                  savings=None if import_info["import_estimated"] else result["difference"],
                  message="Porównano tylko pełne godziny z poprawnymi danymi i włączonym sterowaniem EMS.")
    if len(outcomes)==1:
        for k in ("initial","final","simulated","capacity","gap","actual_stored_kwh","simulated_stored_kwh",
                  "replacement_side","replacement_rate","replacement_year"):
            result[k]=outcomes[0][k]
        result.update(compared_start=outcomes[0]["start"],compared_end=outcomes[0]["end"])
    return result


async def compare(co,hass,msg):
    from homeassistant.components.recorder import get_instance
    from homeassistant.components.recorder.statistics import statistics_during_period
    from homeassistant.components.recorder.history import get_significant_states
    now = datetime.now(timezone.utc)
    start,end = comparison_period(msg,now)
    if co is None or not hasattr(co,"savings_lock") or co.savings_lock.locked():
        raise ValueError("Porównanie jest chwilowo niedostępne. Spróbuj ponownie.")
    cfg,sources,_,limit_ids = _configuration(co)
    soc_sources=history_soc_sources(co)
    if not soc_sources:
        raise ValueError("Nie rozpoznano źródła historii SoC falownika Deye. Sprawdź przypisania falownika.")
    from .import_history import import_sources, collect_import
    import_boundary, candidates, label = import_sources(co,hass,msg.get("entity",""))
    try:
        mode,telemetry = _mode_entities(hass,co)
    except (AttributeError,ImportError,RuntimeError):
        mode,telemetry = None,None
    async with co.savings_lock:
        key = (import_boundary,tuple(candidates),label,start,end,tuple(sources.items()),tuple(soc_sources),tuple(limit_ids.items()),mode,telemetry)
        cached = getattr(co,"savings_recorder_cache",None)
        if cached and cached[0]==key and now < cached[1]:
            data = cached[2]
        else:
            recorder=get_instance(hass)
            def collect():
                begin=datetime.fromtimestamp(start,timezone.utc)
                stop=datetime.fromtimestamp(end,timezone.utc)
                samples,import_info = collect_import(hass,statistics_during_period,start,end,import_boundary,candidates,label)
                powers,limits = {},{}
                ids={v for v in limit_ids.values() if v}
                for period in ("5minute","hour"):
                    stats=statistics_during_period(hass,begin,stop,set(sources.values()),period,{"power":"W"},{"mean"})
                    powers[period]={k:_index(stats,v,"mean") for k,v in sources.items()}
                    limits[period]={}
                    if ids:
                        try:
                            ls=statistics_during_period(hass,begin,stop,ids,period,{"current":"A","voltage":"V"},{"min"})
                            limits[period]={k:_index(ls,v,"min") for k,v in limit_ids.items() if v}
                        except (ValueError,TypeError,KeyError,RuntimeError):
                            pass
                # One bulk raw history read, including the observations needed
                # at the first and last boundaries; no per-hour database query.
                entities=list(dict.fromkeys([*soc_sources,*[e for e in (mode,telemetry) if e]]))
                try:
                    evidence=get_significant_states(hass,begin-timedelta(hours=2),stop+timedelta(seconds=1),
                                entity_ids=entities,include_start_time_state=True,significant_changes_only=False)
                except (ValueError,TypeError,KeyError,AttributeError,RuntimeError):
                    evidence={}
                return samples,import_info,powers,limits,evidence
            try:
                data = await asyncio.wait_for(recorder.async_add_executor_job(collect),25)
            except TimeoutError as exc:
                raise ValueError("Pobieranie historii trwało zbyt długo. Spróbuj ponownie lub wybierz krótszy okres.") from exc
            co.savings_recorder_cache=(key,now+timedelta(minutes=5),data)
        def calculate():
            samples,import_info,powers,limits,evidence=data
            candidates=[(entity,measured_soc_hours(evidence.get(entity,[]),start,end,cfg)) for entity in soc_sources]
            soc_source,soc_hours=max(candidates,key=lambda pair:len(pair[1]))
            return compare_valid_hours(start,end,cfg,msg["slots"],msg["prices"],
                        samples=samples,import_info=import_info,short=powers["5minute"],hourly=powers["hour"],
                        short_limits=limits["5minute"],hourly_limits=limits["hour"],
                        mode_states=evidence.get(mode,[]),telemetry_states=evidence.get(telemetry,[]),
                        soc_hours=soc_hours,soc_source=soc_source)
        return await hass.async_add_executor_job(calculate)
