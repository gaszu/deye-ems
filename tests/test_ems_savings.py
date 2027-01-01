"""Synthetic completed hours. No writes to a physical schedule."""
import json
import sys
import unittest
from datetime import datetime
from unittest.mock import patch
from test_runtime import Harness, TZ, stubs
from test_tariff_runtime import options

with patch.dict(sys.modules, stubs):
    from runtime_offline.ems_savings import (simulate, observe, comparison_period, recorder_rows, _held_state,
        history_soc_sources, history_soc_pair, measured_soc_hours, compare_valid_hours)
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
        r = simulate(rows,meter,END,1,SLOTS,PRICES)
        self.assertEqual(r["replacement_side"],"ems")
        self.assertAlmostEqual(r["replacement_kwh"],1/(.90*.95))
        self.assertAlmostEqual(r["savings"],-r["replacement_cost"])
        slots = [dict(s,mode="charge",soc=95,grid_current_a=200) for s in SLOTS]
        r = simulate(rows,meter,END,1,slots,PRICES)
        self.assertAlmostEqual(r["estimated"],3)
        self.assertAlmostEqual(r["simulated"],58.55)
        for row in rows.values():
            row[4]=4
        self.assertAlmostEqual(simulate(rows,meter,END,1,SLOTS,PRICES)["estimated"],0)

    def test_equalized_reserve_both_directions_and_zero_gap(self):
        rows,meter = fixture()
        for final in (30,50,70):
            rows[str(END-60)][-1] = final
            r = simulate(rows,meter,END,1,SLOTS,PRICES)
            cost = abs(final-50)/100*10/(.90*.95)*.96386
            self.assertAlmostEqual(r["replacement_cost"],cost)
            self.assertAlmostEqual(r["actual_adjusted"],r["actual"]+(cost if final<50 else 0))
            self.assertAlmostEqual(r["model_adjusted"],r["model"]+(cost if final>50 else 0))
            self.assertAlmostEqual(r["savings"],r["model_adjusted"]-r["actual_adjusted"])
            self.assertEqual(r["replacement_side"],"ems" if final<50 else "tou" if final>50 else None)
        rows,meter=fixture()
        # A low-revision TOU drains the battery and consumes no grid energy,
        # but the lower reserve cannot count as free energy.
        for row in rows.values():
            row[-1]=50
        discharge_slots=[dict(slot,soc=20) for slot in SLOTS]
        r=simulate(rows,meter,END,1,discharge_slots,PRICES)
        self.assertAlmostEqual(r["estimated"],0)
        self.assertEqual(r["replacement_side"],"tou")
        self.assertAlmostEqual(r["replacement_kwh"],2/.95/.95/.90)
        self.assertGreater(r["model_adjusted"],r["actual_adjusted"])
        self.assertGreater(r["savings"],0)

    def test_replacement_uses_flat_or_low_rate_of_last_billed_year(self):
        end=int(datetime(2027,6,8,17,tzinfo=TZ).timestamp())
        rows,meter=fixture(end)
        for tariff in ("G11","G12","G12w","G13"):
            for row in rows.values():
                row[1]=tariff;row[-1]=70
            r=simulate(rows,meter,end,1,SLOTS,PRICES)
            zone="flat" if tariff=="G11" else "low"
            self.assertAlmostEqual(r["replacement_rate"],PRICES["2027"][tariff+":"+zone])
        end=int(datetime(2027,1,1,0,tzinfo=TZ).timestamp())
        rows,meter=fixture(end)
        rows[str(end-60)][-1]=70
        self.assertEqual(simulate(rows,meter,end,1,SLOTS,PRICES)["replacement_year"],2026)
        with self.assertRaisesRegex(ValueError,"Brak stawki uzupełnienia"):
            end=int(datetime(2027,6,8,10,tzinfo=TZ).timestamp())
            rows,meter=fixture(end)
            for row in rows.values():
                row[1]="G13";row[-1]=70
            simulate(rows,meter,end,1,SLOTS,{"2027":{"G13:morning":1,"G13:evening":1}})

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
        from test_websocket import load_module, Connection, Hass
        from types import SimpleNamespace, ModuleType
        from datetime import timezone, timedelta
        import asyncio
        module,_ = load_module()
        module["__package__"]="runtime_offline"
        h = Harness(options={**options("tauron_g13_2026"),"connection_phases":1,"inverter_phases":1})
        h.active()
        h.set("pv_power",2500,"W")
        await h.tick()
        co=h.co
        hass=Hass(co)
        hass.states = {"sensor.fixture_import": SimpleNamespace(attributes={
            "unit_of_measurement":"kWh","state_class":"total_increasing"})}
        async def execute(job,*args):
            return job(*args)
        hass.async_add_executor_job=execute
        end=int(datetime.now(timezone.utc).timestamp())//3600*3600
        co.savings_lock=asyncio.Lock()
        recorder=ModuleType("homeassistant.components.recorder")
        stats=ModuleType("homeassistant.components.recorder.statistics")
        history=ModuleType("homeassistant.components.recorder.history")
        recorder.get_instance=lambda _:hass
        calls=[]
        def read(hass,begin,stop,ids,period,units,fields):
            calls.append(period)
            if fields=={"sum"}:
                return {"sensor.fixture_import":[dict(start=end-7200,sum=0),dict(start=end-3600,sum=2)]}
            if fields=={"min"}:
                return {}
            return {entity:[dict(start=t,mean=0 if entity==co._sources["pv_power"] else 2000)
                      for t in range(int(begin.timestamp()),int(stop.timestamp()),300)] for entity in ids}
        def states(hass,begin,stop,**kwargs):
            def point(stamp,value,attrs=None):
                return SimpleNamespace(state=value,attributes=attrs or {},last_updated=datetime.fromtimestamp(stamp,timezone.utc))
            return {"sensor.deye_inverter_battery_bms_soc":[point(end-3600,"50",{"unit_of_measurement":"%"}),point(end,"50",{"unit_of_measurement":"%"})],
                    "select.mode":[point(end-7200,"Sterowanie")],
                    "binary_sensor.telemetry":[point(end-7200,"on")]}
        stats.statistics_during_period=read
        history.get_significant_states=states
        msg=dict(id=1,type="deye_ems/ems_savings",entity="sensor.fixture_import",hours=1,
                 slots=SLOTS,prices={str(y):{f"G13:{k}":1 for k in ("low","morning","evening")} for y in range(2020,2100)})
        conn=Connection(SimpleNamespace(is_admin=True))
        h.calls.clear()
        with patch.dict(sys.modules,{**stubs,recorder.__name__:recorder,stats.__name__:stats,history.__name__:history}), patch("runtime_offline.ems_savings._mode_entities",return_value=("select.mode","binary_sensor.telemetry")):
            for _ in range(2):
                module["ems_savings"](hass,conn,msg)
                await hass.drain()
        self.assertFalse(conn.errors,conn.errors)
        self.assertEqual(len(calls),5)
        self.assertEqual(len(conn.results),2)
        result=conn.results[0][1]
        self.assertEqual(result["resolution_minutes"],5)
        self.assertAlmostEqual(result["actual"],2)
        self.assertEqual(result["soc_history_source"],"sensor.deye_inverter_battery_bms_soc")
        self.assertFalse(result["soc_history_estimated"])
        self.assertIsNotNone(result["savings"])
        self.assertTrue(result["ems_active_verified"])
        self.assertEqual(result["included_hours"],1)
        self.assertFalse(h.calls)

    def test_history_soc_different_live_bms_and_custom_prefix(self):
        from types import SimpleNamespace
        co=SimpleNamespace(_options=dict(entity_prefix="deye_abc_",inverter_phases=3,battery_source_profile="yambms"),
                           _sources=dict(soc="sensor.yambms_1_battery_soc",battery_power="sensor.deye_abc_battery_power"))
        self.assertEqual(history_soc_sources(co),["sensor.deye_abc_battery_bms_soc"])
        co._options["inverter_phases"]=1
        self.assertEqual(history_soc_sources(co),["sensor.deye_abc_battery_bms_soc","sensor.deye_abc_battery"])
        co._sources["soc"]="sensor.deye_abc_battery"
        self.assertEqual(history_soc_sources(co)[0],"sensor.deye_abc_battery")

    def test_history_soc_uses_different_exact_source_or_retained_statistics(self):
        from types import SimpleNamespace
        from datetime import timezone,timedelta
        deye="sensor.deye_inverter_battery_bms_soc"
        alias="sensor.deye_inverter_battery"
        start,end=END-3600,END
        def states(hass,begin,stop,**kw):
            if kw["entity_ids"]==[deye] and int(stop.timestamp())==end+1:
                return {deye:[SimpleNamespace(state="95",attributes={"unit_of_measurement":"%"},last_updated=stop-timedelta(seconds=1))]}
            return {}
        def stats(hass,begin,stop,ids,period,units,fields):
            if ids=={deye} and period=="hour" and int(stop.timestamp())==start:
                return {deye:[dict(start=int(begin.timestamp()),mean=21)]}
            return {}
        a,b,meta=history_soc_pair(None,states,stats,[deye,alias],start,end)
        self.assertEqual((a,b),(21,95))
        self.assertEqual(meta["soc_history_source"],deye)
        self.assertTrue(meta["soc_history_estimated"])
        self.assertEqual(meta["soc_history_start_kind"],"hour")
        self.assertEqual(meta["soc_history_end_kind"],"measurement")
        with self.assertRaisesRegex(ValueError,"Brakuje historii SoC falownika Deye.*01.01.2027"):
            history_soc_pair(None,states,lambda *a,**kw:{},[deye],start,end)

    async def test_no_new_minute_store_or_listener(self):
        from unittest.mock import Mock
        with patch.dict(sys.modules,stubs):
            from runtime_offline import ems_savings as savings
            with patch.object(stubs["homeassistant.helpers.storage"],"Store") as store:
                co=Mock(spec=[])
                await savings.attach_history(None,Mock(entry_id="fixture"),co)
                store.assert_not_called()
                self.assertFalse(hasattr(co,"savings_rows"))
                self.assertFalse(co.savings_lock.locked())

    def test_mode_history_requires_valid_start_and_all_changes(self):
        from types import SimpleNamespace
        from datetime import timezone
        def state(t,value,restored=False):
            return SimpleNamespace(last_updated=datetime.fromtimestamp(t,timezone.utc),state=value,attributes={"restored":restored})
        self.assertTrue(_held_state([state(0,"Sterowanie"),state(75,"Sterowanie")],0,100,"Sterowanie"))
        self.assertFalse(_held_state([],0,100,"Sterowanie"))
        self.assertFalse(_held_state([state(1,"Sterowanie")],0,100,"Sterowanie"))
        self.assertFalse(_held_state([state(0,"Sterowanie"),state(2,"Obserwacja"),state(4,"Sterowanie")],0,100,"Sterowanie"))
        self.assertFalse(_held_state([state(0,"Sterowanie"),state(2,"unavailable")],0,100,"Sterowanie"))
        self.assertFalse(_held_state([state(0,"Sterowanie",True)],0,100,"Sterowanie"))

    def test_exclude_hours_and_reset_segments(self):
        from datetime import timezone
        from types import SimpleNamespace
        start=END-6*3600
        cfg=dict(tariff="G11",basis="local",n=1,phases=1,phase=1,topology="load_only",
                 capacity=10,voltage=.05,charge=4,charge_a=80,grid_charge_a=60,rated=6,
                 discharge=4,floor=20,grid=3,phase_grid=3,phase_rating=6)
        def state(t,value,attrs=None):
            return SimpleNamespace(last_updated=datetime.fromtimestamp(t,timezone.utc),state=value,attributes=attrs or {})
        modes=[state(start,"Sterowanie"),state(start+3600,"Obserwacja"),state(start+7200,"Sterowanie")]
        telemetry=[state(start,"on"),state(start+3*3600+5,"off"),state(start+3*3600+10,"on")]
        hours=list(range(start,END,3600))
        meter={t:2 for t in hours}
        samples={k:{t:v for t in hours} for k,v in (("pv",0),("load",2000))}
        soc={t:(50,50) for t in hours};soc[hours[2]]=(80,80)
        # Last hour lacks data. The remaining hours are three segments.
        del samples["load"][hours[5]]
        result=compare_valid_hours(start,END,cfg,SLOTS,PRICES,samples=meter,
            import_info=dict(import_estimated=False,import_boundary="GRID"),short={},hourly=samples,
            short_limits={},hourly_limits={},mode_states=modes,telemetry_states=telemetry,
            soc_hours=soc,soc_source="sensor.deye_soc")
        self.assertEqual(result["expected_hours"],6)
        self.assertEqual(result["included_hours"],3)
        self.assertEqual(result["segment_count"],3)
        self.assertEqual(result["excluded_reasons"],dict(mode=1,telemetry=1,soc=0,measurements=1))
        self.assertAlmostEqual(result["measured"],6)
        # Second segment begins at 80%, so discharges instead of importing.
        # Its final SoC of 80% requires replacement; the gap is not free energy.
        self.assertGreater(result["replacement_tou_cost"],0)
        self.assertAlmostEqual(result["actual"],4*.97396+2*.97396)
        self.assertNotIn("initial",result)
        no_data=compare_valid_hours(start,END,cfg,SLOTS,PRICES,samples=meter,
            import_info=dict(import_estimated=False),short={},hourly=samples,short_limits={},hourly_limits={},
            mode_states=[],telemetry_states=telemetry,soc_hours=soc,soc_source="sensor.deye_soc")
        self.assertEqual(no_data["included_hours"],0)
        self.assertIsNone(no_data["savings"])
        # A partial short-term hour must not be rescued by an hourly mean.
        partial=compare_valid_hours(start,END,cfg,SLOTS,PRICES,samples=meter,
            import_info=dict(import_estimated=False),short={"pv":{hours[0]:0},"load":{}},hourly=samples,
            short_limits={},hourly_limits={},mode_states=modes,telemetry_states=telemetry,
            soc_hours=soc,soc_source="sensor.deye_soc")
        self.assertEqual(partial["included_hours"],2)

    def test_soc_glitch_and_missing_boundary_excluded(self):
        from datetime import timezone
        from types import SimpleNamespace
        start=END-4*3600
        def state(t,value,restored=False):
            return SimpleNamespace(last_updated=datetime.fromtimestamp(t,timezone.utc),
                state=str(value),attributes={"unit_of_measurement":"%","restored":restored})
        readings=[state(start,71),state(start+1800,70),state(start+1810,0),
                  state(start+3600,70),state(start+7200,71),
                  state(start+9000,72,True),state(start+10800,71),state(END,70)]
        r=measured_soc_hours(readings,start,END,dict(rated=12,charge=9,discharge=12,capacity=34))
        self.assertNotIn(start,r)
        self.assertEqual(r[start+3600],(70,71))
        self.assertNotIn(start+7200,r)
        self.assertEqual(r[start+10800],(71,70))
        held=measured_soc_hours([state(start,40)],start,END,dict(rated=12,charge=9,discharge=12,capacity=34))
        self.assertEqual(len(held),4)
        self.assertEqual(held[END-3600],(40,40))

    def test_calendar_days_and_dst(self):
        now = datetime(2027,11,1,16,30,tzinfo=TZ)
        for day,hours in (("2027-03-28",23),("2027-10-31",25),("2027-11-01",16)):
            a,b=comparison_period(dict(start_date=day,end_date=day),now)
            self.assertEqual(b-a,hours*3600)
        for a,b in (("2027-01-01","2027-02-01"),("2027-11-01","2027-10-31"),("2027-11-02","2027-11-02"),("20270101","2027-01-01")):
            with self.assertRaises(ValueError):
                comparison_period(dict(start_date=a,end_date=b),now)

    def test_recorder_rows_reject_missing_band(self):
        cfg=dict(tariff="G11",basis="local",n=1,phases=1,phase=1,topology="load_only",capacity=10,
                 voltage=.05,charge_a=80,grid_charge_a=60,rated=6,discharge=4,floor=20,grid=3,phase_grid=3,phase_rating=6)
        with self.assertRaises(ValueError):
            recorder_rows({"pv":{0:0},"load":{}},0,300,300,config=cfg,initial=50,final=50)
        rows=recorder_rows({"pv":{0:0},"load":{0:2000}},0,300,300,config=cfg,initial=50,final=50,
                          limits={"bms":{0:20},"voltage":{0:48}})
        self.assertEqual(len(rows),5)
        self.assertAlmostEqual(rows["0"][8],.96)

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
