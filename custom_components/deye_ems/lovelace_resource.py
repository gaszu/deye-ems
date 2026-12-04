"""Maintain the optional EMS card and remove its old auto-created view in Home Assistant-managed storage."""

from homeassistant.components.lovelace.const import ConfigNotFound, MODE_STORAGE

import re

from .const import PANEL_MODULE_PATH, PANEL_MODULE_URL

_EMS_RESOURCE = re.compile(rf"{re.escape(PANEL_MODULE_PATH)}(?:\?v=\d+\.\d+\.\d+)?")


async def async_refresh_panel_resource(resources):
    """Register the module needed by manually embedded EMS cards and retain existing resource IDs."""
    # HA loads the storage collection lazily. Use its public collection methods
    # so the resource list and persisted data see the same change.
    await resources.async_get_info()
    resources_found = False
    for resource in resources.async_items():
        url = resource["url"]
        if resource["type"] != "module" or not _EMS_RESOURCE.fullmatch(url):
            continue
        resources_found = True
        if url != PANEL_MODULE_URL:
            await resources.async_update_item(resource["id"], {"url": PANEL_MODULE_URL})
    if not resources_found:
        await resources.async_create_item({"url": PANEL_MODULE_URL, "res_type": "module"})


async def async_remove_legacy_panel_view(lovelace):
    """Remove only the unedited view that old versions inserted into Overview."""
    dashboard = lovelace.dashboards.get("lovelace") or lovelace.dashboards.get(None)
    if dashboard is None or dashboard.mode != MODE_STORAGE:
        return
    try:
        config = await dashboard.async_load(False)
    except ConfigNotFound:
        return
    views = config.get("views")
    if "strategy" in config or not isinstance(views, list):
        return
    legacy_view = {
        "title": "Deye EMS",
        "path": "deye-ems",
        "type": "panel",
        "visible": False,
        "cards": [{"type": "custom:deye-ems-dashboard-card"}],
    }
    # The old installer had no ownership marker. Exact shape is the only
    # fingerprint available. Keep edited views and never empty the dashboard.
    if sum(view == legacy_view for view in views) != 1 or len(views) < 2:
        return
    await dashboard.async_save({**config, "views": [view for view in views if view != legacy_view]})
