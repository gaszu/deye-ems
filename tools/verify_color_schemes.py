"""Switch both palettes in the offline panel and verify all eight views."""
import os
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright
import capture_gallery as g


def verify(browser, port, width, out):
    page = g.open_page(browser, port, width, height=1000, scheme="royal")
    try:
        page.evaluate('document.querySelector(".demo").style.display="none"')
        def scheme():
            return page.evaluate("previewPanel.getAttribute('data-ems-color-scheme')")
        def palette():
            return page.evaluate("""()=>{const r=previewPanel.shadowRoot, h=getComputedStyle(previewPanel), c=getComputedStyle(r.querySelector('.gaszu-node'));
            return [h.backgroundColor,h.backgroundImage,c.backgroundColor,r.querySelector('.ems-brand img').getAttribute('src')]}""")
        def verify_update_notice():
            # A generic legend rule used to mask the Marketplace Info color.
            page.evaluate("()=>{previewPanel.storeSyncStatus='checking';previewPanel.render()}")
            page.mouse.move(1,1)
            assert page.locator('[data-store-info]').count()
            g.verify_button_style(page)
            page.evaluate("()=>{previewPanel.storeSyncStatus=null;previewPanel.render()}")
        g.tab(page,'overview')
        assert scheme()=='royal'
        royal=palette()
        assert royal[0]=='rgb(9, 18, 16)',royal
        assert royal[2]=='rgb(25, 75, 56)',royal
        assert page.locator('.ems-brand img').evaluate('el=>el.complete&&el.naturalWidth>0')
        if width in (1200,412):
            page.screenshot(path=out/f'Royal-{width}.png',animations='disabled')
        g.tab(page,'settings')
        verify_update_notice()
        mode=page.evaluate('example.mode')
        page.locator('#color-scheme-technical').check()
        page.locator('#color-scheme-save').click()
        page.wait_for_function("previewPanel.getAttribute('data-ems-color-scheme')==='technical'")
        assert page.evaluate('example.mode')==mode
        verify_update_notice()
        assert page.locator('#color-scheme-technical').is_checked()
        if width==1200:
            page.screenshot(path=out/'Wybor-kolorystyki.png',animations='disabled')
        for name in ('overview','meters','balance','forecast','tariff','seasons','settings','diagnostics'):
            g.tab(page,name)
            g.verify_button_style(page)
            g.verify_section_headers(page)
            assert page.locator('main').evaluate('el=>el.scrollWidth<=el.clientWidth+1'),(width,name)
            assert scheme()=='technical'
        g.tab(page,'overview')
        technical=palette()
        assert technical[0]!='rgb(9, 18, 16)' and technical[2]=='rgb(40, 78, 152)',technical
        assert technical[3]==royal[3]
        if width in (1200,412):
            page.screenshot(path=out/f'Techniczny-{width}.png',animations='disabled')
        g.tab(page,'settings')
        page.locator('#color-scheme-royal').check()
        page.locator('#color-scheme-save').click()
        page.wait_for_function("previewPanel.getAttribute('data-ems-color-scheme')==='royal'")
        assert page.evaluate('example.mode')==mode
        g.tab(page,'overview')
        assert palette()==royal
        print(width,royal,technical,flush=True)
    finally: page.close()

if __name__=='__main__':
    out=g.ROOT/'theme-previews';out.mkdir(exist_ok=True)
    server=ThreadingHTTPServer(('127.0.0.1',0),partial(g.PreviewHandler,directory=g.ROOT))
    Thread(target=server.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as pw:
            executable=os.environ.get('EMS_CHROMIUM_EXECUTABLE')
            browser=pw.chromium.launch(**({'executable_path':executable,'args':['--no-sandbox','--disable-dev-shm-usage','--no-zygote']} if executable else {}))
            try:
                for width in (1200,412,320):verify(browser,server.server_port,width,out)
            finally:browser.close()
    finally:server.shutdown()
