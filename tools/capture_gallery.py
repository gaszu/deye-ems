"""Render current public gallery and verify actual responsive panel actions.

All data are synthetic. A fixed Warsaw clock makes night/afternoon scenarios
reproducible; generated images are never copied from an older release.
"""
import hashlib
import json
import os
import sys
from datetime import datetime
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
VERSION=json.loads((ROOT/"custom_components/deye_ems/manifest.json").read_text())["version"]
TARGET=ROOT/"preview"/"screenshots"/VERSION/"technical"
TARGET.mkdir(parents=True,exist_ok=True)
# scenario | tab | query | action | heading | width
RAW="""bateria-yambms|settings||yambms_saved|Źródła danych|1200
bilans-zero-export-to-ct|meters||ct||1200
diagnostyka-baterii|diagnostics|||Diagnostyka pomiarów|1200
diagnostyka-ct-rozne-czasy|diagnostics|diagnostyka=ct-rozne-czasy||Diagnostyka pomiarów|1200
diagnostyka-grid|diagnostics|pomiary=grid||Diagnostyka pomiarów|1200
dostepna-moc-ladowania|overview|diagnostyka=moc-ladowania|||1200
edycja-encji|settings||edit_battery|Źródła danych|1200
falownik|settings|||Falownik i ograniczenia|1200
grid-ct|meters||ct||1200
grid-load|meters||||1200
komunikat|overview|ladowanie=pomiar|||1200
komunikaty|overview|komunikaty=top-balance|||1200
konfiguracja|settings|konfiguracja=blokada|||1200
koszty-taryf|tariff|koszt=auto||Oszczędność na G13|1200
symulacja-tou-wynik|tariff||tou_result|Wynik porównania|1200
symulacja-tou-wynik-telefon|tariff||tou_result|Wynik porównania|412
kreator-yambms|settings||yambms|Źródła danych|1200
kreator-zwiniety|settings||yambms_other|Źródła danych|1200
letni-plan|forecast|letni=plan|||1200
limit-soc|settings||limits|Magazyn energii|1200
niedobor-pv|forecast||pv-shortfall||1200
okno-taryfy|overview|komunikaty=otwarte-okno|||1200
plan-dolny-prog|forecast|plan=prog||Plan do 07:00|1200
plan-telefon|forecast|plan=noc||Plan do 07:00|412
plan|forecast|plan=noc||Plan do 07:00|1200
po-starcie|diagnostics|diagnostyka=po-starcie|||1200
podsumowanie-pv|overview||||1200
podsumowanie-telefon|overview||||412
podsumowanie|overview|top-balance=moduly|||1200
podsumowanie-ct|overview||ct||1200
podsumowanie-ct-telefon|overview||ct||412
podsumowanie-ct-waski-telefon|overview||ct||320
podsumowanie-waski-telefon|overview||||320
potwierdzenie-encji|settings||review_battery|Źródła danych|1200
prognoza-pv-noca|forecast||pv-shortfall-night||1200
przeplywy|forecast|planista=48h||Prognozowane przepływy energii · 24 h|1200
regulacja-ct|overview||ct|Regulacja prądu|1200
regulacja-ladowania|overview|||Regulacja prądu|1200
rezerwa-g12|forecast||g12|Dziś|1200
rezerwa-g12w|forecast||g12w|Dziś|1200
rezerwa-g13|forecast||g13|Dziś|1200
sezony-pv|seasons|sezony=adaptacja|||1200
sezony-telefon|seasons|sezony=zima|||412
sezony|seasons|sezony=zima|||1200
solar-sell|settings|konfiguracja=solar-sell|||1200
solcast|forecast|planista=48h||Solcast|1200
start-tou|overview|diagnostyka=tou|||1200
summary-lovelace|overview||lovelace||1200
taryfa|settings|||Taryfa energii|1200
time-of-use|settings|konfiguracja=tou|||1200
top-balance-hold|balance|top-balance=grid-hold|||1200
top-balance-start|balance|top-balance=start|||1200
top-balance-telefon|balance|top-balance=moduly|||412
top-balance|balance|top-balance=zakonczony|||1200
tou-invalid|overview|diagnostyka=tou-invalid|||1200
tou|diagnostics|tou=rozbieznosc||Plan wpisów TOU falownika|1200
tryby-falownika|diagnostics|diagnostyka=zatrzymanie-tryby||Zatrzymania doładowania|1200
uzgadnianie-top-balance|diagnostics|diagnostyka=uzgodnienie-top-balance|||1200
uzgadnianie-ustawien|diagnostics|diagnostyka=uzgodnienie|||1200
zatrzymanie-doladowania|diagnostics|diagnostyka=zatrzymanie||Zatrzymania doładowania|1200
zatrzymanie-odzyskane|diagnostics|diagnostyka=zatrzymanie-odzyskane||Zatrzymania doładowania|1200
zrodla-blad-encji|settings||bad_entity|Źródła danych|1200
zrodla-encje|settings||source_ids|Źródła danych|1200
zrodla-komunikaty|settings||missing_source|Źródła danych|1200
zrodla-pelna-edycja|settings||all_sources|Źródła danych|1200
zrodla-pv|settings||solar|Źródła danych|1200
zrodla-telefon|settings|||Źródła danych|412
zrodla|settings|||Źródła danych|1200
konfiguracja-wersja|settings|||Wersja i aktualizacje|1200
konfiguracja-pomiar|settings|||Pomiar i sterowanie|1200
konfiguracja-solcast|settings|||Fotowoltaika i Solcast|1200
konfiguracja-odbiorniki|settings|||Dodatkowe źródła zużycia|1200
konfiguracja-limity|settings|||Limity ładowania i parametry falownika|1200
konfiguracja-limity-telefon|settings|||Limity ładowania i parametry falownika|412
konfiguracja-limity-waski-telefon|settings|||Limity ładowania i parametry falownika|320
konfiguracja-wersja-telefon|settings|||Wersja i aktualizacje|412
planista-desktop|forecast|planista=48h|||1200
planista-telefon|forecast|planista=48h|||412
planista-waski-telefon|forecast|planista=48h|||320
kolorystyka-techniczny|overview||technical_overview||1200
kolorystyka-techniczny-telefon|overview||technical_overview||412
kolorystyka-ustawienia|settings|||Kolorystyka EMS|1200
g11-harmonogram|g11|g11=harmonogram||Harmonogram G11 / UPS|1200
g11-harmonogram-telefon|g11|g11=harmonogram||Harmonogram G11 / UPS|412"""
SPECS={name:(tab,query,action,heading,int(width)) for name,tab,query,action,heading,width in (line.split("|") for line in RAW.splitlines())}

class PreviewHandler(SimpleHTTPRequestHandler):
    def do_GET(self):
        asset=self.path.split("?",1)[0]
        if asset in ("/deye_ems_static/appearance.css","/deye_ems_static/gaszu-mark.svg"):
            self.path="/custom_components/deye_ems/frontend/"+asset.rsplit("/",1)[1]
        super().do_GET()
    def log_message(self,*_): pass

def click_panel(page, selector):
    """Scroll like a user: an on-screen target behind the sticky status bar is not clickable."""
    target=page.locator(selector)
    target.wait_for(state="visible")
    target.evaluate("""el=>{const box=el.getBoundingClientRect(),root=el.getRootNode(),controls=root.querySelector('.ems-controls'),top=controls?.getBoundingClientRect().bottom??56;
        if(box.top<top+12||box.bottom>innerHeight-12)window.scrollBy(0,box.top-(top+Math.max(14,(innerHeight-top-box.height)/2)));}""")
    target.click()


def click_text(page,text):
    page.get_by_role("button",name=text,exact=True).filter(visible=True).first.click(timeout=5000)

def perform(page,action):
    if action in ("ct","g12","g12w","g13","pv-shortfall","pv-shortfall-night"):
        selector,value=("#preview-topology","load_with_external_ct") if action=="ct" else (("#preview-quality",action) if action.startswith("pv-") else ("#preview-schedule",action))
        page.locator(selector).select_option(value)
    elif action=="technical_overview":
        tab(page,"settings")
        page.locator("#color-scheme-technical").check()
        page.locator("#color-scheme-save").click()
        page.wait_for_function("previewPanel.getAttribute('data-ems-color-scheme')==='technical'")
        tab(page,"overview")
    elif action=="tou_result":
        click_panel(page,"[data-sim-toggle]")
        page.evaluate("""()=>{const draft={};for(let i=0;i<6;i++)Object.assign(draft,{['t'+i]:String(i*4).padStart(2,'0')+':00',['m'+i]:'discharge',['s'+i]:'30',['a'+i]:''});previewPanel.simState.draft=draft;previewPanel.render();}""")
        click_panel(page,"#simulation-form [type=submit]")
        result=page.locator("[data-result]")
        page.wait_for_function("previewPanel.shadowRoot.querySelector('[data-result]')?.textContent.includes('Koszty po wyrównaniu')")
        assert "Uzupełnienie energii" in result.inner_text()
        assert "Szacowana oszczędność" in result.inner_text()
        assert result.evaluate("el=>getComputedStyle(el).whiteSpace==='pre-line' && el.scrollWidth<=el.clientWidth+1")
    elif action=="source_ids": page.locator("#source-identifiers").click()
    elif action=="solar": page.locator("#source-choice-solar").click()
    elif action=="missing_source":
        page.evaluate("()=>{example.options.inverter_phases=1;example.sources.voltage='sensor.demo_missing_voltage';previewPanel.refresh();}")
        page.locator("#source-identifiers").click()
    elif action=="limits":
        page.evaluate("()=>{example.options.winter_weather_soc_percent=100;example.options.grid_max_soc_percent=100;previewPanel.refresh();}")
    elif action=="all_sources": page.locator("#sources-open").click()
    elif action in ("edit_battery","review_battery","bad_entity"):
        page.locator('[data-edit-sources="battery"]').click()
        voltage=page.locator('[data-source-field="voltage"]')
        voltage.wait_for(timeout=5000)
        if action!="edit_battery":
            voltage.fill("sensor.deye_inverter_battery_voltage" if action=="review_battery" else "sensor.demo_nonexistent_voltage")
            click_text(page,"Sprawdź zmiany");page.wait_for_timeout(200)
            if action=="bad_entity": click_text(page,"Potwierdź i zapisz")
    elif action.startswith("yambms"):
        page.locator("#sources-profile").click()
        page.locator('[data-source-field="battery_source_profile"]').select_option("yambms")
        click_text(page,"Pokaż przypisania dla prefiksu")
        page.locator("#sources-other").wait_for(timeout=5000)
        if action=="yambms_other": page.locator("#sources-other-toggle").click()
        if action=="yambms_saved": click_text(page,"Zapisz profil i przypisania")
    elif action=="lovelace":
        page.evaluate("()=>{const card=document.createElement('deye-ems-dashboard-card');card.setConfig({type:'custom:deye-ems-dashboard-card',section:'overview'});document.getElementById('preview').replaceChildren(card);card.hass=previewHass;}")
        page.locator("deye-ems-dashboard-card").wait_for()

def verify_button_style(page):
    problems=page.evaluate("""() => {
      const root=previewPanel.shadowRoot,ref=root.querySelector('#mode');
      if(!ref||ref.disabled)return [];
      const selector=':is(button,.button-link):not([data-history-entity],.flow-hour,.ems-scroll-views,#ems-ha-menu,.ems-menu-toggle,.source-groups button,[data-dismiss-hardware-notice]):not(:disabled):not([aria-disabled=true])';
      const properties=['backgroundColor','backgroundImage','color','borderTopWidth','borderTopStyle','borderTopColor','borderRadius','fontSize','fontWeight','paddingTop','paddingRight','paddingBottom','paddingLeft','minHeight','lineHeight','boxShadow'];
      const expected=getComputedStyle(ref);
      const paletteErrors=[];
      const technical=previewPanel.getAttribute('data-ems-color-scheme')==='technical';
      const settingColor=technical?'rgb(255, 225, 138)':'rgb(231, 223, 199)';
      const actionText=technical?'rgb(255, 255, 255)':settingColor;
      const actionBackground=technical?'rgb(28, 68, 81)':'rgb(43, 46, 50)';
      const actionBorder=technical?'rgb(48, 209, 88)':'rgb(107, 109, 112)';
      if(expected.backgroundColor!==actionBackground||expected.color!==actionText||expected.borderTopColor!==actionBorder)
        paletteErrors.push({label:'main action palette',actual:[expected.backgroundColor,expected.color,expected.borderTopColor]});
      // Check real rendered values, not just the presence of CSS declarations.
      for(const [query,color] of [['.meter-good strong','rgb(181, 237, 156)'],
        ['.meter-target strong',settingColor],['.source-record code',settingColor],
        ['.balance-module-name',settingColor],['.panel-info-list .info-success b','rgb(181, 237, 156)']]){
        for(const element of root.querySelectorAll(query)){
          if(element.getClientRects().length&&getComputedStyle(element).visibility!=='hidden'&&getComputedStyle(element).color!==color)
            paletteErrors.push({label:query,actual:getComputedStyle(element).color,expected:color});
        }
      }
      // Include wizard notes, engine history and the separate update status.
      for(const el of root.querySelectorAll('.notice[data-severity],.ems-message[data-severity],.panel-info-list .info-message,.legend[data-store-info]')){
        const level=el.dataset.severity||'info', style=getComputedStyle(el);
        const colors={info:['rgb(105, 213, 165)','rgb(166, 243, 195)'],
          success:['rgb(128, 217, 130)','rgb(181, 237, 156)'],
          warning:[el.matches('.pv-observation')?'rgb(230, 199, 92)':'rgb(245, 174, 93)','rgb(255, 202, 145)'],
          error:['rgb(243, 124, 124)','rgb(255, 177, 177)']};
        const [accent,ink]=colors[level==='blocking'?'error':level];
        if(!el.matches('.legend')&&style.borderInlineStartColor!==accent)
          paletteErrors.push({label:level+' accent',actual:style.borderInlineStartColor,expected:accent});
        for(const part of [el,...el.querySelectorAll(level==='info'?'strong,b,span,small,.history-value':'.ems-severity-label')]){
          if(getComputedStyle(part).color!==ink)
            paletteErrors.push({label:level+' '+part.className,actual:getComputedStyle(part).color,expected:ink});
        }
      }
      const reserve=root.querySelector('#model-chart .model-reserve-line');
      const reserveKey=root.querySelector('.model-key .key-reserve');
      if(reserve&&reserve.getClientRects().length){
        if(!reserveKey||!reserveKey.getClientRects().length)paletteErrors.push({label:'missing reserve legend'});
        else{
          const line=getComputedStyle(reserve),swatch=getComputedStyle(reserveKey,'::before');
          if(line.stroke!==swatch.borderTopColor||swatch.borderTopStyle!=='dashed'||line.strokeDasharray==='none')
            paletteErrors.push({label:'reserve legend differs from dashed chart line',actual:[line.stroke,line.strokeDasharray,swatch.borderTopColor,swatch.borderTopStyle]});
        }
      }
      const visible=element=>element&&element.getClientRects().length&&getComputedStyle(element).visibility!=='hidden';
      function compareLine(lineSelector,keySelector,dashed){
        const line=root.querySelector(lineSelector),key=root.querySelector(keySelector);
        if(!visible(line))return;
        if(!visible(key)){paletteErrors.push({label:'missing chart legend',line:lineSelector});return;}
        const a=getComputedStyle(line),b=getComputedStyle(key,'::before');
        // Compare both hue and encoding, independent of the current UI palette.
        if(a.stroke!==b.borderTopColor||b.borderTopStyle!==(dashed?'dashed':'solid')||(a.strokeDasharray!=='none')!==dashed){
          paletteErrors.push({label:'chart legend mismatch',line:lineSelector,key:keySelector,actual:[a.stroke,a.strokeDasharray,b.borderTopColor,b.borderTopStyle]});
        }
      }
      compareLine('#model-chart .model-p50','.model-key .key-p50',false);
      compareLine('#model-chart .model-p10','.model-key .key-p10',true);
      compareLine('.tn-plot path.measured','.tn-key .measured-key',false);
      compareLine('.tn-plot path.predicted','.tn-key .predicted-key',true);
      compareLine('.tn-plot .tn-reserve-line','.tn-key .reserve-key',true);
      const target=root.querySelector('#model-chart .model-target-marker'),targetKey=root.querySelector('.model-key .key-target');
      if(visible(target)&&(!visible(targetKey)||getComputedStyle(target).fill!==getComputedStyle(targetKey,'::before').backgroundColor))
        paletteErrors.push({label:'model target marker differs from key'});
      for(const path of root.querySelectorAll('[data-flow-series]')){
        if(!visible(path))continue;
        const key=root.querySelector('[data-flow-key="'+path.dataset.flowSeries+'"]'),a=getComputedStyle(path),b=key&&getComputedStyle(key);
        if(!b||a.stroke!==b.borderTopColor||(a.strokeDasharray!=='none')!==(b.borderTopStyle==='dashed'))
          paletteErrors.push({label:'forecast flow legend mismatch',series:path.dataset.flowSeries});
      }
      for(const [sample,legend,property] of [['.season-bars .actual','.season-chart-legend .actual','backgroundColor'],
        ['.season-bars .p50','.season-chart-legend .p50','backgroundColor'],
        ['.season-bars .season-p10','.season-chart-legend .season-p10','backgroundColor'],
        ['.season-trend-line path','.season-chart-legend .season-trend-key','stroke']]){
        const mark=root.querySelector(sample),key=root.querySelector(legend);
        if(visible(mark)&&(!visible(key)||getComputedStyle(mark)[property]!==getComputedStyle(key).backgroundColor))
          paletteErrors.push({label:'season chart legend mismatch',series:sample});
      }
      for(const chart of root.querySelectorAll('.flow-chart,.model-chart,.tn-chart,.season-chart')){
        if(!visible(chart))continue;
        const bounds=chart.getBoundingClientRect();
        // Internal scrolling is allowed for 24 hourly data points / 42 days;
        // the entire section, its axes and legend must not push the page wide.
        if(bounds.left < -1 || bounds.right > innerWidth+1)
          paletteErrors.push({label:'chart overflows viewport',chart:chart.className,bounds:[bounds.left,bounds.right],viewport:innerWidth});
      }
      return paletteErrors.concat([...root.querySelectorAll(selector)].filter(el=>el.getClientRects().length&&getComputedStyle(el).visibility!=='hidden').flatMap(el=>{
        const actual=getComputedStyle(el),differences=properties.filter(key=>actual[key]!==expected[key]);
        return differences.length?[{label:(el.innerText||el.id||'').trim(),differences:differences.map(key=>[key,actual[key],expected[key]])}]:[];
      }));
    }""")
    assert not problems, problems

def verify_section_headers(page):
    problems=page.evaluate("""() => {
      const root=previewPanel.shadowRoot,errors=[];
      for(const row of root.querySelectorAll('.ems-section-heading')){
        if(!row.getClientRects().length)continue;
        const title=row.querySelector(':scope > h2,:scope > h3'),actions=row.querySelector(':scope > .ems-section-actions');
        if(!title||!actions)continue;
        const a=actions.getBoundingClientRect(),t=title.getBoundingClientRect(),r=row.getBoundingClientRect();
        if(a.left<t.right-1||Math.abs(a.right-r.right)>2||Math.abs((a.top+a.bottom-t.top-t.bottom)/2)>2||a.right>r.right+2)errors.push(title.textContent);
      }
      for(const ids of [['hardware-open','hardware-cancel'],['tariff-open','tariff-cancel'],['updates-check'],['topology-save'],['solcast-open','solcast-cancel'],['load-add'],['recalculate'],['top-balance'],['season-edit'],['season-retention-save']]){
        const button=ids.map(id=>root.getElementById(id)).find(el=>el&&el.getClientRects().length);
        if(button&&!button.closest('.ems-section-heading'))errors.push(button.id);
      }
      const cost=root.querySelector('button[form="tariff-cost-form"]');
      if(cost&&cost.getClientRects().length&&cost.form?.id!=='tariff-cost-form')errors.push('cost form association');
      return errors;
    }""")
    assert not problems, problems

def open_page(browser,port,width,query="",height=1050,*,scheme="technical"):
    page=browser.new_page(viewport={"width":width,"height":height},device_scale_factor=1,timezone_id="Europe/Warsaw")
    hour="02:15:00" if "plan=noc" in query else "18:00:00"
    page.clock.install(time=datetime.fromisoformat(f"2026-12-22T{hour}+01:00"))
    style="techniczny" if scheme=="technical" else "royal"
    page.goto(f"http://127.0.0.1:{port}/preview/?styl={style}&{query}")
    page.locator('[data-panel-section="ems-overview"]').first.wait_for(timeout=10000)
    page.locator("#preview-theme-mode").select_option("dark")
    page.wait_for_function("(expected)=>previewPanel.getAttribute('data-ems-color-scheme')===expected",arg=scheme)
    return page

def verify_technical_capture(page, name):
    """Check the rendered panel, not the URL or filename, before every capture."""
    host=page.locator("[data-ems-color-scheme]").filter(visible=True).first
    host.wait_for(state="visible")
    assert host.get_attribute("data-ems-color-scheme")=="technical", name
    palette=host.evaluate("el=>getComputedStyle(el).getPropertyValue('--gaszu-panel').trim()")
    assert palette=="#192d50", (name,palette)


def tab(page,name):
    page.locator(f'.ems-dashboard-links [data-panel-section="ems-{name}"]').click(timeout=5000)
    page.locator(f'main[data-ems-section="ems-{name}"]').wait_for()
    page.mouse.move(1,1)

def verify_tariff_periods(browser,port):
    """Check all rows through the auto-refresh and focused-form refresh paths."""
    for width in (1200,412,320):
        page=open_page(browser,port,width,"plan=noc",1200)
        try:
            tab(page,"forecast")
            for scheme in ("technical","royal"):
                page.evaluate("""async scheme=>{
                  example.appearance.color_scheme=scheme;
                  const now=Date.now(),iso=min=>new Date(now+min*60000).toISOString();
                  example.data.inputs.soc=62;
                  Object.assign(example.data.plan,{
                    quality:"valid",generated_at:iso(0),
                    soc_trace:[{at:iso(-60),soc:60},{at:iso(-45),soc:65},
                      {at:iso(-30),soc:55},{at:iso(-15),soc:60}],
                    rows:[
                      {timestamp:iso(0),end:iso(15),soc_percent:65,grid_charge_kw:1},
                      {timestamp:iso(15),end:iso(30),soc_percent:60,battery_discharge_kw:1},
                      {timestamp:iso(30),end:iso(45),soc_percent:64,pv_charge_kw:1},
                      {timestamp:iso(45),end:iso(60),soc_percent:64,grid_charge_kw:0,pv_charge_kw:0,battery_discharge_kw:0}
                    ]
                  });
                  await previewPanel.refresh();
                }""",scheme)
                assert page.evaluate("previewPanel.getAttribute('data-ems-color-scheme')")==scheme
                story=page.locator(".tn-story")
                def verify_rows():
                    assert story.locator("details, summary").count()==0
                    past=story.locator(":scope > div").nth(0).locator(".tn-row")
                    future=story.locator(":scope > div").nth(1).locator(".tn-row")
                    assert past.count()>=3 and future.count()==4,(width,scheme,past.count(),future.count())
                    for rows in (past,future):
                        assert rows.evaluate_all("nodes=>nodes.every(row=>row.getClientRects().length>0)")
                    assert page.locator("main").evaluate("el=>el.scrollWidth<=el.clientWidth+1"),(width,scheme)
                verify_rows()
                page.clock.run_for(6500)
                verify_rows()
                tab(page,"tariff")
                assert not story.is_visible()
                assert page.get_by_role("heading",name="Oszczędności dzięki EMS").is_visible()
                field=page.locator('#tariff-cost-form input[name="G11:flat"]')
                if not field.is_visible():
                    page.locator('[data-edit-tariff-rates]').click()
                field.focus()
                field.fill("0.987")
                page.clock.run_for(6500)
                assert field.input_value()=="0.987"
                assert field.evaluate("el=>el.getRootNode().activeElement===el")
                field.blur()
                tab(page,"forecast")
                verify_rows()
                print(f"Always-visible tariff periods: {scheme}, {width}px",flush=True)
        finally: page.close()


def verify_interactions(browser,port):
    for width in (1200,412,320):
        page=open_page(browser,port,width,"planista=48h",1200)
        try:
            for name in ("overview","meters","balance","forecast","tariff","seasons","settings","diagnostics"):
                tab(page,name);verify_button_style(page);verify_section_headers(page)
            # Real F5 equivalent: verify visible section and the active link
            # after a complete navigation/recreation, including narrow phones.
            for name in ("diagnostics","balance","tariff","settings"):
                tab(page,name)
                original_url=page.url
                page.reload()
                active=page.locator(f'.ems-dashboard-links [data-panel-section="ems-{name}"][aria-current="location"]')
                active.wait_for(timeout=10000)
                page.locator(f'main[data-ems-section="ems-{name}"]').wait_for()
                assert page.url==original_url
                assert active.evaluate("""el=>{
                    const a=el.getBoundingClientRect(),s=el.parentElement.getBoundingClientRect();
                    return a.left>=s.left-1&&a.right<=s.right+1;
                }"""),(width,name)
                verify_button_style(page);verify_section_headers(page)
            # Section notices must precede data, and the seasonal chart
            # must be usable without horizontal page overflow on small screens.
            tab(page,"seasons")
            page.evaluate("""() => {
              example.season_calendar.adaptation={
                nominal:"Wiosna · 15.02.2027",effective:"15.02.2027",shift:0,
                evaluated:"2026-12-22",previous_kwh:7.3,recent_kwh:2,
                reference_kwh:6.1,trend_percent:-88.1,forecast_days:1,complete_days:42,
                matches:3,forecast_error_kwh:-2.4,correction:.75,status:"Brak pełnej prognozy."
              };
              example.season_calendar.archive_recording="excluded";previewPanel.refresh();
            }""")
            page.locator("#season-evidence").wait_for()
            assert page.locator(".season-adjust").first.evaluate("""el=>{
                const children=[...el.children];return children[0].tagName==="H3"&&
                children[1].querySelector("[data-severity]")!==null&&children[2].tagName==="UL";
            }"""),width
            assert page.locator("#season-edit").evaluate("""button=>{
              const header=button.closest('.ems-section-heading'),summary=header.previousElementSibling;
              return summary.classList.contains('season-summary')&&header.getBoundingClientRect().top-summary.getBoundingClientRect().bottom>=17;
            }"""),(width,"season header spacing")
            graph=page.locator("#season-evidence .season-chart")
            initial=graph.locator("[data-season-chart-day]").count()
            assert initial==14,(width,initial)
            graph.locator("#season-chart-window").select_option("all")
            assert graph.locator("[data-season-chart-day]").count()==42
            graph.locator("#season-chart-window").select_option("14")
            assert graph.locator("[data-season-chart-day]").count()==14
            assert graph.evaluate("""el=>el.getBoundingClientRect().right<=innerWidth+1"""),width
            tab(page,"settings")
            for group in ("battery","inverter","power","solar","tou"):
                click_panel(page,"#source-choice-"+group)
                spacing=page.locator("#source-sheet-"+group).evaluate("""sheet=>{
                  const action=sheet.querySelector('.source-edit-tools'),first=sheet.querySelector('.source-record');
                  return action&&first?first.getBoundingClientRect().top-action.getBoundingClientRect().bottom:null;
                }""")
                if spacing is not None: assert spacing>=9,(width,group,spacing)
            click_panel(page,"#source-choice-battery")
            for opening,cancel in (("hardware-open","hardware-cancel"),("tariff-open","tariff-cancel"),("solcast-open","solcast-cancel"),("load-add","load-cancel")):
                page.locator("#"+opening).click();page.locator("#"+cancel).wait_for(timeout=5000)
                page.mouse.move(1,1);verify_button_style(page);verify_section_headers(page)
                page.locator("#"+cancel).click();page.locator("#"+opening).wait_for(timeout=5000)
            page.locator("#updates-check").click()
            # The status below the button may still be outside the viewport;
            # expose the complete card before asserting its visible response.
            page.locator("#updates-check").evaluate("""el=>{const h=el.closest('section'),top=el.getRootNode().querySelector('.ems-controls')?.getBoundingClientRect().bottom??56;window.scrollBy(0,h.getBoundingClientRect().top-top-20)}""")
            page.get_by_text("Ostatnie sprawdzenie: brak nowszego wydania.",exact=True).wait_for(timeout=5000)
            page.locator("#topology").select_option("load_with_external_ct")
            page.locator("#topology-save").click()
            page.wait_for_function("example.options.topology === 'load_with_external_ct'")
            page.locator("#recalculate").click();tab(page,"tariff")
            assert page.locator('button[form="tariff-cost-form"]').evaluate("el=>el.form?.id")=="tariff-cost-form"
            assert not page.locator(".tn-cockpit").is_visible()
            tab(page,"forecast")
            assert page.locator("#ems-morning-plan").is_visible()
            assert not page.locator("#tariff-cost-form").is_visible()
            cockpit=page.locator(".tn-cockpit")
            assert cockpit.locator(".tn-kpi").count()==3
            assert cockpit.get_by_text("Najbliższy cel EMS",exact=True).is_visible()
            assert cockpit.get_by_text("Aktualna strefa",exact=True).is_visible()

            # One graph plus the always-open, compact detail rows. The
            # current display and next permitted window must not be hidden.
            assert page.locator(".tn-plot").count()==1
            assert page.locator(".tn-details[aria-label]").is_visible()
            assert cockpit.evaluate("""el=>el.getBoundingClientRect().right<=innerWidth+1"""),width
            assert page.locator(".tn-plot").evaluate("""el=>el.getBoundingClientRect().right<=innerWidth+1"""),width
            assert page.locator(".tn-details[aria-label]").evaluate("""el=>el.getBoundingClientRect().right<=innerWidth+1"""),width
            page.evaluate("""() => {example.options.tariff_calendar.runtime_allowed=false;previewPanel.refresh()}""")
            page.get_by_text("Taryfa niepotwierdzona – brak zgody na ładowanie",exact=True).wait_for(timeout=5000)

            print(f"8 tabs, header interactions and source clearance verified at {width}px",flush=True)
        finally: page.close()

def verify_g11(browser, port):
    """Edit and save the synthetic G11 schedule on desktop and a narrow phone."""
    for width in (1200, 412, 320):
        page = open_page(browser, port, width, "g11=harmonogram", 1050)
        try:
            page.evaluate('document.querySelector(".demo").style.display="none"')
            tab(page, "g11")
            verify_button_style(page); verify_section_headers(page)
            assert page.locator("[data-g11-row]").count() == 6
            assert page.locator('[data-message-row="season"]').count()==0
            assert page.locator('[data-g11-current="0"]').inner_text().startswith("Maks. prąd z sieci (A)")
            explanation=page.locator("#ems-g11 p.legend").filter(has_text="Dlaczego prąd może być niższy?")
            assert explanation.is_visible()
            assert explanation.evaluate("e=>e.getBoundingClientRect().top>e.getRootNode().querySelector('.g11-table').getBoundingClientRect().bottom")
            assert page.locator("#ems-g11").evaluate("el=>el.scrollWidth<=el.clientWidth+1")
            page.locator("#g11-edit").click(); page.locator("#g11-save").wait_for()
            assert page.locator('[data-g11-field="time"]').first.is_disabled()
            assert page.evaluate("example.mode") == "shadow"
            charge_current=page.locator('[data-g11-slot="0"][data-g11-field="grid_current_a"]')
            discharge_current=page.locator('[data-g11-slot="1"][data-g11-field="grid_current_a"]')
            discharge_mode=page.locator('[data-g11-slot="1"][data-g11-field="mode"]')
            assert charge_current.is_visible() and charge_current.input_value()=="40"
            assert discharge_current.is_hidden() and discharge_current.is_disabled()
            discharge_mode.select_option("charge")
            assert page.locator('[data-g11-mode-caption="1"]').inner_text()=="Ładuj i utrzymuj"
            assert discharge_current.is_visible() and discharge_current.is_enabled()
            discharge_current.fill("25")
            discharge_mode.select_option("discharge")
            assert discharge_current.is_hidden() and discharge_current.is_disabled()
            charge_current.fill("45")
            page.locator('[data-g11-slot="1"][data-g11-field="time"]').fill("00:00")
            page.evaluate("window.scrollTo(0,0)"); page.locator("#g11-save").click()
            page.get_by_role("alert").filter(has_text="godziny muszą rosnąć").wait_for()
            page.locator('[data-g11-slot="1"][data-g11-field="time"]').fill("06:20")
            page.locator('[data-g11-slot="1"][data-g11-field="soc"]').fill("65")
            page.evaluate("window.scrollTo(0,0)"); page.locator("#g11-save").click()
            page.wait_for_function("example.options.g11_schedule[1].time==='06:20'&&example.options.g11_schedule[1].soc===65&&example.options.g11_schedule[0].grid_current_a===45&&!Object.hasOwn(example.options.g11_schedule[1],'grid_current_a')")
            tab(page,"tariff"); assert page.get_by_role("heading",name="G11 · taryfa całodobowa").count()==1
            tab(page,"g11"); page.evaluate("async()=>{example.appearance.color_scheme='royal';await previewPanel.refresh()}")
            verify_button_style(page); verify_section_headers(page)
            # Missing G11 table is explicitly read-only, with persistent
            # actionable message above the editor at every viewport.
            page.evaluate("async()=>{example.options.g11_schedule=null;updatePreviewG11();await previewPanel.refresh()}")
            page.get_by_text("Sterowanie zablokowane do uzupełnienia konfiguracji.",exact=False).wait_for()
            assert page.locator('[data-message-row="season"]').count()==0
            assert page.get_by_text("Nie zapisano własnego harmonogramu.",exact=False).is_visible()
            assert page.evaluate("example.mode")=="shadow"
            assert page.locator("#ems-g11").evaluate("el=>el.scrollWidth<=el.clientWidth+1")
            page.evaluate("applyPreviewScenario('g13')")
            page.wait_for_function("!previewPanel.shadowRoot.querySelector('[data-panel-section=ems-g11]')")
            assert page.locator("#ems-g11").count()==0
            print(f"G11 six-slot editor validated at {width}px",flush=True)
        finally:
            page.close()



def verify_tou_feedback(browser,port):
    """The real form must visibly acknowledge a slow or unsuccessful request."""
    for width in (1200,412,320):
        for scheme in ("technical","royal"):
            page=open_page(browser,port,width,"",1200,scheme=scheme)
            try:
                tab(page,"tariff");click_panel(page,"[data-sim-toggle]")
                page.evaluate("""()=>{const draft={};for(let i=0;i<6;i++)Object.assign(draft,{['t'+i]:String(i*4).padStart(2,'0')+':00',['m'+i]:'discharge',['s'+i]:'20',['a'+i]:''});
                    previewPanel.simState.draft=draft;previewPanel.render();const h=previewPanel._hass,old=h.callWS;
                    h.callWS=function(m){return m.type==='deye_ems/ems_savings'?new Promise((resolve,reject)=>window.rejectSim=reject):old.call(this,m)};}""")
                click_panel(page,"#simulation-form [type=submit]")
                status=page.locator("[data-sim-feedback]")
                assert status.is_visible() and status.get_attribute("data-severity")=="info"
                assert "Proszę czekać" in status.inner_text()
                assert page.locator("#simulation-form [type=submit]").is_disabled()
                page.evaluate("()=>window.rejectSim(Error('Brakuje historii SoC falownika Deye dla 01.12.2026'))")
                page.wait_for_function("previewPanel.shadowRoot.querySelector('[data-sim-feedback]').dataset.severity==='error'")
                assert "Brakuje historii SoC" in status.inner_text()
                assert page.locator("#simulation-form [type=submit]").is_enabled()
                assert page.locator("main").evaluate("el=>el.scrollWidth<=el.clientWidth+1")
                page.mouse.move(1,1);page.wait_for_timeout(150);verify_button_style(page)
                print(f"TOU pending and error verified: {scheme}, {width}px",flush=True)
            finally:page.close()

def capture(names,verify_only=False):
    server=ThreadingHTTPServer(("127.0.0.1",0),partial(PreviewHandler,directory=ROOT))
    Thread(target=server.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as pw:
            executable=os.environ.get("EMS_CHROMIUM_EXECUTABLE")
            browser=pw.chromium.launch(**({"executable_path":executable,"args":["--no-sandbox","--disable-dev-shm-usage","--no-zygote"]} if executable else {}))
            if verify_only:
                verify_tariff_periods(browser,server.server_port)
                verify_interactions(browser,server.server_port)
                verify_g11(browser,server.server_port)
                verify_tou_feedback(browser,server.server_port)
                for width in (1200,412,320):
                    for scheme in ("technical","royal"):
                        page=open_page(browser,server.server_port,width,"",1200,scheme=scheme)
                        try:
                            tab(page,"tariff");perform(page,"tou_result")
                            assert page.locator("main").evaluate("el=>el.scrollWidth<=el.clientWidth+1")
                        finally:page.close()
            else:
                for name in names:
                    section,query,action,heading,width=SPECS[name]
                    page=open_page(browser,server.server_port,width,query,(2800 if width<=412 else 1400) if name.startswith("g11-harmonogram") else (1700 if width<=412 else (1400 if name.startswith("planista-") else 1050)))
                    try:
                        tab(page,section);perform(page,action);page.wait_for_timeout(150)
                        if action!="lovelace":
                            page.mouse.move(1,1);verify_button_style(page);verify_section_headers(page)
                        if heading:
                            h=page.get_by_role("heading",name=heading,exact=True).filter(visible=True).first
                            h.wait_for(timeout=5000)
                            h.evaluate("""e=>{
                              const controls=e.getRootNode().querySelector('.ems-controls'),heading=e.closest('.ems-section-heading')||e;
                              window.scrollBy(0,heading.getBoundingClientRect().top-(controls?.getBoundingClientRect().bottom??56)-24);
                            }""")
                            page.wait_for_timeout(120)
                            box=h.bounding_box();controls=page.locator('.ems-controls').first.bounding_box()
                            if box and controls: assert box['y']>=controls['y']+controls['height']-1,name
                        if name.startswith("planista-"):
                            assert page.locator(".model-p10").is_visible() and page.locator(".model-p50").is_visible()
                        verify_technical_capture(page,name)
                        page.screenshot(path=TARGET/f"{name}.png",animations="disabled")
                        print("Captured",name,flush=True)
                    finally: page.close()
            browser.close()
    finally: server.shutdown()

if __name__=="__main__":
    if "--verify-only" in sys.argv: capture([],True)
    else:
        capture(sys.argv[1:] or SPECS)
        if not sys.argv[1:]:
            sources=("custom_components/deye_ems/frontend/deye-ems-panel.js","custom_components/deye_ems/frontend/appearance.css","preview/index.html","tools/capture_gallery.py")
            sha=lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
            manifest={"version":VERSION,"palette":"technical","sources":{name:sha(ROOT/name) for name in sources},"images":{name+".png":sha(TARGET/(name+".png")) for name in SPECS}}
            (TARGET/"gallery.json").write_text(json.dumps(manifest,indent=2,sort_keys=True)+"\n",encoding="utf-8")
