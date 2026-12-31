"""Register the local EMS integration and its Home Assistant panel.

Installing the integration does not transfer control of the inverter.
"""
import logging
from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.components.lovelace import LOVELACE_DATA, MODE_STORAGE
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED, EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from .appearance import AppearanceManager, DATA_APPEARANCE
from .const import CONFIG_ENTRY_MINOR_VERSION, DOMAIN, PANEL_MODULE_URL, PANEL_TAG, PLATFORMS
from .coordinator import DeyeEMSCoordinator
from .lovelace_resource import async_remove_legacy_panel_view, async_refresh_panel_resource
from .panel_history import async_hide_legacy_history_sensors
from .post_save import cancel_post_save, get_post_save_manager
from .updates import UpdateManager, DATA_UPDATES
from .tariff_renewal import TariffRenewalManager, DATA_TARIFF_RENEWAL
from .websocket import async_register
from .tariff_prices import setup_prices
from .ems_savings import attach_history

PANEL_PATH = "deye-ems"
_LOGGER = logging.getLogger(__name__)


async def async_migrate_entry(hass, entry):
    """Apply the visibility defaults once, before the platforms are loaded."""
    if entry.version != 1:
        return False
    if entry.minor_version < CONFIG_ENTRY_MINOR_VERSION:
        async_hide_legacy_history_sensors(hass, entry)
        hass.config_entries.async_update_entry(entry, minor_version=CONFIG_ENTRY_MINOR_VERSION)
    return True


def _prepare_entry(hass, entry):
    """Retire old settings before listeners or the coordinator see them."""
    # The original installer copied these three IDs into the entry. They are
    # migration matches only. Preserve registered or live HA sources, including
    # temporarily unavailable sensors and any custom entity selected by a user.
    previous = {"pv_today": "sensor.solcast_pv_forecast_prognoza_na_dzisiaj",
                "pv_tomorrow": "sensor.solcast_pv_forecast_prognoza_na_jutro",
                "pv_day3": "sensor.solcast_pv_forecast_prognoza_na_dzien_3"}
    retired = {"pc_energy_total", "pc_energy_today", "pc_energy_yesterday"}
    changes = {}
    activate = getattr(entry, "data", {}).get("activate_after_install") is True
    for field in ("data", "options"):
        original = getattr(entry, field, {})
        clean = dict(original)
        clean.pop("reserve_margin_soc_percent", None)
        sources = original.get("sources", {})
        if isinstance(sources, dict) and sources:
            # Remove exact legacy keys only. Never change extra_loads, even
            # when a manually added receiver uses the very same energy meter.
            mapped = {k: v for k, v in sources.items() if k not in retired}
            for key, old in previous.items():
                if mapped.get(key) == old and er.async_get(hass).async_get(old) is None and hass.states.get(old) is None:
                    # Explicit blank prevents an older value resurfacing from data.
                    mapped[key] = ""
            if mapped != sources:
                clean["sources"] = mapped
        if field == "data" and activate:
            # Consume first-install intent once before initialization. A
            # failed setup or an ordinary upgrade cannot restart a stopped EMS.
            clean.pop("activate_after_install")
        if clean != original:
            changes[field] = clean
    if changes:
        hass.config_entries.async_update_entry(entry, **changes)
    return activate


async def async_setup_entry(hass, entry):
    activate_after_install = _prepare_entry(hass, entry)
    if DATA_UPDATES not in hass.data:
        # Release checks are app-wide and never run in the EMS refresh path.
        hass.data[DATA_UPDATES] = UpdateManager(hass)
    if DATA_TARIFF_RENEWAL not in hass.data:
        hass.data[DATA_TARIFF_RENEWAL] = TariffRenewalManager(hass)
    await hass.data[DATA_TARIFF_RENEWAL].async_load()
    if DATA_APPEARANCE not in hass.data:
        appearance = AppearanceManager(hass)
        await appearance.async_load()
        hass.data[DATA_APPEARANCE] = appearance
    coordinator = DeyeEMSCoordinator(hass, entry)
    await coordinator.async_initialize()
    entry.runtime_data = coordinator
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await coordinator.async_config_entry_first_refresh()
    await hass.config_entries.async_forward_entry_setups(entry, [Platform(p) for p in PLATFORMS])
    entry.async_on_unload(entry.add_update_listener(_async_options_changed))
    if not hass.data.get(DOMAIN + "_static"):
        await hass.http.async_register_static_paths([StaticPathConfig(
            "/deye_ems_static", str(Path(__file__).parent / "frontend"), False)])
        async_register(hass)
        hass.data[DOMAIN + "_static"] = True
    if not hass.data.get(DOMAIN + "_panel"):
        await async_update_panel(hass)
        lovelace = hass.data.get(LOVELACE_DATA)
        if lovelace is not None and lovelace.resource_mode == MODE_STORAGE:
            try:
                await async_refresh_panel_resource(lovelace.resources)
                await async_remove_legacy_panel_view(lovelace)
            except (HomeAssistantError, OSError):
                # A dashboard storage failure must not interrupt the loaded engine.
                _LOGGER.warning("Nie udało się odświeżyć zasobu lub usunąć dawnej automatycznej zakładki Deye EMS.", exc_info=True)
    await _async_enable_update_checks(hass)
    try:
        await attach_history(hass, entry, coordinator)
    except Exception:
        _LOGGER.warning("Lokalna historia porównania TOU jest niedostępna.")
    try:
        await setup_prices(hass)
    except Exception:
        _LOGGER.warning("Katalog cen jest niedostępny. Panel zachowa wbudowane stawki.")
    if activate_after_install:
        manager = get_post_save_manager(hass)
        ticket = manager.begin(entry, previous_runtime=None)
        manager.after_reload(ticket, True)


async def _async_enable_update_checks(hass):
    """Tie the independent checker to HA lifecycle, not the control driver."""
    def start_checks():
        hass.data[DATA_UPDATES].async_start()
        if renewal := hass.data.get(DATA_TARIFF_RENEWAL):
            renewal.async_start()
    if DOMAIN + "_updates_stop" not in hass.data:
        async def stop_updates(_event):
            await _async_disable_update_checks(hass)

        hass.data[DOMAIN + "_updates_stop"] = hass.bus.async_listen_once(
            EVENT_HOMEASSISTANT_STOP, stop_updates)
    if hass.is_running:
        start_checks()
    elif DOMAIN + "_updates_start" not in hass.data:
        async def start_updates(_event):
            hass.data.pop(DOMAIN + "_updates_start", None)
            start_checks()

        hass.data[DOMAIN + "_updates_start"] = hass.bus.async_listen_once(
            EVENT_HOMEASSISTANT_STARTED, start_updates)


async def _async_disable_update_checks(hass):
    prices = hass.data.pop("deye_ems_prices", None)
    if prices is not None:
        prices.cancel()
    for suffix in ("_updates_start", "_updates_stop"):
        cancel = hass.data.pop(DOMAIN + suffix, None)
        if cancel is not None:
            cancel()
    if manager := hass.data.get(DATA_UPDATES):
        await manager.async_stop()
    if renewal := hass.data.get(DATA_TARIFF_RENEWAL):
        await renewal.async_stop()


async def async_update_panel(hass):
    """Refresh navigation only; leave the coordinator and all actuators alone."""
    manager = hass.data[DATA_APPEARANCE]
    if hass.data.get(DOMAIN + "_panel"):
        frontend.async_remove_panel(hass, PANEL_PATH)
        hass.data.pop(DOMAIN + "_panel", None)
    # A CSS-only update can refresh the browser while Core still has its
    # previous panel registration, so the tag is independent of the release.
    await panel_custom.async_register_panel(hass,
        frontend_url_path=PANEL_PATH, webcomponent_name=PANEL_TAG,
        sidebar_title="Deye EMS" if getattr(manager, "sidebar_visible", True) else None,
        sidebar_icon="mdi:solar-power",
        module_url=PANEL_MODULE_URL,
        require_admin=True, config_panel_domain=DOMAIN)
    hass.data[DOMAIN + "_panel"] = True


async def _async_options_changed(hass, entry):
    manager = get_post_save_manager(hass)
    previous = getattr(entry, "runtime_data", None)
    # A superseded pause may have persisted observation on the old runtime.
    # A later save must still fence that runtime until its replacement is ready.
    needs_pause = previous is not None and (getattr(previous, "mode", None) == "active"
        or manager.requires_reload(entry.entry_id, previous) is True)
    ticket = manager.begin(entry)
    if needs_pause:
        try:
            # Persist observation before handing off to the replacement.
            # The existing TOU program and current setting stay in place.
            await previous.async_set_mode("shadow", activation_guard=lambda: manager.is_current(ticket))
        except Exception:
            manager.pause_failed(ticket)
            return
    if not manager.is_current(ticket):
        return
    # Keep the existing route present while this options reload exchanges
    # coordinators. Removing it even briefly makes HA navigate to its default
    # dashboard before the replacement coordinator can register the panel.
    # Count per entry: concurrent or nested saves must not release another
    # reload's navigation lease.
    panel_reloads = None
    if hass.data.get("deye_ems_panel"):
        panel_reloads = hass.data.setdefault(DOMAIN + "_panel_reloads", {})
        panel_reloads[entry.entry_id] = panel_reloads.get(entry.entry_id, 0) + 1
    success = False
    try:
        success = await hass.config_entries.async_reload(entry.entry_id)
    except BaseException:
        manager.after_reload(ticket, False)
        raise
    finally:
        if panel_reloads is not None:
            depth = panel_reloads.get(entry.entry_id, 1) - 1
            if depth > 0:
                panel_reloads[entry.entry_id] = depth
            else:
                panel_reloads.pop(entry.entry_id, None)
            if not panel_reloads:
                hass.data.pop(DOMAIN + "_panel_reloads", None)
            if success is not True:
                _async_remove_unused_panel(hass, check_loaded_entries=True)
    manager.after_reload(ticket, success)


def _async_remove_unused_panel(hass, *, check_loaded_entries=False, ignore_reload_entry=None):
    """Clean navigation only when no runtime or reload still needs its route."""
    pending = hass.data.get(DOMAIN + "_panel_reloads", {})
    if any(depth > 0 for entry_id, depth in pending.items()
           if entry_id != ignore_reload_entry):
        return
    coordinators = hass.data.get(DOMAIN, {})
    if check_loaded_entries:
        # A failed setup may already have inserted a partial runtime into
        # DOMAIN. It must not retain a panel as though setup had succeeded.
        for entry_id in coordinators:
            registered = hass.config_entries.async_get_entry(entry_id)
            state = getattr(registered, "state", None)
            if (registered is not None and not getattr(registered, "disabled_by", None)
                    and getattr(state, "value", state) == "loaded"):
                return
    elif coordinators:
        return
    if hass.data.pop(DOMAIN + "_panel", None):
        frontend.async_remove_panel(hass, PANEL_PATH)


async def async_remove_entry(hass, entry):
    cancel_post_save(hass, entry.entry_id, "configuration_changed")
    _async_remove_unused_panel(hass, ignore_reload_entry=entry.entry_id)


async def async_unload_entry(hass, entry):
    await hass.config_entries.async_unload_platforms_or_raise(entry, [Platform(p) for p in PLATFORMS])
    await entry.runtime_data.async_shutdown()
    store = getattr(entry.runtime_data, "savings_store", None)
    if store is not None:
        try:
            await store.async_save(dict(entry.runtime_data.savings_rows))
        except Exception:
            _LOGGER.warning("Nie udało się utrwalić ostatnich minut symulacji TOU.")
    hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    if not hass.data.get(DOMAIN):
        await _async_disable_update_checks(hass)
        # Static paths and websocket handlers are registered once per HA process.
        _async_remove_unused_panel(hass, ignore_reload_entry=(
            entry.entry_id if getattr(entry, "disabled_by", None) else None))

