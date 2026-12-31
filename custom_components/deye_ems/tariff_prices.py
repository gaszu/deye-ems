"""Append-only annual gross import prices. No actuator or telemetry access."""
import asyncio
from datetime import date, timedelta
from decimal import Decimal
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

URL = "https://raw.githubusercontent.com/gaszu/deye-ems/main/custom_components/deye_ems/tauron_prices.json"
LIMIT = 32768
KEYS = set("G11:flat G12:low G12:high G12w:low G12w:high G13:low G13:morning G13:evening".split())
FEES = {"quality", "oze", "cogen", "excise", "vat"}
FIELDS = {"start", "end", "sale_net", "network_gross", "sale_source", "network_source"} | FEES


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate field")
    return result


def amount(value, maximum):
    if type(value) not in (float, int) or not 0 <= value <= maximum:
        raise ValueError("invalid price")
    return Decimal(str(value))


def validate(document):
    """Require complete calendar years, because both reports start within one year."""
    if (not isinstance(document, dict) or set(document) != {"schema", "area", "periods"}
            or type(document["schema"]) is not int or document["schema"] != 1
            or document["area"] != "tauron_sprzedaz_except_gliwice"
            or not isinstance(document["periods"], list) or not 1 <= len(document["periods"]) <= 24):
        raise ValueError("invalid catalog")
    result = {}
    for item in document["periods"]:
        if not isinstance(item, dict) or set(item) != FIELDS:
            raise ValueError("invalid period")
        if not all(isinstance(item[k], str) for k in ("start","end")):
            raise ValueError("invalid dates")
        start, end = date.fromisoformat(item["start"]), date.fromisoformat(item["end"])
        year = str(start.year)
        if (not 2026 <= start.year <= 2099 or item["start"] != year+"-01-01"
                or item["end"] != year+"-12-31" or end < start or year in result):
            raise ValueError("invalid or overlapping years")
        for key, domains in (("sale_source", {"bip.ure.gov.pl"}),
                             ("network_source", {"www.tauron.pl", "www.tauron-dystrybucja.pl"})):
            link = item[key]
            if (not isinstance(link, str) or len(link) > 384 or not re.fullmatch(r"https://[A-Za-z0-9./_#=-]+", link)
                    or urlsplit(link).netloc not in domains or not urlsplit(link).path.strip("/")):
                raise ValueError("invalid source")
        if any(not isinstance(item[k], dict) or set(item[k]) != KEYS for k in ("sale_net", "network_gross")):
            raise ValueError("missing tariff")
        fees = {key: amount(item[key], 1) for key in FEES}
        common = fees["quality"] + fees["oze"] + fees["cogen"]
        rates = {}
        for key in sorted(KEYS):
            sale = amount(item["sale_net"][key], 10)
            grid = amount(item["network_gross"][key], 10)
            if not sale or not grid:
                raise ValueError("missing price")
            gross = (sale + fees["excise"]) * (1 + fees["vat"]) + grid + common
            rates[key] = str(gross.quantize(Decimal(".00001")))
        result[year] = dict(rates=rates, sale=item["sale_source"], network=item["network_source"])
    return result


def decode(raw):
    if len(raw) > LIMIT:
        raise ValueError("catalog too large")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique)


def bundled():
    return decode(Path(__file__).with_name("tauron_prices.json").read_bytes())


def extend(current, document):
    candidate = validate(document)
    if not current.items() <= candidate.items():
        raise ValueError("catalog rollback or historical price change")
    return candidate


async def download():
    import aiohttp
    # Public, fixed URL. No HA headers, identifiers, cookies or redirects.
    async with asyncio.timeout(8), aiohttp.ClientSession(cookie_jar=aiohttp.DummyCookieJar(),
            auto_decompress=False, headers={"Accept-Encoding": "identity"}) as client:
        async with client.get(URL, allow_redirects=False) as response:
            if response.status != 200 or (response.content_length or 0) > LIMIT:
                raise ValueError("catalog not available")
            data = bytearray()
            async for chunk in response.content.iter_chunked(4096):
                data.extend(chunk)
                if len(data) > LIMIT:
                    raise ValueError("catalog too large")
            return decode(data)


class Prices:
    def __init__(self, store, built_in):
        self.store = store
        self.table = validate(built_in)
        self.busy = False

    async def load(self):
        try:
            self.table = extend(self.table, await self.store.async_load())
        except Exception:
            pass  # Missing or corrupt disk cache leaves the bundled years intact.

    async def refresh(self, _now=None):
        if self.busy:
            return
        self.busy = True
        try:
            document = await download()
            candidate = extend(self.table, document)
            if candidate != self.table:
                await self.store.async_save(document)
                self.table = candidate
        except Exception:
            pass  # Keep the last validated catalog even after a failed write.
        finally:
            self.busy = False


async def setup_prices(hass):
    from homeassistant.helpers.event import async_track_time_interval
    from homeassistant.helpers.storage import Store
    if "deye_ems_prices" in hass.data:
        return
    prices = Prices(Store(hass, 1, "deye_ems.tauron_prices"), await hass.async_add_executor_job(bundled))
    await prices.load()
    hass.data["deye_ems_prices"] = prices
    prices.cancel = async_track_time_interval(hass, prices.refresh, timedelta(hours=12))
    hass.async_create_task(prices.refresh())
