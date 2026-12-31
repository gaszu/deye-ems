"""Synthetic completed hours. No writes to a physical schedule."""
import json
import sys
import unittest
from datetime import datetime
from unittest.mock import patch
from test_runtime import Harness, TZ, stubs
from test_tariff_runtime import options

with patch.dict(sys.modules, stubs):
    from runtime_offline.ems_savings import simulate, observe
    from runtime_offline.tariff_prices import bundled, validate

END = int(datetime(2027,1,1,1,tzinfo=TZ).timestamp())
PRICES = {y:{k:float(v) for k,v in d["rates"].items()} for y,d in validate(bundled()).items()}
SLOTS = [dict(time=f"{h:02}:00",mode="discharge",soc=50) for h in range(0,24,4)]


def fixture(end=END, hours=1):
    row = ["config","G11","local",50,0,2,10,.05,4,3,1,6,4,20,2,50]
    rows = {str(t):row[:] for t in range(end-hours*3600,end,60)}
    meter = {end-(hours+1-k)*3600:2*k for k in range(hours+1)}
    return rows,meter


class Savings(unittest.IsolatedAsyncioTestCase):
    def test_zero_profit_loss_and_year(self):
        rows,meter = fixture()
        for kwh in (2,1,3):
            meter[END-3600] = kwh
            r = simulate(rows,meter,END,1,SLOTS,PRICES)
            self.assertAlmostEqual(r["savings"],(2-kwh)*.96386)
        r = simulate(*fixture(hours=6),END,6,SLOTS,PRICES)
        self.assertAlmostEqual(r["actual"],10*.97396+2*.96386)

    def test_restart_gap_installation_and_missing_price(self):
        rows,meter = fixture()
        rows = json.loads(json.dumps(rows))
        self.assertAlmostEqual(simulate(rows,meter,END,1,SLOTS,PRICES)["savings"],0)
        for data,counts,slots,prices in ((rows,{},SLOTS,PRICES),(rows,meter,[],PRICES),
                (rows,meter,SLOTS,{}),(dict(list(rows.items())[1:]),meter,SLOTS,PRICES)):
            with self.assertRaises(ValueError):
                simulate(data,counts,END,1,slots,prices)
        rows[str(END-60)][0]="different"
        with self.assertRaises(ValueError):
            simulate(rows,meter,END,1,SLOTS,PRICES)

    def test_storage_and_limits(self):
        rows,meter = fixture()
        rows[str(END-60)][-1] = 40
        self.assertIsNone(simulate(rows,meter,END,1,SLOTS,PRICES)["savings"])
        slots = [dict(s,mode="charge",soc=95,grid_current_a=200) for s in SLOTS]
        r = simulate(rows,meter,END,1,slots,PRICES)
        self.assertAlmostEqual(r["estimated"],3)
        self.assertAlmostEqual(r["simulated"],58.55)
        for row in rows.values():
            row[4]=4
        self.assertAlmostEqual(simulate(rows,meter,END,1,SLOTS,PRICES)["estimated"],0)

    async def test_runtime_evidence(self):
        for n in (1,3):
            h = Harness(options={**options("tauron_g13_2026"),"connection_phases":n,"inverter_phases":n})
            h.active()
            h.set("pv_power",2500,"W")
            await h.tick()
            h.calls.clear()
            row = observe(h.co)
            self.assertEqual(row[4:6],[2.5,1.8])
            h.co.data["inputs"]["telemetry_valid"] = False
            self.assertIsNone(observe(h.co))
            self.assertFalse(h.calls)

    async def test_websocket_entry_and_recorder_cache(self):
        from test_websocket import load_module, Connection, Hass, coordinator
        from types import SimpleNamespace, ModuleType
        from datetime import timezone
        import asyncio
        module,_ = load_module()
        module["__package__"]="runtime_offline"
        co = coordinator()
        hass = Hass(co)
        hass.states = {"sensor.fixture_import": SimpleNamespace(attributes={
            "unit_of_measurement":"kWh","state_class":"total_increasing"})}
        async def execute(job,*args):
            return job(*args)
        hass.async_add_executor_job=execute
        end=int(datetime.now(timezone.utc).timestamp())//3600*3600
        co.savings_lock=asyncio.Lock()
        co.savings_rows,meter=fixture(end)
        recorder=ModuleType("homeassistant.components.recorder")
        stats=ModuleType("homeassistant.components.recorder.statistics")
        recorder.get_instance=lambda _:hass
        calls=[]
        def read(*args):
            calls.append(args)
            return {"sensor.fixture_import":[dict(start=t,sum=v) for t,v in meter.items()]}
        stats.statistics_during_period=read
        msg=dict(id=1,type="deye_ems/ems_savings",entity="sensor.fixture_import",hours=1,
                 slots=SLOTS,prices={str(y):{"G11:flat":1} for y in range(2020,2100)})
        conn=Connection(SimpleNamespace(is_admin=True))
        with patch.dict(sys.modules,{**stubs,recorder.__name__:recorder,stats.__name__:stats}):
            for _ in range(2):
                module["ems_savings"](hass,conn,msg)
                await hass.drain()
        self.assertFalse(conn.errors,conn.errors)
        self.assertEqual(len(calls),1)
        self.assertEqual(len(conn.results),2)
        self.assertAlmostEqual(conn.results[0][1]["savings"],0)
        co.async_set_option.assert_not_awaited()
        co.async_set_mode.assert_not_awaited()

    async def test_actual_listener_persists_only_complete_minutes(self):
        from types import SimpleNamespace
        from unittest.mock import Mock, AsyncMock
        from datetime import timezone
        import asyncio
        with patch.dict(sys.modules,stubs):
            from runtime_offline import ems_savings as savings
            h = Harness(options=options("tauron_g13_2026"))
            h.active()
            h.set("pv_power",2500,"W")
            await h.tick()
            co = h.co
            co.last_update_success=True
            co.async_add_listener=Mock()
            store=SimpleNamespace(async_load=AsyncMock(return_value={}),async_delay_save=Mock())
            with patch.object(stubs["homeassistant.helpers.storage"],"Store",return_value=store), patch.object(savings,"datetime",wraps=datetime) as clock:
                def at(t):
                    now=datetime.fromtimestamp(t,timezone.utc)
                    clock.now.return_value=now
                    co.data["updated_at"]=now.isoformat()
                at(END-60)
                await savings.attach_history(None,Mock(entry_id="fixture"),co)
                callback=co.async_add_listener.call_args.args[0]
                for t in range(END-50,END+61,10):
                    at(t)
                    co.last_update_success=t!=END+30
                    callback()
                saved=store.async_delay_save.call_args.args[0]()
                self.assertEqual(list(saved),[str(END-60)])
                store.async_load.return_value=json.loads(json.dumps(saved))
                await savings.attach_history(None,Mock(entry_id="fixture"),co)
                self.assertEqual(co.savings_rows,saved)

    def test_real_zone_boundary_and_repeated_hour(self):
        # Tuesday 12–13 in the morning zone and 13–18 in the summer low zone.
        end = int(datetime(2027,6,8,18,tzinfo=TZ).timestamp())
        rows,meter = fixture(end,6)
        for row in rows.values():
            row[1]="G13"
        result = simulate(rows,meter,end,6,SLOTS,PRICES)
        self.assertAlmostEqual(result["actual"],2*.89261+10*.62758)
        self.assertAlmostEqual(result["model"],result["actual"])
        end = int(datetime(2027,10,31,5,tzinfo=TZ).timestamp())
        rows,meter = fixture(end,6)
        for row in rows.values():
            row[1]="G13"
        result = simulate(rows,meter,end,6,SLOTS,PRICES)
        self.assertEqual(result["minutes"],360)
        self.assertAlmostEqual(result["actual"],12*.62758)
