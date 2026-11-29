"""Durable panel-only preferences, separate from energy configuration/state."""
from __future__ import annotations

import asyncio

from homeassistant.components import frontend
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store

STORAGE_KEY = "deye_ems_appearance"
DATA_APPEARANCE = STORAGE_KEY
PANEL_STYLES = ("classic", "technical")


class AppearanceManager:
    """Serialize preference writes and publish only successfully saved values."""

    def __init__(self, hass, *, store=None):
        self._hass = hass
        self._store = store if store is not None else Store(hass, 1, STORAGE_KEY)
        self._lock = asyncio.Lock()
        self._theme = ""
        self._panel_style = None
        self._sidebar_visible = True

    @property
    def sidebar_visible(self):
        return self._sidebar_visible

    def _preferences(self, *, theme=None, sidebar_visible=None, panel_style=None):
        visible = self._sidebar_visible if sidebar_visible is None else sidebar_visible
        result = {"theme": self._theme if theme is None else theme}
        style = self._panel_style if panel_style is None else panel_style
        if style is not None:
            result["panel_style"] = style
        if not visible:
            result["sidebar_visible"] = False
        return result

    @property
    def appearance(self):
        return {"theme": self._theme, **({"panel_style": self._panel_style} if self._panel_style else {})}

    async def async_load(self):
        async with self._lock:
            try:
                saved = await self._store.async_load()
            except Exception:
                # A cosmetic preference must not prevent the energy engine
                # from starting. Do not overwrite an unreadable stored value.
                return
            if isinstance(saved, dict):
                if isinstance(saved.get("sidebar_visible"), bool):
                    self._sidebar_visible = saved["sidebar_visible"]
                if saved.get("panel_style") in PANEL_STYLES:
                    self._panel_style = saved["panel_style"]
                theme = saved.get("theme")
                # Keep a previously selected name across a temporarily absent
                # theme during startup/reload. The panel inherits HA if missing.
                if isinstance(theme, str) and len(theme) <= 256:
                    self._theme = theme

    async def async_set_panel_style(self, style):
        # Keep cosmetic changes outside the options flow, which can trigger activation.
        async with self._lock:
            if style not in PANEL_STYLES:
                raise ValueError("Wybierz poprawny styl panelu.")
            try:
                await self._store.async_save(self._preferences(panel_style=style))
            except Exception as error:
                raise HomeAssistantError("Nie udało się zapisać stylu panelu.") from error
            self._panel_style = style

    async def async_set_theme(self, theme):
        async with self._lock:
            if not isinstance(theme, str) or len(theme) > 256:
                raise ValueError("Wybierz poprawny motyw panelu.")
            if theme and theme not in frontend.async_get_theme_names(self._hass):
                raise ValueError("Wybrany motyw nie jest dostępny w Home Assistant.")
            try:
                await self._store.async_save(self._preferences(theme=theme))
            except Exception as error:
                raise HomeAssistantError("Nie udało się zapisać wyglądu panelu.") from error
            self._theme = theme

    async def async_set_sidebar_visible(self, visible):
        async with self._lock:
            if not isinstance(visible, bool):
                raise ValueError("Wybierz widoczność panelu bocznego.")
            try:
                await self._store.async_save(self._preferences(sidebar_visible=visible))
            except Exception as error:
                raise HomeAssistantError("Nie udało się zapisać widoczności panelu.") from error
            self._sidebar_visible = visible
