"""Direct Solcast rooftop forecasts with durable, conservative request budgets.

Primary API contract: https://docs.solcast.com.au/docs/authentication and
https://docs.solcast.com.au/docs/section/rooftop-sites-hobbyist . Forecasts use
the documented HTTPS /rooftop_sites/{resource_id}/forecasts?format=json route.
The current hobbyist reference does not specify an hours query parameter, so
we keep a 72 h planner horizon and capture up to seven full future local days
for seasonal analysis from the same responses. Legacy site discovery
uses GET /rooftop_sites; explicitly supplied resource IDs need no discovery.

The provider's default10-call limit is per UTC day. The Warsaw calendar-day
counter is informational. We persist counters before EVERY HTTP attempt and
refuse a clock rollback. This tracks only this client, not other clients
sharing the same Solcast account. All selected sites must cover the full 24 hours;
a missing site/period is never substituted with zero.

DI: fetch_json(url, *, headers, params) -> await {status, data, headers}.
The HA adapter must use verified TLS and disable redirects. persist(state)
must durably save the supplied JSON dict. One client instance owns one store.
Neither saved state nor returned results contain the API key/HTTP headers.
"""
from __future__ import annotations

import asyncio
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import math
import re
from zoneinfo import ZoneInfo

API_ORIGIN = "https://api.solcast.com.au"
_UTC, _WARSAW = timezone.utc, ZoneInfo("Europe/Warsaw")
_ID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
_KEY = re.compile(r"^[A-Za-z0-9_-]{8,256}$")


def _number(value):
    return not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value)


def _time(value):
    try:
        at = value if isinstance(value, datetime) else datetime.fromisoformat(value.replace("Z", "+00:00"))
        if at.tzinfo is None or at.utcoffset() is None:
            raise ValueError
        return at.astimezone(_UTC)
    except (TypeError, ValueError, AttributeError):
        raise ValueError("invalid_timestamp") from None


def _config(config):
    if not isinstance(config, dict):
        raise ValueError("invalid_config")
    key = config.get("api_key", "")
    if not isinstance(key, str) or not _KEY.fullmatch(key.strip()):
        raise ValueError("api_key_missing_or_invalid")
    key = key.strip()
    ids = config.get("resource_ids", [])
    if not isinstance(ids, (list, tuple)) or len(ids) > 32 or any(
            not isinstance(i, str) or not _ID.fullmatch(i) or key in i for i in ids):
        raise ValueError("invalid_resource_ids")
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate_resource_ids")
    excluded = config.get("exclude_sites", [])
    if not isinstance(excluded, (list, tuple)) or len(excluded) > 32 or any(
            not isinstance(i, str) or not _ID.fullmatch(i) or key in i for i in excluded
            ) or len(set(excluded)) != len(excluded):
        raise ValueError("invalid_exclude_sites")
    poll, limit = config.get("poll_interval_minutes", 360), config.get("max_requests_per_day", 10)
    factor = config.get("dampening_factor", 1.0)
    if not (_number(poll) and 15 <= poll <= 1440 and _number(limit)
            and int(limit) == limit and 1 <= limit <= 1000 and _number(factor) and 0 <= factor <= 2):
        raise ValueError("invalid_poll_quota_or_dampening")
    hourly = config.get("hourly_factors")
    if hourly is None:
        hourly = [1.] * 24
    elif isinstance(hourly, dict):
        if any(str(k) not in {str(i) for i in range(24)} for k in hourly):
            raise ValueError("invalid_hourly_factors")
        hourly = [hourly.get(str(i), hourly.get(i, 1.)) for i in range(24)]
    if not isinstance(hourly, (list, tuple)) or len(hourly) != 24 or any(
            not _number(v) or not 0 <= v <= 2 for v in hourly):
        raise ValueError("invalid_hourly_factors")
    half_hourly = config.get("half_hourly_factors")
    if half_hourly is None:
        half_hourly = [1.] * 48
    if not isinstance(half_hourly, (list, tuple)) or len(half_hourly) != 48 or any(
            not _number(v) or not 0 <= v <= 2 for v in half_hourly):
        raise ValueError("invalid_half_hourly_factors")
    site_factors = config.get("site_factors", {})
    if not isinstance(site_factors, dict) or len(site_factors) > 32:
        raise ValueError("invalid_site_factors")
    for rid, factors in site_factors.items():
        if not isinstance(rid, str) or not _ID.fullmatch(rid) or key in rid:
            raise ValueError("invalid_site_factor_resource_id")
        if not isinstance(factors, (list, tuple)) or len(factors) != 48 or any(
                not _number(v) or not 0 <= v <= 2 for v in factors):
            raise ValueError("invalid_site_half_hourly_factors")
    initial = config.get("initial_requests_used")
    if initial is not None and (not _number(initial) or int(initial) != initial or not 0 <= initial <= 1000):
        raise ValueError("invalid_initial_requests_used")
    return dict(api_key=key, ids=list(ids), exclude=list(excluded), poll=poll*60, limit=int(limit), factor=factor,
                hourly=list(hourly), half_hourly=list(half_hourly),
                site_factors={rid: list(factors) for rid, factors in site_factors.items()}, initial=initial)


def validate_config(config):
    """Validate flow input without echoing a key, making requests or changing state."""
    _config(config)


def _periods(rows, *, endpoint=False):
    if not isinstance(rows, list) or not rows or len(rows) > 1000:
        raise ValueError("invalid_forecast_rows")
    result = {}
    for row in rows:
        if not isinstance(row, dict) or endpoint and row.get("period") != "PT30M":
            raise ValueError("invalid_forecast_period")
        at = _time(row.get("period_end" if endpoint else "period_start"))
        if endpoint:
            at -= timedelta(minutes=30)
        epoch = at.timestamp()
        p10, p50 = row.get("pv_estimate10"), row.get("pv_estimate")
        if (abs(epoch/1800-round(epoch/1800)) > 1e-8 or not _number(p10)
                or not _number(p50) or not 0 <= p10 <= p50 <= 10000):
            raise ValueError("invalid_forecast_value_or_axis")
        value = dict(period_start=at.isoformat(), pv_estimate=p50, pv_estimate10=p10)
        if epoch in result and result[epoch] != value:
            raise ValueError("conflicting_forecast_period")
        result[epoch] = value
    return result


def _clean_state(raw):
    raw = raw if isinstance(raw, dict) else {}
    state = {"quota": {}, "per_site": {}, "sites": [], "sites_at": 0,
             "last_request_ts": 0, "retry_after": 0}
    for label in ("utc", "warsaw"):
        item = raw.get("quota", {}).get(label, {}) if isinstance(raw.get("quota"), dict) else {}
        if item:
            day, used = item.get("day"), item.get("used")
            valid = isinstance(day, str) and bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", day)) and isinstance(used, int) and not isinstance(used, bool) and 0 <= used <= 1000000
            state["quota"][label] = {"day": day, "used": used} if valid else {"day": "9999-12-31", "used": 1000000}
    for key in ("sites_at", "last_request_ts", "retry_after"):
        value = raw.get(key, 0)
        state[key] = value if _number(value) and value >= 0 else 253402300799
    for rid, item in raw.get("per_site", {}).items() if isinstance(raw.get("per_site"), dict) else ():
        try:
            if not isinstance(rid, str) or not _ID.fullmatch(rid) or not isinstance(item, dict):
                continue
            at = item.get("fetched_at")
            if not _number(at) or at < 0:
                continue
            rows = _periods(item.get("periods"))
            slots = item.get("fresh_slots")
            state["per_site"][rid] = {"fetched_at": at, "periods": list(rows.values()),
                                      "fresh_slots": [t for t in slots if _number(t) and t in rows]
                                      if isinstance(slots, list) else []}
        except (ValueError, TypeError):
            continue
    for site in raw.get("sites", []) if isinstance(raw.get("sites"), list) else []:
        if isinstance(site, dict) and isinstance(site.get("resource_id"), str) and _ID.fullmatch(site["resource_id"]):
            state["sites"].append({k: deepcopy(v) for k, v in site.items()
                                   if k in ("resource_id", "name", "capacity", "capacity_dc", "tilt", "azimuth", "loss_factor")
                                   and (isinstance(v, str) or _number(v))})
    return state


class SolcastClient:
    def __init__(self, fetch_json, persist, state=None):
        self._fetch, self._persist = fetch_json, persist
        self._state = _clean_state(state)
        self._lock = asyncio.Lock()

    @property
    def state(self):
        return deepcopy(self._state)

    async def _commit(self, state):
        await self._persist(deepcopy(state))
        self._state = deepcopy(state)

    async def _initialize_quota(self, cfg, now):
        if all(label in self._state["quota"] for label in ("utc", "warsaw")):
            return True
        proposed = deepcopy(self._state)
        # Shared/migrated keys may have already spent today's allowance in
        # another integration. Unknown usage never silently starts at zero.
        used = cfg["limit"] if cfg["initial"] is None else int(cfg["initial"])
        for label, zone in (("utc", _UTC), ("warsaw", _WARSAW)):
            if label not in proposed["quota"]:
                proposed["quota"][label] = {"day": now.astimezone(zone).date().isoformat(), "used": used}
        try:
            await self._commit(proposed)
            return True
        except Exception:
            return False

    async def _cooldown(self, now, seconds=300):
        proposed = deepcopy(self._state)
        proposed["retry_after"] = max(proposed["retry_after"], now.timestamp()+seconds)
        try:
            await self._commit(proposed)
        except Exception:
            pass

    def _quota(self, cfg, now):
        result = {"limit": cfg["limit"]}
        for label, zone in (("utc", _UTC), ("warsaw", _WARSAW)):
            day = now.astimezone(zone).date().isoformat()
            item = self._state["quota"].get(label, {})
            result[label] = {"day": day, "used": item.get("used", 0) if item.get("day") == day else 0}
        return result

    async def _request(self, path, cfg, now):
        epoch = now.timestamp()
        if epoch < self._state["last_request_ts"]:
            return None, "clock_moved_backwards"
        if epoch < self._state["retry_after"]:
            return None, "retry_cooldown"
        proposed = deepcopy(self._state)
        for label, zone in (("utc", _UTC), ("warsaw", _WARSAW)):
            day = now.astimezone(zone).date().isoformat()
            old = proposed["quota"].get(label, {})
            if old and (not isinstance(old.get("day"), str) or old["day"] > day
                        or not isinstance(old.get("used"), int) or isinstance(old.get("used"), bool)
                        or old["used"] < 0):
                if label == "utc":
                    return None, "invalid_quota_state"
                old = {}  # A malformed informational counter cannot stop UTC quota.
            used = old.get("used", 0) if old.get("day") == day else 0
            if label == "utc" and used >= cfg["limit"]:
                return None, "daily_quota_exhausted"
            proposed["quota"][label] = {"day": day, "used": used+1}
        proposed["last_request_ts"] = epoch
        proposed["retry_after"] = epoch+60  # Crash/restart guard for an in-flight request.
        try:
            await self._commit(proposed)
        except Exception:
            return None, "quota_store_failed"
        status, body, headers = 0, None, {}
        try:
            response = await asyncio.wait_for(self._fetch(API_ORIGIN+path,
                headers={"Authorization": "Bearer "+cfg["api_key"], "Accept": "application/json"},
                params={"format": "json"}), timeout=30)
            status = response.get("status", 0)
            body, headers = response.get("data"), response.get("headers", {})
        except Exception:
            pass  # Never echo an exception, URL/header or response body with a credential.
        reason = "ok" if status == 200 and isinstance(body, dict) else "rate_limited" if status == 429 else "authentication_failed" if status in (401, 403) else "api_request_failed"
        retry = 0 if reason == "ok" else epoch+(3600 if status in (429, 401, 403) else 300)
        if status == 429 and isinstance(headers, dict):
            header = next((v for k, v in headers.items() if str(k).lower() == "retry-after"), None)
            try:
                wait = float(header)
                if math.isfinite(wait) and 0 <= wait <= 86400:
                    retry = max(retry, epoch+wait)
            except (ValueError, TypeError):
                try:
                    retry = max(retry, min(parsedate_to_datetime(header).timestamp(), epoch+86400))
                except (ValueError, TypeError, AttributeError):
                    pass
        updated = deepcopy(self._state)
        updated["retry_after"] = retry
        try:
            await self._commit(updated)
        except Exception:
            return None, "response_store_failed"
        return (body if reason == "ok" else None), reason

    async def async_sites(self, config, now, force=False):
        async with self._lock:
            try:
                cfg, now = _config(config), _time(now)
                if not await self._initialize_quota(cfg, now):
                    return {"status": "unavailable", "reason": "quota_store_failed", "sites": []}
                return await self._sites(cfg, now, force)
            except ValueError as error:
                return {"status": "unavailable", "reason": str(error), "sites": []}

    async def _sites(self, cfg, now, force):
        age = now.timestamp()-self._state["sites_at"]
        if self._state["sites"] and 0 <= age < 86400 and not force:
            return {"status": "cached", "reason": "sites_cache", "sites": deepcopy(self._state["sites"])}
        body, reason = await self._request("/rooftop_sites", cfg, now)
        if body is not None:
            sites, seen = [], set()
            if body.get("page_count", 1) != 1 or not isinstance(body.get("sites"), list):
                reason = "invalid_or_paginated_sites"
            else:
                for item in body["sites"]:
                    rid = item.get("resource_id") if isinstance(item, dict) else None
                    if not isinstance(rid, str) or not _ID.fullmatch(rid) or rid in seen or cfg["api_key"] in rid:
                        reason = "invalid_sites"
                        break
                    seen.add(rid)
                    site = {"resource_id": rid}
                    for key in ("name", "capacity", "capacity_dc", "tilt", "azimuth", "loss_factor"):
                        value = item.get(key)
                        if key == "name" and isinstance(value, str):
                            site[key] = value.replace(cfg["api_key"], "[redacted]")[:128]
                        elif _number(value):
                            site[key] = value
                    sites.append(site)
                else:
                    if sites:
                        candidate = deepcopy(self._state)
                        candidate.update(sites=sites, sites_at=now.timestamp())
                        try:
                            await self._commit(candidate)
                            return {"status": "ok", "reason": "sites_downloaded", "sites": deepcopy(sites)}
                        except Exception:
                            reason = "sites_store_failed"
                    else:
                        reason = "sites_missing"
        if body is not None:
            await self._cooldown(now)
        cached_sites = self._state["sites"] if 0 <= age <= 7*86400 else []
        return {"status": "cached" if cached_sites else "unavailable", "reason": reason,
                "sites": deepcopy(cached_sites)}

    def _aggregate(self, cfg, now, ids, reason, downloaded):
        start = int(now.timestamp()//1800)*1800
        per_site = []
        fresh = []
        for rid in ids:
            cache = self._state["per_site"].get(rid, {})
            try:
                if not _number(cache.get("fetched_at")) or cache["fetched_at"] > now.timestamp():
                    raise ValueError
                per_site.append(_periods(cache.get("periods")))
                # An older cache lacks provenance. Keep it for the planner,
                # never label merged old slots as a newly issued forecast.
                fresh.append(set(cache.get("fresh_slots", [])))
            except (TypeError, ValueError):
                return {"status": "unavailable", "reason": reason if reason not in ("ok", "poll_interval") else "site_cache_missing",
                        "coverage_reason": "site_cache_missing", "periods": [], "sites": [], "quota": self._quota(cfg, now)}
        required = {start+i*1800 for i in range(48)}
        common = set.intersection(*(set(rows) for rows in per_site)) if per_site else set()
        coverage_valid = required <= common
        periods = []
        display_rows = []
        for at in sorted(common):
            local = datetime.fromtimestamp(at, _WARSAW)
            half = local.hour*2 + local.minute//30
            factor = cfg["factor"] * cfg["hourly"][local.hour] * cfg["half_hourly"][half]
            # Cache stays raw. Each site's explicit correction is applied once
            # before summing; global/time corrections apply once to the sum.
            corrected = [(rows[at], cfg["site_factors"][rid][half] if rid in cfg["site_factors"] else 1.)
                         for rid, rows in zip(ids, per_site)]
            display_rows.append(dict(period_start=datetime.fromtimestamp(at, _UTC).isoformat(),
                pv_estimate=sum(row["pv_estimate"]*site_factor for row, site_factor in corrected)*factor,
                pv_estimate10=sum(row["pv_estimate10"]*site_factor for row, site_factor in corrected)*factor))
        periods = [row for row in display_rows if start <= datetime.fromisoformat(row["period_start"]).timestamp() < start+72*3600]
        common_fresh = set.intersection(*fresh)
        seasonal = [row for row in display_rows
                    if datetime.fromisoformat(row["period_start"]).timestamp() in common_fresh]
        summary = forecast_summary(display_rows, now, datetime.fromtimestamp(min(self._state["per_site"][rid]["fetched_at"] for rid in ids), _UTC).isoformat())
        if not coverage_valid:
            return {"status": "unavailable", "reason": reason if reason not in ("ok", "poll_interval") else "forecast_coverage_incomplete",
                    "coverage_reason": "forecast_coverage_incomplete", "periods": [], "sites": [],
                    "quota": self._quota(cfg, now), "forecast_summary": summary}
        known = {site["resource_id"]: site for site in self._state["sites"]}
        return {"status": "ok" if downloaded else "cached", "reason": reason,
                "source": "solcast_api" if downloaded else "solcast_dated_cache", "periods": periods, "season_periods": seasonal,
                "sites": [deepcopy(known.get(rid, {"resource_id": rid})) for rid in ids],
                "quota": self._quota(cfg, now), "dampening_factor": cfg["factor"], "forecast_summary": summary}

    async def async_forecast(self, config, now, force=False):
        async with self._lock:
            try:
                cfg, now = _config(config), _time(now)
            except ValueError as error:
                return {"status": "unavailable", "reason": str(error), "periods": [], "sites": []}
            if not await self._initialize_quota(cfg, now):
                return {"status": "unavailable", "reason": "quota_store_failed", "periods": [], "sites": []}
            configured_ids, discovery_reason = cfg["ids"], "resource_ids_missing"
            if not configured_ids:
                discovery = await self._sites(cfg, now, False)
                configured_ids = [site["resource_id"] for site in discovery["sites"]]
                discovery_reason = discovery["reason"]
            ids = [rid for rid in configured_ids if rid not in cfg["exclude"]]
            if not ids:
                return {"status": "unavailable", "reason": "all_sites_excluded" if configured_ids else discovery_reason,
                        "periods": [], "sites": [], "quota": self._quota(cfg, now)}
            downloaded, reason = False, "poll_interval"
            start = int(now.timestamp()//1800)*1800
            for rid in ids:
                cached = self._state["per_site"].get(rid, {})
                age = now.timestamp()-cached.get("fetched_at", 0)
                if cached and 0 <= age < cfg["poll"] and not force:
                    continue
                body, reason = await self._request("/rooftop_sites/"+rid+"/forecasts", cfg, now)
                if body is None:
                    break
                try:
                    rows = _periods(body.get("forecasts"), endpoint=True)
                    old = _periods(cached["periods"]) if cached else {}
                    # Keep up to seven full future local days (allow DST).
                    # The normal planner still sees only its original 72 h.
                    fresh_slots = sorted(at for at in rows if start <= at < start+193*3600)
                    rows = {**{at: v for at, v in old.items() if at < start+72*3600}, **rows}
                    rows = [row for at, row in sorted(rows.items()) if start <= at < start+193*3600]
                    if not rows:
                        raise ValueError
                    candidate = deepcopy(self._state)
                    candidate["per_site"][rid] = {"fetched_at": now.timestamp(), "periods": rows,
                                                    "fresh_slots": fresh_slots}
                    await self._commit(candidate)
                    downloaded = True
                except (ValueError, TypeError):
                    reason = "invalid_forecast_response"
                    await self._cooldown(now)
                    break
                except Exception:
                    reason = "forecast_store_failed"
                    break
            return self._aggregate(cfg, now, ids, reason, downloaded)


def forecast_summary(rows, now, updated_at=None):
    zone = _WARSAW
    local = now.astimezone(zone)
    today = local.replace(hour=0, minute=0, second=0, microsecond=0)
    tomorrow = today + timedelta(days=1)
    end = tomorrow + timedelta(days=1)
    earliest_anchor = now.timestamp() - 3600
    points = {}
    invalid = False
    for row in rows:
        try:
            at = datetime.fromisoformat(row["period_start"].replace("Z", "+00:00"))
            if at.tzinfo is not None and at.timestamp() < earliest_anchor:
                continue
            values = (row["pv_estimate"], row["pv_estimate10"])
            if at.tzinfo is None or at.timestamp() % 1800 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0 for v in values) or values[1] > values[0]:
                raise ValueError
            stamp = at.timestamp()
            if stamp in points and points[stamp] != values:
                raise ValueError
            points[stamp] = values
        except (KeyError, TypeError, ValueError, AttributeError):
            invalid = True
    estimated = set()
    if not invalid:
        ordered = sorted(points)
        for left, right in zip(ordered, ordered[1:]):
            steps = int((right - left) / 1800)
            if steps not in (2, 3):
                continue
            for step in range(1, steps):
                at = left + step * 1800
                fraction = step / steps
                points[at] = tuple((1 - fraction) * a + fraction * b
                                   for a, b in zip(points[left], points[right]))
                estimated.add(at)

    def total(start, stop):
        start, stop = start.timestamp(), stop.timestamp()
        covered, p50, p10, estimated_seconds = 0., 0., 0., 0.
        for at, values in points.items():
            seconds = max(0, min(stop, at + 1800) - max(start, at))
            covered += seconds
            if at in estimated:
                estimated_seconds += seconds
            p50 += values[0] * seconds / 3600
            p10 += values[1] * seconds / 3600
        complete = not invalid and abs(covered - (stop - start)) < .01
        return {"p50_kwh": round(p50, 3) if complete else None,
                "p10_kwh": round(p10, 3) if complete else None,
                "complete": complete,
                "estimated_minutes": math.ceil(estimated_seconds / 60) if complete else 0}
    remaining_today = total(now, tomorrow)
    return {"date": local.date().isoformat(), "timezone": "Europe/Warsaw",
            "as_of": now.isoformat(), "source_updated_at": updated_at,
            "today": remaining_today, "remaining_today": dict(remaining_today),
            "tomorrow": total(tomorrow, end)}
