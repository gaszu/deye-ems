"""Persist and refresh only the independently verified TAURON annual evidence.

No network operation is part of the controller refresh or configuration flow.
No price, schedule, config entry, inverter setting, or integration code is
fetched or changed by this background task.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import logging

from homeassistant.helpers.storage import Store

from .tariff_calendar import (WARSAW, apply_annual_renewal, parse_annual_json,
                              prepare_annual_renewal)

DATA_TARIFF_RENEWAL = "deye_ems_tariff_renewal"
MANIFEST_URL = "https://raw.githubusercontent.com/gaszu/deye-ems/main/tariffs/tauron_annual_updates.json"
CHECK_INTERVAL_SECONDS = 86400
STARTUP_DELAY_SECONDS = 45
REQUEST_TIMEOUT_SECONDS = 10
MAX_BYTES = 65536
_LOGGER = logging.getLogger(__name__)


class TariffRenewalManager:
    """One read-only public data checker for all installed EMS entries."""

    def __init__(self, hass, *, store=None, session=None, clock=None, sleep=None):
        self._hass = hass
        self._store = store if store is not None else Store(hass, 1, DATA_TARIFF_RENEWAL)
        self._session = session
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        self._sleep = sleep or asyncio.sleep
        self._runner = None
        self._lock = asyncio.Lock()
        self._loaded = False
        self._last_failure = None

    def _today(self):
        return self._clock().astimezone(WARSAW).date()

    def _warn(self, reason):
        if reason != self._last_failure:
            # Never include provider bodies, redirects, headers, or exception text.
            _LOGGER.warning("Nie udało się potwierdzić rocznej aktualizacji TAURON (%s). Zachowano ostatni zweryfikowany kalendarz.", reason)
            self._last_failure = reason

    async def async_load(self):
        """Restore the last durable evidence before the first inverter refresh."""
        async with self._lock:
            if self._loaded:
                return
            try:
                cached = await self._store.async_load()
                if cached is not None:
                    apply_annual_renewal(cached, self._today())
            except Exception:
                self._warn("cache_invalid_or_unavailable")
            self._loaded = True

    def async_start(self):
        if self._runner is not None and not self._runner.done():
            return
        job = self._automatic()
        create = getattr(self._hass, "async_create_background_task", None)
        self._runner = (create(job, "Deye EMS annual TAURON calendar data") if callable(create)
                        else asyncio.create_task(job))

    async def async_stop(self):
        task, self._runner = self._runner, None
        if task is not None and not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def _automatic(self):
        await self._sleep(STARTUP_DELAY_SECONDS)
        while True:
            await self.async_check()
            await self._sleep(CHECK_INTERVAL_SECONDS)

    async def async_check(self):
        """Bounded HTTPS fetch, strict validation, durable write, atomic apply."""
        async with self._lock:
            try:
                if self._session is None:
                    from homeassistant.helpers.aiohttp_client import async_get_clientsession
                    session = async_get_clientsession(self._hass)
                else:
                    session = self._session
                async with asyncio.timeout(REQUEST_TIMEOUT_SECONDS):
                    async with session.get(MANIFEST_URL, ssl=True, allow_redirects=False,
                            timeout=REQUEST_TIMEOUT_SECONDS) as response:
                        if response.status != 200:
                            self._warn("http_unavailable")
                            return False
                        raw = bytearray()
                        while True:
                            chunk = await response.content.read(min(8192, MAX_BYTES + 1 - len(raw)))
                            if not chunk:
                                break
                            raw.extend(chunk)
                            if len(raw) > MAX_BYTES:
                                self._warn("response_too_large")
                                return False
                manifest = prepare_annual_renewal(parse_annual_json(raw), self._today())
            except asyncio.CancelledError:
                raise
            except (ValueError, TypeError, UnicodeError):
                self._warn("unverified_calendar_data")
                return False
            except Exception:
                self._warn("network_unavailable")
                return False
            # No mutation before the complete public evidence is durable. A
            # cache/disk error cannot produce permission which disappears on reboot.
            try:
                if manifest["years"]:
                    old = await self._store.async_load()
                    if old != manifest:
                        await self._store.async_save(manifest)
                changed = apply_annual_renewal(manifest, self._today())
            except asyncio.CancelledError:
                raise
            except Exception:
                self._warn("cache_write_failed")
                return False
            self._last_failure = None
            if changed:
                _LOGGER.info("Zaktualizowano zweryfikowane daty kalendarza TAURON do końca %s r.; godziny i nastawy EMS bez zmian.",
                             manifest["years"][-1]["year"])
            return changed
