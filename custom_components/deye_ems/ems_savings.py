"""Read-only static TOU counterfactual. Never reconstruct old limits from current settings."""
import asyncio
from datetime import datetime, timezone, timedelta
import hashlib
import json
from math import isfinite

from .g11_schedule import validate_schedule
from .tariff_calendar import WARSAW, _clock
from .tariff_costs import RATES, billing_zone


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
    from homeassistant.helpers.storage import Store
    store = Store(hass, 1, "deye_ems.savings."+entry.entry_id)
    rows = await store.async_load() or {}
    cutoff = datetime.now(timezone.utc).timestamp()-50*3600
    co.savings_rows = {t:r for t,r in rows.items() if isinstance(t,str) and t.isdecimal()
                       and len(t)<=11 and cutoff <= int(t) < cutoff+50*3600
                       and isinstance(r,list) and len(r)==16 and r[1] in RATES
                       and all(type(v) in (int,float) and isfinite(v) and v>=0 for v in r[3:])
                       and r[6]>0 and max(r[3],r[-1])<=100} if isinstance(rows,dict) else {}
    co.savings_lock = asyncio.Lock()
    current = None

    def capture():
        nonlocal current
        try:
            now = int(datetime.now(timezone.utc).timestamp())
            minute = now//60*60
            # A failed coordinator refresh can notify listeners with the last good payload.
            stamp = int(datetime.fromisoformat(co.data["updated_at"]).timestamp())
            fresh = co.last_update_success and 0 <= now-stamp <= 30
            if current is None or current[0] != minute:
                if current:
                    stamp, points = current
                    # Unfinished minutes never survive as complete evidence after restart.
                    if points and points[0][0]-stamp <= 25 and stamp+60-points[-1][0] <= 25 and all(
                            v and v[:3] == points[0][1][:3] and t-points[max(0,k-1)][0] <= 30
                            for k,(t,v) in enumerate(points)):
                        samples = [v for _,v in points]
                        row = samples[0][:]
                        for k in (4, 5, 14):
                            row[k] = sum(v[k] for v in samples)/len(samples)
                        for k in range(7,13):
                            row[k] = min(v[k] for v in samples)
                        row[13] = max(v[13] for v in samples)
                        co.savings_rows[str(stamp)] = row + [samples[-1][3]]
                        if len(co.savings_rows) > 3060:
                            co.savings_rows = {k:v for k,v in co.savings_rows.items() if int(k)>=minute-50*3600}
                        # Batch disk I/O. A crash can leave a gap, never interpolated evidence.
                        if minute % 900 == 0:
                            store.async_delay_save(lambda: dict(co.savings_rows), 1)
                current = (minute, [])
            if not current[1] or current[1][-1][0] != now:
                current[1].append((now, observe(co) if fresh else None))
        except (ValueError, KeyError, TypeError, AttributeError, ArithmeticError):
            current = (minute, [(now, None)])
    co.savings_store = store
    entry.async_on_unload(co.async_add_listener(capture))
    capture()


def simulate(rows, totals, end, hours, slots, prices):
    if type(hours) is not int or hours not in (1, 6, 12, 24, 48):
        raise ValueError("Wybierz zakres historii.")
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
        raise ValueError(f"Pokrycie {present}/{len(history)} minut. Potrzebna ciągła historia aktywnego EMS, PV, domu, SoC i limitów.")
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
                        max(0,target-storage)*60/.95)/.90)
            storage += extra*.90*.95/60
        imported = (load-solar-draw+extra)/60
        estimated += imported
        model += imported*price
    final = history[-1][-1]
    gap = storage-final*capacity/100
    return dict(start=start,end=end,minutes=present,tariff=tariff,actual=actual,model=model,
                measured=measured,estimated=estimated,initial=soc,final=final,capacity=capacity,
                simulated=storage*100/capacity,gap=gap,difference=model-actual,
                savings=model-actual if abs(gap)<1e-6 else None)


async def compare(co,hass,msg):
    from homeassistant.components.recorder import get_instance
    from homeassistant.components.recorder.statistics import statistics_during_period
    end = int(datetime.now(timezone.utc).timestamp())//3600*3600
    entity = msg["entity"]
    if not hasattr(co,"savings_lock") or co.savings_lock.locked():
        raise ValueError("Historia symulacji nie jest jeszcze dostępna.")
    async with co.savings_lock:
        now = datetime.now(timezone.utc)
        key, expiry, totals = getattr(co,"savings_meter",(None, now, {}))
        if key != (entity,end) or now >= expiry:
            stop = datetime.fromtimestamp(end,timezone.utc)
            stats = await asyncio.wait_for(get_instance(hass).async_add_executor_job(
                statistics_during_period,hass,stop-timedelta(hours=49),stop,{entity},"hour",
                {"energy":"kWh"},{"sum"}),12)
            totals = {}
            for r in stats.get("statistics",stats).get(entity,[]):
                t = r["start"]
                v = r.get("sum")
                if type(v) in (int,float) and isfinite(v) and v>=0:
                    totals[t.timestamp() if isinstance(t,datetime) else t] = v
            co.savings_meter = ((entity,end),now+timedelta(minutes=5),totals)
        return await hass.async_add_executor_job(simulate,dict(co.savings_rows),totals,end,
                                                msg["hours"],msg["slots"],msg["prices"])
