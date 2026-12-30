"""Drive the panel's admin WebSocket commands with a simulated inverter."""
import asyncio
from types import SimpleNamespace
import unittest

from test_g11_schedule import harness, confirm
from test_runtime import Harness
from test_websocket import Connection, Hass, load_module

START = dict(command="top_balance", enabled=True, value=100, max_voltage_v=56, end_current_a=2)
MODULE = "sensor.synthetic_current"


class Panel:
    def __init__(self, g11=True):
        self.h = h = harness(hour=22) if g11 else Harness()
        if g11:
            confirm(h)
        for i in range(1, 7):
            key = f"tou_soc_{i}"
            h.set(key, h.co._state(key).state, "%", attributes={"max": 100})
        h.set("soc", 57, "%")
        h.set_entity(MODULE, 3, "A")
        h.co._memory["top_balance_modules"] = {"entities": [MODULE]}
        h.active()
        self.api, _ = load_module()
        self.host = Hass(h.co)
        h.hass.async_create_task = self.host.async_create_task
        h.hass.data = self.host.data

    async def send(self, **fields):
        name = "command" if fields else "status"
        connection = Connection(SimpleNamespace(is_admin=True))
        self.api[name](self.host, connection, {"id": 1, "type": "deye_ems/"+name, **fields})
        await self.host.tasks[-1]
        if connection.errors:
            raise ValueError(connection.errors[0][-1])
        return connection.results[0][1]["data"]


class PendingStart(unittest.IsolatedAsyncioTestCase):
    async def test_start_waits_across_panel_refresh_and_uses_current_slot(self):
        for g11 in (True, False):
            p = Panel(g11)
            h = p.h
            h.set("voltage", "unavailable", "V")
            async with h.co._lock:
                pending = (await asyncio.wait_for(p.send(**START), 1))["top_balance_request"]
                self.assertEqual(pending, (await p.send())["top_balance_request"])
            self.assertIn("voltage", [issue["source"] for issue in pending["issues"]])
            await h.tick()
            self.assertFalse(h.co._memory["top_balance"])
            self.assertFalse(h.calls)
            h.set("voltage", 52, "V")
            await h.tick()
            self.assertNotIn("top_balance_request", await p.send())
            self.assertTrue(h.co._memory["top_balance"]["enabled"])
            if g11:
                self.assertEqual(h.co._memory["top_balance"]["slot"], 6)

    async def test_cancel_stop_and_invalid_parameters(self):
        for stop in (True, False):
            p = Panel()
            h = p.h
            h.set_entity(MODULE, "unavailable", "A")
            for bad in (dict(value=50),dict(value=101),dict(value=99.5),dict(end_current_a=0),
                        dict(max_voltage_v=333),dict(module_current_entities=[])):
                with self.assertRaises(ValueError):
                    await p.send(**{**START, **bad})
                self.assertIsNone(h.co.top_balance_request)
            data = await p.send(**START)
            self.assertIn("modułu 1", str(data["top_balance_request"]["waiting_for"]))
            self.assertFalse(h.calls)
            if stop:
                await p.send(command="mode", mode="shadow")
                h.active()
            else:
                await p.send(command="top_balance", enabled=False)
            h.set_entity(MODULE, 2, "A")
            await h.tick()
            self.assertNotIn("top_balance_request", await p.send())
            self.assertFalse(h.co._memory["top_balance"])

    async def test_ready_command_acknowledged_before_refresh_and_cancellable(self):
        p = Panel()
        async with p.h.co._lock:
            data = await asyncio.wait_for(p.send(**START), 1)
            self.assertEqual(data["top_balance_request"]["waiting_for"], [])
            self.assertFalse(p.h.calls)
            await p.send(command="top_balance", enabled=False)
        await p.host.drain()
        self.assertFalse(p.h.co._memory["top_balance"])

    async def test_revalidate_after_slot_change_and_discard_reached_target(self):
        for reached in (False, True):
            p = Panel()
            h = p.h
            h.set("soc", "unavailable", "%")
            await p.send(**START)
            h.advance(7200)
            h.set("soc", 100 if reached else 57, "%")
            await h.tick()
            self.assertIsNone(h.co.top_balance_request)
            if reached:
                h.set("soc", 57, "%")
                await h.tick()
                self.assertFalse(h.co._memory["top_balance"])
            else:
                self.assertEqual(h.co._memory["top_balance"]["slot"], 1)

    async def test_cancel_during_snapshot_rolls_back_without_top_balance_write(self):
        p = Panel()
        h = p.h
        h.set("voltage", "unavailable", "V")
        await p.send(**START)
        h.set("voltage", 52, "V")
        starting, resume = asyncio.Event(), asyncio.Event()
        save = h.co._save

        async def blocked_save():
            if h.co._memory["top_balance"]:
                starting.set()
                await resume.wait()
            await save()

        h.co._save = blocked_save
        h.co._memory["top_balance_result"] = {"completed": True}
        async def start():
            async with h.co._lock:
                await h.co._try_balance_start()
        task = asyncio.create_task(start())
        await asyncio.wait_for(starting.wait(), 2)
        cancel = asyncio.create_task(h.co.async_set_top_balance(False))
        await asyncio.sleep(0)
        resume.set()
        await asyncio.gather(task, cancel)
        self.assertFalse(h.calls)
        self.assertFalse(h.store.saved["top_balance"])
        self.assertTrue(h.store.saved["top_balance_result"]["completed"])

    async def test_manual_start_waits_for_stale_power_then_starts_without_second_click(self):
        p = Panel()
        h = p.h
        await p.send(command="mode", mode="shadow")
        h.calls.clear()
        h.set("battery_power", 0, "W", age=31)
        await p.send(command="mode", mode="active")
        self.assertIsNotNone(h.co._startup_control_issue)
        pending = (await p.send(**START))["top_balance_request"]
        self.assertIn({"source": "battery_power", "reason": "stale"}, pending["issues"])
        await h.tick()
        self.assertFalse(h.calls)
        h.advance(10)
        await h.tick()
        self.assertIsNone(h.co.top_balance_request)
        self.assertTrue(h.co._memory["top_balance"]["enabled"])

    async def test_lost_ownership_revokes_pending_start(self):
        p = Panel()
        h = p.h
        h.set("battery_power", 0, "W", age=31)
        await p.send(**START)
        owner = "automation.synthetic_control"
        h.co._memory["observed_owners"][owner] = True
        h.set_entity(owner, "on")
        await h.tick()
        self.assertIsNone(h.co.top_balance_request)
        h.set_entity(owner, "off")
        h.advance(10)
        h.active()
        await h.tick()
        self.assertFalse(h.co._memory["top_balance"])
