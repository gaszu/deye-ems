"""Panel-only preference storage with no HA instance or energy engine."""
import ast
import asyncio
from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1] / "custom_components/deye_ems"


class HomeAssistantError(Exception):
    pass


class MemoryStore:
    def __init__(self, saved=None):
        self.saved = deepcopy(saved)
        self.writes = []
        self.fail = False
        self.started = None
        self.release = None

    async def async_load(self):
        return deepcopy(self.saved)

    async def async_save(self, value):
        self.writes.append(deepcopy(value))
        if self.started is not None:
            self.started.set()
            await self.release.wait()
        if self.fail:
            raise OSError("synthetic private storage detail")
        self.saved = deepcopy(value)


def load_appearance(store_factory=None):
    values = {"asyncio": asyncio, "HomeAssistantError": HomeAssistantError,
              "Store": store_factory or Mock()}
    tree = ast.parse((ROOT / "appearance.py").read_text(encoding="utf-8"))
    tree.body = [node for node in tree.body
                 if not isinstance(node, (ast.Import, ast.ImportFrom))]
    exec(compile(tree, "appearance.py", "exec"), values)
    return values


class SidebarStorageTests(unittest.IsolatedAsyncioTestCase):
    async def test_unreadable_store_leaves_default_sidebar_visibility(self):
        store = Mock()
        async def fail():
            raise OSError("synthetic read failure")
        store.async_load = fail
        factory = Mock(return_value=store)
        module = load_appearance(store_factory=factory)
        hass = object()
        manager = module["AppearanceManager"](hass)
        factory.assert_called_once_with(hass, 1, "deye_ems_appearance")
        await manager.async_load()
        self.assertTrue(manager.sidebar_visible)
