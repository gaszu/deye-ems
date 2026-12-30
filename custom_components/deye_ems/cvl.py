"""Opt-in TOP BALANCE voltage lease. Only a single identified master is writable."""
from __future__ import annotations

import asyncio
from copy import deepcopy
from decimal import Decimal, InvalidOperation
import re

from .grid_control import calculate_grid_charge_cap

MODES = {"cell": "cell_request_charge_voltage", "pack": "bulk_voltage"}
GUARDS = ("count", "ovp", "highest", "allowed", "ceiling")
AGE = 30


class Unsafe(ValueError):
    """A missing prerequisite is never a reason to force a BMS setting."""


def require(ok, reason):
    if not ok:
        raise Unsafe(reason)


def number(value):
    try:
        result = Decimal(str(value))
        if result.is_finite():
            return result
    except (ValueError, InvalidOperation):
        pass
    raise Unsafe("Brak poprawnej wartości liczbowej CVL.")


def identity(co, entity, mode):
    # HA's entity_id is editable. Verify original ESPHome name and persistent
    # registry identity as well, so a renamed OVP control cannot be targeted.
    from homeassistant.helpers import entity_registry
    entry = entity_registry.async_get(co.hass).async_get(entity)
    require(entry and entry.platform == "esphome" and entry.device_id and entry.unique_id
            and not entry.disabled_by, "Nie potwierdzono tożsamości nastawy ESPHome.")
    name = re.sub(r"[^a-z0-9]+", "_", (entry.original_name or "").lower()).strip("_")
    require(mode in MODES and entity.startswith("number.") and name.endswith(MODES[mode])
            and entity.endswith("_"+MODES[mode]), "Dozwolone są wyłącznie JK Cell Request Charge Voltage lub YamBMS Bulk Voltage.")
    return [entry.device_id, entry.unique_id]


def configuration(co, raw):
    require(isinstance(raw, dict), "Nieprawidłowe ustawienia CVL.")
    if not raw:
        return {}
    def field(row, key, domains):
        value = row.get(key)
        require(isinstance(value, str) and re.fullmatch(r"[a-z_]+\.[a-z0-9_]+", value)
                and value.split(".")[0] in domains, "Sprawdź encje CVL i zabezpieczeń modułów.")
        return value
    result = {"read": field(raw, "read", ("sensor",))}
    mode = raw.get("mode", "read")
    if mode == "read":
        return result
    require(isinstance(mode, str) and mode in MODES, "Nieznany rodzaj nastawy CVL.")
    write = field(raw, "write", ("number",))
    cells = number(raw.get("cells"))
    require(1 <= cells <= 256 and cells == int(cells), "Sprawdź liczbę ogniw szeregowych.")
    modules = co.top_balance_modules
    rows = raw.get("guards")
    require(isinstance(rows, list) and 0 < len(rows) == len(modules) <= 32
            and (mode == "pack" or len(rows) == 1), "Wymagane zabezpieczenia każdego modułu i jeden wspólny sterownik.")
    result.update(mode=mode, write=write, cells=int(cells), guards=[], modules=modules,
                  identity=identity(co, write, mode))
    if mode == "pack":
        result.update(combined=field(raw, "combined", ("sensor",)),
                      total=field(raw, "total", ("sensor",)), offset=field(raw, "offset", ("number",)))
    for row in rows:
        require(isinstance(row, dict), "Brak danych modułu.")
        limit = number(row.get("ceiling"))
        require(0 < limit < 10, "Wpisz limit producenta w V na ogniwo.")
        result["guards"].append(dict(count=field(row, "count", ("sensor","number")),
            ovp=field(row, "ovp", ("sensor","number")), highest=field(row, "highest", ("sensor",)),
            allowed=field(row, "allowed", ("binary_sensor",)), ceiling=float(limit)))
    ids = [v for v in result.values() if isinstance(v, str) and "." in v] + modules
    ids.extend(v for row in result["guards"] for v in row.values() if isinstance(v, str))
    require(len(ids) == len(set(ids)) and write not in co._sources.values(),
            "Nie powtarzaj encji CVL, prądu ani zabezpieczeń.")
    return result


def sample(co, entity, unit=None, after=None):
    state = co.hass.states.get(entity)
    require(state and not state.attributes.get("restored"), "Brak odczytu CVL lub zabezpieczenia modułu.")
    at = getattr(state, "last_reported", None) or state.last_updated
    require(at and at.tzinfo and 0 <= co._now().timestamp()-at.timestamp() <= AGE
            and (after is None or at.timestamp() > after), "Oczekiwanie na świeży odczyt CVL lub zabezpieczenia.")
    require(unit is None or state.attributes.get("unit_of_measurement") == unit, "Nieprawidłowa jednostka pomiaru CVL.")
    return state


def voltage(co, entity, after=None):
    value = number(sample(co, entity, "V", after).state)
    require(value > 0, "Nieprawidłowe napięcie CVL.")
    return value


def actuator(co, cfg, requested, after=None):
    entity = cfg["write"]
    require(identity(co, entity, cfg["mode"]) == cfg["identity"], "Zmieniono urządzenie CVL. Sprawdź przypisanie.")
    state = sample(co, entity, "V", after)
    low, high, step = (number(state.attributes.get(k)) for k in ("min","max","step"))
    actual = number(state.state)
    require(step > 0 and all(0 < v <= high and v >= low and (v-low) % step == 0 for v in (actual, requested)),
            "Zakres lub krok nastawy BMS nie pozwala na dokładny zapis.")
    return actual


def inspect(co, cfg, session, *, initial=False):
    now = co._now()
    inputs = co._read_inputs(now)
    require(not co._stopped and not co._cvl_stop and co.mode == "active" and not co._owner_conflicts()
            and not co._startup_control_issue and not co._setup_parameter_issues(now)
            and co._top_balance_record_valid(session) and session.get("enabled") is True
            and co._hardware_modes_ok() and co._clocks_ok(now) and co._tariff_control_ok(now)
            and not session.get("settings_hold") and not co._summer_record_active(),
            "Brak potwierdzenia bezpiecznego sterowania EMS.")
    require(inputs["telemetry_valid"] and inputs["soc_valid"] and inputs["bms_valid"]
            and inputs["bms_cap_a"] > 0 and inputs["grid_charge_limit_valid"]
            and co._top_balance_limits(session.get("max_voltage_v"), session.get("end_current_a")),
            "Brak zgody BMS, poprawnych limitów lub pomiarów.")
    goal = number(session["max_voltage_v"])
    # Require a recent physical reading even if the normal telemetry window
    # accepts older reports. Never raise against a rounded display value.
    measured = voltage(co, co._sources["voltage"])
    require(measured <= goal, "Napięcie baterii przekracza cel TOP BALANCE.")
    cells = cfg["cells"]
    target = goal / cells if cfg["mode"] == "cell" else goal
    actual = actuator(co, cfg, target)
    reported = voltage(co, cfg["read"])
    if initial:
        grid = co._grid_input(inputs, now, session["target"], True)
        cap = calculate_grid_charge_cap(grid)
        require(cap["telemetry_ok"] and cap["grid_within_limits"] and cap["cap_a"] > 0
                and (co._top_balance_zero(inputs, grid) or
                     session.get("continue_charge") and co._top_balance_continuation_safe(inputs, grid, now)
                     and inputs["current_a"] <= cap["cap_a"]),
                "Nie potwierdzono bezpiecznego prądu przed zmianą CVL.")
        require(inputs["soc"] < session["target"] and measured < goal
                and session["slot"] == co._window(now)[4], "Cel osiągnięty lub zmienił się slot.")
        require(actual < target and reported == actual * (cells if cfg["mode"] == "cell" else 1),
                "CVL już wystarcza albo BMS ogranicza napięcie niezależnie od nastawy.")
    require(cfg["modules"] == session.get("module_current_entities") == co.top_balance_modules
            and co._top_balance_module_currents(cfg["modules"], now) is not None,
            "Nie potwierdzono listy i świeżych prądów wszystkich modułów.")
    if cfg["mode"] == "pack":
        require(all(number(sample(co, cfg[k]).state) == len(cfg["modules"]) for k in ("combined","total"))
                and number(sample(co, cfg["offset"], "V").state) == 0,
                "YamBMS nie potwierdził wszystkich modułów lub ma niezerową korektę napięcia.")
    for i, row in enumerate(cfg["guards"], 1):
        highest = voltage(co, row["highest"])
        ovp = voltage(co, row["ovp"])
        ceiling = number(row["ceiling"])
        # OVP is a trip threshold, never the operating limit. Check the
        # independent manufacturer limit and the measured highest cell too.
        # Even an equal distribution of the requested rise must leave the
        # highest observed cell within its own approved operating range.
        upper = highest + (goal-reported)/cells if initial else highest
        require(number(sample(co, row["count"]).state) == cells
                and sample(co, row["allowed"]).state == "on"
                and highest*cells >= measured
                and goal <= cells*ceiling and goal < cells*ovp
                and upper <= ceiling and upper < ovp,
                f"Moduł {i} nie potwierdza zgody lub bezpiecznego napięcia ogniw.")
    return actual, target, reported, goal


def display(co):
    cfg = co._memory["cvl_config"]
    record = co._memory["cvl_journal"]
    if not cfg and not record:
        return None
    msg = co._cvl_message
    try:
        value = float(voltage(co, cfg["read"]))
    except (Unsafe, KeyError):
        value = None
    if cfg.get("write") and not msg and not record:
        msg = "Zmiana CVL wymaga nowej sesji i potwierdzenia wszystkich zabezpieczeń."
    if not cfg.get("write"):
        msg = "Tylko odczyt. BMS ogranicza napięcie ładowania. EMS nie zmienia CVL."
    return {"config": {k:v for k,v in cfg.items() if k != "identity"}, "voltage": value,
            "message": msg, "phase": record.get("phase"), "original": record.get("old")}


async def persist(co, record):
    previous = co._memory["cvl_journal"]
    co._memory["cvl_journal"] = record
    try:
        await co._save()
    except BaseException:
        co._memory["cvl_journal"] = previous
        raise


async def send(co, cfg, value):
    # The sole BMS write boundary. Never write protection, offset or current.
    async with asyncio.timeout(10):
        await co.hass.services.async_call("number", "set_value",
            {"entity_id": cfg["write"], "value": float(value)}, blocking=True)


async def restore(co):
    """Only lower our own exact value. Keep an unresolved journal across restarts."""
    rec = co._memory["cvl_journal"]
    if not rec:
        return
    co._cvl_stop = True
    co._cvl_message = "Przywracanie pierwotnego CVL. Oczekiwanie na odczyt BMS i falownika."
    try:
        if rec.get("phase") not in ("restore","conflict"):
            rec = dict(rec, phase="restore")
            await persist(co, rec)
        cfg = co._memory["cvl_config"]
        require(cfg == rec["config"], "Zmieniła się konfiguracja CVL. Wymagana kontrola operatora.")
        old, wanted = number(rec["old"]), number(rec["wanted"])
        require(old < wanted, "Nieprawidłowy zapis pierwotnego CVL.")
        # An off-step manual edit is still a conflict, even if later corrected.
        actual = number(sample(co, cfg["write"], "V").state)
        if actual in (old, wanted):
            actual = actuator(co, cfg, old)
        if actual == old:
            # A call that timed out can still take effect later. Do not
            # discard its baseline on a cached pre-command reading.
            after = rec.get("restore_at", rec["at"])
            actuator(co, cfg, old, after)
            require(voltage(co, cfg["read"], after) <= number(rec["baseline"]),
                    "Falownik nie potwierdził powrotu do pierwotnego limitu CVL.")
            if not rec.get("confirmed") and co._now().timestamp()-rec["at"] < AGE:
                return
            await persist(co, {})
            co._cvl_message = "Potwierdzono przywrócenie pierwotnego CVL."
            return
        if actual != wanted or rec["phase"] == "conflict":
            if rec["phase"] != "conflict":
                await persist(co, dict(rec, phase="conflict"))
            co._cvl_message = "Obca zmiana CVL. EMS jej nie nadpisze. Sprawdź BMS i ręcznie przywróć pierwotną nastawę."
            return
        if co._owner_conflicts():
            co._cvl_message = "Konflikt sterowania. Przywracanie CVL jest wstrzymane."
            return
        now = co._now().timestamp()
        if "restore_at" in rec and now-rec["restore_at"] < AGE:
            return
        await persist(co, dict(rec, restore_at=now))
        require(not co._owner_conflicts() and actuator(co, cfg, old) == wanted,
                "Zmiana CVL przed przywróceniem. Ponowne sprawdzenie odczytu.")
        await send(co, cfg, old)
    except Unsafe as exc:
        co._cvl_message = "Przywracanie CVL. "+str(exc)
    except Exception:
        co._cvl_message = "Nie potwierdzono przywrócenia CVL. EMS zachowuje oryginał i ponowi kontrolę."


async def manage(co):
    """Called only under the coordinator lock. Service success is not readback."""
    cfg = co._memory["cvl_config"]
    rec = co._memory["cvl_journal"]
    session = co._memory["top_balance"]
    if not rec and not session.get("cvl_start"):
        return
    if rec and (rec.get("phase") in ("restore","conflict") or not session.get("enabled")
                or co._cvl_stop or co._stopped or co.mode != "active"):
        await restore(co)
        return
    if not session.get("enabled"):
        return
    try:
        if not rec:
            session["cvl_start"] = False
            actual, target, reported, goal = inspect(co, cfg, session, initial=True)
            rec = dict(phase="prepared", config=deepcopy(cfg), old=str(actual), wanted=str(target),
                       baseline=str(reported), at=co._now().timestamp())
            await persist(co, rec)
            try:
                require(inspect(co, cfg, session, initial=True) == (actual,target,reported,goal),
                        "Warunki zmieniły się przed zapisem CVL.")
            except Exception:
                # No service call was attempted. Never undo an operator's
                # concurrent change even if it exactly matches our target.
                rec["phase"] = "conflict"
                await persist(co, {})
                co._cvl_message = "Warunki zmieniły się przed zapisem. EMS nie zmienił CVL."
                return
            await send(co, cfg, target)
            co._cvl_message = "Wysłano żądanie CVL. EMS czeka na odczyt BMS i falownika."
            return
        require(rec["config"] == cfg, "Zmieniły się przypisania CVL.")
        actual, target, reported, goal = inspect(co, cfg, session)
        require(target == number(rec["wanted"]) and reported <= goal, "Rozbieżność napięcia CVL.")
        if actual == target and reported == goal:
            try:
                actuator(co, cfg, target, rec["at"])
                voltage(co, cfg["read"], rec["at"])
            except Unsafe:
                if not rec.get("confirmed") and co._now().timestamp()-rec["at"] < AGE:
                    co._cvl_message = "Oczekiwanie na nowe odczyty CVL po poleceniu."
                    return
                raise
            if not rec.get("confirmed"):
                await persist(co, dict(rec, phase="active", confirmed=True))
            co._cvl_message = "BMS i falownik potwierdziły CVL dla TOP BALANCE."
            return
        require(not rec.get("confirmed") and actual in (number(rec["old"]), target)
                and 0 <= co._now().timestamp()-rec["at"] < AGE, "Brak zgodnego odczytu CVL lub zmiana limitu przez BMS.")
        co._cvl_message = "Oczekiwanie na potwierdzenie CVL przez BMS i falownik."
    except Exception as exc:
        reason = str(exc) if isinstance(exc, Unsafe) else "Nie potwierdzono bezpiecznego zapisu CVL."
        await restore(co)
        co._cvl_message = reason+" "+(co._cvl_message if co._memory["cvl_journal"] else "Pozostaje zwykły limit BMS.")


def ready(co):
    """Recheck both live readings at the final positive dispatch boundary."""
    rec = co._memory["cvl_journal"]
    if not rec:
        return True
    if rec.get("phase") != "active":
        return False
    try:
        actual, target, reported, goal = inspect(co, rec["config"], co._memory["top_balance"])
        return actual == target == number(rec["wanted"]) and reported == goal
    except (KeyError, ValueError, ArithmeticError):
        return False
