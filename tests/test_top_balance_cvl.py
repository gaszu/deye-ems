"""Synthetic BMS, inverter and actual admin WebSocket command handling."""
import asyncio
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from test_runtime import runtime
from test_top_balance_pending import Panel, START, MODULE
from test_g11_schedule import confirm

cvl = runtime.cvl
READ = "sensor.inverter_bms_charging_voltage"
JK = "number.lab_cell_request_charge_voltage"
YAM = "number.master_bulk_voltage"


def registry(co, entity, mode):
    if entity != {"cell": JK, "pack": YAM}.get(mode):
        raise cvl.Unsafe("Niedozwolona nastawa")
    return ["device", entity]


async def fixture(pack=False, profile=None):
    p = Panel()
    h = p.h
    if profile:
        h.co._options["tariff_profile"] = profile
        for row in h.co._tou_program(h.now)["rows"]:
            i=row["slot"]
            h.set(f"tou_time_{i}",row["time"])
            h.set(f"tou_gc_{i}","on" if row["grid_charge_allowed"] else "off")
        for i in range(1,7):
            key = f"tou_soc_{i}"
            h.set(key,h.co._state(key).state,"%",attributes={"max":100})
    h.co._memory["mode"] = "shadow"
    h.set_entity(READ, 55.2,"V")
    p.writer = YAM if pack else JK
    p.original = 55.2 if pack else 3.45
    p.target = 56 if pack else 3.5
    p.config = dict(read=READ,write=p.writer,mode="pack" if pack else "cell",cells=16,guards=[])
    h.set_entity(p.writer,p.original,"V",attributes={"min":50 if pack else 3,"max":58 if pack else 4,
                                                         "step":0.1 if pack else 0.001})
    if pack:
        p.config.update(combined="sensor.combined", total="sensor.total",offset="number.charger_offset_v")
        h.set_entity("sensor.combined",2)
        h.set_entity("sensor.total",2)
        h.set_entity("number.charger_offset_v",0,"V")
        h.co._memory["top_balance_modules"]["entities"].append("sensor.second_current")
        h.set_entity("sensor.second_current", 7, "A")
    for i,_ in enumerate(h.co.top_balance_modules):
        row = dict(count=f"sensor.cells_{i}",ovp=f"number.ovp_{i}",highest=f"sensor.highest_{i}",
                   allowed=f"binary_sensor.allowed_{i}",ceiling=3.51)
        p.config["guards"].append(row)
        h.set_entity(row["count"],16)
        h.set_entity(row["ovp"],3.519,"V")
        h.set_entity(row["highest"],3.46,"V")
        h.set_entity(row["allowed"],"on")
    p.writes=[]
    p.fail=False
    p.echo=True
    async def call(domain,action,data,**kw):
        entity=data["entity_id"]
        if entity==p.writer:
            assert domain=="number" and action=="set_value" and kw["blocking"]
            rec=h.store.saved["cvl_journal"]
            assert float(rec["old"])==p.original
            assert float(rec["wanted"])==p.target
            p.writes.append(data["value"])
            if p.echo:
                h.set_entity(entity,data["value"],attributes=h.states[entity].attributes)
            if p.fail:
                raise OSError("interrupted")
            return
        assert not entity.startswith("number.ovp") and entity!="number.charger_offset_v"
        await h.call(domain,action,data,**kw)
    h.hass.services.async_call=call
    return p


async def start(p, raw=None):
    await p.send(command="cvl_config",cvl_config=p.config if raw is None else raw)
    p.h.active()
    await p.send(**START)
    await p.host.drain()


async def confirm_raise(p):
    p.h.advance(3)
    p.h.set_entity(READ,56,"V")
    await p.h.tick()


class CVL(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        stub=patch.object(cvl,"identity",registry)
        stub.start()
        self.addCleanup(stub.stop)

    async def test_master_and_cell_roundtrip(self):
        for pack in (False,True):
            p=await fixture(pack)
            await start(p)
            self.assertEqual(p.writes,[p.target],p.h.co.cvl_status)
            self.assertEqual(p.h.co.cvl_status["phase"],"prepared")
            self.assertFalse(any(p.h.current_calls()))
            await confirm_raise(p)
            self.assertEqual(p.h.co.cvl_status["phase"],"active")
            await p.send(command="top_balance",enabled=False)
            self.assertEqual(p.writes,[p.target,p.original])
            self.assertTrue(p.h.store.saved["cvl_journal"])
            p.h.advance(5)
            p.h.set_entity(READ,55.2,"V")
            await p.h.tick()
            self.assertFalse(p.h.store.saved["cvl_journal"])

    async def test_no_write_without_complete_safe_data(self):
        for entity,value,unit,age in (("sensor.combined",1,None,0),("sensor.cells_1",15,None,0),
                ("number.ovp_1",3.5,"V",0),("sensor.highest_1",3.52,"V",0),
                ("sensor.highest_0",3.4,"V",31),("sensor.highest_1",0.5,"V",0),("binary_sensor.allowed_1","off",None,0),
                ("number.charger_offset_v",0.1,"V",0),(READ,"unavailable","V",0),
                (READ,55.2,"mV",0),(READ,55.2,"V",31),("sensor.second_current",1,"A",31)):
            with self.subTest(entity=entity):
                p=await fixture(True)
                p.h.set_entity(entity,value,unit,age=age)
                await start(p)
                self.assertFalse(p.writes)
                self.assertTrue(p.h.co.cvl_status["message"])

    async def test_disabled_readonly_and_bad_binding(self):
        for config in ({},{"read":READ}):
            p=await fixture()
            await start(p,config)
            self.assertFalse(p.writes)
            if config:
                self.assertEqual((await p.send())["cvl"]["voltage"],55.2)
        p=await fixture()
        for bad in (dict(write="number.ovp_0"),dict(cells=0),dict(guards=[]),dict(mode="pack")):
            with self.assertRaises(ValueError):
                await p.send(command="cvl_config",cvl_config={**p.config,**bad})

    async def test_manual_change_and_unavailable_restore(self):
        p=await fixture()
        await start(p)
        await confirm_raise(p)
        h=p.h
        attrs=h.states[JK].attributes
        h.set_entity(JK,"unavailable",attributes=attrs)
        await p.send(command="top_balance",enabled=False)
        self.assertEqual(h.store.saved["cvl_journal"]["old"],"3.45")
        h.advance(5)
        h.set_entity(JK,3.4605,attributes=attrs)
        await h.tick()
        self.assertEqual(h.co.cvl_status["phase"],"conflict")
        h.set_entity(JK,3.5,attributes=attrs)
        await h.tick()
        self.assertEqual(p.writes,[3.5])
        h.set_entity(JK,3.45,attributes=attrs)
        h.set_entity(READ,55.2,"V")
        await h.tick()
        self.assertFalse(h.co._memory["cvl_journal"])

    async def test_transport_failure_and_restart_keep_original(self):
        p=await fixture()
        p.fail=True
        await start(p)
        self.assertEqual(p.writes,[3.5,3.45])
        self.assertEqual(p.h.store.saved["cvl_journal"]["old"],"3.45")
        p=await fixture()
        await start(p)
        h=p.h
        saved=deepcopy(h.store.saved)
        self.assertEqual(saved["cvl_journal"]["phase"],"prepared")
        h.co=runtime.DeyeEMSCoordinator(h.hass,h.entry,store=h.store,clock=lambda:h.now,
                                       statistics_provider=h.statistics)
        await h.co.async_initialize()
        h.co._plan_due = h.now.timestamp()+10000
        self.assertTrue(h.co._memory["top_balance"]["enabled"])
        self.assertIsNone(h.co.top_balance_request)
        h.advance(2)
        await h.tick()
        self.assertEqual(p.writes,[3.5,3.45])
        h.advance(31)
        await h.tick()
        self.assertFalse(h.co._memory["cvl_journal"])
        self.assertEqual(p.writes,[3.5,3.45])

    async def test_not_confirmed_without_fresh_inverter_echo(self):
        p=await fixture()
        await start(p)
        p.h.advance(5)
        await p.h.tick()
        self.assertEqual(p.h.co.cvl_status["phase"],"prepared")
        p.h.advance(31)
        await p.h.tick()
        self.assertEqual(p.writes,[3.5,3.45])

    async def test_stop_and_dynamic_goal(self):
        p=await fixture()
        p.target=3.49
        await p.send(command="cvl_config",cvl_config=p.config)
        p.h.active()
        await p.send(**{**START,"max_voltage_v":55.84})
        await p.host.drain()
        self.assertEqual(p.writes,[3.49])
        try:
            await p.send(command="mode",mode="shadow")
        except ValueError as e:
            self.assertIn("przywraca nastawy",str(e))
        self.assertEqual(p.writes,[3.49,3.45])

    async def test_each_runtime_tariff(self):
        from test_websocket import CALENDAR
        for row in CALENDAR.calendar_profiles():
            if not row.get("runtime_allowed"):
                continue
            with self.subTest(profile=row["profile_id"]):
                p=await fixture(profile=row["profile_id"])
                await start(p)
                self.assertEqual(p.writes,[3.5],p.h.co.cvl_status)
                await confirm_raise(p)
                self.assertEqual(p.h.co.cvl_status["phase"],"active")
                await p.send(command="top_balance",enabled=False)
                self.assertEqual(p.writes,[3.5,3.45])

    async def test_safety_change_while_saving_and_storage_failure(self):
        for storage_failure in (True,False):
            p=await fixture()
            h=p.h
            await p.send(command="cvl_config",cvl_config=p.config)
            h.active()
            save=h.co._save
            async def guarded():
                if h.co._memory["cvl_journal"].get("phase")=="prepared":
                    if storage_failure:
                        raise OSError("disk")
                    h.set_entity("binary_sensor.allowed_0","off")
                await save()
            h.co._save=guarded
            await p.send(**START)
            await p.host.drain()
            self.assertFalse(p.writes)

    async def test_charge_veto_and_loss_of_freshness(self):
        p=await fixture()
        p.h.set("bms_charge_current",0,"A")
        await start(p)
        self.assertFalse(p.writes)
        p=await fixture()
        await start(p)
        await confirm_raise(p)
        p.h.set_entity("sensor.highest_0",3.41,"V",age=31)
        await p.h.tick()
        self.assertEqual(p.writes,[3.5,3.45])

    async def test_operator_matches_target_before_dispatch(self):
        p = await fixture()
        h = p.h
        save = h.co._save

        async def guarded():
            await save()
            if h.co._memory["cvl_journal"].get("phase") == "prepared":
                h.set_entity(JK, 3.5, attributes=h.states[JK].attributes)

        h.co._save = guarded
        await start(p)
        await h.tick()
        self.assertFalse(p.writes)
        self.assertFalse(h.store.saved["cvl_journal"])

    async def test_cancel_while_waiting_never_changes_bms(self):
        p = await fixture()
        p.h.set_entity(MODULE, "unavailable", "A")
        await start(p)
        self.assertTrue(p.h.co.top_balance_request)
        await p.send(command="top_balance", enabled=False)
        p.h.set_entity(MODULE, 3, "A")
        await p.h.tick()
        self.assertFalse(p.writes)
        self.assertFalse(p.h.co._memory["cvl_journal"])

    async def test_automatic_end(self):
        p = await fixture()
        await start(p)
        await confirm_raise(p)
        h = p.h
        for _ in range(14):
            h.advance(10)
            armed = h.co._memory["top_balance"].get("charge_confirmed_at")
            h.set("battery_power", -55 if armed else -1200, "W")
            h.set_entity(MODULE, 1 if armed else 24, "A")
            await h.tick()
            if len(p.writes) > 1:
                break
        self.assertEqual(p.writes, [3.5, 3.45])
        h.advance(5)
        h.set_entity(READ, 55.2, "V")
        await h.tick()
        self.assertFalse(h.store.saved["cvl_journal"])

    async def test_silent_service_does_not_trigger_second_raise(self):
        p = await fixture()
        p.echo = False
        await start(p)
        p.h.advance(31)
        await p.h.tick()
        await p.h.tick()
        self.assertEqual(p.writes, [3.5])
        self.assertFalse(p.h.store.saved["cvl_journal"])


    async def restart(self, h):
        h.co = runtime.DeyeEMSCoordinator(h.hass, h.entry, store=h.store,
            clock=lambda: h.now, statistics_provider=h.statistics)
        await h.co.async_initialize()
        h.co._plan_due = h.now.timestamp() + 10000

    async def test_restart_discards_unstarted_request_after_measurements_return(self):
        p = await fixture()
        h = p.h
        h.set_entity(MODULE, "unavailable", "A")
        await start(p)
        self.assertTrue(h.co.top_balance_request)
        await h.co._save()
        await self.restart(h)
        h.set_entity(MODULE, 6, "A")
        for _ in range(3):
            h.advance(10)
            await h.tick()
            self.assertIsNone(h.co.top_balance_request)
            self.assertFalse(h.co._memory["top_balance"])
        self.assertFalse(p.writes)

    async def test_restart_after_protective_stop_cannot_complete_on_low_current(self):
        p = await fixture()
        h = p.h
        await start(p)
        await confirm_raise(p)
        for _ in range(8):
            h.advance(10)
            h.set("battery_power", -1200, "W")
            h.set_entity(MODULE, 24, "A")
            await h.tick()
            if h.co._memory["top_balance"].get("charge_confirmed_at"):
                break
        self.assertIn("charge_confirmed_at", h.co._memory["top_balance"])
        h.advance(5)
        h.set("bms_charge_current", 0, "A")
        await h.tick()
        self.assertEqual(p.writes, [3.5, 3.45])
        self.assertNotIn("charge_confirmed_at", h.store.saved["top_balance"])
        await self.restart(h)
        h.set_entity(READ, 55.2, "V")
        h.set("soc", 100, "%")
        h.set("battery_power", -55, "W")
        h.set_entity(MODULE, 1, "A")
        for _ in range(4):
            h.advance(10)
            await h.tick()
            self.assertTrue(h.co._memory["top_balance"]["enabled"])
            self.assertFalse(h.co._memory["top_balance_result"].get("completed"))
        self.assertFalse(h.store.saved["cvl_journal"])
        self.assertEqual(p.writes, [3.5, 3.45])

    async def test_older_battery_voltage_never_authorizes_raise(self):
        p = await fixture()
        p.h.set("voltage", 54, "V", age=31)
        await start(p)
        self.assertFalse(p.writes)


class Identity(unittest.TestCase):
    def test_registry_rejects_relabelled_protection(self):
        entry = SimpleNamespace(platform="esphome", device_id="dev", unique_id="uid",
                                disabled_by=None, original_name="Cell Request Charge Voltage")
        helpers = SimpleNamespace(entity_registry=SimpleNamespace(
            async_get=lambda hass: SimpleNamespace(async_get=lambda key: entry)))
        with patch.dict("sys.modules", {"homeassistant.helpers": helpers}):
            co = SimpleNamespace(hass=None)
            self.assertEqual(cvl.identity(co, JK, "cell"), ["dev", "uid"])
            entry.original_name = "Cell OVP"
            with self.assertRaises(cvl.Unsafe):
                cvl.identity(co, JK, "cell")
