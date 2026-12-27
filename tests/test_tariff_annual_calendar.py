"""Annual date-only renewal, offline and without live device authority."""
import asyncio
from copy import deepcopy
from datetime import date, datetime, timezone
import importlib.util
import logging
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from test_installable import load
from test_runtime import Harness, runtime, TZ, Store
from test_tariff_runtime import PLAN, request, options
from test_updates import Response, Session
from test_update_background import StepSleep, settle

FOLDER = Path(__file__).resolve().parents[1] / "custom_components/deye_ems"
NOW = date(2027, 12, 20)


def calendar():
    spec = importlib.util.spec_from_file_location("annual_test_calendar", FOLDER / "tariff_calendar.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def evidence(year=2028):
    # Synthetic proof fixture, not a document or actual future decision.
    return {"year": year, "published_on": f"{year-1}-12-17", "verified_on": f"{year-1}-12-20",
            "decision": f"DRE.WRE.4211.999.{year-1}.TEST", "source_url":
            f"https://www.tauron-dystrybucja.pl/-/media/offer-documents/dystrybucja/test-{year}.pdf",
            "source_sha256": "a"*64}


def valid_context(cal, year, profile="tauron_g13_2026", basis="local"):
    return cal.calendar_context(datetime(year, 1, 1, 8, tzinfo=TZ), options(profile, basis))


class AnnualCalendar(unittest.TestCase):
    def setUp(self):
        self.cal = calendar()

    def test_date_only_renewal_preserves_rules_and_contract_flags(self):
        cal = self.cal
        before = {item["profile_id"]: item for item in cal.calendar_profiles()}
        self.assertFalse(valid_context(cal, 2028)["valid"])
        changed = cal.apply_annual_renewal(cal.annual_manifest(NOW, [evidence()]), NOW)
        self.assertTrue(changed)
        after = {item["profile_id"]: item for item in cal.calendar_profiles()}
        self.assertEqual(set(before), set(after))
        for profile in before:
            if profile not in cal.ANNUAL_PROFILE_IDS:
                self.assertEqual(before[profile], after[profile])
                continue
            self.assertEqual(after[profile]["valid_until"], "2028-12-31")
            self.assertEqual(after[profile]["source_url"], evidence()["source_url"])
            self.assertEqual(after[profile]["version"], before[profile]["version"])
            excluded = {"valid_until", "label", "source", "source_url", "source_pages", "annual_sources", "schedule_status"}
            self.assertEqual({k:v for k,v in before[profile].items() if k not in excluded},
                             {k:v for k,v in after[profile].items() if k not in excluded})
            for basis in ("local", "fixed_cet"):
                self.assertTrue(valid_context(cal, 2028, profile, basis)["valid"])
                self.assertFalse(valid_context(cal, 2029, profile, basis)["valid"])
        self.assertFalse(valid_context(cal, 2028, "energa_g12_2026")["valid"])
        self.assertEqual(valid_context(cal, 2028)["current_interval"]["zone"], "morning_peak")
        self.assertEqual(valid_context(cal, 2028, "tauron_g12w_2026")["current_interval"]["zone"], "low")
        no_ack = cal.calendar_context(datetime(2028,1,1,7,tzinfo=TZ),
              {"tariff_profile":"tauron_g13_2026", "tariff_clock_basis":"local"})
        self.assertEqual(no_ack["issue"], "tariff_contract_confirmation_required")
        self.assertEqual(cal.annual_validity_revision(), 1)

    def test_no_blind_date_extension_or_rollback(self):
        cal = self.cal
        valid = cal.annual_manifest(NOW, [evidence()])
        cases = []
        for changes in ({"calendar_fingerprint":"0"*64}, {"document_fingerprint":"0"*64},
                        {"schema_version":True}, {"extra":"ignored"}, {"base_year":2028}):
            cases.append({**valid, **changes})
        for changes in ({"year":2029}, {"year":True}, {"published_on":"2028-01-03"},
                        {"verified_on":"2027-12-21"}, {"source_sha256":"x"*64},
                        {"decision":"fabricated"}, {"source_url":"https://tauron-dystrybucja.pl.evil.test/2028.pdf"},
                        {"source_url":evidence()["source_url"]+"?redirect=1"},
                        {"source_url":evidence()["source_url"].replace("2028","2027")},
                        {"schedule":{"low_windows":[]}}):
            cases.append({**valid, "years":[{**evidence(), **changes}]})
        for candidate in cases:
            with self.subTest(candidate=candidate):
                with self.assertRaises((ValueError, TypeError)):
                    cal.apply_annual_renewal(candidate, NOW)
                self.assertEqual(cal.annual_validity_revision(), 0)
        for raw in (b'{"years":[],"years":[]}', b'{"x":NaN}', b'x'*65537):
            with self.assertRaises(ValueError):
                cal.parse_annual_json(raw)
        self.assertTrue(cal.apply_annual_renewal(valid, NOW))
        self.assertFalse(cal.apply_annual_renewal(valid, NOW))
        for manifest in (cal.annual_manifest(NOW),
                         {**valid, "years":[{**evidence(),"source_sha256":"b"*64}]}):
            with self.assertRaises(ValueError):
                cal.apply_annual_renewal(manifest, NOW)
        self.assertTrue(valid_context(cal, 2028)["valid"])

    def test_warning_ahead_of_expiry_and_multiple_contiguous_years(self):
        cal = self.cal
        def meta(when):
            return cal.describe_calendar(datetime.fromisoformat(when), "tauron_g13_2026")["annual_update"]
        self.assertFalse(meta("2027-11-15T12:00:00+01:00")["pending"])
        self.assertTrue(meta("2027-11-17T12:00:00+01:00")["pending"])
        self.assertTrue(cal.apply_annual_renewal(cal.annual_manifest(NOW,[evidence()]), NOW))
        self.assertFalse(meta("2027-12-20T12:00:00+01:00")["pending"])
        later = date(2028,12,20)
        manifest = cal.annual_manifest(later,[evidence(), evidence(2029)])
        self.assertTrue(cal.apply_annual_renewal(manifest,later))
        self.assertTrue(valid_context(cal,2029)["valid"])
        self.assertFalse(valid_context(cal,2030)["valid"])

    def test_actual_coordinator_and_planner_cross_expiry_with_same_tou_and_no_writes(self):
        # The real runtime module has its own calendar singleton. Restore it
        # after this synthetic future so the existing 2027 expiry tests remain real.
        scope = runtime.describe_calendar.__globals__
        new_year = datetime(2028,1,1,0,0,tzinfo=TZ)
        with patch.dict(scope, {"_PROFILES":deepcopy(scope["_PROFILES"]),"_ANNUAL_RECORDS":[]}):
            h = Harness(when=new_year, options=options("tauron_g13_2026"))
            self.assertFalse(h.co._tariff_context(new_year)["valid"])
            self.assertTrue(scope["apply_annual_renewal"](scope["annual_manifest"](NOW,[evidence()]),NOW))
            self.assertTrue(h.co._tariff_context(new_year)["valid"], "same-minute cache must invalidate")
            before = h.co._window(datetime(2027,12,31,23,59,tzinfo=TZ))
            after = h.co._window(new_year)
            self.assertTrue(before[1] and after[1])
            self.assertEqual(before[3], after[3])
            self.assertEqual(h.calls, [])
            for profile in scope["ANNUAL_PROFILE_IDS"]:
                for basis in ("local","fixed_cet"):
                    payload=request(now="2027-12-31T23:00:00+01:00",profile=profile,soc=60,load=.8,pv=.1)
                    payload["config"].update(options(profile,basis))
                    result=PLAN(payload)
                    self.assertEqual(result["quality"],"valid",result.get("reason"))
                    self.assertTrue(result["rows"])
                    program=PLAN.__globals__["physical_tariff_tou"](new_year, options(profile,basis))
                    self.assertTrue(program["valid"],program)
                    self.assertEqual(len(program["rows"]),6)


class AnnualBackground(unittest.IsolatedAsyncioTestCase):
    def fixture(self, *responses, saved=None):
        cal = calendar()
        values={"asyncio":asyncio,"datetime":datetime,"timezone":timezone,"logging":logging,
                "WARSAW":cal.WARSAW,"apply_annual_renewal":cal.apply_annual_renewal,
                "prepare_annual_renewal":cal.prepare_annual_renewal,"parse_annual_json":cal.parse_annual_json}
        module = load("tariff_renewal.py", values)
        store, session = Store(saved), Session(*responses)
        # No HA services or config entry exposed to the background checker.
        manager=module["TariffRenewalManager"](object(),store=store,session=session,
                 clock=lambda:datetime(2027,12,20,12,tzinfo=timezone.utc))
        return cal,module,store,session,manager

    async def test_persists_before_applying_and_reloads_when_offline(self):
        manifest=calendar().annual_manifest(NOW,[evidence()])
        cal,module,store,session,manager=self.fixture(Response(manifest))
        store.on_save=lambda: self.assertEqual(cal.annual_validity_revision(),0)
        await manager.async_load()
        self.assertEqual(session.calls,[])
        self.assertTrue(await manager.async_check())
        self.assertEqual(store.saved,manifest)
        self.assertTrue(valid_context(cal,2028)["valid"])
        url,kwargs=session.calls[0]
        self.assertEqual(url,module["MANIFEST_URL"])
        self.assertFalse(kwargs["allow_redirects"])
        self.assertTrue(kwargs["ssl"])
        self.assertLessEqual(kwargs["timeout"],10)
        restored,_,_,_,second=self.fixture(OSError("offline"),saved=manifest)
        await second.async_load()
        self.assertFalse(await second.async_check())
        self.assertTrue(valid_context(restored,2028)["valid"])

    async def test_disk_corrupt_network_invalid_and_largest_response_never_extend(self):
        manifest=calendar().annual_manifest(NOW,[evidence()])
        cal,_,store,_,manager=self.fixture(Response(manifest))
        store.fail=True
        self.assertFalse(await manager.async_check())
        self.assertFalse(valid_context(cal,2028)["valid"])
        bads=(Response(raw=b'x'*100000),Response({}),Response(status=302),
              Response(status=429),Response({**manifest,"calendar_fingerprint":"bad"}))
        for bad in bads:
            cal,_,store,_,manager=self.fixture(bad,saved={})
            await manager.async_load()
            self.assertFalse(await manager.async_check())
            self.assertFalse(valid_context(cal,2028)["valid"])
            self.assertEqual(store.saved,{})
        self.assertLessEqual(bads[0].content.position,65537)

    async def test_automatic_schedule_start_stop_and_cancel(self):
        manifest=calendar().annual_manifest(NOW,[evidence()])
        cal,module,_,session,manager=self.fixture(Response(manifest,event=asyncio.Event()))
        sleeper=StepSleep(); manager._sleep=sleeper
        manager.async_start(); task=manager._runner; manager.async_start()
        self.assertIs(task, manager._runner)
        await settle(); self.assertEqual(sleeper.calls,[45]); self.assertEqual(session.calls,[])
        sleeper.advance(); await settle(); self.assertEqual(len(session.calls),1)
        await manager.async_stop(); self.assertTrue(task.cancelled())
        self.assertFalse(valid_context(cal,2028)["valid"])
