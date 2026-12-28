"""Offline responsive GASZU Royal browser checks; no live Home Assistant access."""
import argparse
import os
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright
import capture_gallery as g


def verify(browser, port, width, output):
    page = g.open_page(browser, port, width, "", 1100, scheme="royal")
    try:
        # Keep the existing action/header/chart tests across every view.
        for name in ("overview", "meters", "balance", "forecast", "tariff", "seasons", "settings", "diagnostics"):
            g.tab(page, name)
            g.verify_button_style(page)
            g.verify_section_headers(page)
            assert page.locator("main").evaluate("el=>el.scrollWidth<=el.clientWidth+1"), (width, name)
        # Exercise the actual phase tiles in both topologies at each width.
        g.tab(page, "meters")
        page.evaluate("""()=>{Object.assign(example.data.inputs,{topology:"load_only",raw_load_power:2800,
          raw_load_l1_power:1200,raw_load_l2_power:1600,raw_load_l3_power:0,telemetry_valid:true});
          example.options.topology="load_only";previewPanel.refresh()}""")
        load=page.locator(".meter-tile").filter(has=page.get_by_role("heading",name="Dom · LOAD",exact=True))
        assert load.locator(".meter-phases dt").all_text_contents()==["L1","L2","L3"]
        assert ["1,2","1,6","0"]==[v.split()[0] for v in load.locator(".meter-phases dd").all_text_contents()]
        assert load.evaluate("el=>el.scrollWidth<=el.clientWidth+1")
        if output:
            page.evaluate('document.querySelector(".demo").style.display="none"')
            page.screenshot(path=output/f"meter-load-{width}.png", animations="disabled", full_page=True)
        page.evaluate("""()=>{example.data.inputs.raw_load_l2_power=null;previewPanel.refresh()}""")
        assert "Brak odczytu" in load.locator(".meter-phases dd").nth(1).inner_text()
        page.evaluate("""()=>{Object.assign(example.data.inputs,{topology:"load_with_external_ct",outside_power_valid:true,
          load_power:4800,load_l1_power:2100,load_l2_power:2200,load_l3_power:500});
          example.options.topology="load_with_external_ct";previewPanel.refresh()}""")
        house=page.locator(".meter-tile").filter(has=page.get_by_role("heading",name="Dom · łącznie",exact=True))
        assert ["2,1","2,2","0,5"]==[v.split()[0] for v in house.locator(".meter-phases dd").all_text_contents()]
        assert house.evaluate("el=>el.scrollWidth<=el.clientWidth+1")
        g.tab(page, "overview")

        def edge(name, direction):
            selector = ".gaszu-wires-desktop " if width > 850 else ".gaszu-wires-mobile "
            return page.locator(selector+f'[data-gaszu-edge="{name}"][data-direction="{direction}"]')

        # Use the repository's synthetic telemetry, not a deployment snapshot.
        page.evaluate("""()=>{Object.assign(example.data.inputs,{topology:"load_only",inverter_work_mode:"Zero Export To Load",
          grid_power:4600,grid_port_power:4600,raw_load_power:2800,load_power:2800,battery_power:-1200,soc:64,soc_valid:true,voltage:52.55,telemetry_valid:true});
          example.options.topology="load_only";example.data.pv_observation={actual_kw:null,last_kw:0,
          last_at:new Date(Date.now()-120000).toISOString(),expected_p10_kw:0,expected_kw:0,night:true};previewPanel.refresh()}""")
        for name, direction in (("pv", "historical"), ("grid", "forward"), ("battery", "forward")):
            edge(name, direction).wait_for(state="attached")
        assert page.locator(".ems-brand img").evaluate("el=>el.complete&&el.naturalWidth>0")
        assert page.locator(".gaszu-flow-grid").evaluate("el=>el.getBoundingClientRect().right<=innerWidth+1")
        if output:
            page.evaluate('document.querySelector(".demo").style.display="none"')
            page.screenshot(path=output/f"royal-load-{width}.png", animations="disabled", full_page=True)
        page.evaluate("""()=>{Object.assign(example.data.inputs,{topology:"load_with_external_ct",grid_power:0,
          grid_port_power:-2000,outside_load_w:2000,outside_power_valid:true,load_power:5000,raw_load_power:3000,
          telemetry_valid:true,inverter_work_mode:"Zero Export To CT"});example.options.topology="load_with_external_ct";previewPanel.refresh()}""")
        page.locator('.gaszu-flow-grid[data-gaszu-topology="ct"]').wait_for()
        for name, direction in (("ct", "idle"), ("grid", "reverse"), ("outside", "forward")):
            edge(name, direction).wait_for(state="attached")
        if output:
            page.screenshot(path=output/f"royal-ct-{width}.png", animations="disabled", full_page=True)
        # Re-render using fresh, reversed signed values; genuine zero is idle.
        page.evaluate("""()=>{example.data.inputs.grid_power=3500;example.data.inputs.grid_port_power=1500;
          example.data.inputs.battery_power=900;example.data.pv_observation={actual_kw:2.5,expected_p10_kw:2,expected_kw:3};previewPanel.refresh()}""")
        for name, direction in (("grid", "forward"), ("battery", "reverse"), ("pv", "forward")):
            edge(name, direction).wait_for(state="attached")
        print("Eight tabs and both live flow topologies verified at", width, flush=True)
    finally:
        page.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, help="Optional review images outside the release gallery")
    args = parser.parse_args()
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(g.PreviewHandler, directory=g.ROOT))
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as pw:
            executable = os.environ.get("EMS_CHROMIUM_EXECUTABLE")
            browser = pw.chromium.launch(**({"executable_path": executable, "args": ["--no-sandbox","--disable-dev-shm-usage","--no-zygote"]} if executable else {}))
            try:
                for width in (1200, 412, 320):
                    verify(browser, server.server_port, width, args.out)
            finally:
                browser.close()
    finally:
        server.shutdown()


if __name__ == "__main__":
    main()
