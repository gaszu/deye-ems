"""Click through the real preview panel and admin handler with synthetic devices."""
import asyncio
from functools import partial
from http.server import ThreadingHTTPServer
import os
import sys
from threading import Thread
from unittest.mock import patch

from playwright.sync_api import sync_playwright
from capture_gallery import (
    PreviewHandler, ROOT, open_page, tab, verify_button_style, verify_section_headers,
)

sys.path.insert(0, str(ROOT / "tests"))
from test_top_balance_cvl import fixture, registry, cvl, confirm_raise


def check(browser, port, scheme, w, loop):
    def run(coro):
        return asyncio.run_coroutine_threadsafe(coro, loop).result(10)

    api=run(fixture(pack=w!=412))
    p=open_page(browser, port, w, scheme=scheme)
    p.set_default_timeout(6000)
    def call(msg):
        msg.pop('type',None)
        d=run(api.send(**msg))
        return dict(mode=api.h.co.mode,modules=api.h.co.top_balance_modules,data={k:d[k] for k in ('cvl','top_balance_request','top_balance','control') if k in d})
    p.expose_function("sendTest",call)
    p.evaluate("""async ()=>{const old=previewHass.callWS;previewHass.callWS=async m=>{
        if(m.type==='deye_ems/status'||m.type==='deye_ems/command'){
                const live=await sendTest(m);return {...example,mode:live.mode,top_balance_modules:live.modules,data:{...example.data,...live.data}}}
        return old.call(previewHass,m)};previewPanel.hass={...previewHass};await previewPanel.refresh()}""")
    tab(p,'balance')
    p.locator('#toggle-cvl').click()
    p.locator('[data-cvl=mode]').select_option(api.config['mode'])
    for k,v in api.config.items():
        if k not in ['mode','guards']:p.locator('[data-cvl="'+k+'"]').fill(str(v))
    for i,row in enumerate(api.config['guards']):
        for k,v in row.items():p.locator(f'[data-cvl="{i}.{k}"]').fill(str(v))
    p.mouse.move(1,1)
    verify_section_headers(p)
    verify_button_style(p)
    assert p.evaluate("()=>document.documentElement.scrollWidth<=innerWidth && previewPanel.shadowRoot.querySelector('main').scrollWidth<=innerWidth+1")
    p.locator('#save-cvl').click()
    p.wait_for_function("previewPanel.payload.data.cvl?.config?.write")
    api.h.active()
    p.evaluate('previewPanel.refresh()')
    p.locator('#top-balance').click()
    p.wait_for_function("previewPanel.payload.data.top_balance_request")
    run(api.host.drain())
    run(confirm_raise(api))
    p.evaluate('previewPanel.refresh()')
    p.wait_for_function("previewPanel.payload.data.cvl.phase==='active'")
    p.locator('#top-balance').click()
    p.wait_for_function("previewPanel.payload.data.cvl.phase==='restore'")
    assert api.writes==[api.target,api.original],api.writes
    print(scheme,w,api.writes,'PASS',flush=True)
    p.close()


def main():
    handler = partial(PreviewHandler, directory=ROOT)
    loop = asyncio.new_event_loop()
    worker = Thread(target=loop.run_forever, daemon=True)
    worker.start()
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        try:
            with patch.object(cvl, "identity", registry), sync_playwright() as pw:
                browser = pw.chromium.launch(executable_path=os.getenv("EMS_CHROMIUM_EXECUTABLE"))
                for scheme in ("technical", "royal"):
                    for width in (1200, 412, 320):
                        check(browser, server.server_port, scheme, width, loop)
                browser.close()
        finally:
            server.shutdown()
            loop.call_soon_threadsafe(loop.stop)
            worker.join()
            loop.close()


if __name__ == "__main__":
    main()
