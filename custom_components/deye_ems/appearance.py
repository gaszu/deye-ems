"""Panel appearance, stored separately from energy configuration."""
from __future__ import annotations

import asyncio

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store

STORAGE_KEY = "deye_ems_appearance"
DATA_APPEARANCE = STORAGE_KEY


class AppearanceManager:
    """Serialize preference writes and publish only successfully saved values."""

    def __init__(self, hass, *, store=None):
        self._store = store if store is not None else Store(hass, 1, STORAGE_KEY)
        self._lock = asyncio.Lock()
        self._saved_preferences = {}
        self._sidebar_visible = True
        self._color_scheme = "royal"

    @property
    def sidebar_visible(self):
        return self._sidebar_visible

    @property
    def color_scheme(self):
        return self._color_scheme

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
                if saved.get("color_scheme") in ("technical", "royal"):
                    self._color_scheme = saved["color_scheme"]
                # Retain old appearance keys for users who roll back.
                self._saved_preferences = dict(saved)

    async def async_set_sidebar_visible(self, visible):
        async with self._lock:
            if not isinstance(visible, bool):
                raise ValueError("Wybierz widoczność panelu bocznego.")
            preferences = {**self._saved_preferences, "sidebar_visible": visible}
            try:
                await self._store.async_save(preferences)
            except Exception as error:
                raise HomeAssistantError("Nie udało się zapisać widoczności panelu.") from error
            self._saved_preferences = preferences
            self._sidebar_visible = visible

    async def async_set_color_scheme(self, scheme):
        # Cosmetic preferences never acquire an energy configuration edit lease.
        async with self._lock:
            if scheme not in ("technical", "royal"):
                raise ValueError("Wybierz Techniczny lub Royal.")
            preferences = {**self._saved_preferences, "color_scheme": scheme}
            try:
                await self._store.async_save(preferences)
            except Exception as error:
                raise HomeAssistantError("Nie udało się zapisać kolorystyki EMS.") from error
            self._saved_preferences = preferences
            self._color_scheme = scheme
