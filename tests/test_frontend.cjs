/* Offline component checks. No browser, HA server or external network is used. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const {test} = require("node:test");

const source = fs.readFileSync(path.join(__dirname, "../custom_components/deye_ems/frontend/deye-ems-panel.js"), "utf8");
function runPreviewScript(script, context, options) {
  // The real preview loads the panel script first. Provide its two registration
  // constants and the mount point in the isolated synthetic DOM.
  context.sourceActive=vm.runInNewContext("("+/function sourceActive[\s\S]*?\n}/.exec(source)[0]+")");
  context.sourceGroups=vm.runInNewContext(/const sourceGroups=([\s\S]*?);\s*const panelLineIcon/.exec(source)[1]);
  context.PANEL_TAG = /const PANEL_TAG = "([^"]+)"/.exec(source)[1];
  context.PANEL_VERSION = /const PANEL_VERSION = "([^"]+)"/.exec(source)[1];
  const mount = context.document.getElementById("preview");
  mount.append = () => {};
  context.document.createElement = tag => {
    assert.equal(tag, context.PANEL_TAG);
    return mount;
  };
  return vm.runInContext(script, context, options);
}

const NOW = Date.parse("2026-11-10T22:00:00+01:00");
const decode = value => value.replaceAll("&quot;", '"').replaceAll("&#39;", "'").replaceAll("&lt;", "<").replaceAll("&gt;", ">").replaceAll("&amp;", "&");
class FakeStyle {
  constructor(){this.values=new Map();}
  setProperty(key,value){this.values.set(key,value);}
  removeProperty(key){const previous=this.values.get(key);this.values.delete(key);return previous||"";}
  getPropertyValue(key){return this.values.get(key)||"";}
}

class FakeNode {
  constructor(attrs) {this.attrs=attrs;this.type=attrs.type;this.dataset={};this.events={};this.value=decode(attrs.value??"");this.open=attrs.tag==="details"&&attrs.open===true;this.checked=attrs.checked===true;this.disabled=attrs.disabled===true;this.required=attrs.required===true;for(const [key,value] of Object.entries(attrs))if(key.startsWith("data-"))this.dataset[key.slice(5).replace(/-([a-z])/g,(_,c)=>c.toUpperCase())]=value;}
  addEventListener(type,callback) {this.events[type]=callback;}
  dispatchEvent(event) {this.events[event.type]?.(event);return !event.defaultPrevented;}
  reportValidity() {const n=Number(this.value);return this.value!==""&&Number.isFinite(n)&&n>=Number(this.attrs.min)&&n<=Number(this.attrs.max);}
  matches(selector) {return selector.split(",").some(s=>{const match=/^(input|select)\[data-([a-z-]+)\]$/.exec(s);return match&&this.attrs.tag===match[1]&&this.dataset[match[2].replace(/-([a-z])/g,(_,c)=>c.toUpperCase())]!==undefined;});}
}

class FakeShadow {
  constructor() {this.activeElement=null;this.html="";this.nodes=[];}
  set innerHTML(html) {this.html=html;this.nodes=[];for(const match of html.matchAll(/<(input|select|button|details|summary|form)\b([^>]*)>/g)){const attrs={tag:match[1]};for(const pair of match[2].matchAll(/([\w-]+)="([^"]*)"/g))attrs[pair[1]]=pair[2];for(const flag of ["open","checked","disabled","required"])attrs[flag]=new RegExp('(?:^|\\s)'+flag+'(?:\\s|$)').test(match[2]);this.nodes.push(new FakeNode(attrs));}for(const match of html.matchAll(/<select\b([^>]*)>([\s\S]*?)<\/select>/g)){const tariffName=/data-tariff-field="([^"]+)"/.exec(match[1])?.[1];const hardwareName=/data-hardware-field="([^"]+)"/.exec(match[1])?.[1];const name=/data-solcast-field="([^"]+)"/.exec(match[1])?.[1],sourceName=/data-source-field="([^"]+)"/.exec(match[1])?.[1],id=/\bid="([^"]+)"/.exec(match[1])?.[1],node=tariffName?this.nodes.find(n=>n.dataset.tariffField===tariffName):hardwareName?this.nodes.find(n=>n.dataset.hardwareField===hardwareName):name?this.nodes.find(n=>n.dataset.solcastField===name):sourceName?this.nodes.find(n=>n.dataset.sourceField===sourceName):this.nodes.find(n=>n.attrs.id===id);const selected=/<option\b([^>]*\bselected\b[^>]*)>/.exec(match[2]);if(node&&selected)node.value=decode(/value="([^"]*)"/.exec(selected[1])?.[1]??"");}}
  get innerHTML() {return this.html;}
  getElementById(id) {return this.nodes.find(n=>n.attrs.id===id);}
  querySelector(selector) {if(selector.startsWith("."))return null;if(selector==="details")return this.nodes.find(n=>n.attrs.tag==="details");const tariff=/\[data-tariff-field="([^"]+)"\]/.exec(selector)?.[1];if(tariff)return this.nodes.find(n=>n.dataset.tariffField===tariff);const hardware=/\[data-hardware-field="([^"]+)"\]/.exec(selector)?.[1];if(hardware)return this.nodes.find(n=>n.dataset.hardwareField===hardware);const source=/\[data-source-field="([^"]+)"\]/.exec(selector)?.[1];if(source)return this.nodes.find(n=>n.dataset.sourceField===source);const solcast=/\[data-solcast-field="([^"]+)"\]/.exec(selector)?.[1];if(solcast)return this.nodes.find(n=>n.dataset.solcastField===solcast);const field=/\[data-load-field="([^"]+)"\]/.exec(selector)?.[1];if(field)return this.nodes.find(n=>n.dataset.loadField===field);const key=/input\[data-key="([^"]+)"\]/.exec(selector)?.[1];return this.nodes.find(n=>n.attrs.tag==="input"&&n.dataset.key===key);}
  querySelectorAll(selector) {const data=/^\[data-([a-z-]+)\]$/.exec(selector)?.[1];if(data){const key=data.replace(/-([a-z])/g,(_,c)=>c.toUpperCase());return this.nodes.filter(n=>n.dataset[key]!==undefined);}return this.nodes.filter(n=>selector==="input[data-key]"&&n.attrs.tag==="input"&&n.dataset.key!==undefined);}
}

function fixture(previousElements = [], now = NOW, embedded = false, sessionStorage) {
  const registry = new Map(previousElements);
  class HTMLElement {constructor(){this.style=new FakeStyle();}attachShadow(){this.shadowRoot=new FakeShadow();return this.shadowRoot;}getRootNode(){return {};}}
  class ClockDate extends Date {static now(){return now;}}
  let reloads=0,timerId=0;const timers=[],intervals=[];
  const context = vm.createContext({HTMLElement,AbortController,CustomEvent,sessionStorage,window:{addEventListener(){}},Date:ClockDate,console,location:{reload:()=>{reloads++;}},
    customElements:{get:name=>registry.get(name),define:(name,type)=>registry.set(name,type)},
    setInterval:(fn,ms)=>{intervals.push({fn,ms,cleared:false});return intervals.length;},clearInterval:id=>{if(intervals[id-1])intervals[id-1].cleared=true;},setTimeout:(fn,ms)=>{const timer={id:++timerId,fn,ms,cleared:false};timers.push(timer);return timer.id;},clearTimeout:id=>{const timer=timers.find(t=>t.id===id);if(timer)timer.cleared=true;},fetch:()=>{throw Error("External requests are forbidden");}});
  vm.runInContext(source,context,{filename:"deye-ems-panel.js"});
  const Panel = registry.get(embedded?"deye-ems-dashboard-card":"deye-ems-panel-standalone");
  const panel = new Panel();
  const calls=[];
  panel._hass={themes:{themes:{},darkMode:false,theme:"default"},selectedTheme:{dark:false},
    states:{"sensor.raw_stale":{state:"99",attributes:{friendly_name:"Raw stale reading"}}},
    callWS:async message=>{calls.push(message);return panel.payload;}};
  panel.payload={entry_id:"test-entry",backend_version:"5.2.7",appearance:{theme:""},mode:"shadow",effective_loads:[],loads_revision:"revision-1",options:{topology:"load_only",min_soc_lower_bound:15,min_soc_bound_valid:true,min_soc_write_min:5,min_soc_write_max:90,min_soc_write_step:1,min_soc_percent:50,grid_import_limit_kw:12,grid_phase_limit_kw:5,extra_loads:[]},
    sources:{soc:"sensor.raw_stale"},data:{updated_at:new Date(NOW).toISOString(),
      inputs:{topology:"load_only",soc:62,soc_valid:true,telemetry_valid:true,grid_power:0,grid_port_power:0,load_power:2800,raw_load_power:2800,current_a:27,battery_power:-1400},
      control:{next_a:29,cap_a:45,read_setting_a:27,target_soc:75,target_deadline:"2026-11-11T07:00:00+01:00",target_source:"dated_cache",reason:"ramp_up"},
      plan:{status:"ok",quality:"valid",generated_at:new Date(NOW).toISOString(),targets:{night:{soc_percent:80,deadline:"2026-11-11T07:00:00+01:00"},peak:{soc_percent:65,deadline:"2026-11-11T16:00:00+01:00"}},rows:[]}}};
  panel.render();
  return {panel,calls,registry,context,reloads:()=>reloads,timers,intervals,advance:ms=>{now+=ms;}};
}

test("the work mode notice links to its entity and stays visible until dismissed",async()=>{
  const {panel,calls,advance}=fixture();
  const id="1234567890abcdef1234567890abcdef";
  panel.payload.hardware_notices=[{id,entity:"select.demo_work_mode",message:"Odczytano Zero Export To Load, ustawienie EMS to Zero Export To CT."}];
  advance(90000);
  panel.render();
  assert.match(panel.hardwareNoticesHtml(),/data-history-entity="select.demo_work_mode"/);
  assert.match(panel.hardwareNoticesHtml(),/Zero Export To CT/);
  assert.ok(panel.shadowRoot.innerHTML.indexOf("data-dismiss-hardware-notice=")<panel.shadowRoot.innerHTML.indexOf('id="ems-overview"'));
  panel._hass.callWS=async message=>{calls.push(message);return {...panel.payload,hardware_notices:[]};};
  await panel.shadowRoot.querySelectorAll("[data-dismiss-hardware-notice]")[0].events.click();
  assert.equal(calls.at(-1).command,"dismiss_hardware_notice");
  assert.equal(calls.at(-1).notice_id,id);
  assert.equal(panel.hardwareNoticesHtml(),"");
});

test("hardware reconciliation notices use consistent Info and warning styling",()=>{
  const {panel}=fixture();
  panel.payload.hardware_notices=[
    {id:"1".repeat(32),entity:"select.demo_work_mode",status:"confirmed",message:"Home Assistant zgłosił zgodną nastawę."},
    {id:"2".repeat(32),entity:"time.demo_tou",status:"pending",message:"Oczekiwanie na zgodny odczyt Deye."}
  ];
  const html=panel.hardwareNoticesHtml();
  assert.match(html,/class="notice ems-message hardware-notice" data-severity="info"[\s\S]*?Info[\s\S]*?zgodną nastawę/);
  assert.match(html,/class="notice ems-message hardware-notice" data-severity="warning"[\s\S]*?Ostrzeżenie[\s\S]*?Oczekiwanie/);
  assert.equal((html.match(/data-dismiss-hardware-notice=/g)||[]).length,2);
});

test("invalid TOU readback takes priority over an ordinary retry",()=>{
  const {panel}=fixture();
  panel.payload.mode="active";
  panel.payload.data.control={runtime_reason:"invalid_tou_clock_readback",current_hold_reason:"waiting_retry"};
  const text=panel.currentStatusText("invalid_tou_clock_readback");
  assert.match(text,/kolejność sześciu godzin TOU/);
  assert.doesNotMatch(text,/invalid_tou|ponowienia/);
});

test("a recovered TOU clock disappears on refresh without dismissing another slot",()=>{
  const {panel,calls}=fixture();
  const clock=n=>({id:String(n).repeat(32),entity:"time.demo_tou_"+n,message:"Slot TOU "+n+" · godzina startu."});
  panel.payload.hardware_notices=[clock(2),clock(3)];
  panel.render();
  assert.match(panel.shadowRoot.innerHTML,/time.demo_tou_2/);
  panel.payload.hardware_notices=[clock(3)];
  panel.render();
  assert.doesNotMatch(panel.shadowRoot.innerHTML,/time.demo_tou_2/);
  assert.match(panel.shadowRoot.innerHTML,/time.demo_tou_3/);
  panel.payload.hardware_notices=[];
  panel.render();
  assert.doesNotMatch(panel.shadowRoot.innerHTML,/data-dismiss-hardware-notice=/);
  assert.ok(!calls.some(row=>row.command==="dismiss_hardware_notice"));
});

test("tariff calculator restores the selected import sensor per integration",()=>{
  const {panel,context}=fixture();
  const storage=new Map();
  context.window.localStorage={
    getItem:key=>storage.get(key),
    setItem:(key,value)=>storage.set(key,value)
  };
  panel.savedTariffCostEntity("sensor.grid_import");
  const restored=panel.tariffCostsHtml();
  assert.match(restored,/type="hidden" name="entity" value="sensor.grid_import"/);
  assert.match(restored,/Zmień encję/);
  panel.tariffCostEditing=true;
  assert.match(panel.tariffCostsHtml(),/name="entity" value="sensor.grid_import"/);
  panel.payload.entry_id="another-entry";
  assert.match(panel.tariffCostsHtml(),/name="entity" value=""/);
});

test("tariff calculator restores complete rates and keeps the editor collapsed after refresh",()=>{
  const {panel,context,advance}=fixture();
  const storage=new Map();
  context.window.localStorage={
    getItem:key=>storage.get(key)??null,
    setItem:(key,value)=>storage.set(key,value)
  };
  const editor=panel.tariffCostsHtml();
  const fields=Object.fromEntries([...editor.matchAll(/name="(G[^"]+)" type="number"[^>]+value="([^"]+)"/g)]
    .map(([,id,value])=>[id,value]));
  assert.equal(Object.keys(fields).length,8);
  panel.savedTariffCostRates({...fields,"G11:flat":"1.2345","G13:low":"0"});
  const restored=panel.tariffCostsHtml();
  assert.match(restored,/Zmień stawki/);
  assert.match(restored,/type="hidden" name="G11:flat" value="1.2345"/);
  assert.match(restored,/type="hidden" name="G13:low" value="0"/);
  panel.tariffCostRatesCollapsed=false;
  assert.match(panel.tariffCostsHtml(),/name="G11:flat" type="number"[^>]+value="1.2345"/);
  panel.tariffCostRatesCollapsed=undefined;
  advance(60*86400000);
  assert.doesNotMatch(panel.tariffCostsHtml(),/Zmień stawki/);
});

test("model chart includes conservative curve, real elapsed time and SoC goals",()=>{
  const {panel}=fixture();
  const stamp=minute=>new Date(NOW+minute*60000).toISOString();
  const rows=[{timestamp:stamp(0),soc_percent:50,soc_p10_percent:50},
    {timestamp:stamp(30),soc_percent:60,soc_p10_percent:55},
    {timestamp:stamp(120),soc_percent:90,soc_p10_percent:80}];
  panel.payload.data.plan.targets={a:{deadline:stamp(30),soc_percent:70}};
  const html=panel.modelChartHtml(rows,5);
  assert.match(html,/class="model-p50"/);
  assert.match(html,/class="model-p10"/);
  assert.match(html,/class="model-target-marker" cx="240.0"/);
  assert.match(html,/P10 — ostrożna prognoza/);
  assert.match(html,/class="model-reserve-line"[^>]+stroke-dasharray="7 7"/);
  assert.match(html,/class="key-reserve">Minimalna rezerwa/);
  assert.match(html,/class="key-target">Cel SoC/);
  assert.match(html,/class="key-p10">P10/);
  assert.match(html,/P50 — typowa prognoza/);
  const gap=panel.modelChartHtml([{...rows[0],soc_percent:null},rows[1],rows[2]],5);
  assert.doesNotMatch(gap,/M0.0,220.0/);
});

test("distant partial forecast coverage is diagnostic only; TOP BALANCE stays above targets",()=>{
  const {panel}=fixture();
  const stamp=hours=>new Date(NOW+hours*3600000).toISOString();
  const plan=panel.payload.data.plan;
  Object.assign(plan,{quality:"valid",forecast_coverage:{forecast_until:stamp(48),partial_protected_window:{start:stamp(44)}},maintenance_active:true,
    targets:{a:{soc_percent:95,deadline:stamp(1),maximum_prefix_deficit_kwh:7.25}}});
  let html=panel.modelTargetsHtml();
  assert.doesNotMatch(html,/Dane prognozy do|kolejne okno nie jest objęte|Brak pełnej prognozy/);
  assert.match(html,/TOP BALANCE działa/);
  assert.match(html,/Energia potrzebna na okno: 7,3 kWh/);
  assert.ok(html.indexOf("TOP BALANCE")<html.indexOf("Modelowy cel SoC"));
  const diagnostics=panel.engineDiagnosticsHtml({readSetting:null,selectedSource:"Plan EMS",balancing:false,restoring:false});
  assert.match(diagnostics,/Prognoza dostępna do/);
  assert.match(diagnostics,/Niepełne przyszłe okno/);
  plan.forecast_coverage.partial_protected_window.start=stamp(6);
  assert.doesNotMatch(panel.modelTargetsHtml(),/Brak pełnej prognozy/);
  plan.targets={};
  assert.match(panel.modelTargetsHtml(),/Brak pełnej prognozy potrzebnej do wyliczenia najbliższego celu SoC/);
  plan.forecast_coverage.partial_protected_window.start=stamp(44);
  assert.doesNotMatch(panel.modelTargetsHtml(),/Brak pełnej prognozy/);
});

test("model chart labels local time and tracks cursor and predicted SoC separately",()=>{
  const {panel}=fixture();
  const rows=[
    {timestamp:"2026-11-10T22:00:00+01:00",soc_percent:40},
    {timestamp:"2026-11-11T00:00:00+01:00",soc_percent:80},
  ];
  const html=panel.modelChartHtml(rows,35);
  assert.match(html,/100%.*50%.*0%/);
  assert.match(html,/10\.11, 22:00/);
  assert.match(html,/11\.11, 00:00/);
  const handlers={};
  const plot={addEventListener:(event,callback)=>{handlers[event]=callback;},
    getBoundingClientRect:()=>({left:100,top:50,width:480,height:200})};
  const shape=()=>({attributes:{},setAttribute(key,value){this.attributes[key]=value;}});
  const crosshair=shape(),readout={style:{}};
  crosshair.children=[shape(),shape()];
  const elements={"model-chart":plot,"model-chart-crosshair":crosshair,"model-chart-readout":readout};
  panel.shadowRoot.getElementById=id=>elements[id];
  panel.bindModelChart(rows);
  handlers.pointermove({clientX:340,clientY:100});
  assert.equal(crosshair.attributes.visibility,"visible");
  assert.equal(crosshair.children[0].attributes.x1,480);
  assert.equal(crosshair.children[1].attributes.y1,70);
  assert.equal(readout.textContent,"10.11, 23:00 · P50 60%");
  handlers.pointerleave();
  assert.equal(readout.hidden,true);
  assert.equal(crosshair.attributes.visibility,"hidden");
});

test("small grid readings are displayed in watts while zero and missing remain distinct",()=>{
  const {panel}=fixture();
  panel.payload.data.inputs={...panel.payload.data.inputs,topology:"load_only",
    grid_port_power:11,grid_l1_power:7,grid_l2_power:0,grid_l3_power:-4};
  const html=panel.topologyHtml();
  assert.match(html,/11 <small>W<\/small>/);
  assert.match(html,/7 <small>W<\/small>/);
  assert.match(html,/-4 <small>W<\/small>/);
  assert.match(html,/0 <small>kW<\/small>/);
});

test("an existing browser session registers the updated panel alongside the old element",()=>{
  class LegacyPanel {}
  const {panel,registry}=fixture([["deye-ems-panel-2-1-5",LegacyPanel],["deye-ems-panel",LegacyPanel],["deye-ems-panel-1-0-1",LegacyPanel],["deye-ems-panel-1-0-5",LegacyPanel],["deye-ems-panel-1-0-10",LegacyPanel]]);
  assert.equal(registry.get("deye-ems-panel-2-1-5"),LegacyPanel);
  assert.equal(registry.get("deye-ems-panel"),LegacyPanel);
  assert.equal(registry.get("deye-ems-panel-1-0-1"),LegacyPanel);
  assert.equal(registry.get("deye-ems-panel-1-0-5"),LegacyPanel);
  assert.equal(registry.get("deye-ems-panel-1-0-10"),LegacyPanel);
  assert.notEqual(registry.get("deye-ems-panel-standalone"),LegacyPanel);
  assert.match(panel.shadowRoot.innerHTML,/Wersja 5\.2\.7/);
});

function setSettingsOpen(panel,open){
  const details=panel.shadowRoot.querySelector("details");
  details.open=open;
  details.dispatchEvent({type:"toggle",target:details});
  return details;
}

test("Solcast settings separate the saved connection, delivery, cache and HA fallback without wizard calls",()=>{
  const {panel,calls}=fixture();
  panel.payload.history_entities={solcast_setup:"sensor.demo_setup",solcast_feed:"sensor.demo_feed",solcast_source_updated:"sensor.demo_time"};
  const show=changes=>{
    panel.payload.data.solcast={api_configured:true,api_enabled:true,status:"ok",
      forecast_summary:{source_updated_at:new Date(NOW-180000).toISOString()},...changes};
    return panel.solcastActionHtml()+panel.solcastSettingsHtml()+panel.solcastHtml();
  };
  let html=show({});
  assert.match(html,/Solcast jest skonfigurowany/);
  assert.match(html,/Pobieranie włączone/);
  assert.match(html,/Zmień ustawienia Solcast/);
  assert.match(html,/Ostatnie pobranie z Solcast/);
  assert.match(html,/data-history-entity="sensor.demo_time"/);
  assert.doesNotMatch(html,/Połącz z Solcast/);
  html=show({status:"cached",reason:"poll_interval"});
  assert.match(html,/Z ostatniego pobrania/);
  assert.doesNotMatch(html,/odświeżyć całej prognozy/);
  assert.match(html,/data-history-entity="sensor.demo_feed"/);
  html=show({status:"unavailable",reason:"private-token-in-reason",forecast_summary:{}});
  assert.match(html,/Prognoza niedostępna/);
  assert.doesNotMatch(html,/Ostatnie pobranie|private-token|Połącz z Solcast/);
  html=show({status:"ha_entities",api_enabled:false});
  assert.match(html,/Pobieranie wyłączone/);
  assert.match(html,/Encje Home Assistanta/);
  html=show({status:"ha_entities",api_enabled:false,api_configured:false});
  assert.match(html,/Prognoza z Home Assistanta/);
  assert.doesNotMatch(html,/Połącz z Solcast|Solcast jest skonfigurowany/);
  assert.match(show({status:"not_configured",api_enabled:false,api_configured:false}),/Połącz z Solcast/);
  panel.payload.data.updated_at=new Date(NOW-3600000).toISOString();
  assert.match(show({}),/Brak aktualnego odczytu/);
  assert.equal(calls.length,0);
});

test("saved tariff and inverter offer editing instead of suggesting initial setup",()=>{
  const {panel}=fixture();
  Object.assign(panel.payload.options,{tariff_contract_confirmed:true,hardware_profile:{model_id:"custom",label:"Własny"}});
  assert.match(panel.tariffActionHtml(),/Zmień taryfę/);
  assert.match(panel.hardwareHtml(),/Zapisany model falownika/);
  assert.match(panel.hardwareHtml(),/Zmień model falownika/);
});

function apiUsage(panel,changes={}){
  panel.payload.data.solcast={status:"ok",api_configured:true,api_enabled:true,
    quota:{limit:8,utc:{day:"2026-11-10",used:4}},...changes};
  return panel.solcastUsageHtml();
}

function updateInfo(panel,changes={}){
  panel.payload.updates={status:"not_checked",latest_version:null,checked_at:null,retry_at:null,stale:false,...changes};
  return panel.updatesHtml();
}

test("the model compares source P50 with actual production and warns only during an applied daylight shortfall",()=>{
  const {panel}=fixture();
  const text=/plan zakłada 0 kW/;
  assert.doesNotMatch(panel.shadowRoot.innerHTML,text);
  panel.payload.sources={...panel.payload.sources,pv_power:"sensor.demo_pv_power"};
  panel.payload.history_entities={...panel.payload.history_entities,
    forecast_pv_current_p10:"sensor.demo_forecast_p10",forecast_pv_current:"sensor.demo_forecast_p50"};
  panel.payload.data.pv_observation={actual_kw:.2,expected_p10_kw:2.1,expected_kw:4,significant:true,below_threshold:true};
  panel.payload.data.plan={...panel.payload.data.plan,pv_shortfall:true,quality:"valid"};
  panel.render();
  assert.match(panel.shadowRoot.innerHTML,text);
  assert.match(panel.pvObservationHtml(),/data-severity="warning"/);
  const markup=panel.shadowRoot.innerHTML;
  // PV values belong to the two content views, not the global sticky header.
  const controls=markup.split('<div class="ems-controls">')[1].split('<div class="ems-layout">')[0];
  assert.doesNotMatch(controls,/class="pv-metrics"/);
  const overview=markup.split('id="ems-overview"')[1].split('<div data-ems-view="ems-meters"')[0];
  assert.match(overview,/data-flow-node="pv"/);assert.match(overview,/P10 · bieżące 30 min/);
  assert.match(markup,/<h2 id="ems-forecast"[^>]*>Prognoza modelu<\/h2><p class="legend" data-pv-probability>[^]*?<\/p><div role="status" class="notice pv-observation[\s\S]*?<dl class="pv-metrics"/);
  for(const [key,value] of [["pv_power","0,2"],["forecast_p10","2,1"],["forecast_p50","4"]]){
    const valueLink=new RegExp('data-history-entity="sensor.demo_'+key+'"[^>]+>'+value+' <small>kW','g');
    assert.equal([...markup.matchAll(valueLink)].length,key==="pv_power"?1:2);
    if(key==="pv_power")assert.match(overview,/data-history-entity="sensor.demo_pv_power"[^>]+>200 <small>W/);
  }
  panel.payload.data.plan.quality="invalid";
  panel.render();
  assert.doesNotMatch(panel.shadowRoot.innerHTML,text);
  assert.match(panel.pvObservationHtml(),/data-severity="info"/);
});

test("night, weak PV forecast, recovery and an unavailable reading get distinct information",()=>{
  const {panel}=fixture();
  panel.payload.data.plan={...panel.payload.data.plan,pv_shortfall:true,quality:"valid"};
  const notice=observation=>{
    panel.payload.data.pv_observation=observation;
    const html=panel.pvObservationHtml();
    assert.match(html,/data-severity="info"/);
    assert.doesNotMatch(html,/Ostrzeżenie|znacznie niższa/);
    return html;
  };
  assert.match(notice({night:true,actual_kw:0,expected_kw:0}),/pod horyzontem.*Brak produkcji PV o tej porze jest spodziewany/);
  assert.match(notice({night:true,actual_kw:0,expected_p10_kw:0,expected_kw:4,significant:true,below_threshold:true}),/pod horyzontem/);
  assert.match(panel.pvMetricsHtml(),/P10.*>0 <small>kW.*P50.*>4 <small>kW/);
  assert.match(notice({actual_kw:0,expected_kw:0}),/Prognoza na ten przedział zakłada brak produkcji PV/);
  assert.match(notice({actual_kw:0,expected_kw:.1}),/niewielką produkcję PV/);
  assert.match(notice({actual_kw:1.75,expected_kw:4,significant:true,recovery_threshold_met:true}),/Produkcja PV wraca/);
  assert.match(notice({actual_kw:null,expected_kw:4,significant:true}),/Brak świeżego pomiaru produkcji PV/);
  assert.match(notice({actual_kw:0,expected_kw:null}),/Brak prognozy PV/);
  panel.payload.data.updated_at=new Date(NOW-60000).toISOString();
  assert.equal(panel.pvObservationHtml(),"");
  assert.equal((panel.pvMetricsHtml().match(/Brak danych/g)||[]).length,3);
});

test("software version and manual update check stay inside existing advanced details without making requests",()=>{
  const {panel,calls,reloads}=fixture();
  const [primary,html]=panel.shadowRoot.innerHTML.split('<div class="ems-section-content">');
  assert.doesNotMatch(primary,/Wersja i aktualizacje|id="updates-check"/);
  assert.match(html,/<h2>Wersja i aktualizacje<\/h2>/);
  assert.match(html,/Uruchomiona w HA<\/span><b>5\.2\.7<\/b>/);
  assert.match(html,/Interfejs tej karty<\/span><b>5\.2\.7<\/b>/);
  assert.match(html,/Nie sprawdzono jeszcze dostępności/);
  assert.equal(panel.shadowRoot.getElementById("updates-check").disabled,false);
  assert.equal(calls.length,0);assert.equal(reloads(),0);
});

test("update states require validated versions and a completed check and use numeric version order",()=>{
  const {panel}=fixture();
  const checked_at=new Date(NOW).toISOString();
  let html=updateInfo(panel,{status:"current",latest_version:"5.2.7",checked_at});
  assert.match(html,/Ostatnie sprawdzenie: brak nowszego wydania/);
  html=updateInfo(panel,{status:"available",latest_version:"5.2.191",checked_at});
  assert.match(html,/Dostępna aktualizacja: 5\.2\.191/);
  html=updateInfo(panel,{status:"ahead",latest_version:"1.0.9",checked_at});
  assert.match(html,/nowsza niż ostatnie wydanie publiczne/);
  for(const changes of [{status:"current",latest_version:"5.2.8",checked_at},
    {status:"available",latest_version:"1.0.9",checked_at},
    {status:"current",latest_version:"5.2.7"},
    {status:"current",latest_version:"5.2.7",checked_at:"0"},
    {status:"current",latest_version:"5.2.7",checked_at:new Date(NOW+1).toISOString()},
    {status:"current",latest_version:"5.2.7",checked_at,stale:true}]){
    html=updateInfo(panel,changes);
    assert.doesNotMatch(html,/Ostatnie sprawdzenie: brak nowszego wydania|Dostępna aktualizacja:/);
  }
});

test("software version mismatch distinguishes an old tab from a backend awaiting restart without automatic reload",()=>{
  const {panel,reloads,calls}=fixture();
  panel.payload.backend_version="5.2.8";panel.render();
  assert.match(panel.updatesHtml(),/Otwarta karta ma starszy interfejs/);
  panel.payload.backend_version="1.0.16";panel.render();
  assert.match(panel.updatesHtml(),/Interfejs jest nowszy niż wersja uruchomiona w HA/);
  assert.match(panel.updatesHtml(),/wymagany jest restart HA/);
  for(const value of [undefined,null,17,"unknown","v5.2.7","5.2.7-beta","05.2.7"]){
    panel.payload.backend_version=value;panel.render();
    assert.match(panel.updatesHtml(),/Brak potwierdzonej wersji uruchomionej w HA/);
    assert.equal(panel.shadowRoot.getElementById("updates-check").disabled,true);
  }
  assert.equal(reloads(),0);assert.equal(calls.length,0);
});

test("update error keeps a stale last known release without claiming current or exposing provider text",()=>{
  const {panel}=fixture();
  const html=updateInfo(panel,{status:"error",reason:"rate_limited",latest_version:"5.2.8",
    checked_at:new Date(NOW).toISOString(),stale:true,error:"sensitive-provider-body",message:"unsafe-secret"});
  assert.match(html,/Osiągnięto limit sprawdzania wydań/);
  assert.match(html,/Ostatnio znane wydanie: 5\.2\.8/);
  assert.match(html,/Ta informacja może być nieaktualna/);
  assert.doesNotMatch(html,/Dostępna aktualizacja:|brak nowszego wydania|sensitive-provider-body|unsafe-secret/);
});

test("update navigation never accepts remote URLs or malformed release tags from the server",()=>{
  const {panel}=fixture();
  let html=updateInfo(panel,{status:"available",latest_version:"5.2.8",checked_at:new Date(NOW).toISOString(),
    release_url:"javascript:unexpected()",marketplace_url:"https://untrusted.example/install"});
  assert.match(html,/href="\/marketplace"/);
  assert.match(html,/href="https:\/\/github\.com\/gaszu\/deye-ems\/releases\/tag\/v5\.2\.8"/);
  assert.doesNotMatch(html,/javascript:|untrusted\.example|unexpected/);
  for(const latest_version of ['5.2.7\" onclick=\"unexpected()','<img src=x>','5.2.7/../../x',"v5.2.8",true,18,"5.2.7-beta","999999999.0.1"]){
    html=updateInfo(panel,{status:"available",latest_version,checked_at:new Date(NOW).toISOString()});
    assert.doesNotMatch(html,/github\.com|unexpected|<img|Dostępna aktualizacja:/);
  }
});

test("manual update check leaves stop control usable and merges only update data after concurrent mode changes",async()=>{
  const {panel,calls}=fixture();panel.payload.mode="active";panel.render();
  const old=structuredClone(panel.payload);let finish;
  panel._hass.callWS=message=>{calls.push(message);if(message.command==="check_updates")return new Promise(resolve=>{finish=resolve;});
    if(message.command==="mode")return Promise.resolve({...panel.payload,mode:message.mode,options:{...panel.payload.options,capacity_kwh:77}});
    throw Error("Unexpected request");};
  const checking=panel.checkUpdates();
  assert.equal(panel.busy,false);assert.equal(panel.updatesBusy,true);
  assert.equal(panel.shadowRoot.getElementById("mode").disabled,false);
  assert.match(panel.updatesHtml(),/Sprawdzanie dostępnych wydań/);
  assert.equal(await panel.checkUpdates(),false);
  await panel.shadowRoot.getElementById("mode").events.click();
  const afterStop=JSON.stringify({mode:panel.payload.mode,options:panel.payload.options,sources:panel.payload.sources,data:panel.payload.data});
  finish({...old,updates:{status:"available",latest_version:"5.2.8",checked_at:new Date(NOW).toISOString()}});
  assert.equal(await checking,true);
  assert.equal(panel.updatesBusy,false);assert.equal(panel.payload.updates.latest_version,"5.2.8");
  assert.equal(JSON.stringify({mode:panel.payload.mode,options:panel.payload.options,sources:panel.payload.sources,data:panel.payload.data}),afterStop);
  assert.equal(panel.payload.mode,"shadow");assert.equal(panel.payload.options.capacity_kwh,77);
  assert.deepEqual(JSON.parse(JSON.stringify(calls)),[{type:"deye_ems/command",command:"check_updates"},{type:"deye_ems/command",command:"mode",mode:"shadow"}]);
});

test("late update response cannot replace a newly observed backend version",async()=>{
  const {panel}=fixture();let finish;
  panel._hass.callWS=()=>new Promise(resolve=>{finish=resolve;});
  const checking=panel.checkUpdates();
  panel.payload={...panel.payload,backend_version:"5.2.8",updates:{status:"not_checked"}};
  finish({backend_version:"5.2.7",updates:{status:"current",latest_version:"5.2.7",checked_at:new Date(NOW).toISOString()}});
  assert.equal(await checking,false);assert.equal(panel.payload.backend_version,"5.2.8");
  assert.equal(panel.payload.updates.status,"not_checked");
  assert.match(panel.updatesHtml(),/Wersja HA mogła się zmienić/);
});

test("update cooldown and failed requests affect only the check button and use a safe error",async()=>{
  const {panel,calls}=fixture();
  updateInfo(panel,{retry_at:new Date(NOW+60000).toISOString()});panel.render();
  assert.equal(panel.shadowRoot.getElementById("updates-check").disabled,true);
  assert.equal(panel.shadowRoot.getElementById("mode").disabled,false);
  assert.match(panel.updatesHtml(),/Ponowne sprawdzenie za 60 s/);
  assert.equal(await panel.checkUpdates(),false);assert.equal(calls.length,0);
  updateInfo(panel);panel._hass.callWS=async()=>{throw Error("sensitive-network-details");};
  assert.equal(await panel.checkUpdates(),false);assert.equal(panel.busy,false);assert.equal(panel.updatesBusy,false);
  assert.match(panel.updatesHtml(),/Nie udało się sprawdzić aktualizacji/);
  assert.doesNotMatch(panel.shadowRoot.innerHTML,/sensitive-network-details/);
});

test("reload is explicit and respects unsaved forms while update polling preserves details and drafts",async()=>{
  const {panel,reloads,calls}=fixture([],NOW,true);panel.render();
  const details=setSettingsOpen(panel,true);
  panel.drafts.capacity_kwh="88";panel.render();
  assert.equal(panel.shadowRoot.getElementById("updates-reload").disabled,true);
  assert.equal(panel.reloadInterface(),false);assert.equal(reloads(),0);
  await panel.refresh();
  assert.equal(panel.drafts.capacity_kwh,"88");assert.equal(panel.shadowRoot.querySelector("details").open,true);
  delete panel.drafts.capacity_kwh;panel.render();
  assert.equal(reloads(),0);
  panel.shadowRoot.getElementById("updates-reload").events.click();
  assert.equal(reloads(),1);
  assert.deepEqual(JSON.parse(JSON.stringify(calls)),[{type:"deye_ems/status"}]);
});

test("an older polling response preserves a newer completed update check without losing new telemetry",async()=>{
  const {panel}=fixture();
  updateInfo(panel,{status:"available",latest_version:"5.2.8",checked_at:new Date(NOW).toISOString()});
  const old={...panel.payload,data:{...panel.payload.data,inputs:{...panel.payload.data.inputs,soc:63}},
    updates:{status:"not_checked",checked_at:null}};
  panel._hass.callWS=async()=>old;
  await panel.refresh();
  assert.equal(panel.payload.updates.latest_version,"5.2.8");assert.equal(panel.payload.data.inputs.soc,63);
  const newerError={...old,updates:{status:"error",latest_version:"5.2.8",stale:true,checked_at:new Date(NOW+1000).toISOString()}};
  panel._hass.callWS=async()=>newerError;await panel.refresh();
  assert.equal(panel.payload.updates.status,"error");
});

test("rendering or refreshing never automatically checks releases or reloads the page",async()=>{
  const {panel,calls,reloads}=fixture();
  panel.payload.backend_version="5.2.8";
  for(let i=0;i<3;i++){panel.render();await panel.refresh();}
  assert.equal(reloads(),0);assert.equal(calls.length,3);
  assert.ok(calls.every(call=>call.type==="deye_ems/status"));
  assert.doesNotMatch(panel.updatesHtml(),/<input|data-save=|Zainstaluj automatycznie/);
});

test("automatic Deye current ceiling is read-only and independent of the controlled setting",()=>{
  const {panel,calls}=fixture();
  Object.assign(panel.payload.data.inputs,{grid_charge_limit_valid:true,
    deye_max_charge_current_a:200,deye_grid_charge_limit_a:200,grid_port_power:4000});
  panel.payload.options.grid_current_max_a=108;
  panel.payload.options.inverter_max_power_kw=12;
  panel.render();
  const html=panel.shadowRoot.innerHTML;
  assert.match(html,/Maksymalny prąd ładowania Deye/);
  assert.match(html,/>200<small>A<\/small>/);
  assert.match(html,/Maksymalny prąd ładowania Deye/);
  assert.doesNotMatch(html,/data-key="grid_current_max_a"|data-save="grid_current_max_a"/);
  assert.match(html,/Moc portu GRID falownika<\/span><b>4 kW/);
  assert.equal(calls.length,0);
});

const storeRow=(available_version="v5.2.7",changes={})=>({id:"1451991710",full_name:"gaszu/deye-ems",category:"integration",domain:"deye_ems",installed:true,available_version,...changes});
function storeFixture(){
  const result=fixture(),{panel}=result;
  panel.isConnected=true;panel._hass.user={is_admin:true};
  panel.payload.updates={status:"available",latest_version:"5.2.8",checked_at:new Date(NOW).toISOString(),stale:false};
  return result;
}
function successfulStore(panel,calls,{legacy=false,alreadyCurrent=false}={}){
  let refreshed=false;
  panel._hass.callWS=async message=>{calls.push(message);
    if(legacy&&message.type.startsWith("marketplace/"))throw {code:"unknown_command"};
    if(message.type.endsWith("/repositories/list"))return [storeRow(alreadyCurrent||refreshed?"v"+panel.payload.updates.latest_version:"v5.2.7")];
    if(message.type.endsWith("/repository/refresh")){refreshed=true;return {};}
    throw Error("Unexpected store request");};
}

test("open admin panel synchronizes only its older installed repository metadata once per confirmed release",async()=>{
  const {panel,calls,reloads}=storeFixture();successfulStore(panel,calls);
  assert.equal(await panel.syncStoreMetadata(),true);
  assert.deepEqual(JSON.parse(JSON.stringify(calls)),[
    {type:"marketplace/repositories/list",categories:["integration"]},
    {type:"marketplace/repository/refresh",repository:"1451991710"},
    {type:"marketplace/repositories/list",categories:["integration"]}]);
  for(let i=0;i<3;i++)assert.equal(await panel.syncStoreMetadata(),false);
  assert.equal(calls.length,3);assert.equal(reloads(),0);assert.equal(panel.busy,false);
  assert.match(panel.updatesHtml(),/Marketplace otrzymał aktualne metadane/);
  assert.ok(calls.every(message=>!JSON.stringify(message).match(/install|download|restart|version\"|mode/)));
  panel.payload.updates.latest_version="5.2.9";successfulStore(panel,calls);
  assert.equal(await panel.syncStoreMetadata(),true);assert.equal(calls.length,6);
});

test("store metadata work is single-flight and never occupies the EMS stop control",async()=>{
  const {panel,calls}=storeFixture();panel.payload.mode="active";panel.render();let finish;
  panel._hass.callWS=message=>{calls.push(message);return new Promise(resolve=>{finish=resolve;});};
  const first=panel.syncStoreMetadata(),second=panel.syncStoreMetadata();
  assert.equal(first,second);assert.equal(calls.length,1);assert.equal(panel.busy,false);
  assert.equal(panel.shadowRoot.getElementById("mode").disabled,false);
  finish([storeRow("v5.2.8")]);assert.equal(await first,true);assert.equal(calls.length,1);
});

test("already current marketplace metadata does not issue refresh and cannot downgrade a newer store release",async()=>{
  for(const version of ["5.2.8","v5.2.8"]){
    const {panel,calls}=storeFixture();panel._hass.callWS=async message=>{calls.push(message);return [storeRow(version)];};
    assert.equal(await panel.syncStoreMetadata(),true);assert.equal(calls.length,1);
  }
});

test("metadata sync requires an open admin panel and a fresh validated available release",async()=>{
  const bad=[{status:"error"},{status:"current"},{stale:true},{latest_version:"v5.2.8"},{latest_version:"5.2.7"},
    {latest_version:"<img src=x>"},{checked_at:new Date(NOW+1).toISOString()},
    {checked_at:new Date(NOW-7200001).toISOString()},{checked_at:null}];
  for(const changes of bad){const {panel,calls}=storeFixture();Object.assign(panel.payload.updates,changes);assert.equal(await panel.syncStoreMetadata(),false);assert.equal(calls.length,0);}
  for(const condition of ["closed","non_admin","unknown_user"]){
    const {panel,calls}=storeFixture();if(condition==="closed")panel.isConnected=false;else panel._hass.user=condition==="non_admin"?{is_admin:false}:undefined;
    assert.equal(await panel.syncStoreMetadata(),false);assert.equal(calls.length,0);
  }
});

test("wrong ambiguous uninstalled or malformed repository metadata never permits a refresh",async()=>{
  const rows=[[],{},[storeRow("5.2.7",{id:"different"})],[storeRow("5.2.7",{full_name:"other/repo"})],
    [storeRow("5.2.7",{domain:"other"})],[storeRow("5.2.7",{category:"plugin"})],
    [storeRow("5.2.7",{installed:false})],[storeRow("malformed")],[storeRow(),storeRow()]];
  for(const response of rows){const {panel,calls}=storeFixture();panel._hass.callWS=async message=>{calls.push(message);return response;};
    assert.equal(await panel.syncStoreMetadata(),false);assert.equal(calls.length,1);await panel.syncStoreMetadata();assert.equal(calls.length,1);}
});

test("legacy HACS fallback is allowed only for unknown_command and uses the same exact repository identity",async()=>{
  const {panel,calls}=storeFixture();successfulStore(panel,calls,{legacy:true});
  assert.equal(await panel.syncStoreMetadata(),true);
  assert.deepEqual(calls.map(message=>message.type),["marketplace/repositories/list","hacs/repositories/list","hacs/repository/refresh","hacs/repositories/list"]);
  assert.equal(calls[2].repository,"1451991710");
  for(const code of ["forbidden","unauthorized","not_loaded","repository_not_found","github_rate_limited"]){
    const {panel,calls}=storeFixture();panel._hass.callWS=async message=>{calls.push(message);throw {code,message:"unsafe-provider-secret"};};
    assert.equal(await panel.syncStoreMetadata(),false);assert.equal(calls.length,1);
    assert.doesNotMatch(panel.updatesHtml(),/unsafe-provider-secret/);assert.equal(panel.updatesError,"");
    if(["forbidden","unauthorized"].includes(code)){await panel.syncStoreMetadata();assert.equal(calls.length,1);}
  }
});

test("an unknown refresh endpoint rediscovers the same repository through legacy HACS before refreshing",async()=>{
  const {panel,calls}=storeFixture();let done=false;
  panel._hass.callWS=async message=>{calls.push(message);if(message.type==="marketplace/repository/refresh")throw {code:"unknown_command"};
    if(message.type.endsWith("/repositories/list"))return [storeRow(done?"v5.2.8":"v5.2.7")];done=true;return {};};
  assert.equal(await panel.syncStoreMetadata(),true);
  assert.deepEqual(calls.map(message=>message.type),["marketplace/repositories/list","marketplace/repository/refresh","hacs/repositories/list","hacs/repository/refresh","hacs/repositories/list"]);
});

test("transient metadata errors have bounded cooldowns while rate limits wait at least an hour",async()=>{
  const {panel,calls,advance,timers}=storeFixture();panel._hass.callWS=async message=>{calls.push(message);throw {code:"network",message:"secret"};};
  await panel.syncStoreMetadata();assert.equal(calls.length,1);assert.ok(timers.some(timer=>timer.ms===300000&&!timer.cleared));
  await panel.syncStoreMetadata();assert.equal(calls.length,1);advance(300000);await panel.syncStoreMetadata();assert.equal(calls.length,2);
  advance(900000);await panel.syncStoreMetadata();assert.equal(calls.length,3);advance(900000);await panel.syncStoreMetadata();assert.equal(calls.length,3);
  assert.doesNotMatch(panel.updatesHtml(),/secret/);
  const limited=storeFixture();limited.panel._hass.callWS=async message=>{limited.calls.push(message);throw {code:"github_rate_limited"};};
  await limited.panel.syncStoreMetadata();assert.ok(limited.timers.some(timer=>timer.ms===3600000&&!timer.cleared));
  limited.advance(3599999);await limited.panel.syncStoreMetadata();assert.equal(limited.calls.length,1);
});

test("metadata responses after unmount cancellation or release changes never trigger another request",async()=>{
  for(const reason of ["disconnect","changed_release","stale"]){
    const {panel,calls}=storeFixture();let finish;
    panel._hass.callWS=message=>{calls.push(message);return new Promise(resolve=>{finish=resolve;});};
    const pending=panel.syncStoreMetadata();
    if(reason==="disconnect"){panel.isConnected=false;panel.disconnectedCallback();}
    else if(reason==="changed_release")panel.payload.updates.latest_version="5.2.9";else panel.payload.updates.stale=true;
    finish([storeRow()]);assert.equal(await pending,false);assert.equal(calls.length,1);
  }
});

test("metadata request timeout is bounded and its cancellation leaves update and EMS controls available",async()=>{
  const {panel,calls,timers}=storeFixture();panel._hass.callWS=message=>{calls.push(message);return new Promise(()=>{});};
  const pending=panel.syncStoreMetadata(),timeout=timers.find(timer=>timer.ms===30000&&!timer.cleared);
  assert.ok(timeout);timeout.fn();assert.equal(await pending,false);assert.equal(calls.length,1);
  assert.equal(panel.busy,false);assert.equal(panel.updatesBusy,false);
});

test("successful metadata fetch does not claim the store offers an unconfirmed newer version",async()=>{
  const {panel,calls}=storeFixture();panel._hass.callWS=async message=>{calls.push(message);return message.type.endsWith("/repositories/list")?[storeRow()]:{};};
  assert.equal(await panel.syncStoreMetadata(),false);assert.equal(calls.length,3);
  assert.doesNotMatch(panel.updatesHtml(),/Marketplace otrzymał aktualne metadane/);
  assert.match(panel.updatesHtml(),/Sprawdź dostępne wersje i zgodność/);
});

test("normal status polling can trigger metadata synchronization without a separate release check command",async()=>{
  const {panel,calls}=storeFixture();let done=false;
  panel._hass.callWS=async message=>{calls.push(message);if(message.type==="deye_ems/status")return panel.payload;
    if(message.type.endsWith("/repositories/list"))return [storeRow(done?"v5.2.8":"v5.2.7")];done=true;return {};};
  await panel.refresh();await panel.storeSyncFlight;
  assert.equal(calls.filter(message=>message.type==="marketplace/repository/refresh").length,1);
  assert.ok(calls.every(message=>message.command!=="check_updates"));
});

test("automatic release schedule displays only validated manager fields",()=>{
  const {panel}=fixture();let html=updateInfo(panel,{automatic:true,interval_seconds:3600,next_check_at:new Date(NOW+3600000).toISOString()});
  assert.match(html,/Automatyczne sprawdzanie wydań co godzinę/);assert.match(html,/następne:/);
  html=updateInfo(panel,{automatic:true,interval_seconds:3600,next_check_at:"unsafe-provider-text"});assert.doesNotMatch(html,/unsafe-provider-text|następne:/);
  html=updateInfo(panel,{automatic:"true",interval_seconds:3600});assert.doesNotMatch(html,/Automatyczne sprawdzanie/);
});

test("battery authority labels distinguish raw Deye setting from grid minus-five-percent and real BMS limits",()=>{
  const {panel,calls}=fixture();Object.assign(panel.payload.data.inputs,{battery_limit_source:"deye_setting",bms_valid:true,bms_cap_a:200,
    grid_charge_limit_valid:true,deye_max_charge_current_a:200,deye_grid_charge_limit_a:200});panel.render();
  assert.match(panel.shadowRoot.innerHTML,/Limit z nastawy Deye/);assert.match(panel.shadowRoot.innerHTML,/>200<small>A/);
  assert.match(panel.shadowRoot.innerHTML,/Maksymalny prąd ładowania Deye/);assert.match(panel.shadowRoot.innerHTML,/>200<small>A/);
  assert.doesNotMatch(panel.shadowRoot.innerHTML,/<span class="label">Limit BMS/);
  assert.match(panel.shadowRoot.innerHTML,/Brak osobnej encji CCL BMS/);
  for(const [source,label] of [["deye_bms","Limit BMS z Deye"],["external_bms","Limit z zewnętrznego BMS"]]){
    panel.payload.data.inputs.battery_limit_source=source;panel.render();assert.ok(panel.shadowRoot.innerHTML.includes(label));
  }
  panel.payload.data.inputs.battery_limit_source="<img src=x>";panel.render();assert.match(panel.shadowRoot.innerHTML,/Limit baterii/);
  assert.doesNotMatch(panel.shadowRoot.innerHTML,/<img src=x>/);assert.equal(calls.length,0);
});

test("retired model charging power is not editable or rendered from persisted legacy options",()=>{
  const {panel,calls}=fixture();
  const inputKeys=()=>panel.shadowRoot.querySelectorAll("input[data-key]").map(input=>input.dataset.key);
  for(const value of [5.3,0.1,999,"malformed"]){
    panel.payload.options.charge_max_kw=value;panel.render();
    assert.equal(inputKeys().includes("charge_max_kw"),false);
    assert.equal(inputKeys().includes("discharge_max_kw"),true);
    assert.doesNotMatch(panel.shadowRoot.innerHTML,/Modelowy limit ładowania|data-key="charge_max_kw"/);
    assert.match(panel.shadowRoot.innerHTML,/Ładowanie z PV i z sieci korzysta ze wspólnego limitu baterii/);
    assert.match(panel.shadowRoot.innerHTML,/PV i z sieci korzysta ze wspólnego limitu baterii/);
  }
  assert.doesNotMatch(source,/\bcharge_max_kw\b/);
  assert.equal(calls.length,0);
});

test("PV priority diagnostics show validated battery-side powers without controls or extra requests",()=>{
  const {panel,calls}=fixture();
  Object.assign(panel.payload.data.control,{pv_surplus_credit_w:2300,net_grid_need_w:1700});
  panel.render();
  const html=panel.pvPriorityHtml();
  assert.match(html,/szacunek zachowawczy\)<\/span><strong class="model-power-value">2,3 <small>kW/);
  assert.match(html,/potrzeba doładowania z sieci<\/span><strong class="model-power-value">1,7 <small>kW/);
  assert.match(html,/po stronie baterii/);
  assert.match(html,/Szacunki po stronie baterii/);
  assert.match(html,/przed ograniczeniami sprzętowymi/);
  const visible=panel.shadowRoot.innerHTML.split('<div class="ems-section-content">')[0];
  assert.doesNotMatch(panel.shadowRoot.innerHTML,/aria-label="Priorytet PV"|Nadwyżka PV do ładowania|Wyliczona potrzeba doładowania z sieci|Szacunki po stronie baterii/);
  assert.match(visible,/id="ems-forecast"/);
  assert.equal(panel.payload.data.control.pv_surplus_credit_w,2300);
  assert.equal(panel.payload.data.control.net_grid_need_w,1700);
  assert.doesNotMatch(html,/<input|<button/);
  assert.equal(calls.length,0);
});

test("PV priority preserves genuine zero and never renders malformed diagnostics as measured zero",()=>{
  const {panel}=fixture();
  Object.assign(panel.payload.data.control,{pv_surplus_credit_w:0,net_grid_need_w:0});
  assert.equal((panel.pvPriorityHtml().match(/<strong class="model-power-value">0 <small>kW/g)||[]).length,2);
  for(const value of [undefined,null,true,false,"2300","",-1,NaN,Infinity]){
    Object.assign(panel.payload.data.control,{pv_surplus_credit_w:value,net_grid_need_w:value});
    const html=panel.pvPriorityHtml();
    assert.equal((html.match(/<strong class="model-power-value model-power-unavailable">Brak wyliczenia/g)||[]).length,2,String(value));
    assert.match(html,/Silnik nie zwrócił wyliczonego zapotrzebowania/);
    assert.doesNotMatch(html,/<strong class="model-power-value">0 <small>kW/);
  }
});

test("PV priority hides stale future and telemetry-invalid powers",()=>{
  const {panel}=fixture();
  Object.assign(panel.payload.data.control,{pv_surplus_credit_w:2300,net_grid_need_w:1700});
  for(const updated of [new Date(NOW-30001).toISOString(),new Date(NOW+1).toISOString(),null,"malformed"]){
    panel.payload.data.updated_at=updated;
    assert.equal((panel.pvPriorityHtml().match(/<strong class="model-power-value model-power-unavailable">Brak wyliczenia/g)||[]).length,2);
  }
  panel.payload.data.updated_at=new Date(NOW).toISOString();
  panel.payload.data.inputs.telemetry_valid=false;
  assert.equal((panel.pvPriorityHtml().match(/<strong class="model-power-value model-power-unavailable">Brak wyliczenia/g)||[]).length,2);
  panel.payload.data.inputs.telemetry_valid=true;
  assert.match(panel.pvPriorityHtml(),/<strong class="model-power-value">2,3 <small>kW/);
});

test("PV priority explains which guard or mode prevents calculation",()=>{
  const {panel}=fixture(),data=panel.payload.data;
  data.control.net_grid_need_w=null;
  for(const [status,reason] of [["deadline_invalid","Brak poprawnego terminu"],["target_invalid","Brak poprawnego celu"],["soc_invalid","Brak poprawnego odczytu SoC"],["safety_only","Silnik sprawdza zabezpieczenia"]]){
    data.control.net_grid_need_status=status;
    assert.ok(panel.pvPriorityHtml().includes(reason));
  }
  data.control.top_balance_phase="waiting_for_taper";
  assert.match(panel.pvPriorityHtml(),/TOP BALANCE steruje ładowaniem zamiast zwykłego planu/);
  data.inputs.telemetry_valid=false;
  assert.match(panel.pvPriorityHtml(),/Brak poprawnych, aktualnych pomiarów/);
  data.updated_at=new Date(NOW-30001).toISOString();
  assert.match(panel.pvPriorityHtml(),/Brak świeżego odczytu silnika EMS/);
});

test("PV priority uses runtime attribution without substituting CT raw PV or a register-derived power",()=>{
  const {panel}=fixture();
  Object.assign(panel.payload.data.control,{pv_surplus_credit_w:2300,net_grid_need_w:1700});
  const initial=panel.pvPriorityHtml();
  panel.payload.options.topology="load_with_external_ct";
  Object.assign(panel.payload.data.inputs,{grid_power:25000,grid_port_power:12000,battery_power:-9000,current_a:190,pv_power:20000});
  panel._hass.states["sensor.raw_pv"]={state:"20000",attributes:{unit_of_measurement:"W"}};
  assert.equal(panel.pvPriorityHtml(),initial);
  delete panel.payload.data.control.pv_surplus_credit_w;
  delete panel.payload.data.control.net_grid_need_w;
  assert.equal((panel.pvPriorityHtml().match(/<strong class="model-power-value model-power-unavailable">Brak wyliczenia/g)||[]).length,2);
});

test("PV-covered charge need is distinct from a reached SoC target",()=>{
  const {panel}=fixture();
  panel.payload.mode="active";
  panel.payload.data.control.reason="pv_covers_charge_need";panel.render();
  assert.match(panel.shadowRoot.innerHTML,/PV pokrywa potrzebę ładowania/);
  assert.doesNotMatch(panel.shadowRoot.innerHTML,/Cel SoC osiągnięty|Cel osiągnięty — wznowienie/);
});

function currentStatus(panel,changes={}){
  panel.payload.mode="active";
  Object.assign(panel.payload.data.control,{reason:"scheduled_hold",grid_charge_enabled:false,
    read_setting_a:0,current_hold_reason:"scheduled_regular",next_current_change_at:"2026-11-10T22:30:00+01:00",...changes});
  return panel.currentStatusText(panel.payload.data.control.reason);
}

test("zero current with a positive requested current says disabled and shows the server deadline",()=>{
  const {panel}=fixture();
  const text=currentStatus(panel,{next_a:20});
  assert.match(text,/Doładowanie baterii z sieci jest wyłączone/);
  assert.match(text,/Następna zmiana prądu najwcześniej o 22:30/);
  assert.doesNotMatch(text,/utrzymywana|:00 lub :30|włączone/);
  panel.render();assert.match(panel.shadowRoot.innerHTML,/Doładowanie baterii z sieci jest wyłączone/);
  assert.match(currentStatus(panel,{current_hold_reason:"waiting_retry",next_current_change_at:"2026-11-10T22:10:00+01:00"}),/Następna zmiana prądu najwcześniej o 22:10/);
  panel.render();
  const regulation=panel.shadowRoot.innerHTML.split("<h2>Regulacja ładowania</h2>")[1].split("</section>")[0];
  assert.doesNotMatch(regulation,/Zwykła korekta|Termin kolejnej próby|Reguły ładowania|SPECIFICATION\.md/);
  assert.doesNotMatch(panel.shadowRoot.innerHTML,/Zwykłe zmiany o :00 i :30|Wyliczona nastawa na bieżące pół godziny/);
});

test("grid charge switch and register are distinct and never assert physical energy flow",()=>{
  const {panel}=fixture();
  let text=currentStatus(panel,{grid_charge_enabled:true,read_setting_a:27});
  assert.match(text,/jest włączone\. Limit 27 A/);
  text=currentStatus(panel,{grid_charge_enabled:false,read_setting_a:27});
  assert.match(text,/Limit 27 A zapisany, doładowanie baterii z sieci jest wyłączone/);
  for(const flag of [null,undefined,"true",1]){
    panel.payload.data.inputs.battery_power=-9000;panel.payload.data.inputs.grid_power=12000;
    text=currentStatus(panel,{grid_charge_enabled:flag,read_setting_a:27});
    assert.match(text,/Brak potwierdzenia włączenia/);
    assert.doesNotMatch(text,/jest włączone|jest wyłączone|pobiera|ładuje z mocą/);
  }
});

test("stale invalid or future telemetry suppresses charging and schedule claims",()=>{
  const {panel}=fixture();
  currentStatus(panel,{grid_charge_enabled:true,read_setting_a:27});
  for(const at of [NOW-30001,NOW+1]){
    panel.payload.data.updated_at=new Date(at).toISOString();
    const text=panel.currentStatusText("scheduled_hold");
    assert.match(text,/Brak aktualnego stanu sterowania/);
    assert.doesNotMatch(text,/włączone|27 A|22:30/);
  }
  panel.payload.data.updated_at=new Date(NOW).toISOString();panel.payload.data.inputs.telemetry_valid=false;
  assert.match(panel.currentStatusText("scheduled_hold"),/Brak poprawnych, świeżych pomiarów/);
  panel.payload.data.inputs.telemetry_valid=true;panel.payload.data.control.current_hold_reason="telemetry_invalid";
  assert.match(panel.currentStatusText("scheduled_hold"),/Brak poprawnych, świeżych pomiarów/);
});

test("measured connection limit replaces the enabled switch and wait message",()=>{
  const {panel}=fixture();
  const text=currentStatus(panel,{grid_charge_enabled:true,current_hold_reason:"connection_headroom_blocked"});
  assert.equal(text,"Doładowanie z sieci wstrzymane — brak zapasu mocy na przyłączu");
  panel.render();
  assert.match(panel.shadowRoot.innerHTML,/Wstrzymane/);
  assert.equal(currentStatus(panel,{current_hold_reason:"inverter_grid_headroom_blocked"}),
    "Doładowanie z sieci wstrzymane — brak zapasu mocy na porcie GRID falownika");
  panel.payload.data.inputs.telemetry_valid=false;
  assert.match(panel.currentStatusText("scheduled_hold"),/Brak poprawnych, świeżych pomiarów/);
});

test("valid-data wait never invents a continuous-observation countdown",()=>{
  const {panel}=fixture();
  let text=currentStatus(panel,{current_hold_reason:"waiting_valid_measurements",recovery_remaining_s:43.2});
  assert.match(text,/poprawne, świeże pomiary\./);
  assert.doesNotMatch(text,/pozostało|22:30|Następna zmiana/);
  for(const value of [null,undefined,0,-1,121,"40",NaN]){
    text=currentStatus(panel,{current_hold_reason:"waiting_valid_measurements",recovery_remaining_s:value});
    assert.match(text,/Oczekiwanie na poprawne, świeże pomiary\./);assert.doesNotMatch(text,/pozostało|22:30/);
  }
});

test("missing malformed past and unreasonable deadlines never invent the next half hour",()=>{
  const {panel}=fixture();
  for(const at of [null,undefined,"22:30","garbage",new Date(NOW-1).toISOString(),new Date(NOW).toISOString(),new Date(NOW+49*3600000).toISOString()]){
    const text=currentStatus(panel,{next_current_change_at:at});
    assert.match(text,/Termin kolejnej zmiany prądu nie jest jeszcze potwierdzony/);
    assert.doesNotMatch(text,/najwcześniej|:00 lub :30|22:30/);
  }
});

test("server deadlines use Warsaw time and identify a different local day",()=>{
  const {panel}=fixture();
  assert.match(currentStatus(panel,{next_current_change_at:"2026-11-11T00:30:00+01:00"}),/dnia 11\.11\.2026 o 00:30/);
  const summer=Date.parse("2026-06-01T20:00:00Z"),{panel:summerPanel}=fixture([],summer);
  summerPanel.payload.data.updated_at=new Date(summer).toISOString();
  assert.match(currentStatus(summerPanel,{next_current_change_at:"2026-06-01T20:30:00Z"}),/najwcześniej o 22:30/);
});

test("observation does not describe active charging even with a positive setting and battery charge",()=>{
  const {panel}=fixture();currentStatus(panel,{grid_charge_enabled:true,read_setting_a:27});
  panel.payload.mode="shadow";
  const text=panel.currentStatusText("scheduled_hold");
  assert.match(text,/Tryb obserwacji — EMS nie steruje ładowaniem/);
  assert.doesNotMatch(text,/włączone|27 A|22:30/);
});

test("BMS hardware and ownership reasons keep priority over an ordinary scheduled wait",()=>{
  const {panel}=fixture();currentStatus(panel);
  panel.payload.data.inputs.telemetry_valid=false;
  for(const [reason,label] of [["bms_blocked","Blokada ładowania baterii"],["hardware_mode_mismatch","Tryby falownika wymagają sprawdzenia"],["ownership_conflict","Konflikt sterowników"]]){
    assert.equal(panel.currentStatusText("safety_"+reason),label);
    panel.payload.data.control.runtime_reason=reason;panel.render();
    assert.match(panel.shadowRoot.innerHTML,new RegExp(label));
  }
});

test("invalid telemetry labels accept controlled source reasons and never echo arbitrary provider data",()=>{
  const {panel}=fixture();currentStatus(panel);panel.payload.data.inputs.telemetry_valid=false;
  panel.payload.data.inputs.telemetry_issues=[{source:"battery_power",reason:"stale"},{source:"battery_power",reason:"stale"},{source:"charge_power",reason:"time_skew"},{source:"private_entity",reason:"stale"},{source:"grid_power",reason:"private_token"}];
  const text=panel.currentStatusText("scheduled_hold");
  assert.match(text,/moc baterii: oczekiwanie na nowy raport/);assert.match(text,/zgodność czasowa mocy: odczyty z różnych chwil/);
  assert.equal((text.match(/moc baterii/g)||[]).length,1);
  assert.doesNotMatch(text,/private_entity|private_token|22:30|włączone/);
});

test("first start is preparation and unknown diagnostic values are not rendered",()=>{
  const {panel}=fixture();
  let text=currentStatus(panel,{reason:"initial_charge_start",current_hold_reason:"initial_start",next_current_change_at:null});
  assert.match(text,/Przygotowanie pierwszego startu w tanim oknie/);assert.doesNotMatch(text,/jest włączone/);
  text=currentStatus(panel,{current_hold_reason:"private_internal_value",next_current_change_at:null});
  assert.doesNotMatch(text,/private_internal_value/);
});

function telemetryRow(changes={}){
  return {source:"voltage",entity_id:"sensor.site_battery_voltage",value:53.7,unit:"V",expected_unit:"V",
    last_reported:new Date(NOW-241000).toISOString(),age_seconds:241,max_age_seconds:240,
    valid:false,reason:"stale",platform:"esphome",...changes};
}
function telemetryData(panel,rows=[telemetryRow()],hints=[]){
  panel.payload.data.inputs.telemetry_details=rows;panel.payload.data.inputs.telemetry_hints=hints;
  panel.payload.data.inputs.telemetry_valid=rows.every(row=>row.valid===true);panel.render();return panel.telemetryDiagnosticsHtml();
}
test("measurement diagnostics identify the stale 241 second voltage and unchanged 240 second limit",()=>{
  const {panel,calls}=fixture();const html=telemetryData(panel);
  assert.match(html,/Diagnostyka pomiarów/);assert.match(html,/sensor\.site_battery_voltage/);assert.match(html,/Napięcie baterii/);
  assert.match(html,/53,7 V/);assert.match(html,/>241 s<\/td>/);assert.match(html,/>240 s<\/td>/);
  assert.match(html,/Oczekiwanie na nowy raport z encji/);assert.match(html,/Czas ostatniej kontroli/);
  assert.ok(panel.shadowRoot.innerHTML.indexOf("Harmonogram taryfy")<panel.shadowRoot.innerHTML.indexOf("Diagnostyka pomiarów"));
  assert.equal(calls.length,0);
});
test("wrong units and absent report time remain distinct without inventing zero age or a threshold",()=>{
  const {panel}=fixture();let html=telemetryData(panel,[telemetryRow({reason:"wrong_unit",unit:"mV",expected_unit:"V",value:53700})]);
  assert.match(html,/53[\s\u00a0]700 mV/);assert.match(html,/Błędna jednostka — oczekiwano V/);
  html=telemetryData(panel,[telemetryRow({last_reported:null,age_seconds:null,max_age_seconds:null,value:null,reason:"missing"})]);
  assert.match(html,/brak czasu odczytu/);assert.match(html,/bez stałego limitu/);assert.match(html,/Brak odczytu/);
  assert.doesNotMatch(html,/>0 s<\/td>/);assert.doesNotMatch(html,/>0 V<\/td>/);
});
test("group time coherence diagnostics show observed and allowed skew without changing guards",()=>{
  const {panel}=fixture();const html=telemetryData(panel,[telemetryRow({source:"charge_power",entity_id:null,value:null,unit:null,
    reason:"time_skew",last_reported:null,age_seconds:null,max_age_seconds:null,platform:null,
    observed_time_skew_seconds:17.5,max_time_skew_seconds:10})]);
  assert.match(html,/Odczyty pochodzą z różnych chwil — różnica 17,5 s, limit 10 s/);
  assert.match(html,/brak przypisanej encji/);
});
test("ESPHome read-only hints require an actual ESPHome source and never recommend modifying firmware",()=>{
  const {panel}=fixture(),hint={provider:"esphome",reason:"stale",sources:["voltage"],message:"private-provider-message"};
  let html=telemetryData(panel,[telemetryRow()],[hint]);assert.match(html,/częstotliwość raportowania w integracji źródłowej/);assert.doesNotMatch(html,/połączenie tylko do odczytu/);
  assert.doesNotMatch(html,/force_update|update_interval/);
  assert.doesNotMatch(html,/private-provider-message/);
  html=telemetryData(panel,[telemetryRow({platform:"mqtt"})],[hint]);assert.doesNotMatch(html,/force_update|update_interval/);
  html=telemetryData(panel,[telemetryRow({platform:"mqtt"})],[{provider:"generic",reason:"stale",sources:["voltage"],message:"private-provider-message"}]);
  assert.match(html,/częstotliwość raportowania w integracji źródłowej/);assert.doesNotMatch(html,/force_update|ESPHome|private-provider-message/);
  html=telemetryData(panel,[telemetryRow({valid:true,reason:null,age_seconds:1}),telemetryRow({source:"grid_power",platform:"mqtt"})],[hint]);
  assert.doesNotMatch(html,/force_update|update_interval/);
});
test("stale future and missing whole snapshots never present cached telemetry ages values or repair hints as current",()=>{
  const {panel}=fixture();telemetryData(panel,[telemetryRow()],[{provider:"esphome",reason:"stale",sources:["voltage"]}]);
  for(const stamp of [new Date(NOW-30001).toISOString(),new Date(NOW+1).toISOString(),"unknown",null]){
    panel.payload.data.updated_at=stamp;const html=panel.telemetryDiagnosticsHtml();
    assert.match(html,/Brak bieżącej diagnostyki/);assert.doesNotMatch(html,/241 s|53,7|sensor\.site_battery_voltage|force_update/);
  }
});
test("diagnostic healthy rows expand locally and preserve expansion and focused drafts during polling",async()=>{
  const {panel,calls}=fixture();telemetryData(panel,[telemetryRow(),telemetryRow({source:"grid_power",entity_id:"sensor.site_grid_power",value:0,unit:"W",reason:null,valid:true,age_seconds:4,max_age_seconds:30})]);
  assert.doesNotMatch(panel.telemetryDiagnosticsHtml(),/sensor\.site_grid_power/);
  panel.shadowRoot.getElementById("telemetry-diagnostics-toggle").events.click();
  assert.equal(panel.telemetryExpanded,true);assert.match(panel.telemetryDiagnosticsHtml(),/sensor\.site_grid_power/);
  assert.match(panel.telemetryDiagnosticsHtml(),/>0 W<\/td>/);assert.equal(calls.length,0);
  const field=panel.shadowRoot.querySelector('input[data-key="capacity_kwh"]');field.value="88";field.events.input();panel.shadowRoot.activeElement=field;
  const html=panel.shadowRoot.innerHTML;await panel.refresh();assert.equal(panel.shadowRoot.innerHTML,html);assert.equal(panel.telemetryExpanded,true);assert.equal(panel.drafts.capacity_kwh,"88");
  panel.shadowRoot.activeElement=null;panel.render();assert.equal(panel.shadowRoot.querySelector('input[data-key="capacity_kwh"]').value,"88");
  panel.shadowRoot.getElementById("telemetry-diagnostics-toggle").events.click();assert.equal(panel.telemetryExpanded,false);
  assert.doesNotMatch(panel.telemetryDiagnosticsHtml(),/sensor\.site_grid_power/);assert.match(panel.telemetryDiagnosticsHtml(),/sensor\.site_battery_voltage/);
  assert.equal(panel.shadowRoot.nodes.filter(node=>node.attrs.tag==="details").length,0);
});
test("new failed diagnostics become visible despite a focused settings field and no automatic control requests",async()=>{
  const {panel,calls}=fixture();telemetryData(panel,[telemetryRow({valid:true,reason:null,age_seconds:4})]);
  panel.shadowRoot.activeElement=panel.shadowRoot.querySelector('input[data-key="capacity_kwh"]');
  panel._hass.callWS=async()=>({...panel.payload,data:{...panel.payload.data,inputs:{...panel.payload.data.inputs,telemetry_valid:false,telemetry_details:[telemetryRow()]}}});
  await panel.refresh();assert.match(panel.shadowRoot.innerHTML,/241 s/);assert.match(panel.shadowRoot.innerHTML,/Oczekiwanie na nowy raport z encji/);
  assert.equal(calls.length,0);
});
test("diagnostics escape identifiers units platforms and reason metadata but never print raw invalid sensor strings",()=>{
  const {panel}=fixture();const html=telemetryData(panel,[telemetryRow({source:'<img src=x>',entity_id:'sensor.bad" onclick="x',value:'<script>secret-value</script>',unit:'<svg onload=x>',
    platform:'<img src=x>',reason:"wrong_unit",expected_unit:'V<script>x</script>'})]);
  assert.match(html,/&lt;img/);assert.match(html,/sensor\.bad&quot;/);assert.match(html,/&lt;svg/);assert.match(html,/V&lt;script/);
  assert.doesNotMatch(html,/<img|<svg|<script|secret-value/);
});
test("healthy diagnostic lists stay collapsed by default and unknown detail formats do not trigger requests",()=>{
  const {panel,calls}=fixture();let html=telemetryData(panel,[telemetryRow({valid:true,reason:null,age_seconds:3})]);
  assert.match(html,/Wszystkie źródła prawidłowe/);assert.doesNotMatch(html,/sensor\.site_battery_voltage/);assert.equal(panel.telemetryExpanded,false);
  for(const details of [null,"unexpected",{},[null,1,"wrong",{}]]){
    panel.payload.data.inputs.telemetry_details=details;html=panel.telemetryDiagnosticsHtml();assert.match(html,/Brak szczegółów pomiarów/);
  }
  assert.equal(calls.length,0);
});
test("healthy individual rows cannot override an unconfirmed overall telemetry result",()=>{
  const {panel}=fixture();telemetryData(panel,[telemetryRow({valid:true,reason:null,age_seconds:1})]);panel.payload.data.inputs.telemetry_valid=false;
  const html=panel.telemetryDiagnosticsHtml();assert.match(html,/Brak potwierdzenia kompletu pomiarów/);assert.doesNotMatch(html,/Wszystkie źródła prawidłowe/);
});

function nativeTelemetryRow(changes={}){
  return telemetryRow({valid:true,reason:null,timestamp_source:"esphome_live",stream_samples:2,
    last_reported:new Date(NOW-5000).toISOString(),age_seconds:5,
    ha_last_reported:new Date(NOW-241000).toISOString(),ha_age_seconds:241,...changes});
}
function reportStreamData(panel,changes={}){
  panel.payload.data.inputs.report_stream={status:"ready",providers:1,connected_providers:1,bindings:3,verified_sources:1,...changes};
  panel.render();return panel.reportStreamHtml();
}
test("confirmed ESPHome reports distinguish EMS reception age from an older unchanged HA state",()=>{
  const {panel,calls}=fixture();panel.telemetryExpanded=true;const statesBefore=JSON.stringify(panel._hass.states);
  reportStreamData(panel);const html=telemetryData(panel,[nativeTelemetryRow()]);
  assert.match(html,/Raport odebrany przez EMS/);assert.match(html,/Wiek znacznika HA: 241 s/);
  assert.match(html,/>5 s<br>/);assert.match(html,/53,7 V/);assert.match(html,/Prawidłowy/);
  assert.match(html,/nie czas odczytu Modbus/);assert.match(html,/Dodatkowe połączenie tylko do odczytu/);
  assert.match(html,/Limity świeżości: moc 30 s, napięcie 240 s/);
  assert.match(html,/Dwa zgodne raporty potwierdzają odbiór/);
  assert.doesNotMatch(html,/EMS używa zachowawczo starszego czasu ich odbioru/);
  assert.equal(calls.length,0);assert.equal(JSON.stringify(panel._hass.states),statesBefore);
});
test("one ESPHome packet cannot be presented as a verified native source even if the payload claims valid",()=>{
  const {panel}=fixture();reportStreamData(panel,{status:"warming_up",verified_sources:0});
  const html=telemetryData(panel,[nativeTelemetryRow({stream_samples:1})]);
  assert.match(html,/Oczekiwanie na kolejne zgodne raporty/);assert.match(html,/oczekiwanie na dwa zgodne raporty ESPHome/);
  assert.match(html,/Znacznik HA/);assert.match(html,/>241 s<\/td>/);
  assert.doesNotMatch(html,/Raport odebrany przez EMS|>5 s|Prawidłowy|Wszystkie źródła prawidłowe/);
});
test("malformed ESPHome proof fields and another source platform never acquire a native timestamp",()=>{
  const {panel}=fixture();reportStreamData(panel);
  for(const change of [{stream_samples:null},{stream_samples:"2"},{stream_samples:1.5},{last_reported:"unknown"},{last_reported:new Date(NOW+1).toISOString()},{age_seconds:NaN},{age_seconds:-1},{platform:"mqtt"}]){
    const html=telemetryData(panel,[nativeTelemetryRow(change)]);
    assert.doesNotMatch(html,/Raport odebrany przez EMS|Prawidłowy/);assert.match(html,/Znacznik HA/);
  }
});
test("an unknown timestamp origin cannot be labelled as a valid HA or ESPHome reception proof",()=>{
  const {panel}=fixture();const html=telemetryData(panel,[nativeTelemetryRow({timestamp_source:'<img src=x onerror="x">'})]);
  assert.match(html,/źródło znacznika czasu niepotwierdzone/);assert.match(html,/>241 s<\/td>/);
  assert.doesNotMatch(html,/Raport odebrany przez EMS|Prawidłowy|<img|onerror/);
});
test("original HA timestamps remain the fallback and no ESPHome proof is guessed for MQTT",()=>{
  const {panel}=fixture();reportStreamData(panel,{status:"not_applicable",providers:0,connected_providers:0,bindings:0,verified_sources:0});
  const html=telemetryData(panel,[telemetryRow({platform:"mqtt",timestamp_source:"home_assistant",stream_samples:0})],[{provider:"generic",reason:"stale",sources:["voltage"]}]);
  assert.match(html,/nie jest używany dodatkowy odbiór ESPHome; obowiązują znaczniki HA/);
  assert.match(html,/Oczekiwanie na nowy raport z encji/);assert.match(html,/Znacznik HA/);assert.match(html,/>241 s<\/td>/);
  assert.match(html,/częstotliwość raportowania w integracji źródłowej/);assert.doesNotMatch(html,/Raport odebrany przez EMS|force_update|Źródło ESPHome:/);
});
test("report connection states and zero counts are explicit without exposing provider connection data",()=>{
  const {panel,calls}=fixture();
  for(const [status,label] of [["connecting",/Łączenie ze źródłem ESPHome/],["warming_up",/Oczekiwanie na kolejne zgodne raporty/],["unavailable",/niedostępny; obowiązują pierwotne kontrole/],["ready",/Odbiór raportów działa/]]){
    const html=reportStreamData(panel,{status,host:"private-host.example",password:"do-not-print",noise_psk:"private-key",message:"private-provider-text"});
    assert.match(html,label);assert.doesNotMatch(html,/private-host|do-not-print|private-key|private-provider-text/);
    assert.match(html,/Dwa zgodne raporty potwierdzają odbiór/);
  }
  const zero=reportStreamData(panel,{status:"warming_up",providers:0,connected_providers:0,bindings:0,verified_sources:0});
  assert.match(zero,/Połączenia<\/span><b>0 \/ 0/);assert.match(zero,/Przypisane źródła<\/span><b>0/);assert.equal(calls.length,0);
});
test("invalid report counters and statuses never appear as ready or leak raw provider text",()=>{
  const {panel}=fixture();
  for(const field of ["providers","connected_providers","bindings","verified_sources"]){
    for(const value of [-1,NaN,Infinity,1.5,"1",null,1000001]){
      const html=reportStreamData(panel,{[field]:value});assert.doesNotMatch(html,/Odbiór raportów działa/);assert.match(html,/—/);
    }
  }
  const html=reportStreamData(panel,{status:'<img src=x onerror="x">'});assert.match(html,/Brak potwierdzonego statusu/);assert.doesNotMatch(html,/<img|onerror/);
  assert.doesNotMatch(reportStreamData(panel,{connected_providers:2}),/Odbiór raportów działa/);
});
test("stale whole snapshots hide cached native report values ages proof and connection counts",()=>{
  const {panel}=fixture();panel.telemetryExpanded=true;reportStreamData(panel);telemetryData(panel,[nativeTelemetryRow()]);
  panel.payload.data.updated_at=new Date(NOW-30001).toISOString();
  const html=panel.telemetryDiagnosticsHtml();assert.match(html,/Brak bieżącej diagnostyki/);
  assert.doesNotMatch(html,/Raport odebrany przez EMS|5 s|241 s|Połączenia|Odbiór raportów działa/);
  assert.match(panel.reportStreamHtml(),/Brak bieżącego statusu/);assert.doesNotMatch(panel.reportStreamHtml(),/Połączenia<\/span>|Potwierdzone źródła<\/span>/);
});
test("native source expansion remains open while focused edits and readonly status polling are preserved",async()=>{
  const {panel,calls}=fixture();reportStreamData(panel);telemetryData(panel,[nativeTelemetryRow()]);
  panel.shadowRoot.getElementById("telemetry-diagnostics-toggle").events.click();assert.equal(panel.telemetryExpanded,true);
  const field=panel.shadowRoot.querySelector('input[data-key="capacity_kwh"]');field.value="77";field.events.input();panel.shadowRoot.activeElement=field;
  const html=panel.shadowRoot.innerHTML;await panel.refresh();assert.equal(panel.shadowRoot.innerHTML,html);assert.equal(panel.telemetryExpanded,true);
  panel.shadowRoot.activeElement=null;panel.render();assert.match(panel.telemetryDiagnosticsHtml(),/Raport odebrany przez EMS/);
  assert.equal(panel.shadowRoot.querySelector('input[data-key="capacity_kwh"]').value,"77");assert.ok(calls.every(message=>message.type==="deye_ems/status"));
  assert.equal(panel.shadowRoot.nodes.filter(node=>node.attrs.tag==="details").length,0);
});
test("HA secondary timestamp labels appear only when the HA marker is actually older than native reception",()=>{
  const {panel}=fixture();panel.telemetryExpanded=true;reportStreamData(panel);
  for(const ha_age_seconds of [5,2,null,NaN]){
    const html=telemetryData(panel,[nativeTelemetryRow({ha_age_seconds})]);assert.doesNotMatch(html,/Wiek znacznika HA:/);assert.match(html,/Raport odebrany przez EMS/);
  }
});

test("automatic Deye ceiling shows a missing value when invalid or stale",()=>{
  const {panel}=fixture();
  Object.assign(panel.payload.data.inputs,{grid_charge_limit_valid:false,
    deye_max_charge_current_a:200,deye_grid_charge_limit_a:200});
  panel.render();
  let section=panel.shadowRoot.innerHTML.split('<h2>Ładowanie akumulatora z sieci</h2>')[1].split('</section>')[0];
  assert.doesNotMatch(section,/>200<small>/);
  assert.match(section,/EMS czeka na komplet pomiarów, żeby wyznaczyć automatyczny limit i dostępny prąd/);
  panel.payload.data.inputs.grid_charge_limit_valid=true;
  panel.payload.data.updated_at=new Date(NOW-31000).toISOString();
  panel.render();
  section=panel.shadowRoot.innerHTML.split('<h2>Ładowanie akumulatora z sieci</h2>')[1].split('</section>')[0];
  assert.doesNotMatch(section,/>200<small>/);
});

test("Solcast API usage is visible before advanced details and uses the local UTC budget",()=>{
  const {panel,calls}=fixture();apiUsage(panel);panel.render();
  const visible=panel.shadowRoot.innerHTML.split('<div class="ems-section-content">')[0];
  assert.match(visible,/<section class="solcast-panel" aria-label="Solcast">(?:(?!<\/section>)[\s\S])*aria-label="Prognoza Solcast"(?:(?!<\/section>)[\s\S])*aria-label="Zapytania API Solcast"/);
  assert.match(visible,/Wykorzystano dziś<\/span><strong>4<\/strong>/);
  assert.match(visible,/Limit na dobę UTC<\/span><strong>8<\/strong>/);
  assert.match(visible,/Pozostało<\/span><strong>4<\/strong>/);
  assert.match(visible,/Doba UTC: 2026-11-10/);
  assert.match(visible,/Odnowienie limitu: 11\.11,?\s+01:00 \(Europe\/Warsaw\)/);
  assert.doesNotMatch(visible,/Lokalny rejestr obejmuje/);
  assert.equal(calls.length,0);
});

test("Solcast API usage preserves a real zero and clamps remaining after a raised initial counter",()=>{
  const {panel}=fixture();
  let html=apiUsage(panel,{quota:{limit:8,utc:{day:"2026-11-10",used:0}}});
  assert.match(html,/Wykorzystano dziś<\/span><strong>0<\/strong>/);
  assert.match(html,/Pozostało<\/span><strong>8<\/strong>/);
  assert.doesNotMatch(html,/Limit zapytań API EMS wyczerpany/);
  for(const used of [8,10]){
    html=apiUsage(panel,{reason:"daily_quota_exhausted",quota:{limit:8,utc:{day:"2026-11-10",used}}});
    assert.match(html,new RegExp('Wykorzystano dziś</span><strong>'+used+'</strong>'));
    assert.match(html,/Pozostało<\/span><strong>0<\/strong>/);
    assert.match(html,/Limit zapytań API EMS wyczerpany/);
    assert.doesNotMatch(html,/<strong>-\d/);
  }
});

test("Solcast API usage never turns missing malformed or other-day counters into zero",()=>{
  const {panel}=fixture();
  const invalid=[undefined,{},null,{limit:8},
    ...[null,true,"4",4.5,-1,Infinity,NaN].map(used=>({limit:8,utc:{day:"2026-11-10",used}})),
    ...[null,true,"8",0,-1,8.5,Infinity].map(limit=>({limit,utc:{day:"2026-11-10",used:4}})),
    ...[undefined,"2026-11-09","2026-11-11","2026-02-30","<img src=x onerror=alert(1)>"].map(day=>({limit:8,utc:{day,used:4}}))];
  for(const quota of invalid){
    const html=apiUsage(panel,{quota});
    assert.equal((html.match(/<strong>—<\/strong>/g)||[]).length,3);
    assert.doesNotMatch(html,/<strong>0<\/strong>|Odnowienie limitu:|<img/);
  }
});

test("Solcast API usage rejects stale snapshots and known corrupt request history",()=>{
  const {panel}=fixture();
  for(const reason of ["invalid_quota_state","clock_moved_backwards"]){
    const html=apiUsage(panel,{reason,quota:{limit:8,utc:{day:"2026-11-10",used:0}}});
    assert.equal((html.match(/<strong>—<\/strong>/g)||[]).length,3);
    assert.match(html,/Liczba dostępnych zapytań jest nieznana/);
  }
  panel.payload.data.updated_at=new Date(NOW-30001).toISOString();
  const html=apiUsage(panel,{reason:"daily_quota_exhausted",quota:{limit:8,utc:{day:"2026-11-10",used:8}}});
  assert.equal((html.match(/<strong>—<\/strong>/g)||[]).length,3);
  assert.match(html,/Brak aktualnego odczytu licznika/);
  assert.doesNotMatch(html,/Odnowienie limitu:|Limit zapytań API EMS wyczerpany/);
  panel.payload.data.updated_at=new Date(NOW).toISOString();
  const previousDay=apiUsage(panel,{reason:"daily_quota_exhausted",quota:{limit:8,utc:{day:"2026-11-09",used:8}}});
  assert.match(previousDay,/Licznik dotyczy innej doby UTC/);
  assert.doesNotMatch(previousDay,/Limit zapytań API EMS wyczerpany/);
});

test("Solcast API usage distinguishes HA forecasts disabled API and unconfigured API without guessing their counts",()=>{
  const {panel}=fixture();
  for(const [changes,message] of [
    [{status:"ha_entities",api_configured:false,api_enabled:false,quota:undefined},/Prognoza z encji HA\. EMS nie otrzymuje licznika zapytań tej integracji/],
    [{status:"ha_entities",api_configured:true,api_enabled:false,quota:undefined},/Pobieranie API EMS wyłączone\. Prognoza z encji HA/],
    [{status:"not_configured",api_configured:false,api_enabled:false,quota:undefined},/Klient API EMS nie jest skonfigurowany/]
  ]){
    const html=apiUsage(panel,changes);assert.match(html,message);
    assert.equal((html.match(/<strong>—<\/strong>/g)||[]).length,3);
    assert.doesNotMatch(html,/<strong>0<\/strong>/);
  }
  const html=apiUsage(panel,{status:"unavailable",reason:"authentication_failed"});
  assert.match(html,/Wykorzystano dziś<\/span><strong>4<\/strong>/);
});

test("Solcast UTC reset displays Polish summer time without moving the quota day",()=>{
  const now=Date.parse("2026-07-04T23:15:00Z"),{panel}=fixture([],now);
  panel.payload.data.updated_at=new Date(now).toISOString();
  const html=apiUsage(panel,{quota:{limit:10,utc:{day:"2026-07-04",used:3},warsaw:{day:"2026-07-05",used:1}}});
  assert.match(html,/Doba UTC: 2026-07-04/);
  assert.match(html,/Odnowienie limitu: 05\.07,?\s+02:00 \(Europe\/Warsaw\)/);
  assert.match(html,/Wykorzystano dziś<\/span><strong>3<\/strong>/);
  assert.match(html,/Pozostało<\/span><strong>7<\/strong>/);
});

test("Solcast API usage never echoes provider fields credentials or arbitrary reason text",()=>{
  const {panel}=fixture();
  const html=apiUsage(panel,{api_key:"private-key-never-render",status:"<img src=x>",reason:"private-key-never-render",
    source:"<script>private-key-never-render</script>",sites:[{resource_id:"private-site"}]});
  assert.doesNotMatch(html,/private-key|private-site|<script|<img/);
});

test("battery tiles and balancing use Deye sensor values and native history",()=>{
  const {panel}=fixture();
  panel.payload.sources.battery_power="sensor.my_deye_battery_power";
  Object.assign(panel.payload.data.inputs,{voltage:50,battery_power:-1400});
  const current={state:"-19.47",attributes:{unit_of_measurement:"A"}};
  panel._hass.states["sensor.my_deye_battery_current"]=current;
  panel._hass.states["sensor.my_deye_battery_voltage"]={state:"53.62",attributes:{unit_of_measurement:"V"}};
  const section=id=>{panel.render();return panel.shadowRoot.innerHTML.split('id="'+id+'"')[1].split('</section>')[0];};
  assert.match(section("ems-balance"),/data-history-entity="sensor.my_deye_battery_voltage"[^>]+>53,62 V/);
  assert.match(section("ems-balance"),/data-history-entity="sensor.my_deye_battery_current"[^>]+>19,47 A/);
  assert.match(section("ems-overview"),/Ładuje się/);
  current.state="10.2";panel.payload.data.inputs.battery_power=550;
  assert.match(section("ems-overview"),/Rozładowuje się/);
  current.state="0";panel.payload.data.inputs.battery_power=0;
  assert.match(section("ems-overview"),/Brak przepływu/);
  current.state="unavailable";panel.payload.data.inputs.battery_power=null;
  assert.match(section("ems-overview"),/Brak odczytu/);
  assert.match(section("ems-balance"),/data-history-entity="sensor.my_deye_battery_current"[^>]+>— A/);
});

test("renders the live primary flow and leaves technical settings collapsed",()=>{
  const {panel}=fixture([],NOW,true);
  const html=panel.shadowRoot.innerHTML;
  const stats=html.split('id="ems-overview"')[1].split('</section>')[0];
  assert.equal((stats.match(/data-flow-node="/g)||[]).length,5);
  for(const node of ["pv","utility","inverter","load","battery"])assert.ok(stats.includes('data-flow-node="'+node+'"'));
  assert.match(html,/Następny cel baterii/);assert.match(html,/Doładowanie z sieci/);
  const charging = html.split('<h2>Ładowanie akumulatora z sieci</h2>')[1].split('</section>')[0];
  assert.ok(html.indexOf('id="ems-meters"') < html.indexOf('<h2>Ładowanie akumulatora z sieci</h2>'));
  assert.ok(html.indexOf('<h2>Ładowanie akumulatora z sieci</h2>') < html.indexOf('id="ems-balance" tabindex'));
  assert.equal((charging.match(/<article class="meter-tile meter-/g)||[]).length,4);
  assert.match(html,/<details><summary id="settings-toggle">Ustawienia zaawansowane/);
  assert.doesNotMatch(html,/<details[^>]*\bopen\b/);
  assert.equal(panel.shadowRoot.querySelector("details").open,false);
  const beforeAdvanced=html.split("<details>")[0];
  assert.equal((beforeAdvanced.replace(/<form id="tariff-cost-form">[\s\S]*?<\/form>/,"").match(/<input /g)||[]).length,4);
  assert.match(beforeAdvanced,/id="top-balance-voltage"[^>]+value="56"/);
  assert.match(beforeAdvanced,/id="top-balance-end-current"/);
  assert.match(beforeAdvanced,/id="top-balance-modules"/);
  assert.match(beforeAdvanced,/id="top-balance-target" data-top-balance-field type="number" min="1" max="100"/);
  assert.doesNotMatch(beforeAdvanced,/data-key="min_soc_percent"|data-key="capacity_kwh"|data-key="pv_peak_kwp"/);
  const advanced=html.split("<details>")[1];
  assert.match(advanced,/data-key="min_soc_percent"/);
  for(const topology of ["load_only","load_with_external_ct"]){
    panel.payload.options.topology=topology;panel.render();
    const [primary,details]=panel.shadowRoot.innerHTML.split("<details>");
    for(const label of ["Konfiguracja EMS","Falownik i ograniczenia","Wersja i aktualizacje"]){
      assert.equal(primary.includes(label),false);assert.equal(details.includes(label),true);
    }
    assert.match(primary,/<section aria-label="Układ instalacji">/);
    assert.doesNotMatch(details,/<section aria-label="Układ instalacji">/);
    assert.equal((panel.shadowRoot.innerHTML.match(/<details>/g)||[]).length,1);
    assert.equal((panel.shadowRoot.innerHTML.match(/<h2>Konfiguracja EMS<\/h2>/g)||[]).length,1);
    assert.match(primary,/id="mode"/);assert.match(primary,/Obserwacja/);
  }
});

test("the standalone EMS header presents its sections in order and shows Configuration without a disclosure",()=>{
  const {panel}=fixture();
  assert.doesNotMatch(panel.shadowRoot.innerHTML,/id="settings-toggle"/);
  assert.match(panel.shadowRoot.innerHTML,/<div data-ems-view="ems-settings"><section[^>]*><div class="ems-section-heading"><h2>Falownik i ograniczenia/);
  const html=panel.homeAssistantBarHtml();
  assert.match(html,/aria-label="Sekcje Deye EMS"/);
  assert.deepEqual([...html.matchAll(/data-panel-section="([^"]+)"/g)].map(match=>match[1]),
    ["ems-overview","ems-meters","ems-balance","ems-forecast","ems-tariff","ems-seasons","ems-settings","ems-diagnostics"]);
  assert.match(html,/data-panel-section="ems-overview" aria-current="location"/);
  assert.match(panel.shadowRoot.innerHTML,/<div data-ems-view="ems-seasons" data-ems-first-view="true"><section id="ems-seasons"/);
  assert.doesNotMatch(html,/href="\/lovelace|<details/);
  assert.match(source,/background-color:var\(--app-header-background-color/);
  assert.match(source,/\.ems-dashboard-links\{[^}]*scrollbar-width:none/);
  assert.match(html,/id="ems-views-forward" aria-label="Pokaż następne sekcje" hidden/);
  assert.match(html,/<\/div><span class="ems-bar-version">Wersja 5\.2\.7<\/span><\/nav>$/);
});
test("the Lovelace card uses the same EMS panel and preserves its navigation",()=>{
  const {registry,panel}=fixture();
  const Card=registry.get("deye-ems-dashboard-card");
  const card=new Card();
  const attributes={};
  card.setAttribute=(name,value)=>{attributes[name]=value;};
  card.setConfig({type:"custom:deye-ems-dashboard-card"});
  assert.equal(attributes["dashboard-embedded"],"");
  assert.ok(card instanceof panel.constructor);
  assert.ok(card.getCardSize()>0);
  card.setConfig({type:"custom:deye-ems-dashboard-card",section:"meters"});
  assert.equal(card.pendingDashboardSection,"ems-meters");
  assert.throws(()=>card.setConfig({type:"custom:deye-ems-dashboard-card",section:"other"}),/Nieprawid\u0142owa sekcja/);
  assert.equal(card.homeAssistantBarHtml(),"");
  assert.match(panel.homeAssistantBarHtml(),/Sekcje Deye EMS/);
  assert.throws(()=>card.setConfig({type:"entities"}),/Nieprawidłowy typ/);
  assert.match(source,/:host\(\[dashboard-embedded\]\)\{min-height:0\}/);
});

test("scrolling cards are clipped before the translucent controls and recover at the top",()=>{
  const {panel}=fixture();
  let marginBottom="24px";
  const controls={
    getBoundingClientRect:()=>({bottom:132}),
    ownerDocument:{defaultView:{getComputedStyle:()=>({marginBottom})}},
  };
  let top=156;
  const content={style:{},getBoundingClientRect:()=>({top})};
  panel.shadowRoot.querySelector=selector=>selector===".ems-controls"?controls:content;
  panel.updatePanelClip();
  assert.equal(content.style.clipPath,"");
  top=-224;
  panel.updatePanelClip();
  assert.equal(content.style.clipPath,"inset(380px -100vmax -100vmax)");
  // The Technical style has a 20 px gap. Its tiles keep their full top edge at rest.
  marginBottom="20px";
  top=152;
  panel.updatePanelClip();
  assert.equal(content.style.clipPath,"");
  top=148;
  panel.updatePanelClip();
  assert.equal(content.style.clipPath,"inset(4px -100vmax -100vmax)");
  top=156;
  panel.updatePanelClip();
  assert.equal(content.style.clipPath,"");
});

test("the Lovelace overview scrolls to its grid, preserving the sticky control clearance",()=>{
  const {panel}=fixture([],NOW,true);
  let scrolled=false;
  const overview={id:"ems-overview",closest:selector=>{assert.equal(selector,"section");return null;},
    scrollIntoView:options=>{assert.equal(options.block,"start");scrolled=true;}};
  panel.scrollToPanelSection(overview);
  assert.equal(scrolled,true);
});

test("standalone tabs share a single panel origin and only their first block loses top margin",()=>{
  const {panel}=fixture();
  const html=panel.shadowRoot.innerHTML;
  let scrolled=0;
  panel.shadowRoot.querySelector=selector=>selector==="main[data-ems-section]"?{
    scrollIntoView:options=>{assert.equal(options.block,"start");assert.equal(options.behavior,"instant");scrolled++;}
  }:null;
  for(const [id] of panel.panelSections()){
    const target={id,closest:()=>{throw Error("Standalone must not scroll an individual heading");}};
    panel.scrollToPanelSection(target);
    const matches=[...html.matchAll(new RegExp('data-ems-view="'+id+'" data-ems-first-view="true"','g'))];
    assert.equal(matches.length,1,id);
  }
  assert.equal(scrolled,8);
  assert.match(html,/main\[data-ems-section\]\{scroll-margin-top:var\(--ems-ha-offset\)\}/);
  assert.match(html,/\[data-ems-first-view\]>:first-child[^{}]*\{margin-block-start:0\}/);
});

test("panel menus target real sections and open settings before scrolling",()=>{
  const {panel}=fixture(),html=panel.shadowRoot.innerHTML;
  assert.match(html,/<nav class="ems-ha-bar dashboard-views" aria-label="Sekcje Deye EMS">/);
  assert.match(html,/id="ems-ha-menu"/);
  assert.doesNotMatch(html,/ems-ha-title/);
  assert.doesNotMatch(html,/<nav class="ems-top-nav"/);
  assert.match(source,/\.ems-controls\{position:sticky/);
  const controls=html.split('<div class="ems-controls">')[1].split('<div class="ems-layout">')[0];
  assert.doesNotMatch(controls,/id="ems-menu-toggle"/);
  assert.doesNotMatch(controls,/data-panel-section/);
  assert.match(controls,/id="mode"/);
  assert.doesNotMatch(html,/<nav id="ems-section-menu"/);
  for(const match of html.matchAll(/data-panel-section="([^"]+)"/g))assert.ok(html.includes('id="'+match[1]+'"'));
  let handle,focused=false,scrolled=false,prevented=false;
  const main={dataset:{},scrollIntoView:()=>{scrolled=true;}};
  const query=panel.shadowRoot.querySelector.bind(panel.shadowRoot);
  panel.shadowRoot.querySelector=selector=>selector==="main[data-ems-section]"?main:query(selector);
  const target={focus:()=>{focused=true;},closest:()=>{throw Error("Standalone must scroll the main origin");}};
  const details={open:false,contains:node=>node===target};
  const link={dataset:{panelSection:"ems-tariff"},addEventListener:(_,callback)=>{handle=callback;}};
  panel.shadowRoot.getElementById=id=>id==="ems-tariff"?target:null;
  panel.shadowRoot.querySelectorAll=()=>[link];
  panel.sectionMenuOpen=true;
  panel.bindNavigation(details);
  handle({preventDefault:()=>{prevented=true;}});
  assert.ok(details.open&&panel.settingsExpanded&&focused&&scrolled&&prevented);
  assert.equal(panel.sectionMenuOpen,false);
  assert.match(panel.homeAssistantBarHtml(),/data-panel-section="ems-tariff" aria-current="location"/);
});

test("an expanded details section survives polling while measurements update",async()=>{
  const {panel}=fixture([],NOW,true);
  const previous=panel.shadowRoot.querySelector("details");
  setSettingsOpen(panel,true);
  panel._hass.callWS=async()=>({...panel.payload,data:{...panel.payload.data,
    inputs:{...panel.payload.data.inputs,soc:63}}});
  await panel.refresh();
  const current=panel.shadowRoot.querySelector("details");
  assert.notEqual(current,previous);
  assert.equal(current.open,true);
  assert.equal(panel.measurement("soc"),63);
  await panel.refresh();
  assert.equal(panel.shadowRoot.querySelector("details").open,true);
});

test("polling respects a manually closed details section after it was open",async()=>{
  const {panel}=fixture([],NOW,true);
  setSettingsOpen(panel,true);
  await panel.refresh();
  setSettingsOpen(panel,false);
  await panel.refresh();
  assert.equal(panel.shadowRoot.querySelector("details").open,false);
  await panel.refresh();
  assert.equal(panel.shadowRoot.querySelector("details").open,false);
});

test("successful and failed commands preserve the current details state",async()=>{
  for(const open of [true,false])for(const fails of [false,true]){
    const {panel}=fixture([],NOW,true);
    setSettingsOpen(panel,open);
    let finish;
    panel._hass.callWS=()=>new Promise((resolve,reject)=>{
      finish=()=>fails?reject(new Error("Synthetic command failure")):resolve(panel.payload);
    });
    const pending=panel.command({command:"recalculate"});
    assert.equal(panel.busy,true);
    assert.equal(panel.shadowRoot.querySelector("details").open,open);
    finish();
    await pending;
    assert.equal(panel.busy,false);
    assert.equal(panel.shadowRoot.querySelector("details").open,open);
    assert.equal(Boolean(panel.error),fails);
    panel._hass.callWS=async()=>panel.payload;
    await panel.refresh();
    assert.equal(panel.shadowRoot.querySelector("details").open,open);
  }
});

test("command completion respects closing details while the command is pending",async()=>{
  const {panel}=fixture([],NOW,true);
  setSettingsOpen(panel,true);
  let finish;
  panel._hass.callWS=()=>new Promise(resolve=>{finish=()=>resolve(panel.payload);});
  const pending=panel.command({command:"recalculate"});
  setSettingsOpen(panel,false);
  finish();
  await pending;
  assert.equal(panel.shadowRoot.querySelector("details").open,false);
});

test("native settings toggle intent survives a theme synchronization and a following status poll",async()=>{
  const {panel}=fixture([],NOW,true);panel.render();
  setSettingsOpen(panel,true);
  panel.hass={...panel._hass,selectedTheme:{dark:true}};
  assert.equal(panel.shadowRoot.querySelector("details").open,true);
  await panel.refresh();
  assert.equal(panel.shadowRoot.querySelector("details").open,true);
  setSettingsOpen(panel,false);
  panel.hass={...panel._hass,selectedTheme:{dark:false}};
  await panel.refresh();
  assert.equal(panel.shadowRoot.querySelector("details").open,false);
});

test("a render between summary click and native default keeps the intent and ignores old queued toggle events",async()=>{
  const {panel}=fixture([],NOW,true);panel.render();
  const oldDetails=panel.shadowRoot.querySelector("details"),oldSummary=panel.shadowRoot.getElementById("settings-toggle");
  // The click listener runs before the browser's native details default action.
  oldSummary.dispatchEvent({type:"click",target:oldSummary,defaultPrevented:false});
  assert.equal(oldDetails.open,false);
  panel.render();
  const opened=panel.shadowRoot.querySelector("details");
  assert.notEqual(opened,oldDetails);assert.equal(opened.open,true);
  // Late events on a detached old node must not change current UI state.
  oldDetails.open=true;oldDetails.dispatchEvent({type:"toggle",target:oldDetails});
  oldDetails.open=false;oldDetails.dispatchEvent({type:"toggle",target:oldDetails});
  await panel.refresh();assert.equal(panel.shadowRoot.querySelector("details").open,true);
  const closing=panel.shadowRoot.querySelector("details"),summary=panel.shadowRoot.getElementById("settings-toggle");
  summary.dispatchEvent({type:"click",target:summary,defaultPrevented:false});
  assert.equal(closing.open,true);
  await panel.refresh();assert.equal(panel.shadowRoot.querySelector("details").open,false);
  closing.open=false;closing.dispatchEvent({type:"toggle",target:closing});
  await panel.refresh();assert.equal(panel.shadowRoot.querySelector("details").open,false);
});

test("distinguishes selected target, forecast target, request, register and physical power",()=>{
  const {panel}=fixture();
  const html=panel.shadowRoot.innerHTML;
  assert.match(html,/Następny cel baterii/);assert.match(html,/Modelowy cel SoC/);
  assert.match(html,/ostatni poprawny plan/);
  assert.match(html,/Żądany limit ładowania/);assert.match(html,/Odczyt nastawy<\/span><b>27 A/);
  assert.match(html,/Moc baterii<\/span>/);
  assert.doesNotMatch(html,/execution confirmed|physical confirmation|dated_cache/);
});

test("unverified fallback targets are not presented as forecasts",()=>{
  const {panel}=fixture();
  panel.payload.data.plan.quality="invalid";
  panel.payload.data.plan.reason="incomplete_24h_forecast";
  panel.payload.data.plan.source="own_conservative_fallback";
  panel.payload.data.plan.targets.night.soc_percent=95;
  panel.payload.data.control.target_soc=50;
  panel.render();
  assert.match(panel.shadowRoot.innerHTML,/Następny cel baterii/);
  assert.match(panel.shadowRoot.innerHTML,/Brak kompletnej prognozy/);
  assert.doesNotMatch(panel.shadowRoot.innerHTML,/Modelowy cel SoC/);
});

test("missing numeric values stay missing, while real zero remains zero",()=>{
  const {panel}=fixture();
  assert.equal(panel.measurement("grid_power"),0);
  assert.equal(panel.kw("grid_power"),0);
  panel.payload.data.inputs.grid_power=null;
  assert.equal(panel.measurement("grid_power"),null);
  assert.equal(panel.kw("grid_power"),null);
  panel.payload.data.inputs.grid_power="";
  assert.equal(panel.kw("grid_power"),null);
  panel.payload.data.inputs.grid_power=false;
  assert.equal(panel.kw("grid_power"),null);
});

test("uses validated runtime measurements rather than numeric raw HA states",()=>{
  const {panel}=fixture();
  assert.equal(panel.measurement("soc"),62);
  panel.payload.data.inputs.soc_valid=false;
  assert.equal(panel.measurement("soc"),null);
  panel.payload.mode="active";
  panel.payload.data.inputs.telemetry_valid=false;
  assert.equal(panel.kw("load_power"),null);
});

test("whole-home card uses only the native total LOAD regardless of receiver metadata",()=>{
  const {panel}=fixture();
  panel.payload.data.inputs.outside_load_w=500;
  panel.payload.data.inputs.total_load_with_outside_w=3300;
  assert.equal(panel.kw("load_power"),2.8);
  assert.equal(panel.kw("grid_power"),0);
});

test("reserve editor uses the writable range and shows the separate live reserve floor",()=>{
  const {panel}=fixture();
  Object.assign(panel.payload.options,{min_soc_percent:15,min_soc_lower_bound:15,
    min_soc_bound_valid:true,min_soc_inverter_threshold:10,effective_min_soc_percent:15});
  panel.payload.sources={...panel.payload.sources,battery_low_soc:"number.demo_battery_low_soc"};
  panel.render();
  assert.match(panel.shadowRoot.innerHTML,/data-key="min_soc_percent" type="number" min="5" max="90"/);
  assert.match(panel.shadowRoot.innerHTML,/Zapisz rezerwę w EMS i Deye/);
  assert.match(panel.shadowRoot.innerHTML,/data-history-entity="number.demo_battery_low_soc"[^>]+>10(?:[,.]00)?%/);
  panel.payload.options.min_soc_lower_bound=25;
  panel.payload.options.effective_min_soc_percent=25;
  panel.render();
  assert.equal(panel.shadowRoot.querySelector('input[data-key="min_soc_percent"]').value,"25");
});

test("missing low-SOC readback disables the reserve save button",()=>{
  const {panel}=fixture();
  Object.assign(panel.payload.options,{min_soc_bound_valid:false,min_soc_lower_bound:null,min_soc_write_min:null,min_soc_write_max:null});
  panel.render();
  assert.match(panel.shadowRoot.innerHTML,/Brak poprawnego odczytu Battery Low SOC/i);
  assert.match(panel.shadowRoot.innerHTML,/data-save="min_soc_percent" disabled/);
});

test("connection limits remain editable under installation settings for both topologies and permit sixteen kilowatts",()=>{
  for(const topology of ["load_only","load_with_external_ct"]){
    const {panel}=fixture();panel.payload.options.topology=topology;panel.render();
    const basic=panel.shadowRoot.innerHTML.split('<div class="ems-section-content">')[1];
    assert.match(basic,/Przyłącze sieciowe/);
    assert.match(basic,/data-key="grid_import_limit_kw" type="number" min="1" max="30"/);
    assert.match(basic,/data-key="grid_phase_limit_kw" type="number" min="0.5" max="15"/);
    const input=panel.shadowRoot.querySelector('input[data-key="grid_import_limit_kw"]');
    input.value="16";assert.equal(input.reportValidity(),true);
    assert.equal((panel.shadowRoot.innerHTML.match(/data-key="grid_import_limit_kw"/g)||[]).length,1);
  }
});

test("panel offers LOAD and CT selection and saves only the explicit EMS option",()=>{
  const {panel}=fixture();const calls=[];
  panel.command=async args=>{calls.push(args);};
  const select=panel.shadowRoot.getElementById("topology");
  assert.equal(select.value,"load_only");
  select.value="load_with_external_ct";
  select.events.change({target:select});
  assert.equal(calls.length,0);
  panel.shadowRoot.getElementById("topology-save").events.click();
  assert.equal(calls.length,1);
  assert.equal(calls[0].command,"option");
  assert.equal(calls[0].key,"topology");
  assert.equal(calls[0].value,"load_with_external_ct");
});

test("failed topology save distinguishes the retained draft from the saved Zero Export To Load model",async()=>{
  const {panel}=fixture();
  panel.payload.options.topology="load_only";
  panel.drafts.topology="load_with_external_ct";
  panel._hass.callWS=async()=>{throw Error("expected float or int at 'value'");};
  await panel.command({command:"option",key:"topology",value:"load_with_external_ct"},"topology");
  assert.equal(panel.shadowRoot.getElementById("topology").value,"load_with_external_ct");
  assert.match(panel.shadowRoot.innerHTML,/Zapisany tryb EMS<\/span><b>Zero Export To Load/);
  assert.match(panel.shadowRoot.innerHTML,/Niezapisana zmiana/);
});

test("successful topology save shows the confirmed Zero Export To CT model and clears its draft",async()=>{
  const {panel}=fixture();
  panel.drafts.topology="load_with_external_ct";
  panel._hass.callWS=async()=>({...panel.payload,options:{...panel.payload.options,topology:"load_with_external_ct"}});
  await panel.command({command:"option",key:"topology",value:"load_with_external_ct"},"topology");
  assert.equal(panel.drafts.topology,undefined);
  assert.match(panel.shadowRoot.innerHTML,/Zapisany tryb EMS<\/span><b>Zero Export To CT/);
  assert.doesNotMatch(panel.shadowRoot.innerHTML,/Niezapisana zmiana/);
});

test("active topology save first obtains a confirmed editing pause",async()=>{
  const {panel,calls}=fixture();panel.payload.mode="active";panel.render();
  panel._hass.callWS=async message=>{calls.push(message);return panel.payload;};
  assert.equal(panel.shadowRoot.getElementById("topology").disabled,false);
  await panel.command({command:"option",key:"topology",value:"load_with_external_ct"});
  assert.deepEqual(calls.map(c=>c.command),["edit_begin","edit_end"]);assert.equal(calls[0].edit_id,calls[1].edit_id);
  assert.doesNotMatch(panel.meteringSettingsHtml(),/Przejdź do obserwacji/);
});

test("metering settings automatically pause, save and finish the edit",async()=>{
  const {panel,calls}=fixture();panel.payload.mode="active";panel.render();
  panel._hass.callWS=async m=>{calls.push(m);if(m.command==="edit_begin")return {...panel.payload,mode:"shadow"};if(m.command==="option")return {...panel.payload,options:{...panel.payload.options,topology:m.value}};return panel.payload;};
  assert.equal(panel.shadowRoot.getElementById("topology").disabled,false);
  await panel.command({command:"option",key:"topology",value:"load_with_external_ct"});
  assert.deepEqual(calls.map(c=>c.command),["edit_begin","option","edit_end"]);
  assert.equal(calls[0].edit_id,calls[2].edit_id);
  assert.equal(panel.payload.options.topology,"load_with_external_ct");
});
test("CT topology separates zero utility exchange from GRID export feeding an external branch",()=>{
  const {panel}=fixture();
  panel.payload.options.topology="load_with_external_ct";
  Object.assign(panel.payload.data.inputs,{topology:"load_with_external_ct",grid_power:0,
    load_power:5000,raw_load_power:3000,outside_load_w:2000,outside_power_valid:true,grid_port_power:-2000});
  panel.payload.options.inverter_max_power_kw=10;
  panel.render();
  assert.equal(panel.kw("grid_power"),0);
  assert.equal(panel.kw("grid_port_power"),-2);
  assert.equal(panel.kw("load_power"),5);
  assert.match(panel.shadowRoot.innerHTML,/Sieć \/ CT/);assert.match(panel.shadowRoot.innerHTML,/data-gaszu-edge="ct" data-direction="idle"/);assert.match(panel.shadowRoot.innerHTML,/data-gaszu-edge="grid" data-direction="reverse"/);assert.match(panel.shadowRoot.innerHTML,/data-gaszu-edge="outside" data-direction="forward"/);
  assert.match(meteringTile(topologySection(panel),"Port GRID falownika"),/<strong>2 .*Oddawanie z falownika/);
  panel.payload.data.inputs.telemetry_valid=false;
  Object.assign(panel.payload.data.inputs,{outside_power_valid:false,topology_error:"invalid_ct_grid_balance"});
  assert.equal(panel.kw("grid_port_power"),-2);
  assert.equal(panel.kw("grid_power"),null);
  assert.equal(panel.kw("load_power"),null);
  assert.equal(panel.kw("outside_load_w"),null);
});

function topologySection(panel){
  const primary=panel.shadowRoot.innerHTML.split('<div class="ems-section-content">')[0];
  return primary.split('<section aria-label="Układ instalacji">')[1]?.split("</section>")[0];
}

function meteringTile(section,label){
  return (section.split("<article").find(tile=>tile.includes("<h3>"+label+"</h3>"))||"").split("</article>")[0];
}

test("LOAD topology information is visible in the main panel and does not invent external consumption",()=>{
  const {panel,calls}=fixture();
  Object.assign(panel.payload.options,{inverter_max_power_kw:12});
  Object.assign(panel.payload.data.inputs,{outside_load_w:0,outside_power_valid:true});
  panel.render();
  const section=topologySection(panel);
  assert.match(section,/<h2 id="ems-meters" tabindex="-1">Wybrany układ instalacji: Zero Export To Load<\/h2>/);
  assert.match(meteringTile(section,"Dom · LOAD"),/<strong>2,8 /);
  assert.match(meteringTile(section,"Port GRID falownika"),/<strong>0 .*Brak przepływu/);
  assert.doesNotMatch(section,/<h3>Przyłącze|<h3>Odbiory między GRID a CT/);
  assert.match(section,/Limit mocy falownika dla LOAD: 12 kW/);
  assert.match(panel.shadowRoot.innerHTML,/Odbiory za wyjściem LOAD/);assert.doesNotMatch(panel.shadowRoot.innerHTML,/data-flow-node="outside"/);
  assert.doesNotMatch(panel.shadowRoot.innerHTML,/dom: wszystkie wybrane obwody/);
  assert.equal(calls.length,0);
});

test("CT topology shows native LOAD external branch total home and utility exchange in the main panel",()=>{
  const {panel,calls}=fixture();
  panel.payload.options.topology="load_with_external_ct";
  panel.payload.options.inverter_max_power_kw=12;
  Object.assign(panel.payload.data.inputs,{topology:"load_with_external_ct",raw_load_power:2000,
    outside_load_w:25000,outside_power_valid:true,grid_port_power:-12000,load_power:27000,grid_power:13000});
  panel.render();
  const section=topologySection(panel);
  assert.match(section,/<h2 id="ems-meters" tabindex="-1">Wybrany układ instalacji: Zero Export To CT<\/h2>/);
  assert.match(meteringTile(section,"Dom · łącznie"),/Wyjście LOAD \(z bilansu\): 2 kW.*<strong>27 /);
  assert.match(meteringTile(section,"Odbiory między GRID a CT"),/<strong>25 /);
  assert.match(meteringTile(section,"Port GRID falownika"),/meter-info.*<strong>12 .*Oddawanie z falownika/);
  assert.match(meteringTile(section,"Przyłącze"),/meter-info.*<strong>13 .*Pobór z sieci/);
  assert.match(section,/Zewnętrzny CT/);
  assert.match(section,/Pobór poza falownikiem/);
  assert.equal(calls.length,0);
});

test("saved topology heading survives stale missing and invalid snapshots without showing old readings",()=>{
  for(const topology of ["load_only","load_with_external_ct"]){
    for(const corrupt of [
      p=>{p.data.updated_at=new Date(NOW-30001).toISOString();},
      p=>{p.data.updated_at=new Date(NOW+1).toISOString();},
      p=>{delete p.data.updated_at;},
      p=>{delete p.data.inputs;},
      p=>{p.mode="active";p.data.inputs.telemetry_valid=false;},
      p=>{p.data.inputs.topology=topology==="load_only"?"load_with_external_ct":"load_only";}
    ]){
      const {panel}=fixture();
      panel.payload.options.topology=topology;
      Object.assign(panel.payload.data.inputs,{topology,raw_load_power:9000,grid_port_power:-4000,
        outside_load_w:4000,outside_power_valid:true,grid_power:5000,load_power:13000});
      corrupt(panel.payload);panel.render();
      const section=topologySection(panel);
      assert.match(section,new RegExp('<h2 id="ems-meters" tabindex="-1">Wybrany układ instalacji: '+(topology==="load_only"?'Zero Export To Load':'Zero Export To CT')+'</h2>'));
      assert.match(meteringTile(section,"Port GRID falownika"),/<strong>— .*Brak odczytu/);
      assert.match(meteringTile(section,topology==="load_only"?"Dom · LOAD":"Dom · łącznie"),/<strong>— /);
      assert.doesNotMatch(section,/<strong>(9|4|13) /);
      assert.match(section,/notice warning/);
    }
  }
});

test("an unsaved topology draft cannot relabel the saved installation or current measurements",()=>{
  for(const topology of ["load_only","load_with_external_ct"]){
    const {panel}=fixture();
    panel.payload.options.topology=topology;
    panel.payload.data.inputs.topology=topology;
    panel.drafts.topology=topology==="load_only"?"load_with_external_ct":"load_only";
    panel.render();
    const section=topologySection(panel);
    assert.match(section,new RegExp('<h2 id="ems-meters" tabindex="-1">Wybrany układ instalacji: '+(topology==="load_only"?'Zero Export To Load':'Zero Export To CT')+'</h2>'));
    assert.match(meteringTile(section,topology==="load_only"?"Dom · LOAD":"Dom · łącznie"),/<strong>2,8 /);
    assert.equal(panel.shadowRoot.getElementById("topology").value,panel.drafts.topology);
    assert.match(panel.shadowRoot.innerHTML,/Niezapisana zmiana/);
  }
});

test("unknown saved topology remains unknown even when a snapshot or draft names LOAD or CT",()=>{
  for(const topology of [undefined,null,"unexpected"]){
    const {panel}=fixture();
    panel.payload.options.topology=topology;
    panel.drafts.topology="load_with_external_ct";
    panel.render();
    const section=topologySection(panel);
    assert.match(section,/<h2 id="ems-meters" tabindex="-1">Układ instalacji<\/h2>/);
    assert.doesNotMatch(section,/<h2[^>]*>Wybrany układ instalacji: Zero Export To/);
    assert.match(section,/Nie rozpoznano zapisanego układu instalacji/);
    assert.doesNotMatch(section,/<div class="meter-grid">/);
  }
});

test("topology section distinguishes saved configuration from fresh actual inverter mode and flags disagreement",()=>{
  for(const [topology,expected,other] of [
    ["load_only","Zero Export To Load","Zero Export To CT"],
    ["load_with_external_ct","Zero Export To CT","Zero Export To Load"]
  ]){
    const {panel}=fixture();
    panel.payload.options.topology=topology;
    Object.assign(panel.payload.data.inputs,{topology,inverter_work_mode:expected});
    panel.render();
    let section=topologySection(panel);
    assert.doesNotMatch(section,/Zapisany układ EMS|Tryb falownika|Niezgodność trybu falownika/);
    assert.doesNotMatch(panel.runtimeMessagesHtml(),/data-runtime-topology-mode/);
    assert.match(panel.shadowRoot.innerHTML,new RegExp('Tryb falownika</span><b>'+expected));
    for(const actual of [other,"Selling First"]){
      Object.assign(panel.payload.data.inputs,{inverter_work_mode:actual,telemetry_valid:false});
      panel.render();section=topologySection(panel);
      assert.doesNotMatch(section,/Zapisany układ EMS|Tryb falownika|Niezgodność trybu falownika/);
      const banner=panel.runtimeMessagesHtml();
      assert.match(banner,/data-severity="error" data-runtime-topology-mode="true"><strong[^>]*>Błąd<\/strong> Niezgodność trybu falownika/);
      assert.ok(banner.includes('falownika to '+actual+', a EMS ustawiono na '+expected));
      assert.ok(panel.shadowRoot.innerHTML.includes('Tryb falownika</span><b>'+actual));
      assert.match(section,new RegExp('<h2 id="ems-meters" tabindex="-1">Wybrany układ instalacji: '+(topology==="load_only"?'Zero Export To Load':'Zero Export To CT')+'</h2>'));
    }
  }
});

test("stale or missing actual modes remain unknown and fresh topology errors produce a safe warning",()=>{
  const {panel}=fixture();
  Object.assign(panel.payload.data.inputs,{inverter_work_mode:"Zero Export To CT",topology_error:"private_balance_detail"});
  panel.render();
  let section=topologySection(panel);
  assert.match(section,/Błąd pomiarów układu/);
  assert.doesNotMatch(section,/private_balance_detail/);
  panel.payload.data.updated_at=new Date(NOW-30001).toISOString();
  panel.render();section=topologySection(panel);
  assert.match(panel.shadowRoot.innerHTML,/Tryb falownika<\/span><b>Brak odczytu/);
  assert.doesNotMatch(panel.runtimeMessagesHtml(),/data-runtime-topology-mode/);
  assert.doesNotMatch(section,/Tryb falownika|Niezgodność trybu falownika|Błąd pomiarów układu/);
  panel.payload.data.updated_at=new Date(NOW).toISOString();
  panel.payload.data.inputs.topology_error=null;
  for(const actual of [undefined,null,""," ","unknown","unavailable"]){
    panel.payload.data.inputs.inverter_work_mode=actual;panel.render();section=topologySection(panel);
    assert.match(panel.shadowRoot.innerHTML,/Tryb falownika<\/span><b>Brak odczytu/);
    assert.doesNotMatch(section,/Tryb falownika|Niezgodność trybu falownika/);
    assert.doesNotMatch(panel.runtimeMessagesHtml(),/data-runtime-topology-mode/);
  }
  panel.payload.data.inputs.inverter_work_mode='<img src=x onerror="alert(1)">';
  panel.render();section=topologySection(panel);
  assert.match(panel.shadowRoot.innerHTML,/Tryb falownika<\/span><b>&lt;img/);
  assert.match(panel.runtimeMessagesHtml(),/data-runtime-topology-mode="true"[\s\S]*?&lt;img/);
  assert.doesNotMatch(panel.runtimeMessagesHtml(),/<img/);
  assert.doesNotMatch(section,/<img|Tryb falownika/);
});

test("topology readouts retain true zero and reject missing malformed or unvalidated readings",()=>{
  const {panel}=fixture();
  panel.payload.options.topology="load_with_external_ct";
  Object.assign(panel.payload.data.inputs,{topology:"load_with_external_ct",raw_load_power:0,
    grid_port_power:0,outside_load_w:0,outside_power_valid:true,load_power:0,grid_power:0});
  panel.render();
  let section=topologySection(panel);
  assert.equal((section.match(/<strong>0 /g)||[]).length,4);
  for(const value of [undefined,null,"unknown","",Infinity,NaN,true]){
    for(const key of ["raw_load_power","grid_port_power","outside_load_w","load_power","grid_power"])
      panel.payload.data.inputs[key]=value;
    panel.render();section=topologySection(panel);
    assert.equal((section.match(/<strong>— /g)||[]).length,4);
  }
  Object.assign(panel.payload.data.inputs,{outside_load_w:0,outside_power_valid:false});
  panel.render();section=topologySection(panel);
  assert.match(meteringTile(section,"Odbiory między GRID a CT"),/<strong>— /);
  assert.match(section,/Zero Export To CT — brak poprawnego bilansu licznika CT i portu GRID/);
});

test("rejects snapshots over thirty seconds old and future timestamps",()=>{
  const {panel}=fixture();
  panel.payload.data.updated_at=new Date(NOW-30001).toISOString();
  assert.equal(panel.measurement("soc"),null);
  assert.equal(panel.kw("grid_power"),null);
  panel.render();assert.match(panel.shadowRoot.innerHTML,/Brak aktualnego odczytu/);
  panel.payload.data.updated_at=new Date(NOW+1).toISOString();
  assert.equal(panel.snapshotFresh(),false);
  panel.payload.data.updated_at=new Date(NOW-30000).toISOString();
  assert.equal(panel.snapshotFresh(),true);
});

test("unknown reason codes do not leak into the simple panel",()=>{
  const {panel}=fixture();
  panel.payload.mode="active";
  panel.payload.data.control.reason="private_internal_rule_xyz";
  panel.render();
  assert.match(panel.shadowRoot.innerHTML,/Silnik sprawdza plan i dostępne dane/);
  assert.doesNotMatch(panel.shadowRoot.innerHTML,/private_internal_rule_xyz/);
  panel.payload.data.control.reason="constructor";
  panel.payload.data.control.target_source="__proto__";
  panel.render();
  assert.match(panel.shadowRoot.innerHTML,/Silnik sprawdza plan i dostępne dane/);
  assert.doesNotMatch(panel.shadowRoot.innerHTML,/function Object|\[object Object\]/);
});

test("escapes names, source errors and user-visible data",async()=>{
  const {panel}=fixture();
  const attack='<img src=x onerror="alert(1)">';
  panel.payload.effective_loads=[{name:attack,energy_entity:"sensor.test",included_in_load:true}];
  panel.payload.data.control.reason=attack;
  panel.error=attack;
  panel.render();
  assert.doesNotMatch(panel.shadowRoot.innerHTML.replaceAll('<img src="/deye_ems_static/gaszu-mark.svg" width="38" height="38" alt="GASZU">',""),/<img/);
  assert.match(panel.shadowRoot.innerHTML,/&lt;img/);
  assert.match(panel.shadowRoot.innerHTML,/&quot;alert\(1\)&quot;/);
});

test("polling keeps a focused input and preserves its draft after blur",async()=>{
  const {panel}=fixture();
  const input=panel.shadowRoot.querySelector('input[data-key="min_soc_percent"]');
  input.value="55";input.events.input();
  panel.shadowRoot.activeElement=input;
  const html=panel.shadowRoot.innerHTML;
  await panel.refresh();
  assert.equal(panel.shadowRoot.innerHTML,html);
  assert.equal(input.value,"55");
  panel.shadowRoot.activeElement=null;
  panel.render();
  assert.equal(panel.shadowRoot.querySelector('input[data-key="min_soc_percent"]').value,"55");
});

test("successful save clears only that draft and uses the confirmed option",async()=>{
  const {panel,calls}=fixture();
  panel.drafts={min_soc_percent:"55",capacity_kwh:"70"};
  panel._hass.callWS=async message=>{calls.push(message);return {...panel.payload,options:{...panel.payload.options,min_soc_percent:55}};};
  await panel.command({command:"option",key:"min_soc_percent",value:55},"min_soc_percent");
  assert.equal(panel.drafts.min_soc_percent,undefined);
  assert.equal(panel.drafts.capacity_kwh,"70");
  assert.equal(panel.shadowRoot.querySelector('input[data-key="min_soc_percent"]').value,"55");
  assert.equal(calls[0].value,55);
});

test("an old in-flight status cannot overwrite a confirmed option save",async()=>{
  const {panel}=fixture();
  const old=panel.payload;
  let resolveStatus;
  panel._hass.callWS=message=>message.type==="deye_ems/status"?new Promise(resolve=>{resolveStatus=resolve;}):Promise.resolve({...old,options:{...old.options,min_soc_percent:55}});
  const status=panel.refresh();
  await panel.command({command:"option",key:"min_soc_percent",value:55},"min_soc_percent");
  resolveStatus(old);
  await status;
  assert.equal(panel.payload.options.min_soc_percent,55);
  assert.equal(panel.shadowRoot.querySelector('input[data-key="min_soc_percent"]').value,"55");
});

test("błąd polecenia zachowuje wpisane dane i wyświetla polski komunikat",async()=>{
  const {panel}=fixture();
  panel.drafts.min_soc_percent="55";
  panel._hass.callWS=async()=>{throw new Error('<script>fail()</script>');};
  await panel.command({command:"option",key:"min_soc_percent",value:55},"min_soc_percent");
  assert.equal(panel.busy,false);
  assert.equal(panel.drafts.min_soc_percent,"55");
  assert.equal(panel.shadowRoot.querySelector('input[data-key="min_soc_percent"]').value,"55");
  assert.doesNotMatch(panel.shadowRoot.innerHTML,/<script>/);
  assert.match(panel.shadowRoot.innerHTML,/Home Assistant odrzucił zmianę ustawienia/);
});

test("additional-load management is inline and has no external requests",()=>{
  const {panel}=fixture();
  assert.match(panel.loadsHtml(),/id="load-add"/);
  assert.doesNotMatch(panel.loadsHtml(),/href=/);
  assert.deepEqual(source.match(/\bfetch\([^,]+/g), ['fetch(path']);
  assert.match(source,/readAppearance\("\/deye_ems_static\/appearance.css"\)/);
  assert.match(source,/readAppearance\("\/local\/deye-ems\/appearance.css"\)/);
  assert.doesNotMatch(source,/XMLHttpRequest|import\s*\(/);
  assert.deepEqual(source.match(/https?:\/\/[^'"\s]+/g),["https://bip.ure.gov.pl/download/3/20340/TauronSprzedaz.pdf#page=9","https://www.tauron.pl/-/media/offer-documents/produkty/tarcza/2022_02_01_TS-GZE_InfCenyBruttoWycTarTD_G_BAZA.ashx#page=1","https://bip.ure.gov.pl/download/3/21400/TauronSprzedaz.pdf#page=11","https://www.tauron-dystrybucja.pl/-/media/offer-documents/dystrybucja/aktualna-taryfa/stawki-brutto-w-grupach-g-na-rok-2027.ashx","https://github.com/gaszu/deye-ems/releases/tag/v"]);
});

const PUMP={id:"configured_heatpump",name:"Pompa ciepła",energy_entity:"sensor.pump_energy",power_entity:"",included_in_load:true};
test("the saved receiver list is authoritative even when raw extra_loads is empty",()=>{
  const {panel}=fixture();panel.payload.effective_loads=[PUMP];panel.render();
  assert.match(panel.loadsHtml(),/Pompa ciepła/);assert.match(panel.loadsHtml(),/sensor\.pump_energy/);
  assert.match(panel.loadsHtml(),/data-load-edit="0"/);assert.match(panel.loadsHtml(),/data-load-delete="0"/);
  assert.doesNotMatch(panel.loadsHtml(),/Brak skonfigurowanych/);
});
test("saving a new receiver sends only its fields and the captured revision",async()=>{
  const {panel,calls}=fixture();panel.editLoad();
  Object.assign(panel.loadDraft,{name:"CWU",energy_entity:"sensor.hotwater_energy",power_entity:"sensor.hotwater_power"});
  panel._hass.callWS=async message=>{calls.push(message);return {...panel.payload,loads_revision:"revision-2",effective_loads:[message.channel]};};
  await panel.saveLoad();
  assert.deepEqual(JSON.parse(JSON.stringify(calls[0])),{type:"deye_ems/command",command:"load_save",original_energy_entity:"",channel:{name:"CWU",energy_entity:"sensor.hotwater_energy",power_entity:"sensor.hotwater_power",included_in_load:true,enabled:true},expected_loads_revision:"revision-1"});
  assert.equal(panel.loadDraft,null);assert.equal(panel.payload.effective_loads.length,1);
});
test("editing uses original identity and replaces the list only with server confirmation",async()=>{
  const {panel,calls}=fixture();panel.payload.effective_loads=[PUMP];panel.editLoad(PUMP);panel.loadDraft.name="Ogrzewanie";
  assert.equal(panel.payload.effective_loads[0].name,"Pompa ciepła");
  panel._hass.callWS=async message=>{calls.push(message);return {...panel.payload,effective_loads:[{...PUMP,...message.channel}],loads_revision:"revision-2"};};
  await panel.saveLoad();assert.equal(calls[0].original_energy_entity,PUMP.energy_entity);assert.equal(panel.payload.effective_loads.length,1);assert.equal(panel.payload.effective_loads[0].name,"Ogrzewanie");
});
test("deletion requires the inline confirmation and never targets the source entity",async()=>{
  const {panel,calls}=fixture();panel.payload.effective_loads=[PUMP];panel.render();
  panel.shadowRoot.querySelectorAll("[data-load-delete]")[0].events.click();
  assert.equal(calls.length,0);assert.match(panel.loadsHtml(),/Źródłowe encje pomiarowe i ich historia pozostaną/);
  panel._hass.callWS=async message=>{calls.push(message);return {...panel.payload,effective_loads:[],loads_revision:"revision-2"};};
  await panel.deleteLoad();assert.equal(calls[0].command,"load_delete");assert.equal(calls[0].original_energy_entity,PUMP.energy_entity);assert.equal(calls[0].expected_loads_revision,"revision-1");assert.equal(panel.loadDelete,null);assert.equal(panel.payload.effective_loads.length,0);
});
test("opening and cancelling receiver edits automatically pauses and finishes",async()=>{
  const {panel,calls}=fixture();panel.payload.mode="active";panel.render();
  panel._hass.callWS=async message=>{calls.push(message);return {...panel.payload,mode:message.command==="edit_begin"?"shadow":"active"};};
  await panel.editLoad(PUMP);
  assert.equal(calls[0].command,"edit_begin");assert.equal(panel.loadDraft.energy_entity,PUMP.energy_entity);
  assert.doesNotMatch(panel.loadsHtml(),/Przejdź do obserwacji/);
  await panel.shadowRoot.getElementById("load-cancel").events.click();
  assert.equal(calls.at(-1).command,"edit_end");assert.equal(calls[0].edit_id,calls.at(-1).edit_id);
});
test("load editor drafts and focus survive polling and blur",async()=>{
  const {panel}=fixture();panel.editLoad();const input=panel.shadowRoot.querySelector('[data-load-field="name"]');input.value="Klimatyzacja";input.events.input();panel.shadowRoot.activeElement=input;
  const html=panel.shadowRoot.innerHTML;await panel.refresh();assert.equal(panel.shadowRoot.innerHTML,html);
  panel.shadowRoot.activeElement=null;panel.render();assert.equal(panel.shadowRoot.querySelector('[data-load-field="name"]').value,"Klimatyzacja");
});
test("błąd zapisu odbiornika zachowuje formularz i jego pierwotną rewizję",async()=>{
  const {panel}=fixture();panel.editLoad();panel.loadDraft.name="Nowy";panel.payload.loads_revision="revision-2";
  let sent;panel._hass.callWS=async message=>{sent=message;throw Error('<script>conflict</script>');};
  await panel.saveLoad();assert.equal(sent.expected_loads_revision,"revision-1");assert.equal(panel.loadDraft.name,"Nowy");assert.match(panel.loadsHtml(),/Home Assistant nie potwierdził wykonania polecenia/);assert.doesNotMatch(panel.loadsHtml(),/<script>|conflict/);
});
test("receiver form models SoC and never offers adding its demand to total LOAD",()=>{
  const {panel}=fixture();panel.editLoad(PUMP);
  assert.equal(panel.shadowRoot.querySelector('[data-load-field="included_in_load"]'),undefined);
  assert.equal(panel.shadowRoot.querySelector('[data-load-field="power_entity"]').required,false);
  assert.equal(panel.loadDraft.energy_entity,PUMP.energy_entity);assert.match(panel.loadsHtml(),/prognozy SoC/);
});
test("ON/OFF checkbox sends a toggle and keeps the configured receiver",async()=>{
  const {panel,calls}=fixture();panel.payload.effective_loads=[PUMP];panel.render();
  const input=panel.shadowRoot.querySelectorAll("[data-load-toggle]")[0];assert.equal(input.checked,true);
  panel._hass.callWS=async message=>{calls.push(message);return {...panel.payload,effective_loads:[{...PUMP,enabled:message.enabled}],loads_revision:"revision-2"};};
  input.checked=false;await input.events.change();
  assert.equal(calls[0].command,"load_toggle");assert.equal(calls[0].enabled,false);assert.equal(calls[0].expected_loads_revision,"revision-1");
  assert.equal(panel.payload.effective_loads.length,1);assert.equal(panel.payload.effective_loads[0].energy_entity,PUMP.energy_entity);assert.equal(panel.shadowRoot.querySelectorAll("[data-load-toggle]")[0].checked,false);
  panel.editLoad(panel.payload.effective_loads[0]);assert.equal(panel.loadDraft.enabled,false);
});
test("old rendered rows retain their matching revision after a focused poll",async()=>{
  for(const action of ["edit","delete","toggle"]){
    const {panel}=fixture();panel.payload.effective_loads=[PUMP];panel.render();
    const node=panel.shadowRoot.querySelectorAll('[data-load-'+action+']')[0];
    panel.shadowRoot.activeElement=panel.shadowRoot.querySelector('input[data-key="capacity_kwh"]');
    panel._hass.callWS=async()=>({...panel.payload,effective_loads:[{...PUMP,name:"Changed in another tab"}],loads_revision:"revision-2"});
    await panel.refresh();assert.equal(panel.payload.loads_revision,"revision-2");
    panel.shadowRoot.activeElement=null;
    if(action==="edit"){node.events.click();assert.equal(panel.loadDraft.name,PUMP.name);assert.equal(panel.loadDraft.revision,"revision-1");}
    if(action==="delete"){node.events.click();assert.equal(panel.loadDelete.revision,"revision-1");}
    if(action==="toggle"){let sent;panel._hass.callWS=async message=>{sent=message;throw Error("Stale list");};node.checked=false;await node.events.change();assert.equal(sent.expected_loads_revision,"revision-1");}
  }
});
test("mode changes are displayed during editing and cancellation stays available",async()=>{
  const {panel}=fixture();panel.editLoad(PUMP);const field=panel.shadowRoot.querySelector('[data-load-field="name"]');field.value="Draft";field.events.input();panel.shadowRoot.activeElement=field;
  panel._hass.callWS=async()=>({...panel.payload,mode:"active"});await panel.refresh();
  assert.doesNotMatch(panel.loadsHtml(),/Przejdź do obserwacji/);assert.equal(panel.loadDraft.name,"Draft");assert.equal(panel.shadowRoot.getElementById("load-cancel").disabled,false);
  panel.shadowRoot.activeElement=null;panel.shadowRoot.getElementById("load-cancel").events.click();assert.equal(panel.loadDraft,null);
});
test("phase model requires a fresh explicit runtime confirmation",()=>{
  const {panel}=fixture();panel.payload.data.inputs.grid_charge_balanced=true;panel.render();assert.match(panel.shadowRoot.innerHTML,/Bilansowanie poboru GRID potwierdzone/);
  panel.payload.data.updated_at=new Date(NOW-30001).toISOString();panel.render();assert.doesNotMatch(panel.shadowRoot.innerHTML,/Bilansowanie poboru GRID potwierdzone/);assert.match(panel.shadowRoot.innerHTML,/bilansowanie GRID niepotwierdzone/);
  panel.payload.data.control.phase_model="aggregate_load";panel.render();
  assert.match(panel.shadowRoot.innerHTML,/Bud.{1,4}et sumaryczny w trybie Zero Export To Load/);
});

function hardwareData(panel,phases=1){
  panel.payload.options.hardware_profile={model_id:"SUN-6K-SG04LP1-EU",label:"SUN-6K-SG04LP1-EU",phases,
    connection_phases:3,inverter_phase:"L2",battery_type:"LV",battery_min_v:40,battery_max_v:60,
    rated_power_kw:6,phase_max_power_kw:6,grid_passthrough_a:45,max_charge_current_a:135,
    control_supported:true,source_url:"https://www.deyeinverter.com/product/verified-model.html"};
  panel.payload.options.effective_hardware_limits={inverter_max_power_kw:5,inverter_phase_max_power_kw:4.5};
  panel.render();
}
test("saved catalog models lock only the two inverter power fields",()=>{
  const {panel}=fixture();
  panel.drafts.inverter_max_power_kw=99;
  hardwareData(panel);
  const html=panel.shadowRoot.innerHTML;
  assert.match(html,/Limity ładowania i parametry falownika/);
  assert.match(html,/<input data-key="inverter_max_power_kw"[^>]*value="5" disabled>/);
  assert.match(html,/<input data-key="inverter_phase_max_power_kw"[^>]*value="6" disabled>/);
  for(const key of ["inverter_max_power_kw","inverter_phase_max_power_kw"]){
    assert.ok(html.includes('data-save="'+key+'" class="secondary" disabled'));
  }
  assert.ok(html.includes('data-save="discharge_max_kw" class="secondary" >'));
  panel.payload.options.hardware_profile.model_id="custom";
  panel.render();
  assert.match(panel.shadowRoot.innerHTML,/<input data-key="inverter_max_power_kw"[^>]*value="99">/);
  assert.doesNotMatch(panel.shadowRoot.innerHTML,/<input data-key="inverter_phase_max_power_kw"[^>]*disabled>/);
});

const hardwareForm=(errors={})=>({type:"form",flow_id:"hardware-flow",step_id:"inverter",errors,
  data_schema:[
    {name:"inverter_model",required:true,default:"custom",selector:{select:{options:[{value:"custom",label:"Własny / dotychczasowe parametry"},{value:"SUN-6K-SG04LP1-EU",label:"Deye 6 kW — 1 faza"}]}}},
    {name:"inverter_phases",required:true,default:"3",selector:{select:{options:["1","3"]}}},
    {name:"connection_phases",required:true,default:"3",selector:{select:{options:["1","3"]}}}]});
const hardwareConfirmation=(single=true)=>({type:"form",flow_id:"hardware-flow",step_id:"inverter_confirm",errors:{},
  description_placeholders:{model_preview:"Model SUN-6K-SG04LP1-EU. Jedna faza; dotychczasowa rezerwa SoC i niższe limity zachowane."},
  data_schema:[...(single?[{name:"inverter_phase",required:true,default:"L1",selector:{select:{options:["L1","L2","L3"]}}}]:[]),{name:"confirm_model",required:true,default:false,selector:{boolean:{}}}]});
function nativeHardware(panel,{preview,finish}={}){
  const apiCalls=[],effects={writes:0};
  panel._hass.callApi=async(method,route,data)=>{
    apiCalls.push({method,route,data});
    if(method==="DELETE")return {};
    if(route==="config/config_entries/options/flow")return {type:"menu",flow_id:"hardware-flow",step_id:"init",menu_options:["inverter","parameters","sources"]};
    if(data.next_step_id==="inverter")return hardwareForm();
    if(Object.hasOwn(data,"inverter_model"))return preview?preview(data):hardwareConfirmation(data.connection_phases==="3"&&(data.inverter_model==="SUN-6K-SG04LP1-EU"||data.inverter_phases==="1"));
    assert.equal(data.confirm_model,true);effects.writes++;
    return finish?finish(data):{type:"create_entry",data:{private_server_result:"do-not-retain"}};
  };
  return {apiCalls,effects};
}
function hardwareInput(panel,name,value){
  const input=panel.shadowRoot.querySelector('[data-hardware-field="'+name+'"]');assert.ok(input,name);
  if(input.type==="checkbox")input.checked=value;else input.value=value;
  input.events.input();return input;
}

test("hardware summary is visible in the main panel with separate catalog effective and connection limits",()=>{
  const {panel,calls}=fixture();hardwareData(panel);
  const html=panel.shadowRoot.innerHTML.split('<div class="ems-section-content">')[1];
  assert.match(html,/Falownik i ograniczenia/);assert.match(html,/SUN-6K-SG04LP1-EU/);
  assert.match(html,/Podłączenie falownika<\/span><b>Jednofazowy · L2/);
  assert.match(html,/Przyłącze sieciowe<\/span><b>trójfazowe/);
  assert.match(html,/aria-label="Parametry producenta"/);
  assert.match(html,/Moc znamionowa<\/span><b>6 kW/);
  assert.match(html,/aria-label="Limity używane przez EMS"/);
  assert.match(html,/Moc falownika łącznie<\/span><b>5 kW/);
  assert.match(html,/Moc wyjściowa falownika na fazę<\/span><b>4,5 kW/);
  assert.match(html,/Pobór z sieci łącznie<\/span><b>12 kW/);
  assert.doesNotMatch(html,/Przepustowość GRID → LOAD jest parametrem sprzętowym|Limit poboru jest obok/);
  assert.match(html,/Dokumentacja producenta/);assert.equal(calls.length,0);
});

test("single-phase hardware never describes three-phase balancing even when an old flag is set",()=>{
  const {panel}=fixture();hardwareData(panel);panel.payload.data.inputs.grid_charge_balanced=true;panel.render();
  assert.match(panel.shadowRoot.innerHTML,/Falownik jednofazowy — faza L2/);
  assert.doesNotMatch(panel.shadowRoot.innerHTML,/Bilansowanie poboru GRID potwierdzone/);
  hardwareData(panel,3);assert.match(panel.shadowRoot.innerHTML,/Trójfazowy/);
  assert.match(panel.shadowRoot.innerHTML,/Bilansowanie poboru GRID potwierdzone/);
});

test("single-phase LOAD readout displays only the actual connected port phase",()=>{
  const {panel}=fixture();hardwareData(panel);Object.assign(panel.payload.data.inputs,{grid_l1_power:0,grid_l2_power:1200,grid_l3_power:0});
  panel.render();const html=meteringTile(panel.topologyHtml(),"Port GRID falownika");
  assert.match(html,/<dt>L2<\/dt><dd>1,2 /);assert.doesNotMatch(html,/<dt>L[13]<\/dt>/);
  assert.doesNotMatch(panel.topologyHtml(),/Zewnętrzny CT/);
  const regulation=panel.shadowRoot.innerHTML.split("<h2>Regulacja ładowania</h2>")[1].split("</section>")[0];
  assert.match(regulation,/Nastawy ładowania/);
  assert.doesNotMatch(regulation,/GRID L2|L1 \/ L2 \/ L3|Zwykła korekta|<p class="legend">/);
});

test("single-phase inverter still displays all real utility CT phases on a three-phase connection",()=>{
  const {panel}=fixture();hardwareData(panel);panel.payload.options.topology="load_with_external_ct";
  Object.assign(panel.payload.data.inputs,{topology:"load_with_external_ct",grid_l1_power:1100,grid_l2_power:1200,grid_l3_power:1300});
  panel.payload.data.inputs.grid_port_l2_power=800;
  const html=panel.topologyHtml();
  assert.match(meteringTile(html,"Port GRID falownika"),/<dt>L2<\/dt><dd>0,8 /);
  assert.doesNotMatch(meteringTile(html,"Port GRID falownika"),/<dt>L[13]<\/dt>/);
  assert.match(meteringTile(html,"Przyłącze"),/<dt>L1<\/dt><dd>1,1 .*<dt>L2<\/dt><dd>1,2 .*<dt>L3<\/dt><dd>1,3 /);
  panel.render();
  const regulation=panel.shadowRoot.innerHTML.split("<h2>Regulacja ładowania</h2>")[1].split("</section>")[0];
  assert.doesNotMatch(regulation,/CT L1|L1 \/ L2 \/ L3|<p class="legend">/);
});

test("one-phase CT connection has one readout while stale or unknown phase readings remain missing",()=>{
  const {panel}=fixture();hardwareData(panel);Object.assign(panel.payload.options.hardware_profile,{connection_phases:1,inverter_phase:"L1"});
  panel.payload.options.topology="load_with_external_ct";Object.assign(panel.payload.data.inputs,{topology:"load_with_external_ct",grid_l1_power:1250,grid_l2_power:0,grid_l3_power:0});
  const tile=()=>meteringTile(panel.topologyHtml(),"Przyłącze");
  assert.match(tile(),/<dt>L1<\/dt><dd>1,3 /);assert.doesNotMatch(tile(),/<dt>L[23]<\/dt>/);
  panel.payload.data.updated_at=new Date(NOW-30001).toISOString();assert.match(tile(),/<dt>L1<\/dt><dd>— /);
  panel.payload.options.hardware_profile.inverter_phase="unknown";assert.match(tile(),/Faza podłączenia niepotwierdzona/);assert.doesNotMatch(tile(),/<dt>L[123]<\/dt>/);
});

test("hardware names and URLs are escaped and unsupported control is explicit",()=>{
  const {panel}=fixture();hardwareData(panel);const h=panel.payload.options.hardware_profile;
  h.label='<img src=x onerror="unexpected()">';h.inverter_phase='<script>x</script>';h.control_supported=false;
  for(const source_url of ["javascript:unexpected()","https://untrusted.example/model","https://deye.com/\" onload=x","https://deye.com/\nattack"]){
    h.source_url=source_url;const html=panel.hardwareHtml();assert.doesNotMatch(html,/<img|<script|href=/);
    assert.match(html,/nie ma potwierdzonej obsługi sterowania/);assert.match(html,/&lt;img/);
  }
});

test("hardware opens native model selection without changing options source or mode",async()=>{
  const {panel,calls}=fixture(),before=JSON.stringify(panel.payload),{apiCalls,effects}=nativeHardware(panel);
  await panel.shadowRoot.getElementById("hardware-open").events.click();
  assert.equal(panel.hardwareFlow.step_id,"inverter");assert.equal(panel.hardwareDraft.inverter_model,"custom");
  assert.match(panel.hardwareEditorHtml(),/Pokaż parametry modelu/);
  assert.equal(JSON.stringify(panel.payload),before);assert.equal(effects.writes,0);assert.equal(calls.length,0);
  assert.deepEqual(JSON.parse(JSON.stringify(apiCalls)),[
    {method:"POST",route:"config/config_entries/options/flow",data:{handler:"test-entry"}},
    {method:"POST",route:"config/config_entries/options/flow/hardware-flow",data:{next_step_id:"inverter"}}]);
});

test("hardware selection previews single-phase model and only explicit consent saves",async()=>{
  const {panel,calls}=fixture(),{apiCalls,effects}=nativeHardware(panel),before=JSON.stringify(panel.payload);
  await panel.openHardware();assert.doesNotMatch(panel.hardwareEditorHtml(),/data-hardware-field="inverter_phase"/);hardwareInput(panel,"inverter_model","SUN-6K-SG04LP1-EU");
  await panel.submitHardware();assert.equal(effects.writes,0);assert.equal(panel.hardwareFlow.step_id,"inverter_confirm");
  assert.deepEqual(JSON.parse(JSON.stringify(apiCalls.at(-1).data)),{inverter_model:"SUN-6K-SG04LP1-EU",inverter_phases:"3",connection_phases:"3"});
  hardwareInput(panel,"inverter_phase","L2");assert.equal(panel.hardwareDraft.confirm_model,false);assert.match(panel.hardwareEditorHtml(),/dotychczasowa rezerwa SoC i niższe limity zachowane/);
  const count=apiCalls.length;await panel.submitHardware();assert.equal(apiCalls.length,count);assert.match(panel.hardwareEditorHtml(),/zaznacz potwierdzenie/);
  hardwareInput(panel,"confirm_model",true);await panel.shadowRoot.getElementById("hardware-form").events.submit({preventDefault(){}});
  assert.equal(effects.writes,1);assert.equal(panel.hardwareFlow.type,"create_entry");assert.equal(panel.payload.mode,"shadow");
  assert.deepEqual(JSON.parse(JSON.stringify(apiCalls.at(-1).data)),{inverter_phase:"L2",confirm_model:true});
  assert.equal(JSON.stringify(panel.payload),before);assert.ok(calls.every(message=>message.type==="deye_ems/status"));
  assert.doesNotMatch(JSON.stringify(panel.hardwareFlow)+panel.hardwareEditorHtml(),/do-not-retain|private_server_result/);
});

test("cancelling hardware selection or preview deletes only the draft",async()=>{
  for(const preview of [false,true]){
    const {panel}=fixture(),before=JSON.stringify(panel.payload),{apiCalls,effects}=nativeHardware(panel);
    await panel.openHardware();hardwareInput(panel,"inverter_model","SUN-6K-SG04LP1-EU");if(preview)await panel.submitHardware();
    await panel.shadowRoot.getElementById("hardware-cancel").events.click();
    assert.equal(effects.writes,0);assert.equal(panel.hardwareOpen,false);assert.equal(panel.hardwareFlow,null);
    assert.deepEqual(JSON.parse(JSON.stringify(panel.hardwareDraft)),{});assert.equal(JSON.stringify(panel.payload),before);
    assert.equal(apiCalls.at(-1).method,"DELETE");assert.match(apiCalls.at(-1).route,/hardware-flow$/);
  }
});

test("hardware form drafts and focus survive status polling",async()=>{
  const {panel}=fixture();nativeHardware(panel);await panel.openHardware();hardwareInput(panel,"inverter_model","SUN-6K-SG04LP1-EU");await panel.submitHardware();
  const input=hardwareInput(panel,"inverter_phase","L2");panel.shadowRoot.activeElement=input;
  const html=panel.shadowRoot.innerHTML;await panel.refresh();assert.equal(panel.shadowRoot.innerHTML,html);
  assert.equal(panel.hardwareDraft.inverter_phase,"L2");panel.shadowRoot.activeElement=null;panel.render();
  assert.equal(panel.shadowRoot.querySelector('[data-hardware-field="inverter_phase"]').value,"L2");
});

test("hardware validation errors preserve selection and never echo raw errors",async()=>{
  const {panel}=fixture();nativeHardware(panel,{preview:()=>hardwareForm({base:"private-provider-error"})});
  await panel.openHardware();hardwareInput(panel,"inverter_phases","1");await panel.submitHardware();
  assert.equal(panel.hardwareDraft.inverter_phases,"1");assert.match(panel.hardwareEditorHtml(),/Sprawdź wybór modelu/);
  assert.doesNotMatch(panel.hardwareEditorHtml(),/private-provider-error/);
});

test("hardware pauses automatically and still cannot save after an external mode change",async()=>{
  const {panel,calls}=fixture(),{apiCalls,effects}=nativeHardware(panel);panel.payload.mode="active";panel.render();
  panel._hass.callWS=async m=>{calls.push(m);return {...panel.payload,mode:"shadow"};};
  await panel.openHardware();assert.equal(calls[0].command,"edit_begin");assert.equal(panel.hardwareFlow.step_id,"inverter");
  assert.doesNotMatch(panel.hardwareEditorHtml(),/Przejdź do obserwacji/);
  panel.payload.mode="active";const count=apiCalls.length;await panel.submitHardware();assert.equal(apiCalls.length,count);assert.equal(effects.writes,0);
  await panel.cancelHardware();assert.equal(calls.at(-1).command,"edit_end");
});

test("hardware confirmation is never prechecked from a server default and unknown schemas cannot be submitted",async()=>{
  const {panel}=fixture();nativeHardware(panel,{preview:()=>{const result=hardwareConfirmation();result.data_schema[0].default=true;return result;}});
  await panel.openHardware();await panel.submitHardware();assert.equal(panel.hardwareDraft.confirm_model,false);
  await panel.cancelHardware();nativeHardware(panel,{preview:()=>({...hardwareConfirmation(),data_schema:[{name:"api_key",default:"do-not-copy",selector:{text:{}}}]})});
  await panel.openHardware();await panel.submitHardware();assert.match(panel.hardwareEditorHtml(),/Nie udało się/);
  assert.doesNotMatch(panel.hardwareEditorHtml()+JSON.stringify(panel.hardwareFlow),/do-not-copy|api_key/);
});

test("hardware committing save cannot be cancelled while a cancelled late opening cannot return",async()=>{
  const {panel}=fixture();let finish;nativeHardware(panel,{finish:()=>new Promise(resolve=>{finish=resolve;})});
  await panel.openHardware();await panel.submitHardware();hardwareInput(panel,"confirm_model",true);
  const saving=panel.submitHardware();assert.equal(panel.hardwareCommitting,true);assert.equal(panel.shadowRoot.getElementById("hardware-cancel").disabled,true);
  await panel.cancelHardware();assert.equal(panel.hardwareOpen,true);finish({type:"create_entry"});await saving;
  assert.equal(panel.hardwareFlow.type,"create_entry");await panel.cancelHardware();
  let opened;const apiCalls=[];panel._hass.callApi=async(method,route)=>{apiCalls.push({method,route});return method==="POST"?new Promise(resolve=>{opened=resolve;}):{};};
  const opening=panel.openHardware();await flush();await panel.cancelHardware();
  opened({type:"menu",flow_id:"late-hardware-flow",step_id:"init",menu_options:["inverter"]});await opening;await flush();
  assert.equal(panel.hardwareOpen,false);assert.equal(panel.hardwareFlow,null);assert.equal(apiCalls.at(-1).method,"DELETE");assert.match(apiCalls.at(-1).route,/late-hardware-flow$/);
});

test("hardware editor participates in unsaved-change protection and disconnect cleanup",async()=>{
  const {panel,reloads}=fixture(),{apiCalls}=nativeHardware(panel);await panel.openHardware();
  assert.equal(panel.hasUnsavedChanges(),true);assert.equal(panel.reloadInterface(),false);assert.equal(reloads(),0);
  panel.disconnectedCallback();await flush();assert.equal(panel.hardwareOpen,false);assert.equal(panel.hardwareFlow,null);
  assert.ok(apiCalls.some(call=>call.method==="DELETE"&&call.route.endsWith("hardware-flow")));
});

function calendarData(panel,changes={}){
  panel.payload.options.tariff_calendar={profile_id:"legacy_g13",label:"Dotychczasowy harmonogram EMS G13",version:"legacy-1",clock_basis:"local",runtime_allowed:true,preview_only:false,
    current_zone:"off_peak",next_change:"2026-11-11T04:00:00+01:00",
    today:[{start:"2026-11-10T07:00:00+01:00",end:"2026-11-10T13:00:00+01:00",zone:"morning_peak",grid_charge_allowed:false,reason:"winter",legacy_slot:3}],
    tomorrow:[{start:"2026-11-11T00:00:00+01:00",end:"2026-11-11T04:00:00+01:00",zone:"off_peak",grid_charge_allowed:true,reason:"winter",legacy_slot:1}],...changes};
  panel.render();return panel.tariffCalendarHtml()+panel.forecastPlanHtml();
}
test("retained calendar remains selected until an explicit tariff choice and render is read only",()=>{
  const {panel,calls}=fixture();const html=calendarData(panel);
  assert.match(html,/Dotychczasowy harmonogram EMS G13/);assert.match(html,/Dziś/);assert.match(html,/Noc · do 07:00/);
  assert.match(html,/Szczyt przedpołudniowy/);assert.match(html,/Zablokowane/);assert.match(html,/Dozwolone według polityki EMS/);
  assert.match(html,/Czas lokalny Europe\/Warsaw/);assert.match(html,/Sezon zimowy/);
  assert.match(html,/Zachowany własny harmonogram G13/);assert.match(html,/po wyborze i potwierdzeniu taryfy/);assert.ok(panel.shadowRoot.getElementById("tariff-open"));
  const [main, advanced]=panel.shadowRoot.innerHTML.split('<div class="ems-section-content">');
  assert.match(main,/Harmonogram taryfy/);
  assert.doesNotMatch(main,/id="tariff-open"/);
  assert.doesNotMatch(advanced.split('<div data-ems-view="ems-settings"><details>')[0],/Ustawienia zaawansowane i szczegóły/);
  const views=panel.shadowRoot.innerHTML.split(/<div data-ems-view="/).slice(1);
  assert.ok(views.some(view=>view.startsWith('ems-settings"')&&view.includes('id="tariff-open"')));
  assert.ok(views.filter(view=>view.startsWith('ems-tariff"')).every(view=>!view.includes('id="tariff-open"')));
  assert.equal(calls.length,0);
});
test("tariff zones and calculation details are a persistent region rather than a disclosure",()=>{
  const {panel,calls}=fixture();
  const html=calendarData(panel);
  const region=html.split('<div class="tn-details" role="region" aria-labelledby="tariff-zone-details-heading">')[1];
  assert.ok(region);assert.match(region,/<h3 id="tariff-zone-details-heading">Strefy i profil taryfy<\/h3>/);
  assert.match(region,/Operator i taryfa/);
  const tariff=panel.tariffCalendarHtml(), forecast=panel.forecastPlanHtml();
  assert.match(tariff,/Oszczędność na G13/);assert.match(tariff,/Oszczędności dzięki EMS/);
  assert.doesNotMatch(tariff,/Plan do 07:00|tn-story|Noc · do 07:00|<h3>Dziś/);
  assert.match(forecast,/Plan do 07:00[\s\S]*Dziś[\s\S]*Noc · do 07:00/);
  assert.doesNotMatch(forecast,/tariff-cost-form|Operator i taryfa/);
  assert.doesNotMatch(html,/<details class="tn-details"|<summary>Strefy taryfy/);
  panel.render();assert.match(panel.shadowRoot.innerHTML,/<div class="tn-details" role="region"/);
  assert.equal(calls.length,0);
});

test("annual tariff notice warns before unverified year without changing current permissions",()=>{
  const {panel,calls}=fixture();const overdue={profile_id:"tauron_g13_2026",within_validity:true,valid:true,
    annual_update:{pending:true,next_year:2028,validated_until:"2027-12-31"}};
  const html=calendarData(panel,overdue);
  assert.match(html,/EMS oczekuje na zweryfikowany kalendarz TAURON na 2028 r\./);
  assert.match(html,/Dotychczasowe reguły obowiązują do 2027-12-31/);
  assert.doesNotMatch(html,/podgląd nie potwierdza zgody/);
  assert.doesNotMatch(calendarData(panel,{...overdue,annual_update:{pending:false}}),/EMS oczekuje/);
  assert.match(calendarData(panel,{...overdue,within_validity:false,valid:false,issue:"tariff_outside_validity"}),/Brak zweryfikowanego kalendarza/);
  assert.equal(calls.length,0);
});
test("preview calendar and fixed meter clock are distinct from a runtime schedule",()=>{
  const {panel}=fixture();const html=calendarData(panel,{profile_id:"tauron_g13_2026",label:"TAURON G13 — podgląd",preview_only:true,runtime_allowed:false,clock_basis:"fixed_cet"});
  assert.match(html,/Stały czas zimowy/);assert.match(html,/podgląd nie potwierdza zgody/);assert.doesNotMatch(html,/Zachowany profil G13 z wersji 1.x/);
});
test("calendar rejects malformed intervals and escapes labels without reading raw source URLs",()=>{
  const {panel}=fixture();const html=calendarData(panel,{label:'<img src=x>',version:'<script>x</script>',source_url:'javascript:unexpected()',
    today:[{start:"unknown",end:"unknown",zone:"off_peak",grid_charge_allowed:true},{start:"2026-11-10T13:00:00+01:00",end:"2026-11-10T07:00:00+01:00",zone:"off_peak",grid_charge_allowed:true}]});
  assert.match(html,/&lt;img/);assert.match(html,/Brak poprawnych przedziałów/);assert.doesNotMatch(html,/<img|<script|javascript:/);
});

const flush=()=>new Promise(resolve=>setImmediate(resolve));
test("both SoC targets accept 100 percent without overwriting existing settings",()=>{
  const {panel}=fixture();
  panel.payload.options.grid_max_soc_percent=91;
  panel.payload.options.winter_weather_soc_percent=75;
  panel.render();
  assert.match(panel.shadowRoot.innerHTML,/data-key="grid_max_soc_percent" type="number" min="45" max="100" step="1" value="91"/);
  assert.match(panel.shadowRoot.innerHTML,/data-key="winter_weather_soc_percent" type="number" min="45" max="100" step="1" value="75"/);
});

test("sources group the applied readings without a nested scroll area or a configuration request",()=>{
  const {panel,calls}=fixture();
  panel.payload.sources={soc:"sensor.site_soc",work_mode:"select.mode",grid_power:"sensor.power",
    pv_power:"sensor.solar",tou_time_3:"time.slot3",pc_energy_total:"sensor.pump"};
  panel.payload.effective_loads=[{name:"Bojler",energy_entity:"sensor.heater",power_entity:"sensor.heater_power"}];
  const html=panel.sourcesHtml();
  panel.payload.options.wizard_sources=["grid_power"];
  assert.equal((panel.sourcesHtml().match(/class="source-lock"/g)||[]).length,0);
  assert.match(html,/Bojler · energia[\s\S]*sensor.heater[\s\S]*Bojler · moc/);
  assert.doesNotMatch(html,/sensor.pump|pc_energy/);
  assert.equal((html.match(/data-source-group=/g)||[]).length,6);
  assert.match(html,/id="source-readings" data-expanded="false"/);
  assert.match(html,/aria-expanded="false">Pokaż encje/);
  panel.showSourceIds=true;
  assert.match(panel.sourcesHtml(),/aria-expanded="true">Ukryj encje/);
  assert.equal((html.match(/aria-pressed="true"/g)||[]).length,1);
  assert.match(html,/data-source-group="battery"[^>]+aria-pressed="true"/);
  assert.match(html,/id="source-sheet-power"[^>]+ hidden>/);
  assert.doesNotMatch(html,/class="source-list"|data-source-field/);
  assert.deepEqual(calls,[]);
});

test("managed outage and an actual single-phase replacement have different notices",()=>{
  const {panel}=fixture();
  panel.payload.options.wizard_sources=["voltage"];
  panel._hass.states["sensor.voltage"]={state:"unavailable"};
  const waiting=panel.sourceRecordHtml("voltage","sensor.voltage");
  assert.match(waiting,/Encja chwilowo niedostępna/);
  assert.doesNotMatch(waiting,/potwierdź odpowiednik/);
  panel._hass.states["sensor.voltage"].state="53";
  assert.doesNotMatch(panel.sourceRecordHtml("voltage","sensor.voltage"),/source-note/);
  panel.payload.options.source_alternatives=["soc"];
  assert.match(panel.sourceRecordHtml("soc","sensor.absent"),/potwierdź odpowiednik dla falownika jednofazowego/);
  assert.doesNotMatch(panel.sourceRecordHtml("soc",""),/source-note/);
});

test("solar sources show only the selected acquisition path and never synthesize receivers",()=>{
  const {panel}=fixture();
  panel.payload.sources={pv_power:"sensor.pv",pv_today:"sensor.manual",pv_day3:"",pc_energy_total:"sensor.ignored"};
  panel.payload.effective_loads=[];
  panel.payload.data.solcast={api_enabled:true};
  const direct=panel.sourcesHtml();
  assert.match(direct,/Bezpośrednio z API/);
  assert.doesNotMatch(direct,/sensor.manual|sensor.ignored|source-choice-loads|Prognoza PV na pojutrze/);
  panel.payload.data.solcast.api_enabled=false;
  const manual=panel.sourcesHtml();
  assert.match(manual,/sensor.manual/);
  assert.doesNotMatch(manual,/Bezpośrednio z API|Prognoza PV na pojutrze/);
});

test("switching source groups and refreshing does not overwrite drafts or write to HA",()=>{
  const {panel,calls}=fixture();
  panel.payload.sources={soc:"sensor.site_soc",pv_power:"sensor.solar",battery_alarm:"binary_sensor.alarm"};
  panel._hass.states["binary_sensor.alarm"]={state:"off"};
  panel.render();
  const root=panel.shadowRoot,choices=root.querySelectorAll("[data-source-group]");
  const nodes=Object.fromEntries(["battery","solar"].map(id=>["source-sheet-"+id,{hidden:id!=="battery"}]));
  const get=root.getElementById.bind(root);
  root.getElementById=id=>nodes[id]??get(id);
  for(const item of choices){
    item.setAttribute=(key,value)=>{item.attrs[key]=value;};
    item.focus=()=>{item.wasFocused=true;};
  }
  panel.sourceDraft={soc:"sensor.unsaved"};
  choices[1].events.click();
  assert.equal(nodes["source-sheet-battery"].hidden,true);
  assert.equal(nodes["source-sheet-solar"].hidden,false);
  panel.render();
  assert.match(panel.sourcesHtml(),/data-source-group="solar"[^>]+aria-pressed="true"/);
  choices[1].events.keydown({key:"Home",preventDefault(){}});
  assert.equal(choices[0].wasFocused,true);
  assert.equal(panel.sourceGroup,"battery");
  assert.match(panel.sourceSummaryHtml(),/Alarm baterii · Brak/);
  panel._hass.states["binary_sensor.alarm"].state="on";
  assert.match(panel.sourceSummaryHtml(),/Alarm baterii · Aktywny/);
  assert.equal(panel.sourceDraft.soc,"sensor.unsaved");
  assert.deepEqual(calls,[]);
});

test("legacy payload follows inverter and connection independently",()=>{
  const {panel}=fixture();
  panel.payload.sources={grid_power:"sensor.total",grid_l1_power:"sensor.port",load_l2_power:"sensor.load2",
    ct_grid_l3_power:"sensor.meter3",asymmetric_phase_feeding:"switch.balance"};
  for(const [phases,connection_phases] of [[1,1],[1,3],[3,3]]){
    panel.payload.options.hardware_profile={phases,connection_phases};
    const html=panel.sourceSummaryHtml();
    assert.ok(html.includes("sensor.total"));
    for(const id of ["sensor.port","sensor.load2","switch.balance"])assert.equal(html.includes(id),phases===3);
    assert.equal(html.includes("sensor.meter3"),connection_phases===3);
  }
});

test("partial source payloads select an existing group and never expose unrelated keys",()=>{
  const {panel}=fixture();
  panel.sourceGroup="battery";
  panel.payload.sources={tou_time_6:"time.slot6",other:"sensor.unrelated"};
  const html=panel.sourceSummaryHtml();
  assert.match(html,/data-source-group="tou"[^>]+aria-pressed="true"/);
  assert.doesNotMatch(html,/sensor.unrelated|source-sheet-battery/);
  panel.payload.sources={};
  assert.match(panel.sourceSummaryHtml(),/Brak informacji o przypisaniach/);
});

test("saved assignments and their HA readings remain visible independently of the wizard",async()=>{
  const {panel,calls}=fixture(),{apiCalls,effects}=nativeSources(panel);
  panel.payload.mode="active";
  Object.assign(panel.payload.options,{entity_prefix:"site_",battery_source_profile:"manual"});
  panel.payload.history_entities={entity_prefix:"sensor.prefix",battery_source_profile:"sensor.profile"};
  panel.payload.sources={soc:"sensor.site_soc",load_power:"sensor.power",battery_fault:"binary_sensor.fault",
    voltage:"sensor.missing",ct_grid_power:"",tou_time_3:"time.slot3",battery_power:"sensor.offline",
    grid_power:"sensor.invalid",work_mode:"select.mode",solar_sell:"switch.sell",battery_alarm:'<img src=x>'};
  Object.assign(panel._hass.states,{"sensor.site_soc":{state:"45",attributes:{unit_of_measurement:"%"}},
    "sensor.power":{state:"0",attributes:{unit_of_measurement:"W"}},"sensor.offline":{state:"unavailable"},
    "time.slot3":{state:"07:00:00"},"sensor.invalid":{state:"matching_ha_state"},
    "select.mode":{state:"Zero Export To CT"},"switch.sell":{state:"off"}});
  panel.render();
  const html=panel.sourcesHtml();
  for(const text of ["site_","Ręczne przypisanie","sensor.site_soc","45 %","0 W","07:00:00","Zero Export To CT",
    "Niedostępna","Nie przypisano","Wył.","Błąd baterii","Sprawdź przypisanie"])assert.ok(html.includes(text),text);
  for(const id of ["sensor.site_soc","sensor.power","sensor.prefix","sensor.profile","time.slot3"])
    assert.ok(html.includes('data-history-entity="'+id+'"'));
  assert.doesNotMatch(html,/matching_ha_state|<img|data-source-field/);
  assert.equal(apiCalls.length,0);assert.equal(calls.length,0);
  panel.payload.mode="shadow";
  await panel.openSources();sourceInput(panel,"entity_prefix","other_");
  await panel.submitSources();
  const saved=panel.sourceSummaryHtml();
  assert.match(saved,/sensor\.site_soc/);
  assert.doesNotMatch(saved,/other_|sensor\.server_generated_soc/);
  assert.equal(effects.writes,0);
});

const prefixForm=(errors={},profile="deye")=>({type:"form",flow_id:"source-flow",step_id:"entity_prefix",errors,
  data_schema:[{name:"entity_prefix",required:true,default:"existing_site_",selector:{text:{}}},
    {name:"battery_source_profile",required:true,default:profile,selector:{select:{options:[
      {value:"deye",label:"Deye — dane baterii z falownika"},{value:"yambms",label:"YamBMS — opcjonalne osobne źródło"},{value:"manual",label:"Ręczne przypisanie źródeł baterii"}]}}}]});
const sourceForm=()=>({type:"form",flow_id:"source-flow",step_id:"sources",errors:{},
  description_placeholders:{prefix_preview:"Prefiks: new_site_. Sprawdź propozycje. Istnienie encji nie potwierdza zgodności pomiarów."},
  data_schema:[{name:"soc",description:{suggested_value:"sensor.server_generated_soc"},selector:{entity:{domain:"sensor"}}},
    {name:"load_power",description:{suggested_value:"sensor.custom_load"},selector:{entity:{domain:"sensor"}}},
    {name:"ct_grid_power",description:{suggested_value:""},selector:{entity:{domain:"sensor"}}},
    {name:"pv_today",description:{suggested_value:""},selector:{entity:{domain:"sensor"}}}]});
function nativeSources(panel,{preview,finish,profile="deye"}={}){
  const apiCalls=[],effects={writes:0};
  panel._hass.callApi=async(method,route,data)=>{
    apiCalls.push({method,route,data});
    if(method==="DELETE")return {};
    if(route==="config/config_entries/options/flow")return {type:"menu",flow_id:"source-flow",step_id:"init",menu_options:["solcast","entity_prefix","sources"]};
    if(data.next_step_id==="entity_prefix")return prefixForm({},profile);
    if(data.next_step_id==="sources")return sourceForm();
    if(Object.hasOwn(data,"entity_prefix"))return preview?preview(data):sourceForm();
    // Native HA EntitySelector rejects an empty string; empty optional fields
    // must be absent from the complete form submission.
    assert.ok(Object.values(data).every(value=>value!==""));
    effects.writes++;return finish?finish(data):{type:"create_entry",data:{private_server_result:"must-not-be-kept"}};
  };
  return {apiCalls,effects};
}
function sourceInput(panel,name,value){
  const input=panel.shadowRoot.querySelector('[data-source-field="'+name+'"]');
  assert.ok(input,name);input.value=value;input.events.input();return input;
}

test("source configuration stays in installation settings and opens the native current-prefix field without changes",async()=>{
  const {panel,calls}=fixture(),before=JSON.stringify(panel.payload),{apiCalls,effects}=nativeSources(panel);
  assert.match(panel.shadowRoot.innerHTML.split('<div class="ems-section-content">')[1],/Źródła danych/);
  await panel.shadowRoot.getElementById("sources-profile").events.click();
  assert.equal(sourceInput(panel,"entity_prefix","existing_site_").value,"existing_site_");
  assert.match(panel.sourcesHtml(),/Prefiks encji Deye/);
  assert.match(panel.sourcesHtml(),/Pokaż przypisania dla prefiksu/);
  assert.equal(JSON.stringify(panel.payload),before);assert.equal(effects.writes,0);assert.equal(calls.length,0);
  assert.deepEqual(JSON.parse(JSON.stringify(apiCalls)),[
    {method:"POST",route:"config/config_entries/options/flow",data:{handler:"test-entry"}},
    {method:"POST",route:"config/config_entries/options/flow/source-flow",data:{next_step_id:"entity_prefix"}}]);
});

test("Change mappings opens all fields directly and preserves rejected values",async()=>{
  const {panel}=fixture(),{apiCalls,effects}=nativeSources(panel,{finish:()=>({...sourceForm(),errors:{soc:"source_entity_missing"}})});
  await panel.shadowRoot.getElementById("sources-open").events.click();
  assert.equal(apiCalls.at(-1).data.next_step_id,"sources");
  assert.equal(panel.sourceDraft.entity_prefix,undefined);
  assert.match(panel.sourcesHtml(),/Zapisz przypisania/);
  sourceInput(panel,"soc","sensor.absent");
  await panel.submitSources();
  assert.equal(effects.writes,1);
  assert.equal(panel.sourceDraft.soc,"sensor.absent");
  assert.match(panel.sourcesHtml(),/SoC baterii — sensor.absent — Encja nie istnieje w HA/);
});

test("native battery profile defaults to Deye and YamBMS or manual selection only requests a preview",async()=>{
  for(const profile of ["deye","yambms","manual"]){
    const {panel,calls}=fixture(),{apiCalls,effects}=nativeSources(panel),before=JSON.stringify(panel.payload);
    await panel.openSources();const select=panel.shadowRoot.querySelector('[data-source-field="battery_source_profile"]');
    assert.equal(select.attrs.tag,"select");assert.equal(select.value,"deye");assert.equal(panel.sourceDraft.battery_source_profile,"deye");
    assert.match(panel.sourcesHtml(),/YamBMS jest opcjonalny/);assert.match(panel.sourcesHtml(),/Deye — dane baterii z falownika/);
    sourceInput(panel,"battery_source_profile",profile);await panel.submitSources();
    assert.deepEqual(JSON.parse(JSON.stringify(apiCalls.at(-1).data)),{entity_prefix:"existing_site_",battery_source_profile:profile});
    assert.equal(effects.writes,0);assert.equal(calls.length,0);assert.equal(JSON.stringify(panel.payload),before);
    assert.equal(panel.sourceDraft.load_power,"sensor.custom_load");assert.equal(panel.sourceDraft.ct_grid_power,"");
    await panel.cancelSources();assert.equal(effects.writes,0);assert.equal(JSON.stringify(panel.payload),before);
  }
});

test("an existing native manual battery profile is preserved and profile drafts survive focused polling",async()=>{
  const {panel}=fixture(),{apiCalls}=nativeSources(panel,{profile:"manual"});
  await panel.openSources();assert.equal(panel.sourceDraft.battery_source_profile,"manual");
  const select=sourceInput(panel,"battery_source_profile","yambms");panel.shadowRoot.activeElement=select;
  const html=panel.shadowRoot.innerHTML;await panel.refresh();assert.equal(panel.shadowRoot.innerHTML,html);assert.equal(panel.sourceDraft.battery_source_profile,"yambms");
  panel.shadowRoot.activeElement=null;panel.render();assert.equal(panel.shadowRoot.querySelector('[data-source-field="battery_source_profile"]').value,"yambms");
  const count=apiCalls.length;sourceInput(panel,"battery_source_profile","unexpected");await panel.submitSources();
  assert.equal(apiCalls.length,count);assert.match(panel.sourcesHtml(),/Wybierz źródło danych baterii z listy/);
});

test("group edit reviews a wizard override locally, allows correction and requires fresh confirmation",async()=>{
  const {panel}=fixture(),writes=[];
  panel.payload.sources={voltage:"sensor.bank_voltage",work_mode:"select.mode"};
  panel.payload.options.wizard_sources=["voltage"];
  panel._hass.callApi=async(method,route,data)=>{
    if(method==="DELETE")return {};
    const base={flow_id:"demo",type:"form"};
    if(data.handler)return {...base,type:"menu",step_id:"init",menu_options:["source_group"]};
    if(data.next_step_id==="source_group")return {...base,step_id:"source_group"};
    if(data.group==="battery")return {...base,step_id:"sources",data_schema:[
      {name:"voltage",description:{suggested_value:"sensor.bank_voltage"},selector:{entity:{domain:"sensor"}}}]};
    writes.push({...data});return {type:"create_entry"};
  };
  panel.render();
  await panel.shadowRoot.querySelectorAll("[data-edit-sources]")[0].events.click();
  assert.match(panel.sourcesHtml(),/Edycja przypisań · Bateria/);
  assert.equal(panel.sourceDraft.voltage,"sensor.bank_voltage");
  assert.equal(panel.sourceDraft.work_mode,undefined);
  await panel.submitSources();assert.match(panel.sourceError,/Nie zmieniono/);
  sourceInput(panel,"voltage","number.wrong");await panel.submitSources();
  assert.match(panel.sourceError,/sensor\./);
  sourceInput(panel,"voltage","sensor.new");await panel.submitSources();await panel.refresh();
  assert.match(panel.sourcesHtml(),/sensor.bank_voltage[\s\S]*sensor.new[\s\S]*Potwierdź i zapisz/);
  panel.shadowRoot.getElementById("sources-back").events.click();
  assert.equal(panel.sourceDraft.voltage,"sensor.new");
  sourceInput(panel,"voltage","sensor.corrected");await panel.submitSources();
  assert.equal(writes.length,0);
  panel.payload.mode="active";await panel.submitSources();assert.equal(writes.length,0);
  panel.payload.mode="shadow";await panel.submitSources();
  assert.deepEqual(writes,[{voltage:"sensor.corrected"}]);
  assert.equal(panel.sourceOpen,false);assert.equal(panel.sourceReview,null);
});

test("group edit never submits a full wizard form from an incompatible backend",async()=>{
  const {panel}=fixture(),{effects}=nativeSources(panel);
  await panel.openSources("battery");assert.ok(panel.sourceError);
  assert.equal(panel.sourceFlow,null);assert.equal(effects.writes,0);
  await panel.cancelSources();assert.equal(panel.sourceEditGroup,null);
});

function externalSourceForm(){
  const form=sourceForm();
  for(const name of ["voltage","bms_charge_current","bms_blocking_charge"]){
    form.data_schema.push({name,selector:{entity:{domain:"sensor"}}});
  }
  return form;
}

test("other sources keep their native open state, draft and caret through polls in both battery profiles",async()=>{
  for(const profile of ["yambms","manual"]){
    const {panel,calls,advance}=fixture(),{effects}=nativeSources(panel,{profile,preview:externalSourceForm});
    const details=()=>panel.shadowRoot.nodes.find(node=>node.attrs.class==="other-sources");
    await panel.openSources();await panel.submitSources();
    assert.equal(details().open,false);
    // The browser changes .open synchronously, but may deliver toggle after the next render.
    const original=details();original.open=true;
    advance(10000);await panel.refresh();
    assert.notEqual(details(),original);assert.equal(details().open,true);
    const input=sourceInput(panel,"load_power","sensor.my_load");
    input.selectionStart=6;panel.shadowRoot.activeElement=input;
    advance(10000);await panel.refresh();
    assert.equal(panel.shadowRoot.querySelector('[data-source-field="load_power"]'),input);
    assert.equal(input.selectionStart,6);
    panel.shadowRoot.activeElement=null;
    await panel.refresh();
    assert.equal(details().open,true);
    assert.equal(panel.shadowRoot.querySelector('[data-source-field="load_power"]').value,"sensor.my_load");
    details().open=false;await panel.refresh();assert.equal(details().open,false);
    assert.ok(calls.filter(call=>call.type==="deye_ems/status").length>=4);
    details().open=true;await panel.cancelSources();await panel.openSources();await panel.submitSources();
    assert.equal(details().open,false);assert.equal(effects.writes,0);
  }
});

test("a new mapping error reveals other sources once and allows a deliberate collapse",async()=>{
  const {panel}=fixture();nativeSources(panel,{profile:"manual",preview:externalSourceForm});
  await panel.openSources();await panel.submitSources();
  const details=()=>panel.shadowRoot.nodes.find(node=>node.attrs.class==="other-sources");
  sourceInput(panel,"load_power","bad id");await panel.submitSources();
  assert.ok(panel.sourceError);assert.equal(details().open,true);
  details().open=false;await panel.refresh();assert.equal(details().open,false);
});

test("manual battery fields keep HA suggestions and report the rejected selector without leaking the response",async()=>{
  const {panel}=fixture();
  const preview=()=>({...sourceForm(),data_schema:["soc","voltage","bms_charge_current","bms_blocking_charge"].map((name,i)=>({
    name,default:null,description:{suggested_value:"sensor.bank_"+i},selector:{entity:{filter:[{domain:["sensor"]}]}}
  }))});
  let reject=true;
  const {apiCalls,effects}=nativeSources(panel,{profile:"manual",preview,finish:()=>{
    if(reject)throw {status_code:400,body:{errors:{voltage:["secret HA text"]}}};
    return {type:"create_entry"};
  }});
  await panel.openSources();await panel.submitSources();
  assert.equal(panel.sourceDraft.voltage,"sensor.bank_1");
  const input=panel.shadowRoot.querySelector('[data-source-field="voltage"]');
  input.value="binary_sensor.wrong";input.events.change();
  await panel.submitSources();assert.equal(effects.writes,0);
  assert.match(panel.sourceError,/Napięcie baterii.*sensor\./);
  sourceInput(panel,"voltage","  sensor.new_voltage  ");await panel.submitSources();
  assert.equal(effects.writes,1);assert.equal(apiCalls.at(-1).data.voltage,"sensor.new_voltage");
  assert.match(panel.sourceError,/HA odrzucił.*Napięcie baterii/);
  assert.doesNotMatch(panel.sourcesHtml(),/secret HA text|Sprawdź połączenie/);
  assert.equal(panel.sourceDraft.voltage.trim(),"sensor.new_voltage");
  reject=false;await panel.submitSources();assert.equal(panel.sourceOpen,false);
  assert.equal(apiCalls.at(-1).data.bms_blocking_charge,"sensor.bank_3");
});

test("rejected and unconfirmed source saves keep the draft and never retry silently",async()=>{
  for(const [status,label] of [[400,/odrzucił formularz/],[403,/uprawnień/],[404,/wygasła/],[500,/nie potwierdził zapisu/]]){
    const {panel}=fixture(),{effects}=nativeSources(panel,{finish:()=>{throw {status,body:{message:"private body"}};}});
    await panel.openSources();await panel.submitSources();
    sourceInput(panel,"soc","sensor.soc_2");await panel.submitSources();
    assert.equal(panel.sourceDraft.soc,"sensor.soc_2");assert.equal(effects.writes,1);
    assert.match(panel.sourceError,label);assert.doesNotMatch(panel.sourcesHtml(),/private body/);
  }
});

test("new prefix is only a native preview until explicit source save and preserves custom and disabled suggestions",async()=>{
  const {panel,calls}=fixture(),{apiCalls,effects}=nativeSources(panel),before=JSON.stringify(panel.payload);
  await panel.openSources();sourceInput(panel,"entity_prefix","new_site_");await panel.submitSources();
  assert.deepEqual(JSON.parse(JSON.stringify(apiCalls.at(-1).data)),{entity_prefix:"new_site_",battery_source_profile:"deye"});assert.equal(effects.writes,0);
  assert.equal(JSON.stringify(panel.payload),before);assert.equal(calls.length,0);
  assert.equal(panel.sourceDraft.soc,"sensor.server_generated_soc");assert.equal(panel.sourceDraft.load_power,"sensor.custom_load");
  assert.equal(panel.sourceDraft.ct_grid_power,"");assert.equal(panel.sourceDraft.pv_today,"");
  assert.match(panel.sourcesHtml(),/Prefiks: new_site_/);assert.match(panel.sourcesHtml(),/Zapisz profil i przypisania/);
  assert.match(panel.sourcesHtml(),/Puste pole wyłącza dane źródło/);
  sourceInput(panel,"soc","sensor.reviewed_soc");await panel.shadowRoot.getElementById("sources-form").events.submit({preventDefault(){}});
  assert.equal(effects.writes,1);assert.deepEqual(JSON.parse(JSON.stringify(apiCalls.at(-1).data)),{soc:"sensor.reviewed_soc",load_power:"sensor.custom_load"});
  assert.equal(panel.sourceFlow.type,"create_entry");assert.equal(panel.sourceOpen,false);assert.match(panel.savedWizardNotice,/Silnik sprawdza warunki automatycznego włączenia/);
  assert.equal(panel.payload.mode,"shadow");assert.doesNotMatch(JSON.stringify(panel.sourceFlow)+panel.sourcesHtml(),/must-not-be-kept|private_server_result/);
  assert.equal(calls.some(call=>call.command==="mode"),false);
});

test("cancelling prefix or source preview only deletes the native draft and retains all settings",async()=>{
  for(const preview of [false,true]){
    const {panel,calls}=fixture(),before=JSON.stringify(panel.payload),{apiCalls,effects}=nativeSources(panel);
    await panel.openSources();sourceInput(panel,"entity_prefix","unsaved_");if(preview)await panel.submitSources();
    await panel.shadowRoot.getElementById("sources-cancel").events.click();
    assert.equal(effects.writes,0);assert.equal(calls.length,0);assert.equal(JSON.stringify(panel.payload),before);
    assert.deepEqual(apiCalls.at(-1),{method:"DELETE",route:"config/config_entries/options/flow/source-flow",data:undefined});
    assert.equal(panel.sourceOpen,false);assert.equal(panel.sourceFlow,null);assert.deepEqual(JSON.parse(JSON.stringify(panel.sourceDraft)),{});
  }
});

test("clearing every optional source sends an empty native form only after explicit save in observation",async()=>{
  const {panel,calls}=fixture(),{apiCalls,effects}=nativeSources(panel);
  await panel.openSources();await panel.submitSources();assert.equal(effects.writes,0);
  for(const field of panel.sourceFlow.fields)sourceInput(panel,field.name,"");
  panel.render();assert.match(panel.sourcesHtml(),/Puste pole wyłącza dane źródło/);assert.match(panel.sourcesHtml(),/Zapisz profil i przypisania/);
  assert.equal(effects.writes,0);assert.equal(panel.payload.mode,"shadow");
  await panel.shadowRoot.getElementById("sources-form").events.submit({preventDefault(){}});
  assert.equal(effects.writes,1);assert.deepEqual(JSON.parse(JSON.stringify(apiCalls.at(-1).data)),{});
  assert.equal(calls.some(call=>call.command==="mode"),false);
});

test("prefix errors retain the entered draft and polling preserves source input and focus",async()=>{
  const {panel}=fixture();nativeSources(panel,{preview:()=>prefixForm({base:"invalid_entity_prefix",unsafe:"private-provider-error"})});
  await panel.openSources();const input=sourceInput(panel,"entity_prefix","invalid.prefix");panel.shadowRoot.activeElement=input;
  const html=panel.shadowRoot.innerHTML;await panel.refresh();assert.equal(panel.shadowRoot.innerHTML,html);
  panel.shadowRoot.activeElement=null;await panel.submitSources();
  assert.equal(panel.sourceDraft.entity_prefix,"invalid.prefix");assert.match(panel.sourcesHtml(),/Wpisz prefiks bez domeny/);
  assert.doesNotMatch(panel.sourcesHtml(),/private-provider-error/);
});

test("source changes pause automatically and active mode still blocks submission",async()=>{
  const {panel,calls}=fixture(),{apiCalls,effects}=nativeSources(panel);panel.payload.mode="active";
  panel._hass.callWS=async m=>{calls.push(m);return {...panel.payload,mode:"shadow"};};
  await panel.openSources();assert.equal(calls[0].command,"edit_begin");assert.equal(panel.sourceFlow.step_id,"entity_prefix");
  const count=apiCalls.length;panel.payload.mode="active";await panel.submitSources();
  assert.equal(apiCalls.length,count);assert.equal(effects.writes,0);assert.doesNotMatch(panel.sourcesHtml(),/Przejdź do obserwacji/);
  await panel.cancelSources();assert.equal(calls.at(-1).command,"edit_end");
});

test("a dispatched source save cannot be cancelled while a late cancelled opening cannot reopen the editor",async()=>{
  const {panel}=fixture();let finish;
  nativeSources(panel,{finish:()=>new Promise(resolve=>{finish=resolve;})});
  await panel.openSources();await panel.submitSources();const saving=panel.submitSources();
  assert.equal(panel.sourceCommitting,true);assert.equal(panel.shadowRoot.getElementById("sources-cancel").disabled,true);
  await panel.cancelSources();assert.equal(panel.sourceOpen,true);
  finish({type:"create_entry"});await saving;assert.equal(panel.sourceFlow.type,"create_entry");
  await panel.cancelSources();
  const apiCalls=[];let opened;
  panel._hass.callApi=(method,route,data)=>{apiCalls.push({method,route,data});return method==="POST"?new Promise(resolve=>{opened=resolve;}):Promise.resolve({});};
  const opening=panel.openSources();await flush();await panel.cancelSources();
  opened({type:"menu",flow_id:"late-source-flow",step_id:"init",menu_options:["entity_prefix"]});await opening;await flush();
  assert.equal(panel.sourceOpen,false);assert.equal(panel.sourceFlow,null);
  assert.equal(apiCalls.filter(call=>call.method==="POST").length,1);
  assert.equal(apiCalls.at(-1).method,"DELETE");assert.match(apiCalls.at(-1).route,/late-source-flow$/);
});

const nativeMenu=(id="native-flow",step="solcast")=>({type:"menu",flow_id:id,step_id:step,
  menu_options:step==="init"?["parameters","solcast","sources"]:["solcast_manual","solcast_import","solcast_disable"]});
function manualForm(id="native-flow",imported=false,errors={}){
  const schema=[
    {name:"api_key",required:false,default:"saved-key-must-never-appear",description:{suggested_value:"saved-key-suggestion"},selector:{text:{type:"password"}}},
    {name:"resource_ids",default:"roof-one",selector:{text:{}}},
    {name:"poll_interval_minutes",required:true,default:360,selector:{number:{min:15,max:1440,step:1,mode:"box"}}},
    {name:"max_requests_per_day",required:true,default:10,selector:{number:{min:1,max:1000,step:1}}},
    {name:"initial_requests_used",required:true,default:10,selector:{number:{min:0,max:1000,step:1}}},
    {name:"dampening_factor",required:true,default:1,selector:{number:{min:0,max:2,step:0.01}}},
    {name:"hourly_factors",default:"1 ".repeat(23)+"1",selector:{text:{}}}
  ];
  if(imported)schema.push({name:"accept_manual_calibration",required:true,default:false,selector:{boolean:{}}});
  return {type:"form",flow_id:id,step_id:"solcast_manual",data_schema:schema,errors,
    description_placeholders:{import_note:imported?"Skopiowano stan współczynników, bez dalszego samouczenia.":"Puste pole zachowuje zapisany klucz."}};
}
function nativeSolcast(panel,{id="native-flow",manual,finish}={}){
  const apiCalls=[],effects={writes:0};
  panel._hass.callApi=async(method,route,data)=>{
    apiCalls.push({method,route,data});
    if(method==="DELETE")return {message:"Flow aborted"};
    if(route==="config/config_entries/options/flow")return nativeMenu(id,"init");
    if(data.next_step_id==="solcast")return nativeMenu(id);
    if(data.next_step_id==="solcast_manual")return manualForm(id);
    if(data.next_step_id==="solcast_import")return {type:"form",flow_id:id,step_id:"solcast_import",errors:{},
      data_schema:[{name:"source_entry",required:true,selector:{select:{options:[{value:"source-one",label:"Solcast z HA"}]}}}]};
    if(data.source_entry)return manualForm(id,true);
    if(data.next_step_id==="solcast_disable"||!data.next_step_id){
      if(manual&&!data.next_step_id)return manual(data);
      effects.writes++;
      return finish?finish(data):{type:"create_entry",flow_id:id,data:{solcast:{api_key:"private-server-result"}}};
    }
    throw Error("Unexpected synthetic API request");
  };
  return {apiCalls,effects};
}
function solcastInput(panel,name,value){
  const input=panel.shadowRoot.querySelector('[data-solcast-field="'+name+'"]');
  assert.ok(input,name);
  if(typeof value==="boolean")input.checked=value;else input.value=value;
  input.events.input();
  return input;
}
async function openManual(panel){
  await panel.openSolcast();
  await panel.advanceSolcast({next_step_id:"solcast_manual"});
}

test("Solcast opens the native options menu without changing source or mode",async()=>{
  const {panel,calls}=fixture(),before=JSON.stringify(panel.payload),{apiCalls,effects}=nativeSolcast(panel);
  await panel.openSolcast();
  assert.deepEqual(JSON.parse(JSON.stringify(apiCalls)),[
    {method:"POST",route:"config/config_entries/options/flow",data:{handler:"test-entry"}},
    {method:"POST",route:"config/config_entries/options/flow/native-flow",data:{next_step_id:"solcast"}}
  ]);
  assert.equal(effects.writes,0);assert.equal(calls.length,0);assert.equal(JSON.stringify(panel.payload),before);
  assert.equal(panel.solcastFlow.step_id,"solcast");
  assert.match(panel.solcastHtml(),/Importuj ustawienia z HA/);
  assert.doesNotMatch(panel.solcastHtml(),/href=/);
});

test("Solcast renders native text and number fields without password defaults or suggestions",async()=>{
  const {panel}=fixture();nativeSolcast(panel);await openManual(panel);
  const key=panel.shadowRoot.querySelector('[data-solcast-field="api_key"]');
  assert.equal(key.attrs.type,"password");assert.equal(key.attrs.value,undefined);assert.equal(key.value,"");
  assert.equal(panel.solcastSecret,"");
  assert.doesNotMatch(panel.shadowRoot.innerHTML,/saved-key-must-never-appear|saved-key-suggestion/);
  assert.doesNotMatch(JSON.stringify(panel.solcastFlow),/saved-key-must-never-appear|saved-key-suggestion/);
  assert.equal(panel.shadowRoot.querySelector('[data-solcast-field="poll_interval_minutes"]').value,"360");
  assert.match(panel.solcastHtml(),/Zapisz i włącz pobieranie API/);
});

test("Solcast posts every visible native field using its actual type and clears ephemeral secrets after save",async()=>{
  const {panel,context}=fixture(),{apiCalls,effects}=nativeSolcast(panel);
  const stored=[];
  context.window.localStorage=context.window.sessionStorage={getItem:()=>null,setItem:(...args)=>stored.push(args)};
  await openManual(panel);
  solcastInput(panel,"api_key","synthetic-user-key");
  solcastInput(panel,"poll_interval_minutes","420");
  solcastInput(panel,"initial_requests_used","7");
  assert.doesNotMatch(panel.shadowRoot.innerHTML,/synthetic-user-key/);
  assert.equal(panel.drafts.api_key,undefined);assert.equal(panel.payload.api_key,undefined);
  await panel.submitSolcast();await flush();
  const sent=apiCalls.at(-1).data;
  assert.deepEqual(JSON.parse(JSON.stringify(sent)),{api_key:"synthetic-user-key",resource_ids:"roof-one",
    poll_interval_minutes:420,max_requests_per_day:10,initial_requests_used:7,dampening_factor:1,hourly_factors:"1 ".repeat(23)+"1"});
  assert.equal(effects.writes,1);assert.equal(panel.solcastSecret,"");assert.equal(panel.solcastFlow.type,"create_entry");
  assert.doesNotMatch(JSON.stringify(panel.solcastFlow)+JSON.stringify(panel.payload)+panel.shadowRoot.innerHTML,/synthetic-user-key|private-server-result/);
  assert.deepEqual(stored,[]);
  assert.doesNotMatch(source,/console\.(?:log|error|debug)/);
});

test("a blank Solcast password preserves the saved key by omitting only that field",async()=>{
  const {panel}=fixture(),{apiCalls}=nativeSolcast(panel);await openManual(panel);await panel.submitSolcast();
  const sent=apiCalls.at(-1).data;
  assert.equal(Object.hasOwn(sent,"api_key"),false);
  assert.deepEqual(Object.keys(sent).sort(),["resource_ids","poll_interval_minutes","max_requests_per_day",
    "initial_requests_used","dampening_factor","hourly_factors"].sort());
  assert.equal(sent.initial_requests_used,10);
});

test("Solcast validation errors retain nonsecret drafts and the transient key without echoing native error text",async()=>{
  const {panel}=fixture(),{apiCalls}=nativeSolcast(panel,{manual:()=>manualForm("native-flow",false,
    {base:"invalid_solcast",other:"<script>private-error-key</script>"})});
  await openManual(panel);solcastInput(panel,"api_key","synthetic-key-retained");solcastInput(panel,"resource_ids","roof-edited");
  await panel.submitSolcast();
  assert.equal(panel.solcastSecret,"synthetic-key-retained");assert.equal(panel.solcastDraft.resource_ids,"roof-edited");
  assert.equal(panel.solcastCommitting,false);assert.equal(panel.solcastFlow.type,"form");
  assert.match(panel.solcastHtml(),/Sprawdź klucz/);
  assert.doesNotMatch(panel.shadowRoot.innerHTML,/synthetic-key-retained|private-error-key|<script>/);
  await panel.cancelSolcast();assert.equal(panel.solcastSecret,"");
  assert.equal(apiCalls.at(-1).method,"DELETE");
});

test("Solcast transport and HTTP schema errors use a fixed safe message and retain editable input",async()=>{
  const {panel}=fixture();nativeSolcast(panel,{manual:()=>{throw {message:"private-provider-key",body:{errors:"private-provider-key"}};}});
  await openManual(panel);solcastInput(panel,"api_key","synthetic-local-key");await panel.submitSolcast();
  assert.match(panel.solcastHtml(),/Nie udało się wykonać kroku/);
  assert.doesNotMatch(panel.shadowRoot.innerHTML,/private-provider-key|synthetic-local-key/);
  assert.equal(panel.solcastSecret,"synthetic-local-key");assert.equal(panel.solcastFlow.type,"form");
});

test("Solcast import reuses one flow and displays select and explicit calibration consent",async()=>{
  const {panel}=fixture(),{apiCalls,effects}=nativeSolcast(panel);await panel.openSolcast();
  await panel.advanceSolcast({next_step_id:"solcast_import"});
  const select=solcastInput(panel,"source_entry","source-one");assert.equal(select.attrs.tag,"select");
  await panel.submitSolcast();
  assert.equal(effects.writes,0);assert.equal(panel.solcastFlow.flow_id,"native-flow");
  assert.equal(panel.solcastFlow.step_id,"solcast_manual");
  assert.equal(panel.solcastDraft.accept_manual_calibration,false);
  assert.match(panel.solcastHtml(),/bez dalszego samouczenia/);
  solcastInput(panel,"accept_manual_calibration",true);await panel.submitSolcast();
  assert.equal(apiCalls.at(-1).data.accept_manual_calibration,true);
  assert.equal(apiCalls.filter(call=>call.route==="config/config_entries/options/flow").length,1);
});

test("Solcast disable requires a separate explicit confirmation and cancel never enters that step",async()=>{
  const {panel}=fixture(),{apiCalls,effects}=nativeSolcast(panel);await panel.openSolcast();
  const button=panel.shadowRoot.querySelectorAll("[data-solcast-step]").find(node=>node.dataset.solcastStep==="solcast_disable");
  button.events.click();assert.equal(effects.writes,0);
  assert.match(panel.solcastHtml(),/Tak, wyłącz pobieranie/);
  panel.shadowRoot.getElementById("solcast-disable-back").events.click();assert.equal(effects.writes,0);
  button.events.click();await panel.shadowRoot.getElementById("solcast-disable-confirm").events.click();
  assert.equal(effects.writes,1);assert.equal(apiCalls.at(-1).data.next_step_id,"solcast_disable");
  assert.equal(panel.solcastOpen,false);assert.match(panel.savedWizardNotice,/wyłączenie pobierania Solcast/);
});

test("Solcast final saves cannot be cancelled while an already dispatched commit is pending",async()=>{
  for(const disable of [false,true]){
    const {panel}=fixture();let finish;
    nativeSolcast(panel,{manual:()=>new Promise(resolve=>{finish=resolve;}),finish:()=>new Promise(resolve=>{finish=resolve;})});
    if(disable){await panel.openSolcast();panel.solcastConfirmDisable=true;}else await openManual(panel);
    const pending=disable?panel.advanceSolcast({next_step_id:"solcast_disable"}):panel.submitSolcast();
    assert.equal(panel.solcastCommitting,true);
    assert.equal(panel.shadowRoot.getElementById("solcast-cancel").disabled,true);
    const sequence=panel.solcastSequence;
    await panel.cancelSolcast();assert.equal(panel.solcastOpen,true);assert.equal(panel.solcastSequence,sequence);
    finish({type:"create_entry",flow_id:"native-flow"});await pending;
    assert.equal(panel.solcastCommitting,false);assert.equal(panel.solcastFlow.type,"create_entry");
  }
});

test("Solcast automatically pauses and blocks submission if active unexpectedly",async()=>{
  const {panel,calls}=fixture(),{apiCalls}=nativeSolcast(panel);panel.payload.mode="active";
  panel._hass.callWS=async m=>{calls.push(m);return {...panel.payload,mode:"shadow"};};
  await panel.openSolcast();assert.equal(calls[0].command,"edit_begin");assert.equal(panel.solcastFlow.step_id,"solcast");
  assert.doesNotMatch(panel.solcastHtml(),/Przejdź do obserwacji/);
  await panel.advanceSolcast({next_step_id:"solcast_manual"});
  const before=apiCalls.length;panel.payload.mode="active";await panel.submitSolcast();assert.equal(apiCalls.length,before);
  await panel.cancelSolcast();assert.equal(calls.at(-1).command,"edit_end");
});

test("Solcast cancel and disconnect clear the key and DELETE only the native options flow",async()=>{
  for(const disconnect of [false,true]){
    const {panel}=fixture(),{apiCalls}=nativeSolcast(panel);await openManual(panel);
    solcastInput(panel,"api_key","synthetic-cancel-key");
    if(disconnect){panel.disconnectedCallback();await flush();}else await panel.cancelSolcast();
    assert.equal(panel.solcastOpen,false);assert.equal(panel.solcastSecret,"");assert.equal(panel.solcastFlow,null);
    assert.equal(apiCalls.at(-1).method,"DELETE");
    assert.equal(apiCalls.at(-1).route,"config/config_entries/options/flow/native-flow");
    assert.equal(apiCalls.some(call=>call.method==="POST"&&call.data&&Object.keys(call.data).length===0),false);
  }
});

test("a cancelled late Solcast START is deleted and never advances or reopens the editor",async()=>{
  const {panel}=fixture(),apiCalls=[];let finish;
  panel._hass.callApi=(method,route,data)=>{apiCalls.push({method,route,data});return method==="POST"?new Promise(resolve=>{finish=resolve;}):Promise.resolve({message:"Flow aborted"});};
  const opening=panel.openSolcast();await flush();await panel.cancelSolcast();
  finish(nativeMenu("late-created","init"));await opening;await flush();
  assert.equal(panel.solcastOpen,false);assert.equal(panel.solcastFlow,null);
  assert.equal(apiCalls.filter(call=>call.method==="POST").length,1);
  assert.ok(apiCalls.some(call=>call.method==="DELETE"&&call.route.endsWith("/late-created")));
});

test("a late cancelled import cannot overwrite the current Solcast flow",async()=>{
  const {panel}=fixture();nativeSolcast(panel);await panel.openSolcast();
  const originalApi=panel._hass.callApi;let finish;
  panel._hass.callApi=(method,route,data)=>method==="POST"&&data?.next_step_id==="solcast_import"?
    new Promise(resolve=>{finish=resolve;}):originalApi(method,route,data);
  const importing=panel.advanceSolcast({next_step_id:"solcast_import"});
  await panel.cancelSolcast();nativeSolcast(panel,{id:"new-flow"});await panel.openSolcast();
  finish(manualForm("native-flow",true));await importing;await flush();
  assert.equal(panel.solcastFlow.flow_id,"new-flow");assert.equal(panel.solcastFlow.step_id,"solcast");
  assert.equal(panel.solcastSecret,"");
});

test("cancelling during previous-flow DELETE cannot resurrect a new Solcast START",async()=>{
  const {panel}=fixture();nativeSolcast(panel);await panel.openSolcast();
  let finish;const calls=[];
  panel._hass.callApi=(method,route,data)=>{calls.push({method,route,data});return new Promise(resolve=>{finish=resolve;});};
  const reopening=panel.openSolcast();await flush();await panel.cancelSolcast();
  finish({message:"Flow aborted"});await reopening;
  assert.equal(panel.solcastOpen,false);assert.equal(calls.filter(call=>call.method==="POST").length,0);
});

test("Solcast abort reasons and unsupported selectors cannot expose raw messages or submit empty defaults",async()=>{
  const {panel}=fixture();nativeSolcast(panel);await panel.openSolcast();
  panel.applySolcastResult({type:"abort",reason:"private-token-in-reason"},panel.solcastSequence);panel.render();
  assert.doesNotMatch(panel.solcastHtml(),/private-token-in-reason/);
  assert.doesNotMatch(JSON.stringify(panel.solcastFlow),/private-token-in-reason/);
  panel.applySolcastResult({type:"form",flow_id:"native-flow",step_id:"solcast_manual",
    data_schema:[{name:"api_key",selector:{object:{default:"secret"}}}]},panel.solcastSequence);panel.render();
  assert.equal(panel.solcastFlow.type,"abort");assert.equal(panel.shadowRoot.getElementById("solcast-form"),undefined);
  assert.doesNotMatch(panel.solcastHtml(),/secret/);
});

test("Solcast drafts and password input survive polling without inserting the password into HTML",async()=>{
  const {panel}=fixture();nativeSolcast(panel);await openManual(panel);
  const input=solcastInput(panel,"api_key","synthetic-focus-key");solcastInput(panel,"resource_ids","roof-draft");
  panel.shadowRoot.activeElement=input;const html=panel.shadowRoot.innerHTML;
  await panel.refresh();assert.equal(panel.shadowRoot.innerHTML,html);assert.equal(panel.solcastSecret,"synthetic-focus-key");
  assert.doesNotMatch(html,/synthetic-focus-key/);
  panel._hass.callWS=async()=>({...panel.payload,mode:"active"});await panel.refresh();
  assert.doesNotMatch(panel.solcastHtml(),/Przejdź do obserwacji/);assert.equal(panel.solcastDraft.resource_ids,"roof-draft");
});

test("Solcast save closes the wizard and observes server activation without issuing active commands",async()=>{
  const {panel,calls}=fixture();panel.payload.data.plan.generated_at=new Date(NOW-1000).toISOString();
  nativeSolcast(panel);await openManual(panel);await panel.submitSolcast();await flush();
  assert.equal(panel.solcastOpen,false);assert.equal(panel.solcastSecret,"");assert.equal(panel.shadowRoot.getElementById("solcast-resume"),undefined);
  assert.doesNotMatch(panel.shadowRoot.innerHTML,/Zamknij kreator/);assert.ok(calls.every(call=>call.type==="deye_ems/status"));
  panel.payload.post_save_activation={status:"checking",reason:"waiting_for_plan",issues:[]};panel.render();
  assert.match(panel.postSaveHtml(),/Oczekiwanie na zakończenie obliczania planu/);assert.match(panel.shadowRoot.innerHTML,/Zatrzymaj i obserwuj/);
  const updated={...panel.payload,mode:"active",post_save_activation:{status:"active",reason:"activation_completed",issues:[]}};
  panel._hass.callWS=async message=>{calls.push(message);return updated;};await panel.refresh();
  assert.equal(panel.payload.mode,"active");assert.match(panel.postSaveHtml(),/Po sprawdzeniu warunków włączono sterowanie/);
  assert.ok(calls.every(call=>call.type==="deye_ems/status"));
});

test("the standalone panel uses the selected dashboard view background with the default HA theme",async()=>{
  const {panel,calls}=fixture();
  const hass=panel._hass;
  hass.userData={default_panel:"lovelace/basia"};
  hass.panels={lovelace:{component_name:"lovelace",url_path:"lovelace"}};
  hass.themes.themes["test-theme"]={
    "lovelace-background":"var(--wallpaper)",
    modes:{light:{wallpaper:"#f2ede7"},dark:{wallpaper:"center / cover no-repeat fixed url('/local/dark.jpg')"}},
  };
  hass.callWS=async message=>{
    calls.push(message);
    return {views:[{path:"overview"},{path:"basia",theme:"test-theme"}]};
  };
  panel.syncDashboardBackground();
  await new Promise(setImmediate);
  assert.deepEqual({...calls[0]},{type:"lovelace/config",url_path:"lovelace",force:false});
  assert.equal(panel.style.getPropertyValue("--ems-dashboard-theme-wallpaper"),"#f2ede7");
  hass.themes.darkMode=true;
  panel.syncDashboardBackground();
  assert.match(panel.style.getPropertyValue("--ems-dashboard-theme-wallpaper"),/dark\.jpg/);
  assert.equal(calls.length,1);
  hass.themes.theme="custom-global";
  panel.syncDashboardBackground();
  assert.equal(panel.style.getPropertyValue("--ems-dashboard-background"),"");
  assert.equal(panel.style.getPropertyValue("--ems-dashboard-theme-wallpaper"),"");
  assert.equal(panel.style.getPropertyValue("--wallpaper"),"");
});

test("the embedded card lets Home Assistant draw the dashboard background",()=>{
  const {panel,calls}=fixture([],NOW,true);
  panel._hass.panels={lovelace:{component_name:"lovelace",url_path:"lovelace"}};
  panel.syncDashboardBackground();
  assert.equal(calls.length,0);
  assert.match(panel.shadowRoot.innerHTML,/:host\(\[dashboard-embedded\]\)\{min-height:0;background:transparent\}/);
});

test("the panel uses a fixed technical layout and inherits the HA theme with legacy settings present",()=>{
  const {panel,calls}=fixture();
  panel.payload.appearance={theme:"old-theme",panel_style:"classic"};
  panel.render();
  assert.match(panel.shadowRoot.innerHTML,/--console-line/);
  assert.match(source,/background-color:var\(--app-header-background-color/);
  assert.doesNotMatch(panel.shadowRoot.innerHTML,/id="(?:panel-theme|panel-style|appearance-save)"/);
  assert.equal(panel.style.values.size,0);
  assert.equal(calls.length,0);
  assert.doesNotMatch(source,/frontend\/set_theme|document\.documentElement|document\.body/);
});
test("the bundled stylesheet loads automatically with optional user overrides applied last",async()=>{
  const {panel,context}=fixture();
  const requests=[];
  context.AbortSignal=AbortSignal;
  context.CSSStyleSheet=class {replaceSync(css){this.css=css;}};
  context.fetch=async (path,options)=>{
    requests.push([path,options.cache,options.mode]);
    return {ok:true,headers:new Map([["content-type","text/css; charset=utf-8"]]),
      text:async()=>path.startsWith("/local/")?":host { --ems-section-text: #9ad1ae; }":":host { --ems-section-text: #96dfa9; }"};
  };
  panel.shadowRoot.adoptedStyleSheets=[];
  const embedded=new panel.constructor();
  embedded.shadowRoot.adoptedStyleSheets=[];
  await Promise.all([panel.applyPanelAppearance(),embedded.applyPanelAppearance()]);
  assert.deepEqual(requests,[["/deye_ems_static/appearance.css","no-store","same-origin"],["/local/deye-ems/appearance.css","no-store","same-origin"]]);
  assert.equal(panel.shadowRoot.adoptedStyleSheets[0].css,":host { --ems-section-text: #96dfa9; }");
  assert.equal(panel.shadowRoot.adoptedStyleSheets[1].css,":host { --ems-section-text: #9ad1ae; }");
  assert.equal(panel.shadowRoot.adoptedStyleSheets[0],embedded.shadowRoot.adoptedStyleSheets[0]);
});
test("missing or unsuitable appearance files leave the built-in panel available",async()=>{
  for(const [ok,type,css] of [[false,"text/plain",""],[true,"text/html","<html>"],
      [true,"text/css"," ".repeat(32769)]]){
    const {panel,context}=fixture();
    context.AbortSignal=AbortSignal;
    context.CSSStyleSheet=class {replaceSync(){throw Error("unexpected parsing");}};
    context.fetch=async()=>({ok,headers:new Map([["content-type",type]]),text:async()=>css});
    panel.shadowRoot.adoptedStyleSheets=[];
    await panel.applyPanelAppearance();
    assert.equal(panel.shadowRoot.adoptedStyleSheets.length,0);
    assert.match(panel.shadowRoot.innerHTML,/Sekcje Deye EMS/);
  }
});
const tariffOperators=[{value:"tauron_dystrybucja",label:"TAURON Dystrybucja"}];
const tariffProfiles=[{value:"tauron_g11_2026",label:"G11"},{value:"tauron_g13_2026",label:"G13"},{value:"tauron_g12w_2026",label:"G12w"},{value:"tauron_g12_2026",label:"G12"}];
const tariffOperatorForm=(errors={})=>({type:"form",flow_id:"tariff-flow",step_id:"tariff_operator",errors,data_schema:[{name:"operator_id",required:true,default:"tauron_dystrybucja",selector:{select:{options:tariffOperators}}}]});
const tariffPlanForm=(errors={})=>({type:"form",flow_id:"tariff-flow",step_id:"tariff_plan",errors,data_schema:[{name:"profile_id",required:true,selector:{select:{options:tariffProfiles}}},{name:"clock_basis",required:true,selector:{select:{options:[{value:"local",label:"Czas lokalny — lato/zima"},{value:"fixed_cet",label:"Stały CET"}]}}}]});
const tariffConfirmForm=(errors={})=>({type:"form",flow_id:"tariff-flow",step_id:"tariff_confirm",errors,description_placeholders:{tariff_preview:"TAURON G13. Czas lokalny. Dzień roboczy 07–13 szczyt; święto: poza szczytem."},data_schema:[{name:"confirm_tariff",required:true,default:false,selector:{boolean:{}}}]});
function nativeTariff(panel,{plan,confirm,finish,catalogError=false}={}){
  const apiCalls=[],wsCalls=[],effects={writes:0};
  panel._hass.callWS=async message=>{wsCalls.push(message);if(message.type==="deye_ems/tariff_catalog"){
    if(catalogError)throw Error("private-catalog-body");
    return {backend_version:"5.2.7",operators:tariffOperators.map(row=>({operator_id:row.value,label:row.label,private_key:"must-not-retain"})),profiles:tariffProfiles.map(row=>({profile_id:row.value,operator_id:"tauron_dystrybucja",label:row.label,tariff:row.label,supported:true,runtime_allowed:true,private_key:"must-not-retain"})),private_body:"must-not-retain"};}
    return panel.payload;};
  panel._hass.callApi=async(method,route,data)=>{apiCalls.push({method,route,data});if(method==="DELETE")return {};
    if(route==="config/config_entries/options/flow")return {type:"menu",flow_id:"tariff-flow",step_id:"init",menu_options:["tariff","inverter","sources"]};
    if(data.next_step_id==="tariff")return plan?plan(data):tariffPlanForm();
    if(Object.hasOwn(data,"profile_id"))return confirm?confirm(data):tariffConfirmForm();
    assert.deepEqual(JSON.parse(JSON.stringify(data)),{confirm_tariff:true});effects.writes++;
    return finish?finish(data):{type:"create_entry",data:{private_body:"must-not-retain"}};};
  return {apiCalls,wsCalls,effects};
}
function tariffInput(panel,name,value){const input=panel.shadowRoot.querySelector('[data-tariff-field="'+name+'"]');assert.ok(input,name);if(input.type==="checkbox")input.checked=value;else input.value=value;input.events.input();return input;}
async function openTariffPlan(panel){await panel.openTariff();}
async function openTariffConfirm(panel){await openTariffPlan(panel);tariffInput(panel,"profile_id","tauron_g13_2026");tariffInput(panel,"clock_basis","local");await panel.submitTariff();}

test("mode action is unique in the sticky responsive header beside the real mode",async()=>{
  const {panel,calls}=fixture();let html=panel.shadowRoot.innerHTML;
  assert.equal((html.match(/id="mode"/g)||[]).length,1);assert.ok(html.indexOf('id="mode"')<html.indexOf('</header>'));assert.ok(html.indexOf('</header>')<html.indexOf('class="grid stats"'));
  assert.match(html,/header\{position:sticky;top:0/);assert.match(html,/@media\(max-width:600px\)\{header\{flex-direction:column/);
  panel._hass.callWS=async message=>{calls.push(message);return {...panel.payload,mode:message.mode};};
  await panel.shadowRoot.getElementById("mode").events.click();assert.equal(calls.at(-1).mode,"active");assert.match(panel.shadowRoot.innerHTML,/Sterowanie aktywne/);
  await panel.shadowRoot.getElementById("mode").events.click();assert.equal(calls.at(-1).mode,"shadow");
});

test("shared header uses the committed tariff beside the single live mode action",()=>{
  for(const embedded of [false,true]){
    const {panel}=fixture([],NOW,embedded);
    panel.payload.options.tariff_calendar={profile_id:"tauron_g11",operator_label:"TAURON Dystrybucja",tariff:"G11"};
    panel.tariffSelection="G12w";
    for(const [id] of panel.panelSections()){
      if(!embedded)assert.equal(panel.selectPanelSection(id),true);panel.render();
      const header=panel.shadowRoot.innerHTML.split('<header class="ems-header"')[1].split('</header>')[0];
      assert.match(header,/class="ems-header-tariff">TAURON Dystrybucja · G11<\/span>/);
      assert.match(header,/class="ems-header-mode">[\s\S]*?Obserwacja/);
      assert.equal((header.match(/id="mode"/g)||[]).length,1);
      assert.doesNotMatch(header,/G12w/);
    }
    panel.payload.options.tariff_calendar={profile_id:"legacy_g13",tariff:"legacy_g13",label:"Dotychczasowy harmonogram EMS G13"};
    assert.match(panel.modeControlsHtml(),/Dotychczasowy harmonogram EMS G13/);
    assert.doesNotMatch(panel.modeControlsHtml(),/legacy_g13/);
    panel.payload.options.tariff_calendar={issue:"invalid_tariff_configuration"};
    assert.match(panel.modeControlsHtml(),/Taryfa niepotwierdzona/);
    panel.payload.options.tariff_calendar={profile_id:"tauron_g12",tariff:"G12 <img src=x>"};
    assert.match(panel.modeControlsHtml(),/G12 &lt;img src=x&gt;/);
  }
});

test("protected-window risk renders P10 and P50, including an explicit shortage",()=>{
  const {panel}=fixture();
  const html=panel.targetRiskHtml({projected_p10_deadline_soc_percent:63,projected_p50_deadline_soc_percent:85,
    projected_p10_protected_import_kwh:2.5,unreachable:true});
  assert.match(html,/Ostrożna prognoza \(P10\).*63%/);
  assert.match(html,/Typowa prognoza \(P50\).*85%/);
  assert.match(html,/Ryzyko niedoboru/);
});
test("a known activation refusal displays the Polish reason in the top history control",async()=>{
  const {panel}=fixture();
  panel._hass.callWS=async()=>{throw {code:"configuration_tou_enabled",message:"private exception"};};
  await panel.command({command:"mode",mode:"active"});
  const html=panel.runtimeMessagesHtml();
  assert.match(html,/Falownik nie potwierdza włączonego harmonogramu Time of Use/);
  assert.doesNotMatch(html,/configuration_tou_enabled|private exception/);
});
test("failed action stays visible through normal polling and is escaped until explicit dismissal",async()=>{
  const {panel}=fixture();panel._hass.callWS=async()=>{throw Error('Brak świeżych pomiarów <img src=x>');};
  assert.equal(await panel.command({command:"mode",mode:"active"}),false);
  panel._hass.callWS=async()=>panel.payload;for(let i=0;i<4;i++)await panel.refresh();
  assert.match(panel.shadowRoot.innerHTML,/EMS odmówił włączenia sterowania/);assert.doesNotMatch(panel.shadowRoot.innerHTML.replaceAll('<img src="/deye_ems_static/gaszu-mark.svg" width="38" height="38" alt="GASZU">',""),/Brak świeżych pomiarów|<img/);
  await panel.shadowRoot.getElementById("action-error-dismiss").events.click();assert.equal(panel.actionError,null);assert.doesNotMatch(panel.shadowRoot.innerHTML,/EMS odmówił włączenia sterowania/);
});
test("only a successful related command clears a persistent action error",async()=>{
  const {panel}=fixture();panel._hass.callWS=async()=>{throw Error("Activation guard rejected");};await panel.command({command:"mode",mode:"active"});
  panel._hass.callWS=async message=>({...panel.payload,mode:message.mode||panel.payload.mode});
  await panel.command({command:"recalculate"});assert.equal(panel.actionError.kind,"mode");
  await panel.command({command:"mode",mode:"active"});assert.equal(panel.actionError,null);
});
test("dismissing an action error never clears current runtime diagnostics or stale-data protection",async()=>{
  const {panel}=fixture();panel.payload.mode="active";panel.payload.data.error="battery_low_soc_unavailable";panel.payload.data.inputs.telemetry_valid=false;
  panel.actionError={kind:"mode",message:"Previous action failed"};panel.render();panel.shadowRoot.getElementById("action-error-dismiss").events.click();
  assert.match(panel.shadowRoot.innerHTML,/Brak poprawnego odczytu Battery low SOC/);assert.match(panel.shadowRoot.innerHTML,/Brak poprawnych, świeżych pomiarów/);
  panel.payload.data.updated_at=new Date(NOW-30001).toISOString();panel.render();assert.match(panel.shadowRoot.innerHTML,/Ostatnio zgłoszony błąd/);assert.match(panel.shadowRoot.innerHTML,/Brak aktualnego odczytu silnika/);
  panel.payload.data.error=null;panel.render();assert.doesNotMatch(panel.shadowRoot.innerHTML,/data-runtime-error/);assert.match(panel.shadowRoot.innerHTML,/Brak aktualnego odczytu silnika/);
});
test("a charging demand guard is shown as an informational status",()=>{
  const {panel}=fixture();
  panel.payload.data.error="last_moment_charge_need_guard";
  panel.payload.data.updated_at=new Date(NOW-30001).toISOString();
  const html=panel.runtimeErrorHtml();
  assert.match(html,/role="status".*EMS ponownie przeliczył potrzebny prąd/);
  assert.doesNotMatch(html,/data-runtime-error|Błąd silnika|Ostatnio zgłoszony błąd/);
});
test("a deferred charging current change is shown as an informational status",()=>{
  const {panel}=fixture();
  panel.payload.data.error="last_moment_dispatch_guard";
  const html=panel.runtimeErrorHtml();
  assert.match(html,/role="status".*EMS wstrzymał ostatnią zmianę limitu/);
  assert.doesNotMatch(html,/data-runtime-error|Błąd silnika|last_moment_dispatch_guard/);
});
test("pole komunikatów pokazuje niebieski stan pusty i polski opis blokady wzrostu",()=>{
  const {panel}=fixture();
  assert.match(panel.shadowRoot.innerHTML,/data-runtime-activity="true"><strong[^>]*>Info<\/strong> Tryb obserwacji/);
  panel.payload.data.error="last_moment_grid_step_guard";
  panel.render();
  assert.match(panel.runtimeErrorHtml(),/Żądana nastawa przekroczyła limit wyliczony tuż przed wysłaniem/);
  assert.doesNotMatch(panel.runtimeErrorHtml(),/Brak komunikatów|last_moment_grid_step_guard|runtime-idle/);
});
test("the banner renders an actionable EMS notice and flags stale snapshots",()=>{
  const {panel}=fixture();
  panel.payload.data.runtime_notice="Doładowanie z sieci wstrzymane — brak zapasu mocy na przyłączu";
  panel.render();
  assert.match(panel.runtimeMessagesHtml(),/data-runtime-status="true".*brak zapasu mocy na przyłączu/);
  panel.payload.data.updated_at=new Date(NOW-30001).toISOString();
  assert.match(panel.runtimeMessagesHtml(),/Oczekiwanie na aktualny stan silnika/);
});

test("a blocked grid-charge start is explained in Polish without claiming a specific cause",()=>{
  const {panel}=fixture();
  panel.payload.data.error="last_moment_gc_guard";
  const html=panel.runtimeErrorHtml();
  assert.match(html,/role="status".*EMS wstrzymał włączenie ładowania z sieci/);
  assert.doesNotMatch(html,/data-runtime-error|Błąd silnika|last_moment_gc_guard/);
});
test("an unrecognized final guard still has a Polish status message",()=>{
  const {panel}=fixture();
  panel.payload.data.error="last_moment_dc_guard";
  const html=panel.runtimeErrorHtml();
  assert.match(html,/role="status".*EMS wstrzymał polecenie po końcowej kontroli/);
  assert.doesNotMatch(html,/last_moment_dc_guard/);
});
test("historia ustawienia używa jego zapisanej encji i zachowuje edytowalne pole",()=>{
  const {panel}=fixture();
  panel.payload.history_entities={capacity_kwh:"number.pojemnosc_magazynu"};
  panel.render();
  assert.match(panel.shadowRoot.innerHTML,/input data-key="capacity_kwh"/);
  assert.match(panel.shadowRoot.innerHTML,/data-history-entity="number.pojemnosc_magazynu"/);
  assert.match(panel.shadowRoot.innerHTML,/\.history-value[^{}]+\{[^{}]*text-decoration:none/);
});
test("pole komunikatów otwiera natywne okno encji o identyfikatorze z rejestru",()=>{
  const {panel}=fixture();
  panel.payload.history_entities={runtime_message:"sensor.przemianowany_komunikat",measurement_soc:"sensor.przemianowany_soc"};
  let sent;
  panel.dispatchEvent=event=>{sent=event;};
  panel.render();
  const [field]=panel.shadowRoot.querySelectorAll("[data-history-entity]");
  assert.match(panel.shadowRoot.innerHTML,/data-history-entity="sensor.przemianowany_komunikat"[^>]*>.*data-message-row="activity".*Tryb obserwacji/);
  field.events.click();
  assert.equal(sent.type,"hass-more-info");
  assert.equal(sent.detail.entityId,"sensor.przemianowany_komunikat");
  assert.equal(sent.composed,true);
  const soc=panel.shadowRoot.querySelectorAll("[data-history-entity]").find(button=>button.dataset.historyEntity==="sensor.przemianowany_soc");
  soc.events.click();
  assert.equal(sent.detail.entityId,"sensor.przemianowany_soc");
  assert.doesNotMatch(panel.shadowRoot.innerHTML,/aria-expanded="true"/);
});
test("tariff render shows operator meter clock and operator zone names without requests",()=>{
  const {panel,calls}=fixture();const html=calendarData(panel,{profile_id:"pge_g12w_2026",operator:"pge_dystrybucja",operator_label:"PGE Dystrybucja",tariff:"G12w",clock_basis:"fixed_cet",current_zone:"low",current_interval:{zone_label:"Pozaszczytowa — święto"}});
  assert.match(html,/PGE Dystrybucja/);assert.match(html,/G12w/);assert.match(html,/Stały czas zimowy CET/);assert.match(html,/Pozaszczytowa — święto/);assert.doesNotMatch(html,/kolejnym etapie/);assert.equal(calls.length,0);
  assert.doesNotMatch(panel.shadowRoot.innerHTML,/Silnik lokalny · G13/);
});
test("tariff wizard offers only four TAURON tariffs in a native draft without changing existing configuration",async()=>{
  const {panel,calls}=fixture(),before=JSON.stringify(panel.payload),{apiCalls,wsCalls,effects}=nativeTariff(panel);
  await panel.shadowRoot.getElementById("tariff-open").events.click();
  assert.equal(panel.tariffFlow.step_id,"tariff_plan");assert.equal(panel.tariffDraft.operator_id,undefined);assert.equal(panel.tariffFlow.fields.find(row=>row.name==="profile_id").options.length,4);assert.equal(effects.writes,0);assert.equal(JSON.stringify(panel.payload),before);assert.equal(calls.length,0);
  assert.deepEqual(JSON.parse(JSON.stringify(wsCalls)),[{type:"deye_ems/tariff_catalog"}]);assert.equal(apiCalls.length,2);assert.equal(apiCalls[1].data.next_step_id,"tariff");
  assert.doesNotMatch(JSON.stringify(panel.tariffCatalog),/must-not-retain|private_/);
  for(const operator of tariffOperators)assert.match(panel.tariffEditorHtml(),new RegExp(operator.label));assert.doesNotMatch(panel.tariffEditorHtml(),/Stoen|PGE|Enea|Energa|data-tariff-field="operator_id"/);
});
test("tariff requires an explicit meter clock then preview and an unchecked confirmation before save",async()=>{
  const {panel}=fixture(),{apiCalls,effects,wsCalls}=nativeTariff(panel);await openTariffPlan(panel);
  assert.equal(panel.tariffDraft.clock_basis,"");tariffInput(panel,"profile_id","tauron_g13_2026");let count=apiCalls.length;await panel.submitTariff();assert.equal(apiCalls.length,count);assert.match(panel.tariffEditorHtml(),/potwierdź zegar/);
  tariffInput(panel,"clock_basis","local");await panel.submitTariff();assert.equal(effects.writes,0);assert.equal(panel.tariffFlow.step_id,"tariff_confirm");assert.equal(panel.tariffDraft.confirm_tariff,false);assert.match(panel.tariffEditorHtml(),/święto/);
  count=apiCalls.length;await panel.submitTariff();assert.equal(apiCalls.length,count);tariffInput(panel,"confirm_tariff",true);await panel.shadowRoot.getElementById("tariff-form").events.submit({preventDefault(){}});await flush();
  assert.equal(effects.writes,1);assert.equal(panel.tariffOpen,false);assert.equal(panel.tariffFlow.type,"create_entry");assert.doesNotMatch(panel.shadowRoot.innerHTML,/Zamknij kreator/);assert.ok(wsCalls.every(call=>call.type!=="deye_ems/command"));assert.doesNotMatch(JSON.stringify(panel.tariffFlow),/must-not-retain/);
});
test("tariff summary separates the current selection from the last HA readback",async()=>{
  const {panel}=fixture();
  calendarData(panel,{operator_label:"TAURON Dystrybucja",tariff:"G12"});
  nativeTariff(panel,{finish:()=>({type:"create_entry"})});
  await openTariffPlan(panel);
  tariffInput(panel,"profile_id","tauron_g13_2026");
  assert.match(panel.tariffSelectionHtml(),/Wybrana taryfa: <b id="tariff-selected">G13/);
  tariffInput(panel,"clock_basis","local");
  await panel.submitTariff();
  assert.match(panel.tariffSelectionHtml(),/Zapisana taryfa: <b>TAURON Dystrybucja · G12/);
  assert.match(panel.tariffSelectionHtml(),/Wybrana taryfa: <b id="tariff-selected">G13/);
  tariffInput(panel,"confirm_tariff",true);
  await panel.submitTariff();
  assert.match(panel.tariffSelectionHtml(),/G12/);
  assert.doesNotMatch(panel.tariffSelectionHtml(),/Wybrana taryfa/);
  calendarData(panel,{operator_label:"TAURON Dystrybucja",tariff:"G13"});
  assert.match(panel.tariffSelectionHtml(),/Zapisana taryfa: <b>TAURON Dystrybucja · G13/);
});
test("tariff cancellation at every stage deletes only the draft and never activates",async()=>{
  for(const stage of ["operator","plan","confirm"]){const {panel}=fixture(),before=JSON.stringify(panel.payload),{apiCalls,effects,wsCalls}=nativeTariff(panel);if(stage==="confirm")await openTariffConfirm(panel);else if(stage==="plan")await openTariffPlan(panel);else await panel.openTariff();
    await panel.shadowRoot.getElementById("tariff-cancel").events.click();assert.equal(panel.tariffOpen,false);assert.equal(panel.tariffFlow,null);assert.equal(effects.writes,0);assert.equal(JSON.stringify(panel.payload),before);assert.equal(apiCalls.at(-1).method,"DELETE");assert.ok(wsCalls.every(call=>call.type==="deye_ems/tariff_catalog"));}
});
test("tariff drafts and focused meter-clock choice survive polling",async()=>{
  const {panel}=fixture();nativeTariff(panel);await openTariffPlan(panel);tariffInput(panel,"profile_id","tauron_g13_2026");const input=tariffInput(panel,"clock_basis","fixed_cet");panel.shadowRoot.activeElement=input;
  const html=panel.shadowRoot.innerHTML;await panel.refresh();assert.equal(panel.shadowRoot.innerHTML,html);panel.shadowRoot.activeElement=null;panel.render();assert.equal(panel.shadowRoot.querySelector('[data-tariff-field="clock_basis"]').value,"fixed_cet");
});
test("tariff preview errors preserve selections without exposing provider bodies and consent is never prechecked",async()=>{
  const {panel}=fixture();nativeTariff(panel,{confirm:()=>tariffPlanForm({base:"private-provider-body"})});await openTariffPlan(panel);tariffInput(panel,"profile_id","tauron_g13_2026");tariffInput(panel,"clock_basis","fixed_cet");await panel.submitTariff();
  assert.equal(panel.tariffDraft.clock_basis,"fixed_cet");assert.match(panel.tariffEditorHtml(),/Ustawienia nie zostały zapisane/);assert.doesNotMatch(panel.tariffEditorHtml(),/private-provider-body/);
  await panel.cancelTariff();nativeTariff(panel,{confirm:()=>{const f=tariffConfirmForm();f.data_schema[0].default=true;return f;}});await openTariffConfirm(panel);assert.equal(panel.tariffDraft.confirm_tariff,false);
});
test("tariff refuses unknown schemas clock values and foreign credentials",async()=>{
  for(const change of [f=>{f.data_schema.push({name:"api_key",required:true,default:"private-secret",selector:{text:{}}});},f=>{f.data_schema[1].selector.select.options=["automatic_guess"];},f=>{f.data_schema[0].selector.select.multiple=true;}]){
    const {panel}=fixture();nativeTariff(panel,{plan:()=>{const f=tariffPlanForm();change(f);return f;}});await panel.openTariff();await panel.submitTariff();assert.match(panel.tariffEditorHtml(),/Nie udało się/);assert.doesNotMatch(panel.tariffEditorHtml()+JSON.stringify(panel.tariffFlow),/private-secret|api_key|automatic_guess/);}
});
test("tariff automatically pauses and cannot save after mode changes externally",async()=>{
  const {panel,calls}=fixture(),{apiCalls,effects}=nativeTariff(panel);panel.payload.mode="active";
  panel._hass.callWS=async m=>{calls.push(m);return {...panel.payload,mode:"shadow"};};
  await panel.openTariff();assert.equal(calls[0].command,"edit_begin");assert.equal(panel.tariffFlow.step_id,"tariff_plan");
  assert.doesNotMatch(panel.tariffEditorHtml(),/Przejdź do obserwacji/);
  panel.payload.mode="active";const count=apiCalls.length;await panel.submitTariff();assert.equal(apiCalls.length,count);assert.equal(effects.writes,0);
  await panel.cancelTariff();assert.equal(calls.at(-1).command,"edit_end");
});
test("tariff commit cannot be cancelled but a late cancelled opening is cleaned up",async()=>{
  const {panel}=fixture();let finish;nativeTariff(panel,{finish:()=>new Promise(resolve=>{finish=resolve;})});await openTariffConfirm(panel);tariffInput(panel,"confirm_tariff",true);const saving=panel.submitTariff();assert.equal(panel.tariffCommitting,true);await panel.cancelTariff();assert.equal(panel.tariffOpen,true);finish({type:"create_entry"});await saving;assert.equal(panel.tariffOpen,false);
  const {panel:late}=fixture(),{apiCalls}=nativeTariff(late);let opened;const original=late._hass.callApi;late._hass.callApi=(method,route,data)=>method==="POST"&&route==="config/config_entries/options/flow"?new Promise(resolve=>{opened=resolve;}):original(method,route,data);
  const opening=late.openTariff();await flush();await late.cancelTariff();opened({type:"menu",flow_id:"late-tariff-flow",step_id:"init",menu_options:["tariff"]});await opening;await flush();assert.equal(late.tariffOpen,false);assert.equal(apiCalls.at(-1).method,"DELETE");assert.match(apiCalls.at(-1).route,/late-tariff-flow$/);
});
test("tariff edits participate in unsaved protection and disconnect cleanup while catalog failure is optional",async()=>{
  const {panel,reloads}=fixture(),{apiCalls}=nativeTariff(panel,{catalogError:true});await panel.openTariff();assert.equal(panel.tariffFlow.step_id,"tariff_plan");assert.equal(panel.hasUnsavedChanges(),true);assert.equal(panel.reloadInterface(),false);assert.equal(reloads(),0);
  panel.disconnectedCallback();await flush();assert.equal(panel.tariffOpen,false);assert.ok(apiCalls.some(call=>call.method==="DELETE"));
});
function slotTarget(changes={}){return {start:"2026-11-10T21:00:00+01:00",end:"2026-11-11T06:00:00+01:00",zone:"low",tier:0,grid_charge_allowed:true,charge_target_soc_percent:76,reserve_soc_percent:45,projected_soc_start_percent:62,projected_soc_end_percent:76,projection_from:new Date(NOW).toISOString(),deadline:"2026-11-11T06:00:00+01:00",quality:"forecast",reason:"weekday",...changes};}
test("actual tariff intervals show computed SoC and projection start without hardcoded morning targets",()=>{
  const {panel}=fixture();calendarData(panel,{profile_id:"pge_g12_2026",operator_label:"PGE Dystrybucja",tariff:"G12"});panel.payload.data.plan.tariff_slot_targets=[slotTarget()];panel.render();
  const html=panel.tariffSlotTargetsHtml();assert.match(html,/21:00.*06:00/);assert.match(html,/aria-label="Cel ładowania: 76%"/);assert.match(html,/>62% → 76%<\/b>/);assert.match(html,/Od 10\.11, 22:00/);assert.match(html,/Strefa niższa/);assert.match(html,/Rezerwa/);
  assert.doesNotMatch(panel.shadowRoot.innerHTML,/Modelowy cel przed 07:00|Modelowy cel przed szczytem/);
});
test("conservative slot targets never masquerade as forecast while protected and past targets stay missing",()=>{
  const {panel}=fixture();panel.payload.data.plan.tariff_slot_targets=[slotTarget({quality:"fallback",projected_soc_start_percent:0,projected_soc_end_percent:0}),slotTarget({tier:2,grid_charge_allowed:false,charge_target_soc_percent:90,quality:"unavailable"}),slotTarget({start:"2026-11-10T07:00:00+01:00",end:"2026-11-10T13:00:00+01:00",quality:"past",charge_target_soc_percent:0,reserve_soc_percent:0})];
  const html=panel.tariffSlotTargetsHtml();assert.match(html,/aria-label="Cel ładowania: 76%"/);assert.match(html,/Cel zachowawczy/);assert.match(html,/Brak wyliczonej prognozy/);assert.match(html,/Przedział miniony/);assert.doesNotMatch(html,/>0<\/td>|>90<\/td>|0 → 0/);
});
test("slot table rejects malformed intervals projections and values and escapes operator labels",()=>{
  const {panel}=fixture();panel.payload.data.plan.tariff_slot_targets=[slotTarget({zone_label:'<img src=x>',charge_target_soc_percent:101,reserve_soc_percent:null,projection_from:"2026-11-10T20:00:00+01:00"}),slotTarget({start:"bad",end:"bad"})];
  let html=panel.tariffSlotTargetsHtml();assert.match(html,/&lt;img/);assert.doesNotMatch(html,/<img|aria-label="[^"]*101%|62% → 76|>bad</);
  panel.payload.data.updated_at=new Date(NOW-30001).toISOString();html=panel.tariffSlotTargetsHtml();assert.match(html,/Brak bieżącej tabeli/);assert.doesNotMatch(html,/76|21:00/);
});
test("generic model targets support multiple tariff deadlines and explicit virtual checkpoints",()=>{
  const {panel}=fixture();panel.payload.data.plan.targets={tariff_3:{soc_percent:72,deadline:"2026-11-11T17:00:00+01:00"},tariff_1:{soc_percent:65,deadline:"2026-11-11T06:00:00+01:00"},tariff_2:{soc_percent:60,deadline:"2026-11-11T12:00:00+01:00",virtual_checkpoint:true}};
  const html=panel.modelTargetsHtml();assert.equal((html.match(/<article class="meter-tile meter-(?:target|info)"/g)||[]).length,3);assert.ok(html.indexOf("06:00")<html.indexOf("12:00"));assert.match(html,/nie jest granicą strefy operatora/);assert.doesNotMatch(html,/przed 07/);
});
test("post-save pending keeps STOP usable and cancellation sends only normal shadow command",async()=>{
  for(const status of ["waiting","checking"]){const {panel,calls}=fixture();panel.payload.post_save_activation={status,reason:"waiting_for_measurements",issues:[{source:"voltage",reason:"stale"}]};panel.render();assert.equal(panel.shadowRoot.getElementById("mode").disabled,false);assert.match(panel.shadowRoot.innerHTML,/Zatrzymaj i obserwuj/);assert.match(panel.postSaveHtml(),/Napięcie baterii: oczekiwanie na nowy raport/);
    panel._hass.callWS=async message=>{calls.push(message);return {...panel.payload,mode:"shadow",post_save_activation:{status:"cancelled",reason:"activation_cancelled",issues:[]}};};await panel.shadowRoot.getElementById("mode").events.click();assert.equal(calls.at(-1).mode,"shadow");assert.match(panel.postSaveHtml(),/anulowano/);}
});
test("blocked post-save reasons persist through polling with safe source labels and no activation loop",async()=>{
  const {panel,calls}=fixture();panel.payload.post_save_activation={status:"blocked",reason:"activation_conditions_failed",issues:[{source:"soc",reason:"missing"},{source:"private-provider-body",reason:"private-error"}]};panel._hass.callWS=async message=>{calls.push(message);return panel.payload;};
  for(let i=0;i<4;i++)await panel.refresh();assert.match(panel.postSaveHtml(),/Warunki automatycznego włączenia nie są spełnione/);assert.match(panel.postSaveHtml(),/SoC baterii: brak odczytu/);assert.doesNotMatch(panel.postSaveHtml(),/private-provider/);assert.ok(calls.every(call=>call.type==="deye_ems/status"));
  panel.payload.data.updated_at=new Date(NOW-30001).toISOString();panel.render();assert.match(panel.postSaveHtml(),/Ostatni odczyt sprawdzania/);assert.match(panel.shadowRoot.innerHTML,/Brak aktualnego odczytu silnika/);
});
test("successful source hardware Solcast and tariff saves close dialogs and never retain a done-close button",async()=>{
  const {panel:hardware}=fixture();nativeHardware(hardware);await hardware.openHardware();await hardware.submitHardware();hardwareInput(hardware,"confirm_model",true);await hardware.submitHardware();assert.equal(hardware.hardwareOpen,false);assert.doesNotMatch(hardware.shadowRoot.innerHTML,/Zamknij kreator/);
  const {panel:sources}=fixture();nativeSources(sources);await sources.openSources();await sources.submitSources();await sources.submitSources();assert.equal(sources.sourceOpen,false);assert.doesNotMatch(sources.shadowRoot.innerHTML,/Zamknij kreator/);
  const {panel:solcast}=fixture();nativeSolcast(solcast);await openManual(solcast);await solcast.submitSolcast();assert.equal(solcast.solcastOpen,false);assert.doesNotMatch(solcast.shadowRoot.innerHTML,/Zamknij kreator/);
  const {panel:tariff}=fixture();nativeTariff(tariff);await openTariffConfirm(tariff);tariffInput(tariff,"confirm_tariff",true);await tariff.submitTariff();assert.equal(tariff.tariffOpen,false);assert.doesNotMatch(tariff.shadowRoot.innerHTML,/Zamknij kreator/);
});

test("clock change intervals distinguish the repeated Warsaw hour with actual UTC offsets",()=>{
  const {panel}=fixture();const value=panel.tariffInterval({start:"2026-10-25T02:00:00+02:00",end:"2026-10-25T02:00:00+01:00"});
  assert.match(value,/GMT\+2/);assert.match(value,/GMT\+1/);assert.equal((value.match(/02:00/g)||[]).length,2);
});
test("tariff contracts notices validity and document links are escaped and cannot become scripts",()=>{
  const {panel}=fixture();const html=calendarData(panel,{operator_label:'<svg onload="attack()">',notice:'<script>private</script>',requirements:['Umowa prosumencka','<img src=x>'],valid_from:"2026-01-01",valid_until:"2026-12-31",source_url:"https://www.tauron-dystrybucja.pl/taryfa.pdf",within_validity:false});
  assert.match(html,/Warunki profilu/);assert.match(html,/2026-01-01/);assert.match(html,/Dokument taryfowy/);assert.match(html,/&lt;svg/);assert.doesNotMatch(html,/<svg[^>]*onload|<script>|<img/);assert.equal((html.match(/<svg/g)||[]).length,2);assert.match(html,/nie potwierdza zgody na sterowanie/);
});
test("post-save conservative activation is explicit while an inconsistent active notice cannot claim control",()=>{
  const {panel}=fixture();panel.payload.mode="active";panel.payload.post_save_activation={status:"active",reason:"activation_completed",plan_source:"own_conservative_fallback",plan_reason:"incomplete_24h_forecast",issues:[]};
  assert.match(panel.postSaveHtml(),/planu zachowawczego/);assert.match(panel.postSaveHtml(),/nie jest prognozą zerowego zużycia/);
  panel.payload.mode="shadow";assert.doesNotMatch(panel.postSaveHtml(),/włączono sterowanie/);assert.match(panel.postSaveHtml(),/wymaga odświeżenia/);
});
test("the offline wizard saves the entire reviewed YamBMS bank and then accepts a manual correction",async()=>{
  const html=fs.readFileSync(path.join(__dirname,"../preview/index.html"),"utf8"),script=/<script>([\s\S]*?)<\/script>/.exec(html)[1],nodes=new Map(),timers=[];
  const document={documentElement:{style:{setProperty(){}}},getElementById(id){if(!nodes.has(id))nodes.set(id,{events:{},addEventListener(name,fn){this.events[name]=fn;},refresh(){return Promise.resolve();}});return nodes.get(id);}};
  const context=vm.createContext({document,Date,structuredClone,console,setTimeout(fn){timers.push({fn,cancelled:false});return timers.length;},clearTimeout(id){if(timers[id-1])timers[id-1].cancelled=true;},fetch(){throw Error("Network forbidden");}});
  runPreviewScript(script,context,{filename:"preview-inline.js"});const hass=vm.runInContext("previewHass",context);

  const {panel}=fixture();
  panel._hass=hass;
  panel.payload=await hass.callWS({type:"deye_ems/status"});
  const before=structuredClone(panel.payload.sources);
  await panel.openSources();sourceInput(panel,"battery_source_profile","yambms");await panel.submitSources();
  assert.match(panel.sourcesHtml(),/4\/4 encji/);
  assert.match(panel.sourcesHtml(),/Pozostałe źródła/);
  assert.equal(panel.sourceDraft.voltage,"sensor.demo_yambms_2_total_voltage");
  assert.equal(panel.sourceDraft.battery_alarm,before.battery_alarm);
  assert.equal((await hass.callWS({type:"deye_ems/status"})).sources.soc,before.soc);
  await panel.submitSources();await flush();
  const saved=await hass.callWS({type:"deye_ems/status"});
  assert.equal(saved.options.battery_source_profile,"yambms");
  for(const key of ["soc","voltage","bms_charge_current","bms_blocking_charge"])
    assert.match(saved.sources[key],/^sensor\.demo_yambms_2_/);
  for(const key of ["grid_power","battery_power","battery_alarm","battery_fault","tou_time_3"])
    assert.equal(saved.sources[key],before[key]);
  await panel.openSources();sourceInput(panel,"battery_source_profile","manual");await panel.submitSources();
  sourceInput(panel,"voltage","sensor.demo_battery_voltage");await panel.submitSources();await flush();
  const corrected=await hass.callWS({type:"deye_ems/status"});
  assert.equal(corrected.options.battery_source_profile,"manual");
  assert.equal(corrected.sources.voltage,"sensor.demo_battery_voltage");
  assert.equal(corrected.sources.soc,saved.sources.soc);
  for(const key of ["battery","inverter","power","solar","tou"]){
    await panel.openSources(key);assert.equal(panel.sourceFlow.step_id,"sources");
    assert.ok(Object.keys(panel.sourceDraft).length);await panel.cancelSources();
  }
  await panel.openSources("battery");sourceInput(panel,"voltage","sensor.deye_inverter_battery_voltage");
  await panel.submitSources();assert.ok(panel.sourceReview);
  assert.equal((await hass.callWS({type:"deye_ems/status"})).sources.voltage,corrected.sources.voltage);
  await panel.submitSources();await flush();
  const result=await hass.callWS({type:"deye_ems/status"});
  assert.deepEqual(result.sources,{...corrected.sources,voltage:"sensor.deye_inverter_battery_voltage"});
});

test("preview implements the tariff wizard and cancellable automatic start without network or real devices",async()=>{
  const html=fs.readFileSync(path.join(__dirname,"../preview/index.html"),"utf8"),script=/<script>([\s\S]*?)<\/script>/.exec(html)[1],nodes=new Map(),timers=[];
  const document={documentElement:{style:{setProperty(){}}},getElementById(id){if(!nodes.has(id))nodes.set(id,{events:{},addEventListener(name,fn){this.events[name]=fn;},refresh(){return Promise.resolve();}});return nodes.get(id);}};
  const context=vm.createContext({document,Date,structuredClone,console,setTimeout(fn){timers.push({fn,cancelled:false});return timers.length;},clearTimeout(id){if(timers[id-1])timers[id-1].cancelled=true;},fetch(){throw Error("Network forbidden");}});
  runPreviewScript(script,context,{filename:"preview-inline.js"});const hass=vm.runInContext("previewHass",context);
  const save=async(profile_id="tauron_g11_2026")=>{const first=await hass.callApi("POST","config/config_entries/options/flow",{}),route="config/config_entries/options/flow/"+first.flow_id;let step=await hass.callApi("POST",route,{next_step_id:"tariff"});assert.equal(step.step_id,"tariff_plan");assert.equal(step.data_schema.find(row=>row.name==="profile_id").selector.select.options.length,4);step=await hass.callApi("POST",route,{profile_id,clock_basis:"local"});assert.equal(step.step_id,"tariff_confirm");step=await hass.callApi("POST",route,{confirm_tariff:true});assert.equal(step.type,"create_entry");};
  await save();let state=await hass.callWS({type:"deye_ems/status"});assert.equal(state.mode,"shadow");assert.equal(state.post_save_activation.status,"waiting");assert.equal(state.options.tariff_calendar.operator_id,"tauron_dystrybucja");
  await hass.callWS({command:"mode",mode:"shadow"});assert.equal(timers.at(-1).cancelled,true);state=await hass.callWS({type:"deye_ems/status"});assert.equal(state.post_save_activation.status,"cancelled");
  await save();timers.at(-1).fn();state=await hass.callWS({type:"deye_ems/status"});
  assert.equal(state.mode,"shadow");assert.equal(state.post_save_activation.status,"blocked");
  assert.equal(state.post_save_activation.reason,"configuration_g11_schedule");
  assert.match(state.data.configuration_blockers.join(" "),/Harmonogram G11/);
  await assert.rejects(hass.callWS({command:"mode",mode:"active"}),/Harmonogram G11/);
  await hass.callWS({command:"g11_schedule",g11_schedule:vm.runInContext("previewG11Rows",context)});
  timers.at(-1).fn();state=await hass.callWS({type:"deye_ems/status"});
  assert.equal(state.mode,"active");assert.equal(state.post_save_activation.status,"active");
  assert.equal(state.data.configuration_blockers.length,0);
  await hass.callWS({command:"edit_begin",edit_id:"switch-tariff"});
  await save("tauron_g13_2026");await hass.callWS({command:"edit_end",edit_id:"switch-tariff"});timers.at(-1).fn();state=await hass.callWS({type:"deye_ems/status"});
  assert.equal(state.mode,"active");assert.ok(state.data.plan.tariff_slot_targets.length>0);
});

test("six physical TOU plan entries stay separate from operator intervals and do not claim device acknowledgment",()=>{
  const {panel,calls}=fixture();panel.payload.options.physical_tou={valid:true,clock_template:"stable_tauron",template_season:"winter",rows:Array.from({length:6},(_,i)=>({slot:i+1,time:String(i*4).padStart(2,"0")+":00:00",zone:"low",tier:0,grid_charge_allowed:true,padding:i%2===1}))};panel.render();
  const html=panel.physicalTariffHtml();assert.equal((html.match(/<tr>/g)||[]).length,7);assert.doesNotMatch(html,/Strefy operatora są pokazane osobno|Stałe godziny TOU/);assert.match(html,/Godziny zimowe/);assert.doesNotMatch(html,/Rodzaj granicy|Granica strefy|Podział techniczny tej samej strefy/);assert.doesNotMatch(html,/odczyt z falownika jest w diagnostyce zapisów/);const sections=panel.shadowRoot.innerHTML.split(/<div data-ems-view="/).slice(1);const tariff=sections.filter(chunk=>chunk.startsWith('ems-tariff"'));assert.ok(tariff.length);for(const chunk of tariff)assert.doesNotMatch(chunk,/Plan wpisów TOU falownika/);assert.ok(sections.some(chunk=>chunk.startsWith('ems-diagnostics"')&&chunk.includes('Plan wpisów TOU falownika')));assert.equal(calls.length,0);
});
test("invalid incomplete or duplicate physical TOU entries cannot look like a complete program",()=>{
  const {panel}=fixture();for(const program of [{valid:false,issue:"private-error-body",rows:[]},{valid:true,rows:[]},{valid:true,rows:Array.from({length:6},()=>({slot:1,time:"00:00:00",grid_charge_allowed:true}))},{valid:true,rows:Array.from({length:6},(_,i)=>({slot:i+1,time:'<img src=x>',grid_charge_allowed:true}))}]){panel.payload.options.physical_tou=program;const html=panel.physicalTariffHtml();assert.match(html,/Brak kompletnego, poprawnego planu/);assert.doesNotMatch(html,/<table>|<img|private-error-body/);}
});

test("post-save explains all dedicated tariff and grid-source blockers using controlled labels",()=>{
  const {panel}=fixture();panel.payload.post_save_activation={status:"blocked",reason:"activation_conditions_failed",issues:[{source:"tariff",reason:"invalid_or_unsupported"},{source:"grid_setting",reason:"provider_unavailable"},{source:"battery_alarm",reason:"invalid"}]};
  const html=panel.postSaveHtml();assert.match(html,/Profil taryfy: niepoprawna lub nieobsługiwana konfiguracja/);assert.match(html,/Nastawa ładowania: źródło danych jest niedostępne/);assert.match(html,/Alarm baterii: nieprawidłowy odczyt/);
});
test("unavailable tariff notices and TOU-readback waits use helpful Polish messages",async()=>{
  const {panel}=fixture();nativeTariff(panel,{plan:()=>({...tariffPlanForm(),description_placeholders:{tariff_notices:"G12x: unverified_region_schedule; G14: dynamic_feed_required"}})});await openTariffPlan(panel);
  assert.match(panel.tariffEditorHtml(),/brak zweryfikowanego harmonogramu dla regionu/);assert.match(panel.tariffEditorHtml(),/wymaga zewnętrznego źródła/);assert.doesNotMatch(panel.tariffEditorHtml(),/unverified_region_schedule|dynamic_feed_required/);
  panel.payload.mode="active";assert.match(panel.currentStatusText("waiting_tou_clock_readback"),/Oczekiwanie na odczyt godzin TOU/);
  const zeroHold=panel.currentStatusText("waiting_tou_zero_current_readback");assert.match(zeroHold,/odczyt nastawy prądu z sieci równy 0 A przed zmianą godzin TOU/);assert.doesNotMatch(zeroHold,/moc baterii|potwierdzenie fizyczne|prąd baterii/);
});

test("real backend numeric tariff tiers show allowed charge targets and never create protected targets",()=>{
  const {panel}=fixture();panel.payload.data.plan.tariff_slot_targets=[slotTarget({tier:0,grid_charge_allowed:true,charge_target_soc_percent:75}),slotTarget({tier:1,grid_charge_allowed:false,charge_target_soc_percent:91}),slotTarget({tier:2,grid_charge_allowed:false,charge_target_soc_percent:92})];
  const html=panel.tariffSlotTargetsHtml();assert.match(html,/aria-label="Cel ładowania: 75%"/);assert.doesNotMatch(html,/aria-label="[^"]*(91|92)%/);assert.equal((html.match(/aria-label="Cel ładowania: 75%"/g)||[]).length,1);
});
test("Solar Sell configuration notice is in the manual row and clears with a new read",()=>{
  const {panel}=fixture();
  panel.payload.data.configuration_notice="Solar Sell jest wyłączone w falowniku. Włącz je w ustawieniach Deye, jeśli instalacja ma oddawać nadwyżki PV do sieci.";
  assert.match(panel.runtimeMessagesHtml(),/Solar Sell jest wyłączone w falowniku/);
  assert.match(panel.runtimeMessagesHtml(),/data-message-row="manual".*Solar Sell jest wyłączone.*data-message-row="activity"/);
  panel.payload.data.configuration_notice=null;
  assert.match(panel.runtimeMessagesHtml(),/data-runtime-activity="true"/);
});
test("Grid Charge mismatch appears in the banner and clears with a matching read",()=>{
  const {panel}=fixture();
  panel.payload.data.tou_switch_notice="Grid Charge różni się od ustawień wybranej taryfy. Sloty TOU: 1, 4.";
  assert.match(panel.runtimeMessagesHtml(),/data-severity="warning"><strong[^>]*>Ostrzeżenie<\/strong> Grid Charge różni się.*Sloty TOU: 1, 4\./);
  panel.payload.data.tou_switch_notice=null;
  assert.doesNotMatch(panel.runtimeMessagesHtml(),/Grid Charge różni się/);
});
test("banner orders important, manual and activity rows and excludes historical errors",()=>{
  const {panel}=fixture();
  Object.assign(panel.payload.data,{runtime_activity:"TOP BALANCE · czeka na odczyt nastawy falownika.",
    current_error:"command_failed",error:"command_failed",runtime_notice:"BMS wstrzymał ładowanie baterii.",
    tou_switch_notice:"Sprawdź flagę Grid Charge w bieżącym przedziale TOU.",
    inputs:{inverter_work_mode:"Zero Export To CT"}});
  panel.payload.options.topology="load_only";
  const html=panel.runtimeMessagesHtml();
  assert.ok(html.indexOf("Home Assistant nie potwierdził")<html.indexOf("TOP BALANCE"));
  assert.deepEqual([...html.matchAll(/data-message-row="([^"]+)"/g)].map(match=>match[1]),["important","manual","activity"]);
  assert.match(html,/data-severity="error" data-runtime-error="true"><strong[^>]*>Błąd<\/strong> Home Assistant/);
  assert.match(html,/data-severity="warning"><strong[^>]*>Ostrzeżenie<\/strong> BMS wstrzymał ładowanie baterii/);
  assert.match(html,/data-severity="info" data-runtime-activity="true"><strong[^>]*>Info<\/strong> TOP BALANCE/);
  assert.match(html,/Sprawdź flagę Grid Charge/);
  assert.match(html,/Tryb pracy falownika to Zero Export To CT, a EMS ustawiono na Zero Export To Load/);
  panel.payload.data.current_error=null;
  panel.payload.data.runtime_notice=null;
  panel.payload.data.tou_switch_notice=null;
  panel.payload.data.inputs.inverter_work_mode="Zero Export To Load";
  assert.deepEqual([...panel.runtimeMessagesHtml().matchAll(/data-message-row="([^"]+)"/g)].map(match=>match[1]),["activity"]);
  assert.doesNotMatch(panel.runtimeMessagesHtml(),/Home Assistant nie potwierdził|BMS wstrzymał/);
});
test("post-save pause failure remains a concrete blocker without claiming a physical stop",()=>{
  const {panel}=fixture();panel.payload.post_save_activation={status:"blocked",reason:"configuration_pause_failed",issues:[]};
  const banner=panel.runtimeMessagesHtml();
  assert.match(banner,/Nie udało się przejść do obserwacji przed przeładowaniem konfiguracji/);
  assert.match(banner,/data-message-row="manual".*Nie udało się przejść do obserwacji/);
  assert.doesNotMatch(banner,/configuration_pause_failed/);
  assert.match(panel.postSaveHtml(),/Sprawdź diagnostykę i ponów zapis/);
});

test("a calendar requiring contract or meter-clock confirmation explains the blocked runtime even within validity",()=>{
  const {panel,calls}=fixture();for(const [issue,label] of [["tariff_contract_confirmation_required",/Brak potwierdzenia zgodności taryfy z umową/],["tariff_clock_confirmation_required",/Brak potwierdzonego zegara licznika/]]){
    const html=calendarData(panel,{profile_id:"tauron_g13_2026",tariff:"G13",operator_label:"TAURON Dystrybucja",valid:false,issue,within_validity:true,runtime_allowed:true,preview_only:false});
    assert.match(html,label);assert.match(html,/nie potwierdza zgody na sterowanie/);assert.equal(calls.length,0);
  }
});

test("an all-cheap G11 interval can keep its virtual planning deadline without inventing an operator boundary",()=>{
  const {panel}=fixture();panel.payload.data.plan.tariff_slot_targets=[slotTarget({start:"2026-11-10T00:00:00+01:00",end:"2026-11-11T00:00:00+01:00",zone:"flat",tier:0,deadline:"2026-11-11T07:00:00+01:00"})];
  const html=panel.tariffSlotTargetsHtml();assert.match(html,/Strefa całodobowa/);assert.match(html,/11\.11, 07:00/);assert.match(html,/Taryfa wyznacza możliwe okna/);assert.doesNotMatch(html,/dotyczy końca taniego przedziału/);
});

test("slot circles distinguish a protected minimum from a charge goal and never imply zero grid import",()=>{
  const {panel,calls}=fixture();
  panel.payload.data.plan.tariff_slot_targets=[slotTarget({grid_charge_allowed:false,tier:2,charge_target_soc_percent:91,reserve_soc_percent:30})];
  const html=panel.tariffSlotTargetsHtml();
  assert.match(html,/aria-label="Minimalny zapas: 30%"/);
  assert.match(html,/Dom może korzystać z baterii do tego poziomu/);
  assert.match(html,/Bez doładowania z sieci/);
  assert.doesNotMatch(html,/Cel ładowania: 91|stroke-dasharray="91|Bez poboru|0 kWh|0 kW/);
  assert.equal(calls.length,0);
});

test("numeric tariff details distinguish unknown values and a genuine zero without gauges",()=>{
  const {panel}=fixture();
  let html=panel.slotNumberHtml(null,"Cel ładowania");
  assert.match(html,/brak danych/);assert.match(html,/>Brak wyliczeń<\/b>/);
  assert.doesNotMatch(html,/gauge-value|stroke-dasharray/);
  html=panel.slotNumberHtml(0,"Cel ładowania");
  assert.match(html,/aria-label="Cel ładowania: 0%"/);
  assert.doesNotMatch(html,/<svg|stroke-dasharray/);
  for(const value of [-1,101,Infinity,NaN,{},true])assert.doesNotMatch(panel.slotNumberHtml(value,"Cel"),/gauge-value|stroke-dasharray/);
});

test("slot cards follow seven actual operator intervals instead of six inverter entries",()=>{
  const {panel}=fixture();
  const rows=Array.from({length:7},(_,n)=>slotTarget({start:new Date(NOW+n*3600000).toISOString(),end:new Date(NOW+(n+1)*3600000).toISOString(),projection_from:new Date(NOW+n*3600000).toISOString(),grid_charge_allowed:n%2===0,tier:n%2}));
  panel.payload.data.plan.tariff_slot_targets=rows;
  const html=panel.tariffSlotTargetsHtml();
  assert.equal((html.match(/data-tariff-slot="true"/g)||[]).length,7);
  assert.equal((html.match(/aria-current="time"/g)||[]).length,1);
  assert.match(html,/Dziś/);assert.match(html,/Noc · do 07:00/);
  assert.equal((html.match(/aria-label="Cel ładowania: 76%"/g)||[]).length,4);
  assert.equal((html.match(/aria-label="Minimalny zapas: 45%"/g)||[]).length,3);
});

test("past slot cards never recover targets or reserve circles from current settings",()=>{
  const {panel}=fixture();
  panel.payload.data.plan.tariff_slot_targets=[slotTarget({start:"2026-11-10T07:00:00+01:00",end:"2026-11-10T13:00:00+01:00",charge_target_soc_percent:75,reserve_soc_percent:30,quality:"forecast"})];
  const html=panel.tariffSlotTargetsHtml();
  assert.match(html,/Zakończony/);assert.match(html,/Wyliczony SoC: brak danych/);
  assert.doesNotMatch(html,/gauge-value|stroke-dasharray|aria-label="[^\"]*(75|30)%|aria-current/);
});

test("early plan ends the same morning at 07:00 on a 25 hour Warsaw day",()=>{
  const now=Date.parse("2026-10-25T00:30:00+02:00"),{panel}=fixture([],now);
  panel.payload.data.updated_at=new Date(now).toISOString();
  panel.payload.data.plan.tariff_slot_targets=[slotTarget({start:"2026-10-25T00:00:00+02:00",end:"2026-10-26T00:00:00+01:00",projection_from:new Date(now).toISOString()}),slotTarget({start:"2026-10-26T00:00:00+01:00",end:"2026-10-27T00:00:00+01:00",projection_from:"2026-10-26T00:00:00+01:00"})];
  const html=panel.tariffSlotTargetsHtml();
  assert.equal((html.match(/<h3>Dziś<\/h3>/g)||[]).length,1);
  assert.equal((html.match(/<h3>Noc · do 07:00<\/h3>/g)||[]).length,0);
  assert.match(html,/GMT\+2/);assert.match(html,/GMT\+1/);
  assert.match(html,/00:00 \(GMT\+2\)–07:00 \(GMT\+1\)/);
});

test("unknown protected reserve is not described as a usable discharge floor",()=>{
  const {panel}=fixture();
  panel.payload.data.plan.tariff_slot_targets=[slotTarget({grid_charge_allowed:false,reserve_soc_percent:null})];
  const html=panel.tariffSlotTargetsHtml();
  assert.match(html,/Minimalny zapas: brak danych/);
  assert.match(html,/Brak potwierdzonego minimalnego zapasu/);
  assert.doesNotMatch(html,/Dom może korzystać z baterii do tego poziomu/);
});

test("current ownership and feasibility warnings remain above the multi-day slot cards",()=>{
  const {panel}=fixture();calendarData(panel);
  panel.payload.data.conflicts=["automation.existing_controller"];
  panel.payload.data.plan.unreachable=true;
  panel.payload.data.plan.tariff_slot_targets=[slotTarget()];panel.render();
  const html=panel.shadowRoot.innerHTML,cards=html.indexOf('data-tariff-slot="true"');
  assert.ok(cards>0);
  assert.ok(html.indexOf("Przejęcie sterowania blokują:")<cards);
  assert.doesNotMatch(html,/Dostępna energia lub moc może nie wystarczyć/);
});

function fallbackNotice(panel,reason){
  Object.assign(panel.payload.data.plan,{source:"own_conservative_fallback",status:"fallback",quality:"invalid",reason,rows:[]});
  panel.payload.post_save_activation={status:"waiting",reason:"waiting_for_plan",plan_source:"own_conservative_fallback",plan_reason:reason,issues:[]};
  panel.render();
  return [panel.unavailablePlanHtml(),panel.postSaveHtml()];
}

test("incomplete forecast fallback identifies the missing 24-hour data on the plan and post-save notice",()=>{
  const {panel,calls}=fixture();
  for(const html of fallbackNotice(panel,"incomplete_24h_forecast")){
    assert.match(html,/Brak kompletnej prognozy produkcji i zużycia na 24 godziny/);
    assert.match(html,/planu zachowawczego/);assert.match(html,/Cele zachowawcze nie są wyliczoną projekcją/);
    assert.match(html,/nie jest prognozą zerowego zużycia/);
    assert.doesNotMatch(html,/nie było potwierdzonego limitu prądu/);
  }
  assert.equal(calls.length,0);
});

test("a missing battery charging limit at planning time never blames missing PV forecast",()=>{
  const {panel,calls}=fixture();
  for(const html of fallbackNotice(panel,"invalid_battery_charge_max_a")){
    assert.match(html,/W chwili obliczania planu nie było potwierdzonego limitu prądu ładowania baterii/);
    assert.match(html,/Cele zachowawcze/);
    assert.doesNotMatch(html,/Brak kompletnej prognozy|brak pełnej prognozy|prognozy PV|invalid_battery_charge_max_a/);
  }
  assert.equal(panel.payload.data.control.target_soc,75);
  assert.equal(calls.length,0);
});

test("unknown planning failures use safe generic copy without printing provider or API errors",()=>{
  const {panel,calls}=fixture();
  for(const reason of [undefined,null,"private-api-token <script>alert(1)</script> https://provider/private",{secret:"private-object"}]){
    for(const html of fallbackNotice(panel,reason)){
      assert.match(html,/Pełny plan nie jest dostępny. Sprawdź diagnostykę danych wejściowych/);
      assert.doesNotMatch(html,/private|<script|provider|api-token|Brak kompletnej prognozy/);
    }
  }
  assert.equal(calls.length,0);
});

test("slot card clocks use concise Warsaw hours and show the end of the day as 24:00",()=>{
  const {panel}=fixture();
  assert.equal(panel.tariffSlotHours({start:"2026-11-13T07:00:00+01:00",end:"2026-11-13T13:00:00+01:00"}),"07:00–13:00");
  assert.equal(panel.tariffSlotHours({start:"2026-11-13T21:00:00+01:00",end:"2026-11-14T00:00:00+01:00"}),"21:00–24:00");
  assert.equal(panel.tariffSlotHours({start:"2026-11-13T00:00:00+01:00",end:"2026-11-14T00:00:00+01:00"}),"00:00–24:00");
  assert.equal(panel.tariffSlotHours({start:"unknown",end:"unknown"}),"—");
});

test("slot card clocks retain dates for overnight intervals beyond midnight and periods over 24 hours",()=>{
  const {panel}=fixture();
  assert.match(panel.tariffSlotHours({start:"2026-11-13T21:00:00+01:00",end:"2026-11-14T07:00:00+01:00"}),/13\.11, 21:00–14\.11, 07:00/);
  assert.match(panel.tariffSlotHours({start:"2026-11-13T07:00:00+01:00",end:"2026-11-14T13:00:00+01:00"}),/13\.11, 07:00–14\.11, 13:00/);
});

test("concise slot clocks still identify both offsets across the repeated DST hour",()=>{
  const {panel}=fixture();
  const label=panel.tariffSlotHours({start:"2026-10-25T02:00:00+02:00",end:"2026-10-25T02:00:00+01:00"});
  assert.match(label,/02:00 \(GMT\+2\)–02:00 \(GMT\+1\)/);
  const full=panel.tariffSlotHours({start:"2026-10-25T00:00:00+02:00",end:"2026-10-26T00:00:00+01:00"});
  assert.match(full,/25\.10/);assert.match(full,/26\.10/);assert.match(full,/GMT\+2/);assert.match(full,/GMT\+1/);
});

test("synthetic G13 preview keeps weekend peaks and six fixed seasonal slots",()=>{
  const html=fs.readFileSync(path.join(__dirname,"../preview/index.html"),"utf8"),script=/<script>([\s\S]*?)<\/script>/.exec(html)[1],nodes=new Map();
  const now=Date.parse("2026-11-13T12:00:00+01:00");
  class PreviewDate extends Date{constructor(...args){super(...(args.length?args:[now]));}static now(){return now;}}
  const document={documentElement:{style:{setProperty(){}}},getElementById(id){if(!nodes.has(id))nodes.set(id,{addEventListener(){},refresh(){return Promise.resolve();}});return nodes.get(id);}};
  const context=vm.createContext({document,Date:PreviewDate,structuredClone,console,setTimeout(){return 1;},clearTimeout(){},fetch(){throw Error("Network forbidden");}});
  runPreviewScript(script,context,{filename:"preview-weekend.js"});
  const calendar=JSON.parse(vm.runInContext("JSON.stringify(example.options.tariff_calendar)",context));
  assert.equal(calendar.today.length,5);assert.equal(calendar.tomorrow.length,5);
  assert.equal(calendar.tomorrow[0].grid_charge_allowed,true);assert.equal(calendar.tomorrow[1].grid_charge_allowed,false);
  assert.equal(calendar.tomorrow[0].start,"2026-11-13T23:00:00.000Z");
  assert.equal(calendar.tomorrow.at(-1).end,"2026-11-14T23:00:00.000Z");
  const program=JSON.parse(vm.runInContext("JSON.stringify(example.options.physical_tou)",context));
  assert.deepEqual(program.rows.map(row=>row.time),["00:00:00","04:00:00","07:00:00","13:00:00","16:00:00","21:00:00"]);
  const slots=JSON.parse(vm.runInContext("JSON.stringify(example.data.plan.tariff_slot_targets)",context));
  const tomorrow=slots.filter(row=>row.start>=calendar.tomorrow[0].start);
  assert.equal(tomorrow.length,6);assert.ok(tomorrow.some(row=>!row.grid_charge_allowed));
  assert.deepEqual(tomorrow.map(row=>row.slot_time),program.rows.map(row=>row.time));
  vm.runInContext('applyPreviewScenario("seven","forecast",false)',context);
  assert.equal(vm.runInContext("example.options.tariff_calendar.today.length",context),7);
  assert.equal(vm.runInContext("example.options.tariff_calendar.tomorrow.length",context),7);
});


test("charge stop diagnostics show the decision, previous and later current and source reports",()=>{
  const {panel,calls}=fixture();
  panel.payload.history_entities={charge_stop_event:"sensor.demo_charge_stop"};
  panel.payload.data.charge_stop_events=[{
    at:new Date(NOW-5000).toISOString(),reason:"Osiągnięto maksymalny SoC ładowania z sieci",
    slot:6,slot_clock:"21:00:00",soc:75,soc_entity:"sensor.demo_soc",requested_a:0,
    before_a:155,read_a:0,read_at:new Date(NOW-4000).toISOString(),
    setpoint_entity:"number.demo_charge",action:"setpoint",outcome:"accepted",
    reports:[{source:"grid_power",entity_id:"sensor.demo_grid",value:9000,unit:"W",
      last_reported:new Date(NOW-6000).toISOString()}]
  }];
  const html=panel.chargeStopsHtml();
  for(const label of ["Osiągnięto maksymalny SoC","Slot 6","21:00","75 %","155 A","0 A","sensor.demo_grid","Czasy pomiarów"]){
    assert.ok(html.includes(label),label);
  }
  assert.match(html,/data-history-entity="sensor.demo_charge_stop"/);
  assert.match(html,/data-history-entity="number.demo_charge"/);
  panel.payload.data.charge_stop_events[0].read_a=null;
  assert.match(panel.chargeStopsHtml(),/Brak późniejszego odczytu/);
  assert.deepEqual(calls,[]);
});

function commandTrace(changes={}){
  return {since:new Date(NOW-600000).toISOString(),retention:"since_boot",
    counts:{accepted:1,uncertain:0,not_sent:0,suppressed:2},
    attempts:[{at:new Date(NOW-3000).toISOString(),value_a:0,kind:"safety",reason:"protective_current",outcome:"accepted"}],
    last_suppressed:{at:new Date(NOW-1500).toISOString(),value_a:0,kind:"safety",reason:"matching_ha_state"},
    readback:{observed_at:new Date(NOW-500).toISOString(),source:"home_assistant_state",status:"matched",value_a:0,intent_a:0,reported_at:new Date(NOW-1000).toISOString(),physical_confirmation:false},...changes};
}
function commandTraceHtml(panel,trace){
  if(arguments.length<2)trace=commandTrace();
  panel.payload.data.command_diagnostics=trace;panel.render();return panel.commandDiagnosticsHtml();
}

test("command attempts are readonly in the existing advanced section and distinguish HA service return from observations",()=>{
  const {panel,calls}=fixture();const html=commandTraceHtml(panel);
  const [primary,advanced]=panel.shadowRoot.innerHTML.split('<div class="ems-section-content">');
  assert.doesNotMatch(primary,/Zapisy do falownika/);assert.match(advanced,/Zapisy do falownika/);
  assert.equal((panel.shadowRoot.innerHTML.match(/<details>/g)||[]).length,0);
  assert.match(html,/aria-label="Podsumowanie zapisów"/);
  assert.match(html,/HA przyjął<\/span><b>1<\/b>/);
  assert.match(html,/HA przyjął polecenie/);assert.match(html,/<strong>0 A<\/strong>/);
  assert.match(html,/Od uruchomienia EMS/);
  assert.match(html,/class="notice ems-message" data-severity="warning"><strong[^>]*>Ostrzeżenie<\/strong> <b>Ostatnie pominięcie zapisu/);
  assert.match(html,/Home Assistant już pokazuje żądaną nastawę/);
  assert.doesNotMatch(html,/matching_ha_state|protective_current/);
  assert.match(html,/Odczyt HA: 0 A/);assert.match(html,/Odczyt HA zgodny z żądaniem/);
  assert.doesNotMatch(html,/Home Assistant może przyjąć polecenie, zanim falownik zmieni nastawę/);
  assert.doesNotMatch(html,/potwierdzony rejestr|fizyczne ładowanie potwierdzone|<button|<input|<select|<details/);
  assert.equal(calls.length,0);
});

test("stale future and missing command snapshots never display old counters or attempts",()=>{
  const {panel,calls}=fixture();commandTraceHtml(panel);
  for(const at of [NOW-30001,NOW+1]){
    panel.payload.data.updated_at=new Date(at).toISOString();const html=panel.commandDiagnosticsHtml();
    assert.match(html,/Brak bieżącego śladu poleceń/);assert.doesNotMatch(html,/<ol class="command-attempts"|HA przyjął|<strong>0 A/);
  }
  panel.payload.data.updated_at=new Date(NOW).toISOString();
  for(const trace of [undefined,null,12,"private-provider-text",[],{}]){
    const html=commandTraceHtml(panel,trace);assert.doesNotMatch(html,/<ol class="command-attempts"|HA przyjął|private-provider-text/);
  }
  assert.equal(calls.length,0);
});

test("command trace requires valid since-boot scope and never reconstructs records before the new boot",()=>{
  const {panel}=fixture();
  for(const change of [{since:"invalid"},{since:new Date(NOW+1).toISOString()},{retention:"persistent"}]){
    const html=commandTraceHtml(panel,commandTrace(change));assert.match(html,/Brak poprawnej informacji o uruchomieniu/);assert.doesNotMatch(html,/<ol class="command-attempts"|HA przyjął/);
  }
  const empty=commandTraceHtml(panel,commandTrace({since:new Date(NOW).toISOString(),counts:{accepted:0,uncertain:0,not_sent:0,suppressed:0},attempts:[],last_suppressed:null,readback:null}));
  assert.match(empty,/HA przyjął<\/span><b>0<\/b>/);assert.match(empty,/nie próbował zmienić prądu/);assert.match(empty,/Od uruchomienia EMS/);assert.doesNotMatch(empty,/<ol class="command-attempts"/);
  const old=commandTraceHtml(panel,commandTrace({since:new Date(NOW-500).toISOString()}));
  assert.doesNotMatch(old,/<ol class="command-attempts"|<strong>0 A/);assert.match(old,/Pominięto nieprawidłowe wpisy/);
});

test("command counters preserve real zero and reject malformed values without inventing zero",()=>{
  const {panel}=fixture();
  for(const accepted of [null,undefined,"0",true,-1,1.5,NaN,Infinity,Number.MAX_SAFE_INTEGER+1]){
    const html=commandTraceHtml(panel,commandTrace({counts:{accepted,uncertain:0,not_sent:0,suppressed:0}}));
    assert.match(html,/HA przyjął<\/span><b>—<\/b>/);assert.match(html,/Brak potwierdzenia<\/span><b>0<\/b>/);
  }
  assert.match(commandTraceHtml(panel,commandTrace({counts:[]})),/HA przyjął<\/span><b>—<\/b>/);
});

test("command view is bounded to five newest attempts and handles equal receipt clocks",()=>{
  const {panel}=fixture();
  const attempts=Array.from({length:30},(_,i)=>({at:new Date(NOW-1000).toISOString(),value_a:i,kind:"ordinary",reason:"scheduled_setpoint",outcome:"accepted"}));
  const html=commandTraceHtml(panel,commandTrace({attempts,last_suppressed:null,readback:null}));
  assert.equal((html.match(/<li class="command-attempt">/g)||[]).length,5);
  for(let i=25;i<30;i++)assert.match(html,new RegExp('<strong>'+i+' A<\\/strong>'));
  assert.doesNotMatch(html,/<strong>24 A<\/strong>|<strong>0 A<\/strong>/);assert.ok(html.indexOf('<strong>29 A')<html.indexOf('<strong>25 A'));
  assert.match(html,/Ostatnie zmiany prądu/);
});

test("malformed attempt fields cannot become accepted rows or render provider HTML",()=>{
  const {panel}=fixture();const valid=commandTrace().attempts[0];
  for(const change of [{at:"unknown"},{at:new Date(NOW+1).toISOString()},{value_a:null},{value_a:"0"},{value_a:NaN},{value_a:-1},{value_a:1001},{value_a:1.2},{kind:'<img src=x>'},{outcome:"confirmed"}]){
    const html=commandTraceHtml(panel,commandTrace({attempts:[{...valid,...change}],last_suppressed:null,readback:null}));
    assert.doesNotMatch(html,/<ol class="command-attempts"|<img|<td>Przyjęte/);assert.match(html,/Pominięto nieprawidłowe wpisy/);
  }
  const html=commandTraceHtml(panel,commandTrace({attempts:[{...valid,reason:'<img src=x onerror="unexpected()">',password:"private-secret"}],last_suppressed:{...commandTrace().last_suppressed,reason:'<script>private-secret</script>'},provider_body:"private-secret"}));
  assert.match(html,/Silnik nie podał czytelnej przyczyny/);assert.doesNotMatch(html,/<img|<script|unexpected|private-secret|onerror/);
});

test("a command result never upgrades malformed readback into physical or register confirmation",()=>{
  const {panel}=fixture();const readback=commandTrace().readback;
  for(const change of [{physical_confirmation:true},{source:"modbus"},{observed_at:new Date(NOW+1).toISOString()},{value_a:null},{intent_a:4},{reported_at:"unknown"}]){
    const html=commandTraceHtml(panel,commandTrace({readback:{...readback,...change},last_suppressed:null}));
    assert.match(html,/Brak odczytu nastawy z Home Assistanta/);assert.doesNotMatch(html,/Odczyt HA:|Odczyt HA zgodny z żądaniem/);assert.match(html,/HA przyjął polecenie/);
  }
  const pending=commandTraceHtml(panel,commandTrace({readback:{...readback,status:"pending",value_a:null,intent_a:null}}));
  assert.match(pending,/Odczyt HA: — · Żądanie: —/);assert.match(pending,/Oczekiwanie na nowszy odczyt HA/);
});

test("command trace refresh preserves the existing advanced expansion and never sends commands",async()=>{
  const {panel,calls}=fixture([],NOW,true);commandTraceHtml(panel);setSettingsOpen(panel,true);
  panel._hass.callWS=async()=>({...panel.payload,data:{...panel.payload.data,command_diagnostics:commandTrace({counts:{accepted:2,uncertain:0,not_sent:0,suppressed:3}})}});
  await panel.refresh();assert.equal(panel.shadowRoot.querySelector("details").open,true);
  assert.match(panel.commandDiagnosticsHtml(),/HA przyjął<\/span><b>2<\/b>/);
  assert.equal((panel.shadowRoot.innerHTML.match(/<details>/g)||[]).length,1);assert.equal(calls.length,0);
});


test("TAURON selection filters foreign profile options and never migrates an existing foreign configuration on open or cancel",async()=>{
  const {panel}=fixture();calendarData(panel,{profile_id:"pge_g12_2026",operator_label:"PGE Dystrybucja",tariff:"G12"});
  const before=JSON.stringify(panel.payload),{apiCalls,effects}=nativeTariff(panel,{plan:()=>{const form=tariffPlanForm();form.data_schema[0].selector.select.options=[...tariffProfiles,{value:"pge_g12_2026",label:"PGE"},{value:"tauron_g13s_2026",label:"G13s"}];form.data_schema[0].default="pge_g12_2026";return form;}});
  await panel.openTariff();assert.equal(panel.tariffDraft.profile_id,"");assert.equal(panel.tariffFlow.fields[0].options.length,4);
  assert.doesNotMatch(panel.tariffEditorHtml(),/PGE|G13s|data-tariff-field="operator_id"/);assert.match(panel.tariffEditorHtml(),/Taryfa TAURON/);
  assert.equal(JSON.stringify(panel.payload),before);assert.equal(effects.writes,0);
  const count=apiCalls.length;panel.tariffDraft.profile_id="pge_g12_2026";panel.tariffDraft.clock_basis="local";await panel.submitTariff();assert.equal(apiCalls.length,count);
  await panel.cancelTariff();assert.equal(JSON.stringify(panel.payload),before);assert.match(panel.tariffCalendarHtml(),/PGE Dystrybucja/);
});

test("a six-clock program may begin after midnight and never invents operator boundaries from padding",()=>{
  const {panel}=fixture();panel.payload.options.physical_tou={valid:true,clock_template:"stable_tauron",rows:[1,5,8,14,20,23].map((hour,index)=>({slot:index+1,time:String(hour).padStart(2,"0")+":00:00",tier:0,zone:"flat",grid_charge_allowed:true,padding:index===0}))};
  const html=panel.physicalTariffHtml();assert.equal((html.match(/<tr>/g)||[]).length,7);assert.match(html,/01:00:00/);assert.doesNotMatch(html,/Pierwsza godzina może być po północy|Plan EMS\./);
  assert.doesNotMatch(html,/Rodzaj granicy|Granica strefy|Podział techniczny/);
});

test("synthetic seasonal TAURON templates keep workday and free-day clocks while preserving flat and weekend classification",()=>{
  const html=fs.readFileSync(path.join(__dirname,"../preview/index.html"),"utf8"),script=/<script>([\s\S]*?)<\/script>/.exec(html)[1];
  for(const date of ["2026-06-07T12:00:00+02:00","2026-11-15T12:00:00+01:00"]){
    const now=Date.parse(date),nodes=new Map();class PreviewDate extends Date{constructor(...args){super(...(args.length?args:[now]));}static now(){return now;}}
    const document={documentElement:{style:{setProperty(){}}},getElementById(id){if(!nodes.has(id))nodes.set(id,{addEventListener(){},refresh(){return Promise.resolve();}});return nodes.get(id);}};
    const context=vm.createContext({document,Date:PreviewDate,structuredClone,console,setTimeout(){return 1;},clearTimeout(){},fetch(){throw Error("Network forbidden");}});runPreviewScript(script,context);
    const expected=date.includes("06-07")?["00:00:00","04:00:00","07:00:00","13:00:00","19:00:00","22:00:00"]:["00:00:00","04:00:00","07:00:00","13:00:00","16:00:00","21:00:00"];
    for(const kind of ["g13","all_day","g12w","g12"]){
      vm.runInContext('applyPreviewScenario("'+kind+'","forecast",false)',context);
      const data=JSON.parse(vm.runInContext("JSON.stringify({calendar:example.options.tariff_calendar,program:example.options.physical_tou,targets:example.data.plan.tariff_slot_targets,next:example.data.control.target_deadline})",context));
      assert.deepEqual(data.program.rows.map(row=>row.time),["g12w","g12"].includes(kind)?["00:00:00","04:00:00","06:00:00","13:00:00","15:00:00","22:00:00"]:expected);
      assert.equal(data.targets.length,12);assert.deepEqual(data.targets.slice(0,6).map(row=>row.slot_time),data.targets.slice(6).map(row=>row.slot_time));
      const existing=JSON.parse(vm.runInContext("JSON.stringify(Object.values(example.data.plan.targets).map(row=>row.deadline))",context));
      assert.equal(data.next,existing[0]);assert.ok(Date.parse(data.next)>now);
      for(const row of data.targets.filter(row=>Date.parse(row.end)>now)){
        assert.ok(existing.includes(row.deadline));assert.ok(Date.parse(row.deadline)>=Date.parse(row.end));
      }
      if(date.startsWith("2026-11-15")&&kind==="g13"){
        const monday=data.targets.slice(6);
        assert.equal(monday.find(row=>row.slot_time==="13:00:00").deadline,"2026-11-16T15:00:00.000Z");
        assert.equal(monday.find(row=>row.slot_time==="21:00:00").deadline,"2026-11-17T06:00:00.000Z");
        assert.equal(data.targets.find(row=>row.slot_time==="21:00:00").deadline,"2026-11-16T06:00:00.000Z");
      }

      if(["g12w","all_day"].includes(kind)){assert.equal(data.calendar.today.length,1);assert.ok(data.targets.slice(0,6).every(row=>row.grid_charge_allowed));assert.equal(new Set(data.targets.slice(0,6).map(row=>row.deadline)).size,1);}
      else{assert.equal(data.calendar.today.length,5);assert.ok(data.targets.slice(0,6).some(row=>!row.grid_charge_allowed));}
    }
  }
});

 test("Solcast display distinguishes unknown totals and shows P10/P50 without requests",()=>{
 const {panel}=fixture(); panel.payload.data.solcast={status:"cached",forecast_summary:{date:"2026-11-10",as_of:new Date(NOW).toISOString(),source_updated_at:new Date(NOW-3600000).toISOString(),today:{complete:false},remaining_today:{complete:true,p50_kwh:0,p10_kwh:0},tomorrow:{complete:true,p50_kwh:12.3,p10_kwh:8}}};
 const html=panel.solcastForecastHtml();assert.match(html,/solcast-metadata/);assert.match(html,/Dane użyte przez EMS/);assert.match(html,/Ostatnie pobranie API/);assert.doesNotMatch(html,/Datowany cache|Odczyt prognozy:/);assert.match(html,/Brak pełnego pokrycia/);assert.match(html,/12,3|12.3/);assert.match(html,/<dl class="pv-metrics pv-energy"><div><dt>P10<\/dt><dd>[\s\S]*?<\/dd><\/div><div><dt>P50<\/dt><dd>/);panel.payload.data.solcast.forecast_summary.date="2026-11-09";assert.doesNotMatch(panel.solcastForecastHtml(),/12,3|12.3/);
 });


test("last telemetry fault survives recovery as escaped historical information",()=>{
  const {panel}=fixture();telemetryData(panel,[telemetryRow({valid:true,reason:null,age_seconds:1})]);
  panel.payload.data.inputs.last_telemetry_fault={at:new Date().toISOString(),issues:[{source:"battery_power",reason:"time_skew"},{source:"<img src=x>",reason:"invalid"}]};
  const html=panel.telemetryDiagnosticsHtml();
  assert.match(html,/Ostatnio wykryty problem pomiarów/);
  assert.match(html,/Wcześniejsza kontrola/);
  assert.doesNotMatch(html,/<img src=x>/);
});

test("saved calculations and actual historical SoC have distinct past card blocks",()=>{
  const {panel}=fixture();
  panel.payload.data.plan.tariff_slot_targets=[slotTarget({start:"2026-11-10T07:00:00+01:00",end:"2026-11-10T13:00:00+01:00",projection_from:"2026-11-10T12:00:00+01:00",quality:"historical",charge_target_soc_percent:80,projected_soc_start_percent:70,projected_soc_end_percent:62,actual_soc_start_percent:72,actual_soc_end_percent:65})];
  let html=panel.tariffSlotTargetsHtml();
  assert.match(html,/Wyliczony SoC: 62%/);assert.match(html,/Rzeczywisty SoC: 65%/);
  assert.match(html,/Zapisana prognoza SoC/);
  assert.match(html,/70% → 62%/);
  assert.match(html,/Od 10\.11, 12:00 do 10\.11, 13:00/);
  assert.doesNotMatch(html,/Rzeczywisty SoC · historia HA|slot-actual/);
  assert.doesNotMatch(html,/72 → 65%/);
  panel.payload.data.plan.tariff_slot_targets[0].actual_soc_end_percent=null;
  html=panel.tariffSlotTargetsHtml();assert.match(html,/Rzeczywisty SoC: brak danych/);
  panel.payload.data.plan.tariff_slot_targets[0].quality="past";
  html=panel.tariffSlotTargetsHtml();assert.doesNotMatch(html,/Cel ładowania: 80%/);
  assert.match(html,/Rzeczywisty SoC: brak danych/);
});


test("today shows calculated endpoints and saved targets in circles without duplicate HA history",()=>{
  const {panel}=fixture();
  panel.payload.data.plan.tariff_slot_targets=[slotTarget({projected_soc_end_percent:69,deadline:"2026-11-11T07:00:00+01:00"})];
  let html=panel.tariffSlotTargetsHtml();assert.match(html,/Dziś/);assert.match(html,/Wyliczony SoC: 69%/);
  assert.match(html,/Prognoza SoC na 11\.11, 06:00/);
  assert.match(html,/Cel ładowania na 11\.11, 07:00/);
  panel.payload.data.plan.tariff_slot_targets=[slotTarget({start:"2026-11-10T07:00:00+01:00",end:"2026-11-10T13:00:00+01:00",quality:"historical",projection_from:null,projected_soc_start_percent:null,projected_soc_end_percent:null,charge_target_soc_percent:80,actual_soc_end_percent:61})];
  html=panel.tariffSlotTargetsHtml();assert.match(html,/Wyliczony cel SoC: 80%/);assert.match(html,/Rzeczywisty SoC: 61%/);assert.match(html,/Cel planu zapisany wcześniej; brak projekcji/);assert.doesNotMatch(html,/historia HA|slot-actual|Wyliczony SoC: 80%/);
  panel.payload.data.plan.tariff_slot_targets[0].charge_target_soc_percent=null;
  html=panel.tariffSlotTargetsHtml();assert.match(html,/Wyliczony SoC: brak danych/);
});

test("retained CT fault explains the rejected phase even after readings recover",()=>{
  const {panel}=fixture();telemetryData(panel,[telemetryRow({valid:true,reason:null,age_seconds:1})]);
  panel.payload.data.inputs.last_telemetry_fault={at:new Date(NOW).toISOString(),kind:"runtime",blocks_control:true,issues:[
    {source:"ct_balance",reason:"invalid",ct_detail:{code:"negative_outside_load_check_ct_direction",
      phase:"L1",ct_w:0,grid_w:500,difference_w:-500}}
  ]};
  panel.render();
  assert.match(panel.shadowRoot.innerHTML,/Zero Export To CT — bilans odrzucony \(L1\).*CT 0 W, GRID 500 W/);
  assert.match(panel.shadowRoot.innerHTML,/Różnica -500 W poniżej progu/);
  assert.match(panel.shadowRoot.innerHTML,/Wykryto[\s\S]*10\.11\.2026, 22:00:00/);
  assert.match(panel.shadowRoot.innerHTML,/Krytyczny dla sterowania/);
  assert.match(panel.shadowRoot.innerHTML,/Wcześniejsza kontrola/);
  Object.assign(panel.payload.data.inputs,{telemetry_valid:false,telemetry_issues:[
    {source:"ct_balance",reason:"invalid"}
  ]});
  panel.payload.mode="active";
  assert.match(panel.telemetryDiagnosticsHtml(),/Problem aktywny · EMS nie zezwala na zwykłe doładowanie/);
  assert.doesNotMatch(panel.shadowRoot.innerHTML,/negative_outside_load_check_ct_direction|ct balance/);
});

test("staggered CT phase comparison is diagnostic only when independent meter sums validate",()=>{
  const {panel}=fixture();telemetryData(panel,[telemetryRow({valid:true,reason:null,age_seconds:1})]);
  const issue={source:"ct_balance",reason:"time_skew",ct_detail:{code:"ct_phase_reports_asynchronous",
    phase:"L1",ct_w:2600,grid_w:3200,difference_w:-600,seconds:6,total_ct_w:7800,total_grid_w:7760}};
  Object.assign(panel.payload.data.inputs,{telemetry_valid:true,soc_valid:true,bms_valid:true,telemetry_issues:[issue],
    last_telemetry_fault:{at:new Date(NOW).toISOString(),kind:"runtime",blocks_control:false,issues:[issue]}});
  panel.payload.mode="active";
  const html=panel.telemetryDiagnosticsHtml();
  assert.match(html,/odczyty faz z różnych chwil \(L1, odstęp 6 s\)/);
  assert.match(html,/Sumy pozostają zgodne: CT 7[\s\u00a0]?800 W, GRID 7[\s\u00a0]?760 W/);
  assert.match(html,/Ostrzeżenie diagnostyczne/);
  assert.match(html,/Ten wpis nie blokuje regulacji ładowania/);
  assert.doesNotMatch(html,/bilans odrzucony|Krytyczny dla sterowania/);
});

test("TOP BALANCE shows preparation and distinguishes the HA command from inverter readback",()=>{
  const {panel}=fixture();
  const html=phase=>panel.topBalanceHtml({balancing:true,restoring:false,balanceTarget:100,
    balanceVoltage:56.2,balanceEndCurrent:2.5,
    active:true,fresh:true,control:{top_balance_phase:phase}});
  assert.match(html("waiting_for_zero"),/Oczekiwanie na 0 A/);
  assert.match(html("current_requested"),/Polecenie przyjęte przez HA/);
  assert.match(html("current_requested"),/czeka na odczyt nowej nastawy falownika/);
  assert.match(html("waiting_for_headroom"),/Brak dostępnego prądu/);
  assert.match(html("charging_allowed"),/Falownik zgłasza dodatnią nastawę/);
  assert.match(html("voltage_stopping"),/czeka na odczyt 0 A/);
  assert.match(html("voltage_limit"),/poniżej 56,2 V/);
  assert.match(html("waiting_for_taper"),/poniżej 2,5 A/);
  const archived=panel.topBalanceHtml({active:true,fresh:true,completed:true});
  assert.match(archived,/class="info-success"><span>Stan<\/span><b>Wyrównywanie zakończone/);
  assert.doesNotMatch(archived,/Koniec ostatniej sesji/);
  const endedAt="2026-11-10T16:12:34Z";
  const result=panel.topBalanceHtml({active:true,fresh:true,completed:true,endedAt});
  assert.match(result,/Koniec ostatniej sesji/);
  assert.match(result,/<time datetime="2026-11-10T16:12:34Z">[^<]*17:12:34<\/time>/);
});

test("TOP BALANCE shows the live pending request before readings and allows cancellation after reload",()=>{
  const {panel}=fixture();
  panel.payload.data.top_balance_request={target:100,waiting_for:["poprawne pomiary","odczyt prądu modułu 1 w A"],
    issues:[{source:"voltage",reason:"stale"}]};
  const html=panel.topBalanceHtml({active:true,fresh:false,balanceModules:["sensor.module"]});
  assert.match(html,/id="top-balance"[^>]*>Anuluj oczekiwanie/);
  assert.doesNotMatch(html,/id="top-balance"[^>]*disabled|Wyrównywanie zakończone/);
  assert.match(html,/data-severity="info".*Przyjęto polecenie TOP BALANCE.*modułu 1.*napięcie baterii.*nowy raport.*Stan wyrównywania/);
  assert.match(html,/id="top-balance-target"[^>]*disabled/);
});

test("TOP BALANCE uses shared readout rows and header controls in every module editor state",()=>{
  const {panel}=fixture();
  const entity="sensor.first_module_current",opts={active:true,fresh:true,balanceModules:[entity]};
  const html=panel.topBalanceHtml(opts);
  assert.match(html,/<div class="ems-section-heading"><h2>TOP BALANCE - Wyrównywanie ogniw<\/h2><div class="ems-section-actions"><button id="top-balance"[^>]*>Uruchom wyrównywanie<\/button><\/div><\/div>/);
  assert.doesNotMatch(html,/<button id="top-balance"[^>]*disabled/);
  assert.match(html,/<li class="info-read balance-module-row">.*data-module-edit="sensor.first_module_current".*data-module-delete="sensor.first_module_current".*<\/li>/);
  assert.match(html,/<label class="balance-heading balance-editor-label" for="top-balance-modules">Nowa encja prądu<\/label>/);
  assert.match(html,/<h3 class="balance-heading">Nastawy wyrównywania<\/h3><div class="actions balance-settings">/);
  assert.match(panel.topBalanceHtml({...opts,balanceModules:[]}),/<button id="top-balance"[^>]*disabled/);
  assert.match(panel.topBalanceHtml({...opts,balanceModules:[]}),/<li class="info-read">Dodaj po jednej encji/);
  assert.match(panel.topBalanceHtml({...opts,balancing:true}),/<button id="top-balance"[^>]*>Zakończ wyrównywanie<\/button>/);
  assert.match(panel.topBalanceHtml({...opts,restoring:true}),/<button id="top-balance"[^>]*disabled[^>]*>Przywracanie nastaw…/);
  panel.drafts.topBalanceModule={original:entity,value:entity};
  const edit=panel.topBalanceHtml(opts);
  assert.match(edit,/Edytowana encja<\/label>/);
  assert.match(edit,/<li class="info-read balance-module-row"><input id="top-balance-modules"[^>]*value="sensor.first_module_current"[^>]*>.*Zapisz zmianę.*Anuluj<\/button><\/div><\/li>/);
});

test("TOP BALANCE keeps the edited voltage on refresh and prefers the active session ceiling",()=>{
  const {panel}=fixture();
  const field=panel.shadowRoot.getElementById("top-balance-voltage");
  assert.match(panel.shadowRoot.innerHTML,/id="top-balance-voltage"[^>]+value="56"/);
  field.value="54.8";
  field.events.input();
  panel.shadowRoot.activeElement=Object.assign(field,{matches:selector=>selector.includes("input[data-top-balance-field]")});
  panel.render();
  assert.equal(panel.shadowRoot.getElementById("top-balance-voltage"),field);
  panel.shadowRoot.activeElement=null;
  panel.render();
  assert.match(panel.shadowRoot.innerHTML,/id="top-balance-voltage"[^>]+value="54\.8"/);
  panel.payload.data.top_balance={enabled:true,max_voltage_v:54.6};
  panel.render();
  assert.match(panel.shadowRoot.innerHTML,/id="top-balance-voltage"[^>]+value="54\.6"[^>]+disabled/);
});

test("observation displays fresh native readings when one phase fails the control check",()=>{
  const {panel,calls}=fixture();
  Object.assign(panel.payload.data.inputs,{telemetry_valid:false,topology:"load_only",
    grid_power:10,grid_port_power:10,load_power:247,raw_load_power:247,
    load_l3_power:null,raw_load_l3_power:null,battery_power:325,current_a:0});
  panel.render();
  assert.equal(panel.topologyKw("grid_power"),.01);
  assert.equal(panel.topologyKw("load_power"),.247);
  assert.equal(panel.kw("raw_load_l3_power"),null);
  assert.equal(panel.kw("battery_power"),.325);
  assert.equal(panel.measurement("current_a"),0);
  assert.match(topologySection(panel),/Część pomiarów wymaga sprawdzenia/);
  assert.match(panel.currentStatusText(),/Tryb obserwacji/);
  assert.equal(calls.length,0);
  panel.payload.data.updated_at=new Date(NOW-30001).toISOString();
  assert.equal(panel.topologyKw("grid_power"),null);
  assert.equal(panel.measurement("current_a"),null);
});

test("model chart stops at the last covered tariff period and places SoC at interval end",()=>{
  const {panel}=fixture();
  const stamp=hour=>new Date(Date.UTC(2026,10,29,hour)).toISOString();
  const rows=[19,20,21,22].map((end,index)=>({timestamp:stamp(end-1),end:stamp(end),soc_percent:60-index*10}));
  const plan={quality:"valid",targets:{peak:{deadline:stamp(15),protected_until:stamp(20),soc_percent:95},
    temporary:{deadline:stamp(21),protected_until:stamp(23),soc_percent:45,virtual_checkpoint:true}}};
  const result=panel.modelChartWindow(plan,rows);
  assert.equal(result.limited,true);
  assert.deepEqual(Array.from(result.points,row=>row.timestamp),[stamp(19),stamp(20)]);
  assert.equal(rows[0].timestamp,stamp(18));
  assert.match(panel.modelChartHtml(result.points,25,result.limited),/29\.11, 21:00[\s\S]*Wykres pokazuje przewidywany poziom naładowania magazynu w najbliższych godzinach./);
  assert.equal(panel.modelChartWindow({quality:"valid",targets:{}},rows).points.length,4);
});

test("observation displays individually validated charging readbacks without a derived current budget",()=>{
  const {panel}=fixture();
  Object.assign(panel.payload.data.inputs,{telemetry_valid:false,bms_valid:false,grid_charge_limit_valid:false,
    telemetry_details:[
      telemetryRow({source:"max_charge_current_number",valid:true,value:140,unit:"A"}),
      telemetryRow({source:"bms_charge_current",valid:true,value:228,unit:"A"}),
      telemetryRow({source:"grid_current_number",valid:false,value:80,unit:"A"})
    ]});
  const html=panel.observationChargeReadingsHtml();
  assert.match(html,/Maksymalny prąd ustawiony w Deye[\s\S]*140 A/);
  assert.match(html,/Limit zgłoszony przez BMS[\s\S]*228 A/);
  assert.doesNotMatch(html,/80 A|Dostępny prąd/);
  panel.render();
  assert.match(panel.shadowRoot.innerHTML,/Odczyty źródłowe w obserwacji/);
  assert.match(panel.shadowRoot.innerHTML,/Maksymalny prąd ustawiony w Deye<\/span><strong>[\s\S]*?140<small>A<\/small>/);
  panel.payload.mode="active";
  assert.equal(panel.observationChargeReadingsHtml(),"");
  panel.payload.mode="shadow";
  panel.payload.data.updated_at=new Date(NOW-30001).toISOString();
  assert.equal(panel.observationChargeReadingsHtml(),"");
});

test("the retired tariff notice is discarded from legacy text and specific notes are retained",()=>{
  const {panel}=fixture();
  const retired="Wybranie profilu EMS nie zmienia umowy ani systemu opustów. Potwierdź grupę i zegar licznika z własną umową.";
  assert.equal(panel.tariffNoticeText(retired),"");
  assert.equal(panel.tariffNoticeText(retired+" Niższa opłata zależy od przyrostu zużycia."),"Niższa opłata zależy od przyrostu zużycia.");
});

test("extra loads show live readings, unavailable readings as zero, and Polish forecast status",()=>{
  const {panel}=fixture();
  panel.payload.effective_loads=[{id:"test-load",name:"Odbiornik",energy_entity:"sensor.energy",power_entity:"sensor.power",enabled:true}];
  panel._hass.states={...panel._hass.states,
    "sensor.energy":{state:"42.5",attributes:{unit_of_measurement:"kWh"}},
    "sensor.power":{state:"unavailable",attributes:{unit_of_measurement:"W"}},
  };
  const html=panel.loadsHtml();
  assert.match(html,/42,5 kWh/);
  assert.match(html,/0 W/);
  assert.match(html,/W prognozie SoC/);
});


test("the next calendar date is independent of the PV report, drafts and winter weight",()=>{
  const {panel}=fixture();
  panel.payload.history_entities={season_next_period:"sensor.next",season_next_date:"sensor.next_day"};
  panel.payload.season_calendar={dates:{winter:"11-15",spring:"02-15",summer:"04-01",autumn:"10-01"},
    period:"winter",next_period:"spring",next_date:"2027-02-08",winter_percent:100,control_enabled:true,
    adaptation:{nominal:"Zima · 15.11.2026",effective:"15.11.2026",shift:0}};
  panel.drafts.seasonDates={spring:"02-19"};
  const html=panel.seasonSettingsHtml();
  assert.match(html,/Teraz[\s\S]*Zima[\s\S]*Następny okres[\s\S]*sensor.next"[^>]*>Wiosna[\s\S]*sensor.next_day"[^>]*>8 lutego 2027/);
  assert.match(html,/Daty bazowe[\s\S]*15 lutego/);
  assert.match(html,/Bez przesunięcia/);
  assert.doesNotMatch(html,/19 lutego|id="season-editor" hidden/);
  const old=panel.seasonOverviewHtml({period:"spring",control_enabled:true,winter_percent:100});
  assert.match(old,/Wiosna[\s\S]*100%/);
  assert.doesNotMatch(old,/undefined|NaN|Invalid Date/);
});

test("season settings distinguish the current period and winter reserve with individual histories",()=>{
  const {panel}=fixture();
  panel.payload.season_calendar={dates:{autumn:"10-01",winter:"11-15",spring:"02-15",summer:"04-01"},period:"winter",control_enabled:true,winter_percent:100};
  panel.payload.history_entities={season_period:"sensor.period",winter_percent:"sensor.winter",season_start_winter:"sensor.begin"};
  const form=panel.seasonSettingsHtml();
  assert.match(form,/Teraz[\s\S]*Zima[\s\S]*Daty bazowe[\s\S]*15 listopada/);
  assert.match(form,/id="season-editor" hidden/);
  assert.doesNotMatch(form,/Początek wiosny|Daty początku zimy i wiosny/);
  assert.match(form,/data-season-month="autumn"[\s\S]*?value="10" selected>Październik/);
  assert.match(form,/data-season-day="winter"[^>]*>(?:(?!<\/select>)[\s\S])*?value="15" selected/);
  assert.match(form,/data-season-day="spring"[^>]*>(?:(?!<\/select>)[\s\S])*?value="15" selected/);
  assert.match(form,/data-season-month="winter"[\s\S]*?value="11" selected>Listopad/);
  assert.match(form,/data-season-month="spring"[\s\S]*?value="02" selected>Luty/);
  assert.match(form,/data-season-month="summer"[\s\S]*?value="04" selected>Kwiecień/);
  assert.match(panel.seasonStatusHtml(),/data-message-row="season"[\s\S]*Okres EMS[\s\S]*data-severity="info"[\s\S]*Zima/);
  assert.match(form,/data-history-entity="sensor.begin"/);
  assert.match(panel.seasonStatusHtml(),/data-history-entity="sensor.period"/);
  assert.match(panel.seasonStatusHtml(),/data-history-entity="sensor.winter"[^>]*>100%/);
  panel.payload.season_calendar.period="spring";
  panel.payload.season_calendar.winter_percent=50;
  assert.match(panel.seasonStatusHtml(),/Wiosna[\s\S]*50%/);
  panel.payload.season_calendar.winter_percent=0;
  assert.match(panel.seasonStatusHtml(),/>0%/);
  delete panel.payload.season_calendar.winter_percent;
  assert.match(panel.seasonStatusHtml(),/Oczekiwanie na dane o sterowaniu/);
});


test("season archive retention settings save both bounded windows without a control command",async()=>{
  const {panel,calls}=fixture();
  panel.payload.season_calendar={dates:{autumn:"10-01",winter:"11-15",spring:"02-15",summer:"04-01"},
    period:"winter",control_enabled:true,winter_percent:100,retention:{measurements:42,forecasts:21},archive_date:"2026-11-10"};
  panel.render();
  const inputs=panel.shadowRoot.querySelectorAll("[data-season-retention]");
  assert.equal(inputs.length,2);
  assert.equal(inputs[0].attrs.min,"21");assert.equal(inputs[0].attrs.max,"42");
  assert.equal(inputs[1].attrs.min,"3");assert.equal(inputs[1].attrs.max,"21");
  inputs[0].value="28";inputs[0].events.input();
  inputs[1].value="14";inputs[1].events.input();
  assert.equal(panel.shadowRoot.getElementById("season-retention-save").disabled,false);
  panel._hass.callWS=async m=>{calls.push(m);return {...panel.payload,season_calendar:{...panel.payload.season_calendar,retention:m.season_retention}};};
  panel.shadowRoot.getElementById("season-retention-save").events.click();await flush();
  assert.equal(calls.at(-1).command,"season_retention");
  assert.equal(calls.at(-1).season_retention.measurements,28);
  assert.equal(calls.at(-1).season_retention.forecasts,14);
  assert.match(panel.shadowRoot.innerHTML,/28 dni pomiarów · 14 dni prognoz/);
  panel.payload.season_calendar.archive_recording="excluded";panel.render();
  assert.match(panel.shadowRoot.innerHTML,/Recorder nie zapisuje encji archiwum PV/);
});

test("the compact summary and relocated engine diagnostics are rendered in both panel modes",()=>{
  for(const embedded of [false,true]){
    const {panel}=fixture([],NOW,embedded);
    const html=panel.shadowRoot.innerHTML;
    assert.equal((html.match(/<div class="ems-engine-overview gaszu-summary-details">/g)||[]).length,1);
    const overview=html.split('<div class="ems-engine-overview gaszu-summary-details">')[1].split('</section></div>')[0];
    const diagnostics=html.split('<div class="ems-engine-diagnostics">')[1].split('</section></div>')[0];
    for(const heading of ["Plan i taryfa","Regulacja prądu"])assert.ok(overview.includes("<h2>"+heading+"</h2>"),heading);
    for(const heading of ["Silnik i zabezpieczenia","Plan EMS","Polecenie i odczyt nastawy"])assert.ok(diagnostics.includes("<h2>"+heading+"</h2>"),heading);
    for(const label of ["Stan planu","Obliczony o","Źródło celu SoC","Najwcześniejsza zmiana prądu"]){
      assert.ok(diagnostics.includes(label),label);
      assert.ok(!overview.includes(label),label);
    }
    assert.ok(!overview.includes("Automatyczny limit Deye"));
    assert.ok(html.indexOf('<div class="ems-engine-overview gaszu-summary-details">')<html.indexOf('id="ems-meters"'));
  }
});


test("summary displays the saved tariff and prioritizes measured charging current",()=>{
  for(const embedded of [false,true]){
    const {panel,advance}=fixture([],NOW,embedded);
    const section=name=>panel.shadowRoot.innerHTML.split('aria-label="'+name+'">')[1].split('</ul>')[0];
    const calendar={profile_id:"tauron_g13",operator_label:"TAURON Dystrybucja",tariff:"G13",current_zone:"off_peak"};
    panel.payload.options.tariff_calendar=calendar;
    panel.payload.data.control.target_source="own_plan";
    panel.tariffSelection="G12w";
    panel.render();
    assert.match(section("Plan i taryfa"),/<span>Taryfa<\/span>[\s\S]*?TAURON Dystrybucja · G13/);
    assert.doesNotMatch(section("Plan i taryfa"),/Źródło bieżącego celu|bieżący plan|G12w/);
    const current=section("Regulacja prądu");
    assert.match(current,/^<li class="info-read"><span>Zmierzony prąd ładowania<\/span>/);
    assert.ok(current.indexOf("Żądany prąd ładowania")<current.indexOf("Dostępny prąd ładowania"));
    calendar.tariff="G12w";
    panel.render();
    assert.match(section("Plan i taryfa"),/TAURON Dystrybucja · G12w/);
    panel.payload.options.tariff_calendar={profile_id:"legacy_g13",tariff:"legacy_g13",label:"Dotychczasowy harmonogram EMS G13"};
    panel.render();
    assert.match(section("Plan i taryfa"),/Dotychczasowy harmonogram EMS G13/);
    assert.doesNotMatch(section("Plan i taryfa"),/legacy_g13/);
    panel.payload.options.tariff_calendar={issue:"invalid_tariff_configuration"};
    panel.render();
    assert.match(section("Plan i taryfa"),/<span>Taryfa<\/span><b>Taryfa niepotwierdzona<\/b>/);
    panel.payload.options.tariff_calendar=calendar;
    advance(300000);
    panel.render();
    assert.match(section("Plan i taryfa"),/<span>Taryfa<\/span><b>Brak bieżącego odczytu taryfy<\/b>/);
  }
});

test("manual start waiting and reconciliation are not displayed as established active regulation",()=>{
  const {panel}=fixture();
  panel.payload.mode="active";
  panel.payload.data.startup_control_issue="stale";
  assert.match(panel.modeControlsHtml(),/status-info.*Oczekiwanie na pomiary.*Zatrzymaj i obserwuj/);
  delete panel.payload.data.startup_control_issue;
  panel.payload.data.control.runtime_reason="waiting_tou_clock_repair_readback";
  assert.match(panel.modeControlsHtml(),/status-info.*Uzgadnianie nastaw/);
  assert.match(panel.currentStatusText("waiting_tou_clock_repair_readback"),/Uzgadnianie kolejności/);
  panel.payload.data.control.runtime_reason="charging";
  assert.match(panel.modeControlsHtml(),/status-good.*Sterowanie aktywne/);
});

test("an unresolved plan problem appears in the shared top message row and clears upon recovery",()=>{
  const {panel,advance}=fixture();
  const data=panel.payload.data;
  const healthy={...data.plan};
  assert.doesNotMatch(panel.runtimeMessagesHtml(),/data-runtime-plan/);
  data.planning=true;
  assert.doesNotMatch(panel.runtimeMessagesHtml(),/data-runtime-plan/);
  data.plan={status:"fallback",quality:"invalid",source:"own_conservative_fallback",reason:"incomplete_24h_forecast"};
  assert.match(panel.runtimeMessagesHtml(),/data-message-row="important"[\s\S]*?data-runtime-plan="true"[\s\S]*?planu zachowawczego[\s\S]*?24 godziny/);
  advance(12000); // Not an expiring toast: a genuinely unresolved fault stays visible.
  data.updated_at=new Date(NOW+12000).toISOString();
  assert.match(panel.runtimeMessagesHtml(),/data-runtime-plan="true"/);
  data.plan={...healthy,status:"unreachable"};
  assert.match(panel.runtimeMessagesHtml(),/data-runtime-plan="true"[\s\S]*?ryzyko niedoboru energii lub mocy/);
  data.plan=healthy;data.waiting_for_plan_inputs=true;
  assert.match(panel.runtimeMessagesHtml(),/poprawne dane potrzebne do obliczenia planu/);
  data.waiting_for_plan_inputs=false;data.planning=false;
  assert.doesNotMatch(panel.runtimeMessagesHtml(),/data-runtime-plan/);
  data.plan={status:"fallback",quality:"invalid"};advance(300000);
  assert.doesNotMatch(panel.runtimeMessagesHtml(),/data-runtime-plan/);
  assert.match(panel.runtimeMessagesHtml(),/Brak aktualnego odczytu silnika/);
});

test("fully recovered startup incidents disappear and runtime incidents move to expandable history",()=>{
  const {panel}=fixture();
  telemetryData(panel,[telemetryRow({valid:true,reason:null,age_seconds:1})]);
  const inputs=panel.payload.data.inputs;
  Object.assign(inputs,{soc_valid:true,bms_valid:true,telemetry_issues:[],last_telemetry_fault:{
    at:new Date(NOW-180000).toISOString(),kind:"startup",blocks_control:true,
    issues:[{source:"battery_power",reason:"invalid"}]}});
  const old=/Ostatnio wykryty problem pomiarów/;
  assert.doesNotMatch(panel.telemetryDiagnosticsHtml(),old);
  for(const key of ["telemetry_valid","soc_valid","bms_valid"]){
    inputs[key]=false;
    assert.match(panel.telemetryDiagnosticsHtml(),old);
    inputs[key]=true;
  }
  inputs.telemetry_issues=inputs.last_telemetry_fault.issues;
  assert.match(panel.telemetryDiagnosticsHtml(),old);
  inputs.telemetry_issues=[];
  inputs.last_telemetry_fault.kind="runtime";
  assert.doesNotMatch(panel.telemetryDiagnosticsHtml(),old);
  assert.match(panel.telemetryDiagnosticsHtml(),/Historia ostatniego problemu pomiarów/);
  panel.render();
  panel.shadowRoot.getElementById("telemetry-fault-toggle").events.click();
  assert.match(panel.telemetryDiagnosticsHtml(),old);
  assert.match(panel.telemetryDiagnosticsHtml(),/Ten wpis nie blokuje obecnie sterowania/);
  panel.shadowRoot.getElementById("telemetry-fault-toggle").events.click();
  assert.doesNotMatch(panel.telemetryDiagnosticsHtml(),old);
  inputs.telemetry_issues=inputs.last_telemetry_fault.issues;
  assert.match(panel.telemetryDiagnosticsHtml(),old);
  assert.doesNotMatch(panel.telemetryDiagnosticsHtml(),/telemetry-fault-toggle/);
});

test("old PV zero is dated and distinct from live power and absent data",()=>{
  const {panel}=fixture();
  panel.payload.sources={pv_power:"sensor.demo_pv_power"};
  const view=panel.payload.data.pv_observation={actual_kw:null,last_kw:0,last_at:new Date(NOW-180000).toISOString()};
  const historical=panel.pvMetricsHtml();
  assert.match(historical,/PV · ostatni pomiar/);
  assert.match(historical,/sensor.demo_pv_power.*0 <small>kW.*10\.11\.2026/);
  assert.doesNotMatch(historical,/Produkcja PV teraz/);
  view.last_at="bad";
  assert.match(panel.pvMetricsHtml(),/Produkcja PV teraz.*Brak danych/);
  view.actual_kw=0;
  assert.match(panel.pvMetricsHtml(),/Produkcja PV teraz.*0 <small>kW/);
});

test("adaptive date and PV evidence open separate history entities and never replace missing readings with zero",()=>{
  const {panel}=fixture();
  const data={nominal:"Lato · 01.04.2027",effective:"18.03.2027",shift:-14,evaluated:"2027-03-18",
    previous_kwh:12.4,recent_kwh:19.6,reference_kwh:20,trend_percent:36,complete_days:41,
    forecast_kwh:null,forecast_days:0,forward_percent:null,status:"Termin zablokowany na czas przejścia."};
  panel.payload.history_entities=Object.fromEntries(Object.keys(data).map(k=>["season_"+k,"sensor.test_"+k]));
  const html=panel.adaptationHtml(data);
  for(const key of Object.keys(data))assert.ok(html.includes('data-history-entity="sensor.test_'+key+'"'));
  assert.match(html,/18\.03\.2027/);
  assert.match(html,/14 dni wcześniej/);
  assert.match(html,/data-severity="info"/);
  assert.match(html,/<h3[^>]*>Korekta terminu na podstawie PV<\/h3>/);
  assert.match(html,/<div id="season-evidence" role="region"[^>]*><h3[^>]*>Analiza produkcji i prognozy PV<\/h3>/);
  assert.doesNotMatch(html,/<details|<summary|Produkcja i prognoza PV mogą przesunąć/);
  assert.match(panel.adaptationHtml({...data,status:"Brak pełnej prognozy. Decyzja na podstawie historii produkcji PV. Poza okresem oceny najbliższej zmiany."}),/Mniej niż 2 kolejne pełne dni prognozy PV.*Poza okresem oceny/);
  assert.match(html,/test_forecast_kwh"[^>]+>Potrzebne 2 pełne dni prognozy/);
  assert.doesNotMatch(panel.adaptationHtml({...data,status:"unknown_reason"}),/unknown_reason/);
  assert.equal(panel.adaptationHtml(null),"");
});

test("season archive graph preserves zero, missing totals, forecast vintage and completeness",()=>{
  const {panel}=fixture();
  const archive={days:[{date:"2026-11-08",actual_kwh:null,p50_kwh:7,p10_kwh:2},{date:"2026-11-09",actual_kwh:0,p50_kwh:null,p10_kwh:null}],actual_days:1,forecast_days:1,p10_days:1,matched_days:0};
  const graph=panel.seasonArchiveChartHtml(archive);
  assert.match(graph,/season-bar actual zero/);
  assert.match(graph,/season-bar missing/);
  assert.match(graph,/P50: 7/);
  assert.match(graph,/Uzysk: brak danych/);
  assert.match(graph,/id="season-chart-readout"/);
  assert.doesNotMatch(graph,/NaN|undefined/);
  const html=panel.seasonArchiveCompletenessHtml({archive_display:archive,retention:{measurements:42,forecasts:21}});
  assert.match(html,/1 \/ 42 dni/);
  assert.match(html,/0 \/ 21 dni/);
  assert.match(panel.seasonArchiveCompletenessHtml({}),/oczekiwanie na pierwszy odczyt/);
  assert.match(panel.seasonArchiveChartHtml({days:[]}),/Brak pełnych dni/);
});

test("flow chart preserves hourly histories, missing values, units and different scales",()=>{
  const {panel}=fixture();
  const data=Array.from({length:48},(_,i)=>({timestamp:new Date(NOW+i*1800000).toISOString(),
    pv_kw:i===2?null:2,load_kw:3,grid_import_kw:0,soc_percent:74}));
  panel.payload.history_entities={forecast_1_pv_kw:"sensor.pv_1",forecast_23_timestamp:"sensor.hour_last",
    forecast_0_soc_percent:"sensor.level_0",forecast_0_grid_import_kw:"sensor.import_0"};
  const html=panel.flowChartHtml(data);
  assert.match(html,/<h2>Prognozowane przepływy energii · 24 h<\/h2>/);
  assert.equal((html.match(/data-flow-hour=/g)||[]).length,24);
  assert.equal((html.match(/<path /g)||[]).length,4);
  assert.match(html,/data-history-entity="sensor.pv_1"[^>]+><span class="flow-missing">Brak prognozy dla tej godziny/);
  assert.match(html,/sensor.hour_last/);
  assert.match(html,/data-history-entity="sensor.level_0"[^>]+>74%/);
  assert.match(html,/data-history-entity="sensor.import_0"[^>]+>0 kW/);
  assert.doesNotMatch(html,/<table|NaN|undefined/);
  assert.doesNotMatch(panel.flowChartHtml([]),/data-flow-hour|<svg/);
  assert.match(html,/data-flow-key="soc_percent" style="border-color:#40ce91;border-style:dashed"/);
  assert.match(html,/data-flow-series="soc_percent"[^>]+stroke="#40ce91"[^>]+stroke-dasharray="7 4"/);
  const incomplete=[{...data[0],pv_kw:null},...data.slice(1)];
  assert.match(panel.flowChartHtml(incomplete),/Brak prognozy dla tej godziny/);
});
test("physical TOU clock label follows the supplied tariff, independent of the EMS season",()=>{
  const {panel}=fixture();
  panel.payload.history_entities={tou_period:"sensor.tou_period"};
  panel.payload.season_calendar={period:"winter"};
  panel.payload.options.physical_tou={valid:true,clock_template:"stable_tauron",template_season:"summer",
    rows:Array.from({length:6},(_,i)=>({slot:i+1,time:String(i*4).padStart(2,"0")+":00:00",zone:"low",tier:0,grid_charge_allowed:true}))};
  assert.match(panel.physicalTariffHtml(),/sensor.tou_period"[^>]*>Godziny letnie/);
  delete panel.payload.options.physical_tou.template_season;
  assert.doesNotMatch(panel.physicalTariffHtml(),/Godziny zimowe|Godziny letnie/);
});
test("historical inverter discrepancies stay separate from live readings",()=>{
  const {panel}=fixture();
  const data=panel.payload.data;
  const row={at:new Date(NOW).toISOString(),reason_code:"hardware_mode_mismatch"};
  data.charge_stop_events=[row];
  assert.match(panel.chargeStopsHtml(),/Brak szczegółów trybów/);
  row.mode_issues=["Load First <old>"];
  data.current_mode_issues=["Time of Use"];
  assert.match(panel.chargeStopsHtml(),/Load First &lt;old&gt;.*Time of Use/s);
  data.current_mode_issues=[];
  assert.match(panel.chargeStopsHtml(),/Load First.*Zgodne z konfiguracją EMS/s);
  panel.snapshotFresh=()=>false;
  assert.match(panel.chargeStopsHtml(),/Brak aktualnych danych/);
  assert.doesNotMatch(panel.chargeStopsHtml(),/Zgodne z konfiguracją EMS/);
});

test("summer planning is visibly a simulation, never a hardware claim, and stale plans are not presented",()=>{
  const {panel,advance}=fixture();
  panel.payload.season_calendar={period:"summer",winter_percent:0};
  panel.payload.options.summer_morning_soc_percent=40;
  panel.payload.data.inputs.effective_min_soc_percent=50;
  panel.payload.data.plan.summer_strategy={mode:"simulation",status:"ready",generated_at:new Date(NOW).toISOString(),
    morning_deadline:new Date(NOW+7200000).toISOString(),p10:{morning_soc_percent:50,import_kwh:0},
    p50:{morning_soc_percent:60,import_kwh:0,export_kwh:45,curtailed_kwh:25},baseline_p50:{export_kwh:40,curtailed_kwh:30}};
  const html=panel.summerStrategyHtml();
  assert.match(html,/Prognoza podziału PV/);
  assert.doesNotMatch(html,/Letni podział PV: regulacja aktywna/);
  panel.payload.mode="active";
  panel.payload.data.summer_control={status:"active",baseline_a:120,requested_a:17,read_a:17};
  assert.match(panel.summerStrategyHtml(),/Letni podział PV: regulacja aktywna/);
  assert.match(panel.summerControlHtml(),/Pierwotny limit baterii<\/span><b>120 A/);
  assert.match(html,/Cel przed produkcją PV<\/span><b>40%/);
  assert.match(html,/Cel z uwzględnieniem rezerwy<\/span><b>50%/);
  assert.match(html,/Eksport P50: zwykły \/ letni<\/span><b>40 kWh \/ 45 kWh/);
  advance(360000);
  assert.match(panel.summerStrategyHtml(),/Oczekiwanie na aktualną prognozę letnią/);
  assert.doesNotMatch(panel.summerStrategyHtml(),/45 kWh/);
  panel.payload.season_calendar.period="winter";
  assert.equal(panel.summerStrategyHtml(),"");
});

test("plan warning distinguishes reachable SoC from protected energy risk",()=>{
  const {panel}=fixture();const plan=panel.payload.data.plan;
  Object.assign(plan,{status:"unreachable",targets:{night:{soc_percent:95,projected_p10_deadline_soc_percent:95,unreachable:true,grid_charge_allowed:true}},p10:{protected_import_kwh:2.4,grid_limit_excess_kwh:0}});
  assert.match(panel.planNoticeHtml(),/pobór z sieci w chronionej strefie: 2,4 kWh/);
  assert.doesNotMatch(panel.planNoticeHtml(),/cel.*nie zostać osiągnięty/i);
  plan.targets.night.projected_p10_deadline_soc_percent=91;
  assert.match(panel.planNoticeHtml(),/Ostrożna prognoza \(P10\): 91% SoC przy celu 95%/);
  Object.assign(plan.targets.night,{deadline:"2027-01-01T15:00:00Z",soc_percent:85,projected_p10_deadline_soc_percent:73.5});
  const warning=panel.planNoticeHtml();
  assert.match(warning,/Ostrożna prognoza \(P10\) na 01\.01, godz\. 16:00: 73,5% SoC przy celu 85%/);
  assert.equal(warning.match(/P10/g).length,1);
  assert.match(warning,/warning/);
  assert.match(warning,/pobór z sieci/);
});
test("historical charge stops have the current notice design without becoming live alarms",()=>{
  const {panel}=fixture();
  const base={at:new Date(NOW-1000).toISOString(),outcome:"accepted"};
  const show=(reason_code,reason,outcome="accepted")=>{
    panel.payload.data.charge_stop_events=[{...base,reason_code,reason,outcome}];
    return panel.chargeStopsHtml();
  };
  assert.match(show("telemetry_invalid","Brak poprawnych, świeżych pomiarów"),/<div class="command-attempt" data-stop-event="[^"]+"><h3>Ostatnie zatrzymanie · historia · [^<]+<\/h3>/);
  assert.match(show("target_reached","Cel SoC osiągnięty"),/class="notice ems-message" data-severity="success">[\s\S]*?Gotowe[\s\S]*?Cel SoC osiągnięty/);
  assert.match(show("maximum_soc_reached","Osiągnięto maksymalny SoC"),/data-severity="success"/);
  assert.match(show("telemetry_invalid","Brak poprawnych, świeżych pomiarów"),/data-severity="warning">[\s\S]*?Ostrzeżenie/);
  assert.match(show("target_reached","Cel SoC osiągnięty","uncertain"),/data-severity="warning"/);
  assert.doesNotMatch(show("hardware_mode_mismatch","Tryby falownika wymagają sprawdzenia"),/role="alert"/);
});

test("latest charging stop and historical measurement report remain expanded",()=>{
  const {panel}=fixture();const at=new Date(NOW-600000).toISOString();
  const event={at,reason_code:"telemetry_invalid",reason:"Brak poprawnych, świeżych pomiarów",outcome:"accepted",
    reports:[{source:"voltage",last_reported:new Date(NOW-610000).toISOString(),reason:null,valid:true,value:52,unit:"V"},
      {source:"grid_power",age_seconds:90,reason:"stale",valid:false}]};
  panel.payload.data.charge_stop_events=[event];
  const html=panel.chargeStopsHtml();assert.doesNotMatch(html,/<details|<summary|>Kontrola</);
  assert.match(html,/Wiek pomiaru/);assert.match(html,/Status pomiaru/);assert.match(html,/10 s/);assert.match(html,/Prawidłowy/);assert.match(html,/1,5 min/);assert.match(html,/odczyt starszy od limitu/);
  panel.snapshotFresh=()=>false;assert.match(panel.chargeStopsHtml(),/Czasy pomiarów przy zdarzeniu/);
});
test("only the last valid stop is shown while the original journal and its HA history survive",()=>{
  const {panel}=fixture();
  panel.payload.history_entities={charge_stop_event:"sensor.stops"};
  panel.payload.data.charge_stop_events=[{at:new Date(NOW-5000).toISOString(),reason:"Poprzedni powód"},
    {at:new Date(NOW-1000).toISOString(),reason:"Ostatni powód"},{at:"invalid"}];
  const html=panel.chargeStopsHtml();
  assert.match(html,/Ostatni powód/);
  assert.doesNotMatch(html,/Poprzedni powód/);
  assert.match(html,/data-history-entity="sensor.stops"[^>]+>Historia zatrzymań/);
  assert.equal(panel.payload.data.charge_stop_events.length,3);
});
test("G13 recalculates once per hour and after changes, ignoring empty rates and invalid meters",async()=>{
  const {panel,calls,advance}=fixture();
  const draft={...panel.costInputs,entity:"sensor.import"};
  panel._hass.callWS=async m=>{calls.push(m);return {month:{hours:0},year:{hours:0}};};
  await panel.calculateTariffCost(draft);
  assert.equal(calls.length,0);
  panel.activePanelSection="ems-tariff";
  await panel.calculateTariffCost({...draft,entity:"number.test"});
  await panel.calculateTariffCost({...draft,"G13:low":""});
  assert.equal(calls.length,0);
  panel.tariffCostDraft=draft;
  await panel.calculateTariffCost(draft);
  await panel.calculateTariffCost(draft);
  assert.equal(calls.length,1);
  assert.equal(calls[0].type,"deye_ems/tariff_costs");
  advance(3600000);
  await panel.calculateTariffCost(draft);
  assert.equal(calls.length,2);
  panel.tariffCostDraft={...draft,"G13:low":"0"};
  await panel.calculateTariffCost(panel.tariffCostDraft);
  assert.equal(calls.length,3);
  assert.equal(calls[2].rates.G13.low,0);
});
test("automatic import rechecks topology, source mapping and reported work mode",async()=>{
  const {panel,calls}=fixture();
  panel.activePanelSection="ems-tariff";
  panel.payload.sources.grid_power="sensor.grid_power";
  panel.payload.sources.ct_grid_power="sensor.ct_power";
  const draft={...panel.costInputs,entity:""};
  panel._hass.callWS=async m=>{calls.push(m);return {month:{hours:0},year:{hours:0}};};
  panel.tariffCostsHtml();
  await panel.calculateTariffCost(draft);
  assert.equal(calls.length,1);assert.equal(calls[0].entity,"");
  panel.payload.options.topology="load_with_external_ct";
  panel.tariffCostsHtml();
  await panel.calculateTariffCost(draft);
  assert.equal(calls.length,2);
  panel.payload.sources.ct_grid_power="sensor.other_ct_power";
  panel.tariffCostsHtml();
  await panel.calculateTariffCost(draft);
  assert.equal(calls.length,3);
  panel.payload.data.inputs.inverter_work_mode="Zero Export To Load";
  panel.tariffCostsHtml();
  await panel.calculateTariffCost(draft);
  assert.equal(calls.length,4);
});
test("storage settings omit the retired forecast margin and Deye offset",()=>{
  const {panel}=fixture();
  panel.payload.options.reserve_margin_soc_percent=5;
  panel.render();
  assert.doesNotMatch(panel.shadowRoot.innerHTML,/reserve_margin_soc_percent|o 5 p.p. niżej|Bufor prognozy/);
});

test("timeline always starts at Warsaw midnight",()=>{
  const {panel}=fixture();
  for(const [stamp,from,until] of [
    ...["07:00","15:59","16:00","16:26","23:59"].map(h=>["2026-12-31T"+h+":00+01:00","2026-12-31T00:00:00+01:00","2027-01-01T07:00:00+01:00"]),
    ...["00:00","06:59"].map(h=>["2027-01-01T"+h+":00+01:00","2027-01-01T00:00:00+01:00","2027-01-01T07:00:00+01:00"]),
    ["2026-03-29T04:30:00+02:00","2026-03-29T00:00:00+01:00","2026-03-29T07:00:00+02:00"],
    ["2026-10-25T02:30:00+01:00","2026-10-25T00:00:00+02:00","2026-10-25T07:00:00+01:00"]]){
    const view=panel.tariffPlanWindow(Date.parse(stamp));
    assert.equal(view.start,Date.parse(from));assert.equal(view.end,Date.parse(until));
  }
});

test("plan uses measured power, separates grid permission and links real and predicted SoC independently",()=>{
  const now=Date.parse("2026-12-22T06:30:00+01:00"),{panel}=fixture([],now);
  const iso=delta=>new Date(now+delta*60000).toISOString();
  const data=panel.payload.data;
  data.updated_at=iso(0);panel.payload.sources={soc:"sensor.demo_soc",battery_power:"sensor.demo_power"};
  panel.payload.history_entities={forecast_0_soc_percent:"sensor.demo_prediction"};
  data.plan.generated_at=iso(0);
  data.plan.soc_trace=[{at:iso(-30),soc:60},{at:iso(-15),soc:61}];
  data.plan.rows=[{timestamp:iso(0),end:iso(30),soc_percent:67,grid_charge_kw:1.4}];
  data.control.grid_charge_enabled=true;
  const show=()=>panel.tariffTimelineHtml({},panel.tariffPlanWindow());
  let html=show();
  for(const entity of ["soc","power","prediction"])assert.ok(html.includes('data-history-entity="sensor.demo_'+entity+'"'));
  assert.match(html,/Co było/);assert.match(html,/Co dalej/);
  assert.match(html,/Magazyn się ładuje/);assert.match(html,/67<small>%/);
  assert.doesNotMatch(html,/Ładowanie z sieci ·/);
  data.inputs.grid_port_power=3000;data.pv_observation={actual_kw:0};
  assert.match(show(),/Ładowanie z sieci ·/);
  data.inputs.battery_power=0;assert.match(show(),/Magazyn odpoczywa/);
  data.inputs.battery_power=1400;assert.match(show(),/Magazyn się rozładowuje/);
  data.inputs.battery_power=null;assert.match(show(),/Brak pomiaru mocy/);
  data.inputs.soc_valid=false;data.plan.rows[0].end=iso(31);
  assert.doesNotMatch(show(),/67<small>|62<small>/);
});

test("tariff plan reports measured reserve and utility import in the actual tariff zone",()=>{
  for(const embedded of [false,true]){
    const {panel,advance}=fixture([],NOW,embedded),d=panel.payload.data,o=panel.payload.options;
    const iso=delta=>new Date(NOW+delta).toISOString();
    const row={start:iso(-60000),end:iso(60000),tier:2,zone:"afternoon_peak",grid_charge_allowed:false};
    const calendar={current_interval:row,valid:true,within_validity:true};
    Object.assign(d.inputs,{soc:30,soc_valid:true,telemetry_valid:true,effective_min_soc_percent:30,
      topology:"load_with_external_ct",outside_power_valid:true,battery_power:0,grid_power:2800,grid_port_power:0});
    Object.assign(o,{topology:"load_with_external_ct",effective_min_soc_percent:25});
    panel.payload.sources={soc:"sensor.demo_soc",grid_power:"sensor.demo_port",ct_grid_power:"sensor.demo_ct"};
    panel.payload.history_entities={min_soc_percent:"sensor.demo_reserve"};
    d.control.target_soc=30;
    const show=()=>panel.tariffTimelineHtml(calendar,panel.tariffPlanWindow());
    let html=show();
    assert.match(html,/Magazyn osiągnął dolny próg SoC: .*30%/);
    assert.match(html,/Pobór z sieci \([^)]*\): .*2,8.*kW.*droga strefa · szczyt popołudniowy/);
    assert.match(html,/data-history-entity="sensor.demo_ct"[^>]*>2,8/);
    assert.match(html,/Pobór z sieci \(całe przyłącze\):/);
    assert.match(html,/Pomiar obejmuje całe przyłącze, także odbiorniki między GRID i CT/);
    assert.match(html,/Sam pobór z sieci nie oznacza ładowania magazynu/);
    assert.match(html,/Wykres i sekcja „Co było” pokazują poziom naładowania \(SoC\)/);
    assert.doesNotMatch(html,/Cel ładowania został osiągnięty/);
    // Holiday classification uses tier, not the current TOU permission.
    row.tier=0;row.zone="off_peak";row.reason="holiday:example";
    assert.match(show(),/tania strefa · poza szczytem/);
    row.zone="flat";assert.match(show(),/strefa całodobowa/);assert.doesNotMatch(show(),/tania strefa/);
    calendar.valid=false;assert.match(show(),/strefa niepotwierdzona/);calendar.valid=true;
    row.end=iso(-1);assert.match(show(),/strefa niepotwierdzona/);
    row.end=iso(60000);
    d.inputs.soc=29;assert.match(show(),/SoC poniżej dolnego progu EMS/);
    d.inputs.soc=31;assert.doesNotMatch(show(),/data-tariff-reserve/);assert.match(show(),/Pobór z sieci/);
    d.inputs.soc=30;d.inputs.grid_power=-200;assert.match(show(),/Oddawanie do sieci/);assert.doesNotMatch(show(),/Pobór z sieci \([^)]*\):/);
    d.inputs.grid_power=0;assert.match(show(),/Brak poboru z sieci/);
    d.inputs.grid_power=null;assert.match(show(),/Brak potwierdzonego pomiaru poboru z sieci/);
    d.inputs.grid_power=2800;d.inputs.soc_valid=false;assert.doesNotMatch(show(),/data-tariff-reserve/);
    d.inputs.soc_valid=true;d.inputs.soc=30;
    d.inputs.topology="load_only";assert.doesNotMatch(show(),/Pobór z sieci \([^)]*\):/);
    d.inputs.topology="load_with_external_ct";advance(30001);
    assert.doesNotMatch(show(),/data-tariff-reserve|Pobór z sieci \([^)]*\):/);
  }
});

test("plan uses GRID for load-only and never substitutes the forecast for a missing floor",()=>{
  const {panel}=fixture(),d=panel.payload.data;
  Object.assign(d.inputs,{soc:30,soc_valid:true,battery_power:0,grid_power:45,telemetry_valid:true,topology:"load_only"});
  panel.payload.sources.grid_power="sensor.demo_grid";
  const show=()=>panel.tariffTimelineHtml({},panel.tariffPlanWindow());
  assert.doesNotMatch(show(),/data-tariff-reserve/);
  assert.match(show(),/Pobór z sieci \([^)]*\): .*45.*W.*strefa niepotwierdzona/);
  assert.match(show(),/data-history-entity="sensor.demo_grid"/);
  assert.match(show(),/Pobór z sieci \(cała instalacja\):/);
  assert.match(show(),/Pomiar obejmuje całą instalację/);
  assert.doesNotMatch(show(),/odbiorniki między GRID i CT/);
  panel.payload.options.effective_min_soc_percent=30;
  assert.match(show(),/Magazyn osiągnął dolny próg SoC/);
  d.inputs.telemetry_valid=false;panel.payload.mode="active";
  assert.doesNotMatch(show(),/Pobór z sieci \([^)]*\):/);
  assert.match(show(),/Brak potwierdzonego pomiaru poboru z sieci/);
});

test("all historical and projected tariff periods stay visible in chronological order across refreshes",()=>{
  const now=Date.parse("2026-12-22T22:00:00+01:00"),{panel,advance}=fixture([],now);
  const iso=delta=>new Date(now+delta*60000).toISOString();
  const data=panel.payload.data;
  data.updated_at=iso(0);data.plan.generated_at=iso(0);
  data.inputs.soc=62;
  data.plan.soc_trace=[{at:iso(-60),soc:60},{at:iso(-45),soc:65},
    {at:iso(-30),soc:55},{at:iso(-15),soc:60}];
  data.plan.rows=[
    {timestamp:iso(0),end:iso(15),soc_percent:65,grid_charge_kw:1},
    {timestamp:iso(15),end:iso(30),soc_percent:60,battery_discharge_kw:1},
    {timestamp:iso(30),end:iso(45),soc_percent:64,pv_charge_kw:1},
    {timestamp:iso(45),end:iso(60),soc_percent:64,grid_charge_kw:0,pv_charge_kw:0,battery_discharge_kw:0}
  ];
  const show=()=>panel.tariffTimelineHtml({},panel.tariffPlanWindow());
  for(let i=0;i<2;i++){
    const story=show().split('<div class="tn-story">')[1];
    const [past,future]=story.split('<h3>Co dalej</h3>');
    assert.doesNotMatch(story,/<details|<summary|Pokaż pozostałe/);
    const times=part=>[...part.matchAll(/<time>([^<]+)<\/time>/g)].map(m=>m[1]);
    assert.deepEqual(times(past),["21:00–21:15","21:15–21:30","21:30–22:00"]);
    assert.equal(times(future).length,4);
    assert.deepEqual(times(future).slice(1),["22:15–22:30","22:30–22:45","22:45–23:00"]);
    assert.match(past,/Niepełna historia SoC w wyświetlanym okresie/);
    assert.doesNotMatch(story,/Część pomiarów jest niedostępna/);
    advance(3000);data.updated_at=iso(0.05);
  }
});

test("tariff history notice describes incomplete SoC history and clears with full coverage",()=>{
  const now=Date.parse("2026-12-22T22:00:00+01:00"),{panel}=fixture([],now);
  const window=panel.tariffPlanWindow(),data=panel.payload.data;
  data.updated_at=new Date(now).toISOString();
  data.inputs.soc=62;
  data.plan.soc_trace=[];
  for(let at=window.start;at<now;at+=900000)
    data.plan.soc_trace.push({at:new Date(at).toISOString(),soc:62});
  const show=()=>panel.tariffTimelineHtml({},window);
  assert.doesNotMatch(show(),/Niepełna historia SoC/);
  data.plan.soc_trace[5].soc=null;
  assert.match(show(),/Niepełna historia SoC w wyświetlanym okresie/);
  assert.match(show(),/62<small>%/);
  data.plan.soc_trace[5].soc=62;
  assert.doesNotMatch(show(),/Niepełna historia SoC/);
});

test("missing Recorder states break the line and a stale plan or charge ceiling cannot stand in for the morning projection",()=>{
  const {panel}=fixture(),data=panel.payload.data;
  const iso=delta=>new Date(NOW+delta*60000).toISOString();
  data.plan.soc_trace=[{at:iso(-45),soc:53},{at:iso(-30),soc:null},{at:iso(-15),soc:61,gap_before:true}];
  data.plan.rows=[{timestamp:iso(0),duration_h:.5,soc_percent:67,grid_charge_kw:2}];
  const show=()=>panel.tariffTimelineHtml({},panel.tariffPlanWindow());
  assert.match(show(),/class="measured"[^>]+d="M[^L"]+M/);
  assert.match(show(),/Brak prognozy na 07:00/);
  data.plan.generated_at=iso(-6);
  assert.doesNotMatch(show(),/class="predicted"|>67%/);
  data.plan.generated_at=iso(0);data.plan.quality="invalid";data.plan.soc_trace=[];
  assert.match(show(),/Brak historii/);assert.doesNotMatch(show(),/>67%/);
});

test("live status reacts to native message changes and polls with a three second fallback",async()=>{
  for(const embedded of [false,true]){
    const {panel,calls,intervals,advance,reloads}=fixture([],NOW,embedded);
    panel.isConnected=true;
    panel.payload.history_entities={runtime_message:"sensor.renamed_message",engine_mode:"sensor.renamed_mode"};
    panel._hass.states["sensor.renamed_message"]={state:"Waiting",last_updated:"a"};
    let next={...panel.payload,mode:"active",data:{...panel.payload.data,runtime_activity:"EMS czeka na wolną moc.",current_error:null}};
    panel._hass.callWS=async msg=>{calls.push(msg);return next;};
    panel.startStatusRefresh();
    await new Promise(setImmediate);
    assert.equal(intervals[0].ms,3000);
    assert.match(panel.shadowRoot.innerHTML,/EMS czeka na wolną moc/);
    const previous=panel._hass;
    panel.hass={...previous,states:{...previous.states,"sensor.unrelated":{state:"45"}}};
    await new Promise(setImmediate);
    assert.equal(calls.length,1);
    advance(1000);
    next={...next,data:{...next.data,updated_at:new Date(NOW+1000).toISOString(),runtime_activity:"Ładowanie baterii: 4,8 kW."}};
    panel.hass={...previous,states:{...previous.states,"sensor.renamed_message":{state:"Charging",last_updated:"b"}}};
    await new Promise(setImmediate);
    assert.equal(calls.length,2);
    assert.match(panel.shadowRoot.innerHTML,/Ładowanie baterii: 4,8 kW/);
    assert.doesNotMatch(panel.runtimeMessagesHtml(),/EMS czeka na wolną moc/);
    next={...next,data:{...next.data,runtime_activity:"Cel SoC osiągnięty."}};
    intervals[0].fn();await new Promise(setImmediate);
    assert.match(panel.runtimeMessagesHtml(),/Cel SoC osiągnięty/);
    assert.equal(reloads(),0);
    assert.ok(calls.every(call=>call.type==="deye_ems/status"));
  }
});
test("status polling cannot be starved by overlap or a lost WebSocket response",async()=>{
  const {panel,timers,calls}=fixture();
  let resolveFirst;
  panel._hass.callWS=msg=>{calls.push(msg);return new Promise(resolve=>{resolveFirst=resolve;});};
  const first=panel.refresh();
  await panel.refresh();await panel.refresh();
  assert.equal(calls.length,1);
  timers.find(t=>t.ms===8000&&!t.cleared).fn();
  await first;
  assert.equal(panel.snapshotFresh(),false);
  assert.match(panel.runtimeMessagesHtml(),/Ponawiam odczyt automatycznie/);
  const old=panel.payload;
  panel._hass.callWS=async msg=>{calls.push(msg);return {...old,data:{...old.data,runtime_activity:"Nowy stan silnika"}};};
  await panel.refresh();
  resolveFirst({...old,data:{...old.data,runtime_activity:"Nieaktualna odpowiedź"}});
  await new Promise(setImmediate);
  assert.equal(panel.snapshotFresh(),true);
  assert.match(panel.runtimeMessagesHtml(),/Nowy stan silnika/);
  assert.doesNotMatch(panel.runtimeMessagesHtml(),/Nieaktualna odpowiedź|Ponawiam odczyt/);
  assert.equal(calls.length,2);
});
test("status changes during tariff rate editing update the header without replacing the form",async()=>{
  const {panel,calls}=fixture();
  const field={value:"0,985",closest:selector=>selector==="#tariff-cost-form"?{}:null};
  panel.shadowRoot.activeElement=field;
  const header={innerHTML:"old",querySelectorAll:()=>[]};
  const mode={innerHTML:"old",querySelectorAll:()=>[],querySelector:()=>null};
  const q=panel.shadowRoot.querySelector.bind(panel.shadowRoot);
  panel.shadowRoot.querySelector=selector=>selector===".ems-current-message"?header:selector===".mode-controls"?mode:q(selector);
  panel._hass.callWS=async msg=>{calls.push(msg);return {...panel.payload,mode:"active",data:{...panel.payload.data,runtime_activity:"Ładowanie baterii: 4,8 kW."}};};
  const html=panel.shadowRoot.innerHTML;
  await panel.refresh();
  assert.match(header.innerHTML,/Ładowanie baterii: 4,8 kW/);
  assert.match(mode.innerHTML,/Sterowanie aktywne/);
  assert.equal(panel.shadowRoot.innerHTML,html);
  assert.equal(panel.shadowRoot.activeElement,field);
  assert.equal(field.value,"0,985");
  assert.equal(calls.length,1);
});


test("the visible tariff plan also refreshes while the tariff cost input has focus",async()=>{
  const {panel,calls}=fixture();
  const field={value:"0,985",closest:selector=>selector==="#tariff-cost-form"?{}:null};
  const timeline={outerHTML:"old plan",querySelectorAll:()=>[]};
  panel.shadowRoot.activeElement=field;
  panel.payload.options.tariff_calendar={today:[{start:new Date(NOW-60000).toISOString(),end:new Date(NOW+60000).toISOString(),tier:0,zone:"off_peak"}]};
  const q=panel.shadowRoot.querySelector.bind(panel.shadowRoot);
  panel.shadowRoot.querySelector=selector=>selector===".tn-wrap"?timeline:q(selector);
  panel._hass.callWS=async msg=>{calls.push(msg);return {...panel.payload,data:{...panel.payload.data,inputs:{...panel.payload.data.inputs,soc:30,effective_min_soc_percent:30,grid_power:2800,battery_power:0}}};};
  await panel.refresh();
  assert.match(timeline.outerHTML,/Magazyn osiągnął dolny próg SoC/);
  assert.match(timeline.outerHTML,/Pobór z sieci \([^)]*\): .*tania strefa/);
  assert.equal(panel.shadowRoot.activeElement,field);assert.equal(field.value,"0,985");assert.equal(calls.length,1);
});

test("one-off action and success messages fade with polling without hiding ongoing blockers",async()=>{
  for(const embedded of [false,true]){
    const {panel,advance,reloads}=fixture([],NOW,embedded);
    panel._hass.callWS=async()=>{throw Error("private");};
    await panel.command({command:"mode",mode:"active"});
    panel.payload.post_save_activation={status:"blocked",reason:"configuration_pause_failed",updated_at:new Date(NOW).toISOString(),issues:[]};
    panel._hass.callWS=async()=>panel.payload;
    await panel.refresh();
    assert.match(panel.runtimeMessagesHtml(),/Nie udało się przejść do obserwacji/);
    assert.match(panel.runtimeMessagesHtml(),/EMS odmówił włączenia/);
    advance(10000);
    panel.payload.data.updated_at=new Date(NOW+10000).toISOString();
    await panel.refresh();
    assert.doesNotMatch(panel.runtimeMessagesHtml(),/Nie udało się przejść do obserwacji|EMS odmówił włączenia/);
    assert.match(panel.runtimeMessagesHtml(),/Nowe ustawienia nie zostały załadowane/);
    assert.match(panel.postSaveHtml(),/Nie udało się przejść do obserwacji/);
    assert.doesNotMatch(panel.shadowRoot.innerHTML,/data-action-error="true"/);
    assert.match(panel.shadowRoot.innerHTML,/Ostatnia nieudana akcja · historia/);
    panel.payload.post_save_activation={status:"active",reason:"activation_completed",updated_at:new Date(NOW+10000).toISOString(),issues:[]};
    panel.payload.mode="active";
    await panel.refresh();
    assert.doesNotMatch(panel.runtimeMessagesHtml(),/Nowe ustawienia nie zostały załadowane/);
    assert.match(panel.postSaveHtml(),/Po sprawdzeniu warunków włączono sterowanie/);
    advance(10000);panel.payload.data.updated_at=new Date(NOW+20000).toISOString();
    await panel.refresh();
    assert.equal(panel.postSaveHtml(),"");
    panel.payload.data.current_error="battery_low_soc_unavailable";
    await panel.refresh();
    assert.match(panel.runtimeMessagesHtml(),/Brak poprawnego odczytu Battery low SOC/);
    assert.equal(reloads(),0);
  }
});


test("all major section actions share one heading row and remove redundant limit prose",()=>{
 const {panel}=fixture();panel.payload.options.tariff_contract_confirmed=true;panel.render();
 const html=panel.shadowRoot.innerHTML;
 for(const [title,id] of [["Falownik i ograniczenia","hardware-open"],["Taryfa energii","tariff-open"],["Wersja i aktualizacje","updates-check"],["Pomiar i sterowanie","topology-save"],["Fotowoltaika i Solcast","solcast-open"],["Dodatkowe źródła zużycia","load-add"],["Limity ładowania i parametry falownika","recalculate"],["TOP BALANCE - Wyrównywanie ogniw","top-balance"]]){
  const header=html.match(new RegExp('<div class="ems-section-heading"><h2>'+title+'</h2><div class="ems-section-actions">([\\s\\S]*?)</div></div>'));
  assert(header,title+" missing shared header");assert(header[1].includes('id="'+id+'"'),title+" missing right action");
  assert.equal((html.match(new RegExp('id="'+id+'"','g'))||[]).length,1,title+" duplicate");
 }
 assert.doesNotMatch(html,/Cele zimowy i ładowania z sieci|Letni cel sam nie zezwala/);
});


test("stale edit id after Core reconnect clears false edit mode without Start",async()=>{
  const {panel,calls}=fixture();
  panel.payload.mode="shadow";panel.selectPanelSection("ems-settings");
  panel.configurationEditId="old-edit-lease";panel.configurationEditSection="ems-settings";
  panel.loadDraft={name:"unsaved",energy_entity:""};
  panel._hass.callWS=async m=>{calls.push(m);return {...panel.payload,mode:"active",configuration_edit_valid:false};};
  await panel.refresh();
  assert.equal(panel.configurationEditId,null);
  assert.equal(panel.loadDraft.name,"unsaved");
  assert.equal(panel.modePresentation().mode,"Sterowanie aktywne");
  assert(calls.some(c=>c.type==="deye_ems/status"&&c.edit_id==="old-edit-lease"));
  assert(!calls.some(c=>c.command==="mode"||c.command==="edit_begin"));
});

test("hidden editor releases lease instead of renewing it from another section",async()=>{
  const {panel,calls}=fixture();
  panel.payload.mode="shadow";panel.selectPanelSection("ems-settings");
  panel.configurationEditId="hidden-edit";panel.configurationEditSection="ems-settings";
  panel.loadDraft={name:"unsaved",energy_entity:""};
  panel.selectPanelSection("ems-balance");
  panel._hass.callWS=async m=>{calls.push(m);return {...panel.payload,mode:"active"};};
  await panel.refresh();
  assert.equal(panel.configurationEditId,null);
  assert.equal(panel.loadDraft,null);
  assert(calls.some(c=>c.command==="edit_end"&&c.edit_id==="hidden-edit"));
  assert(!calls.some(c=>c.type==="deye_ems/status"&&c.edit_id==="hidden-edit"));
  assert(!calls.some(c=>c.command==="mode"));
});

test("standalone panel remembers only its active section across recreation and polling",()=>{
  const values=new Map(),storage={getItem:key=>values.get(key),setItem:(key,value)=>values.set(key,value)};
  const first=fixture([],NOW,false,storage);
  for(const [id] of first.panel.panelSections()){
    assert.equal(first.panel.selectPanelSection(id),true);
    const next=fixture([],NOW,false,storage);
    assert.equal(next.panel.activePanelSection,id);
    assert.match(next.panel.shadowRoot.innerHTML,new RegExp('main data-ems-section="'+id+'"'));
    assert.match(next.panel.homeAssistantBarHtml(),new RegExp('data-panel-section="'+id+'" aria-current="location"'));
    next.panel.render();
    assert.equal(next.panel.activePanelSection,id);
    assert.equal(next.calls.length,0);
  }
  assert.deepEqual([...values],[["deye_ems:last-panel-section","ems-diagnostics"]]);
  assert.equal(first.panel.selectPanelSection("unrecognized"),false);
});

test("unknown, unavailable or blocked session storage leaves the panel usable",()=>{
  for(const bad of ["unknown","<script>","ems-deleted",null]){
    const f=fixture([],NOW,false,{getItem:()=>bad,setItem(){throw Error("blocked");}});
    assert.equal(f.panel.activePanelSection,"ems-overview");
    assert.equal(f.panel.selectPanelSection("ems-settings"),true);
    f.panel.render();
    assert.equal(f.panel.activePanelSection,"ems-settings");
  }
  const f=fixture([],NOW,false,{getItem(){throw Error("blocked");},setItem(){throw Error("blocked");}});
  assert.equal(f.panel.activePanelSection,"ems-overview");
  assert.equal(f.panel.selectPanelSection("ems-tariff"),true);
});

test("dashboard embedded card selection never reads or overwrites standalone section memory",()=>{
  let reads=0,writes=0;
  const storage={getItem(){reads++;return "ems-diagnostics";},setItem(){writes++;}};
  const {panel}=fixture([],NOW,true,storage);
  panel.selectPanelSection("ems-settings");panel.render();
  assert.equal(reads,0);assert.equal(writes,0);
  assert.doesNotMatch(panel.shadowRoot.innerHTML,/main data-ems-section=/);
});


test("section-level notices precede data and configuration fields",()=>{
  const {panel}=fixture();
  const before=(html,notice,details)=>{
    const a=html.indexOf(notice),b=html.indexOf(details);
    assert.ok(a>=0&&b>a,notice+" before "+details);
  };
  before(panel.adaptationHtml({status:"Ocena terminu",shift:0}),"Ocena terminu","Oceniany termin bazowy");
  before(panel.seasonRetentionHtml({archive_recording:"excluded"}),"Recorder nie zapisuje","season-retention-form");
  panel.payload.data.inputs.topology_error=true;
  before(panel.topologyHtml(),"Błąd pomiarów układu","meter-grid");
  panel.payload.options.hardware_profile={control_supported:false};
  before(panel.hardwareHtml(),"Ten profil nie ma potwierdzonej","Konfiguracja falownika");
  panel.payload.data.solcast={api_enabled:true,status:"unavailable"};
  before(panel.solcastSettingsHtml(),"Nie udało się odświeżyć","Stan konfiguracji Solcast");
});
test("season chart defaults to 14 days, permits complete history and never joins missing seven-day windows",()=>{
  const {panel}=fixture();
  const days=Array.from({length:42},(_,i)=>({date:new Date(Date.UTC(2026,9,1+i)).toISOString().slice(0,10),actual_kwh: i===40?null:7,p50_kwh:i>38?8:null,p10_kwh:i>38?4:null}));
  const archive={days};
  let graph=panel.seasonArchiveChartHtml(archive);
  assert.equal((graph.match(/data-season-chart-day=/g)||[]).length,14);
  assert.match(graph,/Porównanie z P50: <b>2 \/ 14 dni/);
  assert.match(graph,/Średnia 7 dni: 7 kWh/);
  assert.match(graph,/season-trend-line/);
  assert.doesNotMatch(graph,/NaN|undefined/);
  panel.seasonArchiveWindow="all";
  graph=panel.seasonArchiveChartHtml(archive);
  assert.equal((graph.match(/data-season-chart-day=/g)||[]).length,42);
  assert.match(graph,/Porównanie z P50: <b>2 \/ 42 dni/);
});


test("season analysis explains unknowns and distinguishes fallback factor from actual calibration",()=>{
  const {panel}=fixture();
  const data={status:"Za mało pełnych dni produkcji PV.",forecast_days:1,matches:0,correction:1,complete_days:10};
  const html=panel.adaptationHtml(data);
  assert.match(html,/Za mało pełnych dni produkcji/);
  assert.match(html,/Potrzebne 2 pełne dni prognozy/);
  assert.match(html,/Potrzebne 4 pełne dni prognozy/);
  assert.match(html,/Brak porównania uzysku i prognozy/);
  assert.match(html,/bez kalibracji: potrzeba 3 dni z dodatnią prognozą/);
  assert.doesNotMatch(html,/>—</);
});


test("tariff cockpit distinctly shows actual zone, authorized window and selected EMS target",()=>{
  const {panel,advance}=fixture(),now=NOW;
  const iso=hours=>new Date(now+hours*3600000).toISOString();
  const row=(start,end,allowed,tier=allowed?0:2,zone=allowed?"off_peak":"afternoon_peak")=>({
    start:iso(start),end:iso(end),grid_charge_allowed:allowed,tier,zone,within_validity:true
  });
  const calendar={valid:true,within_validity:true,runtime_allowed:true,preview_only:false,
    current_interval:row(-1,1,false),today:[row(-1,1,false),row(1,2,true)],tomorrow:[row(2,7,true),row(7,8,false)]};
  const ctrl=panel.payload.data.control;
  let html=panel.tariffCockpitHtml(calendar,now,ctrl);
  assert.match(html,/Droga strefa · szczyt popołudniowy/);
  assert.match(html,/Od 10\.11, 23:00 · do 11\.11, 05:00/);
  assert.match(html,/75%/);
  assert.match(html,/Dozwolone okno taryfy/);
  calendar.valid=false;assert.match(panel.tariffCockpitHtml(calendar,now,ctrl),/Taryfa niepotwierdzona/);
  calendar.valid=true;calendar.current_interval=row(-1,2,true);calendar.today=[calendar.current_interval];calendar.tomorrow=[row(2,7,true)];
  assert.match(panel.tariffCockpitHtml(calendar,now,ctrl),/Teraz · co najmniej do/);
  calendar.current_interval=row(-1,2,true,0,"flat");calendar.today=[calendar.current_interval];
  assert.match(panel.tariffCockpitHtml(calendar,now,ctrl),/Całodobowo – taryfa płaska/);
  ctrl.target_soc=null;assert.match(panel.tariffCockpitHtml(calendar,now,ctrl),/Brak aktualnego celu EMS/);
  advance(30001);assert.match(panel.tariffCockpitHtml(calendar,now,ctrl),/Brak aktualnego odczytu kalendarza/);
});

test("tariff current measurement and true reserve reference are distinct from projections",()=>{
  const {panel}=fixture();const o=panel.payload.options,d=panel.payload.data;
  o.effective_min_soc_percent=30;
  const html=panel.tariffTimelineHtml({},panel.tariffPlanWindow());
  assert.match(html,/tn-reserve-line/);assert.match(html,/Rezerwa 30%/);
  assert.match(html,/Brak prognozy na 07:00/);
  d.inputs.soc_valid=false;
  assert.match(panel.tariffTimelineHtml({},panel.tariffPlanWindow()),/Brak pomiaru SoC/);
  o.effective_min_soc_percent=null;
  assert.doesNotMatch(panel.tariffTimelineHtml({},panel.tariffPlanWindow()),/tn-reserve-line/);
});


test("GASZU energy flow follows independently measured signs, treats zero honestly and never animates stale PV",()=>{
  const {panel,advance}=fixture();
  const inputs=panel.payload.data.inputs;
  const diagram=()=>panel.energyFlowHtml({floor:35,chargePaused:false});
  const edge=(name,dir)=>new RegExp('data-gaszu-edge="'+name+'" data-direction="'+dir+'"');
  Object.assign(inputs,{grid_power:4600,grid_port_power:4600,raw_load_power:2800,load_power:2800,battery_power:-1200,voltage:52.55});
  panel.payload.data.pv_observation={actual_kw:null,last_kw:0,last_at:new Date(NOW-180000).toISOString()};
  let html=diagram();
  assert.match(html,edge("pv","historical"));assert.match(html,/Przepływ niepotwierdzony/);
  assert.match(html,edge("grid","forward"));assert.match(html,edge("load","forward"));assert.match(html,edge("battery","forward"));
  assert.match(html,/Ładuje się/);assert.match(html,/Brak świeżego prądu/);
  panel.payload.data.pv_observation={actual_kw:0};
  Object.assign(inputs,{grid_power:-2500,grid_port_power:-2500,battery_power:1000,raw_load_power:0,load_power:0});
  html=diagram();
  assert.match(html,edge("pv","idle"));assert.match(html,edge("grid","reverse"));assert.match(html,edge("battery","reverse"));assert.match(html,edge("load","idle"));
  assert.match(html,/Rozładowuje się/);
  panel.payload.data.pv_observation={actual_kw:3.5};
  html=diagram();assert.match(html,edge("pv","forward"));
  advance(31000);html=diagram();
  assert.match(html,edge("pv","unknown"));assert.match(html,edge("grid","unknown"));assert.match(html,edge("battery","unknown"));
  assert.doesNotMatch(html,/marker-(start|end)=/);assert.match(html,/Kierunki przepływu niepotwierdzone/);
});

test("GASZU CT flow distinguishes the external meter, inverter GRID and the outside LOAD branch",()=>{
  const {panel}=fixture();
  panel.payload.options.topology="load_with_external_ct";
  Object.assign(panel.payload.data.inputs,{topology:"load_with_external_ct",grid_power:0,grid_port_power:-2000,outside_load_w:2000,outside_power_valid:true,load_power:5000,raw_load_power:3000});
  let html=panel.energyFlowHtml({floor:35,chargePaused:false});
  for(const [name,dir] of [["ct","idle"],["grid","reverse"],["outside","forward"],["load","forward"]])assert.match(html,new RegExp('data-gaszu-edge="'+name+'" data-direction="'+dir+'"'));
  assert.match(html,/data-flow-node="outside"/);assert.match(html,/data-flow-node="port"/);assert.match(html,/Dom łącznie:/);
  panel.payload.data.inputs.outside_power_valid=false;html=panel.energyFlowHtml({floor:35,chargePaused:false});
  assert.match(html,/data-gaszu-edge="outside" data-direction="unknown"/);assert.match(html,/Brak potwierdzonego bilansu CT–GRID/);
  panel.payload.data.inputs.topology_error="invalid_ct_grid_balance";html=panel.energyFlowHtml({floor:35,chargePaused:false});
  assert.doesNotMatch(html,/marker-(start|end)=/);
});

test("GASZU direct Deye current is shown only when its own reporting timestamp is fresh",()=>{
  const {panel,advance}=fixture();
  panel.payload.sources.battery_power="sensor.my_deye_battery_power";
  panel._hass.states["sensor.my_deye_battery_current"]={state:"-23.47",last_reported:new Date(NOW).toISOString(),attributes:{unit_of_measurement:"A"}};
  assert.equal(panel.flowBatteryCurrent().value,-23.47);
  assert.match(panel.energyFlowHtml({floor:35,chargePaused:false}),/23,47 A/);
  advance(31000);panel.payload.data.updated_at=new Date(NOW+31000).toISOString();
  assert.equal(panel.flowBatteryCurrent().value,null);
  assert.match(panel.energyFlowHtml({floor:35,chargePaused:false}),/Brak świeżego prądu/);
});

test("LOAD phase tiles retain real physical readings, zero, signed values, and missing telemetry",()=>{
  const {panel}=fixture(),inputs=panel.payload.data.inputs;
  Object.assign(inputs,{raw_load_l1_power:1200,raw_load_l2_power:1600,raw_load_l3_power:0,load_l1_power:9000});
  const tile=()=>meteringTile(panel.topologyHtml(),"Dom · LOAD");
  assert.match(tile(),/<dt>L1<\/dt><dd>1,2 .*<dt>L2<\/dt><dd>1,6 .*<dt>L3<\/dt><dd>0 /);
  assert.doesNotMatch(tile(),/Pobór przez falownik|Oddawanie z falownika/);
  inputs.raw_load_l2_power=null;
  assert.match(tile(),/<dt>L2<\/dt><dd>Brak odczytu/);
  panel.payload.data.updated_at=new Date(NOW-30001).toISOString();
  assert.match(tile(),/<dt>L1<\/dt><dd>Brak odczytu/);
});
test("CT house phases show total demand, never calculated physical LOAD branches",()=>{
  const {panel}=fixture();panel.payload.options.topology="load_with_external_ct";
  Object.assign(panel.payload.data.inputs,{topology:"load_with_external_ct",outside_power_valid:true,
    load_l1_power:2100,load_l2_power:2200,load_l3_power:500,raw_load_l1_power:1200,raw_load_l2_power:1600,raw_load_l3_power:0});
  const tile=()=>meteringTile(panel.topologyHtml(),"Dom · łącznie");
  assert.match(tile(),/Fazy całego domu .*<dt>L1<\/dt><dd>2,1 .*<dt>L2<\/dt><dd>2,2 .*<dt>L3<\/dt><dd>0,5 /);
  panel.payload.data.inputs.outside_power_valid=false;
  assert.match(tile(),/<dt>L1<\/dt><dd>Brak odczytu/);
});
test("Single phase physical LOAD hides structural zeroes",()=>{
  const {panel}=fixture();hardwareData(panel);
  Object.assign(panel.payload.data.inputs,{raw_load_l1_power:0,raw_load_l2_power:2800,raw_load_l3_power:0});
  const tile=meteringTile(panel.topologyHtml(),"Dom · LOAD");
  assert.match(tile,/<dt>L2<\/dt><dd>2,8 /);
  assert.doesNotMatch(tile,/<dt>L[13]<\/dt>/);
});


test("color choice preserves Royal by default and changes only the presentation preference",async()=>{
  const {panel,calls}=fixture();
  panel.activePanelSection="ems-settings";
  panel.payload.mode="active";
  panel.render();
  assert.equal(panel.colorScheme(),"royal");
  assert.match(panel.shadowRoot.innerHTML,/value="royal" checked/);
  panel._hass.callWS=async message=>{calls.push(message);return {...panel.payload,appearance:{color_scheme:message.value}};};
  const selector=panel.shadowRoot.getElementById("color-scheme-technical");
  selector.events.change();
  await panel.shadowRoot.getElementById("color-scheme-save").events.click();
  assert.equal(calls.length,1);assert.equal(calls[0].command,"color_scheme");
  assert.equal(panel.payload.mode,"active");assert.equal(panel.colorScheme(),"technical");
  assert.match(panel.shadowRoot.innerHTML,/value="technical" checked/);
  assert.match(panel.shadowRoot.innerHTML,/Technical palette: retain the pre-Royal HA background/);
  assert.doesNotMatch(panel.shadowRoot.innerHTML,/--gaszu-bg:#091210/);
  assert.match(panel.shadowRoot.innerHTML,/gaszu-mark\.svg/);
});

test("configured G11 hides seasonal header and only celebrates confirmed slot SoC",()=>{
  const {panel}=fixture();
  panel.payload.season_calendar={period:"winter",winter_percent:100,control_enabled:true};
  panel.payload.mode="active";
  assert.match(panel.seasonStatusHtml(),/Okres EMS/);
  panel.payload.options.g11_schedule_status={available:true,configured:true,valid:true,status:"confirmed"};
  assert.equal(panel.seasonStatusHtml(),"");
  panel.payload.data.control={...panel.payload.data.control,reason:"target_reached",g11_slot:{slot:6,soc:60,grid_charge_allowed:true},current_hold_reason:"target_reached"};
  panel.payload.data.inputs={...panel.payload.data.inputs,soc:87,soc_valid:true,telemetry_valid:true};
  panel.payload.data.runtime_activity="G11 · slot 6: SoC 87%, cel slotu 60%. Doładowanie z sieci wstrzymane (0 A).";
  assert.match(panel.runtimeMessagesHtml(),/G11 · slot 6: SoC 87%, cel slotu 60%/);
  assert.match(panel.runtimeMessagesHtml(),/data-severity="success"/);
  panel.payload.data.inputs.soc=58;
  panel.payload.data.runtime_activity="G11 · slot 6: SoC 58%, cel slotu 60%. Przerwa w ładowaniu zgodnie z histerezą SoC.";
  assert.doesNotMatch(panel.runtimeMessagesHtml(),/data-severity="success"/);
  panel.payload.options.g11_schedule_status={available:false};
  assert.match(panel.seasonStatusHtml(),/Okres EMS/);
});

test("G11 tab is conditional, user schedule is explicit and validation is strict",async()=>{
  const {panel,calls}=fixture();
  assert.ok(!panel.panelSections().some(([id])=>id==="ems-g11"));
  Object.assign(panel.payload.options,{g11_schedule_status:{available:true,configured:false,valid:true,status:"unconfigured"},effective_min_soc_percent:15,grid_max_soc_percent:100,min_soc_bound_valid:true});
  assert.ok(panel.panelSections().some(([id])=>id==="ems-g11"));panel.selectPanelSection("ems-g11");panel.render();
  assert.match(panel.shadowRoot.innerHTML,/id="g11-edit"/);assert.match(panel.g11ScheduleHtml(),/Nie zapisano własnego harmonogramu/);
  await panel.editG11();assert.equal(panel.g11Draft.length,6);assert.match(panel.g11Validation(panel.g11Draft),/Slot 1/);
  panel.g11Draft=panel.g11Draft.map((r,i)=>({...r,mode:i%2?"discharge":"charge",soc:String(60+i)}));
  panel.g11Draft[0].time="01:00";assert.match(panel.g11Validation(panel.g11Draft),/00:00/);panel.g11Draft[0].time="00:00";
  panel.g11Draft[1].time="00:00";assert.match(panel.g11Validation(panel.g11Draft),/rosnąć/);panel.g11Draft[1].time="06:00";
  panel.g11Draft[2].soc="14";assert.match(panel.g11Validation(panel.g11Draft),/zakresie/);panel.g11Draft[2].soc="62";
  panel.g11Draft[0].grid_current_a="1001";assert.match(panel.g11Validation(panel.g11Draft),/prąd ładowania/);
  panel.g11Draft[0].grid_current_a="35";panel.g11Draft[1].grid_current_a="99";
  assert.equal(panel.g11Validation(panel.g11Draft),"");assert.match(panel.g11ScheduleHtml(),/data-g11-current="0"[^>]*>Maks. prąd z sieci/);assert.match(panel.g11ScheduleHtml(),/Dlaczego prąd może być niższy\?/);
  assert.match(panel.g11ScheduleHtml(),/data-g11-current="1" hidden/);
  panel._hass.callWS=async m=>{calls.push(m);return {...panel.payload,options:{...panel.payload.options,g11_schedule:m.g11_schedule,g11_schedule_status:{available:true,configured:true,status:"waiting_for_control",valid:true,program:{}}}}};
  await panel.saveG11();const command=calls.find(m=>m.command==="g11_schedule");assert.equal(command.g11_schedule.length,6);assert.equal(command.g11_schedule[0].time,"00:00");assert.equal(command.g11_schedule[0].soc,60);assert.equal(command.g11_schedule[0].grid_current_a,35);assert.ok(!("grid_current_a" in command.g11_schedule[1]));assert.ok(!("grid_current_a" in command.g11_schedule[2]));assert.equal(panel.g11Draft,null);assert.match(panel.g11ScheduleHtml(),/Włącz sterowanie EMS/);
  panel.payload.options.g11_schedule_status={available:false};panel.render();assert.equal(panel.activePanelSection,"ems-tariff");assert.ok(!panel.panelSections().some(([id])=>id==="ems-g11"));
});

test("configuration blockers remain visible independently of historical activation status and tariff",async()=>{
  const {panel}=fixture();
  panel.payload.data.configuration_blockers=["Uzupełnij Pojemność magazynu.","Uzupełnij harmonogram G11."];
  for(const tariff of ["tauron_g11_2026","tauron_g13_2026","tauron_g12w_2026"]){
    panel.payload.options.tariff_profile=tariff;
    assert.match(panel.runtimeMessagesHtml(),/Sterowanie zablokowane do uzupełnienia konfiguracji.*Pojemność magazynu.*harmonogram G11/);
  }
  panel.payload.data.configuration_blockers=[];
  assert.doesNotMatch(panel.runtimeMessagesHtml(),/Sterowanie zablokowane do uzupełnienia konfiguracji/);
});

test("charging history keeps observed origins and permissions separate from live controls and forecasts",()=>{
  const now=Date.parse("2026-12-22T14:00:00+01:00"),{panel}=fixture([],now);
  const data=panel.payload.data, iso=i=>new Date(now+i*60000).toISOString();
  data.updated_at=iso(0);
  const codes=[null,"pv","grid_forbidden","mixed_forbidden","mixed_allowed","grid_allowed",null];
  data.plan.soc_trace=codes.map((code,i)=>({at:iso(-105+i*15),soc:40+i,charge_before:code}));
  data.plan.generated_at=iso(0);data.plan.quality="valid";
  data.plan.rows=[{timestamp:iso(0),end:iso(30),soc_percent:70,grid_charge_kw:0,pv_charge_kw:2},
    {timestamp:iso(30),end:iso(60),soc_percent:75,grid_charge_kw:2,pv_charge_kw:2},
    {timestamp:iso(60),end:iso(90),soc_percent:80,grid_charge_kw:2,pv_charge_kw:0}];
  for(const enabled of [true,false]){
    data.control.grid_charge_enabled=enabled;
    data.pv_observation={actual_kw:enabled?0:10};
    const [past,future]=panel.tariffTimelineHtml({},panel.tariffPlanWindow()).split("<h3>Co było</h3>")[1].split("<h3>Co dalej</h3>");
    for(const name of ["PV + sieć","sieci"])for(const zone of ["dozwolona","zabroniona"])
      assert.ok(past.includes("Ładowanie z "+name+" ("+zone+" strefa)"));
    assert.match(past,/Ładowanie z PV<\/span>/);
    assert.match(past,/Ładowanie – źródło nieustalone/);
    assert.match(future,/Ładowanie z PV<\/span>/);
    assert.match(future,/Ładowanie z PV \+ sieć<\/span>/);
    assert.match(future,/Ładowanie z sieci<\/span>/);
    assert.doesNotMatch(future,/paneli|zabroniona strefa|źródło nieustalone/);
  }
});

test("Warsaw New Year selects the exact annual tariff, with scoped opt-out and no carry",()=>{
  const {panel,context,advance}=fixture([],Date.parse("2026-12-31T22:59:59Z"));
  const mem=new Map();
  context.window.localStorage={getItem:k=>mem.get(k),setItem:(k,v)=>mem.set(k,v),removeItem:k=>mem.delete(k)};
  panel.tariffCostsHtml();const old=panel.costInputs["G11:flat"];
  panel.savedTariffCostRates({...panel.costInputs,"G11:flat":"1.23"});
  assert.match(panel.tariffCostsHtml(),/Stawki własne · 2026/);
  advance(1000);
  assert.match(panel.tariffCostsHtml(),/21400\/TauronSprzedaz/);
  assert.equal(panel.costInputs["G11:flat"],"0.96386");assert.notEqual(panel.costInputs["G11:flat"],old);
  panel.savedTariffCostRates({...panel.costInputs,"G11:flat":"1.22"});
  assert.match(panel.tariffCostsHtml(),/Stawki własne · 2027/);
  panel.payload.entry_id="second"; panel.tariffCostsHtml();
  assert.equal(panel.costInputs["G11:flat"],"0.96386");
  panel.payload.entry_id="test-entry";panel.savedTariffCostRates(null);panel.tariffCostsHtml();
  assert.equal(panel.costInputs["G11:flat"],"0.96386");
  advance(365*86400000);
  assert.match(panel.tariffCostsHtml(),/Brak zweryfikowanego cennika na 2028/);
  assert.equal(panel.costInputs["G11:flat"],undefined);
});

test("forecast owns the morning plan once, including missing calendar and the G11 exception",()=>{
  for(const embedded of [false,true]){
    const {panel}=fixture([],NOW,embedded);
    calendarData(panel);
    const html=panel.shadowRoot.innerHTML;
    assert.equal((html.match(/id="ems-morning-plan"/g)||[]).length,1);
    assert.ok(html.indexOf('id="ems-forecast"')<html.indexOf('id="ems-morning-plan"'));
    assert.ok(html.indexOf('id="ems-morning-plan"')<html.indexOf('id="ems-tariff"'));
    panel.payload.options.tariff_calendar=null;
    assert.match(panel.forecastPlanHtml(),/Oczekiwanie na zapisany kalendarz/);
    assert.doesNotMatch(panel.tariffCalendarHtml(),/ems-morning-plan/);
    panel.payload.options.g11_schedule_status={available:true,configured:true,valid:true,status:"confirmed"};
    assert.equal(panel.forecastPlanHtml(),"");
    assert.match(panel.tariffCalendarHtml(),/G11 · taryfa całodobowa/);
  }
});

test("model deadlines use Warsaw calendar days over year, month and DST boundaries",()=>{
  const {panel}=fixture();
  for(const [now,stamp,label] of [
    ["2026-12-31T08:00Z","2026-12-31T15:00Z","DZIŚ · 31.12, 16:00"],
    ["2026-12-31T08:00Z","2027-01-01T06:00Z","JUTRO · 01.01, 07:00"],
    ["2026-12-31T08:00Z","2027-01-02T06:00Z","POJUTRZE · 02.01, 07:00"],
    ["2026-03-28T23:10Z","2026-03-29T22:15Z","JUTRO · 30.03, 00:15"],
    ["2026-10-24T22:10Z","2026-10-25T22:45Z","DZIŚ · 25.10, 23:45"],
    ["2026-04-30T12:00Z","2026-05-01T05:00Z","JUTRO · 01.05, 07:00"]
  ])assert.equal(panel.modelDeadlineLabel(stamp,Date.parse(now)),label);
});


test("simulation validates exactly six increasing periods and inclusive dates",()=>{
  const {panel}=fixture([],Date.parse("2026-12-31T12:00:00+01:00"));
  const draft={};
  for(let i=0;i<6;i++)Object.assign(draft,{["t"+i]:String(i*4).padStart(2,"0")+":00",["m"+i]:i%2?"discharge":"charge",["s"+i]:"50",["a"+i]:"60"});
  const slots=panel.simulationSlots(draft);
  assert.equal(slots.length,6);assert.equal(slots[0].grid_current_a,60);assert.equal(slots[1].grid_current_a,undefined);
  for(const [key,value] of [["t0","00:01"],["t2","04:00"],["m2",""],["s2","101"],["a2",""],["a2","1001"],["a2","1.5"]])
    assert.throws(()=>panel.simulationSlots({...draft,[key]:value}),/Slot/);
  assert.equal(panel.simulationDatesError({start_date:"2026-12-01",end_date:"2026-12-31"}),"");
  assert.match(panel.simulationDatesError({start_date:"2026-11-30",end_date:"2026-12-31"}),/31 dni/);
  assert.match(panel.simulationDatesError({start_date:"2026-12-30",end_date:"2026-12-29"}),/późniejsza/);
  assert.match(panel.simulationDatesError({start_date:"2026-12-01",end_date:"2027-01-01"}),/dziś/);
  assert.match(panel.simulationDatesError({start_date:"2026-11-31",end_date:"2026-12-31"}),/obie daty/);
});

test("simulation settings are separate from dates and comparison, and survive rendering and installation changes",async()=>{
  const {panel,context,advance,calls}=fixture([],Date.parse("2026-12-31T12:00:00+01:00"));
  const storage=new Map();let blocked=false;
  context.window.localStorage={getItem:k=>storage.get(k)||null,setItem:(k,v)=>{if(blocked)throw Error("blocked");storage.set(k,v);}};
  panel.simOpen=true;
  const html=panel.savingsHtml();
  assert.match(html,/data-save-simulation>Zapisz parametry symulacji/);
  assert.match(html,/name="start_date".*name="end_date".*data-apply-dates>Zastosuj.*Oblicz oszczędności/);
  const elements={},nodes=new Map();
  const item=k=>{if(!nodes.has(k))nodes.set(k,{});return nodes.get(k);};
  for(let i=0;i<6;i++)Object.assign(elements,{["t"+i]:{value:String(i*4).padStart(2,"0")+":00"},["m"+i]:{value:i%2?"discharge":"charge"},["s"+i]:{value:"50"},["a"+i]:{value:"60"}});
  Object.assign(elements,{start_date:{value:"2026-12-01"},end_date:{value:"2026-12-31"}});
  const form={elements,querySelector:item},originalRender=panel.render.bind(panel);
  panel.render=()=>{};panel.shadowRoot.getElementById=id=>id==="simulation-form"?form:null;
  panel.shadowRoot.querySelector=()=>null;
  panel.bindSavings();
  item("[data-save-simulation]").onclick();
  assert.equal(JSON.parse(storage.get("deye-ems:simulation:test-entry")).a0,"60");
  assert.match(item("[data-sim-note]").textContent,/Zapisano/);assert.equal(calls.length,0);
  item("[data-apply-dates]").onclick();
  assert.equal(JSON.parse(storage.get("deye-ems:simulation:test-entry:dates")).start_date,"2026-12-01");
  // No comparison or history is needed to save valid parameters.
  blocked=true;elements.a0.value="71";item("[data-save-simulation]").onclick();
  assert.match(item("[data-sim-note]").textContent,/Nie udało/);
  assert.equal(JSON.parse(storage.get("deye-ems:simulation:test-entry")).a0,"60");
  blocked=false;form.oninput({target:{name:"a0"}});
  advance(3600000);assert.match(panel.savingsHtml(),/name="a0" value="71"/);
  panel.payload.entry_id="other";assert.doesNotMatch(panel.savingsHtml(),/name="a0" value="71"/);
  panel.payload.entry_id="test-entry";assert.match(panel.savingsHtml(),/name="a0" value="71"/);
});


test("simulation visibly reports pending, validation, history error and timeout",async()=>{
  const {panel,timers}=fixture([],Date.parse("2027-01-01T13:00:00+01:00"));
  panel.simOpen=true;panel.savingsHtml();
  const elements={},nodes=new Map();const item=k=>{if(!nodes.has(k))nodes.set(k,{});return nodes.get(k);};
  for(let i=0;i<6;i++)Object.assign(elements,{["t"+i]:{value:String(i*4).padStart(2,"0")+":00"},["m"+i]:{value:"discharge"},["s"+i]:{value:"20"},["a"+i]:{value:""}});
  Object.assign(elements,{start_date:{value:"2026-12-01"},end_date:{value:"2026-12-31"}});
  const form={elements,querySelector:item},event={preventDefault(){}};
  panel.render=()=>{};panel.shadowRoot.getElementById=id=>id==="simulation-form"?form:null;panel.shadowRoot.querySelector=()=>null;panel.bindSavings();
  await form.onsubmit(event);
  assert.match(item("[data-sim-feedback]").innerHTML,/Kliknij Zastosuj/);
  panel.simState.applied={start_date:"2026-12-01",end_date:"2026-12-31"};
  let reject;panel._hass.callWS=()=>new Promise((_,r)=>{reject=r;});
  const first=form.onsubmit(event);assert.equal(panel.simBusy,true);
  assert.match(panel.savingsHtml(),/data-sim-feedback[^>]+data-severity="info".*Pobieram pomiary z historii i obliczam oszczędności/);
  reject(Error("Brakuje historii SoC falownika Deye dla 01.12.2026"));await first;
  assert.equal(panel.simBusy,false);assert.match(item("[data-sim-feedback]").innerHTML,/Błąd.*Brakuje historii SoC/);
  const second=form.onsubmit(event);assert.equal(panel.simBusy,true);
  timers.findLast(t=>t.ms===45000&&!t.cleared).fn();await second;
  assert.equal(panel.simBusy,false);assert.match(item("[data-sim-feedback]").innerHTML,/Obliczenia trwają zbyt długo/);
  let finish;panel._hass.callWS=()=>new Promise(resolve=>{finish=resolve;});
  const third=form.onsubmit(event);panel.simulationResultText=()=>"Wynik testowy";finish({});await third;
  assert.match(item("[data-sim-feedback]").innerHTML,/Gotowe.*Obliczenia zakończone/);
  assert.equal(item("[data-result]").textContent,"Wynik testowy");
});


test("TOU results explain equal energy, adjustment direction and actual savings",()=>{
  const {panel}=fixture();
  const base={start:NOW/1000-86400,end:NOW/1000,tariff:"G13",actual:40,model:34,measured:45,estimated:38,
    initial:90,final:90,simulated:30,actual_stored_kwh:18,simulated_stored_kwh:6,gap:-12,replacement_side:"tou",
    replacement_kwh:14.035,replacement_rate:.64125,replacement_year:2026,replacement_cost:9,
    actual_adjusted:40,model_adjusted:43,difference:3,savings:3,ems_active_verified:true};
  const text=panel.simulationResultText(base);
  assert.match(text,/W wariancie ze stałym TOU zostało o 12,00 kWh mniej energii/);
  assert.match(text,/14,04 kWh z sieci \(ze stratami ładowania\).*0,64125 zł\/kWh.*tania strefa.*9,00 zł/);
  assert.match(text,/43,00 zł − 40,00 zł = 3,00 zł/);
  assert.match(text,/Szacowana oszczędność dzięki EMS: 3,00 zł/);
  assert.match(panel.simulationResultText({...base,gap:12,replacement_side:"ems",actual_adjusted:49,model_adjusted:34,difference:-15,savings:-15}),/Szacowana oszczędność przy stałym TOU: 15,00 zł/);
  assert.match(panel.simulationResultText({...base,gap:0,replacement_side:null,actual_adjusted:40,model_adjusted:40,difference:0,savings:0}),/Nie trzeba nic doliczać/);
  const uncertain=panel.simulationResultText({...base,ems_active_verified:false,savings:null,import_estimated:true,import_boundary:"CT"});
  assert.match(uncertain,/Szacowana różnica: 3,00 zł/);
  assert.match(uncertain,/Nie potwierdzono pracy EMS przez cały okres/);
  assert.match(uncertain,/szacunek z CT/);
  assert.doesNotMatch(uncertain,/Szacowana oszczędność dzięki EMS/);
  assert.match(panel.simulationResultText({actual:40,model:34}),/Nie można porównać kosztów/);
});


test("TOU comparison displays counted and omitted hours, independent intervals and no-data result",()=>{
  const {panel}=fixture();
  const base={start:NOW/1000-400*3600,end:NOW/1000,tariff:"G13",expected_hours:400,included_hours:213,excluded_hours:187,
    excluded_reasons:{mode:100,telemetry:30,soc:50,measurements:7},segment_count:4,
    actual:40,model:34,measured:45,estimated:38,replacement_ems_cost:1,replacement_tou_cost:9,
    actual_adjusted:41,model_adjusted:43,difference:2,savings:2,ems_active_verified:true};
  const text=panel.simulationResultText(base);
  assert.match(text,/Wybrany okres: 400 godz.*Uwzględniono: 213 godz.*Pominięto: 187 godz/);
  assert.match(text,/sterowanie EMS niepotwierdzone: 100 godz/);
  assert.match(text,/nieprawidłowy lub brakujący poziom magazynu: 50 godz/);
  assert.match(text,/Porównano 4 ciągłych okresów/);
  assert.match(text,/EMS 1,00 zł, stałe TOU 9,00 zł/);
  assert.match(text,/Szacowana oszczędność dzięki EMS: 2,00 zł/);
  assert.doesNotMatch(text,/Magazyn na początku: brak danych/);
  const empty=panel.simulationResultText({...base,included_hours:0,excluded_hours:400,actual_adjusted:null,model_adjusted:null});
  assert.match(empty,/Uwzględniono: 0 godz/);
  assert.match(empty,/Nie ma pełnych godzin/);
  assert.doesNotMatch(empty,/oszczędność dzięki EMS/);
});


test("morning graph retains the whole day's history and forecast without duplicate timestamps",()=>{
  const now=Date.parse("2026-12-31T16:30:00+01:00"),{panel}=fixture([],now);
  const d=panel.payload.data;d.updated_at=new Date(now).toISOString();d.plan.generated_at=d.updated_at;
  const first=Date.parse("2026-12-31T00:00:00+01:00"),iso=t=>new Date(t).toISOString();
  d.plan.soc_trace=Array.from({length:67},(_,i)=>({at:iso(first+i*900000),soc:80-i/4}));
  d.plan.soc_trace.push({...d.plan.soc_trace[0],soc:81});
  d.plan.rows=[{timestamp:iso(now),end:iso(now+1800000),soc_percent:65,battery_discharge_kw:1}];
  const html=panel.tariffTimelineHtml({},panel.tariffPlanWindow());
  assert.match(html,/Poziom naładowania od 31 gru do 1 sty/);
  assert.match(html,/00:00–16:30/);assert.match(html,/16:30–17:00/);
  assert.match(html,/class="measured"[^>]+d="M0\.0000 19\.00 L/);
  assert.doesNotMatch(html,/16:30–16:30/);
});


test("forecast explains P10 and P50 probabilities without a guarantee",()=>{
  const {panel}=fixture();const html=panel.shadowRoot.innerHTML;
  assert.match(html,/Prognoza modelu<\/h2><p class="legend" data-pv-probability><b>P10<\/b> – ostrożna prognoza: 90% szans/);
  assert.match(html,/<b>P50<\/b> – typowa prognoza: 50% szans/);
  assert.match(html,/To szacunki dostawcy prognozy, nie gwarancja/);
});


test("model chart keeps 100 percent strokes and target markers visible with space above the plot",()=>{
  const {panel}=fixture();const start=Date.parse("2026-11-10T22:00:00+01:00");
  const stamp=t=>new Date(start+t*3600000).toISOString();
  panel.payload.data.plan.targets={full:{deadline:stamp(1),soc_percent:100}};
  const chart=panel.modelChartHtml([{timestamp:stamp(0),soc_percent:100,soc_p10_percent:100},{timestamp:stamp(1),soc_percent:100,soc_p10_percent:100}],0);
  assert.match(chart,/class="model-target-marker" cx="960.0" cy="20.0" r="7"/);
  assert.match(chart,/class="model-p50" d=" M0.0,20.0 L960.0,20.0"/);
  const html=panel.shadowRoot.innerHTML;
  assert.match(html,/\.model-chart\{[^}]*margin-top:28px/);
  assert.match(html,/#model-chart\{[^}]*overflow:visible/);
});
