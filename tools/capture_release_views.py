"""Capture both EMS palettes from the offline panel; no HA credentials or network data."""
from functools import partial
from http.server import ThreadingHTTPServer
from capture_gallery import PreviewHandler
import json
import os
from pathlib import Path
from threading import Thread
import zipfile

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
VERSION = json.loads((ROOT / "custom_components/deye_ems/manifest.json").read_text())["version"]
SECTIONS = ("overview", "meters", "balance", "forecast", "tariff", "seasons", "settings", "diagnostics")
OUTPUT = ROOT / "dist" / f"ems-screenshots-{VERSION}"
OUTPUT.mkdir(parents=True, exist_ok=True)
server = ThreadingHTTPServer(("127.0.0.1", 0), partial(PreviewHandler, directory=ROOT))
Thread(target=server.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{server.server_port}/preview/?styl=techniczny&sezony=zima&diagnostyka=zatrzymanie&planista=48h"

try:
    with sync_playwright() as pw:
        executable = os.environ.get("EMS_CHROMIUM_EXECUTABLE")
        browser = pw.chromium.launch(**({"executable_path": executable, "args": ["--no-sandbox", "--disable-dev-shm-usage", "--no-zygote"]} if executable else {}))
        for width, label in ((1200, "desktop"), (412, "telefon"), (320, "waski-telefon")):
            page = browser.new_page(viewport={"width": width, "height": 1050}, device_scale_factor=1)
            page.goto(url)
            page.locator('[data-panel-section="ems-overview"]').first.wait_for()
            page.locator("#preview-theme-mode").select_option("dark")
            page.locator(".ems-brand img").evaluate("el=>el.decode()")
            for section in SECTIONS:
                tab = page.locator(f'.ems-dashboard-links [data-panel-section="ems-{section}"]')
                tab.click()
                page.locator(f'main[data-ems-section="ems-{section}"]').wait_for()
                if section == "tariff":
                    assert not page.locator("#tariff-open").is_visible()
                elif section == "settings":
                    assert page.locator("#tariff-open").is_visible()
                elif section == "seasons":
                    assert page.locator(".season-chart").is_visible()
                    assert page.locator(".season-completeness").is_visible()
                elif section == "forecast":
                    assert page.locator(".model-p10").is_visible()
                    assert page.locator(".model-p50").is_visible()
                    assert page.locator(".model-target-grid").is_visible()
                elif section == "diagnostics":
                    assert page.locator(".ems-dashboard-links [data-panel-section]").last.get_attribute("data-panel-section") == "ems-diagnostics"
                page.screenshot(path=OUTPUT / f"{section}-{label}.png")
                if section == "forecast":
                    page.locator(".model-chart").screenshot(path=OUTPUT / f"planista-soc-{label}.png")
                    page.locator(".model-target-grid").screenshot(path=OUTPUT / f"planista-cele-{label}.png")
                if section == "seasons":
                    page.locator(".season-chart").screenshot(path=OUTPUT / f"sezony-analiza-{label}.png")
                    page.locator(".season-completeness").screenshot(path=OUTPUT / f"sezony-retencja-{label}.png")
                if section == "diagnostics":
                    page.locator(".charge-stop-list").screenshot(path=OUTPUT / f"zatrzymanie-{label}.png")

            # Keep existing Royal filenames for compatibility and add all eight
            # Technical views using the same public settings path.
            page.locator('.ems-dashboard-links [data-panel-section="ems-settings"]').click()
            page.locator("#color-scheme-technical").check()
            page.locator("#color-scheme-save").click()
            page.wait_for_function("previewPanel.getAttribute('data-ems-color-scheme') === 'technical'")
            for section in SECTIONS:
                page.locator(f'.ems-dashboard-links [data-panel-section="ems-{section}"]').click()
                page.locator(f'main[data-ems-section="ems-{section}"]').wait_for()
                page.screenshot(path=OUTPUT / f"technical-{section}-{label}.png")
            page.close()
        browser.close()
    with zipfile.ZipFile(ROOT / "dist" / f"ems-screenshots-{VERSION}.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(OUTPUT.glob("*.png")):
            archive.write(path, path.name)
finally:
    server.shutdown()
