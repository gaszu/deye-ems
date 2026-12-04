"""Test Lovelace resources and view provisioning offline."""

import re
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from test_installable import C, load

PANEL_MODULE_URL = C["PANEL_MODULE_URL"]
class ConfigNotFound(Exception):
    pass


functions = load("lovelace_resource.py", {**C, "re": re, "ConfigNotFound": ConfigNotFound})
async_refresh_panel_resource = functions["async_refresh_panel_resource"]
async_remove_legacy_panel_view = functions["async_remove_legacy_panel_view"]


class ResourceCollection:
    def __init__(self, rows):
        self.rows = rows
        self.loaded = False
        self.updates = []

    async def async_get_info(self):
        self.loaded = True

    def async_items(self):
        assert self.loaded
        return self.rows

    async def async_create_item(self, data):
        self.rows.append({"id": "new", "url": data["url"], "type": data["res_type"]})

    async def async_update_item(self, item_id, changes):
        row = next(row for row in self.rows if row["id"] == item_id)
        row.update(changes)
        self.updates.append(item_id)


class LovelaceResourceTest(unittest.IsolatedAsyncioTestCase):
    async def test_updates_only_existing_local_ems_modules_in_place(self):
        path = PANEL_MODULE_URL.split("?")[0]
        rows = [{"id": str(i), "type": kind, "url": url} for i, (kind, url) in enumerate((
            ("module", path + "?v=2.7.2"), ("module", path),
            ("module", PANEL_MODULE_URL), ("module", "https://example.com" + path),
            ("module", path + "?other=1"), ("css", path),
        ))]
        resources = ResourceCollection(rows)
        await async_refresh_panel_resource(resources)
        await async_refresh_panel_resource(resources)
        self.assertEqual(resources.updates, ["0", "1"])
        self.assertEqual([row["url"] for row in rows[:3]], [PANEL_MODULE_URL] * 3)

    async def test_adds_missing_module_once(self):
        resources = ResourceCollection([])
        await async_refresh_panel_resource(resources)
        await async_refresh_panel_resource(resources)
        self.assertEqual(resources.rows, [{"id": "new", "type": "module", "url": PANEL_MODULE_URL}])

    async def test_removes_only_unedited_legacy_view_once(self):
        legacy = {"title": "Deye EMS", "path": "deye-ems", "type": "panel", "visible": False,
                  "cards": [{"type": "custom:deye-ems-dashboard-card"}]}
        edited = {**legacy, "visible": True}
        current = {"title": "Dom", "views": [{"path": "dom"}, legacy, edited]}
        dashboard = SimpleNamespace(mode="storage", async_load=AsyncMock(return_value=current),
                                    async_save=AsyncMock())
        lovelace = SimpleNamespace(dashboards={"lovelace": dashboard})
        await async_remove_legacy_panel_view(lovelace)
        saved = dashboard.async_save.await_args.args[0]
        self.assertEqual(saved, {"title": "Dom", "views": [{"path": "dom"}, edited]})
        self.assertEqual(current["views"][1], legacy)
        dashboard.async_load.return_value = saved
        await async_remove_legacy_panel_view(lovelace)
        dashboard.async_save.assert_awaited_once()

    async def test_leaves_generated_yaml_and_conflicting_views_alone(self):
        for mode, config in (
            ("storage", ConfigNotFound()),
            ("storage", {"strategy": {}, "views": [{"path": "dom"}]}),
            ("storage", {"views": [{"path": "deye-ems", "cards": [{"type": "entities"}]}]}),
            ("yaml", {"views": [{"path": "dom"}]}),
        ):
            with self.subTest(mode=mode, config=config):
                dashboard = SimpleNamespace(mode=mode, async_save=AsyncMock(), async_load=AsyncMock())
                if isinstance(config, Exception):
                    dashboard.async_load.side_effect = config
                else:
                    dashboard.async_load.return_value = config
                await async_remove_legacy_panel_view(SimpleNamespace(dashboards={None: dashboard}))
                dashboard.async_save.assert_not_awaited()
