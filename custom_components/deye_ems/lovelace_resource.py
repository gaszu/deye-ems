"""Provision the EMS view and its module in Home Assistant-managed storage."""

from homeassistant.components.lovelace.const import ConfigNotFound, MODE_STORAGE

import re

from .const import PANEL_MODULE_PATH, PANEL_MODULE_URL

_EMS_RESOURCE = re.compile(rf"{re.escape(PANEL_MODULE_PATH)}(?:\?v=\d+\.\d+\.\d+)?")


async def async_refresh_panel_resource(resources):
    """Register the module needed by the native view and retain existing resource IDs."""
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


async def async_ensure_panel_view(lovelace):
    """Append a hidden view to an existing, editable Overview dashboard."""
    # Newer HA keeps Overview under its explicit path. Older HA uses None.
    dashboard = lovelace.dashboards.get("lovelace") or lovelace.dashboards.get(None)
    if dashboard is None or dashboard.mode != MODE_STORAGE:
        return
    try:
        config = await dashboard.async_load(False)
    except ConfigNotFound:
        # Saving a static config would replace the automatically generated dashboard.
        return
    views = config.get("views")
    if "strategy" in config or not isinstance(views, list) or not views:
        return
    if any(isinstance(view, dict) and view.get("path") == "deye-ems" for view in views):
        return
    # Keep HA's cached config intact until its save API publishes the new dashboard.
    await dashboard.async_save({**config, "views": [*views, {
        "title": "Deye EMS",
        "path": "deye-ems",
        "type": "panel",
        "visible": False,
        "cards": [{"type": "custom:deye-ems-dashboard-card"}],
    }]})
