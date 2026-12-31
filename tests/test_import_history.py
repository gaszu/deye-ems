"""Both cost views use the same physical import boundary, without HA writes."""
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from test_runtime import stubs

with patch.dict(sys.modules,stubs):
    from runtime_offline.import_history import import_sources, collect_import, power_deltas

GRID="sensor.deye_inverter_internal_ct_power"
CT="sensor.deye_inverter_external_ct_power"
BOUGHT="sensor.deye_inverter_daily_energy_bought"
CT_BOUGHT="sensor.deye_inverter_external_ct_energy_import"
UTILITY="sensor.amiplus_import"


def state(value="10"):
    return SimpleNamespace(state=value,attributes={"unit_of_measurement":"kWh","state_class":"total_increasing"})


def fixture(topology, entities):
    co=SimpleNamespace(options={"topology":topology},_sources={"grid_power":GRID,"ct_grid_power":CT,"work_mode":"select.mode"})
    return co,SimpleNamespace(states=entities)


class ImportHistory(unittest.TestCase):
    def test_load_auto_fallback_and_ct_does_not_use_grid_counter(self):
        for topology,boundary,label,expected in (("load_only",GRID,"GRID",[BOUGHT]),
                ("load_with_external_ct",CT,"CT",[CT_BOUGHT])):
            co,hass=fixture(topology,{BOUGHT:state(),CT_BOUGHT:state()})
            self.assertEqual(import_sources(co,hass), (boundary,expected,label))
        self.assertEqual(import_sources(co,hass,BOUGHT), (CT,[CT_BOUGHT],"CT"))

    def test_explicit_utility_and_mode_mismatch(self):
        co,hass=fixture("load_with_external_ct",{UTILITY:state()})
        self.assertEqual(import_sources(co,hass,UTILITY), (CT,[UTILITY],"CT"))
        hass.states["select.mode"]=SimpleNamespace(state="Zero Export To Load")
        with self.assertRaisesRegex(ValueError,"Tryb falownika"):
            import_sources(co,hass,UTILITY)

    def test_fallback_is_positive_and_does_not_fill_missing(self):
        short=[dict(start=t,mean=2000 if t<1800 else -1000) for t in range(0,3600,300)]
        self.assertEqual(power_deltas(short,[],0,7200),{0:1})
        self.assertEqual(power_deltas(short[:-1],[dict(start=0,mean=500)],0,7200),{0:.5})
        self.assertEqual(power_deltas([], [dict(start=0,mean=-20)],0,3600),{0:0})

    def test_stalled_selected_counter_falls_back_to_real_boundary(self):
        co,hass=fixture("load_with_external_ct",{UTILITY:state()})
        def read(hass,begin,stop,ids,period,units,fields):
            if fields=={"sum"}:
                return {UTILITY:[dict(start=t,sum=10) for t in range(-3600,21600,3600)]}
            # CT imports 2 kW, inverter GRID would read 0.
            return {CT:[dict(start=t,mean=2000) for t in range(0,21600,300 if period=="5minute" else 3600)]}
        delta,info=collect_import(hass,read,0,21600,*import_sources(co,hass,UTILITY))
        self.assertEqual(sum(delta.values()),12)
        self.assertEqual(info,dict(import_source=CT,import_boundary="CT",import_estimated=True))

    def test_exact_counter_beats_estimate_and_zero_is_valid(self):
        co,hass=fixture("load_only",{BOUGHT:state()})
        def read(hass,begin,stop,ids,period,units,fields):
            self.assertEqual(fields,{"sum"})
            return {BOUGHT:[dict(start=-3600,sum=10),dict(start=0,sum=10)]}
        delta,info=collect_import(hass,read,0,3600,*import_sources(co,hass))
        self.assertEqual(delta,{0:0})
        self.assertFalse(info["import_estimated"])
