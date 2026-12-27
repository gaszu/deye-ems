"""Synthetic future documents; no fixture claims that a future tariff exists."""
from datetime import date
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("annual_verifier", ROOT / "tools/renew_tauron.py")
VERIFIER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(VERIFIER)
NOW = date(2027, 12, 20)
URL = "https://www.tauron-dystrybucja.pl/-/media/offer-documents/dystrybucja/test-2028.pdf"
PDF = b"%PDF-1.7 synthetic parser test only"
QUAL = "Warunki stosowania Taryfy\nSynthetic conditions.\nZasady kwalifikacji odbiorców do grup taryfowych\nSynthetic rules, G13 07:00 13:00\n"
G12AS = "1 – Stawka opłaty stosowana\nSynthetic volume condition.\n"
G13S = "1 – Przez dzień roboczy\nSynthetic free day condition.\n"
TEXT = ("TAURON Dystrybucja S.A. na rok 2028\n"
        "z dnia 17 grudnia 2027 r. nr DRE.WRE.4211.999.2027.TEST i obowiązuje od dnia 1 stycznia 2028 roku.\n"
        "1.2.\n" + QUAL + "SZCZEGÓŁOWE ZASADY ROZLICZEŃ USŁUG DYSTRYBUCJI\n"
        "Tabele stawek opłaty sieciowej stałej i opłaty sieciowej zmiennej\n"
        " G11 0,2000 8,00 10,00\n"
        " G12 0,3000 0,1000 8,00 10,00\n"
        " 0,20001\n G12as 0,2000 8,00 10,00\n 0,10002\n"
        " G12w 0,3000 0,1000 8,00 10,00\n"
        " G13 0,2000 0,3000 0,1000 8,00 10,00\n" + G12AS + "7.3.\n"
        "Stawki opłat dla grupy taryfowej G13s\n"
        " G13s (lato, dzień roboczy1) 0,1000 0,3000 0,2000\n"
        " G13s (lato, dzień wolny2) 0,1000 0,3000 0,2000\n"
        " G13s (zima, dzień roboczy1) 0,2000 0,3000 0,1000\n"
        " G13s (zima, dzień wolny2) 0,2000 0,3000 0,1000\n" + G13S +
        "Stawki opłat dla grupy taryfowej G14dynamic\n")


class AnnualVerifier(unittest.TestCase):
    def setUp(self):
        # Synthetic fingerprints isolate parsing and fail-closed checks. The
        # production fingerprint is independently compared to the real 2027 extract.
        for namespace,name,value in ((VERIFIER.CAL,"ANNUAL_DOCUMENT_FINGERPRINT",VERIFIER.fingerprint(QUAL)),
                           (VERIFIER,"G12AS_POLICY_HASH",VERIFIER.fingerprint(G12AS)),
                           (VERIFIER,"G13S_POLICY_HASH",VERIFIER.fingerprint(G13S))):
            mock=patch.object(namespace,name,value); mock.start(); self.addCleanup(mock.stop)

    def verify(self, text=TEXT, year=2028, today=NOW):
        return VERIFIER.verify_document(text,PDF,URL,year,today)

    def test_explicit_decision_calendar_and_relative_zones(self):
        record=self.verify()
        self.assertEqual(record["year"],2028)
        self.assertEqual(record["published_on"],"2027-12-17")
        self.assertEqual(record["verified_on"],NOW.isoformat())
        self.assertEqual(record["decision"],"DRE.WRE.4211.999.2027.TEST")
        self.assertEqual(record["source_url"],URL)
        self.assertNotIn("rates",record)
        # A purely monetary change which keeps the established ordering is fine.
        changed=self.verify(TEXT.replace("G12 0,3000 0,1000","G12 0,4000 0,0500"))
        self.assertEqual(changed,record)

    def test_rejects_changed_time_ordering_terms_and_unknown_layout(self):
        mutations=(TEXT.replace("07:00 13:00","06:00 13:00"),
              TEXT.replace("G12 0,3000 0,1000","G12 0,0500 0,1000"),
              TEXT.replace("G12 0,3000 0,1000","G12 0,3000 0,1000 0,01000"),
              TEXT.replace("G13s (zima, dzień wolny2) 0,2000 0,3000 0,1000",
                           "G13s (zima, dzień wolny2) 0,0100 0,3000 0,1000"),
              TEXT.replace("Synthetic volume condition.","Changed volume condition."),
              TEXT.replace("Synthetic free day condition.","Changed free day condition."),
              TEXT.replace("od dnia 1 stycznia 2028","od dnia 2 stycznia 2028"),
              TEXT.replace("TAURON Dystrybucja S.A. na rok 2028","TAURON Dystrybucja S.A. na rok 2029"),
              TEXT.replace("17 grudnia 2027","17 grudnia 2026"),
              TEXT.replace("G12w 0,3000","G12w NOT_DECIMAL"),
              TEXT.replace("Warunki stosowania Taryfy","") )
        for text in mutations:
            with self.subTest(text=text[:130]):
                with self.assertRaises(ValueError):
                    self.verify(text)
        with self.assertRaises(ValueError):
            self.verify(today=date(2027,12,16))

    def test_official_link_required_and_ambiguous_links_rejected(self):
        label="Wyciąg z Taryfy dla grupy taryfowej G na rok 2028"
        link=f'<a href="{URL}">{label}</a>'
        self.assertEqual(VERIFIER.official_extract_url(link,2028),URL)
        self.assertIsNone(VERIFIER.official_extract_url(link,2029))
        for html in (f'<a href="https://evil.test/test-2028.pdf">{label}</a>',
                     link+f'<a href="{URL.replace("test-","other-")}">{label}</a>'):
            with self.assertRaises(ValueError):
                VERIFIER.official_extract_url(html,2028)

    def test_missing_document_does_not_invent_and_verified_record_appends(self):
        blank=VERIFIER.CAL.annual_manifest(NOW)
        class Manifest:
            def read_bytes(self):
                import json
                return json.dumps(blank).encode()
        with patch.object(VERIFIER,"MANIFEST", Manifest()):
            self.assertIsNone(VERIFIER.run(NOW,fetcher=lambda *_:b"no official document"))
            with self.assertRaises(ValueError):
                VERIFIER.run(date(2028,1,1),fetcher=lambda *_:b"no official document")
            link=(f'<a href="{URL}">Wyciąg z Taryfy dla grupy taryfowej G na rok 2028</a>').encode()
            result=VERIFIER.run(NOW,fetcher=lambda url,_:link if url==VERIFIER.CAL.ANNUAL_OFFICIAL_PAGE else PDF,
                               converter=lambda _:TEXT)
            self.assertEqual(result["years"],[self.verify()])
            self.assertEqual(blank["years"],[])
