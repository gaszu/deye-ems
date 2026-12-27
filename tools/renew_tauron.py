#!/usr/bin/env python3
"""Conservative official-source renewal of unchanged TAURON operating rules.

Only this repo-side script reads PDFs. A changed/ambiguous document stops the
job, leaving the last verified calendar intact; it never guesses a tariff.
"""
from datetime import date
from decimal import Decimal
from hashlib import sha256
from html.parser import HTMLParser
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import tempfile
import unicodedata
from urllib.parse import urljoin
from urllib.request import HTTPRedirectHandler, Request, build_opener

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "tariffs/tauron_annual_updates.json"
CALENDAR_PATH = ROOT / "custom_components/deye_ems/tariff_calendar.py"
SPEC = importlib.util.spec_from_file_location("annual_calendar", CALENDAR_PATH)
CAL = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CAL)
# The extract's special-rate eligibility and day definitions must not change.
G12AS_POLICY_HASH = "b646f13fe5030977c12e1951bd8fcc099b3528d78d797840e60987e70d8ff1a0"
G13S_POLICY_HASH = "bf42642662a778fdc68e6264fee738b332407cc9848e2a99d564c0b0258adcdb"
MONTHS = {m: i for i, m in enumerate(("stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca",
    "lipca", "sierpnia", "września", "października", "listopada", "grudnia"), 1)}


def compact(text):
    return "".join(unicodedata.normalize("NFKC", text).split()).casefold()


def fingerprint(text):
    return sha256(compact(text).encode()).hexdigest()


def tail_once(text, first):
    if text.count(first) != 1:
        raise ValueError(f"Nie rozpoznano jednoznacznego nagłówka: {first}")
    return text[text.index(first):]


def extract_once(text, first, last):
    if text.count(first) != 1:
        raise ValueError(f"Nie rozpoznano jednoznacznego nagłówka: {first}")
    begin = text.index(first)
    if text[begin:].count(last) != 1:
        raise ValueError(f"Nie rozpoznano jednoznacznego końca sekcji: {last}")
    return text[begin:text.index(last, begin)]


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.current = None

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.current = [dict(attrs).get("href", ""), []]

    def handle_data(self, data):
        if self.current is not None:
            self.current[1].append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self.current is not None:
            self.links.append((self.current[0], " ".join(self.current[1])))
            self.current = None


def official_extract_url(html, year):
    parser = Links()
    parser.feed(html)
    label = compact(f"Wyciąg z Taryfy dla grupy taryfowej G na rok {year}")
    urls = {CAL.annual_source_url(urljoin(CAL.ANNUAL_OFFICIAL_PAGE, href), year)
            for href, name in parser.links if compact(name) == label}
    if len(urls) > 1:
        raise ValueError("Niejednoznaczny oficjalny wyciąg TAURON")
    return next(iter(urls), None)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def fetch(url, limit):
    # The only targets are a fixed official page and its validated same-host
    # PDF link. An injected link/redirect never becomes a network destination.
    if url != CAL.ANNUAL_OFFICIAL_PAGE and not url.startswith("https://www.tauron-dystrybucja.pl/-/media/offer-documents/dystrybucja/"):
        raise ValueError("Niedozwolony adres źródła")
    request = Request(url, headers={"User-Agent": "Deye-EMS annual tariff verification"})
    with build_opener(NoRedirect()).open(request, timeout=30) as reply:
        if reply.status != 200:
            raise ValueError("Brak odpowiedzi oficjalnego źródła")
        result = reply.read(limit + 1)
    if len(result) > limit:
        raise ValueError("Oficjalny dokument przekracza limit rozmiaru")
    return result


def pdf_layout(pdf):
    if not pdf.startswith(b"%PDF-"):
        raise ValueError("Oficjalny link nie zwraca PDF")
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / "tariff.pdf"
        path.write_bytes(pdf)
        result = subprocess.run(["pdftotext", "-layout", str(path), "-"],
                                capture_output=True, check=True, timeout=30)
    if len(result.stdout) > 200000:
        raise ValueError("Tekst oficjalnego dokumentu przekracza limit")
    return result.stdout.decode("utf-8", errors="strict")


def rates_for(table, label, count, *, fixed=2):
    rows = re.findall(r"(?m)^\s*" + re.escape(label) + r"[ \t]+([^\n]+)$", table)
    if len(rows) != 1:
        raise ValueError(f"Nie rozpoznano jednoznacznej tabeli: {label}")
    parts = rows[0].split()
    if (len(parts) != count + fixed
            or any(not re.fullmatch(r"\d+,\d{4}", value) for value in parts[:count])
            or any(not re.fullmatch(r"\d+,\d{2}", value) for value in parts[count:])):
        raise ValueError(f"Niejednoznaczne strefy/stawki: {label}")
    money = [Decimal(value.replace(",", ".")) for value in parts[:count]]
    if any(value <= 0 for value in money):
        raise ValueError(f"Niejednoznaczne strefy/stawki: {label}")
    return money


def verify_rate_order(text):
    """Check only ordinal preferences in settings; never export prices to HA."""
    table = extract_once(text, "Tabele stawek opłaty sieciowej stałej i opłaty sieciowej zmiennej", "7.3.")
    rates_for(table, "G11", 1)
    for plan in ("G12", "G12w"):
        day, night = rates_for(table, plan, 2)
        if not night < day:
            raise ValueError(f"Zmiana kolejności stref {plan}")
    morning, evening, other = rates_for(table, "G13", 3)
    if not other < morning < evening:
        raise ValueError("Zmiana kolejności stref G13")
    # Footnote digits 1 and 2 label the two G12as night rates. Match the
    # whole three-line row; a changed PDF representation is reviewed, not guessed.
    values = re.findall(r"(?m)^[ \t]+(\d+,\d{4})1[ \t]*\n[ \t]+G12as[ \t]+(\d+,\d{4})[ \t]+\d+,\d{2}[ \t]+\d+,\d{2}[ \t]*\n[ \t]+(\d+,\d{4})2[ \t]*$", table)
    if len(values) != 1:
        raise ValueError("Niejednoznaczna tabela G12as")
    normal_night, day, extra_night = (Decimal(v.replace(",", ".")) for v in values[0])
    if not 0 < extra_night < normal_night == day:
        raise ValueError("Zmiana kolejności stref G12as")
    if fingerprint(tail_once(table, "1 – Stawka opłaty stosowana")) != G12AS_POLICY_HASH:
        raise ValueError("Zmiana warunku G12as")
    g13s = extract_once(text, "Stawki opłat dla grupy taryfowej G13s", "Stawki opłat dla grupy taryfowej G14dynamic")
    for season in ("lato", "zima"):
        for kind, footnote in (("roboczy", 1), ("wolny", 2)):
            offpeak, peak, night = rates_for(g13s, f"G13s ({season}, dzień {kind}{footnote})", 3, fixed=0)
            if not (offpeak < night < peak if season == "lato" else night < offpeak < peak):
                raise ValueError("Zmiana kolejności stref G13s")
    if fingerprint(tail_once(g13s, "1 – Przez dzień roboczy")) != G13S_POLICY_HASH:
        raise ValueError("Zmiana definicji dni G13s")


def verify_document(text, pdf, url, year, today):
    """Accept only the official full-year extract and exactly reviewed rules."""
    CAL.annual_source_url(url, year)
    # Anchor approval and effective dates to the extract header, not its URL or
    # a price table's title (which can contain a typographical error).
    header = text.split("1.2.", 1)[0]
    if compact(f"TAURON Dystrybucja S.A. na rok {year}") not in compact(header):
        raise ValueError("Niewłaściwy rok dokumentu TAURON")
    header = " ".join(header.split())
    approval = re.findall(r"z dnia (\d{1,2}) ([a-ząćęłńóśźż]+) (\d{4}) r\. nr (DRE\.WRE\.4211\.[0-9.]+\.[0-9]{4}\.[A-Za-z0-9]+) i obowiązuje od dnia 1 stycznia (\d{4}) roku", header)
    if len(approval) != 1:
        raise ValueError("Brak jednoznacznej decyzji URE i daty obowiązywania")
    day, month, published_year, decision, effective = approval[0]
    if int(effective) != year or int(published_year) != year - 1 or month not in MONTHS:
        raise ValueError("Decyzja URE nie dotyczy pełnego kolejnego roku")
    published = date(int(published_year), MONTHS[month], int(day))
    if published > today:
        raise ValueError("Decyzja URE z przyszłości")
    # Preserve the table's reading order. Remove only the publisher's repeated
    # footer and typography whitespace, not policy text or time values.
    body = re.sub(r"^Wyciąg z taryfy.*$", "", text, flags=re.M | re.I)
    body = re.sub(r"^z odbiorcami zakwalifikowanymi.*Strona \d+ z \d+\s*$", "", body, flags=re.M | re.I)
    block = extract_once(body, "Warunki stosowania Taryfy", "SZCZEGÓŁOWE ZASADY ROZLICZEŃ USŁUG DYSTRYBUCJI")
    if fingerprint(block) != CAL.ANNUAL_DOCUMENT_FINGERPRINT:
        raise ValueError("Zmieniona lub nieczytelna tabela stref/warunków. Wymagana weryfikacja nowej taryfy i wydanie EMS.")
    verify_rate_order(body)
    return {"year": year, "published_on": published.isoformat(), "verified_on": today.isoformat(),
            "decision": decision, "source_url": url, "source_sha256": sha256(pdf).hexdigest()}


def run(today, *, fetcher=fetch, converter=pdf_layout):
    manifest = CAL.validate_annual_manifest(CAL.parse_annual_json(MANIFEST.read_bytes()), today)
    records = manifest["years"]
    last_year = records[-1]["year"] if records else CAL.ANNUAL_BASE_YEAR
    if last_year >= today.year + 1:
        return None  # Next year already covered; no unnecessary PDF or HTML traffic.
    html = fetcher(CAL.ANNUAL_OFFICIAL_PAGE, 4_000_000).decode("utf-8", errors="strict")
    for year in range(last_year + 1, today.year + 2):
        url = official_extract_url(html, year)
        if url is None:
            if year <= today.year:
                raise ValueError(f"Brak zweryfikowanego dokumentu TAURON {year}")
            print(f"Oczekiwanie na oficjalny dokument TAURON {year}.")
            break
        pdf = fetcher(url, 10_000_000)
        records.append(verify_document(converter(pdf), pdf, url, year, today))
        print(f"Zweryfikowano TAURON {year}: identyczne reguły i kolejność stref.")
    if not records or records[-1]["year"] == last_year:
        return None
    # Entire chain is verified before the workflow changes a single tracked byte.
    return CAL.annual_manifest(today, records)


if __name__ == "__main__":
    candidate = run(date.today())
    if candidate is not None:
        MANIFEST.write_text(json.dumps(candidate, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
