"""Synthetic Recorder data through the coordinator used by the tariff panel."""
from datetime import datetime, timedelta
from types import ModuleType, SimpleNamespace
from unittest.mock import patch
import unittest

from test_runtime import Harness, TZ
from test_tariff_runtime import options
from test_g11_schedule import harness as g11

# Battery, inverter GRID port, LOAD, inverter PV, all in W.
PV = (-3000, 15, 1500, 4660)
GRID = (-2900, 4600, 1500, 0)
MIXED = (-6000, 6000, 1600, 1900)
UNCERTAIN = (-1800, 1900, 1900, 2000)


async def recorded(frames, *, phases=3, ct=False, phase="L1", edit=None, statistics=None, profile="tauron_g13_2026"):
    begin = datetime(2026, 12, 22, 12, 30, tzinfo=TZ)
    when = begin + timedelta(minutes=15*len(frames))
    config = {**options(profile), "inverter_phases": phases, "inverter_phase":phase, "connection_phases": 3}
    if ct:
        config["topology"] = "load_with_external_ct"
    h = Harness(when=when, options=config)
    ids = h.co._sources
    history = {}

    def add(key, seconds, value, unit):
        row = SimpleNamespace(state=str(value), last_updated=begin+timedelta(seconds=seconds),
                              attributes={"unit_of_measurement": unit})
        history.setdefault(ids[key], []).append(row)

    for i, frame in enumerate(frames):
        add("soc", 900*i, 40+i*2, "%")
        for second in range(0, 900, 30):
            for key, watts in zip(("battery_power", "grid_power", "load_power", "pv_power"), frame):
                delay = 2 if key == "pv_power" else 0
                if ct and key=="load_power":
                    watts += 800
                add(key, 900*i+second+delay, watts/1000 if delay else watts, "kW" if delay else "W")
            if ct:
                add("ct_grid_power", 900*i+second, frame[1]+(3200 if phases==1 else 800), "W")
                if phases == 1:
                    add(f"ct_grid_{phase.lower()}_power", 900*i+second, frame[1]+800, "W")
    add("soc", 900*len(frames)-1, 40+2*len(frames), "%")
    if edit:
        edit(history, ids)
    recorder = ModuleType("homeassistant.components.recorder")
    states = ModuleType("homeassistant.components.recorder.history")

    async def execute(job):
        return job()

    def read(hass, start, end, *, entity_ids, **kwargs):
        if ids["battery_power"] in entity_ids:
            assert not kwargs["include_start_time_state"]
            if phases == 1 and ct:
                assert ids[f"ct_grid_{phase.lower()}_power"] in entity_ids
                assert ids["ct_grid_power"] not in entity_ids
            else:
                assert all("_l1_" not in e and "_l2_" not in e and "_l3_" not in e for e in entity_ids)
        if ids["grid_current_number"] in entity_ids:
            assert kwargs["include_start_time_state"]
            assert len(entity_ids) == 1
        return {e: history.get(e, []) for e in entity_ids}

    recorder.get_instance = lambda hass: SimpleNamespace(async_add_executor_job=execute)
    states.get_significant_states = read
    modules = {recorder.__name__: recorder, states.__name__: states}
    if statistics:
        stats = ModuleType("homeassistant.components.recorder.statistics")
        stats.statistics_during_period = lambda *args: statistics(ids,begin,*args)
        modules[stats.__name__] = stats
    with patch.dict("sys.modules", modules):
        await h.co._refresh_soc_history(when)
    assert not h.calls
    return h, h.co._soc_history["trace"][-len(frames)-1:]


class ChargeHistory(unittest.IsolatedAsyncioTestCase):
    async def test_both_zones_and_topologies(self):
        for phases in (1, 3):
            for ct in (True, False):
                h, trace = await recorded([GRID, MIXED, MIXED, GRID, PV], phases=phases, ct=ct)
                expected = ["grid_forbidden", "mixed_forbidden", "mixed_allowed", "grid_allowed", "pv"]
                self.assertEqual([r.get("charge_before") for r in trace[1:]], expected)
                h.set("battery_power", 4000, "W")
                h.set("grid_power", 0, "W")
                data = await h.tick()
                self.assertEqual(data["plan"]["soc_trace"][-5:], trace[1:])

    async def test_pv_during_protection_then_mixed(self):
        _, trace = await recorded([PV, PV, MIXED, (-7400, 8800, 1550, 520)])
        self.assertEqual([r.get("charge_before") for r in trace[1:]],
                         ["pv", "pv", "mixed_allowed", "mixed_allowed"])

    async def test_ambiguity_missing_skew_and_impossible_reports(self):
        for index, edit in enumerate((lambda d, ids: d.pop(ids["pv_power"]),
                     lambda d, ids: d[ids["load_power"]].clear(),
                     lambda d, ids: d[ids["pv_power"]][2].attributes.update(restored=True),
                     lambda d, ids: d[ids["grid_power"]][2].attributes.update(unit_of_measurement="A"),
                     lambda d, ids: d[ids["battery_power"]].__delitem__(slice(2,7)),
                     lambda d, ids: setattr(d[ids["pv_power"]][2], "last_updated",
                                           d[ids["pv_power"]][2].last_updated + timedelta(seconds=12)))):
            _, trace = await recorded([PV], edit=edit)
            expected = "pv" if index in (2, 3, 5) else None
            self.assertEqual(trace[-1].get("charge_before"), expected)
        _, trace = await recorded([UNCERTAIN, (-5000, 100, 500, 100), (350, 300, 650, 0)])
        self.assertFalse(any(r.get("charge_before") for r in trace))

    async def test_utility_ct_cannot_substitute_for_the_grid_port(self):
        def external_generation(history, ids):
            for state in history[ids["ct_grid_power"]]:
                state.state = "0"

        _, trace = await recorded([GRID], ct=True, edit=external_generation)
        self.assertNotIn("charge_before", trace[-1])
        _, trace = await recorded([PV], ct=True)
        self.assertEqual(trace[-1]["charge_before"], "pv")

    async def test_g11_non_quarter_hour_boundary(self):
        h = g11()
        h.co._options["g11_schedule"][1]["time"] = "06:07"
        zones = h.co._history_zones(h.now.replace(hour=6, minute=0), h.now.replace(hour=7, minute=0))
        self.assertEqual([row[2] for row in zones], [True, False])
        self.assertEqual(datetime.fromtimestamp(zones[0][1], TZ).minute, 7)
        self.assertEqual(zones[0][1], zones[1][0])

    async def test_irregular_reports_weighted_by_duration_and_energy(self):
        def noisy(history, ids):
            for key in ("battery_power", "grid_power", "pv_power", "load_power"):
                rows = history[ids[key]]
                first = rows[0]
                rows.clear()
                for n in range(180):
                    row = SimpleNamespace(**vars(first))
                    row.last_updated += timedelta(seconds=n*5)
                    if key == "battery_power" and n % 5 == 0 and n < 170:
                        row.state = "-160"
                    if key != "grid_power" or n % 13:
                        rows.append(row)
        _, trace = await recorded([PV], edit=noisy)
        self.assertEqual(trace[-1]["charge_before"], "pv")

    async def test_statistical_recovery_uses_aligned_watts(self):
        frames = [(-2400,12,1900,4100),GRID,(-8300,8100,2200,2700),
                  (-8700,10300,1700,520),PV]
        def stats(ids, begin, hass, start, end, entities, period, units, types):
            self.assertEqual((period, units, types), ("5minute", {"power":"W"}, {"mean","min","max"}))
            result = {}
            for j,key in enumerate(("battery_power","grid_power","load_power","pv_power")):
                self.assertIn(ids[key],entities)
                values = result[ids[key]] = []
                for i in range(12):
                    t = begin.timestamp()+i*300
                    v = frames[i//3][j]
                    values.append(dict(start=t,end=t+300,mean=v,min=v-1 if v else 0,max=v+1))
            return {"statistics":result}
        def missing(history,ids):
            history.pop(ids["grid_power"])
        h,trace = await recorded(frames,edit=missing,statistics=stats)
        self.assertEqual([r.get("charge_before") for r in trace[1:]],
                         ["pv","grid_forbidden","mixed_allowed","mixed_allowed",None])
        self.assertNotIn(None,h.co._charge_trace_cache["rows"].values())
        def invalid(*args):
            values = stats(*args)["statistics"]
            next(iter(values.values()))[0]["end"] += 5
            next(iter(values.values()))[3]["mean"] = None
            return values
        _,trace = await recorded(frames,edit=missing,statistics=invalid)
        self.assertEqual([r.get("charge_before") for r in trace[1:3]],[None,None])

    async def test_one_phase_uses_only_matching_ct(self):
        for phase in ("L1","L2","L3"):
            _,trace = await recorded([PV,MIXED,GRID],phases=1,ct=True,phase=phase)
            self.assertEqual([r["charge_before"] for r in trace[1:]],["pv","mixed_forbidden","grid_allowed"])

    async def test_historical_zero_setting_blocks_false_grid_source_in_all_topologies(self):
        def event(history, ids):
            # Zero was recorded before the visible interval, not sampled anew.
            start = history[ids["battery_power"]][0].last_updated
            history[ids["grid_current_number"]] = [SimpleNamespace(
                state="0", last_updated=start-timedelta(hours=2),
                attributes={"unit_of_measurement": "A"})]
            for i, key in enumerate(("battery_power", "grid_power", "load_power", "pv_power")):
                history[ids[key]][12].state = str((MIXED[i] / 1000) if key == "pv_power" else MIXED[i])
        for phases in (1, 3):
            for ct in (False, True):
                h, trace = await recorded([PV, PV, PV], phases=phases, ct=ct, edit=event)
                self.assertEqual([r.get("charge_before") for r in trace[1:]], ["pv", "pv", "pv"])
                self.assertFalse(h.calls)

        _, trace = await recorded([GRID], edit=event)
        self.assertNotIn("charge_before", trace[-1])

    async def test_historical_setpoint_is_not_live_and_unknown_is_not_zero(self):
        def edit(history, ids):
            start = history[ids["battery_power"]][0].last_updated
            history[ids["grid_current_number"]] = [
                SimpleNamespace(state="0", last_updated=start-timedelta(seconds=1), attributes={"unit_of_measurement": "A"}),
                SimpleNamespace(state="80", last_updated=start+timedelta(minutes=15), attributes={"unit_of_measurement": "A"}),
            ]
        _, trace = await recorded([PV, GRID], edit=edit)
        self.assertEqual([r.get("charge_before") for r in trace[1:]], ["pv", "grid_forbidden"])
        def invalid(history, ids):
            edit(history, ids)
            history[ids["grid_current_number"]][0].attributes["restored"] = True
        _, trace = await recorded([GRID], edit=invalid)
        self.assertEqual(trace[-1].get("charge_before"), "grid_forbidden")

    async def test_one_transient_grid_frame_cannot_label_entire_interval(self):
        def spike(history, ids):
            for i, key in enumerate(("battery_power", "grid_power", "load_power", "pv_power")):
                history[ids[key]][12].state = str(MIXED[i]/1000 if key == "pv_power" else MIXED[i])
        _, trace = await recorded([PV], edit=spike)
        self.assertNotIn("charge_before", trace[-1])

    async def test_zero_setting_survives_statistics_fallback(self):
        def missing(history, ids):
            start = history[ids["battery_power"]][0].last_updated
            history[ids["grid_current_number"]] = [SimpleNamespace(
                state="0", last_updated=start-timedelta(hours=1),
                attributes={"unit_of_measurement": "A"})]
            history.pop(ids["grid_power"])
            history.pop(ids["pv_power"])  # Require the completed five-minute statistics.
        def statistics(ids, begin, *args):
            result = {}
            for j, key in enumerate(("battery_power", "grid_power", "load_power", "pv_power")):
                result[ids[key]] = [dict(start=begin.timestamp()+i*300, end=begin.timestamp()+(i+1)*300,
                                        min=PV[j], mean=PV[j], max=PV[j]) for i in range(3)]
            result[ids["grid_power"]] = []  # inaccessible port history is not PV evidence
            return result
        _, trace = await recorded([PV, PV], edit=missing, statistics=statistics)
        self.assertEqual(trace[1].get("charge_before"), "pv")
        def contradictory(ids, begin, *args):
            result = statistics(ids, begin, *args)
            for row in result[ids["pv_power"]]:
                row.update(min=0, mean=0, max=0)
            return result
        # Neither the raw history nor these contradictory averages prove PV.
        _, trace = await recorded([PV, PV], edit=missing, statistics=contradictory)
        self.assertNotIn("charge_before", trace[1])
