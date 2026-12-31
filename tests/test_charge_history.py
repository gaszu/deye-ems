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


async def recorded(frames, *, phases=3, ct=False, edit=None, profile="tauron_g13_2026"):
    begin = datetime(2026, 12, 22, 12, 30, tzinfo=TZ)
    when = begin + timedelta(minutes=15*len(frames))
    config = {**options(profile), "inverter_phases": phases, "connection_phases": 3}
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
                add(key, 900*i+second+delay, watts/1000 if delay else watts, "kW" if delay else "W")
            if ct:
                add("ct_grid_power", 900*i+second, frame[1]+3200, "W")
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
            assert all("_l1_" not in e and "_l2_" not in e and "_l3_" not in e for e in entity_ids)
        return {e: history.get(e, []) for e in entity_ids}

    recorder.get_instance = lambda hass: SimpleNamespace(async_add_executor_job=execute)
    states.get_significant_states = read
    with patch.dict("sys.modules", {recorder.__name__: recorder, states.__name__: states}):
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
        for edit in (lambda d, ids: d.pop(ids["pv_power"]),
                     lambda d, ids: d[ids["load_power"]].clear(),
                     lambda d, ids: d[ids["pv_power"]][2].attributes.update(restored=True),
                     lambda d, ids: d[ids["grid_power"]][2].attributes.update(unit_of_measurement="A"),
                     lambda d, ids: d[ids["battery_power"]].__delitem__(slice(2,7)),
                     lambda d, ids: setattr(d[ids["pv_power"]][2], "last_updated",
                                           d[ids["pv_power"]][2].last_updated + timedelta(seconds=12))):
            _, trace = await recorded([PV], edit=edit)
            self.assertNotIn("charge_before", trace[-1])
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
