from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import re
import unittest
from unittest.mock import AsyncMock, patch

ROOT = Path(__file__).parents[1]/"custom_components/deye_ems"
spec = importlib.util.spec_from_file_location("price_fixture", ROOT/"tariff_prices.py")
prices = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prices)


class Prices(unittest.IsolatedAsyncioTestCase):
    def test_documents_and_offline_preview_match(self):
        data = prices.validate(prices.bundled())
        self.assertEqual(data["2027"]["rates"], {
            "G11:flat":"0.96386","G12:high":"1.06934","G12:low":"0.63474",
            "G12w:high":"1.22301","G12w:low":"0.63064","G13:morning":"0.89261",
            "G13:evening":"1.47849","G13:low":"0.62758"})
        self.assertIn("21400/TauronSprzedaz.pdf#page=11",data["2027"]["sale"])
        self.assertIn("2027.ashx",data["2027"]["network"])
        js=(ROOT/"frontend/deye-ems-panel.js").read_text()
        self.assertEqual(json.loads(re.search(r"const TAURON_PRICES=(.+);",js)[1]),data)

    def test_reject_malformed_incomplete_or_overlapping(self):
        for mutate in (lambda p:p.update(start="2027-01-02"),lambda p:p.update(end="2027-02-29"),
                       lambda p:p.update(vat=True),lambda p:p.update(oze=float("nan")),
                       lambda p:p["sale_net"].pop("G13:low"),lambda p:p.update(script="x"),
                       lambda p:p.update(sale_source="https://bip.ure.gov.pl.invalid/x")):
            doc=prices.bundled()
            mutate(doc["periods"][1])
            with self.assertRaises(ValueError):
                prices.validate(doc)
        doc=prices.bundled()
        doc["periods"].append(doc["periods"][-1])
        with self.assertRaises(ValueError):
            prices.validate(doc)
        for data in (b" "*(prices.LIMIT+1),b'{"a":1,"a":2}'):
            with self.assertRaises(ValueError):
                prices.decode(data)

    async def test_refresh_disk_and_offline_after_restart(self):
        doc=prices.bundled()
        base=deepcopy(doc)
        base["periods"].pop()
        store=AsyncMock()
        obj=prices.Prices(store,base)
        with patch.object(prices,"download",AsyncMock(return_value=doc)):
            await obj.refresh()
        store.async_save.assert_awaited_once_with(doc)
        store.async_load.return_value=doc
        restored=prices.Prices(store,base)
        await restored.load()
        altered=deepcopy(doc)
        altered["periods"][0]["sale_net"]["G11:flat"]=2
        for result in (TimeoutError(),base,altered,{}):
            with patch.object(prices,"download",AsyncMock(side_effect=[result])):
                await restored.refresh()
        self.assertEqual(restored.table,prices.validate(doc))
        store.async_save.assert_awaited_once()
