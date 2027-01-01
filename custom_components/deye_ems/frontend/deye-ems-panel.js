/* Deye EMS panel: native web component, no CDN, framework or external service. */
const PANEL_TAG = "deye-ems-panel-standalone";
const PANEL_VERSION = "5.2.7";
const PANEL_SECTION_STORAGE = "deye_ems:last-panel-section";
const TARIFF_COST_GROUPS=[
  ["G11",[["flat","Cała doba"]]],
  ["G12",[["low","Tania"],["high","Droga"]]],
  ["G12w",[["low","Tania"],["high","Droga"]]],
  ["G13",[["low","Poza szczytem"],["morning","Szczyt rano"],["evening","Szczyt wieczorem"]]]
];
const TARIFF_RATE_KEYS=TARIFF_COST_GROUPS.flatMap(([tariff,zones])=>zones.map(([zone])=>tariff+":"+zone));
// Offline preview and first render. Checked against tauron_prices.json in tests.
const TAURON_PRICES={"2026":{"rates":{"G11:flat":"0.97396","G12:high":"1.07684","G12:low":"0.63614","G12w:high":"1.23031","G12w:low":"0.63054","G13:evening":"1.49599","G13:low":"0.62558","G13:morning":"0.90471"},"sale":"https://bip.ure.gov.pl/download/3/20340/TauronSprzedaz.pdf#page=9","network":"https://www.tauron.pl/-/media/offer-documents/produkty/tarcza/2022_02_01_TS-GZE_InfCenyBruttoWycTarTD_G_BAZA.ashx#page=1"},"2027":{"rates":{"G11:flat":"0.96386","G12:high":"1.06934","G12:low":"0.63474","G12w:high":"1.22301","G12w:low":"0.63064","G13:evening":"1.47849","G13:low":"0.62758","G13:morning":"0.89261"},"sale":"https://bip.ure.gov.pl/download/3/21400/TauronSprzedaz.pdf#page=11","network":"https://www.tauron-dystrybucja.pl/-/media/offer-documents/dystrybucja/aktualna-taryfa/stawki-brutto-w-grupach-g-na-rok-2027.ashx"}};
const tariffCostYear=()=>new Intl.DateTimeFormat("en",{year:"numeric",timeZone:"Europe/Warsaw"}).format(Date.now());
let panelAppearance;
async function readAppearance(path){
  try{
    const response=await fetch(path,{
      cache:"no-store",mode:"same-origin",redirect:"error",signal:AbortSignal.timeout(2500),
    });
    if(!response.ok||!/^text\/css(?:;|$)/i.test(response.headers.get("content-type")||""))return;
    const css=await response.text();
    if(css.length>32768)return;
    const sheet=new CSSStyleSheet();
    sheet.replaceSync(css);
    return sheet;
  }catch{
    // A missing stylesheet must not prevent the panel from opening.
  }
}
function loadPanelAppearance(){
  // Reload stock CSS from the upgraded integration on every page load.
  // Adopt the optional user sheet last so private overrides survive updates.
  return panelAppearance??=Promise.all([
    readAppearance("/deye_ems_static/appearance.css"),
    readAppearance("/local/deye-ems/appearance.css"),
  ]);
}
function defaultDashboardRoute(hass){
  let legacy;
  try{legacy=globalThis.localStorage?.getItem("defaultPanel");}catch{}
  const configured=hass.userData?.default_panel||hass.systemData?.default_panel||legacy||
    (hass.panels?.home?"home":"lovelace");
  const [dashboard,view=""]=configured.replace(/^\/+/u,"").split("/");
  const panel=hass.panels?.[dashboard]??(dashboard==="lovelace"?hass.panels?.home:null);
  return panel?.component_name==="lovelace"?{path:panel.url_path||dashboard,view}:null;
}
function dashboardBackgroundStyles(theme,dark){
  const styles=new Map();
  if(!theme)return styles;
  const values={...theme,...theme.modes?.[dark?"dark":"light"]};
  const background=["lovelace-background","ha-panel-background","background-image","primary-background-color"]
    .find(key=>typeof values[key]==="string"&&values[key].trim());
  if(!background)return styles;
  // Resolve theme references inside the panel's own namespace so a dashboard
  // theme cannot override the application's inherited card or toolbar colors.
  const scope=name=>{
    const value=values[name.slice(2)];
    if(typeof value!=="string")return name;
    const scoped="--ems-dashboard-theme-"+name.slice(2);
    if(!styles.has(scoped)){
      styles.set(scoped,"");
      styles.set(scoped,value.replace(/\bvar\(\s*(--[-\w]+)/g,(_,dependency)=>"var("+scope(dependency)));
    }
    return scoped;
  };
  styles.set("--ems-dashboard-background","var("+scope("--"+background)+")");
  return styles;
}
const chargePauseMessages = {
  maximum_soc_reached:"Osiągnięto maksymalny SoC ładowania z sieci",
  connection_headroom_blocked: "Doładowanie z sieci wstrzymane — brak zapasu mocy na przyłączu",
  inverter_grid_headroom_blocked: "Doładowanie z sieci wstrzymane — brak zapasu mocy na porcie GRID falownika",
};
const configurationMessages={
  "configuration_reload": "Zapisana konfiguracja EMS czeka na przeładowanie. Ponów zapis lub przeładuj integrację przed włączeniem sterowania.",
  "configuration_parameters": "Uzupełnij wymagane parametry EMS przed uruchomieniem sterowania.",
  "configuration_g11_schedule": "Uzupełnij i zapisz wszystkie sześć slotów w zakładce Harmonogram G11.",
  "configuration_tariff": "Sprawdź profil taryfy, potwierdzenie umowy i zegar licznika.",
  "configuration_hardware": "Sprawdź model falownika, liczbę faz i limity sprzętu.",
  "configuration_reserve_source": "Brak prawidłowego odczytu Battery Low SOC. Sprawdź przypisaną encję i jednostkę procentową.",
  "configuration_reserve_limit": "Rezerwa SoC przekracza maksymalny cel ładowania z sieci.",
  "configuration_topology": "Zapisany układ pomiarowy jest nieprawidłowy. Sprawdź wybór w konfiguracji.",
  "configuration_owner": "Wykryto inny aktywny lub niedostępny sterownik. Sprawdź poprzednie automatyzacje EMS.",
  "configuration_pv_capacity": "Uzupełnij moc paneli PV w konfiguracji EMS.",
  "configuration_pv_reference": "Sprawdź moc referencyjną profilu PV lub użyj mocy paneli PV.",
  "configuration_ct_measurements": "W układzie Zero Export To CT sprawdź świeżość, kierunek i bilans pomiarów CT oraz portu GRID falownika.",
  "configuration_measurements": "Brak kompletu świeżych pomiarów mocy i baterii. Otwórz Diagnostykę pomiarów.",
  "configuration_tou_enabled": "Falownik nie potwierdza włączonego harmonogramu Time of Use. Sprawdź ustawienie i przypisaną encję.",
  "configuration_energy_priority": "Falownik nie potwierdza priorytetu Load First. Sprawdź ustawienie i przypisaną encję.",
  "configuration_work_mode": "Tryb pracy odczytany z falownika nie odpowiada ustawieniom EMS. Sprawdź Zero Export To Load lub Zero Export To CT.",
  "configuration_writable_sources": "Sprawdź przypisania zapisu: limit prądu oraz godziny, cele SoC i flagi Grid Charge programów TOU. Każda encja musi być dostępna i przypisana tylko raz.",
  "configuration_option_range": "Wartość ustawienia znajduje się poza dopuszczalnym zakresem.",
  "configuration_reserve_option": "Wybrana rezerwa EMS nie odpowiada zakresowi lub krokowi nastawy Battery Low SOC.",
  "configuration_reserve_busy": "Zmiana rezerwy jest chwilowo niedostępna. Sprawdź TOP BALANCE i inne sterowniki falownika.",
  "configuration_reserve_write": "Nie udało się potwierdzić przyjęcia nastawy Battery Low SOC. EMS zachowuje dotychczasową rezerwę.",
  "configuration_reserve_readback": "Brak zgodnego odczytu Battery Low SOC po zapisie. EMS zachowuje dotychczasową rezerwę."
};
const labels = {
  min_soc_percent: "Minimalny bezpieczny SoC (%)",
  capacity_kwh: "Pojemność magazynu (kWh)",
  pv_peak_kwp: "Moc paneli PV (kWp)",
  pv_forecast_reference_kwp: "Moc referencyjna profilu PV (kWp)",
  grid_import_limit_kw: "Moc przyłącza — maksymalny pobór z sieci (kW)",
  grid_phase_limit_kw: "Limit przyłącza na fazę (kW)",
  inverter_max_power_kw: "Moc falownika łącznie (kW)",
  inverter_phase_max_power_kw: "Dopuszczalna moc na fazę (kW)",
  winter_weather_soc_percent: "Zimowy cel przy słabym PV (%)",
  summer_morning_soc_percent: "Letni cel SoC przed produkcją PV (%)",
  summer_export_limit_kw: "Modelowy letni limit eksportu PV (kW)",
  discharge_max_kw: "Modelowy limit rozładowania (kW)",
  grid_max_soc_percent: "Maksymalny cel ładowania z sieci (%)"
};
const ranges = {
  min_soc_percent:[5,90,1], capacity_kwh:[1,1000,.1],
  pv_peak_kwp:[.1,1000,.1],pv_forecast_reference_kwp:[.1,1000,.1],
  grid_import_limit_kw:[1,30,.1],grid_phase_limit_kw:[.5,15,.1],
  inverter_max_power_kw:[.1,1000,.1],inverter_phase_max_power_kw:[.1,500,.1],
  winter_weather_soc_percent:[45,100,1],summer_morning_soc_percent:[5,100,1],summer_export_limit_kw:[.1,100,.1],
  discharge_max_kw:[.1,12,.1],grid_max_soc_percent:[45,100,1]
};
const reasons = {
  planned:"Plan gotowy", initializing:"Uruchamianie", shadow:"Obserwacja",
  telemetry_invalid:"Brak poprawnych, świeżych pomiarów",
  waiting_tou_zero_current_readback:"Oczekiwanie na odczyt nastawy prądu z sieci równy 0 A przed zmianą godzin TOU",
  waiting_tou_charge_off_readback:"Oczekiwanie na potwierdzenie wyłączenia ładowania przed zmianą TOU",waiting_tou_charge_defaults:"Oczekiwanie na potwierdzenie stanów Grid Charge zapisanej taryfy",waiting_g11_soc_readback:"Oczekiwanie na odczyt sześciu progów SoC G11",
  waiting_tou_clock_readback:"Oczekiwanie na odczyt godzin TOU po zmianie",waiting_tou_clock_repair_readback:"Uzgadnianie kolejności godzin TOU — czekam na świeże odczyty",tariff_program_updated:"Przygotowano nowy harmonogram TOU — trwa weryfikacja",invalid_tou_clock_readback:"Doładowanie wstrzymane. Sprawdź dostępność i kolejność sześciu godzin TOU w Home Assistant.",
  bms_blocked:"Blokada ładowania baterii", grid_headroom:"Ograniczenie poborem z sieci",
  connection_other_phase_headroom:"Ograniczenie przyłącza na fazie poza falownikiem — ładowanie wstrzymane",
  g11_slot_current_cap:"Limit prądu w aktywnym slocie G11",deye_charge_cap:"Limit prądu ustawiony w Deye", actuator_cap:"Zakres nastawy ładowania w Deye",
  inverter_grid_headroom:"Limit mocy pobieranej przez port GRID falownika",
  inverter_grid_load_headroom:"Zapas portu GRID po zasileniu LOAD",
  load_headroom:"Priorytet zasilania domu", bms_cap:"Limit baterii / falownika",converter_cap:"Limit mocy konwersji falownika",
  battery_charge_headroom:"Ograniczenie łącznej mocy ładowania baterii",
  ramp_up:"Stopniowe zwiększanie prądu", ramp_down:"Stopniowe zmniejszanie prądu",
  scheduled_hold:"Oczekiwanie na dozwolony termin korekty prądu", scheduled_setpoint:"Wyliczona bieżąca nastawa prądu",
  initial_charge_start:"Przygotowanie pierwszego startu ładowania w tanim oknie",
  scheduled_retry:"Ponowienie niepotwierdzonej nastawy", scheduled_deadband:"Zmiana mniejsza niż 10 A — utrzymanie nastawy",
  batch_wait:"Małe doładowanie odłożone bliżej końca taniego okna", target_taper:"Stopniowe zakończenie ładowania po osiągnięciu celu", maximum_soc_reached:"Osiągnięto maksymalny SoC ładowania z sieci", fresh_data_wait:"Oczekiwanie na poprawne, świeże pomiary", target_hysteresis:"Cel osiągnięty — wznowienie po spadku o 5 p.p. SoC",
  ramp_wait:"Historyczna przerwa regulacji", target_reached:"Cel SoC osiągnięty",
  pv_covers_charge_need:"PV pokrywa potrzebę ładowania",
  dispatch_retry_wait:"Oczekiwanie po niewysłanej próbie", dispatch_history_unknown:"Weryfikacja historii poleceń",
  grid_step_headroom:"Za mały zapas sieci na zwiększenie prądu", grid_start_headroom:"Ograniczenie prądu przed włączeniem ładowania",
  pending_current_invalid:"Brak poprawnego potwierdzenia poprzedniej nastawy",
  pending_readback:"Oczekiwanie na odczyt nastawy", safety_hold:"Nastawa bezpieczna",
  awaiting_readback:"Oczekiwanie na odczyt nastawy", retry_unconfirmed:"Ponowienie niepotwierdzonej nastawy",
  waiting_setting_readback:"Oczekiwanie na odczyt nastawy", deadband:"Nastawa w dopuszczalnym przedziale",
  ledger_missing_or_future:"Brak poprawnego rejestru poprzedniej próby",
  window_or_policy_blocked:"Regulator wstrzymał zwykłe doładowanie",
  hardware_mode_mismatch:"Tryby falownika wymagają sprawdzenia",
  correcting_inverter_settings:"EMS przywraca ustawienia falownika zgodne z konfiguracją",
  owner_conflict:"Działa inny sterownik", ownership_conflict:"Konflikt sterowników",
  forecast_energy_or_power_deficit:"Prognoza wskazuje niedobór energii lub mocy",
  no_grid_permission:"Brak zgody na ładowanie z sieci", solar_reserve_sufficient:"Wystarcza zapas ze słońca"
};
const esc = v => String(v ?? "—").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const numeric = v => (typeof v === "number" || typeof v === "string" && v.trim() !== "") && Number.isFinite(Number(v)) ? Number(v) : null;
const num = (v,d=1) => numeric(v) === null ? "—" : numeric(v).toLocaleString("pl-PL",{maximumFractionDigits:Math.min(d,2)});
const time = v => v && Number.isFinite(new Date(v).getTime()) ? new Date(v).toLocaleString("pl-PL",{timeZone:"Europe/Warsaw",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit"}) : "—";
const soc = value => {const n=numeric(value);return n!==null&&n>=0&&n<=100?n:null;};
const releaseVersion = value => typeof value==="string"&&/^(0|[1-9]\d{0,4})\.(0|[1-9]\d{0,4})\.(0|0[1-9]|[1-9]\d{0,4})$/.test(value)?value:null;
const compareVersions = (a,b) => {const left=a.split(".").map(Number),right=b.split(".").map(Number);for(let i=0;i<3;i++)if(left[i]!==right[i])return Math.sign(left[i]-right[i]);return 0;};
const updateTimestamp = value => typeof value==="string"&&/^\d{4}-\d{2}-\d{2}T.*(?:Z|[+-]\d{2}:\d{2})$/.test(value)&&Number.isFinite(Date.parse(value))?Date.parse(value):null;
const STORE_REPOSITORY_ID="1451991710",STORE_REPOSITORY_NAME="gaszu/deye-ems";
const storeVersion=value=>releaseVersion(typeof value==="string"&&value.startsWith("v")?value.slice(1):value);
const solcastFields = {
  api_key:"Klucz API Solcast",resource_ids:"Identyfikatory instalacji (puste: wykrywanie)",
  poll_interval_minutes:"Odstęp pobierania (minuty)",max_requests_per_day:"Limit zapytań na dobę UTC",
  initial_requests_used:"Zapytania już wykorzystane dziś na koncie (UTC)",dampening_factor:"Stały mnożnik korekty",
  hourly_factors:"24 mnożniki godzinowe (puste: 1)",source_entry:"Integracja Solcast do importu",
  accept_manual_calibration:"Rozumiem zakres importu i brak dalszego samouczenia"
};
const solcastMessages = {
  invalid_solcast:"Sprawdź klucz, identyfikatory, limity i mnożniki. Podaj dokładnie 24 poprawne mnożniki albo pozostaw pole puste.",
  import_calibration_required:"Potwierdź zakres importowanej kalibracji przed zapisaniem.",
  no_solcast_to_import:"Nie znaleziono skonfigurowanej integracji Solcast do importu. Możesz połączyć konto ręcznie.",
  solcast_import_incomplete:"Brakuje poprawnego odczytu kalibracji źródłowej. Uzupełnij ją w źródle albo połącz konto ręcznie.",
  stop_before_mapping:"Przełącz EMS w tryb obserwacji przed zmianą Solcast.",
  already_in_progress:"Kreator jest już otwarty. Zamknij poprzednią konfigurację i spróbuj ponownie."
};
const seasonNames={winter:"Zima",spring:"Wiosna",summer:"Lato",autumn:"Jesień"};
const seasonIcons={
  winter:"M12 2v20 M3.34 7l17.32 10 M3.34 17L20.66 7 M9 4l3 3 3-3 M9 20l3-3 3 3 M4 10l4-.3-1.6-4 M20 14l-4 .3 1.6 4 M20 10l-4-.3 1.6-4 M4 14l4 .3-1.6 4",
  spring:"M12 21v-7C4 15 3 11 3 7c7 0 9 2 9 7 0-7 3-10 9-10 0 6-2 9-9 10 M7 21h10",
  summer:"M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0 M12 2v2 M12 20v2 M2 12h2 M20 12h2 M5 5l1 1 M18 18l1 1 M5 19l1-1 M18 6l1-1",
  autumn:"M5 18C0 7 13 8 20 3c1 10-2 19-15 15z M3 21l12-10 M10 15l4 .4"
};
// Group by the part of the installation a person is checking. Explicit keys
// keep configuration fields and arbitrary payload metadata out of the list.
function sourceActive(key,o={}){
  // Older payloads and offline fixtures can still carry dormant mappings.
  const h=o.hardware_profile||{};
  if(key==="asymmetric_phase_feeding"||/^(grid|load)_l[123]_power$/.test(key))return Number(h.phases??o.inverter_phases)!==1;
  return !/^ct_grid_l[123]_power$/.test(key)||Number(h.connection_phases??o.connection_phases)!==1;
}
const sourceGroups=[
  ["battery","Bateria","M3 6h16v12H3z M22 10v4 M7 10v4 M11 10v4 M15 10v4",
    ["soc","voltage","battery_power","battery_low_soc","bms_charge_current","bms_blocking_charge","battery_alarm","battery_fault"]],
  ["inverter","Falownik","M4 3h16v18H4z M7 8h10 M7 15c4-8 6 8 10 0",
    ["grid_current_number","max_charge_current_number","work_mode","energy_priority","solar_sell","asymmetric_phase_feeding"]],
  ["power","Sieć i dom","M2 11l10-8 10 8 M5 10v11h14V10 M13 10l-3 5h4l-3 4",
    ["grid","load","ct_grid"].flatMap(port=>[port+"_power",...[1,2,3].map(phase=>port+"_l"+phase+"_power")])],
  ["solar","Fotowoltaika","M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0 M12 2v2 M12 20v2 M2 12h2 M20 12h2 M5 5l1 1 M18 18l1 1 M5 19l1-1 M18 6l1-1",
    ["pv_power","pv_today","pv_tomorrow","pv_day3"]],
  ["tou","Godziny TOU","M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M12 6v6l4 2",
    ["tou_enabled",...[1,2,3,4,5,6].flatMap(slot=>["time","soc","gc"].map(field=>"tou_"+field+"_"+slot))]],
  ["loads","Odbiorniki","M8 3v5 M16 3v5 M5 8h14 M6 8v4a6 6 0 0 0 12 0V8 M12 18v4",
    []]
];
const panelLineIcon=path=>'<svg class="panel-line-icon" aria-hidden="true" viewBox="0 0 24 24"><path d="'+path+'"/></svg>';
const sourceLabels = {
  battery_alarm:"Alarm baterii",battery_fault:"Błąd baterii",
  soc:"SoC baterii",voltage:"Napięcie baterii",battery_power:"Moc baterii",charge_power:"Zgodność czasowa pomiarów mocy",bms_charge_current:"Dopuszczalny prąd ładowania baterii",bms_blocking_charge:"Blokada ładowania baterii",
  grid_power:"Moc portu GRID",load_power:"Moc LOAD",grid_current_number:"Nastawa prądu ładowania z sieci",max_charge_current_number:"Maksymalny prąd ładowania Deye",battery_low_soc:"Battery low SOC",
  ct_grid_power:"Wymiana z siecią na CT",pv_power:"Rzeczywista łączna moc PV",pv_today:"Prognoza PV na dziś",pv_tomorrow:"Prognoza PV na jutro",pv_day3:"Prognoza PV na pojutrze",

  solar_sell:"Sprzedaż energii PV",tou_enabled:"Harmonogram TOU",energy_priority:"Priorytet energii",work_mode:"Tryb pracy falownika",asymmetric_phase_feeding:"Bilansowanie faz GRID"
};
const sourceMessages = {
  source_group_changed:"Przypisania zmieniły się. Otwórz edycję ponownie.",
  invalid_group_entity:"Wybierz istniejącą encję właściwego typu.",
  source_entity_missing:"Encja nie istnieje w HA. Popraw identyfikator lub usuń przypisanie.",
  source_entity_domain:"Nieprawidłowy typ encji. Wybierz właściwą domenę.",
  source_group_unchanged:"Nie zmieniono przypisań.",
  invalid_entity_prefix:"Wpisz prefiks bez domeny, np. deye_dom_. Użyj liter a–z, cyfr i podkreśleń.",
  invalid_battery_source_profile:"Wybierz źródło danych baterii z listy.",
  stop_before_mapping:"Przełącz EMS w tryb obserwacji przed zmianą prefiksu lub przypisań.",
  already_in_progress:"Kreator jest już otwarty. Zamknij poprzednią konfigurację i spróbuj ponownie."
};
const hardwareLabels={inverter_model:"Model falownika",inverter_phases:"Liczba faz falownika (dla konfiguracji własnej)",connection_phases:"Liczba faz przyłącza",inverter_phase:"Faza podłączenia falownika jednofazowego",confirm_model:"Potwierdzam zapis wybranego modelu i ograniczeń po sprawdzeniu podglądu"};
const hardwareMessages={
  stop_before_mapping:"Przełącz EMS w tryb obserwacji przed zmianą modelu falownika.",
  invalid_inverter_model:"Wybierz dostępny model lub konfigurację własną.",
  invalid_inverter_phases:"Wybierz jedną lub trzy fazy falownika.",
  invalid_connection_phases:"Liczba faz przyłącza musi odpowiadać podłączeniu falownika.",
  invalid_inverter_phase:"Wybierz poprawną fazę podłączenia; dla przyłącza jednofazowego wybierz L1.",
  inverter_model_phase_mismatch:"Liczba faz nie odpowiada wybranemu modelowi.",
  invalid_inverter_limits:"Sprawdź limity mocy falownika.",
  confirm_model_required:"Sprawdź podgląd i zaznacz potwierdzenie przed zapisaniem.",
  already_in_progress:"Kreator jest już otwarty. Zamknij poprzednią konfigurację i spróbuj ponownie."
};


const TAURON_TARIFF_IDS=new Set(["tauron_g11_2026","tauron_g13_2026","tauron_g12w_2026","tauron_g12_2026"]);
const DYNAMIC_RESERVE_PROFILES=new Set(["tauron_g12_2026","tauron_g12w_2026","tauron_g13_2026","tauron_g12as_2026","tauron_g13s_2026"]);
const tariffLabels={operator_id:"Operator sieci dystrybucyjnej",profile_id:"Taryfa zgodna z umową",clock_basis:"Zegar przełączania stref",confirm_tariff:"Potwierdzam operatora, taryfę, zegar i przedstawiony harmonogram"};
const tariffMessages={tariff_selection_restricted:"Obecnie można wybrać tylko TAURON: G11, G13, G12w lub G12. Dotychczasowa konfiguracja nie została zmieniona.",confirm_tariff:"Sprawdź podgląd i zaznacz potwierdzenie przed zapisaniem.",tariff_configuration_changed:"Konfiguracja zmieniła się w trakcie podglądu. Otwórz kreator ponownie.",tariff_operator_mismatch:"Taryfa nie odpowiada wybranemu operatorowi.",tariff_profile_unavailable:"Ta taryfa nie ma zweryfikowanego harmonogramu dostępnego do sterowania.",tariff_outside_validity:"Profil nie obowiązuje w bieżącej dacie. Wybierz aktualny profil.",legacy_tariff_clock_unchanged:"Dotychczasowy własny profil zachowuje czas lokalny.",stop_before_mapping:"Przełącz EMS w tryb obserwacji przed zmianą taryfy.",invalid_tariff_operator:"Nowy wybór taryfy jest dostępny tylko dla TAURON Dystrybucja.",invalid_tariff_profile:"Wybierz taryfę dostępną dla wybranego operatora.",invalid_tariff_clock_basis:"Potwierdź sposób odmierzania czasu przez licznik: czas lokalny albo stały CET.",confirm_tariff_required:"Sprawdź podgląd i zaznacz potwierdzenie przed zapisaniem.",tariff_preview_changed:"Ustawienia lub harmonogram zmieniły się. Otwórz kreator ponownie i sprawdź aktualny podgląd.",already_in_progress:"Kreator jest już otwarty. Zamknij poprzednią konfigurację i spróbuj ponownie."};

/* Optional presentation only. Keep the native panel structure and controls. */
const TECHNICAL_PANEL_CSS = `
#ems-seasons{container-type:inline-size}
#ems-seasons [data-period=winter]{--season-accent:#9ddcff}
#ems-seasons [data-period=spring]{--season-accent:#84ebbe}
#ems-seasons [data-period=summer]{--season-accent:#ffdb78}
#ems-seasons [data-period=autumn]{--season-accent:#ffb285}
.season-summary,.season-base{display:grid;grid-template-columns:1fr 1.65fr 1.2fr;align-items:center;color:var(--console-ink);font-variant-numeric:tabular-nums}
.season-summary{background:#0b2249a3;border:1px solid #7998c77a;border-radius:7px;padding:18px 0}
.season-summary>div{padding-inline:22px;min-width:0}
.season-summary>div+div{border-inline-start:1px solid #789bc65e}
.season-now,.season-base>div{display:flex;align-items:center;gap:14px}
.season-now svg,.season-base svg{width:26px;height:26px;color:var(--season-accent)}
.season-now svg{width:42px;height:42px;stroke-width:1.45}
.season-summary span,.season-base span{display:block;color:var(--console-muted);font-size:14px}
.season-summary strong,.season-base strong{display:block;margin-top:3px;font-size:21px;line-height:1.3}
.season-now strong{color:var(--season-accent);font-size:27px}
.season-next small{display:inline-block;font-size:16px;font-weight:500;margin-inline-start:5px}
.season-share{display:grid;grid-template-columns:1fr auto;align-items:center;gap:8px}
.season-share strong{margin:0;color:#9ddcff}
.season-share>div{grid-column:1/-1;background:#58729570;border-radius:4px}
.season-share i{background:#8ad6ff;display:block;height:7px;border-radius:4px}
#ems-seasons>.ems-section-heading{margin-block-start:18px}
.season-heading{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px 18px;margin:18px 0 10px}
#ems-seasons .season-section-heading{font-size:19px!important;font-weight:650!important;line-height:1.35;color:var(--primary-text-color);margin:0 0 8px!important}.season-heading h3{margin:0!important}
#season-edit{border-color:#7896bc;background:#19355b;color:var(--console-ink);padding:7px 14px}
#season-edit:hover{background:#234876}
.season-base{grid-template-columns:repeat(4,minmax(0,1fr));gap:4px}
.season-base>div{border-block-start:3px solid var(--season-accent);background:#10254591;padding:13px 18px;border-radius:3px}
.season-base strong{font-size:17px}
.season-adjust,#season-evidence{margin:18px 0 0;padding:0;border-top:1px solid #789bc65e;padding-top:14px}
.season-adjust .panel-info-list{margin:8px 0 10px}.season-retention-form{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,180px),1fr));gap:10px;align-items:end}.season-retention-form label{display:grid;gap:4px;font-size:15px}.season-retention-form input{width:100%;min-width:0}
#season-evidence .season-data{margin-top:8px}
#ems-seasons .season-note{font-size:13px;line-height:1.5;color:var(--console-muted);margin:10px 0 0}
#ems-seasons :is(button,summary):focus-visible{outline:2px solid #ffe08c;outline-offset:2px}
@container(max-width:850px){
 .season-summary{grid-template-columns:1fr 1.35fr;padding:12px 0;row-gap:12px}
 .season-summary>div{padding-inline:14px}
 .season-summary .season-share{grid-column:1/-1;border:0;gap:7px}
 .season-next small{display:block;margin:0;font-size:14px}
 .season-base{grid-template-columns:repeat(2,minmax(0,1fr))}
 #season-evidence .season-data{grid-template-columns:repeat(2,minmax(0,1fr))}
}
@container(max-width:520px){
 .season-summary{grid-template-columns:1fr 1.3fr}
 .season-summary>div{padding-inline:10px}
 .season-now,.season-base>div{gap:7px}
 .season-now svg,.season-base svg{width:21px;height:21px}
 .season-summary strong{font-size:18px}
 .season-summary span,.season-base span,.season-next small{font-size:12px}
 .season-base>div{padding:10px 8px}
 .season-base strong{font-size:14px}
}
@container(max-width:280px){
 .season-now svg,.season-base svg{display:none}
 #season-edit{font-size:13px;padding:6px 8px}
}
.source-panel{container-type:inline-size}
.source-heading,.source-meta{display:flex;align-items:center;flex-wrap:wrap;gap:6px 20px}
.source-heading{justify-content:space-between;margin-bottom:14px}
.source-heading h2{margin-bottom:0!important}
.source-meta{margin-top:5px;font-size:13px;color:var(--console-muted);overflow-wrap:anywhere}
.source-meta b{margin-inline-start:5px;color:var(--console-ink)}
.source-heading #sources-open{display:inline-flex;align-items:center;gap:8px;min-height:36px;padding:7px 12px;color:var(--console-ink);background:#19355b;border-color:#7896bc;font-size:14px}
.source-heading #sources-open:hover{background:#234876}
.source-browser{display:grid;gap:12px}
.source-groups{display:grid;grid-template-columns:repeat(auto-fit,minmax(138px,1fr));gap:5px}
.source-groups button{display:flex;align-items:center;justify-content:center;gap:9px;min-width:0;min-height:42px;padding:8px 6px;border:1px solid #6f9bc04d;color:#dae8ff;background:#152c4d99;font-size:14px;font-weight:550;box-shadow:none}
.source-actions{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
#source-identifiers{background:transparent;color:#ade5ff;font-size:14px;padding:8px;border-color:transparent}
#source-identifiers:hover{background:#152c4d99}
.source-groups button:hover:not(:disabled){background:#285183}
.source-groups button[aria-pressed="true"],.source-groups button[aria-pressed="true"]:hover{color:#fff;border-color:#56c9b5;background:linear-gradient(112deg,#116858,#13505b);box-shadow:inset 3px 0 #83eed4}
.panel-line-icon{height:19px;width:19px;flex:none;stroke:currentColor;fill:none;stroke-width:1.75;stroke-linecap:round;stroke-linejoin:round}
.source-heading .panel-line-icon{width:16px;height:16px}
.source-sheet{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));column-gap:24px;min-width:0}
.source-sheet[hidden]{display:none}
.source-record{display:grid;grid-template-columns:minmax(0,1fr) fit-content(47%);padding:13px 15px;gap:3px 12px;align-items:center;color:var(--console-ink);font-size:15px;line-height:1.35;overflow-wrap:anywhere;border-bottom:1px solid #a8c5ed30;background:#0d234447}
.source-record>:nth-child(2),.source-record strong .history-value{text-align:end}
.source-record .source-id,.source-record .source-note{grid-column:1/-1}
.source-record .source-note .history-value{display:block;width:100%;text-align:start}
.source-record .source-id:empty,#source-readings[data-expanded=false] .source-id{display:none}
.source-record:hover,.source-record:focus-within{background:#688eb62b}
.source-record strong{font-size:16px;font-variant-numeric:tabular-nums;color:#9aefdc}
.source-record .source-missing{font-size:14px;color:#ffdd91}
.source-record .source-empty{color:var(--console-muted);font-size:13px}
.source-record code{font:12.5px/1.45 ui-monospace,Consolas,monospace;color:#c5d8f4}
.source-panel .history-value{max-width:100%;min-width:0;white-space:normal;overflow-wrap:anywhere}
.source-panel button:focus-visible{outline:2px solid #ffe08c;outline-offset:2px}
#sources-editor,#loads-section{scroll-margin-top:calc(var(--ems-ha-offset,56px) + var(--ems-sticky-height,120px) + 12px)}
.source-edit-tools{grid-column:1/-1;display:flex;align-items:center;gap:12px;flex-wrap:wrap;justify-content:space-between;margin-bottom:10px}.source-edit-tools button{margin-inline-start:auto}
.source-edit-tools button{padding:9px 14px;background:#165950;color:white;border:1px solid #53baa9}
.source-edit-tools button:hover:not(:disabled){background:#18776b}
.source-edit-tools span{font-size:13px;color:var(--console-muted)}
.source-changes{padding-inline-start:20px;overflow-wrap:anywhere}
.source-changes li{margin-block:10px}
.source-editor .fields{grid-template-columns:repeat(auto-fit,minmax(min(345px,100%),1fr))}
.source-editor{border-block-start:1px solid var(--console-line);padding-block:14px}
.source-editor fieldset{min-inline-size:0}.source-editor h4{margin:0 0 12px}
.source-editor .other-sources{margin-top:12px}.source-editor .other-sources summary{cursor:pointer;padding:8px 0}
.source-editor .other-sources summary:focus-visible{outline:2px solid currentColor;outline-offset:3px}
@container(max-width:890px){
 .source-groups{grid-template-columns:repeat(3,minmax(0,1fr))}
 .source-groups button{justify-content:center;padding:8px 4px;gap:6px}
 .source-sheet{grid-template-columns:minmax(0,1fr)}
}
@container(max-width:495px){
 .source-heading{gap:10px}.source-actions{width:100%;justify-content:space-between;gap:4px}
 .source-heading #sources-open,#source-identifiers{font-size:13px;padding:7px 5px}
 .source-meta{gap:4px 14px}.source-meta b{margin-inline-start:3px}
 .source-groups{gap:5px}.source-groups button{flex-direction:column;gap:4px;font-size:12px;line-height:1.2}
 .source-record{font-size:13px;padding:9px 10px}.source-record strong{font-size:15px}
 .source-record code{font-size:12px}
}
@container(max-width:270px){.source-groups{grid-template-columns:repeat(2,minmax(0,1fr))}}
:host{--console-line:#617fbc;--console-panel:#192d50;--console-ink:#f4f8ff;--console-muted:#d1dff6;--console-cyan:#63dfc7;--ems-surface:var(--console-panel);color:var(--console-ink)}
main{max-width:1450px!important;margin:auto;padding:22px 28px 60px!important}
.ems-controls{min-height:0;margin-bottom:20px;padding:8px 12px;border-radius:6px;background:linear-gradient(115deg,#124d56,#253e77 60%,#48336e);border-color:var(--console-line);backdrop-filter:none}
.ems-controls .pill,.ems-controls #mode{font-size:13px;padding:8px 12px;border-radius:5px}
.ems-current-message .notice,.ems-content [data-severity]{font-size:13px;padding:5px 10px!important;border-radius:3px}
.ems-side-nav{padding:9px 0;border:1px solid var(--console-line);border-radius:6px;background:linear-gradient(155deg,#294776,#1a2c50);gap:1px}
.ems-side-nav a{font-size:13px;font-weight:550;border-radius:0;padding:10px 13px;border-inline-start:3px solid transparent}
.ems-side-nav a:hover,.ems-side-nav a:focus-visible{border-inline-start-color:var(--console-cyan);background:#223648;color:var(--console-cyan)}
/* Use a saturated ramp and a matching frame on each semantic surface. */
section,article{border:1px solid var(--console-card-line,var(--console-line))!important;border-radius:6px!important;box-shadow:none!important;background:linear-gradient(145deg,var(--console-card-start,#2d4d85),var(--console-card-end,#192d50) 82%)!important}
.meter-info{--console-card-start:#624921;--console-card-end:#322c32;--console-card-line:#bb8f4b}
.meter-load{--console-card-start:#284e98;--console-card-end:#1a305b;--console-card-line:#678fda}
.meter-good{--console-card-start:#165b50;--console-card-end:#17374a;--console-card-line:#54ae99}
.meter-target{--console-card-start:#285d46;--console-card-end:#1a383c;--console-card-line:#64aa7d}
.meter-alert{--console-card-start:#70344b;--console-card-end:#3d253f;--console-card-line:#d77e9e}
section{padding:16px 18px!important;margin-bottom:14px!important}
h2{font-size:19px!important;font-weight:650!important;margin:0 0 13px!important}
h3{font-size:15px!important}.grid.stats strong,.meter-tile strong{font-variant-numeric:tabular-nums;font-size:28px!important}
.grid.stats{gap:9px;margin-bottom:12px}.grid.stats article,.meter-tile{padding:14px!important}
.meter-tile .label,.sub,.legend{color:var(--console-muted)!important}
/* Draw the accent inside the card so differently colored borders never meet at its rounded corners. */
.grid.stats article:first-child{position:relative}
.grid.stats article:first-child::before{content:"";position:absolute;inset:4px 6px auto;height:2px;border-radius:1px;background:var(--console-cyan);pointer-events:none}
.meter-phases div,.load-reading{background:#13202d!important;border-radius:4px!important}
.panel-info-list{gap:3px!important}.panel-info-list li{border-radius:3px!important;padding:8px 10px!important}
table{font-variant-numeric:tabular-nums}th{background:#13202d}tr:hover td{background:#243647}
button,.button-link{border-radius:5px!important}
.model-p50{stroke:#40ce91}.model-p10{stroke:#f3b359;stroke-dasharray:6 3}.model-target-marker{fill:#63b5ef;stroke:var(--primary-background-color);stroke-width:1}.model-key{display:flex;flex-wrap:wrap;gap:8px 18px;font-size:13px;margin:12px 0}.target-projection{display:grid;gap:8px;margin-top:12px}.target-scenario{display:grid;grid-template-columns:1fr auto;gap:4px 8px;align-items:center;font-size:13px}.target-scenario b{font-size:15px}.target-gauge{grid-column:1/-1;height:6px;border-radius:4px;background:var(--divider-color);overflow:hidden}.target-gauge i{display:block;height:100%;border-radius:4px}.target-gauge .p10{background:#f3b359}.target-gauge .p50{background:#40ce91}.target-risk{font-size:13px;line-height:1.35;margin:5px 0 0}.target-risk[data-target-risk=warning]{color:#f3b359}.target-risk[data-target-risk=ok]{color:#40ce91}.model-key span::before{content:"";display:inline-block;width:20px;height:0;margin-right:5px;vertical-align:middle;border-top:3px solid currentColor}.model-key .key-p10::before{border-top-style:dashed}.model-key .key-target::before{width:9px;height:9px;border:0;border-radius:50%;background:currentColor}.key-p50{color:#40ce91}.key-p10{color:#f3b359}.key-target{color:#63b5ef}#model-chart .model-reserve-line{stroke:var(--ems-reserve-line,#e2a351);stroke-dasharray:7 7;stroke-width:1.5}.key-reserve{color:var(--ems-reserve-line,#e2a351)}.model-key .key-reserve::before{width:20px;height:0;border-top:2px dashed var(--ems-reserve-line,#e2a351);background:none;border-radius:0}
/* A card's heading, primary action and explanatory content use one layout.
   On narrow screens the title and action wrap internally, not onto separate rows. */
.ems-section-heading{display:flex;align-items:center;justify-content:space-between;gap:8px 12px;flex-wrap:nowrap;margin:0 0 12px;min-width:0}
.ems-section-heading>h2,.ems-section-heading>h3{margin:0!important;font-size:19px!important;font-weight:650!important;line-height:1.35;color:var(--primary-text-color);flex:1 1 0;min-width:0;overflow-wrap:anywhere}
.ems-section-actions{display:flex;align-items:center;justify-content:flex-end;gap:6px;flex-wrap:wrap;flex:0 1 auto;max-width:55%;min-width:0;margin-inline-start:auto}
.ems-section-actions>:is(button,.button-link){margin:0!important;min-width:0;max-width:100%;overflow-wrap:anywhere;text-align:center}.ems-section-actions .panel-line-icon{width:16px;height:16px;flex:none;margin-inline-end:6px}#ems-seasons .ems-section-heading>h3{margin:0!important}
@media(max-width:420px){.ems-section-heading{gap:6px 8px}.ems-section-actions{max-width:56%}}
/* All operational actions follow the main EMS Start/Stop control. */
:is(button,.button-link):not([data-history-entity],.flow-hour,.ems-scroll-views,#ems-ha-menu,.ems-menu-toggle,.source-groups button,[data-dismiss-hardware-notice]){
 font-size:13px!important;font-weight:600!important;line-height:1.2!important;min-height:32px!important;
 padding:8px 12px!important;border-radius:5px!important;border-width:1px!important;
 border-style:solid!important;max-width:100%;white-space:normal;box-sizing:border-box
}
:is(button,.button-link):not([data-history-entity],.flow-hour,.ems-scroll-views,#ems-ha-menu,.ems-menu-toggle,.source-groups button,[data-dismiss-hardware-notice]):not(:disabled):not([aria-disabled=true]){
 background:var(--ems-action-bg)!important;
 color:var(--ems-action-color)!important;
 border-color:var(--ems-action-border)!important;box-shadow:var(--ha-button-box-shadow,none)!important
}
:is(button,.button-link):not([data-history-entity],.flow-hour,.ems-scroll-views,#ems-ha-menu,.ems-menu-toggle,.source-groups button,[data-dismiss-hardware-notice]):hover:not(:disabled):not([aria-disabled=true]){
 background:var(--ems-action-hover)!important
}
`;

class DeyeEMSPanel extends HTMLElement {
  telemetryExpanded=false;telemetryFaultExpanded=false;telemetryFaultAt=null;
  activePanelSection="ems-overview";
  settingsExpanded=false;settingsElement=null;
  actionError=null;savedWizardNotice="";
  tariffOpen=false;tariffBusy=false;tariffCommitting=false;tariffFlow=null;
  tariffDraft={};tariffSelection="";tariffError="";tariffNotice="";tariffSequence=0;tariffCatalog=null;
  hardwareOpen=false;hardwareBusy=false;hardwareCommitting=false;hardwareFlow=null;
  hardwareDraft={};hardwareError="";hardwareNotice="";hardwareSequence=0;
  storeSyncSequence=0;storeSyncFlight=null;storeSyncAttempts=new Map();storeSyncTimer=null;storeRequestCancel=null;storeSyncStatus="";
  constructor(){super();this.attachShadow({mode:"open"});this.busy=false;this.error="";this.payload=null;this.drafts={};this.requestSequence=0;this.loadDraft=null;this.loadDelete=null;this.loadError="";this.solcastOpen=false;this.solcastBusy=false;this.solcastCommitting=false;this.solcastFlow=null;this.solcastDraft={};this.solcastSecret="";this.solcastError="";this.solcastNotice="";this.solcastSequence=0;this.solcastConfirmDisable=false;this.solcastRefreshTimer=null;this.solcastSavedAt=0;this.updatesBusy=false;this.updatesError="";this.updatesSequence=0;this.sourceOpen=false;this.sourceBusy=false;this.sourceCommitting=false;this.sourceFlow=null;this.sourceDraft={};this.sourceError="";this.sourceNotice="";this.sourceSequence=0;}
  set hass(value){
    this._hass=value;
    if(!this.isConnected)return;
    this.syncDashboardBackground();
    if(!this.started){this.startStatusRefresh();return;}
    // HA pushes native entity changes. Refresh on EMS state changes, not on
    // every unrelated sensor report; actual decisions still come from status.
    const signature=this.statusEntitySignature();
    if(signature!==this.statusSignature){
      this.statusSignature=signature;
      if(this.statusFlight||this.busy)this.statusRefreshQueued=true;
      else void this.refresh();
    }
  }
  statusEntitySignature(){
    const ids=this.payload?.history_entities||{};
    return JSON.stringify(["runtime_message","engine_mode"].map(key=>{
      const state=this._hass?.states?.[ids[key]];
      return [ids[key],state?.state,state?.last_updated,state?.attributes?.komunikaty];
    }));
  }
  startStatusRefresh(){
    this.started=true;this.statusSignature=this.statusEntitySignature();
    void this.refresh();
    // Read-only fallback also works if a native entity was disabled or renamed.
    this.timer=setInterval(()=>void this.refresh(),3000);
    this.statusVisibility=new AbortController();
    globalThis.document?.addEventListener("visibilitychange",()=>{
      if(globalThis.document.visibilityState==="visible")void this.refresh();
    },{signal:this.statusVisibility.signal});
  }
  connectedCallback(){void this.applyPanelAppearance();this.syncDashboardBackground();if(this._hass&&!this.started)this.startStatusRefresh();else this.render();}
  disconnectedCallback(){this.costSeq=(this.costSeq??0)+1;this.costSignature=null;this.tariffCostBusy=false;this.dashboardBackgroundRequest=null;this.dashboardTabsObserver?.disconnect();this.panelScrollListeners?.abort();this.panelScrollListeners=null;++this.updatesSequence;this.updatesBusy=false;this.cancelStoreSync();clearInterval(this.timer);this.statusVisibility?.abort();this.started=false;++this.requestSequence;this.statusRefreshQueued=false;this.statusFlight=null;void this.cancelSolcast(false,true);void this.cancelSources(false,true);void this.cancelHardware(false,true);void this.cancelTariff(false,true);void this.finishConfigurationEdit();}
  syncDashboardBackground(){
    if(this.dashboardEmbedded)return;
    const hass=this._hass, themes=hass?.themes;
    // Home Assistant already applies the global theme to the native panel.
    // A view theme lives in Lovelace, so read it separately in the default theme.
    const route=themes?.theme==="default"?defaultDashboardRoute(hass):null;
    let request=this.dashboardBackgroundRequest;
    if(route&&(!request||request.path!==route.path||request.view!==route.view||request.connection!==hass.connection||
        (request.retryAt&&Date.now()>=request.retryAt))){
      request={...route,connection:hass.connection};
      this.dashboardBackgroundRequest=request;
      void this.readDashboardBackground(request,hass);
    }
    const theme=route&&request?.theme?themes.themes?.[request.theme]:null;
    const dark=themes?.darkMode===true;
    if(this.dashboardBackgroundTheme===theme&&this.dashboardBackgroundDark===dark)return;
    this.dashboardBackgroundTheme=theme;
    this.dashboardBackgroundDark=dark;
    const styles=dashboardBackgroundStyles(theme,dark);
    for(const key of this.dashboardBackgroundProperties??[])if(!styles.has(key))this.style.removeProperty(key);
    for(const [key,value] of styles)this.style.setProperty(key,value);
    this.dashboardBackgroundProperties=[...styles.keys()];
  }
  async readDashboardBackground(request,hass){
    try{
      const config=await hass.callWS({type:"lovelace/config",url_path:request.path,force:false});
      if(this.dashboardBackgroundRequest!==request)return;
      const views=Array.isArray(config?.views)?config.views:[];
      const view=views.find((item,index)=>item&&(item.path===request.view||String(index)===request.view))??
        views.find(item=>item&&!item.subview&&item.visible!==false&&
          (!Array.isArray(item.visible)||item.visible.some(visibility=>visibility.user===hass.user?.id)));
      request.theme=view?.theme??config?.theme;
      this.syncDashboardBackground();
    }catch{
      // Theme lookup must not block telemetry or controls on a slow connection.
      request.retryAt=Date.now()+30000;
    }
  }
  async applyPanelAppearance(){
    if(typeof CSSStyleSheet!=="function"||!this.shadowRoot.adoptedStyleSheets)return;
    const sheets=(await loadPanelAppearance()).filter(Boolean);
    const existing=this.shadowRoot.adoptedStyleSheets;
    const pending=sheets.filter(sheet=>!existing.includes(sheet));
    if(pending.length)this.shadowRoot.adoptedStyleSheets=[...existing,...pending];
  }
  async refresh(){
    if(!this._hass||this.busy||this.statusFlight)return;
    // Do not renew a lease merely because a stale browser remembers its ID.
    // The configuration section must actually own an open editor.
    if(this.configurationEditId&&!this.configurationEditorOpen()){
      await this.closeConfigurationEditors();
      return;
    }
    const request=++this.requestSequence;
    const flight={};this.statusFlight=flight;
    let timeout;
    try{
      // Do not start overlapping polls or let a slow response invalidate every
      // earlier response. A lost WebSocket response must not freeze the panel.
      const payload=await Promise.race([
        this._hass.callWS({type:"deye_ems/status",...(this.configurationEditId&&
          globalThis.document?.visibilityState!=="hidden"?{edit_id:this.configurationEditId}:{})}),
        new Promise((_,reject)=>{timeout=setTimeout(()=>reject(new Error("status_timeout")),8000);})
      ]);
      if(request!==this.requestSequence||this.busy)return;
      this.payload=this.mergeUpdateStatus(payload);this.error="";this.statusReadFailed=false;
      if(this.configurationEditId&&payload?.configuration_edit_valid===false){
        // Core restart or an expired lease must not show a fictitious active
        // edit or replay a draft against a replacement controller.
        this.configurationEditId=null;
        this.configurationEditSection=null;
        // Preserve non-secret unsaved values until the operator explicitly
        // closes or reopens the editor; do not renew or replay the old lease.
        this.clearSolcastSecret();
        this.error="Sesja edycji wygasła. Zakończ edycję i otwórz ustawienia ponownie.";
      }
    }catch{
      if(request!==this.requestSequence||this.busy)return;
      this.statusReadFailed=true;this.error="Brak połączenia ze stanem EMS. Ponawiam odczyt automatycznie.";
    }finally{
      clearTimeout(timeout);
      if(this.statusFlight===flight)this.statusFlight=null;
    }
    void this.syncStoreMetadata();
    // The tariff calculator has unsaved form values. Keep its DOM intact but
    // do not stop the live message and mode header while editing those fields.
    if(this.shadowRoot.activeElement?.closest?.("#tariff-cost-form")||this.shadowRoot.activeElement?.closest?.("#simulation-form")){this.refreshLiveHeader();this.refreshTariffTimeline();}
    else this.render();
    if(this.statusRefreshQueued&&!this.busy){
      this.statusRefreshQueued=false;void this.refresh();
    }
  }
  refreshLiveHeader(){
    const messages=this.shadowRoot.querySelector(".ems-current-message");
    const mode=this.shadowRoot.querySelector(".mode-controls");
    if(!messages||!mode)return;
    messages.innerHTML=this.hardwareNoticesHtml()+this.runtimeMessagesHtml()+this.seasonStatusHtml();
    mode.innerHTML=this.modeControlsHtml();
    this.bindLiveControls(messages,mode);
  }
  refreshTariffTimeline(){
    const old=this.shadowRoot.querySelector(".tn-wrap"),calendar=this.payload?.options?.tariff_calendar;
    if(!old||!calendar||typeof calendar!=="object"||Array.isArray(calendar))return;
    // Refresh the always-visible plan independently while the cost input has
    // focus, leaving the rest of the tariff form untouched.
    old.outerHTML=this.tariffTimelineHtml(calendar,this.tariffPlanWindow());
    const updated=this.shadowRoot.querySelector(".tn-wrap");
    if(!updated)return;
    this.bindLiveControls(updated);
  }
  modePresentation(){
    const d=this.payload?.data||{},active=this.payload?.mode==="active",pending=this.postSavePending();
    const owners=d.owner?.conflicts||d.owner?.blocking||d.conflicts||[];
    const reason=d.control?.runtime_reason||d.status;
    const waiting=active&&(Boolean(d.startup_control_issue)||reason==="waiting_for_startup_control");
    const reconciling=active&&["hardware_mode_mismatch","correcting_inverter_settings","waiting_tou_charge_off_readback","waiting_tou_zero_current_readback","waiting_tou_clock_readback","waiting_tou_clock_repair_readback","waiting_tou_charge_defaults","waiting_g11_soc_readback","invalid_tou_clock_readback","tariff_program_updated"].includes(reason);
    // Clicking Start establishes intent. Pending measurements/settings are not active regulation.
    const style=active&&!waiting&&!reconciling&&this.snapshotFresh()&&d.inputs?.telemetry_valid===true&&!owners.length?"status-good":"status-info";
    const mode=waiting?"Oczekiwanie na pomiary":reconciling?"Uzgadnianie nastaw":active?"Sterowanie aktywne":this.configurationEditId?"Edycja ustawień":"Obserwacja";
    return {active,pending,style,mode};
  }
  savedTariffName(){
    const calendar=this.payload?.options?.tariff_calendar;
    const saved=calendar?.profile_id==="legacy_g13"?calendar.label:calendar?.tariff||calendar?.label;
    return saved?(calendar.profile_id==="legacy_g13"?saved:[calendar.operator_label,saved].filter(Boolean).join(" · ")):"Taryfa niepotwierdzona";
  }
  modeControlsHtml(){
    const {active,pending,style,mode}=this.modePresentation();
    const tariff=this.savedTariffName()+(this.g11Configured()?" · UPS":"");
    // Use the committed tariff, never a draft selection. The header shares the
    // existing engine-mode action and is refreshed even while a form has focus.
    return '<div class="ems-brand"><img src="/deye_ems_static/gaszu-mark.svg" width="38" height="38" alt="GASZU"><span>Deye EMS</span></div><div class="pill ems-tariff-mode '+style+(active?'':' shadow')+'"><span class="ems-header-tariff">'+esc(tariff)+'</span><span class="ems-header-mode">'+this.historyValue('engine_mode',mode,'Tryb pracy EMS')+'</span></div><button id="mode" '+(this.busy?'disabled':'')+'>'+(active||pending||this.configurationEditId?'Zatrzymaj i obserwuj':'Włącz sterowanie')+'</button>';
  }
  bindLiveControls(root=this.shadowRoot,modeRoot=root){
    root.querySelectorAll("[data-dismiss-hardware-notice]").forEach(button=>button.addEventListener("click",()=>
      this.command({command:"dismiss_hardware_notice",notice_id:button.dataset.dismissHardwareNotice},null,
        "Nie udało się zamknąć komunikatu o ustawieniu falownika.")));
    root.querySelectorAll("[data-history-entity]").forEach(button=>button.addEventListener("click",()=>
      this.openEntityHistory(button.dataset.historyEntity)));
    if(modeRoot!==root)modeRoot.querySelectorAll("[data-history-entity]").forEach(button=>button.addEventListener("click",()=>
      this.openEntityHistory(button.dataset.historyEntity)));
    (modeRoot.getElementById?.("mode")??modeRoot.querySelector?.("#mode"))?.addEventListener("click",()=>
      this.command({command:"mode",mode:this.payload?.mode==="active"||this.postSavePending()||this.configurationEditId?"shadow":"active"}));
  }
  configurationEditorOpen(){
    const open=Boolean(this.solcastOpen||this.tariffOpen||this.hardwareOpen||this.sourceOpen||
      this.seasonEditing||this.loadDraft||this.loadDelete||this.g11Draft);
    return open&&(this.dashboardEmbedded||this.configurationEditSection===this.activePanelSection);
  }
  async closeConfigurationEditors(){
    // A hidden editor should not keep the live engine paused. Close local
    // drafts and the precise server lease; never send an independent Start.
    const cleanup=[this.cancelSolcast(false),this.cancelTariff(false),this.cancelHardware(false),this.cancelSources(false)];
    this.seasonEditing=false;delete this.drafts.seasonDates;
    this.loadDraft=null;this.loadDelete=null;this.loadError="";this.g11Draft=null;this.g11Error="";
    await Promise.all([...cleanup,this.finishConfigurationEdit()]);
  }
  async beginConfigurationEdit(){
    if(this.configurationEditId)return this.payload?.mode==="shadow";
    if(this.payload?.mode!=="active"&&!this.postSavePending())return this.payload?.mode==="shadow";
    const id=globalThis.crypto?.randomUUID?.()||"edit_"+Date.now()+"_"+Math.random().toString(36).slice(2);
    this.configurationEditId=id;
    this.configurationEditSection=this.activePanelSection;
    if(!await this.command({command:"edit_begin",edit_id:id},null,"Nie udało się bezpiecznie przygotować edycji. Sprawdź stan EMS.")){
      // A lost response can conceal an accepted edit_begin. Release the
      // exact ID best-effort; expiry is the fallback if Core is unreachable.
      await this.finishConfigurationEdit();return false;
    }
    if(this.payload?.mode!=="shadow"){await this.finishConfigurationEdit();return false;}
    return true;
  }
  async finishConfigurationEdit(){
    const id=this.configurationEditId;
    if(!id)return;
    this.configurationEditId=null;
    this.configurationEditSection=null;
    try{
      // The server honors this exact lease only. A committed options reload
      // or explicit STOP supersedes the old editor; late cancel cannot start it.
      const result=await this._hass.callWS({type:"deye_ems/command",command:"edit_end",edit_id:id});
      if(!this.busy&&result?.backend_version===this.payload?.backend_version)this.payload=this.mergeUpdateStatus(result);
    }catch{/* A reload or lost connection may replace the old runtime; lease expires safely. */}
    if(this.started){this.render();void this.refresh();}
  }
  async command(args,draftKey=null,errorMessage=null){
    if(this.busy)return false;
    const editing=["option","load_save","load_delete","load_toggle","season_dates","season_retention","top_balance_module","g11_schedule"].includes(args.command);
    const alreadyEditing=Boolean(this.configurationEditId);
    if(editing&&(this.solcastOpen||this.tariffOpen||this.hardwareOpen||this.sourceOpen)){this.error="Zakończ otwarty kreator przed zmianą innych ustawień.";this.render();return false;}
    if(editing&&(this.payload?.mode==="active"||this.postSavePending()||alreadyEditing)&&!await this.beginConfigurationEdit())return false;
    let succeeded=false;
    if(editing&&this.configurationEditId)args={...args,edit_id:this.configurationEditId};
    const kind=args.command==="option"?"option:"+String(args.key):String(args.command);
    ++this.requestSequence;this.busy=true;this.error="";this.render();
    try{this.payload=this.mergeUpdateStatus(await this._hass.callWS({type:"deye_ems/command",...args}));this.statusReadFailed=false;
      if(draftKey!==null)delete this.drafts[draftKey];
      if(this.actionError?.kind===kind)this.actionError=null;
      succeeded=true;return true;
    }catch(error){
      // Only fixed codes map to visible text. Backend exceptions may carry private data.
      const configurationMessage=Object.hasOwn(configurationMessages,error?.code)?configurationMessages[error.code]:null;
      this.error=configurationMessage||errorMessage||(kind==="mode"&&args.mode==="active"?"EMS odmówił włączenia sterowania. Sprawdź komunikaty i diagnostykę."
      :kind==="top_balance"&&error?.code==="invalid_request"?"Nie przyjęto polecenia TOP BALANCE. Sprawdź stan EMS, cel SoC, limity i encje prądu modułów."
      :kind.startsWith("option:")?"Home Assistant odrzucił zmianę ustawienia. Sprawdź wartość i limity w konfiguracji."
      :"Home Assistant nie potwierdził wykonania polecenia. Sprawdź stan w panelu.");this.actionError={kind,message:this.error,at:Date.now()};return false;}
    finally{this.busy=false;this.render();if(editing&&(succeeded||!alreadyEditing))await this.finishConfigurationEdit();if(this.started&&this.statusRefreshQueued){this.statusRefreshQueued=false;void this.refresh();}}
  }
  savedWizard(kind,label){
    this[kind+"Open"]=false;this[kind+"Draft"]={};this[kind+"Notice"]="";
    this.savedWizardNotice="Zapisano "+label+". Silnik sprawdza warunki automatycznego włączenia; wynik jest widoczny poniżej.";this.savedWizardNoticeAt=Date.now();
  }
  postSaveState(){
    const value=this.payload?.post_save_activation;
    return value&&typeof value==="object"&&!Array.isArray(value)&&["idle","waiting","checking","active","blocked","cancelled"].includes(value.status)?value:{status:"idle",reason:null,issues:[]};
  }
  postSavePending(){return ["waiting","checking"].includes(this.postSaveState().status);}
  // One-off messages age out; actual safety conditions never use this timer.
  recentNotice(at){return !Number.isFinite(at)||Date.now()-at<10000;}
  actionErrorVisible(){return !!this.actionError&&this.recentNotice(this.actionError.at);}
  savedNoticeVisible(){return !!this.savedWizardNotice&&this.recentNotice(this.savedWizardNoticeAt);}
  planReasonText(reason){
    const messages={
      incomplete_24h_forecast:"Brak kompletnej prognozy produkcji i zużycia na 24 godziny.",
      incomplete_48h_forecast:"Brak kompletnej prognozy produkcji i zużycia na 48 godzin.",
      invalid_forecast_row:"Część danych prognozy jest nieprawidłowa.",
      stale_or_discontinuous_forecast_axis:"Prognoza ma przerwy albo nie obejmuje właściwego czasu.",
      invalid_load_kw:"Prognoza zużycia domu wymaga sprawdzenia.",
      invalid_pv_p10_kw:"Prognoza produkcji PV wymaga sprawdzenia.",
      invalid_pv_p50_kw:"Prognoza produkcji PV wymaga sprawdzenia.",
      pv_p10_exceeds_p50:"Warianty prognozy produkcji PV są ze sobą niespójne.",
      forecast_capacity_mismatch:"Prognoza nie pasuje do zapisanej mocy instalacji PV.",
      pv_capacity_missing:"Brakuje mocy instalacji PV potrzebnej do obliczeń.",
      forecast_missing_protected_window:"Prognoza nie obejmuje całego okresu bez doładowania z sieci.",
      missing_next_night_or_peak_deadline:"Brakuje danych potrzebnych do ustalenia kolejnego celu ładowania.",
      invalid_battery_charge_max_a:"W chwili obliczania planu nie było potwierdzonego limitu prądu ładowania baterii.",
      invalid_grid_current_max_a:"W chwili obliczania planu nie było potwierdzonego limitu prądu doładowania z sieci.",
      invalid_battery_voltage_v:"W danych użytych do planu zabrakło poprawnego napięcia baterii.",
      invalid_soc_percent:"Stan naładowania baterii wymaga sprawdzenia.",
      invalid_soc_freshness:"Stan naładowania baterii wymaga świeżego odczytu.",
      stale_soc_without_bms_communication:"Stan naładowania baterii wymaga świeżego odczytu.",
      invalid_soc_configuration:"Ustawienia baterii i rezerwy wymagają sprawdzenia.",
      invalid_power_configuration:"Ustawienia limitów mocy wymagają sprawdzenia.",
      invalid_config:"Ustawienia modelu wymagają sprawdzenia.",
      invalid_pv_forecast_mode:"Sposób dopasowania prognozy PV wymaga sprawdzenia.",
      invalid_clock:"Czas danych wejściowych wymaga sprawdzenia.",
      invalid_aware_timestamp:"Czas danych wejściowych wymaga sprawdzenia.",
      invalid_timezone:"Strefa czasowa modelu wymaga sprawdzenia.",
      load_must_include_heatpump_once:"Sprawdź zakres głównego pomiaru domu i przypisanie dodatkowych odbiorników.",
      tariff_exceeds_six_tou_slots:"Harmonogram taryfy nie mieści się w sześciu wpisach falownika.",
      tariff_forecast_outside_validity:"Plan wykracza poza okres ważności zapisanej taryfy."
    };
    return Object.hasOwn(messages,reason)?messages[reason]:"Pełny plan nie jest dostępny. Sprawdź diagnostykę danych wejściowych.";
  }
  fallbackPlanText(reason){
    return 'Silnik używa planu zachowawczego. '+this.planReasonText(reason)+' Cele zachowawcze nie są wyliczoną projekcją baterii. Brak wyliczenia nie jest prognozą zerowego zużycia. Nadal obowiązują świeże pomiary i wszystkie ograniczenia.';
  }
  modelChartWindow(plan,rows){
    // Each simulated SoC sample describes the end of its interval. Keep only
    // complete intervals up to the last protected period covered by a target.
    const points=rows.map((row,index)=>({...row,timestamp:updateTimestamp(row.end)===null?row.timestamp:row.end,historyIndex:index}));
    // Start at measured SoC, then plot the simulated end of each interval.
    if(plan.forecast_coverage&&rows.length&&soc(rows[0].soc_start_percent)!==null&&updateTimestamp(rows[0].timestamp)!==null){
      points.unshift({timestamp:rows[0].timestamp,soc_percent:rows[0].soc_start_percent,soc_p10_percent:rows[0].soc_p10_start_percent,historyIndex:null});
    }
    if(plan.quality!=="valid"||!points.length)return {points,limited:false};
    const cutoff=Math.max(...Object.values(plan.targets||{}).map(target=>{
      const start=updateTimestamp(target?.deadline),end=updateTimestamp(target?.protected_until);
      return start!==null&&end!==null&&end>start&&target.virtual_checkpoint!==true&&soc(target.soc_percent)!==null?end:-Infinity;
    }));
    if(!Number.isFinite(cutoff))return {points,limited:false};
    const covered=points.filter(row=>{
      const at=updateTimestamp(row.timestamp);
      return at!==null&&at<=cutoff;
    });
    return covered.length>=2&&covered.length<points.length?{points:covered,limited:true}:{points,limited:false};
  }
  flowChartHtml(rows){
    const title='<section class="flow-chart"><h2>Prognozowane przepływy energii · 24 h</h2>';
    // Keep the hourly identities of the previous view. Missing samples break
    // the line, so a Recorder gap never looks like zero production or import.
    const data=(Array.isArray(rows)?rows:[]).slice(0,48).filter((_,i)=>i%2===0);
    const series=[["pv_kw","PV","#f0b52c"],["load_kw","Dom","#38c7ed"],
      ["grid_import_kw","Pobór z sieci","#ee779e"],["soc_percent","SoC","#40ce91"]];
    const value=(r,key)=>{
      if(updateTimestamp(r?.timestamp)===null)return null;
      const v=key==="soc_percent"?soc(r[key]):numeric(r[key]);
      return v!==null&&v>=0?v:null;
    };
    if(!data.some(r=>series.some(([k])=>value(r,k)!==null)))return title+this.unavailablePlanHtml()+'</section>';
    const peak=Math.max(1,...data.flatMap(r=>series.slice(0,3).map(([k])=>value(r,k)??0)));
    const ceiling=Math.ceil(peak/(peak>8?4:2))*(peak>8?4:2);
    const n=data.length,x=i=>(i+.5)*960/n;
    const active=Math.min(this.flowIndex??0,n-1);
    const grid=[0,1,2,3,4].map(i=>'<line x1="0" x2="960" y1="'+i*60+'" y2="'+i*60+'" stroke="currentColor" opacity=".18"/>').join("");
    const plots=series.map(([key,label,color],s)=>{
      let path="",dots="",last=null;
      data.forEach((r,i)=>{
        const v=value(r,key),stamp=updateTimestamp(r?.timestamp);
        if(v===null){last=null;return;}
        const y=240*(1-v/(s===3?100:ceiling));
        path+=(last!==null&&stamp-last===3600000?"L":"M")+x(i)+","+y.toFixed(2);
        last=stamp;
        dots+='<circle cx="'+x(i)+'" cy="'+y.toFixed(2)+'" r="3" fill="'+color+'"/>';
      });
      return '<path data-flow-series="'+key+'" d="'+path+'" stroke="'+color+'" stroke-width="2.7" fill="none" vector-effect="non-scaling-stroke"'+
        (s===3?' stroke-dasharray="7 4"':'')+'/>'+dots;
    }).join("");
    const scale=(unit,max)=>'<div class="flow-scale">'+[4,3,2,1,0].map(i=>'<span>'+num(max*i/4,1)+(i===4?unit:"")+'</span>').join("")+'</div>';
    const columns=data.map((r,i)=>{
      const stamp=updateTimestamp(r?.timestamp),label=stamp===null?"Brak terminu":time(r.timestamp);
      return '<button type="button" class="flow-hour" data-flow-hour="'+i+'" aria-pressed="'+(i===active)+
        '" aria-label="Pokaż godzinę '+esc(label)+'" title="'+esc(label)+'">'+
        (i%3===0?'<span>'+esc(label.slice(-5))+'</span>':"")+'</button>';
    }).join("");
    const details=data.map((r,i)=>{
      const history=(key,v,l)=>this.historyValue("forecast_"+i+"_"+key,esc(v),l);
      return '<div class="flow-values" data-flow-values="'+i+'"'+(i===active?"":" hidden")+'><div><span class="label">Termin</span><strong>'+
        history("timestamp",updateTimestamp(r?.timestamp)===null?"Brak terminu prognozy":time(r.timestamp),"Termin prognozy")+'</strong></div>'+
        series.map(([key,label,color],s)=>{
          const v=value(r,key);
          return '<div><span class="label"><i data-flow-key="'+key+'" style="border-color:'+color+';border-style:'+(s===3?"dashed":"solid")+'"></i>'+label+
            '</span><strong>'+(v===null?this.historyValue("forecast_"+i+"_"+key,'<span class="flow-missing">Brak prognozy dla tej godziny</span>',"Historia prognozy · "+label):history(key,num(v,1)+(s===3?"%":" kW"),"Prognoza · "+label))+'</strong></div>';
        }).join("")+'</div>';
    }).join("");
    return title+'<div aria-live="polite">'+details+'</div><div class="flow-scroll"><div class="flow-grid">'+scale(" kW",ceiling)+
      '<div class="flow-plot"><svg viewBox="0 0 960 240" preserveAspectRatio="none" role="img" aria-label="Moc PV, domu i poboru z sieci w kW oraz SoC w procentach">'+grid+plots+'</svg>'+
      '<div class="flow-hours">'+columns+'</div></div>'+scale("%",100)+'</div></div>'+
      '<p class="legend">Wybierz godzinę na wykresie. Kliknij wartość, aby otworzyć jej historię. Czas lokalny w Polsce.</p></section>';
  }
  bindFlowChart(){
    const hours=[...this.shadowRoot.querySelectorAll("[data-flow-hour]")];
    const select=index=>{
      this.flowIndex=index;
      hours.forEach((el,i)=>el.setAttribute("aria-pressed",String(index===i)));
      this.shadowRoot.querySelectorAll("[data-flow-values]").forEach((el,i)=>{el.hidden=i!==index;});
    };
    hours.forEach((el,i)=>{
      el.addEventListener("click",()=>select(i));
      el.addEventListener("keydown",event=>{
        if(!["ArrowLeft","ArrowRight"].includes(event.key))return;
        event.preventDefault();
        const next=Math.max(0,Math.min(hours.length-1,i+(event.key==="ArrowRight"?1:-1)));
        select(next);hours[next].focus();
      });
    });
  }
  modelChartHtml(rows,floor,limited=false){
    if(!rows.length)return this.unavailablePlanHtml();
    const last=rows.length-1,start=updateTimestamp(rows[0].timestamp),end=updateTimestamp(rows[last].timestamp);
    const elapsed=start!==null&&end!==null&&end>start;
    const pos=(row,index)=>elapsed&&updateTimestamp(row.timestamp)!==null?(updateTimestamp(row.timestamp)-start)/(end-start):index/Math.max(last,1);
    // Missing data breaks a line. Actual elapsed time, not array index,
    // determines x, including split tariff intervals and DST.
    const line=(key,kind)=>{
      let path="",valid=false;
      for(let index=0;index<rows.length;index++){
        const point=soc(rows[index][key]);
        if(point===null){valid=false;continue;}
        path+=(valid?" L":" M")+(960*pos(rows[index],index)).toFixed(1)+","+(220-2*point).toFixed(1);valid=true;
      }
      return path?'<path class="model-'+kind+'" d="'+path+'" fill="none" stroke-width="3" vector-effect="non-scaling-stroke"/>':"";
    };
    const typical=line("soc_percent","p50"),conservative=line("soc_p10_percent","p10");
    const markers=elapsed?Object.values(this.payload?.data?.plan?.targets||{}).filter(target=>soc(target?.soc_percent)!==null&&updateTimestamp(target?.deadline)!==null&&updateTimestamp(target.deadline)>=start&&updateTimestamp(target.deadline)<=end).map(target=>{
      const x=(960*(updateTimestamp(target.deadline)-start)/(end-start)).toFixed(1),y=(220-2*soc(target.soc_percent)).toFixed(1);
      return '<circle class="model-target-marker" cx="'+x+'" cy="'+y+'" r="7" vector-effect="non-scaling-stroke"><title>Cel '+esc(num(target.soc_percent))+'% · '+esc(time(target.deadline))+'</title></circle>';
    }).join(""):"";
    const ticks=[...new Set([0,Math.round(last/3),Math.round(last*2/3),last])];
    return '<div class="model-chart"><div class="model-chart-scale" aria-hidden="true"><span>100%</span><span>50%</span><span>0%</span></div>'+
      '<div class="model-chart-body"><div class="model-chart-plot">'+
      '<svg id="model-chart" viewBox="0 20 960 200" preserveAspectRatio="none" role="img" aria-label="Prognozowany SoC w procentach w czasie lokalnym">'+
      (floor!==null?'<line class="model-reserve-line" x1="0" x2="960" y1="'+(220-floor*2)+'" y2="'+(220-floor*2)+'" stroke-dasharray="7 7" vector-effect="non-scaling-stroke"/>':'')+
      typical+conservative+markers+
      '<g id="model-chart-crosshair" visibility="hidden" aria-hidden="true"><line x1="0" x2="0" y1="20" y2="220"/><line x1="0" x2="960" y1="20" y2="20"/></g>'+
      '</svg><output id="model-chart-readout" aria-live="off" hidden></output></div>'+
      '<div class="model-chart-times">'+ticks.map(index=>'<time style="left:'+(100*pos(rows[index],index))+'%">'+esc(time(rows[index].timestamp))+'</time>').join("")+'</div>'+
      '<p class="legend">Czas lokalny (data i godzina)</p></div></div>'+
      '<div class="model-key"><span class="key-p50">P50 — typowa prognoza</span>'+(conservative?'<span class="key-p10">P10 — ostrożna prognoza</span>':"")+(floor!==null?'<span class="key-reserve">Minimalna rezerwa</span>':"")+(markers?'<span class="key-target">Cel SoC</span>':"")+'</div><p class="legend">To prognoza zwykłej pracy EMS, nie pomiar.</p>'+
      (limited?'<p class="legend">Wykres pokazuje przewidywany poziom naładowania magazynu w najbliższych godzinach.</p>':'');
  }
  bindModelChart(rows){
    const plot=this.shadowRoot.getElementById("model-chart");
    if(!plot)return;
    const crosshair=this.shadowRoot.getElementById("model-chart-crosshair");
    const [vertical,horizontal]=crosshair.children;
    const readout=this.shadowRoot.getElementById("model-chart-readout");
    const hide=()=>{crosshair.setAttribute("visibility","hidden");readout.hidden=true;};
    const axisStart=updateTimestamp(rows[0]?.timestamp),axisEnd=updateTimestamp(rows.at(-1)?.timestamp);
    const resolve=x=>{
      if(axisStart===null||axisEnd===null||axisEnd<=axisStart){const position=x*(rows.length-1);return {index:Math.floor(position),fraction:position-Math.floor(position)};}
      const at=axisStart+(axisEnd-axisStart)*x;
      let index=rows.findIndex(row=>updateTimestamp(row.timestamp)>=at);
      if(index<0)index=rows.length-1;
      if(index===0)return {index:0,fraction:0};
      const a=updateTimestamp(rows[index-1].timestamp),b=updateTimestamp(rows[index].timestamp);
      return {index:index-1,fraction:b>a?(at-a)/(b-a):1};
    };
    const move=event=>{
      const {left,top,width,height}=plot.getBoundingClientRect();
      const x=(event.clientX-left)/width,y=(event.clientY-top)/height;
      if(!Number.isFinite(x)||!Number.isFinite(y)||x<0||x>1||y<0||y>1){hide();return;}
      const {index,fraction}=resolve(x);
      const first=rows[index],next=rows[index+1]??first;
      const start=updateTimestamp(first.timestamp),end=updateTimestamp(next.timestamp);
      const startSoc=soc(first.soc_percent),endSoc=soc(next.soc_percent);
      const at=start!==null&&end!==null?start+(end-start)*fraction:null;
      const projected=startSoc!==null&&endSoc!==null?startSoc+(endSoc-startSoc)*fraction:null;
      vertical.setAttribute("x1",960*x);vertical.setAttribute("x2",960*x);
      horizontal.setAttribute("y1",20+200*y);horizontal.setAttribute("y2",20+200*y);
      crosshair.setAttribute("visibility","visible");
      const stamp=at===null?"":time(new Date(at))+" · ";
      const p10Start=soc(first.soc_p10_percent),p10End=soc(next.soc_p10_percent);
      const p10=p10Start!==null&&p10End!==null?p10Start+(p10End-p10Start)*fraction:null;
      readout.textContent=stamp+(projected!==null?"P50 "+Math.round(projected)+"%":"Brak P50")+(p10!==null?" · P10 "+Math.round(p10)+"%":"");
      readout.style.left=x<.5?"auto":"0";
      readout.style.right=x<.5?"0":"auto";
      readout.hidden=false;
    };
    plot.addEventListener("pointermove",move);
    plot.addEventListener("pointerdown",move);
    plot.addEventListener("click",event=>{
      const {left,width}=plot.getBoundingClientRect();
      if(width<=0)return;
      // The cursor interpolates visually, but entity history belongs to a recorded forecast point.
      const x=Math.max(0,Math.min(1,(event.clientX-left)/width));
      const position=resolve(x),nearest=rows[Math.min(rows.length-1,position.index+(position.fraction>=.5?1:0))];
      const index=nearest?.historyIndex===null?null:nearest?.historyIndex??position.index;
      if(index===null)return;
      const key=index%2?"chart_"+index+"_soc_percent":"forecast_"+(index/2)+"_soc_percent";
      this.openEntityHistory(this.payload?.history_entities?.[key]);
    });
    plot.addEventListener("pointerleave",hide);
    plot.addEventListener("pointercancel",hide);
  }
  unavailablePlanHtml(){
    const plan=this.payload?.data?.plan||{};
    const text=!this.snapshotFresh()?'Brak aktualnego planu. Poczekaj na świeży odczyt z Home Assistanta.':
      this.payload?.data?.waiting_for_plan_inputs===true?'EMS czeka na poprawne dane potrzebne do prognozy baterii. Przyczynę znajdziesz w diagnostyce pomiarów.':
      plan.source==="own_conservative_fallback"||plan.status==="fallback"?this.fallbackPlanText(plan.reason):
      this.payload?.data?.planning===true?'Trwa obliczanie planu. Dotychczasowe ograniczenia pozostają zachowane.':this.planReasonText(plan.reason);
    return '<div role="status" class="notice" data-plan-notice="true" data-severity="info">'+this.noticeSeverityLabel("info")+esc(text)+'</div>';
  }
  postSaveHtml(compact=false){
    const state=this.postSaveState();
    if(this.configurationEditId&&state.status==="cancelled"&&state.reason==="configuration_changed")return "";
    if(state.status==="idle")return !compact&&this.savedNoticeVisible()?'<div role="status" class="notice" data-severity="info">'+this.noticeSeverityLabel("info")+esc(this.savedWizardNotice)+'</div>':"";
    const recent=this.recentNotice(updateTimestamp(state.updated_at)??undefined);
    if(["active","cancelled"].includes(state.status)&&!recent)return "";
    const messages={configuration_pause_failed:"Nie udało się przejść do obserwacji przed przeładowaniem konfiguracji. Sprawdź diagnostykę i ponów zapis.",waiting_for_reload:"Oczekiwanie na załadowanie zapisanej konfiguracji.",waiting_for_measurements:"Oczekiwanie na poprawne, świeże pomiary.",waiting_for_plan:"Oczekiwanie na zakończenie obliczania planu.",activation_conditions_failed:"Warunki automatycznego włączenia nie są spełnione. EMS pozostaje w obserwacji.",activation_cancelled:"Automatyczne włączenie anulowano. EMS pozostaje w obserwacji.",configuration_changed:"Konfiguracja zmieniła się w trakcie sprawdzania. Sprawdź aktualne ustawienia.",configuration_reload_failed:"Nie udało się załadować zapisanej konfiguracji. EMS pozostaje w obserwacji.",activation_failed:"Nie udało się bezpiecznie włączyć sterowania. Sprawdź diagnostykę.",activation_completed:"Po sprawdzeniu warunków włączono sterowanie."};
    const fallback={waiting:"Oczekiwanie na sprawdzenie zapisanej konfiguracji.",checking:"Sprawdzanie warunków automatycznego włączenia.",active:this.payload?.mode==="active"?"Sterowanie zostało włączone.":"Odczyt trybu po sprawdzeniu wymaga odświeżenia.",blocked:"Nie można automatycznie włączyć sterowania. EMS pozostaje w obserwacji.",cancelled:"Automatyczne włączenie zostało anulowane."};
    let message=Object.hasOwn(configurationMessages,state.reason)?configurationMessages[state.reason]:
      Object.hasOwn(messages,state.reason)?messages[state.reason]:fallback[state.status];
    if(state.status==="active"&&this.payload?.mode!=="active")message=fallback.active;
    const issueNames={missing:"brak odczytu",restored:"odczyt przywrócony po uruchomieniu",wrong_unit:"błędna jednostka",invalid:"nieprawidłowy odczyt",future:"czas odczytu w przyszłości",stale:"oczekiwanie na nowy raport",time_skew:"odczyty z różnych chwil",alias:"powtórzone przypisanie",telemetry_invalid:"brak poprawnych pomiarów",bms_blocked:"blokada ładowania",incomplete_24h_forecast:"brak kompletnej prognozy",incomplete_48h_forecast:"brak kompletnej prognozy",unavailable:"brak danych",invalid_or_unsupported:"niepoprawna lub nieobsługiwana konfiguracja",provider_unavailable:"źródło danych jest niedostępne"};
    const names={...sourceLabels,reserve:"Rezerwa SoC",forecast:"Prognoza",plan:"Plan",hardware:"Model falownika",battery_alarm:"Alarm baterii",battery_fault:"Błąd baterii",topology:"Układ pomiarowy",grid_setting:"Nastawa ładowania",tariff:"Profil taryfy"};
    for(const kind of ["grid","load","ct_grid"])for(let i=1;i<=3;i++)names[kind+"_l"+i+"_power"]=(kind==="ct_grid"?"CT":kind.toUpperCase())+" L"+i;
    const issues=(Array.isArray(state.issues)?state.issues:[]).slice(0,24).filter(issue=>issue&&typeof issue==="object"&&Object.hasOwn(names,issue.source)&&Object.hasOwn(issueNames,issue.reason));
    // After 10 seconds show only the unresolved instruction up top, not
    // the historical failure narrative. The full result remains in settings.
    if(compact&&!recent){
      return this.runtimeNoticeHtml("warning",["configuration_pause_failed","configuration_reload_failed","waiting_for_reload"].includes(state.reason)
        ?"Nowe ustawienia nie zostały załadowane. Ponów zapis lub przeładuj EMS."
        :"Automatyczne włączenie nie powiodło się. Sprawdź Konfigurację EMS.");
    }
    if(compact)return [message,...issues.map(issue=>names[issue.source]+": "+issueNames[issue.reason]+".")]
      .map((line,index)=>this.runtimeNoticeHtml(index===0?"error":"warning",line)).join("");
    const level=state.status==="blocked"?"blocking":"info";
    return '<div role="'+(state.status==="blocked"?'alert':'status')+'" class="notice '+(state.status==="blocked"?'ems-message':state.status==="active"&&this.payload?.mode==="active"&&this.snapshotFresh()?'success':'')+'" data-severity="'+level+'" data-post-save="'+esc(state.status)+'">'+this.noticeSeverityLabel(level)+'<p>'+(!this.snapshotFresh()?'Ostatni odczyt sprawdzania; oczekiwanie na aktualizację. ':'')+esc(message)+'</p>'+issues.map(issue=>'<p>'+esc(names[issue.source])+': '+esc(issueNames[issue.reason])+'.</p>').join("")+(state.plan_source==="own_conservative_fallback"?'<p>'+esc(this.fallbackPlanText(state.plan_reason))+'</p>':state.plan_source==="own_deterministic_planner"?'<p>Silnik używa bieżącego planu opartego na prognozie.</p>':state.plan_source==="g11_schedule"?'<p>Silnik używa zapisanego harmonogramu G11; prognoza nie zmienia TOU.</p>':'')+(this.postSavePending()?'<p>Sprawdzanie prowadzi silnik także po zamknięciu panelu. Przycisk „Zatrzymaj i obserwuj” anuluje automatyczne włączenie.</p>':'')+'</div>';
  }
  dismissActionError(){const message=this.actionError?.message;this.actionError=null;if(this.error===message)this.error="";this.render();}
  noticeSeverityLabel(level){
    // Use real text so the meaning is available independently of the color.
    const label={info:"Info",success:"Gotowe",warning:"Ostrzeżenie",error:"Błąd",blocking:"Blokada"}[level];
    return '<strong class="ems-severity-label">'+label+'</strong> ';
  }
  runtimeNoticeHtml(level,message,marker=""){
    return '<span role="'+(["error","blocking"].includes(level)?"alert":"status")+'" class="notice ems-message" data-severity="'+level+'"'+
      (marker?' data-runtime-'+marker+'="true"':'')+'>'+this.noticeSeverityLabel(level)+esc(message)+'</span>';
  }
  runtimeErrorHtml(){
    const data=this.payload?.data||{};
    const code=Object.hasOwn(data,"current_error")?data.current_error:data.error;
    if(typeof code!=="string"||!code){
      const notice=data.runtime_notice;
      const message=this.payload?.data?.updated_at&&!this.snapshotFresh()
        ?"Oczekiwanie na aktualny stan silnika."
        :typeof notice==="string"?notice:"";
      if(message){
        return this.runtimeNoticeHtml("warning",message,"status");
      }
      return '<span role="status" class="notice runtime-idle">Brak komunikatów</span>';
    }
    if(code==="last_moment_charge_need_guard"){
      return this.runtimeNoticeHtml("warning","Ostatnie wstrzymane polecenie: EMS ponownie przeliczył potrzebny prąd ładowania z sieci i wstrzymał zmianę nastawy.","status");
    }
    if(code==="last_moment_dispatch_guard"){
      return this.runtimeNoticeHtml("warning","EMS wstrzymał ostatnią zmianę limitu prądu ładowania z sieci po ponownym sprawdzeniu warunków.","status");
    }
    // Silnik wskazuje wstrzymaną operację bez podania niespełnionego warunku.
    if(code==="last_moment_gc_guard"){
      return this.runtimeNoticeHtml("warning","EMS wstrzymał włączenie ładowania z sieci, ponieważ końcowa kontrola nie potwierdziła warunków potrzebnych do jego uruchomienia.","status");
    }
    if(code==="last_moment_grid_step_guard"){
      return this.runtimeNoticeHtml("warning","EMS wstrzymał zwiększenie prądu ładowania z sieci. Żądana nastawa przekroczyła limit wyliczony tuż przed wysłaniem polecenia.","status");
    }
    // Nieznane zabezpieczenia opisujemy ogólnie, bo kod nie wyjaśnia przyczyny decyzji.
    if(/^last_moment_[a-z_]+_guard$/.test(code)&&code!=="last_moment_current_guard"){
      return this.runtimeNoticeHtml("warning","EMS wstrzymał polecenie po końcowej kontroli warunków sterowania.","status");
    }
    const messages={last_moment_current_guard:"EMS wstrzymał zmianę prądu ładowania z sieci, ponieważ końcowa kontrola bezpieczeństwa jej nie dopuściła.",restored_active_preflight_failed:"Po uruchomieniu nie wznowiono sterowania. Sprawdź świeże pomiary i plan, a następnie włącz sterowanie jawnie.",ownership_conflict:"Inny sterownik jest aktywny. EMS obserwuje.",battery_low_soc_unavailable:"Brak poprawnego odczytu Battery low SOC. Sprawdź diagnostykę i przypisanie encji."};
    // Kody i wyjątki silnika pozostają w diagnostyce, a panel pokazuje polski opis.
    const [reason]=code.split(":",1);
    const descriptions={...messages,
      background_plan_failed:"Nie udało się przeliczyć planu ładowania.",
      command_failed:"Home Assistant nie potwierdził wykonania polecenia falownika.",
      load_profile_unavailable:"Nie udało się odczytać profilu zużycia energii.",
      stale_planning_snapshot:"Dane użyte do obliczenia planu straciły aktualność.",
      top_balance_restore_invalid:"Nie można było wznowić zapisanego wyrównywania ogniw.",
      ownership_conflict_store_failed:"Wykryto inny sterownik i nie udało się zapisać stanu konfliktu.",
      invalid_attempt_ledger:"Zapis historii prób sterowania jest nieprawidłowy.",
      future_attempt_ledger:"Historia prób sterowania zawiera zapis z przyszłości.",
      attempt_store_failed:"Nie udało się zapisać próby sterowania.",
      safety_current_intent_guard:"EMS wstrzymał zmianę prądu po kontroli bezpieczeństwa.",
      grid_outcome_store_failed:"Nie udało się zapisać wyniku polecenia ładowania z sieci.",
      plan_store_failed:"Nie udało się zapisać planu ładowania.",
      current_policy_store_failed:"Nie udało się zapisać stanu regulacji prądu ładowania.",
      periodic_store_failed:"Nie udało się zapisać bieżącego stanu silnika.",
      native_report_shutdown_failed:"Nie udało się poprawnie zamknąć połączenia odbierającego pomiary."
    };
    const message=Object.hasOwn(descriptions,reason)?descriptions[reason]:"Silnik zgłasza błąd. Sprawdź diagnostykę.";
    const level=reason==="safety_current_intent_guard"?"warning":"error";
    return this.runtimeNoticeHtml(level,(!this.snapshotFresh()?"Ostatnio zgłoszony błąd; stan silnika wymaga odświeżenia. ":"")+message,"error");
  }
  historyValue(key,html,label,style="history-value"){
    return this.entityHistoryValue(this.payload?.history_entities?.[key],html,label,style);
  }
  entityHistoryValue(entity,html,label,style="history-value"){
    if(typeof entity!=="string"||!/^\w+\.\w+$/.test(entity))return html;
    return '<button type="button" class="'+style+'" data-history-entity="'+esc(entity)+'" aria-label="'+esc(label)+'">'+html+'</button>';
  }
  openEntityHistory(entityId){
    if(typeof entityId!=="string"||!/^\w+\.\w+$/.test(entityId))return;
    this.dispatchEvent(new CustomEvent("hass-more-info",{bubbles:true,composed:true,detail:{entityId}}));
  }
  settingHistory(key,label){
    // A separate control preserves the input's native editing and focus behavior.
    return this.payload?.history_entities?.[key]?this.historyValue(key,"Historia","Historia ustawienia: "+label,"history-value setting-history"):"";
  }
  seasonStatusHtml(){
    if(this.g11Available())return ""; // G11 has no seasonal control policy.
    const calendar=this.payload?.season_calendar;
    const names=seasonNames;
    if(!Object.hasOwn(names,calendar?.period))return "";
    // A calendar label is distinct from the actual weight of the winter
    // reserve. Each value opens its own native HA history, including on cards.
    const period=this.historyValue("season_period",names[calendar.period],"Historia okresów EMS");
    const weight=calendar.winter_percent;
    const active=calendar.control_enabled===true&&Number.isFinite(weight)&&weight>=0&&weight<=100;
    const detail=active?"Udział reguł zimowych "+this.historyValue("winter_percent",
      weight.toLocaleString("pl-PL",{maximumFractionDigits:1})+"%","Historia udziału reguł zimowych"):
      "Oczekiwanie na dane o sterowaniu sezonowym.";
    return this.statusRowHtml("Okres EMS",'<span role="status" class="notice ems-message" data-severity="info">'+
      this.noticeSeverityLabel("info")+'<span>'+period+" · "+detail+'</span></span>',"season");
  }
  statusRowHtml(label,body,name){
    return '<span class="ems-message-row" data-message-row="'+name+'"><span class="ems-message-label">'+label+
      '</span><span class="ems-message-body">'+body+'</span></span>';
  }
  summerControlHtml(){
    const state=this.payload?.data?.summer_control;
    if(state?.status==="active"&&this.payload?.mode!=="active")return "";
    const fullSummer=this.payload?.season_calendar?.period==="summer"&&this.payload?.season_calendar?.winter_percent===0;
    if(!this.snapshotFresh()||!state||!(["active","readback_wait","restore_wait","external_override"].includes(state.status)||fullSummer&&state.status==="unavailable"))return "";
    const messages={active:"Letni podział PV: regulacja aktywna.",readback_wait:"Oczekiwanie na potwierdzenie letniej nastawy.",
      restore_wait:"Przywracanie ogólnego limitu ładowania. Sprawdź odczyt, jeśli oczekiwanie się przedłuża.",
      external_override:"Wykryto ręczną zmianę limitu. EMS nie nadpisuje nastawy.",
      unavailable:"Letnia regulacja czeka na prawidłowy odczyt ogólnego limitu ładowania."};
    const level=state.status==="active"?"info":"warning";
    const values=[["source","Pierwotny limit baterii",num(numeric(state.baseline_a),1)+" A"],
      ["forecast","Żądana nastawa",num(numeric(state.requested_a),1)+" A"],
      ["read","Potwierdzony odczyt HA",num(numeric(state.read_a),1)+" A"]];
    return '<div class="summer-control"><p class="notice ems-message" data-severity="'+level+'">'+this.noticeSeverityLabel(level)+
      esc(messages[state.status])+'</p>'+this.infoListHtml("Letnia regulacja falownika",values)+'</div>';
  }
  summerStrategyHtml(){
    const plan=this.payload?.data?.plan?.summer_strategy;
    const calendar=this.payload?.season_calendar;
    if(calendar?.period!=="summer"||calendar?.winter_percent!==0)return "";
    const heading='<section aria-label="Letni plan energii"><h2>Letni plan energii</h2>';
    const configured=numeric(this.payload?.options?.summer_morning_soc_percent);
    const floor=numeric(this.payload?.data?.inputs?.effective_min_soc_percent??this.payload?.options?.min_soc_percent);
    const target=configured!==null&&floor!==null?Math.max(configured,floor):null;
    const controls=this.infoListHtml("Cele letnie",[
      ["forecast","Cel przed produkcją PV",num(configured)+"%"],
      ["source","Cel z uwzględnieniem rezerwy",num(target)+"%"],
      ["forecast","Limit eksportu w modelu",num(numeric(plan?.export_limit_kw??this.payload?.options?.summer_export_limit_kw),1)+" kW"]]);
    // Forecasts remain a simulation. The real readback is displayed separately
    // from calculated flows, never presented as a verified inverter response.
    const note='<p class="legend">Prognoza podziału PV. Priorytet: dom i rezerwa, następnie eksport nadwyżek PV. Odczyt regulacji jest pokazywany oddzielnie.</p>'+this.summerControlHtml();
    const at=updateTimestamp(plan?.generated_at),engineAt=updateTimestamp(this.payload?.data?.updated_at);
    if(!this.snapshotFresh()||at===null||engineAt===null||at>engineAt||engineAt-at>300000||plan?.mode!=="simulation")
      return heading+this.runtimeNoticeHtml("info","Oczekiwanie na aktualną prognozę letnią.")+note+controls+'</section>';
    if(!["ready","reserve_priority"].includes(plan.status))
      return heading+this.runtimeNoticeHtml("info","Brak potwierdzonego terminu kolejnej produkcji PV.")+note+controls+'</section>';
    const kwh=value=>num(numeric(value),1)+" kWh";
    const p10=plan.p10||{},p50=plan.p50||{},baseline=plan.baseline_p50||{};
    const status=plan.status==="ready"?"Plan chroni rezerwę i ogranicza niepotrzebne ładowanie PV.":"Priorytet rezerwy: wykorzystanie całej dostępnej nadwyżki PV.";
    return heading+this.runtimeNoticeHtml("info",status)+note+controls+this.infoListHtml("Prognoza do początku PV",[
      ["read","Początek produkcji PV",updateTimestamp(plan.morning_deadline)===null?"—":esc(time(plan.morning_deadline))],
      ["forecast","Poranny SoC P10 / P50",num(numeric(p10.morning_soc_percent))+"% / "+num(numeric(p50.morning_soc_percent))+"%"],
      ["forecast","Proponowana moc PV do magazynu teraz",num(numeric(plan?.recommended_pv_charge_kw),2)+" kW"],
      ["forecast","Pobór z sieci P10 / P50",kwh(p10.import_kwh)+" / "+kwh(p50.import_kwh)],
      ["source","Eksport P50: zwykły / letni",kwh(baseline.export_kwh)+" / "+kwh(p50.export_kwh)],
      ["forecast","Nadwyżka obcięta P50: zwykły / letni",kwh(baseline.curtailed_kwh)+" / "+kwh(p50.curtailed_kwh)]
    ])+'</section>';
  }
  seasonOverviewHtml(calendar){
    // Use the server's next *calendar* event. The PV report may refer to a
    // reserve-only boundary or still cover the first week of the current season.
    const name=key=>Object.hasOwn(seasonNames,key)?seasonNames[key]:"Brak odczytu okresu";
    const date=calendar.next_date;
    const valid=typeof date==="string"&&/^\d{4}-\d\d-\d\d$/.test(date)&&Number.isFinite(Date.parse(date));
    const next=valid?new Intl.DateTimeFormat("pl-PL",{timeZone:"UTC",day:"numeric",month:"long",year:"numeric"}).format(new Date(date)):"—";
    const weight=calendar.winter_percent;
    const known=calendar.control_enabled===true&&Number.isFinite(weight)&&weight>=0&&weight<=100;
    const share=known?weight.toLocaleString("pl-PL",{maximumFractionDigits:1})+"%":calendar.control_enabled===false?"Sterowanie sezonowe wyłączone":"Brak odczytu udziału";
    const current=Object.hasOwn(seasonNames,calendar.period)?calendar.period:"";
    return '<div class="season-summary">'+
      '<div class="season-now" data-period="'+current+'">'+(current?panelLineIcon(seasonIcons[current]):"")+
        '<div><span>Teraz</span><strong>'+this.historyValue("season_period",name(current),"Bieżący okres EMS")+'</strong></div></div>'+
      '<div class="season-next"><span>Następny okres</span><strong>'+this.historyValue("season_next_period",name(calendar.next_period),"Następny okres EMS")+
        (valid?' <small>od '+this.historyValue("season_next_date",next,"Początek następnego okresu")+'</small>':"")+'</strong></div>'+
      '<div class="season-share"><span>Udział reguł zimowych</span><strong>'+this.historyValue("winter_percent",share,"Udział reguł zimowych")+'</strong>'+
        (known?'<div aria-hidden="true"><i style="width:'+weight+'%"></i></div>':"")+'</div></div>';
  }
  seasonBaseHtml(calendar){
    // Group the saved dates in seasonal order, beginning with today's period.
    // The form below can contain drafts. Keep them out of the active calendar.
    const keys=Object.keys(seasonNames),start=Math.max(0,keys.indexOf(calendar.period));
    return '<div class="season-base">'+keys.slice(start).concat(keys.slice(0,start)).map(key=>{
      const md=calendar.dates[key];
      const day=new Date("2001-"+md+"T00:00:00Z");
      const date=Number.isFinite(+day)?new Intl.DateTimeFormat("pl-PL",{timeZone:"UTC",day:"numeric",month:"long"}).format(day):"Brak poprawnej daty";
      return '<div data-period="'+key+'">'+panelLineIcon(seasonIcons[key])+'<div><span>'+seasonNames[key]+'</span><strong>'+
        this.historyValue("season_start_"+key,date,"Data bazowa · "+seasonNames[key])+'</strong></div></div>';
    }).join("")+'</div>';
  }
  seasonArchiveChartHtml(archive){
    const all=Array.isArray(archive?.days)?archive.days.slice(-42).filter(row=>/^\d{4}-\d{2}-\d{2}$/.test(row?.date)):[];
    const valid=value=>Number.isFinite(value)&&value>=0;
    if(!all.some(row=>[row.actual_kwh,row.p50_kwh,row.p10_kwh].some(valid)))return '<p class="legend">Brak pełnych dni do porównania. Wykres pojawi się wraz z danymi archiwum.</p>';
    const window=this.seasonArchiveWindow==="all"?"all":"14",rows=window==="all"?all:all.slice(-14);
    // Derive the trend only from seven consecutive, complete measured days,
    // including the earlier days outside a shorter visible range.
    const trend=all.map((row,index)=>{
      const week=all.slice(Math.max(0,index-6),index+1);
      if(week.length!==7||!week.every((d,i)=>valid(d.actual_kwh)&&Date.parse(row.date)-Date.parse(d.date)===(6-i)*86400000))return null;
      return week.reduce((sum,d)=>sum+d.actual_kwh,0)/7;
    }).slice(-rows.length);
    // All series use one daily kWh scale. Missing observations are never zero.
    const max=Math.max(1,...rows.flatMap(row=>[row.actual_kwh,row.p50_kwh,row.p10_kwh].filter(valid)),...trend.filter(valid));
    const scale=Math.ceil(max/5)*5;
    const label=value=>valid(value)?num(value,1)+" kWh":"brak danych";
    const bar=(kind,value)=>valid(value)?'<i class="season-bar '+kind+(value===0?' zero':'')+'" style="height:'+(100*value/scale)+'%"></i>':'<i class="season-bar missing" aria-hidden="true"></i>';
    const notes=rows.map((row,index)=>row.date+" · Uzysk: "+label(row.actual_kwh)+" · P50: "+label(row.p50_kwh)+" · P10: "+label(row.p10_kwh)+(valid(trend[index])?" · Średnia 7 dni: "+label(trend[index]):""));
    const selected=rows.findIndex(row=>row.date===this.seasonChartDay),selectedIndex=selected>=0?selected:rows.length-1;
    const columns=rows.map((row,index)=>{
      const date=row.date.slice(8)+"."+row.date.slice(5,7);
      const note=notes[index];
      const mark=valid(row.p10_kwh)?'<i class="season-p10" style="bottom:'+(100*row.p10_kwh/scale)+'%"></i>':"";
      return '<div class="season-day" data-season-chart-day="'+esc(row.date)+'" tabindex="0" aria-label="'+esc(note)+'" title="'+esc(note)+'"><div class="season-bars">'+bar("actual",row.actual_kwh)+bar("p50",row.p50_kwh)+mark+'</div><small>'+((window==="14"||index%7===0||index===rows.length-1)?esc(date):"")+'</small></div>';
    }).join("");
    // Do not draw a line across a missing week. SVG is excluded from pointer
    // events so every day retains its accessible reading and keyboard focus.
    let path="",previous=false;
    const dots=trend.map((value,index)=>{
      if(!valid(value)){previous=false;return "";}
      const x=(index+.5)*100,y=100-100*value/scale;
      path+=(previous?" L":" M")+x+" "+y;previous=true;
      return '<circle cx="'+x+'" cy="'+y+'" r="1.5" vector-effect="non-scaling-stroke"/>';
    }).join("");
    const trendLayer=path?'<svg class="season-trend-line" viewBox="0 0 '+rows.length*100+' 100" preserveAspectRatio="none" aria-hidden="true"><path d="'+path+'" vector-effect="non-scaling-stroke"/>'+dots+'</svg>':"";
    const paired=rows.filter(row=>valid(row.actual_kwh)&&valid(row.p50_kwh)).length;
    const coverage='<p class="season-chart-status" role="status">Porównanie z P50: <b>'+paired+' / '+rows.length+' dni</b> · Prognoza zapisana dzień wcześniej. Brak danych nie oznacza 0 kWh.'+(!path?' Średnia: potrzeba 7 kolejnych pełnych dni pomiarów.':'')+'</p>';
    return '<div class="season-chart" aria-label="Dobowy uzysk PV i prognoza z poprzedniego dnia">'+
      '<div class="season-chart-heading"><h4>Uzysk i prognoza dobowa (kWh)</h4><label>Zakres<select id="season-chart-window"><option value="14" '+(window==="14"?"selected":"")+'>Ostatnie 14 dni</option><option value="all" '+(window==="all"?"selected":"")+'>Całe archiwum</option></select></label></div>'+coverage+
      '<div class="season-chart-legend"><span><i class="actual"></i>Uzysk rzeczywisty</span><span><i class="p50"></i>P50</span><span><i class="season-p10"></i>P10</span><span><i class="season-trend-key"></i>Średnia 7 dni</span></div>'+
      '<div id="season-chart-readout" role="status" class="season-chart-readout">'+esc(notes[selectedIndex])+'</div>'+
      '<div class="season-chart-grid"><div class="season-chart-axis"><span>'+num(scale,1)+'</span><span>'+num(scale/2,1)+'</span><span>0 kWh</span></div><div class="season-chart-scroll" tabindex="0" aria-label="Przewijany wykres dni"><div class="season-chart-days" data-window="'+window+'" style="--season-days:'+rows.length+'">'+columns+trendLayer+'</div></div></div></div>';
  }

  seasonArchiveCompletenessHtml(calendar){
    const archive=calendar.archive_display,retention=calendar.retention??{measurements:42,forecasts:21};
    if(!archive)return '<p class="legend">Kompletność archiwum: oczekiwanie na pierwszy odczyt danych dobowych.</p>';
    const meter=(key,max,label)=>{const count=archive[key];if(!Number.isInteger(count)||count<0||count>max)return "";
      return '<div class="season-complete-tile"><span>'+label+'</span><strong>'+count+' / '+max+' dni <small>('+Math.round(100*count/max)+'%)</small></strong><div class="season-complete-track" aria-hidden="true"><i style="width:'+(100*count/max)+'%"></i></div></div>';};
    return '<div class="season-completeness" aria-label="Kompletność archiwum">'+meter("actual_days",retention.measurements,"Pełny uzysk PV")+meter("forecast_days",retention.forecasts,"Zapisana prognoza P50")+meter("p10_days",retention.forecasts,"Zapisana prognoza P10")+meter("matched_days",retention.forecasts,"Dni z uzyskiem i prognozą")+'</div>';
  }
  adaptationHtml(a){
    if(!a)return "";
    // Each number opens the Recorder history for this exact series. An
    // incomplete day has no value and must never render as 0 kWh.
    const retention=this.payload?.season_calendar?.retention??{measurements:42,forecasts:21};
    const previous=numeric(a.previous_kwh),recent=numeric(a.recent_kwh);
    const forecastCount=numeric(a.forecast_days),matched=numeric(a.matches);
    // Report the actual backend prerequisites instead of an unexplained dash.
    // Unknown counts are not interpreted as zero; the factor 1 with fewer
    // than three positive forecast pairs is a fallback, not calibration.
    const unavailable=(key)=>{
      if(key==="forecast_kwh"&&forecastCount!==null&&forecastCount<2)return "Potrzebne 2 pełne dni prognozy";
      if(key==="forward_percent"&&forecastCount!==null&&forecastCount<4)return "Potrzebne 4 pełne dni prognozy";
      if(key==="forecast_error_kwh"&&matched===0)return "Brak porównania uzysku i prognozy";
      if(key==="matches"||key==="correction"||key==="forecast_error_kwh")return "Brak wyniku kalibracji";
      if(["previous_kwh","recent_kwh","reference_kwh","trend_percent"].includes(key)){
        if(typeof a.status==="string"&&a.status.includes("poziomu odniesienia"))return "Brak dodatniego poziomu odniesienia PV";
        if(typeof a.status==="string"&&a.status.includes("Za mało pełnych dni"))return "Za mało pełnych dni produkcji";
      }
      return "Brak odczytu analizy PV";
    };
    const metric=(key,label,unit="")=>{
      const value=a[key], signed=["trend_percent","forward_percent","forecast_error_kwh"].includes(key);
      const text=Number.isFinite(value)?(signed&&value>0?"+":"")+value.toLocaleString("pl-PL",{maximumFractionDigits:key==="correction"?3:1})+unit:unavailable(key);
      return this.historyValue("season_"+key,esc(text),label);
    };
    const change=previous!==null&&previous>0&&recent!==null?(recent-previous)*100/previous:null;
    const trendLabel=change===null?(previous===0?" · poprzedni uzysk 0 – brak zmiany procentowej":""):' · '+(change>0?"+":"")+num(change,1)+"% tydzień do tygodnia";
    const summary=this.infoListHtml("Najważniejsze dane analizy PV",[
      ["read","Uzysk dzienny: ostatnie 7 / poprzednie 7 dni",metric("recent_kwh","Ostatnie 7 dni"," kWh")+" / "+metric("previous_kwh","Poprzednie 7 dni"," kWh")+esc(trendLabel)],
      ["source","Zmiana względem poziomu odniesienia",metric("trend_percent","Zmiana względem poziomu PV","%")+" · poziom odniesienia "+metric("reference_kwh","Poziom odniesienia PV"," kWh")],
      ["forecast","Prognoza: pełne dni / średnia / trend",metric("forecast_days","Pełne dni prognozy")+" · "+metric("forecast_kwh","Prognoza · średnia dzienna"," kWh")+" · "+metric("forward_percent","Trend w prognozie","%")],
      ["read","Kalibracja: pary dni / średni błąd / mnożnik P50",metric("matches","Dni użyte do kalibracji")+" · "+metric("forecast_error_kwh","Średni błąd (uzysk − P50)"," kWh")+" · "+metric("correction","Współczynnik kalibracji P50","×")+(matched!==null&&matched<3?" (bez kalibracji: potrzeba 3 dni z dodatnią prognozą)":"")],
      ["read","Pełne dni pomiarów",metric("complete_days","Pełne dni pomiarów")+" / "+esc(retention.measurements)]
    ]);
    const rawStatus=typeof a.status==="string"&&!a.status.includes("_")?a.status:"Oczekiwanie na dzienną analizę PV.";
    // The seasonal fallback uses history when fewer than two complete future
    // days are available. It is not a failure of the ordinary energy plan.
    const status=rawStatus.replace("Brak pełnej prognozy. Decyzja na podstawie historii produkcji PV.",
      "Mniej niż 2 kolejne pełne dni prognozy PV. Analiza sezonu korzysta z historii produkcji.");
    const correction=a.shift===0?"Bez przesunięcia":Number.isFinite(a.shift)?
      Math.abs(a.shift)+(Math.abs(a.shift)===1?" dzień":" dni")+(a.shift<0?" wcześniej":" później"):"Brak oceny";
    const dateValue=key=>typeof a[key]==="string"&&!a[key].includes("_")?esc(a[key]):"Brak wyznaczonego terminu";
    return '<div class="season-adjust"><h3 class="season-section-heading">Korekta terminu na podstawie PV</h3>'+
      '<div class="ems-current-message ems-message-body">'+this.historyValue("season_status",this.runtimeNoticeHtml("info",status),"Historia oceny terminu")+'</div>'+
      this.infoListHtml("Korekta terminu",[
        ["read","Oceniany termin bazowy",this.historyValue("season_nominal",dateValue("nominal"),"Oceniany termin bazowy")],
        ["read","Termin według EMS",this.historyValue("season_effective",dateValue("effective"),"Termin według EMS")],
        ["source","Przesunięcie terminu",this.historyValue("season_shift",correction,"Korekta terminu")],
        ["read","Dzień analizy",this.historyValue("season_evaluated",dateValue("evaluated"),"Dzień analizy")]
      ])+
      '</div>'+
      '<div id="season-evidence" role="region" aria-labelledby="season-evidence-heading"><h3 id="season-evidence-heading" class="season-section-heading">Analiza produkcji i prognozy PV</h3>'+
      summary+this.seasonArchiveChartHtml(this.payload?.season_calendar?.archive_display)+'</div>';
  }

  seasonRetentionHtml(calendar){
    const value=calendar.retention??{measurements:42,forecasts:21},draft=this.drafts.seasonRetention??{};
    const field=(key,label,min,max)=>'<label>'+label+'<input data-season-retention="'+key+'" type="number" min="'+min+'" max="'+max+'" step="1" required value="'+esc(draft[key]??value[key])+'"'+(this.busy?' disabled':'')+'></label>';
    return '<div class="season-adjust">'+this.sectionHeaderHtml("Retencja danych sezonowych",'<button class="secondary" id="season-retention-save" '+(this.busy||!Object.keys(draft).length?'disabled':'')+'>Zapisz retencję</button>',3,"season-section-heading")+
      (calendar.archive_recording==="excluded"?this.runtimeNoticeHtml("warning","Recorder nie zapisuje encji archiwum PV. Włącz jej zapis, aby zachować dane po restarcie."):"")+
      '<div class="season-retention-form">'+field("measurements","Pomiary (dni)",21,42)+field("forecasts","Porównania prognoz (dni)",3,21)+'</div>'+
      this.infoListHtml("Archiwum sezonowe",[
        ["read","Retencja danych EMS",esc(value.measurements)+" dni pomiarów · "+esc(value.forecasts)+" dni prognoz"],
        ["read","Ostatnia tabela dobowa w EMS",this.historyValue("season_archive",esc(calendar.archive_date??"Oczekiwanie na zapis"),"Archiwum PV")]
      ])+
      this.seasonArchiveCompletenessHtml(calendar)+'</div>';
  }
  seasonSettingsHtml(){
    const calendar=this.payload?.season_calendar;
    const heading='<section id="ems-seasons" tabindex="-1" aria-label="Kalendarz okresów EMS"><h2>Kalendarz okresów EMS</h2>';
    if(!calendar?.dates)return heading+'<p>Oczekiwanie na odczyt kalendarza okresów EMS.</p></section>';
    const months=["Styczeń","Luty","Marzec","Kwiecień","Maj","Czerwiec","Lipiec","Sierpień","Wrzesień","Październik","Listopad","Grudzień"];
    const draft=this.drafts.seasonDates||{};
    const options=(values,current)=>values.map(([value,label])=>'<option value="'+esc(value)+'"'+(value===current?' selected':'')+'>'+esc(label)+'</option>').join("");
    const controls=Object.entries(seasonNames).map(([key,label])=>{
      const [month,day]=(draft[key]||calendar.dates[key]||"").split("-");
      const days=new Date(Date.UTC(2001,Number(month),0)).getUTCDate();
      return '<fieldset><legend>'+this.historyValue('season_start_'+key,label,'Historia ustawienia '+label)+'</legend><div class="season-date"><label>Dzień<select data-season-day="'+key+'">'+
        options(Array.from({length:days},(_,index)=>[String(index+1).padStart(2,"0"),String(index+1)]),day)+
        '</select></label><label>Miesiąc<select data-season-month="'+key+'">'+
        options(months.map((name,index)=>[String(index+1).padStart(2,"0"),name]),month)+'</select></label></div></fieldset>';
    }).join("");
    const editing=this.seasonEditing||Object.keys(draft).length>0;
    return heading+(calendar.period!=="winter"&&calendar.control_enabled===true&&calendar.winter_percent>0?
        '<p class="season-note">Reguły zimowe obowiązują też od października do marca. Ich udział zmienia się stopniowo.</p>':"")+this.seasonOverviewHtml(calendar)+
      this.sectionHeaderHtml("Daty bazowe",'<button type="button" class="secondary" id="season-edit" '+(this.busy?'disabled':'')+' aria-controls="season-editor" aria-expanded="'+editing+'">'+(editing?"Anuluj":"Zmień daty")+'</button>',3,"season-section-heading")+
      (this.seasonSaved?'<div id="season-dates-saved" class="ems-current-message ems-message-body">'+this.runtimeNoticeHtml("success","Zapisano daty okresów.")+'</div>':'')+
      this.seasonBaseHtml(calendar)+
      '<div id="season-editor"'+(editing?'':' hidden')+'><div class="season-dates">'+controls+'</div>'+
      '<button class="secondary" id="season-dates-save" '+(this.busy||!Object.keys(draft).length?'disabled':'')+'>Zapisz daty okresów</button></div>'+
      (calendar.adaptation?this.adaptationHtml(calendar.adaptation):'<div id="season-evidence" role="region" aria-labelledby="season-evidence-heading"><h3 id="season-evidence-heading" class="season-section-heading">Analiza produkcji i prognozy PV</h3>'+this.seasonArchiveChartHtml(calendar.archive_display)+'</div>')+this.seasonRetentionHtml(calendar)+
      '</section>';
  }
  bindSeasonSettings(archiveScroll){
    const root=this.shadowRoot;
    const scroller=root.querySelector(".season-chart-scroll");
    if(scroller&&scroller.clientWidth>0){
      // Start on the newest days on narrow phones; preserve deliberate
      // horizontal scrolling during live status updates.
      scroller.scrollLeft=archiveScroll?.atEnd!==false?scroller.scrollWidth:archiveScroll.left;
    }
    root.getElementById("season-chart-window")?.addEventListener("change",event=>{
      this.seasonArchiveWindow=event.target.value==="all"?"all":"14";this.seasonChartResetScroll=true;this.render();
    });
    for(const day of root.querySelectorAll("[data-season-chart-day]")){
      const select=()=>{
        this.seasonChartDay=day.dataset.seasonChartDay;
        const readout=root.getElementById("season-chart-readout");
        if(readout)readout.textContent=day.getAttribute("aria-label");
      };
      day.addEventListener("click",select);
      day.addEventListener("focus",select);
    }
    const retentionButton=root.getElementById("season-retention-save");
    for(const input of root.querySelectorAll("[data-season-retention]"))input.addEventListener("input",()=>{
      this.drafts.seasonRetention={...this.drafts.seasonRetention,[input.dataset.seasonRetention]:input.value};
      if(retentionButton)retentionButton.disabled=false;
    });
    retentionButton?.addEventListener("click",()=>{
      const values={};
      for(const input of root.querySelectorAll("[data-season-retention]")){
        if(!input.reportValidity())return;
        values[input.dataset.seasonRetention]=Number(input.value);
      }
      void this.command({command:"season_retention",season_retention:values},"seasonRetention","Nie zapisano retencji. Wpisz 21–42 dni pomiarów i 3–21 dni porównań prognoz.");
    });
    const button=root.getElementById("season-dates-save");
    if(!button)return;
    root.getElementById("season-edit")?.addEventListener("click",async()=>{
      const open=root.getElementById("season-edit").getAttribute("aria-expanded")==="true";
      if(!open&&(this.payload?.mode==="active"||this.postSavePending())&&!await this.beginConfigurationEdit())return;
      this.seasonEditing=!open;
      this.seasonSaved=false;
      if(open){delete this.drafts.seasonDates;await this.finishConfigurationEdit();}
      this.render();
      this.shadowRoot.getElementById("season-edit")?.focus({preventScroll:true});
    });
    const record=key=>{
      const month=root.querySelector('[data-season-month="'+key+'"]').value;
      const day=root.querySelector('[data-season-day="'+key+'"]');
      const max=new Date(Date.UTC(2001,Number(month),0)).getUTCDate();
      const value=String(Math.min(Number(day.value),max)).padStart(2,"0");
      // Keep the day usable when a month changes, without rerendering the editor.
      day.innerHTML=Array.from({length:max},(_,index)=>{
        const id=String(index+1).padStart(2,"0");
        return '<option value="'+id+'"'+(id===value?' selected':'')+'>'+(index+1)+'</option>';
      }).join("");
      day.value=value;
      this.drafts.seasonDates={...this.drafts.seasonDates,[key]:month+"-"+value};
      this.seasonSaved=false;
      root.getElementById("season-dates-saved")?.remove();
      button.disabled=false;
    };
    root.querySelectorAll("[data-season-month]").forEach(select=>select.addEventListener("change",()=>record(select.dataset.seasonMonth)));
    root.querySelectorAll("[data-season-day]").forEach(select=>select.addEventListener("change",()=>record(select.dataset.seasonDay)));
    button.addEventListener("click",async()=>{
      const dates={...this.payload.season_calendar.dates,...this.drafts.seasonDates};
      if(await this.command({command:"season_dates",season_dates:dates},"seasonDates",
          "Nie zapisano dat okresów. Sprawdź, czy daty są różne i zachowują kolejność wiosna, lato, jesień, zima.")){
        this.seasonEditing=false;
        this.seasonSaved=true;
        this.render();
      }
    });
  }
  planNoticeHtml(){
    const data=this.payload?.data||{},plan=data.plan||{};
    if(this.g11Configured())return ""; // Forecast gaps cannot invalidate a saved UPS schedule.
    // Do not mistake a normal recalculation for a failure, or show an old
    // plan problem as current when the engine snapshot itself is stale.
    if(!this.snapshotFresh())return "";
    let message="";
    if(plan.source==="own_conservative_fallback"||plan.status==="fallback")
      message="EMS korzysta z planu zachowawczego. "+this.planReasonText(plan.reason);
    else if(data.waiting_for_plan_inputs===true)
      message="EMS czeka na poprawne dane potrzebne do obliczenia planu. Sprawdź Diagnostykę.";
    else if(plan.status==="unreachable"){
      // The planner's aggregate risk also includes protected utility imports and
      // physical limits. Do not label every risk as an unattainable SoC goal.
      const goals=Object.values(plan.targets||{}).filter(t=>t&&t.unreachable===true);
      const shortfall=goals.find(t=>Number.isFinite(t.soc_percent)&&Number.isFinite(t.projected_p10_deadline_soc_percent)&&t.projected_p10_deadline_soc_percent+.01<t.soc_percent&&t.grid_charge_allowed===true);
      const required=goals.find(t=>Number.isFinite(t.required_soc_percent)&&Number.isFinite(t.soc_percent)&&t.required_soc_percent>t.soc_percent+.01);
      const protectedImport=numeric(plan.forecast_coverage?.p10_protected_import_kwh??plan.p10?.protected_import_kwh),gridExcess=numeric(plan.forecast_coverage?.p10_grid_limit_excess_kwh??plan.p10?.grid_limit_excess_kwh);
      const risks=[];
      if(shortfall){
        const deadline=time(shortfall.deadline);
        const when=deadline==="—"?"":" na "+deadline.replace(/,?\s+(?=\d{2}:\d{2}$)/,", godz. ");
        risks.push("Ostrożna prognoza (P10)"+when+": "+num(shortfall.projected_p10_deadline_soc_percent,1)+"% SoC przy celu "+num(shortfall.soc_percent,1)+"%");
      }
      if(required&&!shortfall)risks.push("Wyliczona rezerwa "+num(required.required_soc_percent,1)+"% przekracza dostępny cel "+num(required.soc_percent,1)+"%");
      if(protectedImport!==null&&protectedImport>.005)risks.push("możliwy pobór z sieci w chronionej strefie: "+num(protectedImport,2)+" kWh");
      if(gridExcess!==null&&gridExcess>.005)risks.push("ryzyko przekroczenia limitu przyłącza: "+num(gridExcess,2)+" kWh");
      message=risks.length?(shortfall?"":"Prognoza P10: ")+risks.join("; ")+".":"Prognoza wskazuje ryzyko niedoboru energii lub mocy. Sprawdź Prognozę modelu.";
    }
    else if(plan.quality==="invalid"||(!data.planning&&this.payload?.mode==="active"&&plan.quality!=="valid"))
      message=this.planReasonText(plan.reason);
    return message?this.runtimeNoticeHtml("warning",message,"plan"):"";
  }
  runtimeMessagesHtml(){
    const data=this.payload?.data||{};
    const fresh=this.snapshotFresh();
    const reason=data.control?.runtime_reason||data.control?.reason||data.status;
    const activity=typeof data.runtime_activity==="string"&&fresh?data.runtime_activity:
      fresh?this.currentStatusText(reason):"Oczekiwanie na aktualny stan silnika.";
    const warning=message=>this.runtimeNoticeHtml("warning",message);
    const error=message=>this.runtimeNoticeHtml("error",message);
    const timestamp=data.updated_at&&Number.isFinite(new Date(data.updated_at).getTime())
      ?new Date(data.updated_at).toLocaleString("pl-PL",{timeZone:"Europe/Warsaw",...(fresh?{}:{day:"2-digit",month:"2-digit"}),hour:"2-digit",minute:"2-digit",second:"2-digit"}):null;
    const slot=data.control?.g11_slot,soc=numeric(data.inputs?.soc),goal=numeric(slot?.soc);
    const confirmedG11Target=!this.g11Configured()||reason==="top_balance_completed"||slot?.grid_charge_allowed===true&&data.inputs?.soc_valid===true&&soc!==null&&goal!==null&&soc>=goal;
    const activityTone=fresh&&confirmedG11Target&&["target_reached","maximum_soc_reached","top_balance_completed"].includes(reason)?"success":"info";
    const activityHtml=this.runtimeNoticeHtml(activityTone,activity,"activity")+
      (timestamp?'<small class="sub">'+(fresh?'Stan silnika z ':'Ostatni odczyt: ')+esc(timestamp)+'</small>':"");
    const runtime=this.runtimeErrorHtml();
    const runtimeAlert=runtime.includes("runtime-idle")||(!fresh&&runtime.includes("Oczekiwanie na aktualny stan silnika."))?"":runtime;
    // Keep a concurrent safety limit visible even when the last command failed.
    const capNotice=fresh&&data.runtime_notice&&!runtimeAlert.includes(esc(data.runtime_notice))
      ?warning(data.runtime_notice):"";
    const owners=data.owner?.conflicts||data.owner?.blocking||data.conflicts||[];
    const ownerNotice=owners.length?this.runtimeNoticeHtml("blocking","Przejęcie sterowania blokują: "+owners.join(", ")+"."):"";
    const stale=this.payload&&!fresh?warning("Brak aktualnego odczytu silnika. Oczekiwanie na świeży stan z Home Assistanta."):"";
    const {savedMode,actualMode,mismatch}=this.topologyModes();
    // Only a fresh actual setting can establish a mismatch. Keep its error
    // in the shared header, not repeated in each view or shown for agreement.
    const topologyNotice=mismatch?this.runtimeNoticeHtml("error",
      "Niezgodność trybu falownika. Tryb pracy falownika to "+actualMode+", a EMS ustawiono na "+savedMode+". Sprawdź konfigurację przed uruchomieniem sterowania.","topology-mode"):"";
    const blockers=fresh&&Array.isArray(data.configuration_blockers)?data.configuration_blockers.filter(x=>typeof x==="string"&&x.trim()):[];
    const setupNotice=blockers.length?this.runtimeNoticeHtml("blocking","Sterowanie zablokowane do uzupełnienia konfiguracji. "+blockers.join(" "),"configuration-blocked"):"";
    const important=setupNotice+ownerNotice+stale+runtimeAlert+capNotice+topologyNotice+this.planNoticeHtml();
    const rejected=this.actionErrorVisible()?error(this.actionError.message):this.error&&this.error!==this.actionError?.message?error(this.error):"";
    const code=Object.hasOwn(data,"current_error")?data.current_error:data.error;
    const actions={
      ownership_conflict:"Sprawdź, który sterownik ma zarządzać falownikiem.",
      restored_active_preflight_failed:"Sprawdź świeże pomiary i plan przed ręcznym wznowieniem sterowania.",
      battery_low_soc_unavailable:"Sprawdź przypisanie encji Battery low SOC w diagnostyce.",
    };
    const calendar=this.payload?.options?.tariff_calendar;
    const tariffNotice=calendar?.valid===false?this.tariffCalendarWarning(calendar):"";
    const manual=(fresh&&Object.hasOwn(actions,code)?warning(actions[code]):"")+
      (fresh&&data.tou_switch_notice?warning(data.tou_switch_notice):"")+
      (tariffNotice?this.runtimeNoticeHtml("blocking",tariffNotice):"")+
      (data.configuration_notice?warning(data.configuration_notice):"")+
      (this.postSaveState().status==="blocked"?this.postSaveHtml(true):"")+rejected;
    const row=(name,label,body)=>this.statusRowHtml(label,body,name);
    // Omit empty groups and keep every concurrent issue visible in priority order.
    const content=(important?row("important","Najważniejsze",important):"")+
      (manual?row("manual","Wymaga reakcji",manual):"")+row("activity","Bieżąca praca",activityHtml);
    return this.historyValue("runtime_message",content,"Historia komunikatu silnika","runtime-history-toggle");
  }
  hardwareNoticesHtml(){
    const notices=this.payload?.hardware_notices??this.payload?.data?.hardware_notices;
    if(!Array.isArray(notices)||!notices.length)return "";
    const rows=notices.filter(row=>row&&/^[a-f0-9]{32}$/.test(row.id)&&typeof row.message==="string").map(row=>{
      // A confirmed register readback is informational; an outstanding
      // discrepancy remains a warning. Keep old payloads conservative.
      const level=row.status==="confirmed"?"info":"warning";
      return '<div class="notice ems-message hardware-notice" data-severity="'+level+'"><span>'+this.noticeSeverityLabel(level)+
        this.entityHistoryValue(row.entity,esc(row.message),"Historia nastawy falownika")+'</span>'+
        '<button class="secondary" type="button" data-dismiss-hardware-notice="'+row.id+'" aria-label="Zamknij komunikat o ustawieniu falownika"'+
        (this.busy?' disabled':'')+'>×</button></div>';
    }).join("");
    return rows?'<div class="hardware-notices" aria-label="Ustawienia falownika" aria-live="polite">'+rows+'</div>':"";
  }
  startupControlHtml(){
    const issue=this.payload?.data?.startup_control_issue;
    if(typeof issue!=="string"||!issue)return "";
    return '<div role="status" class="notice warning" data-severity="warning">'+this.noticeSeverityLabel("warning")+'Sterowanie jest włączone. EMS czeka, aż kontrola startowa dopuści wysyłanie poleceń. '+esc(issue)+'</div>';
  }
  snapshotFresh(){if(this.statusReadFailed)return false;const at=this.payload?.data?.updated_at;if(!at)return false;const age=Date.now()-new Date(at).getTime();return Number.isFinite(age)&&age>=0&&age<=30000;}
  deyeBatteryReadings(){
    // The Deye ESPHome package gives battery power, voltage and current the
    // same device prefix. The EMS voltage source may instead point to a BMS.
    const power=this.payload?.sources?.battery_power;
    const prefix=typeof power==="string"&&/^sensor\.\w+_battery_power$/.test(power)
      ? power.slice(0,-"_battery_power".length):"sensor.deye_inverter";
    const read=(suffix,unit)=>{
      const entity=prefix+"_battery_"+suffix;
      const state=this._hass?.states?.[entity];
      return {entity:state?entity:null,value:state?.attributes?.unit_of_measurement===unit?numeric(state.state):null};
    };
    return {voltage:read("voltage","V"),current:read("current","A")};
  }
  measurement(key){
    const input=this.payload?.data?.inputs;
    if(!this.snapshotFresh()||!input)return null;
    if(key==="soc")return input.soc_valid===true?numeric(input.soc):null;
    if(input.telemetry_valid===true)return numeric(input[key]);
    if(this.payload?.mode!=="shadow")return null;
    // The coordinator validates each physical input before publishing it and
    // sends null for a rejected reading. This fallback is for display only.
    if(/^(?:battery_power|voltage|current_a|grid_port_(?:l[123]_)?power|raw_load_(?:l[123]_)?power)$/.test(key))return numeric(input[key]);
    if(!/^(?:grid_(?:l[123]_)?power|load_(?:l[123]_)?power|outside_load_w)$/.test(key)||input.topology!==this.payload?.options?.topology)return null;
    if(input.topology==="load_only"&&key!=="outside_load_w")return numeric(input[key]);
    if(input.topology==="load_with_external_ct"&&input.outside_power_valid===true&&!input.topology_error)return numeric(input[key]);
    return null;
  }
  ctBalanceIssueText(issue){
    const d=issue?.ct_detail;
    const meter=["CT","GRID","LOAD"].includes(d?.meter)?d.meter:"";
    const phase=["L1","L2","L3"].includes(d?.phase)?d.phase:"łącznie";
    const watts=value=>num(numeric(value))+" W";
    const sources=Array.isArray(d?.sources)?d.sources.filter(key=>typeof key==="string"&&/^(?:ct_)?grid_(?:l[123]_)?power$/.test(key)).map(key=>this.sourceFieldLabel(key)).join(", "):"";
    switch(d?.code){
      case "ct_and_grid_port_require_distinct_meters": return "Zero Export To CT — bilans odrzucony. Brak osobnego przypisania dla "+sources;
      case "ct_report_time_missing": return "Zero Export To CT — bilans odrzucony. Brak czasu raportu dla "+sources;
      case "ct_and_grid_port_not_synchronised": return "Zero Export To CT — bilans odrzucony. Różnica czasu raportów wyniosła "+num(d.seconds,1)+" s przy limicie "+num(d.limit_seconds,0)+" s ("+sources+")";
      case "invalid_ct_measurements": return "Zero Export To CT — bilans odrzucony. Brak poprawnego pomiaru "+meter+" ("+phase+")";
      case "invalid_load_measurements": return "Zero Export To CT — bilans odrzucony. Ujemny odczyt LOAD ("+phase+") wyniósł "+watts(d.value_w);
      case "inconsistent_phase_totals": return "Zero Export To CT — bilans odrzucony. "+meter+" zgłosił "+watts(d.total_w)+", a suma faz wyniosła "+watts(d.sum_w)+". Dopuszczalna różnica to "+watts(d.limit_w);
      case "ct_branch_exceeds_total_load": return "Zero Export To CT — odbiory między GRID a CT ("+watts(d.branch_w)+") przekraczają moc całego domu ("+watts(d.total_w)+"). Sprawdź przypisanie Deye Load Power i pomiarów CT.";
      case "negative_outside_load_check_ct_direction": return "Zero Export To CT — bilans odrzucony ("+phase+"). CT "+watts(d.ct_w)+", GRID "+watts(d.grid_w)+". Różnica "+watts(d.difference_w)+" poniżej progu −200 W";
      case "ct_phase_reports_asynchronous": return "Zero Export To CT — odczyty faz z różnych chwil ("+phase+", odstęp "+num(d.seconds,1)+" s). CT "+watts(d.ct_w)+", GRID "+watts(d.grid_w)+". Sumy pozostają zgodne: CT "+watts(d.total_ct_w)+", GRID "+watts(d.total_grid_w)+". Sterowanie korzysta z osobnych sum";
      default: return "Zero Export To CT — bilans odrzucony. Brak szczegółów tej kontroli";
    }
  }
  cvlHtml(modules,locked){
    const live=this.payload?.data?.cvl||{},cfg=this.drafts.cvl||live.config||{};
    const disabled=locked||this.busy||this.payload?.mode!=="shadow"||live.phase?" disabled":"";
    const attr=(name,label,value)=>'<label>'+esc(label)+'<input data-top-balance-field data-cvl="'+name+'" type="text" value="'+esc(String(value??""))+'"'+disabled+'></label>';
    const mode=cfg.mode||(cfg.read?"read":"off");
    const choices=[["off","Wyłączone"],["read","Tylko odczyt"],["cell","JK – V na ogniwo"],["pack","YamBMS – V pakietu"]];
    const fields=mode==="off"?"":attr("read","CVL widziane przez falownik (sensor, V)",cfg.read);
    const write=mode==="cell"||mode==="pack";
    const guards=modules.map((m,i)=>{
      const row=cfg.guards?.[i]||{};
      return '<fieldset><legend>Moduł '+(i+1)+' · '+esc(m)+'</legend>'+
        [["count","Liczba ogniw (encja)"],["highest","Najwyższe napięcie ogniwa (sensor, V)"],
         ["ovp","Próg OVP ogniwa (encja, tylko odczyt V)"],["allowed","Zgoda na ładowanie (binary_sensor)"],
         ["ceiling","Dopuszczalny limit producenta (V/ogniwo)"]].map(([key,label])=>attr(i+"."+key,label,row[key])).join("")+'</fieldset>';
    }).join("");
    const head=this.sectionHeaderHtml("Limit napięcia BMS (CVL)",'<button id="toggle-cvl" type="button" aria-expanded="'+Boolean(this.cvlOpen)+'">'+(this.cvlOpen?'Zamknij':'Ustawienia')+'</button>',3);
    if(!this.cvlOpen)return head;
    return head+'<div class="balance-cvl">'+
      '<p class="legend">Ustawienia zmienisz w obserwacji. Zapis jest dobrowolny. EMS użyje napięcia TOP BALANCE tylko po sprawdzeniu wszystkich modułów i przywróci poprzednią nastawę. Nie zmienia OVP.</p>'+
      '<div class="balance-settings"><label>Obsługa CVL<select data-cvl="mode" data-top-balance-field'+disabled+'>'+
      choices.map(([key,name])=>'<option value="'+key+'"'+(mode===key?' selected':'')+'>'+name+'</option>').join("")+'</select></label>'+fields+
      (write?attr("write",mode==="cell"?"JK Cell Request Charge Voltage (number)":"YamBMS Bulk Voltage (number)",cfg.write)+
        attr("cells","Liczba ogniw w szeregu",cfg.cells)+(mode==="pack"?attr("total","BMS count (sensor)",cfg.total)+
        attr("combined","BMS combined (sensor)",cfg.combined)+attr("offset","Charger Offset V (number, tylko odczyt)",cfg.offset):"")+
        (guards||'<p>Najpierw dodaj encje prądu wszystkich modułów.</p>'):"")+
      '</div><button id="save-cvl" type="button"'+disabled+'>Zapisz ustawienia CVL</button></div>';
  }
  cvlNoticeHtml(){
    const live=this.payload?.data?.cvl;
    if(!live)return "";
    const unit=live.config?.mode==="cell"?" V/ogniwo":" V";
    const text=(numeric(live.voltage)>0?"Limit CVL falownika: "+num(live.voltage,2)+" V. ":"Brak świeżego odczytu CVL falownika. ")+
      (live.original?"Pierwotna nastawa: "+live.original+unit+". ":"")+(live.message||"");
    return this.runtimeNoticeHtml(live.phase==="conflict"?"error":live.phase==="restore"||!live.voltage?"warning":"info",text);
  }
  bindCvl(){
    const root=this.shadowRoot;
    root.getElementById("toggle-cvl")?.addEventListener("click",()=>{
      this.cvlOpen=!this.cvlOpen;if(!this.cvlOpen)delete this.drafts.cvl;this.render();
    });
    const read=()=>{
      const config={guards:[]};
      root.querySelectorAll("[data-cvl]").forEach(el=>{
        const [k,field]=el.dataset.cvl.split("."),value=el.value.trim();
        if(field)(config.guards[Number(k)]??={})[field]=value;
        else config[k]=value;
      });
      return config;
    };
    root.querySelectorAll("[data-cvl]").forEach(el=>el.addEventListener(el.tagName==="SELECT"?"change":"input",()=>{
      this.drafts.cvl=read();
      if(el.tagName==="SELECT"){el.blur();this.render();}
    }));
    root.getElementById("save-cvl")?.addEventListener("click",()=>{
      const config=read();
      void this.command({command:"cvl_config",cvl_config:config.mode==="off"?{}:config},"cvl",
        "Nie zapisano CVL. Sprawdź tryb obserwacji, encje ESPHome i zabezpieczenia wszystkich modułów.");
    });
  }
  topBalanceHtml({balancing,restoring,balanceTarget,balanceVoltage,balanceEndCurrent,balanceModules=[],completed,endedAt,active,fresh,inputs,control,voltageHtml="—",chargeCurrentHtml="—"}){
    const pending=this.payload?.data?.top_balance_request;
    const waiting=pending?.waiting_for;
    const queue=Array.isArray(waiting);
    const issues=queue?this.telemetryIssueText(pending.issues):"";
    const waitText=queue&&waiting.length?"EMS czeka na "+waiting.join(", ")+". "+(issues?"Do sprawdzenia — "+issues+". ":"")+"Po potwierdzeniu warunków uruchomi wyrównywanie automatycznie.":"EMS sprawdza warunki startu i nastawy bieżącego slotu.";
    const phase=control?.top_balance_phase;
    const states={
      waiting_for_zero:["warning","Oczekiwanie na 0 A","EMS czeka na odczyt zerowej nastawy prądu przed zmianą ustawień falownika."],
      setting_target:["forecast","Ustawianie celu SoC","EMS ustawia cel i czeka na jego odczyt z falownika."],
      enabling_charge:["forecast","Włączanie doładowania","EMS włącza doładowanie z sieci i czeka na jego potwierdzenie."],
      current_requested:["forecast","Polecenie przyjęte przez HA","EMS czeka na odczyt nowej nastawy falownika."],
      waiting_for_readback:["forecast","Oczekiwanie na odczyt nastawy","EMS czeka na potwierdzenie wcześniejszego polecenia."],
      waiting_for_charge_measurement:["forecast","Potwierdzanie ładowania","EMS czeka na świeże pomiary po potwierdzeniu dodatniej nastawy prądu w tej sesji."],
      waiting_for_dispatch:["warning","Oczekiwanie na możliwość wysłania","Kontrola świeżych pomiarów i poprzednich poleceń nadal obowiązuje."],
      waiting_for_grid_headroom:["warning","Oczekiwanie na zapas mocy","EMS wznowi TOP BALANCE po odzyskaniu zapasu na GRID lub przyłączu."],
      waiting_for_headroom:["warning","Brak dostępnego prądu","EMS czeka na zapas w limitach instalacji."],
      reducing_current:["warning","Ograniczanie prądu","EMS dostosowuje nastawę do limitów instalacji."],
      charging_allowed:["forecast","Nastawa ładowania aktywna","Falownik zgłasza dodatnią nastawę prądu ładowania z sieci."],
      waiting_for_safety:["warning","Oczekiwanie na bezpieczne warunki","Cel jest zapisany. EMS wznowi sesję po potwierdzeniu pomiarów, limitów i stanu falownika."],
      waiting_for_settings:["warning","Uzgadnianie ustawień falownika","Cel jest zapisany. EMS wznowi sesję po potwierdzeniu ustawień i warunków ładowania."],
      waiting_for_slot:["warning","Oczekiwanie na odczyt nowego slotu","Cel jest zapisany. EMS czeka na potwierdzenie nastaw bieżącego slotu."],
      voltage_stopping:["warning","Wstrzymywanie doładowania","Osiągnięto "+num(balanceVoltage,2)+" V. EMS czeka na odczyt 0 A i wyłączenie doładowania z sieci."],
      voltage_limit:["warning","Osiągnięto limit napięcia","EMS wstrzymał doładowanie z sieci do spadku napięcia poniżej "+num(balanceVoltage,2)+" V."],
      waiting_for_taper:["forecast","Oczekiwanie na spadek prądu baterii","EMS czeka, aż prąd każdego wybranego modułu spadnie poniżej "+num(balanceEndCurrent,2)+" A."],
      restore_error:["warning","Problem z powrotem do taryfy","EMS nie mógł zweryfikować zapamiętanych nastaw."]
    };
    const state=queue?["message","Oczekiwanie na start",waitText]:
      !fresh?["warning","Brak aktualnego odczytu","Oczekiwanie na świeże dane z EMS." ]:
      (balancing||restoring)&&phase==="restore_error"?states.restore_error:
      restoring||balancing&&phase==="restoring"?["read","Przywracanie nastaw","EMS przywraca zwykłe ustawienia taryfy."]:
      balancing?(Object.hasOwn(states,phase)?states[phase]:["forecast","Uruchamianie","EMS sprawdza nastawy i warunki ładowania."]):
      !active?["read","Tryb obserwacji","Włącz sterowanie EMS, aby uruchomić wyrównywanie."]:
      inputs?.telemetry_valid===false||inputs?.soc_valid===false?["warning","Brak poprawnych pomiarów","Sprawdź Diagnostykę pomiarów."]:
      completed?["success","Wyrównywanie zakończone","Prąd ładowania spadł poniżej zadanego progu. EMS przywrócił nastawy taryfy."]:
      ["source","Gotowy do uruchomienia","Wpisz cel SoC, limit napięcia baterii i prąd końcowy."];
    const [tone,status,detail]=state;
    const ended=updateTimestamp(endedAt);
    const endTime=ended===null?[]:[["read","Koniec ostatniej sesji",
      '<time datetime="'+esc(endedAt)+'">'+esc(new Date(ended).toLocaleString("pl-PL",{timeZone:"Europe/Warsaw",year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",second:"2-digit"}))+'</time>']];
    const editor=this.drafts.topBalanceModule??{};
    const buttonsDisabled=this.busy||queue?' disabled':'';
    // Current-source rows use the same read tone as the measured battery values above.
    // Keep the action group within its row even when a long entity ID wraps on mobile.
    const moduleRows=balanceModules.map(entity=>'<li class="info-read balance-module-row"><b class="balance-module-name">'+this.entityHistoryValue(entity,esc(entity),entity)+'</b><div class="balance-row-actions">'+
      '<button class="secondary" type="button" data-module-edit="'+esc(entity)+'" aria-label="Edytuj '+esc(entity)+'"'+buttonsDisabled+'>Edytuj</button>'+
      '<button class="secondary" type="button" data-module-delete="'+esc(entity)+'" aria-label="Usuń '+esc(entity)+'"'+buttonsDisabled+'>Usuń</button></div></li>').join("");
    const moduleEditor='<div class="balance-modules"><h3 class="balance-heading">Encje prądu modułów</h3>'+
      '<ul class="panel-info-list" aria-label="Encje prądu modułów">'+(moduleRows||'<li class="info-read">Dodaj po jednej encji rzeczywistego prądu dla każdego modułu.</li>')+'</ul>'+
      '<label class="balance-heading balance-editor-label" for="top-balance-modules">'+(editor.original?'Edytowana encja':'Nowa encja prądu')+'</label>'+
      '<ul class="panel-info-list"><li class="info-read balance-module-row"><input id="top-balance-modules" data-top-balance-field type="text" placeholder="sensor.modul_1_prad" value="'+esc(editor.value??"")+'"'+buttonsDisabled+'>'+
      '<div class="balance-row-actions"><button type="button" id="top-balance-module-save"'+buttonsDisabled+'>'+(editor.original?'Zapisz zmianę':'Dodaj i zapisz')+'</button>'+
      (editor.original?'<button type="button" id="top-balance-module-cancel" class="secondary"'+buttonsDisabled+'>Anuluj</button>':'')+'</div></li></ul>'+
      (balancing||restoring?'<p class="legend">Zmiany listy obowiązują od następnej sesji.</p>':'')+'</div>';
    const sessionButton='<button id="top-balance" class="'+(balancing?'secondary':'')+'" '+(this.busy||restoring||!queue&&!balancing&&(!active||!balanceModules.length)?'disabled':'')+'>'+(queue?'Anuluj oczekiwanie':restoring?'Przywracanie nastaw…':balancing?'Zakończ wyrównywanie':'Uruchom wyrównywanie')+'</button>';
    return '<section class="top-balance" id="ems-balance" tabindex="-1" aria-label="TOP BALANCE">'+this.sectionHeaderHtml("TOP BALANCE - Wyrównywanie ogniw",sessionButton)+
      (queue?this.runtimeNoticeHtml("info","Przyjęto polecenie TOP BALANCE. "+waitText):"")+
      this.cvlNoticeHtml()+this.infoListHtml("Stan wyrównywania ogniw",[
        [tone,"Stan",esc(status)],...(queue?[]:[[tone==="success"?"success":"forecast","Co robi EMS",esc(detail)],...endTime]),
        ["read","Aktualne napięcie baterii",voltageHtml],
        ["read","Aktualny prąd ładowania baterii",chargeCurrentHtml]
      ])+moduleEditor+this.cvlHtml(balanceModules,queue||balancing||restoring)+
      '<h3 class="balance-heading">Nastawy wyrównywania</h3><div class="actions balance-settings"><label>Docelowy SoC (%)<input id="top-balance-target" data-top-balance-field type="number" min="1" max="100" step="1" value="'+esc(balanceTarget)+'" '+(queue||balancing||restoring||this.busy?'disabled':'')+'></label>'+
      '<label>Maksymalne napięcie baterii (V)<input id="top-balance-voltage" data-top-balance-field type="number" min="0.1" step="0.01" value="'+esc(balanceVoltage)+'" '+(queue||balancing||restoring||this.busy?'disabled':'')+'></label>'+
      '<label>Prąd końcowy na moduł (A)<input id="top-balance-end-current" data-top-balance-field type="number" min="0.1" step="0.01" value="'+esc(balanceEndCurrent)+'" '+(queue||balancing||restoring||this.busy?'disabled':'')+'></label>'+
      '</div>'+
      '<p class="legend">EMS sprawdza prąd końcowy po potwierdzeniu pomiarem, że ładowanie trwa w tej sesji. Wyrównywanie kończy się, gdy świeży odczyt każdego modułu spadnie poniżej progu, również przy SoC niższym od celu. Po osiągnięciu limitu napięcia EMS wstrzymuje doładowanie z sieci.</p></section>';
  }
  telemetryIssueText(issues=this.payload?.data?.inputs?.telemetry_issues){
    const sourceNames={battery_alarm:"alarm baterii",battery_fault:"błąd baterii",battery_power:"moc baterii",grid_power:"moc portu GRID",grid_l1_power:"GRID L1",grid_l2_power:"GRID L2",grid_l3_power:"GRID L3",load_power:"moc LOAD",load_l1_power:"LOAD L1",load_l2_power:"LOAD L2",load_l3_power:"LOAD L3",voltage:"napięcie baterii",bms_charge_current:"limit BMS",bms_blocking_charge:"zgoda BMS",max_charge_current_number:"limit Deye",grid_current_number:"nastawa prądu",battery_low_soc:"próg Battery low SOC",soc:"SoC baterii",reserve:"rezerwa SoC",ct_balance:"bilans w trybie Zero Export To CT",charge_power:"zgodność czasowa mocy",ct_grid_power:"moc CT",ct_grid_l1_power:"CT L1",ct_grid_l2_power:"CT L2",ct_grid_l3_power:"CT L3"};
    const issueNames={missing:"brak odczytu",restored:"odczyt przywrócony",wrong_unit:"błędna jednostka",invalid:"błędny odczyt",future:"błędny czas odczytu",stale:"oczekiwanie na nowy raport",time_skew:"odczyty z różnych chwil",alias:"powtórzone przypisanie"};
    if(!Array.isArray(issues))return "";
    const messages=issues.filter(v=>v&&typeof v==="object"&&Object.hasOwn(sourceNames,v.source)&&Object.hasOwn(issueNames,v.reason)).map(v=>v.source==="ct_balance"?this.ctBalanceIssueText(v):sourceNames[v.source]+": "+issueNames[v.reason]);
    return [...new Set(messages)].slice(0,3).join("; ");
  }
  telemetryDetailRows(){
    const details=this.payload?.data?.inputs?.telemetry_details;
    return (Array.isArray(details)?details:[]).slice(0,80).filter(row=>row&&typeof row==="object"&&!Array.isArray(row)&&typeof row.source==="string");
  }
  nativeReportProof(row){
    const at=updateTimestamp(row?.last_reported);
    return row?.timestamp_source==="esphome_live"&&row.platform==="esphome"&&Number.isSafeInteger(row.stream_samples)&&row.stream_samples>=2&&
      at!==null&&at<=Date.now()&&typeof row.age_seconds==="number"&&Number.isFinite(row.age_seconds)&&row.age_seconds>=0;
  }
  telemetryRowValid(row){return row?.valid===true&&(row.timestamp_source===undefined||row.timestamp_source==="home_assistant"||this.nativeReportProof(row));}
  infoListHtml(title,rows){
    // Values may contain escaped history buttons; labels and classes stay controlled here.
    return '<ul class="panel-info-list" aria-label="'+esc(title)+'">'+rows.map(([tone,label,value])=>
      '<li class="info-'+tone+'"><span>'+esc(label)+'</span><b>'+value+'</b></li>').join("")+'</ul>';
  }
  reportStreamHtml(){
    const stream=this.payload?.data?.inputs?.report_stream;
    if(!stream||typeof stream!=="object"||Array.isArray(stream))return "";
    const heading='<div aria-label="Raporty ESPHome"><h3>Raporty ESPHome</h3>';
    if(!this.snapshotFresh())return heading+'<p>Brak bieżącego statusu odbioru raportów.</p></div>';
    const count=value=>typeof value==="number"&&Number.isSafeInteger(value)&&value>=0&&value<=1000000?value:null;
    const providers=count(stream.providers),connected=count(stream.connected_providers),bindings=count(stream.bindings),verified=count(stream.verified_sources);
    const coherent=providers!==null&&connected!==null&&bindings!==null&&verified!==null&&connected<=providers&&verified<=bindings;
    const statuses={ready:coherent&&connected>0&&verified>0?"Odbiór raportów działa.":"Oczekiwanie na potwierdzenie odbioru raportów.",warming_up:"Oczekiwanie na kolejne zgodne raporty.",connecting:"Łączenie ze źródłem ESPHome.",not_applicable:"Dla tych przypisań nie jest używany dodatkowy odbiór ESPHome; obowiązują znaczniki HA.",unavailable:"Dodatkowy odbiór ESPHome jest niedostępny; obowiązują pierwotne kontrole znaczników HA."};
    const status=Object.hasOwn(statuses,stream.status)?statuses[stream.status]:"Brak potwierdzonego statusu odbioru raportów.";
    const values=[
      [stream.status==="ready"&&coherent&&connected>0&&verified>0?"source":"warning","Odbiór raportów",'<span role="status">'+esc(status)+'</span>'],
      ["forecast","Połączenia",this.historyValue("esp_connections",num(connected,0),"Nawiązane połączenia ESPHome")+" / "+this.historyValue("esp_providers",num(providers,0),"Dostępne połączenia ESPHome")],
      ["read","Przypisane źródła",this.historyValue("esp_bindings",num(bindings,0),"Przypisane źródła ESPHome")],
      ["source","Potwierdzone źródła",this.historyValue("esp_verified",num(verified,0),"Potwierdzone źródła ESPHome")]
    ];
    return heading+this.infoListHtml("Raporty ESPHome",values)+'<p class="legend">Dodatkowe połączenie tylko do odczytu. Dwa zgodne raporty potwierdzają odbiór, nie czas odczytu Modbus. Limity świeżości: moc 30 s, napięcie 240 s.</p></div>';
  }
  telemetryDiagnosticStage(){
    return [this.snapshotFresh(),this.payload?.data?.inputs?.telemetry_valid,this.payload?.data?.inputs?.soc_valid,this.payload?.data?.inputs?.bms_valid,this.telemetryExpanded,this.telemetryFaultExpanded,
      (Array.isArray(this.payload?.data?.inputs?.telemetry_issues)?this.payload.data.inputs.telemetry_issues:[]).filter(Boolean).map(issue=>issue.source+":"+issue.reason+":"+String(issue.ct_detail?.code)).join("|"),
      this.telemetryDetailRows().filter(row=>!this.telemetryRowValid(row)).map(row=>row.source+":"+String(row.reason)+":"+String(row.timestamp_source)).join("|")].join(":");
  }
  telemetryDiagnosticsHtml(){
    const heading='<section aria-label="Diagnostyka pomiarów"><h2 id="ems-diagnostics" tabindex="-1">Diagnostyka pomiarów</h2>';
    if(!this.snapshotFresh())return heading+'<p class="notice warning" data-severity="warning">'+this.noticeSeverityLabel("warning")+'Brak bieżącej diagnostyki. Ostatni stan silnika jest nieaktualny lub ma nieprawidłowy czas. Oczekiwanie na świeży odczyt z HA.</p></section>';
    const stream=this.reportStreamHtml(),rows=this.telemetryDetailRows(),failed=rows.filter(row=>!this.telemetryRowValid(row)),healthy=rows.length-failed.length;
    const reasonNames={missing:"Brak odczytu",restored:"Odczyt przywrócony po uruchomieniu",wrong_unit:"Błędna jednostka",invalid:"Nieprawidłowa wartość",future:"Czas odczytu w przyszłości",stale:"Oczekiwanie na nowy raport z encji",time_skew:"Odczyty pochodzą z różnych chwil",alias:"Powtórzone przypisanie encji"};
    const finite=value=>typeof value==="number"&&Number.isFinite(value);
    const seconds=value=>finite(value)&&value>=0?num(value,1)+" s":"—";
    const reported=value=>{const stamp=updateTimestamp(value);return stamp===null?"brak czasu odczytu":new Date(stamp).toLocaleString("pl-PL",{timeZone:"Europe/Warsaw",year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",second:"2-digit"});};
    const visible=this.telemetryExpanded?rows:rows.filter(row=>!this.telemetryRowValid(row)||row.older_reading_accepted===true);
    const table=visible.length?'<div class="table" id="telemetry-diagnostics-table"><table><thead><tr><th>Źródło / encja</th><th>Odczyt źródła</th><th>Znacznik raportu</th><th>Wiek przy sprawdzeniu</th><th>Dopuszczalny wiek</th><th>Wynik kontroli</th></tr></thead><tbody>'+visible.map(row=>{
      const unit=typeof row.unit==="string"?row.unit:"",entity=typeof row.entity_id==="string"&&row.entity_id?row.entity_id:"brak przypisanej encji";
      const value=finite(row.value)?num(row.value,unit==="A"||unit==="V"?2:1):"—",platform=typeof row.platform==="string"&&row.platform?row.platform:null;
      const native=this.nativeReportProof(row),unproved=row.timestamp_source==="esphome_live"&&!native;
      const unknownStamp=row.timestamp_source!==undefined&&!["home_assistant","esphome_live"].includes(row.timestamp_source);
      const primaryAt=unproved||unknownStamp?row.ha_last_reported:row.last_reported,primaryAge=unproved||unknownStamp?row.ha_age_seconds:row.age_seconds;
      let reason=this.telemetryRowValid(row)?(row.older_reading_accepted===true?"Starszy odczyt uwzględniony":"Prawidłowy"):Object.hasOwn(reasonNames,row.reason)?reasonNames[row.reason]:"Wymaga sprawdzenia";
      if(row.grid_sum_confirmed===true)reason="Suma potwierdzona. Odczyt fazy nieaktualny.";
      if(unproved)reason+=" — oczekiwanie na dwa zgodne raporty ESPHome";
      if(unknownStamp)reason+=" — źródło znacznika czasu niepotwierdzone";
      if(row.reason==="wrong_unit"&&typeof row.expected_unit==="string")reason+=" — oczekiwano "+row.expected_unit;
      if(row.reason==="time_skew"&&finite(row.observed_time_skew_seconds)&&finite(row.max_time_skew_seconds))reason+=" — różnica "+seconds(row.observed_time_skew_seconds)+", limit "+seconds(row.max_time_skew_seconds);
      const olderHA=native&&finite(row.ha_age_seconds)&&row.ha_age_seconds>=0&&row.ha_age_seconds>primaryAge;
      const atHtml='<span class="legend">'+(native?'Raport odebrany przez EMS':'Znacznik HA')+'</span><br>'+esc(reported(primaryAt))+(olderHA?'<br><span class="legend">Znacznik HA: '+esc(reported(row.ha_last_reported))+'</span>':'');
      const ageHtml=esc(seconds(primaryAge))+(olderHA?'<br><span class="legend">Wiek znacznika HA: '+esc(seconds(row.ha_age_seconds))+'</span>':'');
      const cell=(key,value,label)=>this.historyValue("diagnostic_"+row.source+"_"+key,value,label);
      return '<tr><td>'+esc(this.sourceFieldLabel(row.source))+'<br>'+cell("entity_id",'<code>'+esc(entity)+'</code>',"Encja źródłowa")+(platform?'<br><span class="legend">Integracja: '+esc(platform)+'</span>':'')+'</td><td>'+cell("value",esc(value)+(unit?' '+esc(unit):''),"Odczyt źródła")+'</td><td>'+cell("last_reported",atHtml,"Czas odczytu")+'</td><td>'+cell("age_seconds",ageHtml,"Wiek odczytu")+'</td><td>'+cell("max_age_seconds",esc(row.max_age_seconds===null?'bez stałego limitu':seconds(row.max_age_seconds)),"Dopuszczalny wiek odczytu")+'</td><td>'+cell("reason",esc(reason),"Wynik kontroli")+'</td></tr>';
    }).join("")+'</tbody></table></div>':'';
    const hints=(Array.isArray(this.payload?.data?.inputs?.telemetry_hints)?this.payload.data.inputs.telemetry_hints:[]).slice(0,8).filter(hint=>hint&&["esphome","generic"].includes(hint.provider)&&["stale","time_skew"].includes(hint.reason)&&Array.isArray(hint.sources)).map(hint=>{
      const relevant=hint.reason==="time_skew"?failed.some(row=>row.reason==="time_skew"):true;
      const matches=relevant?rows.filter(row=>hint.sources.includes(row.source)&&(hint.reason!=="stale"||row.valid!==true&&row.reason==="stale")&&(hint.provider!=="esphome"||row.platform==="esphome")):[];
      if(!matches.length)return "";
      const names=[...new Set(matches.map(row=>this.sourceFieldLabel(row.source)))].join(", ");
      const advice=hint.provider==="esphome"&&this.payload?.data?.inputs?.report_stream?'Sprawdź stan sekcji Raporty ESPHome i przypisanie encji. EMS może odebrać kolejne raporty przez dodatkowe połączenie tylko do odczytu; zmiana firmware nie jest wymagana. Sam stan pochodzący z pamięci urządzenia nie potwierdza nowego raportu.':'Sprawdź dostępność encji i częstotliwość raportowania w integracji źródłowej. Odświeżenie panelu nie odświeża fizycznego pomiaru.';
      return '<p class="notice" data-severity="info">'+this.noticeSeverityLabel("info")+esc(names)+': '+esc(advice)+'</p>';
    });
    const proven=this.payload?.data?.inputs?.telemetry_valid===true;
    const summary=[
      [proven&&!failed.length?"source":"warning","Wynik kontroli",
        failed.length?"Pomiary wymagają sprawdzenia":proven?(rows.some(row=>row.older_reading_accepted===true)?"Uwzględniono starsze odczyty":"Wszystkie źródła prawidłowe"):"Brak potwierdzenia kompletu pomiarów"],
      ["source","Prawidłowe źródła",num(healthy,0)],
      [failed.length?"warning":"forecast","Źródła do sprawdzenia",num(failed.length,0)],
      ["read","Czas ostatniej kontroli",esc(reported(this.payload?.data?.updated_at))]
    ];
    const fault=this.payload?.data?.inputs?.last_telemetry_fault;
    const faultKind={startup:"przy uruchomieniu",runtime:"w trakcie pracy"}[fault?.kind];
    const faultGroups=new Map(),ctIssues=[];
    for(const issue of Array.isArray(fault?.issues)?fault.issues.slice(0,12):[]){
      if(!issue||typeof issue.source!=="string")continue;
      if(issue.source==="ct_balance"){ctIssues.push(this.ctBalanceIssueText(issue));continue;}
      const reason=Object.hasOwn(reasonNames,issue.reason)?reasonNames[issue.reason]:"Wymaga sprawdzenia";
      if(!faultGroups.has(reason))faultGroups.set(reason,[]);
      faultGroups.get(reason).push(this.sourceFieldLabel(issue.source));
    }
    const faultDetail=ctIssues.concat([...faultGroups].map(([reason,sources])=>sources.length===1?sources[0]+": "+reason:
      reason+": "+[...new Set(sources)].join(", "))).join(" · ");
    const inputs=this.payload?.data?.inputs;
    const current=Array.isArray(inputs?.telemetry_issues)&&inputs.telemetry_issues.length>0;
    const validNow=proven&&inputs?.soc_valid===true&&inputs?.bms_valid===true;
    const importance=fault?.blocks_control===true?"Krytyczny dla sterowania":
      fault?.blocks_control===false?"Ostrzeżenie diagnostyczne":"Wpływ w chwili wykrycia nieznany";
    const impact=current&&fault?.blocks_control!==undefined&&!validNow
      ?this.payload?.mode==="active"?"EMS nie zezwala na zwykłe doładowanie z sieci. Może wysłać polecenie ochronne.":"Problem uniemożliwia dopuszczenie ładowania z sieci przez EMS."
      :current&&validNow?"Ten wpis nie blokuje regulacji ładowania."
      :!current&&validNow?"Ten wpis nie blokuje obecnie sterowania."
      :!current?"Bieżąca gotowość sterowania wymaga potwierdzenia.":"Brak danych o wpływie na sterowanie.";
    const stamp=updateTimestamp(fault?.at);
    // A cold-start gap remains visible until every source, SoC and BMS
    // have recovered. Keep genuine runtime incidents available for diagnosis.
    const recovered=!current&&validNow&&healthy>0&&failed.length===0;
    const recoveredStartup=fault?.kind==="startup"&&recovered;
    const historical=recovered&&!recoveredStartup;
    if(this.telemetryFaultAt!==fault?.at||!historical){this.telemetryFaultExpanded=false;this.telemetryFaultAt=fault?.at;}
    // Historical recovery uses the same notice styling but not a live warning.
    const faultLevel=historical?"info":"warning";
    const faultBody=faultDetail&&!recoveredStartup?'<div class="notice ems-message" data-severity="'+faultLevel+'">'+this.noticeSeverityLabel(faultLevel)+'<b>Ostatnio wykryty problem pomiarów</b><p>'+esc(faultDetail)+'.</p>'+
      this.infoListHtml("Czas i wpływ problemu",[
        ["read","Wykryto",stamp===null?"Brak zapisanego czasu":'<time datetime="'+esc(fault.at)+'">'+esc(reported(fault.at))+'</time>'+(faultKind?' · '+faultKind:'')],
        ["warning","Ważność",importance],
        [current?"warning":"source","Wpływ na silnik",(current?"Problem aktywny":"Wcześniejsza kontrola")+" · "+impact]
      ])+'</div>':'';
    const lastFault=historical&&faultBody?'<button id="telemetry-fault-toggle" class="secondary" aria-expanded="'+this.telemetryFaultExpanded+'" aria-controls="telemetry-fault-history">Historia ostatniego problemu pomiarów'+(this.telemetryFaultExpanded?' · zwiń':' · rozwiń')+'</button>'+
      (this.telemetryFaultExpanded?'<div id="telemetry-fault-history">'+faultBody+'</div>':''):faultBody;
    const button=healthy?'<button id="telemetry-diagnostics-toggle" class="secondary" aria-expanded="'+(this.telemetryExpanded?'true':'false')+'" aria-controls="telemetry-diagnostics-table">'+(this.telemetryExpanded?'Ukryj prawidłowe pomiary':failed.length?'Pokaż także prawidłowe pomiary ('+healthy+')':'Pokaż pomiary ('+healthy+')')+'</button>':'';
    return heading+lastFault+stream+this.infoListHtml("Wynik kontroli pomiarów",summary)+button+table+(!rows.length?'<p>Brak szczegółów pomiarów w bieżącym odczycie silnika.</p>':'')+(failed.length||!proven?[...new Set(hints)].join(""):'')+'</section>';
  }
  bindTelemetryDiagnostics(){
    this.shadowRoot.getElementById("telemetry-diagnostics-toggle")?.addEventListener("click",()=>{this.telemetryExpanded=!this.telemetryExpanded;this.render();});
    this.shadowRoot.getElementById("telemetry-fault-toggle")?.addEventListener("click",()=>{this.telemetryFaultExpanded=!this.telemetryFaultExpanded;this.render();});
  }
  commandReadback(trace){
    const read=trace?.readback,now=Date.now(),since=updateTimestamp(trace?.since);
    const labels={unknown:"Brak ustalonej zgodności",pending:"Oczekiwanie na nowszy odczyt HA",matched:"Odczyt HA zgodny z żądaniem",mismatch:"Odczyt HA różny od żądania"};
    const observed=updateTimestamp(read?.observed_at),reported=updateTimestamp(read?.reported_at);
    if(!this.snapshotFresh()||trace?.retention!=="since_boot"||since===null||observed===null||observed<since||observed>now||
      read.source!=="home_assistant_state"||read.physical_confirmation!==false||!Object.hasOwn(labels,read.status))return null;
    // A matched value requires an actual HA report. It is still an HA readback.
    if(read.status==="matched"&&(typeof read.value_a!=="number"||!Number.isFinite(read.value_a)||read.value_a<0||
      read.value_a>1000||read.value_a!==read.intent_a||reported===null||reported>now))return null;
    return {read,label:labels[read.status],observed};
  }
  flowBatteryCurrent(){
    // The direct Deye current has its own report clock; a fresh coordinator
    // snapshot is not proof that this separate entity is fresh.
    const reading=this.deyeBatteryReadings().current;
    const state=reading.entity&&this._hass?.states?.[reading.entity];
    const stamp=updateTimestamp(state?.last_reported??state?.last_updated);
    return this.snapshotFresh()&&stamp!==null&&stamp<=Date.now()&&Date.now()-stamp<=30000?reading:{...reading,value:null};
  }
  energyFlowHtml({floor,voltageHtml,chargePaused}){
    const p=this.payload||{},d=p.data||{},o=p.options||{};
    const {ct,known,topology,fresh,savedMode,mismatch}=this.topologyModes();
    const matching=known&&fresh&&!mismatch&&!d.inputs?.topology_error&&d.inputs?.topology===topology;
    const kw=key=>matching?this.topologyKw(key):null;
    const battery=this.kw("battery_power"),soc=this.measurement("soc");
    const pv=fresh?d.pv_observation:null,actual=numeric(pv?.actual_kw);
    const pvNow=actual!==null&&actual>=0?actual:null,stamp=updateTimestamp(pv?.last_at),last=numeric(pv?.last_kw);
    const historical=pvNow===null&&last!==null&&last>=0&&stamp!==null&&stamp<=Date.now();
    const utility=kw("grid_power"),port=kw("grid_port_power"),load=kw("raw_load_power"),outside=ct?kw("outside_load_w"):null;
    const current=this.flowBatteryCurrent(),voltage=this.measurement("voltage");
    // All arrow directions are independent, signed meter readings. A line
    // can remain visible as part of the installed topology without an arrow.
    // In particular CT is never equated to the inverter's GRID port.
    const direction=(value,positive,negative)=>value===null?"unknown":value===0?"idle":value>0?positive:negative;
    const arrow=(name,coords,dir)=>{
      const wire='<path data-gaszu-edge="'+name+'" data-direction="'+dir+'" d="M'+coords.replaceAll(" "," L")+'"></path>';
      if(dir!=="forward"&&dir!=="reverse")return wire;
      // Put the directional marker in the middle of the longest visible
      // connector segment rather than under a node edge. This keeps both
      // directions readable on narrow screens with compact CT junctions.
      const points=coords.split(" ").map(pair=>pair.split(",").map(Number));
      const segments=points.slice(1).map((end,i)=>({start:points[i],end,length:Math.hypot(end[0]-points[i][0],end[1]-points[i][1])}));
      const segment=segments.sort((a,b)=>b.length-a.length)[0];
      const position=fraction=>segment.start.map((value,i)=>value+(segment.end[i]-value)*fraction).join(",");
      return wire+'<path class="gaszu-flow-head" aria-hidden="true" d="M'+position(dir==="forward"?.35:.65)+' L'+position(.5)+'" marker-end="url(#gaszu-arrow)"></path>';
    };
    const g=direction(utility,"forward","reverse"),q=direction(port,"forward","reverse"),b=direction(battery,"reverse","forward");
    const l=direction(load,"forward","unknown"),x=direction(outside,"forward","unknown");
    const v=pvNow===null?(historical?"historical":"unknown"):direction(pvNow,"forward","unknown");
    const showDiagram=matching;
    const edge=(name,coords,dir)=>arrow(name,coords,showDiagram?dir:"unknown");
    const svg=(layout,paths)=>'<svg class="gaszu-wires gaszu-wires-'+layout+'" viewBox="0 0 1000 1000" preserveAspectRatio="none" aria-hidden="true"><defs>'+
      // Unique marker IDs per responsive layout avoid cross-SVG references.
      '<marker id="gaszu-arrow-'+layout+'" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="4" markerHeight="4" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10Z"/></marker>'+
      '<marker id="gaszu-arrow-start-'+layout+'" viewBox="0 0 10 10" refX="1" refY="5" markerWidth="4" markerHeight="4" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10Z"/></marker></defs>'+
      paths.join("").replaceAll("#gaszu-arrow)","#gaszu-arrow-"+layout+")").replaceAll("#gaszu-arrow-start)","#gaszu-arrow-start-"+layout+")")+'</svg>';
    const desktop=ct?[
      edge("pv","260,166 330,166 330,450 360,450",v),edge("ct","260,500 310,500",g),
      edge("grid","310,500 360,500",q),edge("outside","310,500 310,833 260,833",x),
      edge("load","640,450 690,450 690,166 740,166",l),edge("battery","640,550 690,550 690,833 740,833",b)
    ]:[
      edge("pv","260,250 320,250 320,450 360,450",v),edge("grid","260,750 320,750 320,550 360,550",q),
      edge("load","640,450 680,450 680,250 740,250",l),edge("battery","640,550 680,550 680,750 740,750",b)
    ];
    const mobile=ct?[
      edge("ct","460,125 500,125",g),edge("outside","500,125 540,125",x),
      edge("grid-branch","500,125 500,250 750,250 750,280",q),edge("pv","250,470 250,500 400,500 400,525",v),
      edge("grid","750,470 750,500 600,500 600,525",q),
      edge("load","400,725 400,750 250,750 250,780",l),edge("battery","600,725 600,750 750,750 750,780",b)
    ]:[
      edge("pv","250,300 250,333 400,333 400,365",v),edge("grid","750,300 750,333 600,333 600,365",q),
      edge("load","400,635 400,666 250,666 250,700",l),edge("battery","600,635 600,666 750,666 750,700",b)
    ];
    const iconPaths={solar:"M5 5h14l3 13H2L5 5Zm-2 7h18M10 5 9 18M14 5l1 13M12 18v4m-5 0h10",grid:"M12 2 3 22h18L12 2Zm-5 8h10M5 15h14M1 6h22M1 6v4M23 6v4",home:"M2 11 12 2l10 9M5 9v13h14V9M10 22v-8h4v8",battery:"M2 7h18v10H2zM20 10h2v4h-2M5 12h4m5 0h4m-2-2v4",inverter:"M3 3h18v18H3zM6 12l3-4 3 8 3-8 3 4"};
    const icon=key=>panelLineIcon(iconPaths[key]);
    const node=(key,title,kind,value,detail,extra="",tone="read")=>'<div class="gaszu-node gaszu-node-'+key+'" data-flow-node="'+key+'" data-flow-tone="'+tone+'"><h3>'+icon(kind)+esc(title)+'</h3><div class="gaszu-value">'+value+'</div><div class="gaszu-node-detail">'+detail+'</div>'+(extra?'<small>'+extra+'</small>':"")+'</div>';
    const watts=value=>esc(num(Math.abs(value)*1000,1))+' <small>W</small>';
    const power=(key,value,label)=>value===null?'<span class="gaszu-missing">Brak odczytu</span>':this.historyValue("measurement_"+key,watts(value),label);
    const phaseText=keys=>keys.filter(x=>x.power!==null).map(x=>esc(x.name)+" "+esc(num(x.power*1000,0))+" W").join(" · ");
    const pvValue=pvNow===null&&!historical?'<span class="gaszu-missing">Brak danych</span>':this.entityHistoryValue(p.sources?.pv_power,watts(historical?last:pvNow),historical?"Ostatni pomiar PV":"Aktualna moc PV");
    const pvLabel=historical?"Ostatni pomiar "+new Date(stamp).toLocaleString("pl-PL",{timeZone:"Europe/Warsaw",day:"2-digit",month:"2-digit",hour:"2-digit",minute:"2-digit"}):pvNow===null?"Brak świeżego pomiaru":pvNow===0?"Brak produkcji":"Aktualna produkcja";
    const gridLabel=value=>value===null?"Kierunek niepotwierdzony":value===0?"Brak przepływu":value>0?"Pobór z sieci":"Oddawanie do sieci";
    const portLabel=value=>value===null?"Port GRID niepotwierdzony":value===0?"Brak przepływu":value>0?"Pobór przez falownik":"Oddawanie z falownika";
    const batteryLabel=battery===null?"Brak odczytu":battery===0?"Brak przepływu":battery<0?"Ładuje się":"Rozładowuje się";
    const batteryValue=soc===null?'<span class="gaszu-missing">Brak SoC</span>':this.historyValue("measurement_soc",num(soc,1)+"%","Stan akumulatora");
    const amps=current.value===null?"Brak świeżego prądu":this.entityHistoryValue(current.entity,num(Math.abs(current.value),2)+" A","Prąd baterii Deye");
    const volts=voltage===null?"Brak świeżego napięcia":this.entityHistoryValue(p.sources?.voltage,num(voltage,2)+" V","Napięcie baterii");
    const capacity=numeric(o.capacity_kwh);
    const model=o.hardware_profile?.label??o.hardware_profile?.model_id;
    const shownModel=typeof model==="string"&&model.trim()?esc(model):"Model niepotwierdzony";
    const heading='<section id="ems-overview" tabindex="-1" aria-label="Podsumowanie"><div class="ems-section-heading"><h2>Przepływ energii</h2><span class="gaszu-topology">'+esc(savedMode??"Układ niepotwierdzony")+'</span></div>';
    const notice=!matching?'<p class="notice warning" data-severity="warning">'+this.noticeSeverityLabel("warning")+'Brak świeżych pomiarów zgodnych z układem. Kierunki przepływu niepotwierdzone.</p>':ct&&outside===null?'<p class="notice warning" data-severity="warning">'+this.noticeSeverityLabel("warning")+'Brak potwierdzonego bilansu CT–GRID. Nie można ustalić mocy odbiorów poza LOAD.</p>':"";
    const diagram='<div class="gaszu-flow-grid" data-gaszu-topology="'+(ct?"ct":"load")+'">'+svg("desktop",desktop)+svg("mobile",mobile)+
      node("pv","Fotowoltaika","solar",pvValue,esc(pvLabel),historical?"Przepływ niepotwierdzony":"",historical?"historical":pvNow===null?"missing":"read")+
      node("utility",ct?"Sieć / CT":"Sieć / GRID","grid",power(ct?"grid_power":"grid_port_power",ct?utility:port,"Moc sieci"),esc(ct?gridLabel(utility):portLabel(port)),phaseText(this.meteringPhases(!ct)),(ct?utility:port)===null?"missing":"read")+
      (ct?node("outside","Odbiory poza LOAD","home",power("outside_load_w",outside,"Moc odbiorów poza LOAD"),outside===null?"Bilans CT–GRID niepotwierdzony":"Bilans CT–GRID",outside===null?"Nie wyliczamy z niezgodnych pomiarów":"Moc z bilansu",outside===null?"missing":"read")+node("port","Port GRID","grid",power("grid_port_power",port,"Moc portu GRID"),esc(portLabel(port)),phaseText(this.meteringPhases(true)),port===null?"missing":"read"):"")+
      '<div class="gaszu-node gaszu-node-inverter" data-flow-node="inverter"><h3>'+icon("inverter")+'Falownik Deye</h3><div class="gaszu-model">'+shownModel+'</div>'+
      (ct?'<div class="gaszu-desktop-port"><b>Port GRID: '+power("grid_port_power",port,"Moc portu GRID")+'</b><small>'+esc(portLabel(port))+'</small></div>':"<small>GRID · LOAD · bateria</small>")+'</div>'+
      node("load","Dom / LOAD","home",power("raw_load_power",load,"Moc wyjścia LOAD"),load===null?"Brak odczytu":ct?"Wyjście LOAD z bilansu":"Odbiory za wyjściem LOAD",ct?"Dom łącznie: "+power("load_power",kw("load_power"),"Moc domu"):"",load===null?"missing":"read")+
      node("battery","Magazyn energii","battery",batteryValue,esc(batteryLabel)+" · "+power("battery_power",battery,"Moc baterii"),amps+" · "+volts+(capacity!==null?" · "+num(capacity,1)+" kWh":""),soc===null?"missing":"read")+
      '</div><p class="gaszu-flow-legend"><span>Linia ze strzałką: potwierdzony kierunek mocy.</span><span>Przerywana: brak świeżego lub zgodnego odczytu.</span></p>';
    return heading+notice+diagram+'</section>';
  }
  engineOverviewHtml({request,batteryChargeAmps,chargeCurrentHtml,floor,chargePaused}){
    const d=this.payload?.data??{},control=d.control??{},fresh=this.snapshotFresh(),calendar=this.payload?.options?.tariff_calendar;
    const tariffName=this.savedTariffName();
    const amps=value=>numeric(value)===null?"Brak odczytu":num(value,2)+" A";
    const timestamp=value=>updateTimestamp(value)===null?"Brak terminu":time(value);
    const percent=value=>numeric(value)===null?"Brak odczytu":num(value,1)+"%";
    const row=(tone,label,value,key)=>[tone,label,this.historyValue(key,esc(value),label)];
    const charge=chargePaused?"Wstrzymane":fresh&&typeof control.grid_charge_enabled==="boolean"?(control.grid_charge_enabled?"Włączone":"Wyłączone"):"Brak potwierdzenia";
    const current=this.flowBatteryCurrent();
    const custom=this.g11Configured(),g11Row=this.payload?.options?.g11_schedule_status?.program?.rows?.find(r=>r.slot===this.payload?.options?.g11_schedule_status?.program?.active_slot);
    const groups=[
      ["Plan i taryfa",[
        row("forecast","Taryfa",fresh?tariffName:"Brak bieżącego odczytu taryfy","saved_tariff"),
        row("source","Aktualna strefa",fresh&&calendar?this.tariffImportZone(calendar,Date.now()):"Strefa niepotwierdzona","engine_tariff_zone"),
        row("read",custom?"Następna zmiana slotu":"Następna zmiana strefy",fresh?custom?timestamp(control.target_deadline):timestamp(calendar?.next_change):"Brak terminu","engine_tariff_next_change"),
        row("forecast",custom?(g11Row?.grid_charge_allowed?"Cel ładowania slotu":"Dolny próg slotu"):"Następny cel baterii",percent(fresh?control.target_soc:null),"selected_soc"),
        ...(custom?[]:[row("forecast","Termin celu",fresh?timestamp(control.target_deadline):"Brak terminu","selected_soc_deadline")]),
        row("source","Rezerwa EMS",percent(floor),"min_soc_percent"),
        row("read","Doładowanie z sieci",charge,"grid_charge_enabled")
      ]],
      ["Regulacja prądu",[
        ["read","Zmierzony prąd ładowania",current.value===null?"Brak świeżego odczytu":this.entityHistoryValue(current.entity,num(Math.max(0,-current.value),2)+" A","Prąd ładowania baterii Deye")],
        row("forecast","Żądany prąd ładowania",amps(request),"charge_request"),
        row("source","Dostępny prąd ładowania",amps(fresh?control.cap_a:null),"charge_cap"),
        row("source","Limit BMS",amps(fresh&&d.inputs?.bms_valid===true?d.inputs.bms_cap_a:null),"battery_bms_cap")
      ]]
    ];
    const pv=fresh?d.pv_observation:null,power=value=>numeric(value)===null?"Brak danych":this.meteringPowerHtml(numeric(value));
    const summary=fresh?d.solcast?.forecast_summary:null;
    const today=new Intl.DateTimeFormat("en-CA",{timeZone:"Europe/Warsaw",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date(Date.now()));
    const daily=summary?.date===today&&summary?.today?.complete===true?summary.today:null;
    const forecast=(key,value,label)=>this.historyValue(key,value,label);
    const dailyValue=value=>numeric(value)===null?"Brak pełnej prognozy":num(value,1)+" kWh";
    const forecastRows=[
      ["forecast","P10 · bieżące 30 min",forecast("forecast_pv_current_p10",power(pv?.expected_p10_kw),"Bieżąca prognoza PV P10")],
      ["forecast","P50 · bieżące 30 min",forecast("forecast_pv_current",power(pv?.expected_kw),"Bieżąca prognoza PV P50")],
      ["forecast","P10 · dziś",forecast("solcast_today_p10_kwh",dailyValue(daily?.p10_kwh),"Prognoza P10 dziś")],
      ["forecast","P50 · dziś",forecast("solcast_today_p50_kwh",dailyValue(daily?.p50_kwh),"Prognoza P50 dziś")],
      ["read","Aktualizacja źródła",updateTimestamp(summary?.source_updated_at)===null?"Brak terminu":esc(time(summary.source_updated_at))]
    ];
    groups.push(["Prognoza PV",forecastRows]);
    return '<div class="ems-engine-overview gaszu-summary-details">'+groups.map(([heading,values])=>
      '<section><h2>'+heading+'</h2>'+this.infoListHtml(heading,values)+'</section>').join("")+'</div>';
  }
  engineDiagnosticsHtml({readSetting,selectedSource,balancing,restoring}){
    const data=this.payload?.data||{},inputs=data.inputs||{},plan=data.plan||{};
    const fresh=this.snapshotFresh(),readback=this.commandReadback(data.command_diagnostics);
    const {savedMode,actualMode,mismatch}=this.topologyModes();
    const amps=value=>numeric(value)===null?"—":num(value,2)+" A";
    const timestamp=value=>updateTimestamp(value)===null?"—":time(value);
    const row=(tone,label,value,key)=>[tone,label,this.historyValue(key,esc(value),label)];
    const boolean=(value,yes,no)=>value===true?yes:value===false?no:"—";
    const mode=fresh?(this.postSavePending()?"Sprawdzanie warunków startu":this.modePresentation().mode):"Brak świeżego odczytu";
    const planState=!fresh?"Brak świeżego odczytu":plan.status==="fallback"||plan.source==="own_conservative_fallback"?"Plan zachowawczy":plan.status==="unreachable"?"Plan wyliczony · ryzyko niedoboru":data.waiting_for_plan_inputs===true?"Oczekiwanie na dane":data.planning===true?"Przeliczanie":plan.quality==="valid"?"Gotowy":"Oczekiwanie na plan";
    const reportTime=readback?timestamp(readback.read.observed_at):"—";
    const groups=[
      ["Silnik i zabezpieczenia",[
        row("source","Tryb EMS",mode,"engine_mode"),
        row("read","Ostatni odczyt silnika",timestamp(data.updated_at),"engine_snapshot_at"),
        row(inputs.telemetry_valid===true?"source":"warning","Kontrola pomiarów",fresh?boolean(inputs.telemetry_valid,"Pomiary poprawne","Wymagają uwagi"):"—","engine_telemetry_valid"),
        row(inputs.bms_valid===true?"source":"warning","Stan BMS",fresh?boolean(inputs.bms_valid,"Odczyt poprawny","Brak poprawnego odczytu"):"—","engine_bms_valid"),
        row("forecast","TOP BALANCE",this.payload?.data?.top_balance_request?"Oczekiwanie na start":fresh?(balancing?"W toku":restoring?"Przywracanie nastaw":"Nieaktywny"):"—","engine_top_balance"),
        row("forecast","Zapisany układ EMS",savedMode??"Nieznany","configured_topology"),
        row(mismatch||!actualMode?"warning":"source","Tryb falownika",actualMode??"Brak odczytu","inverter_work_mode")
      ]],
      ["Plan EMS",[
        row("source","Stan planu",planState,"engine_plan_state"),
        row("read","Obliczony o",fresh?timestamp(plan.generated_at):"—","engine_plan_generated_at"),
        row("forecast","Źródło celu SoC",fresh?selectedSource:"—","engine_target_source"),
        ...(fresh&&updateTimestamp(plan.forecast_coverage?.forecast_until)!==null?[
          row("forecast","Prognoza dostępna do",timestamp(plan.forecast_coverage.forecast_until),"engine_forecast_until")
        ]:[]),
        ...(fresh&&updateTimestamp(plan.forecast_coverage?.partial_protected_window?.start)!==null?[
          row("forecast","Niepełne przyszłe okno (bez celu)",timestamp(plan.forecast_coverage.partial_protected_window.start),"engine_forecast_partial_window")
        ]:[])
      ]],
      ["Polecenie i odczyt nastawy",[
        row("forecast","Nastawa żądana w śladzie poleceń",amps(readback?.read.intent_a),"command_intent_value"),
        row("read","Nastawa odczytana w HA",amps(readback?.read.value_a??readSetting),"command_read_value"),
        row(readback?.read.status==="mismatch"?"warning":"source","Zgodność nastawy",readback?.label??"Brak potwierdzonego odczytu","engine_command_read_status"),
        row("read","Czas sprawdzenia nastawy",reportTime,"command_read_at"),
        row("source","Najwcześniejsza zmiana prądu",fresh?(this.nextCurrentChangeText()||"—"):"—","engine_next_current_change")
      ]]
    ];
    return '<div class="ems-engine-diagnostics">'+groups.map(([heading,values])=>
      '<section><h2>'+heading+'</h2>'+this.infoListHtml(heading,values)+'</section>').join("")+'</div>';
  }
  chargeStopSeverity(row){
    // Historical stops are not live alarms. A completed target or a normal
    // policy transition is Info; protective stops and uncertain writes are
    // warnings. Use controlled reason codes rather than parsing Polish text.
    if(["uncertain","not_sent"].includes(row.outcome))return "warning";
    const code=typeof row.reason_code==="string"?row.reason_code:"";
    if(["maximum_soc_reached","target_reached","top_balance_completed"].includes(code))return "success";
    const normal=new Set(["target_hysteresis","target_taper",
      "pv_covers_charge_need","tariff_window_closed","summer_charge_not_needed","tariff_program_transition",
      "top_balance_prepare","top_balance_voltage","top_balance_slot_transition","top_balance_completed",
      "top_balance_manual_stop","mode_stop","grid_charge_disabled"]);
    return !code||normal.has(code)?"info":"warning";
  }
  chargeStopsHtml(){
    const section='<section aria-label="Zatrzymania doładowania"><h2>Zatrzymania doładowania</h2>';
    const events=this.payload?.data?.charge_stop_events;
    if(!Array.isArray(events))return section+'<p>Oczekiwanie na historię z silnika EMS.</p></section>';
    if(!events.length)return section+'<p>Brak zarejestrowanych zatrzymań.</p></section>';
    const clock=value=>{
      const at=updateTimestamp(value);
      return at===null?"—":new Date(at).toLocaleString("pl-PL",{timeZone:"Europe/Warsaw",year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",second:"2-digit"});
    };
    const quantity=(value,unit,precision)=>typeof value==="number"&&Number.isFinite(value)?num(value,precision)+" "+unit:"—";
    const outcomes={accepted:"HA przyjął polecenie",uncertain:"Brak potwierdzenia przyjęcia",not_sent:"Polecenie nie zostało wysłane",observed:"Odczyt zmiany w HA"};
    const issues={missing:"brak odczytu",stale:"odczyt starszy od limitu",time_skew:"odczyty z różnych chwil",restored:"odczyt przywrócony po uruchomieniu",invalid:"nieprawidłowy odczyt",wrong_unit:"nieprawidłowa jednostka",future:"czas odczytu w przyszłości",alias:"wspólne przypisanie encji"};
    // A recorded stop is not the current engine state, even after a restart.
    // The latest record stays visible; historical faults are not live alarms.
    const cards=events.filter(row=>row&&updateTimestamp(row.at)!==null).slice(-1).map(row=>{
      const event=(value,label)=>this.historyValue("charge_stop_event",esc(value),label);
      const setting=(value,label)=>this.entityHistoryValue(row.setpoint_entity,esc(value),label);
      const slot=Number.isInteger(row.slot)&&row.slot>=1&&row.slot<=6?
        "Slot "+row.slot+(row.slot_confirmed===false?" wg EMS":"")+
        (row.slot_confirmed!==false&&/^\d{2}:\d{2}:00$/.test(row.slot_clock??"")?" · od "+row.slot_clock.slice(0,5):""):"—";
      const requested=row.requested_a===null&&row.grid_charge_off?"Wyłączenie Grid Charge":quantity(row.requested_a,"A",2);
      const reportList=Array.isArray(row.reports)?row.reports.slice(0,32).filter(report=>report&&typeof report.source==="string"):[];
      const reports=reportList.map(report=>{
        const label=report.entity_id|| (report.source==="charge_power"?"Zgodność czasowa pomiarów mocy":"Kontrola pomiaru");
        const value=quantity(report.value,report.unit??"",["A","V"].includes(report.unit)?2:1).trimEnd();
        const date=clock(report.last_reported),haDate=clock(report.ha_last_reported);
        const time=esc(date)+(report.timestamp_source==="esphome_live"&&haDate!==date?' <small>HA '+esc(haDate)+'</small>':"");
        const reported=updateTimestamp(report.last_reported),at=updateTimestamp(row.at);
        // Prefer recorded age (decision snapshot); legacy events reconstruct it from their own timestamps.
        const age=Number.isFinite(report.age_seconds)?report.age_seconds:reported!==null&&at!==null?(at-reported)/1000:null;
        const ageLabel=age===null||age<0?"—":age<60?num(age,1)+" s":num(age/60,1)+" min";
        const status=Object.hasOwn(issues,report.reason)?issues[report.reason]:report.reason?"Wymaga sprawdzenia":
          report.valid===true||report.reason===null?"Prawidłowy":report.valid===false?"Nieprawidłowy":"Brak informacji";
        return '<tr><td>'+this.entityHistoryValue(report.entity_id,esc(label),label)+'</td><td>'+
          this.entityHistoryValue(report.entity_id,esc(value),label)+'</td><td>'+
          this.entityHistoryValue(report.entity_id,time,"Czas raportu "+label)+'</td><td>'+esc(ageLabel)+'</td><td>'+
          esc(status)+'</td></tr>';
      }).join("");
      const outcome=Object.hasOwn(outcomes,row.outcome)?outcomes[row.outcome]:"Brak informacji o wyniku";
      const reason=typeof row.reason==="string"?row.reason:"Brak szczegółowej przyczyny";
      const read=typeof row.read_a==="number"?quantity(row.read_a,"A",2)+" · "+clock(row.read_at):
        row.action==="setpoint"&&row.outcome!=="not_sent"?"Brak późniejszego odczytu":"—";
      const gridOff=row.grid_charge_off&&row.action==="setpoint"?
        [["read","Grid Charge",event("HA przyjął wyłączenie","Grid Charge")]]:[];
      const mismatch=row.reason_code==="hardware_mode_mismatch";
      const current=this.snapshotFresh()?this.payload.data.current_mode_issues:null;
      const list=items=>'<ul>'+items.map(item=>'<li>'+esc(item)+'</li>').join("")+'</ul>';
      const past=mismatch?(Array.isArray(row.mode_issues)&&row.mode_issues.length?list(row.mode_issues):'<p>Brak szczegółów trybów w zapisie tego zdarzenia.</p>'):"";
      const modes=mismatch?
        '<h3>Tryby falownika teraz</h3><p>'+(!Array.isArray(current)?'Brak aktualnych danych.':current.length?
          'Wymagają sprawdzenia.':'Zgodne z konfiguracją EMS.')+'</p>'+
        (Array.isArray(current)&&current.length?list(current):""):"";
      const level=this.chargeStopSeverity(row);
      return '<div class="command-attempt" data-stop-event="'+esc(row.at)+'"><h3>Ostatnie zatrzymanie · historia · '+esc(clock(row.at))+'</h3><p class="notice ems-message" data-severity="'+level+'">'+
        this.noticeSeverityLabel(level)+'W chwili zdarzenia: '+event(mismatch?"EMS nie potwierdził zgodności trybów falownika.":reason,"Przyczyna zatrzymania")+'</p>'+past+
        this.infoListHtml("Dane zatrzymania",[
          ["read","Czas zdarzenia",event(clock(row.at),"Czas zatrzymania")],
          ["source","Aktywny slot TOU",event(slot,"Aktywny slot TOU")],
          ["source","SoC przy decyzji",this.entityHistoryValue(row.soc_entity,esc(quantity(row.soc,"%",1)),"SoC przy decyzji")],
          ["forecast","Żądana nastawa",event(requested,"Żądana nastawa")],
          ["read","Odczyt HA przed zdarzeniem",setting(quantity(row.before_a,"A",2),"Odczyt HA przed zdarzeniem")],
          ["read","Późniejszy odczyt HA",setting(read,"Późniejszy odczyt HA")],
          ["forecast","Wynik",event(outcome,"Wynik polecenia")],...gridOff
        ])+(reports?'<div data-stop-reports="'+esc(row.at)+'"><h3>Czasy pomiarów przy zdarzeniu</h3><div class="table"><table><thead><tr><th>Źródło</th><th>Odczyt</th><th>Raport</th><th>Wiek pomiaru</th><th>Status pomiaru</th></tr></thead><tbody>'+
          reports+'</tbody></table></div></div>':"")+'</div>'+modes;
    }).join("");
    return section+(!this.snapshotFresh()?'<p>Ostatni zapisany odczyt historii.</p>':"")+
      '<div class="charge-stop-list">'+cards+'</div>'+this.historyValue("charge_stop_event","Historia zatrzymań","Historia zatrzymań doładowania")+'</section>';
  }
  commandDiagnosticsHtml(){
    const heading='<section aria-label="Zapisy do falownika"><h2>Zapisy do falownika</h2>';
    if(!this.snapshotFresh())return heading+'<p class="notice warning" data-severity="warning">'+this.noticeSeverityLabel("warning")+'Brak bieżącego śladu poleceń. Oczekiwanie na świeży odczyt silnika.</p>'+'</section>';
    const trace=this.payload?.data?.command_diagnostics;
    const object=value=>value&&typeof value==="object"&&!Array.isArray(value);
    if(!object(trace))return heading+'<p>Brak śladu poleceń w bieżącym odczycie.</p>'+'</section>';
    const now=Date.now(),since=updateTimestamp(trace.since);
    if(trace.retention!=="since_boot"||since===null||since>now)return heading+'<p class="notice warning" data-severity="warning">'+this.noticeSeverityLabel("warning")+'Brak poprawnej informacji o uruchomieniu śladu poleceń.</p>'+'</section>';
    const stamp=value=>{const at=updateTimestamp(value);return at!==null&&at>=since&&at<=now?at:null;};
    const clock=at=>new Date(at).toLocaleString("pl-PL",{timeZone:"Europe/Warsaw",year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",second:"2-digit"});
    const amp=value=>typeof value==="number"&&Number.isFinite(value)&&value>=0&&value<=1000?num(value,2)+" A":"—";
    const validAmp=value=>Number.isSafeInteger(value)&&value>=0&&value<=1000;
    const counter=value=>Number.isSafeInteger(value)&&value>=0?num(value,0):"—";
    const kinds={ordinary:"Zwykła",safety:"Ochronna"};
    const outcomes={accepted:"Przyjęte przez HA (usługa)",uncertain:"Wynik niepewny",not_sent:"Nie wysłano"};
    const extraReasons={ordinary_current:"Zwykła nastawa prądu",protective_current:"Ochronna nastawa prądu",matching_ha_state:"Pominięto zapis, ponieważ Home Assistant już pokazuje żądaną nastawę",accepted_settling:"Oczekiwanie na odczyt przyjętej nastawy",uncertain_backoff:"Przerwa po niepewnej próbie",safety_current_intent_guard:"Zachowanie niższego żądania ochronnego",ordinary_dispatch_wait:"Odstęp między zwykłymi nastawami",attempt_cooldown_or_ledger:"Przerwa lub kontrola historii"};
    // Raw reasons belong in the engine trace. The dashboard presents only Polish descriptions.
    const reason=value=>{
      if(typeof value!=="string"||!/^[a-z][a-z0-9_]{0,79}$/.test(value))return "Silnik nie podał czytelnej przyczyny";
      const plain=value.replace(/^safety_/,""),label=Object.hasOwn(extraReasons,value)?extraReasons[value]:Object.hasOwn(reasons,value)?reasons[value]:Object.hasOwn(reasons,plain)?reasons[plain]:"Silnik nie podał szczegółowej przyczyny";
      return esc(label);
    };
    const validRow=row=>object(row)&&stamp(row.at)!==null&&validAmp(row.value_a)&&Object.hasOwn(kinds,row.kind);
    const rows=Array.isArray(trace.attempts)?trace.attempts.slice(-20):null;
    const valid=rows?rows.filter(row=>validRow(row)&&Object.hasOwn(outcomes,row.outcome)):[];
    const latest=valid.slice().reverse().sort((a,b)=>stamp(b.at)-stamp(a.at)).slice(0,5);
    const attempts=latest.length?'<h3>Ostatnie zmiany prądu</h3><ol class="command-attempts" aria-label="Ostatnie próby zmiany prądu">'+latest.map((row,index)=>{
      const value=(key,html,label)=>this.historyValue("command_"+index+"_"+key,html,label);
      const accepted=row.outcome==="accepted";
      const outcome=accepted?"HA przyjął polecenie":row.outcome==="not_sent"?"Polecenie nie zostało wysłane":"Brak potwierdzenia przyjęcia";
      const description=typeof row.stop_reason==="string"?esc(row.stop_reason):reason(row.reason);
      return '<li class="command-attempt"><div class="command-attempt-top"><time>'+value("at",esc(clock(stamp(row.at))),"Czas próby")+'</time>'+
        '<span class="command-outcome '+(accepted?"is-accepted":"is-uncertain")+'">'+value("outcome",outcome,"Wynik próby")+'</span></div>'+
        '<div class="command-attempt-setting"><strong>'+value("value_a",esc(amp(row.value_a)),"Żądany prąd")+'</strong><span>'+value("kind",row.kind==="safety"?"Nastawa ochronna":"Nastawa zwykła","Rodzaj nastawy")+'</span></div>'+
        '<p class="ems-message" data-severity="info">'+this.noticeSeverityLabel("info")+value("reason",description,"Dlaczego wybrano tę nastawę")+'</p></li>';
    }).join("")+'</ol>':rows&&rows.length===0?'<p>Od uruchomienia EMS nie próbował zmienić prądu.</p>':'<p>Brak poprawnych wpisów prób nastawy prądu.</p>';
    const invalid=rows&&valid.length<rows.length?'<p class="notice warning" data-severity="warning">'+this.noticeSeverityLabel("warning")+'Pominięto nieprawidłowe wpisy śladu poleceń.</p>':"";
    const counts=object(trace.counts)?trace.counts:{};
    const summaryRows=[
      ["forecast","Od uruchomienia EMS",esc(clock(since))],
      ["source","HA przyjął",this.historyValue("command_count_accepted",esc(counter(counts.accepted)),"Polecenia przyjęte przez HA")],
      ["warning","Brak potwierdzenia",this.historyValue("command_count_uncertain",esc(counter(counts.uncertain)),"Próby bez potwierdzenia")],
      ["warning","Nie wysłano",this.historyValue("command_count_not_sent",esc(counter(counts.not_sent)),"Niewysłane próby")],
      ["read","Pominięto bez wysyłania",this.historyValue("command_count_suppressed",esc(counter(counts.suppressed)),"Pominięte zapisy")]
    ];
    const summary=this.infoListHtml("Podsumowanie zapisów",summaryRows);
    const skipped=trace.last_suppressed;
    const suppressed=validRow(skipped)?'<div class="notice ems-message" data-severity="warning">'+this.noticeSeverityLabel("warning")+'<b>Ostatnie pominięcie zapisu</b><p>'+reason(skipped.reason)+'.</p><small>'+esc(clock(stamp(skipped.at)))+' · '+esc(amp(skipped.value_a))+' · '+esc(kinds[skipped.kind])+'</small></div>':"";
    const check=this.commandReadback(trace),read=check?.read;
    const readback=check?'<div class="notice ems-message" data-severity="info">'+this.noticeSeverityLabel("info")+'<b>'+esc(check.label)+'</b><p>Odczyt HA: '+this.historyValue("command_read_value",esc(amp(read.value_a)),"Nastawa odczytana z Home Assistanta")+' · Żądanie: '+this.historyValue("command_intent_value",esc(amp(read.intent_a)),"Żądana nastawa")+'</p><small>Sprawdzono: '+this.historyValue("command_read_at",esc(clock(check.observed)),"Czas odczytu nastawy")+'</small></div>':'<p>Brak odczytu nastawy z Home Assistanta.</p>';
    return heading+invalid+readback+suppressed+summary+attempts+'</section>';

  }
  nextCurrentChangeText(){
    const at=updateTimestamp(this.payload?.data?.control?.next_current_change_at),now=Date.now();
    if(at===null||at<=now||at-now>48*3600000)return "";
    const date=new Date(at),today=new Date(now);
    const day=d=>new Intl.DateTimeFormat("pl-PL",{timeZone:"Europe/Warsaw",year:"numeric",month:"2-digit",day:"2-digit"}).format(d);
    const clock=new Intl.DateTimeFormat("pl-PL",{timeZone:"Europe/Warsaw",hour:"2-digit",minute:"2-digit",hourCycle:"h23"}).format(date);
    return day(date)===day(today)?"o "+clock:"dnia "+day(date)+" o "+clock;
  }
  currentStatusText(reason){
    const p=this.payload||{},d=p.data||{},c=d.control||{},input=d.inputs||{};
    if(p.mode!=="active")return "Tryb obserwacji — EMS nie steruje ładowaniem.";
    if(!this.snapshotFresh())return "Brak aktualnego stanu sterowania. Oczekiwanie na świeży odczyt.";
    if(reason==="waiting_for_startup_control")return "Oczekiwanie na spełnienie warunków sterowania po starcie.";
    // A scheduled retry cannot explain a stop caused by an invalid clock snapshot.
    if(c.runtime_reason==="invalid_tou_clock_readback"||reason==="invalid_tou_clock_readback")
      return reasons.invalid_tou_clock_readback;
    // The backend distinguishes connection and inverter GRID limits using fresh measurements.
    if(input.telemetry_valid===true&&Object.hasOwn(chargePauseMessages,c.current_hold_reason))
      return chargePauseMessages[c.current_hold_reason];
    // The coordinator already translates the TOP BALANCE phase for the activity bar.
    if(c.top_balance_phase&&typeof p.data?.runtime_activity==="string")return p.data.runtime_activity;
    const plain=String(reason).replace(/^safety_/,"");
    const hard=new Set(["bms_blocked","hardware_mode_mismatch","owner_conflict","ownership_conflict","grid_headroom","inverter_grid_headroom","deye_charge_cap","actuator_cap","converter_cap","battery_charge_headroom"]);
    if(hard.has(plain)&&Object.hasOwn(reasons,plain))return reasons[plain];
    if(input.telemetry_valid!==true||c.current_hold_reason==="telemetry_invalid"){const issues=this.telemetryIssueText();return "Brak poprawnych, świeżych pomiarów."+(issues?" "+issues+".":"");}
    // Use the same activity as the engine history for tariff and policy holds.
    if(["tariff_window_closed","charging_conditions_unconfirmed","policy_blocked"].includes(c.current_hold_reason)
        &&typeof d.runtime_activity==="string")return d.runtime_activity;
    const routine=new Set(["batch_wait","scheduled_hold","scheduled_setpoint","scheduled_retry","scheduled_deadband","initial_charge_start","fresh_data_wait","target_taper","ramp_wait","dispatch_retry_wait","pending_readback","awaiting_readback","retry_unconfirmed","waiting_setting_readback","deadband","ramp_up","ramp_down","active","initializing"]);
    if(!routine.has(plain))return Object.hasOwn(reasons,reason)?reasons[reason]:Object.hasOwn(reasons,plain)?reasons[plain]:"Silnik sprawdza plan i dostępne dane";
    const rawSetting=c.read_setting_a??input.current_a;
    const setting=typeof rawSetting==="number"&&Number.isFinite(rawSetting)&&rawSetting>=0?rawSetting:null;
    const flag=c.grid_charge_enabled;
    let state=flag===true?"Doładowanie baterii z sieci jest włączone." :flag===false?"Doładowanie baterii z sieci jest wyłączone.":"Brak potwierdzenia włączenia doładowania z sieci.";
    if(setting!==null&&setting>0)state=flag===false?"Limit "+num(setting,2)+" A zapisany, doładowanie baterii z sieci jest wyłączone.":state+" Limit "+num(setting,2)+" A.";
    const hold=c.current_hold_reason;
    const next=this.nextCurrentChangeText();
    if(hold==="waiting_valid_measurements"){
      return state+" Oczekiwanie na poprawne, świeże pomiary.";
    }
    const notes={batch_wait:"Małe doładowanie czeka na końcową część taniego okna. Wcześniejszy start przy niedoborze mocy lub zagrożeniu rezerwy.",policy_blocked:"Regulator wstrzymał zwykłe doładowanie zgodnie z bieżącymi warunkami sterowania.",target_reached:"Cel SoC został osiągnięty.",pv_covers_charge_need:"PV pokrywa potrzebę ładowania.",waiting_readback:"Oczekiwanie na potwierdzenie nastawy z falownika.",waiting_retry:"Oczekiwanie po poprzedniej próbie polecenia.",initial_start:"Przygotowanie pierwszego startu w tanim oknie.",ready:"Regulator może teraz zmienić prąd."};
    if(Object.hasOwn(notes,hold))state+=" "+notes[hold];
    if(next)return state+" Następna zmiana prądu najwcześniej "+next+".";
    if(hold==="scheduled_regular"||plain==="scheduled_hold")return state+" Termin kolejnej zmiany prądu nie jest jeszcze potwierdzony.";
    return state;
  }
  kw(key){const v=this.measurement(key);return v===null?null:v/1000;}
  mergeUpdateStatus(payload){
    const previous=this.payload;
    if(!payload||payload.backend_version!==previous?.backend_version)return payload;
    const oldTime=updateTimestamp(previous?.updates?.checked_at),newTime=updateTimestamp(payload.updates?.checked_at);
    return oldTime!==null&&(newTime===null||oldTime>newTime)?{...payload,updates:previous.updates}:payload;
  }
  updatesRetrySeconds(){
    const at=updateTimestamp(this.payload?.updates?.retry_at),remaining=at===null?0:at-Date.now();
    return remaining>0&&remaining<=86400000?Math.ceil(remaining/1000):0;
  }
  hasUnsavedChanges(){return Boolean(this.tariffOpen||this.hardwareOpen||this.sourceOpen||this.solcastOpen||this.loadDraft||this.loadDelete||Object.keys(this.drafts).length);}
  async checkUpdates(){
    const version=releaseVersion(this.payload?.backend_version);
    if(!this._hass||this.busy||this.updatesBusy||!version||this.updatesRetrySeconds()>0)return false;
    const request=++this.updatesSequence;this.updatesBusy=true;this.updatesError="";this.render();
    try{
      const response=await this._hass.callWS({type:"deye_ems/command",command:"check_updates"});
      if(request!==this.updatesSequence)return false;
      if(this.payload?.backend_version!==version||response?.backend_version!==version||!response.updates||typeof response.updates!=="object"||Array.isArray(response.updates)){
        this.updatesError="Wersja HA mogła się zmienić. Odśwież panel i sprawdź ponownie.";return false;
      }
      // A long release check must not replace newer mode, settings or telemetry.
      this.payload=this.mergeUpdateStatus({...this.payload,updates:response.updates});
      void this.syncStoreMetadata();
      return true;
    }catch{
      if(request===this.updatesSequence)this.updatesError="Nie udało się sprawdzić aktualizacji. Spróbuj ponownie później.";
      return false;
    }finally{
      if(request===this.updatesSequence){this.updatesBusy=false;this.render();}
    }
  }
  reloadInterface(){
    if(this.busy||this.hasUnsavedChanges())return false;
    globalThis.location?.reload();return true;
  }
  storeSyncRelease(){
    const p=this.payload,u=p?.updates,running=releaseVersion(p?.backend_version),latest=releaseVersion(u?.latest_version),checked=updateTimestamp(u?.checked_at),now=Date.now();
    return this.isConnected&&this._hass?.user?.is_admin===true&&u?.status==="available"&&u.stale!==true&&running&&latest&&compareVersions(latest,running)>0&&checked!==null&&checked<=now&&now-checked<=7200000?latest:null;
  }
  cancelStoreSync(){++this.storeSyncSequence;clearTimeout(this.storeSyncTimer);this.storeSyncTimer=null;this.storeRequestCancel?.();this.storeRequestCancel=null;}
  storeSyncCurrent(sequence,version){return sequence===this.storeSyncSequence&&this.storeSyncRelease()===version;}
  storeMetadataCall(message){
    return new Promise((resolve,reject)=>{
      let settled=false,timer;
      const finish=(fn,value)=>{if(settled)return;settled=true;clearTimeout(timer);if(this.storeRequestCancel===cancel)this.storeRequestCancel=null;fn(value);};
      const cancel=()=>finish(reject,{code:"cancelled"});this.storeRequestCancel=cancel;
      timer=setTimeout(()=>finish(reject,{code:"timeout"}),30000);
      try{Promise.resolve(this._hass.callWS(message)).then(value=>finish(resolve,value),error=>finish(reject,error));}catch(error){finish(reject,error);}
    });
  }
  ownStoreRepository(rows){
    if(!Array.isArray(rows)||rows.length>20000)return null;
    const own=rows.filter(row=>row&&typeof row==="object"&&!Array.isArray(row)&&
      (typeof row.id==="string"||Number.isSafeInteger(row.id))&&String(row.id)===STORE_REPOSITORY_ID&&
      row.full_name===STORE_REPOSITORY_NAME&&row.category==="integration"&&row.domain==="deye_ems"&&row.installed===true);
    return own.length===1?own[0]:null;
  }
  syncStoreMetadata(){
    const version=this.storeSyncRelease();
    if(!version){if(this.storeSyncFlight)this.cancelStoreSync();this.storeSyncStatus="";return Promise.resolve(false);}
    if(this.storeSyncFlight)return this.storeSyncFlight;
    let attempt=this.storeSyncAttempts.get(version);
    if(!attempt){attempt={tries:0,next:0,done:false};this.storeSyncAttempts.set(version,attempt);if(this.storeSyncAttempts.size>8)this.storeSyncAttempts.delete(this.storeSyncAttempts.keys().next().value);}
    if(attempt.done||attempt.tries>=3||attempt.next>Date.now())return Promise.resolve(false);
    clearTimeout(this.storeSyncTimer);this.storeSyncTimer=null;
    const sequence=++this.storeSyncSequence;attempt.tries++;this.storeSyncStatus="checking";
    const flight=(async()=>{
      let platform="marketplace";
      try{
        for(let fallback=0;fallback<2;fallback++){
          let rows;
          try{rows=await this.storeMetadataCall({type:platform+"/repositories/list",categories:["integration"]});}
          catch(error){if(platform==="marketplace"&&error?.code==="unknown_command"&&this.storeSyncCurrent(sequence,version)){platform="hacs";continue;}throw error;}
          if(!this.storeSyncCurrent(sequence,version))return false;
          const repository=this.ownStoreRepository(rows),cached=storeVersion(repository?.available_version);
          if(!repository||!cached){attempt.done=true;this.storeSyncStatus="not_found";return false;}
          if(compareVersions(cached,version)>=0){attempt.done=true;this.storeSyncStatus="current";return true;}
          try{await this.storeMetadataCall({type:platform+"/repository/refresh",repository:STORE_REPOSITORY_ID});}
          catch(error){if(platform==="marketplace"&&error?.code==="unknown_command"&&this.storeSyncCurrent(sequence,version)){platform="hacs";continue;}throw error;}
          if(!this.storeSyncCurrent(sequence,version))return false;
          rows=await this.storeMetadataCall({type:platform+"/repositories/list",categories:["integration"]});
          if(!this.storeSyncCurrent(sequence,version))return false;
          const refreshed=this.ownStoreRepository(rows),offered=storeVersion(refreshed?.available_version);
          attempt.done=true;this.storeSyncStatus=offered&&compareVersions(offered,version)>=0?"updated":"checked";
          return this.storeSyncStatus==="updated";
        }
        throw {code:"unknown_command"};
      }catch(error){
        if(!this.storeSyncCurrent(sequence,version))return false;
        const code=error?.code,permission=["unauthorized","forbidden","not_admin"].includes(code),unsupported=code==="unknown_command",limited=["github_rate_limited","rate_limited"].includes(code);
        if(permission||unsupported){attempt.done=true;this.storeSyncStatus=permission?"permission":"unsupported";}
        else{
          this.storeSyncStatus=limited?"rate_limited":"retry";
          const delay=limited?3600000:attempt.tries===1?300000:900000;attempt.next=Date.now()+delay;
          if(attempt.tries<3)this.storeSyncTimer=setTimeout(()=>{this.storeSyncTimer=null;if(this.storeSyncCurrent(sequence,version))void this.syncStoreMetadata();},delay);
        }
        return false;
      }finally{if(sequence===this.storeSyncSequence)this.render();}
    })();
    this.storeSyncFlight=flight;void flight.finally(()=>{if(this.storeSyncFlight===flight)this.storeSyncFlight=null;});return flight;
  }
  storeSyncHtml(){
    const messages={checking:"Sprawdzanie metadanych naszego repozytorium w Marketplace…",updated:"Marketplace otrzymał aktualne metadane wydania.",current:"Marketplace zna już to wydanie.",checked:"Metadane Marketplace odświeżono. Sprawdź dostępne wersje i zgodność wydania w Marketplace.",not_found:"Nie potwierdzono zainstalowanego repozytorium Deye EMS w Marketplace.",permission:"Odświeżenie metadanych Marketplace wymaga uprawnień administratora.",unsupported:"Ta instancja nie udostępnia obsługi odświeżania metadanych Marketplace.",rate_limited:"Limit zapytań Marketplace: ponowna próba później.",retry:"Nie odświeżono metadanych Marketplace. Próba zostanie ponowiona w ograniczonym zakresie."};
    const info=this.storeSyncStatus==="checking"?' data-store-info="true"':'';
    return Object.hasOwn(messages,this.storeSyncStatus)?'<p class="legend"'+info+'>'+esc(messages[this.storeSyncStatus])+'</p>':"";
  }
  sectionHeaderHtml(title,actions="",level=2,headingClass=""){
    // Section titles and their main actions share one responsive row.
    const tag=level===3?"h3":"h2";
    return '<div class="ems-section-heading"><'+tag+(headingClass?' class="'+headingClass+'"':'')+'>'+esc(title)+'</'+tag+'>'+(actions?'<div class="ems-section-actions">'+actions+'</div>':'')+'</div>';
  }
  updatesHtml(){
    const p=this.payload||{},u=p.updates||{},running=releaseVersion(p.backend_version),latest=releaseVersion(u.latest_version);
    const checked=updateTimestamp(u.checked_at),knownCheck=checked!==null&&checked<=Date.now();
    const comparison=running?compareVersions(running,PANEL_VERSION):null;
    const mismatch=comparison!==null&&comparison!==0;
    const pending=this.updatesBusy||u.status==="checking",retry=this.updatesRetrySeconds();
    const good=u.stale!==true&&knownCheck&&running&&latest;
    let message="Nie sprawdzono jeszcze dostępności aktualizacji.";
    if(!running)message="Brak potwierdzonej wersji uruchomionej w HA. Odśwież panel lub zakończ aktualizację i restart HA.";
    else if(pending)message="Sprawdzanie dostępnych wydań…";
    else if(u.status==="error"||this.updatesError){
      const errors={rate_limited:"Osiągnięto limit sprawdzania wydań. Spróbuj ponownie później.",network:"Nie udało się połączyć z serwisem wydań.",invalid_response:"Nie otrzymano poprawnej informacji o wydaniu."};
      message=this.updatesError||(Object.hasOwn(errors,u.reason)?errors[u.reason]:"Nie udało się sprawdzić aktualizacji. Spróbuj ponownie później.");
    }else if(good&&u.status==="available"&&compareVersions(latest,running)>0)message="Dostępna aktualizacja: "+latest+".";
    else if(good&&u.status==="current"&&compareVersions(latest,running)===0)message="Ostatnie sprawdzenie: brak nowszego wydania.";
    else if(good&&u.status==="ahead"&&compareVersions(latest,running)<0)message="Uruchomiona wersja HA jest nowsza niż ostatnie wydanie publiczne.";
    const releaseLink=latest&&knownCheck?'<a class="button-link secondary" href="https://github.com/gaszu/deye-ems/releases/tag/v'+latest+'" target="_blank" rel="noopener noreferrer">Opis wydania '+esc(latest)+'</a>':'';
    const warning=mismatch?'<p class="notice warning" data-severity="warning">'+this.noticeSeverityLabel("warning")+(comparison>0?'Otwarta karta ma starszy interfejs niż wersja uruchomiona w HA. Odśwież interfejs.':'Interfejs jest nowszy niż wersja uruchomiona w HA. Sprawdź w Marketplace, czy po aktualizacji wymagany jest restart HA.')+'</p>':'';
    const lastKnown=latest&&knownCheck&&(u.status==="error"||u.stale===true)?'<p class="legend">Ostatnio znane wydanie: '+esc(latest)+'. Ta informacja może być nieaktualna.</p>':'';
    const disabled=this.busy||pending||!running||retry>0;
    const next=updateTimestamp(u.next_check_at),automatic=u.automatic===true&&u.interval_seconds===3600;
    const automaticNote=automatic?'<p class="legend">Automatyczne sprawdzanie wydań co godzinę'+(next!==null&&next>Date.now()&&next-Date.now()<=7200000?' · następne: '+esc(time(u.next_check_at)):'')+'.</p>':'';
    const rows=[["forecast","Uruchomiona w HA",esc(running)],["forecast","Interfejs tej karty",PANEL_VERSION],
      [mismatch||u.status==="error"?"warning":!running||this.updatesError?"source":"message","Stan aktualizacji",'<span role="status">'+esc(message)+'</span>']];
    if(knownCheck)rows.push(["read","Ostatnia próba sprawdzenia",esc(time(u.checked_at))+(u.stale===true?" · wynik nieaktualny":"")]);
    const check='<button id="updates-check" class="secondary" '+(disabled?'disabled':'')+'>'+(pending?'Sprawdzanie…':'Sprawdź aktualizacje')+'</button>';
    return '<section aria-label="Wersja i aktualizacje">'+this.sectionHeaderHtml("Wersja i aktualizacje",check)+warning+this.storeSyncHtml()+lastKnown+this.infoListHtml("Wersje",rows)+
      (retry?'<p class="legend">Ponowne sprawdzenie za '+retry+' s.</p>':'')+automaticNote+
      '<div class="actions"><a class="button-link secondary" href="/marketplace">Otwórz Marketplace</a>'+releaseLink+
      '<button id="updates-reload" class="secondary" '+(this.busy||this.hasUnsavedChanges()?'disabled':'')+'>Odśwież interfejs</button></div><p class="legend">Aktualizacje instalujesz w Marketplace. Przed odświeżeniem zapisz lub anuluj zmiany.</p></section>';
  }
  bindUpdates(){
    this.shadowRoot.getElementById("updates-check")?.addEventListener("click",()=>this.checkUpdates());
    this.shadowRoot.getElementById("updates-reload")?.addEventListener("click",()=>this.reloadInterface());
  }
  batteryLimitInfo(){
    const source=this.payload?.data?.inputs?.battery_limit_source;
    const labels={deye_setting:["Limit z nastawy Deye","Brak osobnej encji CCL BMS. Odczyt maksymalnego prądu Deye bez dodatkowego marginesu."],deye_bms:["Limit BMS z Deye","Bieżący dopuszczalny prąd BMS odczytany przez falownik."],external_bms:["Limit z zewnętrznego BMS","Dopuszczalny prąd odrębnego źródła BMS."]};
    const [label,note]=Object.hasOwn(labels,source)?labels[source]:["Limit baterii","Źródło ograniczenia baterii wymaga potwierdzenia."];
    return {label,note,forecast:source==="deye_setting"?"Prognoza SoC wyznacza moc ładowania z aktualnego limitu Deye oraz napięcia baterii.":"Prognoza SoC wyznacza moc ładowania z aktualnych limitów Deye i BMS oraz napięcia baterii."};
  }
  pvPriorityHtml(){
    const d=this.payload?.data,c=d?.control;
    const ready=this.snapshotFresh()&&d?.inputs?.telemetry_valid===true;
    const power=key=>ready&&typeof c?.[key]==="number"&&Number.isFinite(c[key])&&c[key]>=0?c[key]/1000:null;
    // Distinguish invalid inputs, a mode that does not calculate ordinary
    // demand, and actual zero. An older backend may omit the reason code.
    const unavailable=key=>{
      if(!this.snapshotFresh())return "Brak świeżego odczytu silnika EMS.";
      if(d?.inputs?.telemetry_valid!==true)return "Brak poprawnych, aktualnych pomiarów. Sprawdź Diagnostykę.";
      if(c?.top_balance_phase||d?.top_balance?.enabled===true)return "TOP BALANCE steruje ładowaniem zamiast zwykłego planu.";
      const reasons={safety_only:"Silnik sprawdza zabezpieczenia, nie wylicza zwykłego doładowania.",
        telemetry_invalid:"Pomiary nie przeszły kontroli regulatora.",
        battery_power_inputs_invalid:"Brak prawidłowych danych napięcia lub sprawności ładowania.",
        soc_invalid:"Brak poprawnego odczytu SoC baterii.",
        deadline_invalid:"Brak poprawnego terminu najbliższego celu SoC.",
        target_invalid:"Brak poprawnego celu SoC lub danych magazynu."};
      if(key==="net_grid_need_w"&&Object.hasOwn(reasons,c?.net_grid_need_status))return reasons[c.net_grid_need_status];
      if(c?.runtime_reason==="waiting_for_startup_control")return "EMS czeka na zakończenie kontroli rozruchu.";
      if(c?.runtime_reason==="correcting_inverter_settings")return "EMS uzgadnia nastawy falownika.";
      return key==="net_grid_need_w"?"Silnik nie zwrócił wyliczonego zapotrzebowania.":"Silnik nie zwrócił wyliczonej nadwyżki PV.";
    };
    const card=(label,key)=>{
      const value=power(key);
      return '<article><span class="label">'+label+'</span>'+(value===null
        ?'<strong class="model-power-value model-power-unavailable">Brak wyliczenia</strong><span class="sub">'+esc(unavailable(key))+'</span>'
        :'<strong class="model-power-value">'+this.historyValue(key,num(value)+' <small>kW</small>',label)+'</strong>')+'</article>';
    };
    return '<div class="model-power" aria-label="Priorytet PV"><div class="grid">'+
      card("Nadwyżka PV do ładowania (szacunek zachowawczy)","pv_surplus_credit_w")+
      card("Wyliczona potrzeba doładowania z sieci","net_grid_need_w")+
      '</div><p class="legend">Szacunki po stronie baterii, przed ograniczeniami sprzętowymi.</p></div>';
  }
  observedChargeSetting(key){
    if(this.payload?.mode!=="shadow"||!this.snapshotFresh())return null;
    const row=this.telemetryDetailRows().find(item=>item.source===key);
    return this.telemetryRowValid(row)&&row.unit==="A"&&typeof row.value==="number"&&
      Number.isFinite(row.value)&&row.value>=0?row.value:null;
  }
  observationChargeReadingsHtml(){
    if(this.payload?.mode!=="shadow"||!this.snapshotFresh()||this.payload?.data?.inputs?.telemetry_valid===true)return "";
    // These are independently checked source settings. The valid control
    // budget still comes exclusively from the coordinator's derived limits.
    const sources=[
      ["max_charge_current_number","Maksymalny prąd ustawiony w Deye"],
      ["bms_charge_current","Limit zgłoszony przez BMS"],
      ["grid_current_number","Nastawa ładowania z sieci"]
    ];
    const values=sources.flatMap(([key,label])=>{
      const value=this.observedChargeSetting(key);
      return value===null?[]:[["read",label,this.historyValue("diagnostic_"+key+"_value",num(value,2)+" A",label)]];
    });
    return values.length?'<h3>Odczyty źródłowe w obserwacji</h3>'+this.infoListHtml("Odczyty źródłowe ładowania",values):"";
  }
  topologyKw(key){
    const topology=this.payload?.options?.topology,input=this.payload?.data?.inputs;
    if(!["load_only","load_with_external_ct"].includes(topology)||input?.topology!==topology)return null;
    if(key==="outside_load_w"&&(topology!=="load_with_external_ct"||input.outside_power_valid!==true))return null;
    return this.kw(key);
  }
  meteringPhases(port=false){
    const o=this.payload?.options||{},h=o.hardware_profile||{};
    const ct=o.topology==="load_with_external_ct",utility=ct&&!port;
    const single=(utility?h.connection_phases??o.connection_phases:h.phases??o.inverter_phases)===1;
    const phase=h.inverter_phase??o.inverter_phase;
    const key=ct&&port?"grid_port_":"grid_";
    // The unconnected phases of a single-phase port are structural zeroes.
    // External CT on a three-phase connection still has three real readings.
    const names=single?["L1","L2","L3"].includes(phase)?[phase]:[]:["L1","L2","L3"];
    return names.map(name=>({name,key:key+name.toLowerCase()+"_power",power:this.topologyKw(key+name.toLowerCase()+"_power")}));
  }
  meteringLoadPhases(ct){
    const o=this.payload?.options||{},h=o.hardware_profile||{};
    const phases=ct?h.connection_phases??o.connection_phases:h.phases??o.inverter_phases;
    const phase=h.inverter_phase??o.inverter_phase;
    const names=phases===1?["L1","L2","L3"].includes(phase)?[phase]:[]:["L1","L2","L3"];
    // LOAD-only means the physical output; CT means the whole house, not
    // the calculated backup-output branch. Never split the aggregate.
    const input=this.payload?.data?.inputs;
    return names.map(name=>{
      const key=(ct?"load_":"raw_load_")+name.toLowerCase()+"_power";
      const power=ct&&(input?.outside_power_valid!==true||input?.topology_error)?null:this.topologyKw(key);
      return {name,key:"load_"+name.toLowerCase()+"_power",power};
    });
  }
  meteringPowerHtml(power){
    // Keep small signed flows visible when one decimal place in kW would round them to zero.
    if(power!==null&&power!==0&&Math.abs(power)<0.05)return esc(num(power*1000,1))+' <small>W</small>';
    return esc(num(power))+' <small>kW</small>';
  }
  meteringTile(label,key,description,phases=null,load=false){
    const power=this.topologyKw(key);
    // Keep signed phase readings. The total uses a magnitude and a verbal
    // direction so an inverter export is never described as grid import.
    let direction="";
    if(phases&&!load)direction=power===null?"Brak odczytu":power===0?(key==="grid_power"?"Bilans łączny: 0 W":"Brak przepływu"):
      key==="grid_power"?(power>0?"Pobór z sieci":"Oddawanie do sieci"):
      (power>0?"Pobór przez falownik":"Oddawanie z falownika");
    const style=phases&&!load?" meter-info":" meter-load";
    const phaseHtml=phases?(phases.length?'<dl class="meter-phases">'+phases.map(({name,power,key:phaseKey})=>
      '<div><dt>'+esc(name)+'</dt><dd>'+this.historyValue('measurement_'+phaseKey,load&&power===null?"Brak odczytu":this.meteringPowerHtml(power),label+' '+name)+'</dd></div>').join("")+'</dl>':
      '<p class="legend">Faza podłączenia niepotwierdzona.</p>'):"";
    return '<article class="meter-tile'+style+'"><h3>'+esc(label)+'</h3><span class="label">'+esc(description)+'</span>'+
      '<strong>'+this.historyValue('measurement_'+key,this.meteringPowerHtml(phases&&!load&&power!==null?Math.abs(power):power),label)+'</strong>'+
      (direction?'<span class="meter-direction">'+esc(direction)+'</span>':'')+(load&&key==="load_power"?'<span class="meter-direction">Fazy całego domu (LOAD + odbiory poza LOAD)</span>':"")+phaseHtml+'</article>';
  }
  panelSections(){
    return [
      ["ems-overview","Podsumowanie"],["ems-meters","Układ instalacji"],
      ["ems-balance","TOP BALANCE"],["ems-forecast","Prognoza modelu"],
      ["ems-tariff","Taryfa"],
      ...(this.g11Available()?[["ems-g11","Harmonogram G11"]]:[]),
      ...(this.dashboardEmbedded?[]:[["ems-seasons","Sezony"]]),["ems-settings","Konfiguracja"],
      ["ems-diagnostics","Diagnostyka"],
    ];
  }
  restorePanelSection(){
    if(this.dashboardEmbedded||this.panelSectionRestored)return;
    this.panelSectionRestored=true;
    // Store only the section identifier, per origin and browser tab. Never
    // persist a configuration draft or change HA's route/engine state.
    try{
      const saved=globalThis.sessionStorage?.getItem(PANEL_SECTION_STORAGE);
      if(this.panelSections().some(([id])=>id===saved)){
        this.activePanelSection=saved;
        this.pendingRestoredTab=true;
      }
    }catch{
      // Private/restricted browsers can deny storage; keep the in-memory view.
    }
  }
  selectPanelSection(id){
    if(!this.panelSections().some(([section])=>section===id))return false;
    this.activePanelSection=id;
    if(!this.dashboardEmbedded){
      try{globalThis.sessionStorage?.setItem(PANEL_SECTION_STORAGE,id);}catch{}
    }
    return true;
  }
  homeAssistantBarHtml(){
    if(this.dashboardEmbedded)return "";
    const label="Przełącz menu boczne Home Assistant";
    const menu='<button type="button" id="ems-ha-menu" aria-label="'+label+'"><ha-icon icon="mdi:menu" aria-hidden="true"></ha-icon></button>';
    const links=this.navigationHtml(this.panelSections());
    // Equal side rails keep the scrollable tab strip centered even when the sidebar button is hidden.
    return '<nav class="ems-ha-bar dashboard-views" aria-label="Sekcje Deye EMS">'+menu+
      '<div class="ems-dashboard-strip"><div class="ems-dashboard-links">'+links+'</div>'+
      '<button type="button" class="ems-scroll-views" id="ems-views-back" aria-label="Pokaż wcześniejsze sekcje" hidden>‹</button>'+
      '<button type="button" class="ems-scroll-views" id="ems-views-forward" aria-label="Pokaż następne sekcje" hidden>›</button></div>'+
      '<span class="ems-bar-version">Wersja '+PANEL_VERSION+'</span></nav>';
  }
  navigationHtml(links){
    return links.map(([id,label])=>'<a href="#'+id+'" data-panel-section="'+id+'"'+
      (id===this.activePanelSection?' aria-current="location"':'')+'>'+label+'</a>').join("");
  }
  openDashboardSection(details){
    if(!this.pendingDashboardSection||!this.payload)return;
    const target=this.shadowRoot.getElementById(this.pendingDashboardSection);
    if(!target)return;
    this.pendingDashboardSection=null;
    this.revealSection(target,details);
    // Native view navigation should land once. Polling must leave the user
    // where they are, and moving focus would steal it from HA's view tabs.
    requestAnimationFrame(()=>{
      if(target.isConnected)this.scrollToPanelSection(target);
    });
  }
  bindPanelScroll(){
    if(this.panelScrollListeners||!this.isConnected)return;
    this.panelScrollListeners=new AbortController();
    const options={capture:true,passive:true,signal:this.panelScrollListeners.signal};
    const update=()=>this.updatePanelClip();
    // HA can scroll inside its own shadow tree, where scroll events do not
    // cross the shadow boundary. Listen on each containing tree.
    for(let root=this.getRootNode();root.host;root=root.host.getRootNode()){
      root.addEventListener("scroll",update,options);
    }
    window.addEventListener("scroll",update,options);
    window.addEventListener("resize",update,options);
  }
  updatePanelClip(){
    const controls=this.shadowRoot.querySelector(".ems-controls");
    const content=this.shadowRoot.querySelector(".ems-content");
    if(!controls||!content)return;
    // Clip only the scrolling cards. The transparent controls and their
    // backdrop still show the dashboard wallpaper while cards pass below.
    const rect=controls.getBoundingClientRect();
    // The sticky field can wrap on a phone or grow when an error is shown.
    // Use its actual height for navigation, leaving the CSS minimum independent.
    const main=this.shadowRoot.querySelector("main");
    if(main&&rect.height>0)main.style.setProperty("--ems-sticky-height",Math.ceil(rect.height)+"px");
    // Match the active style's gap so clipping starts only after cards scroll into it.
    const bottomMargin=controls.ownerDocument?.defaultView?.getComputedStyle(controls).marginBottom;
    const gap=bottomMargin===undefined?24:parseFloat(bottomMargin);
    const overlap=rect.bottom+gap-content.getBoundingClientRect().top;
    content.style.clipPath=overlap>0?"inset("+overlap+"px -100vmax -100vmax)":"";
  }
  scrollToPanelSection(target){
    // Standalone tabs replace the entire view, so all of them must return to
    // the same panel origin. Scrolling individual headings produced unequal
    // offsets and could skip notices preceding a heading. The main scroll
    // margin accounts for the native sticky navigation instead.
    const main=!this.dashboardEmbedded?this.shadowRoot.querySelector("main[data-ems-section]"):null;
    if(main){
      main.scrollIntoView({block:"start",inline:"nearest",behavior:"instant"});
    }else{
      // Lovelace still has one continuous card. Its section anchor needs the
      // measured sticky-controls clearance rather than the top of the panel.
      const section=target.closest("section")??target;
      section.scrollIntoView({block:"start",inline:"nearest"});
    }
    this.updatePanelClip();
  }
  revealSection(target,details){
    // Settings must be expanded before the browser can scroll to their content.
    if(details?.contains(target)){
      details.open=true;
      this.settingsExpanded=true;
    }
  }
  bindNavigation(details, tabScroll=0){
    this.dashboardTabsObserver?.disconnect();
    const tabs=this.shadowRoot.querySelector(".ems-dashboard-links");
    if(tabs){
      tabs.scrollLeft=tabScroll;
      if(this.pendingRestoredTab){
        // On narrow screens reveal the restored active tab horizontally,
        // without moving the HA page or stealing keyboard focus.
        this.pendingRestoredTab=false;
        const selected=tabs.querySelector('[aria-current="location"]');
        if(selected){
          const strip=tabs.getBoundingClientRect(),active=selected.getBoundingClientRect();
          if(active.left<strip.left)tabs.scrollLeft+=active.left-strip.left;
          else if(active.right>strip.right)tabs.scrollLeft+=active.right-strip.right;
        }
      }
      const back=this.shadowRoot.getElementById("ems-views-back");
      const forward=this.shadowRoot.getElementById("ems-views-forward");
      const direction=getComputedStyle(tabs).direction==="rtl"?-1:1;
      // The HA page keeps its vertical scrollbar. Only the horizontal tab
      // strip uses overflow arrows, with touch and keyboard scrolling intact.
      const sync=()=>{
        const position=Math.abs(tabs.scrollLeft);
        back.hidden=position<=1;
        forward.hidden=position+tabs.clientWidth>=tabs.scrollWidth-1;
      };
      back.addEventListener("click",()=>tabs.scrollBy({left:-direction*Math.round(tabs.clientWidth*.75),behavior:"smooth"}));
      forward.addEventListener("click",()=>tabs.scrollBy({left:direction*Math.round(tabs.clientWidth*.75),behavior:"smooth"}));
      tabs.addEventListener("scroll",sync,{passive:true});
      if(typeof ResizeObserver==="function"){
        this.dashboardTabsObserver=new ResizeObserver(sync);
        this.dashboardTabsObserver.observe(tabs);
      }
      sync();
    }
    this.shadowRoot.getElementById("ems-ha-menu")?.addEventListener("click",()=>{
      this.dispatchEvent(new CustomEvent("hass-toggle-menu",{bubbles:true,composed:true}));
    });
    const menu=this.shadowRoot.getElementById("ems-section-menu");
    const toggle=this.shadowRoot.getElementById("ems-menu-toggle");
    const setMenu=open=>{
      this.sectionMenuOpen=open;
      menu?.classList.toggle("menu-open",open);
      toggle?.setAttribute("aria-expanded",String(open));
    };
    toggle?.addEventListener("click",()=>setMenu(!this.sectionMenuOpen));
    this.shadowRoot.querySelectorAll("[data-panel-section]").forEach(link=>link.addEventListener("click",async event=>{
      if(event.altKey||event.ctrlKey||event.metaKey||event.shiftKey)return;
      let target=this.shadowRoot.getElementById(link.dataset.panelSection);
      if(!target)return;
      event.preventDefault();
      if(!this.dashboardEmbedded&&this.configurationEditId&&link.dataset.panelSection!==this.activePanelSection){
        if(this.busy)return; // A save already in flight must settle first.
        if(this.configurationEditorOpen()&&typeof globalThis.confirm==="function"&&
          !globalThis.confirm("Zakończyć edycję i odrzucić niezapisane zmiany?"))return;
        await this.closeConfigurationEditors();
        target=this.shadowRoot.getElementById(link.dataset.panelSection);
        if(!target)return;
      }
      // Keep selection across telemetry refreshes and F5 on this browser tab.
      // The HA route and sidebar selection remain unchanged.
      if(!this.selectPanelSection(link.dataset.panelSection))return;
      if(this.activePanelSection==="ems-tariff")void this.calculateTariffCost(this.costInputs);
      const main=this.shadowRoot.querySelector("main[data-ems-section]");
      if(main)main.dataset.emsSection=this.activePanelSection;
      if(this.activePanelSection==="ems-seasons"){
        const chart=this.shadowRoot.querySelector(".season-chart-scroll");
        if(chart&&!this.seasonChartVisited){chart.scrollLeft=chart.scrollWidth;this.seasonChartVisited=true;}
      }
      this.shadowRoot.querySelectorAll("[data-panel-section]").forEach(item=>{
        if(item.dataset.panelSection===link.dataset.panelSection)item.setAttribute?.("aria-current","location");
        else item.removeAttribute?.("aria-current");
      });
      this.revealSection(target,details);
      setMenu(false);
      target.focus({preventScroll:true});
      this.scrollToPanelSection(target);
    }));
  }
  topologyModes(){
    const topology=this.payload?.options?.topology,input=this.payload?.data?.inputs;
    const ct=topology==="load_with_external_ct",load=topology==="load_only",known=ct||load;
    const fresh=this.snapshotFresh(),savedMode=ct?"Zero Export To CT":load?"Zero Export To Load":null;
    const rawMode=input?.inverter_work_mode,actualMode=fresh&&typeof rawMode==="string"&&rawMode.trim()&&!['unknown','unavailable'].includes(rawMode.trim().toLowerCase())?rawMode.trim():null;
    const mismatch=known&&actualMode!==null&&actualMode!==savedMode;
    return {input,topology,ct,known,fresh,savedMode,actualMode,mismatch};
  }
  topologyHtml(){
    const o=this.payload?.options||{};
    const {input,topology,ct,known,fresh,savedMode}=this.topologyModes();
    const topologyError=fresh&&Boolean(input?.topology_error);
    const heading=savedMode?"Wybrany układ instalacji: "+savedMode:"Układ instalacji";
    let notice="";
    if(!known)notice="Nie rozpoznano zapisanego układu instalacji. Sprawdź, czy w EMS wybrano Zero Export To Load albo Zero Export To CT.";
    else if(!fresh)notice="Brak aktualnego odczytu układu. Pomiary wymagają aktualizacji z ostatnich 30 sekund.";
    else if(!input||input.topology!==topology)notice="Brak odczytu zgodnego z zapisanym układem. Oczekiwanie na aktualizację pomiarów.";
    else if(input.telemetry_valid!==true)notice=this.payload?.mode==="shadow"
      ?"Część pomiarów wymaga sprawdzenia. W obserwacji poprawne odczyty są widoczne, a brakujące oznaczono kreską."
      :"Brak poprawnych pomiarów układu. Nieprawidłowe odczyty są pokazane jako —.";
    else if(ct&&input.outside_power_valid!==true)notice="Zero Export To CT — brak poprawnego bilansu licznika CT i portu GRID. Moc odbiorów między GRID a CT jest nieznana.";
    return '<section aria-label="Układ instalacji"><h2 id="ems-meters" tabindex="-1">'+heading+'</h2>'+
      (notice?'<p class="notice warning" data-severity="warning">'+this.noticeSeverityLabel("warning")+notice+'</p>':'')+
      (topologyError?'<p class="notice error" data-severity="error">'+this.noticeSeverityLabel("error")+'Błąd pomiarów układu. '+esc(savedMode??"Sprawdź konfigurację pomiarów")+'. '+(ct?'Sprawdź bilans wyjścia LOAD, portu GRID i zewnętrznego licznika CT.':'Sprawdź odczyty wyjścia LOAD i portu GRID.')+'</p>':'')+
      (known?'<div class="meter-grid">'+
        (ct?this.meteringTile("Przyłącze","grid_power","Zewnętrzny CT",this.meteringPhases()):"")+
        this.meteringTile("Port GRID falownika","grid_port_power",ct?"Wewnętrzny CT · dwukierunkowy przepływ":"Wewnętrzny CT · pobór przez falownik",this.meteringPhases(true))+
        this.meteringTile(ct?"Dom · łącznie":"Dom · LOAD",ct?"load_power":"raw_load_power",
          ct?"Wyjście LOAD (z bilansu): "+num(this.topologyKw("raw_load_power"))+" kW":"Odbiory za wyjściem LOAD",this.meteringLoadPhases(ct),true)+
        (ct?this.meteringTile("Odbiory między GRID a CT","outside_load_w","Pobór poza falownikiem"):"")+'</div>':"")+
      (known?'<p class="legend">Fazy: + pobór, − oddawanie.</p>':'')+
      '<p class="legend">'+(ct?"Wspólny limit mocy wyjściowej LOAD + GRID → CT: ":"Limit mocy falownika dla LOAD: ")+this.historyValue("inverter_max_power_kw",num(ct&&numeric(o.combined_output_limit_kw)!==null&&numeric(o.inverter_max_power_kw)!==null?Math.min(numeric(o.combined_output_limit_kw),numeric(o.inverter_max_power_kw)):numeric(o.inverter_max_power_kw))+' kW',"Moc falownika")+'.</p>'+
      '</section>';
  }
  topologyEditReady(){
    return ["shadow","active"].includes(this.payload?.mode)&&this.snapshotFresh()&&!this.busy;
  }
  meteringSettingsHtml(){
    const p=this.payload||{},saved=p.options?.topology,selected=this.drafts.topology??saved??"load_only";
    const state=p.mode,pending=this.postSavePending(),ready=this.topologyEditReady();
    const modes={load_only:"Zero Export To Load",load_with_external_ct:"Zero Export To CT"};
    const actual=this.snapshotFresh()?p.data?.inputs?.inverter_work_mode:null;
    const matches=Object.hasOwn(modes,saved)&&actual===modes[saved];
    const summary=this.infoListHtml("Stan pomiaru i sterowania",[
      [state==="shadow"&&!pending?"source":"warning","Tryb pracy EMS",
        this.historyValue("engine_mode",pending?"Trwa sprawdzanie przed włączeniem":state==="active"?"Sterowanie aktywne":state==="shadow"?"Obserwacja":"Brak potwierdzonego trybu","Tryb pracy EMS")],
      ["forecast","Zapisany tryb EMS",this.historyValue("configured_topology",esc(modes[saved]??"Brak odczytu"),"Zapisany tryb EMS")],
      [matches?"source":"warning","Odczyt z falownika",this.historyValue("inverter_work_mode",esc(actual??"Brak aktualnego odczytu"),"Odczyt trybu falownika")]
    ]);
    const pause="";
    const action='<button type="button" id="topology-save" '+(ready?'':'disabled')+'>Zapisz tryb pomiaru</button>';
    return '<section aria-label="Pomiar i sterowanie">'+this.sectionHeaderHtml("Pomiar i sterowanie",action)+(this.drafts.topology!==undefined&&selected!==saved?'<p role="status" class="legend">Niezapisana zmiana.</p>':'')+summary+pause+
      '<label>Tryb pomiaru EMS<select id="topology" data-topology="true" '+(ready?'':'disabled')+'><option value="load_only" '+(selected==="load_only"?'selected':'')+'>Zero Export To Load</option><option value="load_with_external_ct" '+(selected==="load_with_external_ct"?'selected':'')+'>Zero Export To CT</option></select></label>'+
      '</section>';
  }
  hardwareHtml(){
    const o=this.payload?.options||{},h=o.hardware_profile||{},limits=o.effective_hardware_limits||{};
    const phases=h.phases===1?"Jednofazowy":h.phases===3?"Trójfazowy":"Liczba faz niepotwierdzona";
    const connection=h.connection_phases===1?"jednofazowe":h.connection_phases===3?"trójfazowe":"niepotwierdzone";
    const source=typeof h.source_url==="string"&&/^https:\/\/(?:www\.)?(?:deyeinverter\.com|deye\.com)\//.test(h.source_url)&&!/[\s<>"']/.test(h.source_url)?h.source_url:null;
    const number=(key,value,unit,label,precision)=>this.historyValue(key,
      numeric(value)===null?"—":num(value,unit==="A"||unit==="V"?2:precision)+" "+unit,label);
    const device=this.infoListHtml("Konfiguracja falownika",[
      ["forecast",h.model_id?"Zapisany model falownika":"Model falownika",this.historyValue("inverter_label",esc(h.label||"Własne / dotychczasowe parametry"),"Model falownika")],
      ["forecast","Podłączenie falownika",esc(phases+(h.phases===1&&h.inverter_phase?" · "+h.inverter_phase:""))],
      ["forecast","Przyłącze sieciowe",esc(connection)]
    ]);
    const batteryMin=number("hardware_battery_min_v",h.battery_min_v,"V","Minimalne napięcie baterii");
    const batteryMax=number("hardware_battery_max_v",h.battery_max_v,"V","Maksymalne napięcie baterii");
    const catalog=[
      ["forecast","Moc znamionowa",number("hardware_rated_power_kw",h.rated_power_kw,"kW","Moc znamionowa falownika")],
      ["forecast","Moc na fazę",number("hardware_phase_max_power_kw",h.phase_max_power_kw,"kW","Katalogowa moc na fazę")],
      ["forecast","Maks. prąd ładowania",number("hardware_max_charge_current_a",h.max_charge_current_a,"A","Katalogowy maksymalny prąd ładowania",0)],
      ["forecast","Napięcie baterii"+(h.battery_type?" ("+h.battery_type+")":""),batteryMin+" – "+batteryMax]
    ];
    if(numeric(h.grid_passthrough_a)!==null)catalog.push(
      ["forecast","Przepustowość GRID → LOAD",number("hardware_grid_passthrough_a",h.grid_passthrough_a,"A","Przepustowość GRID do LOAD",0)]);
    const effective=this.infoListHtml("Limity używane przez EMS",[
      ["source","Moc falownika łącznie",number("effective_inverter_max_power_kw",limits.inverter_max_power_kw,"kW","Skuteczna moc falownika")],
      ["source","Moc wyjściowa falownika na fazę",number("effective_inverter_phase_max_power_kw",limits.inverter_phase_max_power_kw,"kW","Skuteczna moc na fazę")],
      ["read","Pobór z sieci łącznie",number("grid_import_limit_kw",o.grid_import_limit_kw,"kW","Limit przyłącza")],
      ["read","Pobór z sieci na fazę",number("grid_phase_limit_kw",o.grid_phase_limit_kw,"kW","Limit przyłącza na fazę")]
    ]);
    const action=this.hardwareOpen?'<button id="hardware-cancel" type="button" class="secondary" '+(this.hardwareCommitting?'disabled':'')+'>Anuluj zmianę</button>':
      '<button id="hardware-open" type="button" class="secondary" '+(this.busy?'disabled':'')+'>'+(h.model_id?"Zmień model falownika":"Wybierz model falownika")+'</button>';
    // Keep the action and its wizard at the top; selecting a model never implicitly stops control.
    return '<section aria-label="Falownik i ograniczenia">'+this.sectionHeaderHtml("Falownik i ograniczenia",action)+
      (h.control_supported===false?'<p class="notice warning" data-severity="warning">'+this.noticeSeverityLabel("warning")+'Ten profil nie ma potwierdzonej obsługi sterowania. Pozostaw EMS w obserwacji.</p>':'')+
      this.hardwareEditorHtml()+device+
      '<div class="hardware-summary-grid"><div><h3>Parametry producenta</h3>'+this.infoListHtml("Parametry producenta",catalog)+
      '</div>'+
      '<div><h3>Limity używane przez EMS</h3>'+effective+
      '<p class="legend">Prąd ładowania zależy także od limitów Deye i BMS oraz od bieżących pomiarów.</p></div></div>'+
      (source?'<p class="legend"><a href="'+esc(source)+'" target="_blank" rel="noopener noreferrer">Dokumentacja producenta</a></p>':'')+
      '</section>';
  }
  tariffZone(row){
    if(typeof row?.zone_label==="string"&&row.zone_label.trim())return row.zone_label;
    const zones={off_peak:"Poza szczytem",morning_peak:"Szczyt przedpołudniowy",afternoon_peak:"Szczyt popołudniowy",peak:"Szczyt",cheap:"Poza szczytem",protected:"Chronione okno",night:"Noc",day:"Dzień",flat:"Strefa całodobowa",low:"Strefa niższa",high:"Strefa wyższa",normal:"Strefa podstawowa",day_offpeak:"Dzienna strefa pozaszczytowa",day_peak:"Dzienna strefa szczytowa"};
    return Object.hasOwn(zones,row?.zone)?zones[row.zone]:"Niepotwierdzona strefa";
  }
  tariffInterval(row){
    const offset=value=>new Intl.DateTimeFormat("pl-PL",{timeZone:"Europe/Warsaw",timeZoneName:"shortOffset",hour:"2-digit"}).formatToParts(new Date(value)).find(part=>part.type==="timeZoneName")?.value||"";
    const from=offset(row.start),to=offset(row.end),changed=from!==to;
    return time(row.start)+(changed?' ('+from+')':'')+'–'+time(row.end)+(changed?' ('+to+')':'');
  }
  tariffSlotHours(row){
    const start=updateTimestamp(row?.start),end=updateTimestamp(row?.end);
    if(start===null||end===null||end<=start)return "—";
    const fromDate=this.slotDateKey(start),toDate=this.slotDateKey(end),[year,month,day]=fromDate.split("-").map(Number);
    const nextDate=new Date(Date.UTC(year,month-1,day+1)).toISOString().slice(0,10);
    const parts=value=>new Intl.DateTimeFormat("pl-PL",{timeZone:"Europe/Warsaw",hourCycle:"h23",hour:"2-digit",minute:"2-digit",timeZoneName:"shortOffset"}).formatToParts(new Date(value));
    const clock=values=>values.find(p=>p.type==="hour")?.value+':'+values.find(p=>p.type==="minute")?.value;
    const offset=values=>values.find(p=>p.type==="timeZoneName")?.value||"";
    const from=parts(start),to=parts(end),midnight=toDate===nextDate&&clock(to)==="00:00";
    if(end-start>86400000||fromDate!==toDate&&!midnight)return this.tariffInterval(row);
    const changed=offset(from)!==offset(to);
    return clock(from)+(changed?' ('+offset(from)+')':'')+'–'+(midnight?'24:00':clock(to))+(changed?' ('+offset(to)+')':'');
  }
  tariffClock(value){return value==="local"||value==="local_time"?"Czas lokalny Europe/Warsaw — zmiana lato/zima":value==="fixed_cet"||value==="fixed_winter"?"Stały czas zimowy CET — bez zmiany lato/zima":"Podstawa zegara niepotwierdzona";}
  tariffReason(value){
    const labels={winter:"Sezon zimowy",summer:"Sezon letni",weekend:"Weekend",weekday:"Dzień roboczy",workday:"Dzień roboczy",holiday:"Święto",all_day:"Cała doba",virtual_checkpoint:"Planistyczny punkt kontrolny"};
    return Object.hasOwn(labels,value)?labels[value]:typeof value==="string"&&value.startsWith("holiday:")?"Święto":"Reguła operatora / profilu";
  }
  tariffPermission(value){return value===true?"Dozwolone według polityki EMS":value===false?"Zablokowane":"Niepotwierdzone";}
  slotNumberHtml(value,label,tone="neutral",historyKey){
    const n=soc(value),known=n!==null;
    const reason=label==="Rzeczywisty SoC"?"Brak pomiaru":label==="Minimalny zapas"?"Niepotwierdzony próg":label==="Przedział miniony"?"Brak zapisu":"Brak wyliczeń";
    return '<div class="slot-number '+tone+'" aria-label="'+esc(label+': '+(known?num(n)+'%':'brak danych'))+'"><b>'+this.historyValue(historyKey,known?num(n):reason,label)+'</b>'+(known?'%':'')+'</div>';
  }
  slotDateKey(value){return new Intl.DateTimeFormat("sv-SE",{timeZone:"Europe/Warsaw",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date(value));}
  tariffPlanWindow(now=Date.now()){
    // Civil boundaries are unambiguous in Warsaw at midnight and 07:00.
    // Recompute the offset per boundary; adding 24 hours breaks DST nights.
    const today=this.slotDateKey(now),midday=Date.parse(today+"T12:00:00Z");
    const local=new Intl.DateTimeFormat("sv-SE",{timeZone:"Europe/Warsaw",year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",second:"2-digit",hourCycle:"h23"});
    const wall=(d,h)=>{
      const target=midday+86400000*d+(h-12)*3600000;
      let stamp=target;
      // Match the complete local date and hour, not just the hour modulo 24.
      for(let i=0;i<3;i++){
        const parts=Object.fromEntries(local.formatToParts(stamp).map(p=>[p.type,p.value]));
        const observed=Date.UTC(+parts.year,+parts.month-1,+parts.day,+parts.hour,+parts.minute,+parts.second);
        stamp+=target-observed;
      }
      return stamp;
    };
    const early=now<wall(0,7);
    return {today,start:wall(0,0),end:wall(early?0:1,7)};
  }
  tariffImportZone(calendar,now){
    // Use the operator's current dated interval, not TOU permissions or the
    // time-of-day alone (weekends, holidays and meter clock can differ).
    if(calendar?.valid===false||calendar?.within_validity===false||calendar?.preview_only===true||calendar?.runtime_allowed===false)return "strefa niepotwierdzona";
    const contains=row=>{
      const a=updateTimestamp(row?.start),b=updateTimestamp(row?.end);
      return a!==null&&b!==null&&a<=now&&now<b&&row?.within_validity!==false;
    };
    const rows=Array.isArray(calendar?.today)?calendar.today.filter(contains):[];
    const row=contains(calendar?.current_interval)?calendar.current_interval:rows.length===1?rows[0]:null;
    if(!row)return "strefa niepotwierdzona";
    if(row.zone==="flat")return "strefa całodobowa";
    const tier=row.tier;
    if(!Number.isInteger(tier)||tier<0)return "strefa niepotwierdzona";
    const label=this.tariffZone(row);
    return (tier===0?"tania strefa":"droga strefa")+(label==="Niepotwierdzona strefa"?"":" · "+label.toLocaleLowerCase("pl-PL"));
  }
  tariffChargingWindow(calendar,now){
    if(!this.snapshotFresh())return {text:"Brak aktualnego odczytu kalendarza"};
    if(calendar?.valid===false||calendar?.within_validity===false||calendar?.preview_only===true||calendar?.runtime_allowed===false)
      return {text:"Taryfa niepotwierdzona – brak zgody na ładowanie"};
    const unique=new Map();
    for(const row of [calendar?.current_interval,...["yesterday","today","tomorrow"].flatMap(key=>Array.isArray(calendar?.[key])?calendar[key]:[])]){
      const start=updateTimestamp(row?.start),end=updateTimestamp(row?.end);
      if(start===null||end===null||end<=start||end<=now||row.within_validity===false||typeof row.grid_charge_allowed!=="boolean")continue;
      const key=start+":"+end;
      const previous=unique.get(key);
      if(previous&&previous.allowed!==row.grid_charge_allowed)return {text:"Rozbieżne przedziały taryfy"};
      unique.set(key,{start,end,allowed:row.grid_charge_allowed});
    }
    const rows=[...unique.values()].sort((a,b)=>a.start-b.start);
    if(rows.some((row,index)=>index>0&&row.start<rows[index-1].end))return {text:"Rozbieżne przedziały taryfy"};
    const currentInterval=calendar.current_interval??(Array.isArray(calendar.today)?calendar.today.find(row=>updateTimestamp(row.start)<=now&&updateTimestamp(row.end)>now):null);
    if(currentInterval?.zone==="flat"&&currentInterval.within_validity!==false&&currentInterval.grid_charge_allowed===true&&
      updateTimestamp(currentInterval.start)<=now&&updateTimestamp(currentInterval.end)>now)
      return {text:"Całodobowo – taryfa płaska",current:true};
    const first=rows.findIndex(row=>row.allowed);
    if(first<0)return {text:"Brak dozwolonego okna w dostępnym kalendarzu"};
    const window={...rows[first]};
    let i=first+1;
    for(;i<rows.length&&rows[i].allowed&&rows[i].start===window.end;i++)window.end=rows[i].end;
    const current=window.start<=now;
    // A window that runs beyond the published two-day horizon must not be
    // presented as definitely ending at the horizon boundary.
    const knownEnd=rows[i]?.start===window.end&&rows[i].allowed===false;
    return {text:(current?"Teraz · ":"Od "+time(window.start)+" · ")+(knownEnd?"do ":"co najmniej do ")+time(window.end),current};
  }

  tariffCockpitHtml(calendar,now,ctrl){
    // Separate actual tariff, permission and the engine's target.
    const zone=this.snapshotFresh()?this.tariffImportZone(calendar,now):"Brak aktualnego odczytu strefy";
    const currentZone=zone.charAt(0).toUpperCase()+zone.slice(1);
    const window=this.tariffChargingWindow(calendar,now);
    const target=this.snapshotFresh()?soc(ctrl.target_soc):null,deadline=updateTimestamp(ctrl.target_deadline);
    const targetHtml=target===null?"Brak aktualnego celu EMS":this.historyValue("selected_soc",num(target)+"%","Najbliższy cel EMS");
    const goalTime=target===null?"Oczekiwanie na plan":deadline===null?"Termin celu niedostępny":"Na "+this.historyValue("selected_soc_deadline",esc(time(ctrl.target_deadline)),"Termin celu EMS");
    const tile=(label,value,detail,tone)=>'<div class="tn-kpi '+tone+'"><span>'+label+'</span><b>'+value+'</b>'+(detail?'<small>'+detail+'</small>':"")+'</div>';
    return '<div class="tn-cockpit" aria-label="Bieżąca taryfa i plan">'+
      tile("Aktualna strefa",esc(currentZone),"",zone.startsWith("tania")?"low":zone.startsWith("droga")?"high":"")+
      tile("Dozwolone okno taryfy",esc(window.text),"",window.current?"low":"")+
      tile("Najbliższy cel EMS",targetHtml,goalTime,"target")+'</div>';
  }
  tariffLiveImportHtml(calendar,now,level){
    const inputs=this.payload?.data?.inputs,options=this.payload?.options||{},source=this.payload?.sources||{};
    // Prefer the floor used by the control snapshot, not a forecast target
    // or an unconfirmed editable value. The backend may hold a higher floor
    // until the inverter confirms a setting.
    const floor=soc(inputs?.effective_min_soc_percent??options.effective_min_soc_percent);
    const reached=level!==null&&floor!==null&&floor>=5&&floor<=90&&level<=floor;
    const reserve=reached?'<div class="tn-live-info" data-tariff-reserve="true">'+
      (level<floor?"SoC poniżej dolnego progu EMS: ":"Magazyn osiągnął dolny próg SoC: ")+
      this.historyValue("min_soc_percent",num(floor,2)+"%","Dolny próg SoC EMS")+'.</div>':"";
    // In Zero Export To CT the utility meter is CT; the separate GRID port
    // excludes bypass loads. Never infer import from idle battery or a plan.
    const grid=this.topologyKw("grid_power");
    const ct=options.topology==="load_with_external_ct";
    const entity=ct?source.ct_grid_power:source.grid_power;
    const magnitude=Math.abs(grid),reading=magnitude>0&&magnitude<.05?num(magnitude*1000,1)+" W":num(magnitude)+" kW";
    const value=grid===null?"":this.entityHistoryValue(entity,esc(reading),"Pomiar mocy z sieci");
    const zone=esc(this.tariffImportZone(calendar,now));
    const boundary=ct?"całe przyłącze":"cała instalacja";
    const message=grid>0?"Pobór z sieci ("+boundary+"): "+value+" ("+zone+").":
      grid===null?"Brak potwierdzonego pomiaru poboru z sieci.":grid<0?"Oddawanie do sieci: "+value+".":"Brak poboru z sieci.";
    return {reached,html:reserve+(message?'<div class="tn-live-info" data-tariff-grid="'+(grid>0?"import":grid<0?"export":grid===0?"zero":"unknown")+'">'+message+'</div>':"")+'<div class="legend" data-grid-scope>'+
      (ct?"Pomiar obejmuje całe przyłącze, także odbiorniki między GRID i CT.":"Pomiar obejmuje całą instalację.")+
      ' Sam pobór z sieci nie oznacza ładowania magazynu.</div>'};
  }
  tariffTimelineHtml(calendar,window){
    const {start,end}=window, now=Date.now(),data=this.payload?.data??{},plan=data.plan??{};
    const clock=new Intl.DateTimeFormat("pl-PL",{timeZone:"Europe/Warsaw",hour:"2-digit",minute:"2-digit",hourCycle:"h23"});
    const fmt=t=>clock.format(t), source=this.payload?.sources??{},fresh=this.snapshotFresh();
    const level=soc(this.measurement("soc")),power=this.kw("battery_power");
    const live=this.tariffLiveImportHtml(calendar,now,level);
    const visible=t=>Number.isFinite(t)&&t>=start&&t<=end;
    const samples=(Array.isArray(plan.soc_trace)?plan.soc_trace:[])
      .map(row=>({at:updateTimestamp(row?.at),v:soc(row?.soc),gap:row?.gap_before===true,charge:row?.charge_before}))
      .filter(p=>p.at!==null&&visible(p.at)&&p.at<=now);
    // Duplicate Recorder timestamps follow the last reported state.
    const history=[...new Map(samples.map(p=>[p.at,p])).values()].sort((a,b)=>a.at-b.at);
    const actual=history.at(-1)?.at===now?
      [...history.slice(0,-1),{...history.at(-1),v:level??history.at(-1).v}]:[...history,{at:now,v:level}];
    const byTime=new Map(actual.map(p=>[p.at,p]));
    const forecast=[],flow=[],series=Array.isArray(plan.rows)?plan.rows:[];
    const key=i=>i%2?"chart_"+i+"_soc_percent":"forecast_"+(i/2)+"_soc_percent";
    const generated=updateTimestamp(plan.generated_at);
    // Each simulated value belongs at its true end. Missing or truncated
    // intervals must never become a fabricated 07:00 reading or a target.
    if(fresh&&plan.quality==="valid"&&generated!==null&&generated<=now&&now-generated<=300000){
      for(const [i,row] of series.slice(0,96).entries()){
        const begin=updateTimestamp(row?.timestamp),duration=numeric(row?.duration_h);
        // A legacy first row may retain the original bucket timestamp even
        // when only the remaining duration from generation was simulated.
        const until=row?.end!=null?updateTimestamp(row.end):(begin!==null&&duration>0?
          Math.max(begin,generated)+Math.round(duration*3600000):null);
        if(begin===null||until===null||until<=now||until>end||until<=begin||until-begin>3600000)continue;
        const prior=forecast.at(-1),a=Math.max(now,begin),v=soc(row.soc_percent);
        if(prior&&prior.at>a)continue;
        const gap=(prior?.at??now)!==a;
        const point={at:until,v,i,gap};
        forecast.push(point);
        const from=gap?null:(prior??actual.at(-1));
        const grid=numeric(row.grid_charge_kw),pv=numeric(row.pv_charge_kw),out=numeric(row.battery_discharge_kw);
        let action="Brak prognozy",dir=0;
        if(v!==null&&from?.v!=null){
          if(out>0.01){action="Dom korzysta z magazynu";dir=-1;}
          else if(grid>0.01||pv>0.01){
            action=grid>0.01&&pv>0.01?"Ładowanie z PV + sieć":grid>0.01?"Ładowanie z sieci":"Ładowanie z PV";dir=1;
          }else if(v>from.v+.1){action="Ładowanie";dir=1;}
          else if(v<from.v-.1){action="Rozładowanie";dir=-1;}
          else action=grid===0&&pv===0&&out===0?"Magazyn odpoczywa":"Poziom bez zmian";
        }
        const last=flow.at(-1);
        if(last&&last.to.at===a&&last.action===action&&!gap)last.to=point;
        else flow.push({a,from,to:point,action,dir});
      }
    }
    const final=forecast.find(p=>p.at===end);
    const percent=(p,big=false)=>{
      if(p?.v==null){
        const reason=p===actual.at(-1)?"Brak pomiaru SoC":"Brak prognozy";
        return big?'<small class="tn-missing">'+reason+'</small>':reason;
      }
      const val=num(p.v,big?0:1)+(big?"<small>%</small>":"%");
      const label=(p.i==null?"Pomiar":"Prognoza")+" o "+fmt(p.at)+", "+num(p.v)+"%";
      return p.i==null?this.entityHistoryValue(source.soc,val,label):this.historyValue(key(p.i),val,label);
    };
    const bands=[];
    for(const day of ["yesterday","today","tomorrow"]){
      const list=calendar[day];
      if(!Array.isArray(list))continue;
      for(const [i,row] of list.slice(0,48).entries()){
        const a=updateTimestamp(row?.start),b=updateTimestamp(row?.end);
        if(a===null||b===null||a>=end||b<=start||b<=a)continue;
        const zone=this.tariffZone(row);
        const confirmed=row.within_validity!==false&&calendar.valid!==false&&calendar.within_validity!==false&&calendar.preview_only!==true&&calendar.runtime_allowed!==false;
        const cheap=confirmed&&Number.isInteger(row.tier)&&row.tier===0;
        const peak=confirmed&&Number.isInteger(row.tier)&&row.tier>0;
        const name=!confirmed?"Strefa niepotwierdzona":row.zone==="flat"?"Całodobowa":cheap?"Tania strefa":peak?"Droga strefa":zone;
        const previous=bands.at(-1);
        if(previous&&previous.b===a&&previous.name===name)previous.b=Math.min(end,b);
        else bands.push({a:Math.max(start,a),b:Math.min(end,b),name,tone:row.zone==="flat"?"":cheap?"low":peak?"high":"",id:"calendar_"+day+"_"+i+"_zone"});
      }
    }
    const events=[];
    const chargingLabel=code=>({__proto__:null,
      pv:"Ładowanie z PV",
      grid_allowed:"Ładowanie z sieci (dozwolona strefa)",
      grid_forbidden:"Ładowanie z sieci (zabroniona strefa)",
      mixed_allowed:"Ładowanie z PV + sieć (dozwolona strefa)",
      mixed_forbidden:"Ładowanie z PV + sieć (zabroniona strefa)"
    })[code]??"Ładowanie – źródło nieustalone";
    // SoC changes alone do not prove which source supplied the battery.
    // Split at tariff changes, midnight and reversals. Keep holes visible.
    const cuts=new Set(bands.flatMap(b=>[b.a,b.b]));
    let prev=null;
    for(const p of actual){
      const interval=prev?p.at-prev.at:0;
      if(prev&&prev.v!==null&&p.v!==null&&!p.gap&&interval>0&&interval<=1800000){
        const d=Math.sign(p.v-prev.v),last=events.at(-1);
        // Only the Recorder interval ending at p may supply its origin.
        // The current Grid Charge setting and forecast never fill past gaps.
        const action=d>0?chargingLabel(p.charge):undefined;
        if(last&&last.to===prev&&(!d||!last.dir||last.action===action)&&!cuts.has(prev.at)&&fmt(prev.at)!=="00:00"&&(!d||!last.dir||last.dir===d)){
          last.to=p;last.dir=d||last.dir;if(d)last.action=action;
        }else events.push({a:prev.at,from:prev,to:p,dir:d,action});
      }
      prev=p;
    }
    const readable=e=>e.dir>0?"Ładowanie – źródło nieustalone":e.dir<0?"Rozładowanie":"Poziom bez zmian";
    const event=e=>{
      const hours=this.tariffSlotHours({start:new Date(e.a).toISOString(),end:new Date(e.to.at).toISOString()}).replace("–24:00","–00:00");
      const label=e.action??readable(e),arrow=e.dir>0?"↑":e.dir<0?"↓":"–";
      return '<div class="tn-row"><time>'+esc(hours)+'</time><span><b class="'+(e.dir>0?'plus':e.dir<0?'minus':'')+'">'+arrow+'</b>'+label+'</span><strong>'+
        (e.from?.v!=null&&e.from.v!==e.to.v?percent(e.from)+' → ':'')+percent(e.to)+'</strong></div>';
    };
    const historyGap=events.length&&(events[0].a>start||events.at(-1).to.at<now||events.some((e,i)=>i>0&&events[i-1].to.at!==e.a));
    // Keep every historical and projected period visible in time order.
    // Live status re-renders must not hide any of the timeline rows.
    const list=(items,missing)=>items.length?items.map(event).join(""):'<p class="legend">'+missing+'</p>';
    const ctrl=data.control??{},gridOn=ctrl.grid_charge_enabled===true&&this.measurement("current_a")>0;
    const gridIn=this.kw("grid_port_power")??this.kw("grid_power"),pv=numeric(data.pv_observation?.actual_kw);
    const charging=power!==null&&power<0,discharging=power!==null&&power>0;
    const viaGrid=charging&&gridOn&&gridIn>0&&pv===0&&data.inputs?.telemetry_valid===true;
    const title=power===null?"Brak pomiaru mocy magazynu":charging?(viaGrid?"Ładowanie z sieci":"Magazyn się ładuje"):discharging?"Magazyn się rozładowuje":"Magazyn odpoczywa";
    const watts=power===null||power===0?"":" · "+this.entityHistoryValue(source.battery_power,num(Math.abs(power),2)+" kW","Moc magazynu");
    const first=flow[0],target=soc(ctrl.target_soc);
    let note=!fresh?"Czekam na aktualne pomiary.":final?.v==null?"Brak prognozy na 07:00.":"O 07:00 magazyn powinien mieć "+percent(final)+".";
    if(charging&&first?.a===now&&first.dir>0&&first.to.at<end&&flow[1]?.a===first.to.at&&flow[1].dir<=0&&flow[1].from?.v!=null&&flow[1].to.v!==null)
      note="Według planu ładowanie potrwa do "+fmt(first.to.at)+". Wtedy magazyn osiągnie "+percent(first.to)+".";
    else if(!live.reached&&level!==null&&target!==null&&level>=target&&power===0)
      note="Cel ładowania został osiągnięty. "+note;
    const nextGrid=flow.find(f=>f.a>now&&(f.action==="Ładowanie z sieci"||f.action==="Ładowanie z PV + sieć"));
    if(nextGrid&&!charging)note="Planowane ładowanie z sieci od "+fmt(nextGrid.a)+". "+note;
    if(this.payload?.mode==="shadow"&&fresh&&forecast.length)note="Symulacja (obserwacja): "+note;
    const x=t=>100*(t-start)/(end-start),y=v=>100-v;
    const path=(points,kind)=>{
      let last=null,line="";
      for(const p of points){
        if(p.v===null){last=null;continue;}
        const join=last&&!p.gap&&p.at-last.at<=(kind==="measured"?1800000:3600000);
        line+=(join?"L":"M")+x(p.at).toFixed(4)+" "+y(p.v).toFixed(2)+" ";
        last=p;
      }
      return line?'<path class="'+kind+'" vector-effect="non-scaling-stroke" d="'+line+'"/>':"";
    };
    const current=x(now),tick=(p,tone,align)=>'<div class="tn-point '+tone+' '+align+'" style="left:'+x(p.at)+'%;top:'+y(p.v)+'%">'+percent(p)+'</div>';
    const floor=soc(data.inputs?.effective_min_soc_percent??this.payload?.options?.effective_min_soc_percent);
    const reserveLine=fresh&&floor!==null&&floor>=5&&floor<=90?'<line class="tn-reserve-line" x1="0" x2="100" y1="'+y(floor)+'" y2="'+y(floor)+'" vector-effect="non-scaling-stroke"/>':"";
    const marked=[current,0,100];
    let labels="";
    // Mark first/lowest measured level, next planned milestone and final
    // level, not every transition competing for space on the phone.
    const low=history.reduce((best,p)=>p.v!==null&&(!best||p.v<best.v)?p:best,null);
    for(const p of [byTime.get(start),low,flow[0]?.to,final]){
      if(p?.v==null)continue;
      const pos=x(p.at),edge=pos===0||pos===100;
      if(Math.abs(pos-current)<6||(!edge&&marked.some(m=>Math.abs(pos-m)<8)))continue;
      marked.push(pos);
      labels+=tick(p,(p.i==null?"":"pred ")+(p.v>=92?"under ":p.v>=20&&p.v<50?"trough ":"")+(edge?"":"secondary "),pos===0?"left":pos===100?"right":"");
    }
    const bandHtml=bands.map(b=>{
      const width=x(b.b)-x(b.a);
      return '<div class="tn-band '+b.tone+'" style="left:'+x(b.a)+'%;width:'+width+'%">'+(width>11?'<span>'+this.historyValue(b.id,esc(b.name),"Strefa taryfy")+'</span>':"")+'</div>';
    }).join("");
    const ticks=[start,end,...bands.map(b=>b.a),...actual.filter(p=>fmt(p.at)==="00:00").map(p=>p.at)];
    for(let t=start+7200000;t<end;t+=7200000)ticks.push(t);
    const placed=[],axis=[];
    for(const t of ticks){
      const pos=x(t);
      if(placed.some(p=>Math.abs(p-pos)<6))continue;
      placed.push(pos);
      axis.push('<time class="'+(pos===0?'left':pos===100?'right':placed.length>4?'secondary':'')+'" style="left:'+pos+'%">'+fmt(t)+'</time>');
    }
    const date=t=>new Intl.DateTimeFormat("pl-PL",{timeZone:"Europe/Warsaw",day:"numeric",month:"short"}).format(t);
    const glyph=charging?"M34 7 21 24H29L26 35 40 18H32Z":discharging?"M30 10v21m-8-8 8 8 8-8":"M21 21h18";
    const battery='<svg class="tn-battery" viewBox="0 0 68 42" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round"><rect x="2" y="3" width="57" height="36" rx="7"/><path d="M65 16v10"/><rect x="6" y="8" width="'+(level??0)*.49+'" height="26" fill="currentColor" opacity=".22" stroke="none" rx="3"/><path d="'+glyph+'" fill="'+(charging?'currentColor':'none')+'"/></svg>';
    return '<div class="tn-wrap"><div class="tn-head '+(discharging?'out':'')+'">'+battery+
      '<div class="tn-status"><span>● &nbsp;Teraz · '+fmt(now)+'</span><h3>'+title+watts+'</h3>'+live.html+'<div>'+note+'</div></div>'+
      '<div class="tn-nums"><span>Teraz<strong>'+percent(actual.at(-1),true)+'</strong></span><i>→</i><span>Prognoza na 07:00<strong>'+percent(final,true)+'</strong></span></div></div>'+
      this.tariffCockpitHtml(calendar,now,ctrl)+
      '<div class="tn-chart"><div class="tn-key"><h3>Poziom naładowania</h3><div><span class="measured-key">Pomiar</span>'+(forecast.length?'<span class="predicted-key">Prognoza</span>':"")+(reserveLine?'<span class="reserve-key">Rezerwa '+this.historyValue("min_soc_percent",num(floor)+"%","Rezerwa EMS")+'</span>':"")+'</div></div>'+
      '<p class="legend" data-plan-scope>Wykres i sekcja „Co było” pokazują poziom naładowania (SoC) oraz ładowanie i rozładowanie magazynu, a nie pobór całej instalacji.</p>'+
      '<div class="tn-plot">'+bandHtml+[0,25,50,75,100].map(v=>'<div class="tn-grid" style="top:'+y(v)+'%"><span>'+v+'%</span></div>').join("")+
      '<svg viewBox="0 0 100 100" preserveAspectRatio="none" role="img" aria-label="Poziom naładowania od '+date(start)+' do '+date(end)+'">'+reserveLine+path(actual,"measured")+(forecast.length?path([actual.at(-1),...forecast],"predicted"):"")+'</svg>'+
      axis.join("")+labels+'<div class="tn-now" style="left:'+current+'%"></div><span class="tn-clock" style="--at:'+current+'%">Teraz · '+fmt(now)+'</span>'+
      (level!==null?tick(actual.at(-1),"live "+(level>13?"under":""),current<8?"left":current>92?"right":""):"")+'</div></div>'+
      '<div class="tn-story"><div><h3>Co było</h3>'+list(events,"Brak historii naładowania dla tego okresu.")+(historyGap?'<p class="legend">Niepełna historia SoC w wyświetlanym okresie.</p>':'')+
      '</div><div><h3>Co dalej</h3>'+list(flow,"Brak aktualnej prognozy pracy magazynu.")+'</div></div></div>';
  }
  tariffPlanRows(rows,window){
    return rows.filter(row=>{
      const start=updateTimestamp(row?.start),end=updateTimestamp(row?.end);
      return start!==null&&end!==null&&end>start&&start<window.end&&this.slotDateKey(end-1)>=window.today;
    });
  }
  simulationToday(){
    return new Intl.DateTimeFormat("sv-SE",{timeZone:this._hass?.config?.time_zone||"Europe/Warsaw"}).format(new Date(Date.now()));
  }
  simulationDatesError({start_date:a,end_date:b}){
    if(![a,b].every(x=>/^\d{4}-\d{2}-\d{2}$/.test(x)&&Number.isFinite(Date.parse(x))&&new Date(x).toISOString().startsWith(x)))return "Wybierz obie daty.";
    if(a>b)return "Data początkowa nie może być późniejsza niż końcowa.";
    if(b>this.simulationToday())return "Wybierz daty najpóźniej do dziś.";
    return Date.parse(b)-Date.parse(a)>=31*86400000?"Wybierz najwyżej 31 dni.":"";
  }
  simulationSlots(d){
    return Array.from({length:6},(_,i)=>{
      const time=d["t"+i],mode=d["m"+i],soc=d["s"+i],amps=d["a"+i];
      const fail=msg=>{throw Error("Slot "+(i+1)+". "+msg);};
      if(!/^([01]\d|2[0-3]):[0-5]\d$/.test(time)||(!i&&time!=="00:00"))fail("Sprawdź godzinę rozpoczęcia.");
      if(i&&time<=d["t"+(i-1)])fail("Wybierz późniejszą godzinę.");
      if(!["charge","discharge"].includes(mode))fail("Wybierz tryb.");
      if(!/^\d+$/.test(soc)||+soc>100)fail("Podaj poziom naładowania od 0 do 100%.");
      if(mode==="charge"&&(!/^\d+$/.test(amps)||+amps>1000))fail("Podaj maksymalny prąd od 0 do 1000 A.");
      return {time,mode,soc:+soc,...(mode==="charge"?{grid_current_a:+amps}:{})};
    });
  }
  savingsHtml(){
    const key=this.payload?.entry_id?"deye-ems:simulation:"+this.payload.entry_id:"";
    const scope=JSON.stringify([key,this.costInputs,this.payload?.options?.tariff_profile,this.payload?.options?.topology,this.payload?.data?.inputs?.inverter_work_mode,this.payload?.sources?.grid_power,this.payload?.sources?.ct_grid_power,Math.floor(Date.now()/3600000)]);
    if(this.simScope!==scope){
      this.simDrafts??=new Map();
      if(this.simKey!==key){
        const load=k=>{try{const v=key&&JSON.parse(window.localStorage.getItem(k));return v&&typeof v==="object"&&!Array.isArray(v)?v:null;}catch{return null;}};
        const today=this.simulationToday();
        const stored=load(key+":dates");
        const applied=stored&&!this.simulationDatesError(stored)?stored:{start_date:today,end_date:today};
        this.simState=this.simDrafts.get(key)||{draft:load(key)||{},dates:applied,applied,note:"",dateNote:""};
        this.simDrafts.set(key,this.simState);
      }
      const interrupted=this.simBusy&&this.simKey===key;
      this.simKey=key;this.simScope=scope;this.simText="";this.simBusy=false;this.simSeq=(this.simSeq||0)+1;
      this.simFeedback=interrupted?{level:"warning",text:"Dane instalacji się zmieniły. Uruchom obliczenia ponownie."}:null;
    }
    const {draft:d,dates,note,dateNote}=this.simState;
    const select=(id,items)=>'<select required name="'+id+'">'+items.map(([v,label])=>'<option value="'+v+'" '+(String(v)===d[id]?'selected':'')+'>'+label+'</option>').join("")+'</select>';
    const field=(id,type,attrs)=>'<input type="'+type+'" name="'+id+'" value="'+esc(id==="t0"?"00:00":d[id]??"")+'" '+attrs+'>';
    return '<section aria-label="Oszczędności dzięki EMS"><h2>Oszczędności dzięki EMS</h2>'+
      '<p>Porównaj koszt energii pobranej z sieci podczas pracy EMS z kosztem przy stałym harmonogramie. Bez opłat stałych i rozliczenia sprzedaży energii.</p>'+
      '<button type="button" data-sim-toggle>'+ (this.simOpen?"Zwiń symulację":"Ustaw symulację TOU")+'</button>'+
      (this.simOpen?'<form novalidate id="simulation-form"><p class="legend">Ustaw własny harmonogram. Symulacja nie zmieni ustawień falownika.</p>'+
      Array.from({length:6},(_,i)=>'<fieldset style="min-width:0;display:grid;gap:8px;grid-template-columns:repeat(auto-fit,minmax(min(100%,140px),1fr))"><legend>Slot '+(i+1)+'</legend><label>Od '+field("t"+i,"time",i?"required":"readonly")+'</label><label>Sieć '+select("m"+i,[["","Wybierz"],["charge","Ładowanie"],["discharge","Bez ładowania"]])+'</label><label>Cel / rezerwa magazynu (%) '+field("s"+i,"number","required min=0 max=100")+'</label><label>Maks. prąd z sieci (A) '+field("a"+i,"number","min=0 max=1000 step=1 "+(d["m"+i]==="charge"?"required":"disabled"))+'</label></fieldset>').join("")+
      '<p><button type="button" data-save-simulation>Zapisz parametry symulacji</button></p><p role="status" data-sim-note>'+esc(note)+'</p>'+
      '<p>Obie daty włącznie. Dzisiaj liczą się zakończone godziny. Maksymalnie 31 dni.</p>'+
      [["start_date","Od"],["end_date","Do"]].map(([k,label])=>'<label>'+label+' <input style="max-width:100%;box-sizing:border-box" name="'+k+'" type="date" max="'+this.simulationToday()+'" value="'+esc(dates[k]??"")+'"></label>').join("")+
      '<button type="button" data-apply-dates>Zastosuj</button><p role="status" data-date-note>'+esc(dateNote)+'</p>'+
      '<p><button type="submit" '+(this.simBusy?"disabled":"")+'>'+(this.simBusy?"Obliczanie…":"Oblicz oszczędności")+'</button></p>'+
      this.simulationStatusHtml()+
      '<p>Wynik jest szacunkiem dla wpisanego harmonogramu.</p><h3>Wynik porównania</h3><p data-result role="status" style="white-space:pre-line;overflow-wrap:anywhere">'+esc(this.simText)+'</p></form>':"")+'</section>';
  }
  simulationStatusHtml(){
    const state=this.simFeedback;
    return '<div data-sim-feedback role="status" aria-live="polite"'+(state?' class="notice" data-severity="'+state.level+'"':' hidden')+'>'+
      (state?this.noticeSeverityLabel(state.level)+esc(state.text):"")+'</div>';
  }
  simulationStatus(level,text){
    this.simFeedback=text?{level,text}:null;
    const node=this.shadowRoot.getElementById("simulation-form")?.querySelector("[data-sim-feedback]");
    if(node){node.hidden=!text;node.className=text?"notice":"";node.setAttribute?.("data-severity",level);node.innerHTML=text?this.noticeSeverityLabel(level)+esc(text):"";}
  }
  simulationResultText(r){
    const n=(v,d=2)=>Number.isFinite(v)?v.toLocaleString("pl-PL",{minimumFractionDigits:d,maximumFractionDigits:d}):"brak danych";
    const date=t=>new Date(t*1000).toLocaleString("pl-PL",{timeZone:this._hass?.config?.time_zone||"Europe/Warsaw",year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit"});
    const coverage=[];
    if(Number.isInteger(r.expected_hours)&&Number.isInteger(r.included_hours)){
      coverage.push("Wybrany okres: "+r.expected_hours+" godz. · Uwzględniono: "+r.included_hours+" godz. · Pominięto: "+r.excluded_hours+" godz.");
      const reasons=r.excluded_reasons||{};
      const labels={mode:"sterowanie EMS niepotwierdzone",telemetry:"niepoprawne lub brakujące pomiary EMS",soc:"nieprawidłowy lub brakujący poziom magazynu",measurements:"brak lub niespójność danych o energii"};
      const omitted=Object.entries(labels).filter(([k])=>reasons[k]>0).map(([k,v])=>v+": "+reasons[k]+" godz.");
      if(omitted.length)coverage.push("Pominięto: "+omitted.join("; ")+".");
      if(r.included_hours===0)return [date(r.start)+" – "+date(r.end)+" · "+r.tariff,...coverage,
        "Nie ma pełnych godzin z poprawnymi danymi i włączonym sterowaniem EMS."].join("\n");
    }
    if(!Number.isFinite(r.actual_adjusted)||!Number.isFinite(r.model_adjusted))return "Nie można porównać kosztów przy tej samej ilości energii. Odśwież EMS i spróbuj ponownie.";
    const ems=r.ems_active_verified===true?"EMS":"pomiar rzeczywisty";
    const lines=[date(r.start)+" – "+date(r.end)+" · "+r.tariff,...coverage,
      (r.import_estimated?"Koszt rzeczywisty (szacunek z "+r.import_boundary+")":r.ems_active_verified===true?"Koszt z EMS":"Koszt rzeczywisty")+": "+n(r.actual)+" zł ("+n(r.measured)+" kWh z sieci)",
      "Koszt ze stałym TOU: "+n(r.model)+" zł ("+n(r.estimated)+" kWh z sieci)"];
    if(r.segment_count>1){
      lines.push("Porównano "+r.segment_count+" ciągłych okresów. Każdy zaczyna się od rzeczywistego poziomu magazynu.",
        "Aby oba warianty kończyły z równym zapasem energii, doliczono łącznie: EMS "+n(r.replacement_ems_cost)+" zł, stałe TOU "+n(r.replacement_tou_cost)+" zł.");
    }else{
      if(r.compared_start!==undefined&&(r.compared_start!==r.start||r.compared_end!==r.end))
        lines.push("Uwzględniony okres: "+date(r.compared_start)+" – "+date(r.compared_end)+".");
      lines.push("Magazyn na początku: "+n(r.initial,1)+"% w obu wariantach.",
        "Magazyn na końcu: EMS "+n(r.final,1)+"% ("+n(r.actual_stored_kwh)+" kWh), stałe TOU "+n(r.simulated,1)+"% ("+n(r.simulated_stored_kwh)+" kWh).");
      if(r.replacement_side){
        const side=r.replacement_side==="tou"?"ze stałym TOU":"rzeczywistym";
        lines.push("W wariancie "+side+" zostało o "+n(Math.abs(r.gap))+" kWh mniej energii. Żeby porównać oba warianty uczciwie, doliczamy koszt uzupełnienia tej różnicy do wariantu z mniejszym zapasem.",
          "Uzupełnienie energii: "+n(r.replacement_kwh)+" kWh z sieci (ze stratami ładowania) × "+n(r.replacement_rate,5)+" zł/kWh ("+(r.tariff==="G11"?"stawka całodobowa":"tania strefa")+" · "+r.replacement_year+") = "+n(r.replacement_cost)+" zł.");
      }else lines.push("Oba warianty zostawiły tyle samo energii. Nie trzeba nic doliczać.");
    }
    lines.push("Koszty po wyrównaniu: "+ems+" "+n(r.actual_adjusted)+" zł, stałe TOU "+n(r.model_adjusted)+" zł.");
    const delta=r.difference,valid=Number.isFinite(r.savings)&&r.ems_active_verified===true;
    if(Number.isFinite(delta)){
      if(Math.abs(delta)>=.005)lines.push("Różnica po wyrównaniu: "+n(Math.max(r.actual_adjusted,r.model_adjusted))+" zł − "+n(Math.min(r.actual_adjusted,r.model_adjusted))+" zł = "+n(Math.abs(delta))+" zł.");
      if(Math.abs(delta)<.005)lines.push("Wynik: brak różnicy kosztów.");
      else if(valid)lines.push(delta>0?"Szacowana oszczędność dzięki EMS: "+n(delta)+" zł.":"Szacowana oszczędność przy stałym TOU: "+n(-delta)+" zł.");
      else lines.push("Szacowana różnica: "+n(Math.abs(delta))+" zł na korzyść "+(delta>0?(r.ems_active_verified===true?"EMS":"rzeczywistego zużycia"):"stałego TOU")+".");
    }
    if(r.soc_history_source)lines.push(r.soc_history_estimated?"SoC z historii falownika Deye. Brak dokładnego odczytu zastąpiono średnią ze statystyk Recorder.":"SoC początkowy i końcowy z historii falownika Deye.");
    if(r.import_estimated)lines.push("Pobór z sieci jest szacowany na podstawie mocy, nie z licznika energii.");
    if(r.ems_active_verified!==true)lines.push("Nie potwierdzono pracy EMS przez cały okres. To nie jest potwierdzona oszczędność dzięki EMS.");
    else lines.push("Wynik dotyczy tylko uwzględnionych godzin. Stałe TOU to symulacja według obecnych ustawień.");
    return lines.join("\n");
  }
  bindSavings(){
    this.shadowRoot.querySelector("[data-sim-toggle]")?.addEventListener("click",()=>{this.simOpen=!this.simOpen;this.render();});
    const form=this.shadowRoot.getElementById("simulation-form");
    if(!form)return;
    const st=this.simState,key=this.simKey,scope=this.simScope;
    const note=(msg,date=false)=>{
      st[date?"dateNote":"note"]=msg;
      form.querySelector(date?"[data-date-note]":"[data-sim-note]").textContent=msg;
    };
    const read=()=>{
      const d={};
      for(let i=0;i<6;i++){
        for(const k of ["t","m","s","a"])d[k+i]=form.elements[k+i].value;
        form.elements["a"+i].disabled=d["m"+i]!=="charge";
      }
      st.draft=d;st.dates={start_date:form.elements.start_date.value,end_date:form.elements.end_date.value};
    };
    form.oninput=form.onchange=e=>{
      read();note("",e.target.name.startsWith("start_date")||e.target.name.startsWith("end_date"));this.simText="";form.querySelector("[data-result]").textContent="";
      if(this.simBusy)this.simulationStatus("info","Parametry zostały zmienione. Poczekaj na zakończenie poprzednich obliczeń.");
      else this.simulationStatus("info","");
    };
    const save=(id,data)=>{
      if(!key||this.simKey!==key)throw Error("Nie rozpoznano instalacji.");
      try{
        const value=JSON.stringify(data);
        window.localStorage.setItem(id,value);
        if(window.localStorage.getItem(id)!==value)throw Error();
      }catch{throw Error("Nie udało się zapisać danych w przeglądarce.");}
    };
    form.querySelector("[data-save-simulation]").onclick=()=>{
      read();try{this.simulationSlots(st.draft);save(key,st.draft);note("Zapisano parametry symulacji.");}catch(err){note(err.message);}
    };
    form.querySelector("[data-apply-dates]").onclick=()=>{
      read();try{
        const error=this.simulationDatesError(st.dates);
        if(error)throw Error(error);
        st.applied={...st.dates};
        try{save(key+":dates",st.applied);note("Zastosowano daty.",true);}
        catch{note("Zastosowano daty, ale nie udało się ich zapisać w przeglądarce.",true);}
      }catch(err){note(err.message,true);}
    };
    form.onsubmit=async e=>{
      e.preventDefault();if(this.simBusy)return;
      read();const d=st.draft,range=st.dates,seq=this.simSeq;
      this.simText="";form.querySelector("[data-result]").textContent="";
      const invalid=message=>this.simulationStatus("warning",message);
      if(!key)return invalid("Nie rozpoznano instalacji.");
      let slots;
      try{slots=this.simulationSlots(d);}catch(err){return invalid(err.message);}
      const error=this.simulationDatesError(range);
      if(error||JSON.stringify(range)!==JSON.stringify(st.applied))return invalid(error||"Kliknij Zastosuj, aby potwierdzić daty.");
      const prices={},year=tariffCostYear();
      const first=Number(range.start_date.slice(0,4)),last=Number(range.end_date.slice(0,4));
      for(const y of new Set([String(first-1),String(first),String(last),String(last+1)])){
        const values=y===year?(this.costInputs??{}):(this.savedTariffCostRates(undefined,y)??this.payload?.price_catalog?.[y]?.rates??TAURON_PRICES[y]?.rates??{});
        prices[y]=Object.fromEntries(TARIFF_RATE_KEYS.filter(k=>String(values[k]??"").trim()).map(k=>[k,Number(values[k])]));
      }
      this.simBusy=true;this.simText="";this.simulationStatus("info","Pobieram pomiary z historii i obliczam oszczędności. Proszę czekać…");this.render();
      let text="",failure="",timer;
      try{
        const request=this._hass.callWS({type:"deye_ems/ems_savings",entity:this.costInputs?.entity||"",slots,...range,prices});
        const r=await Promise.race([request,new Promise((_,reject)=>{timer=setTimeout(()=>reject(Error("Obliczenia trwają zbyt długo. Spróbuj ponownie lub wybierz krótszy okres.")),45000);})]);
        text=this.simulationResultText(r);
      }catch(err){failure=err?.message||"Brakuje pomiarów potrzebnych do obliczeń.";}
      finally{clearTimeout(timer);}
      if(scope===this.simScope&&seq===this.simSeq){
        this.simBusy=false;
        if(JSON.stringify(st.draft)===JSON.stringify(d)&&JSON.stringify(st.dates)===JSON.stringify(range)){
          this.simText=text;
          this.simulationStatus(failure?"error":"success",failure||"Obliczenia zakończone.");
        }else this.simulationStatus("warning","Parametry zostały zmienione. Uruchom obliczenia ponownie.");
        const active=this.shadowRoot.getElementById("simulation-form");
        if(active){
          active.querySelector("[data-result]").textContent=this.simText;
          const button=active.querySelector("[type=submit]");button.disabled=false;button.textContent="Oblicz oszczędności";
        }
      }
    };
  }
  tariffCostsHtml(){
    const year=tariffCostYear(), tariff=this.payload?.price_catalog?.[year]??TAURON_PRICES[year];
    const scope=JSON.stringify([this.payload?.entry_id,year,tariff?.rates,this.payload?.options?.topology,this.payload?.data?.inputs?.inverter_work_mode,this.payload?.sources?.grid_power,this.payload?.sources?.ct_grid_power]);
    if(this.payload?.entry_id&&this.costScope&&scope!==this.costScope){
      this.costSeq=(this.costSeq??0)+1;this.costSignature=null;this.tariffCostBusy=false;
      this.tariffCostDraft=this.tariffCostResult=this.tariffCostEntity=this.tariffCostRatesCollapsed=undefined;
      this.tariffCostEditing=false;this.tariffCostError="";
    }
    if(this.payload?.entry_id)this.costScope=scope;
    const preset=tariff?.rates??{};
    const savedEntity=this.tariffCostEntity??this.savedTariffCostEntity();
    const savedRates=this.savedTariffCostRates();
    const draft=this.tariffCostDraft??{...(savedRates??preset),entity:savedEntity}, result=this.tariffCostResult;
    this.costInputs=draft;
    const own=TARIFF_RATE_KEYS.some(id=>draft[id]!==undefined&&draft[id]!==preset[id]&&String(draft[id]).trim()!=="");
    const ratesCollapsed=this.tariffCostRatesCollapsed??Boolean(savedRates);
    const pricing=(own?'<strong>Stawki własne · '+year+'</strong> <button type="button" data-official-rates>Przywróć automatyczne</button>':"")+
      (tariff?'<p class="legend">'+(own?"Cennik odniesienia":"Stawki automatyczne")+' · TAURON Sprzedaż poza obszarem gliwickim i TAURON Dystrybucja · 01.01–31.12.'+year+
        '. Sprawdź swoją umowę. <a href="'+esc(tariff.sale)+'" target="_blank" rel="noopener noreferrer">Sprzedaż</a> · <a href="'+esc(tariff.network)+'" target="_blank" rel="noopener noreferrer">Dystrybucja</a></p>':
        this.runtimeNoticeHtml("warning","Brak zweryfikowanego cennika na "+year+" r. Bez kompletu własnych stawek koszt nie zostanie obliczony."));
    const entityLocked=Boolean(savedEntity)&&savedEntity===draft.entity&&!this.tariffCostEditing;
    const entityValue=esc(draft.entity??"");
    const boundary=this.payload?.options?.topology==="load_with_external_ct"?"CT":"GRID";
    const sourceInfo=result?.import_source
      ? '<p class="legend">'+(result.import_estimated?'Szacunek z pomiaru mocy ':'Licznik importu · ')+esc(result.import_boundary??boundary)+': '+this.entityHistoryValue(result.import_source,esc(result.import_source),"Historia źródła importu")+'</p>'
      : '<p class="legend">Pobór z sieci: '+boundary+' · '+(this.payload?.sources?.[boundary==="CT"?"ct_grid_power":"grid_power"]?"automatyczny dobór licznika.":"brak przypisanego pomiaru.")+'</p>';
    const entityField=entityLocked
      ? '<p class="legend">Własny licznik: '+this.entityHistoryValue(draft.entity,entityValue,"Historia licznika importu")+'</p><input type="hidden" name="entity" value="'+entityValue+'"><button type="button" data-edit-tariff-entity '+(this.tariffCostBusy?'disabled':'')+'>Zmień encję</button>'
      : '<label>Licznik energii na przyłączu (opcjonalnie)<input name="entity" value="'+entityValue+'" placeholder="sensor.…"></label>';
    const money=new Intl.NumberFormat("pl-PL",{style:"currency",currency:"PLN"});
    const percent=new Intl.NumberFormat("pl-PL",{style:"percent",maximumFractionDigits:1});
    const report=(title,row,period)=>{
      const link=(key,text)=>this.historyValue("tariff_cost_"+period+"_"+key,text,title+" · historia wartości");
      if(!row?.hours)return '<h4>'+title+'</h4><p>Brak godzinowych danych importu w tym okresie.</p>';
      return '<h4>'+title+'</h4><p>'+link('kwh',num(row.kwh,1)+' kWh')+' · dane z '+link('hours',row.hours)+' z '+link('expected_hours',row.expected_hours)+' godz.</p>'+
        (row.hours<row.expected_hours?'<p class="legend">Historia niepełna. Kwoty obejmują dostępne godziny.</p>':'')+
        '<ul class="panel-info-list"><li class="info-source"><span>Koszt G13</span><b>'+link('cost_G13',money.format(row.costs.G13))+'</b></li>'+
        ["G11","G12","G12w"].map(t=>{
          const difference=row.savings[t];
          // Each alternative is the baseline. A zero baseline has no relative difference.
          const percentLabel=row.costs[t]>0
            ?percent.format(Math.abs(difference)/row.costs[t])
            :'<span title="Koszt taryfy porównawczej wynosi 0 zł">—</span>';
          const label=difference>=0?"Oszczędność na G13 względem ":"Dopłata na G13 względem ";
          return '<li class="info-'+(difference>=0?'source':'warning')+'"><span>'+label+t+
            ' · koszt '+t+' '+link('cost_'+t,money.format(row.costs[t]))+'</span><b>'+
            link("diff_"+t,money.format(Math.abs(difference)))+' · '+link("pct_"+t,percentLabel)+'</b></li>';
        }).join('')+'</ul>';
    };
    return '<section aria-label="Oszczędność na G13">'+this.sectionHeaderHtml("Oszczędność na G13",'<button type="submit" form="tariff-cost-form" '+(this.tariffCostBusy?'disabled':'')+'>'+(this.tariffCostBusy?'Odczytuję historię…':'Odśwież wynik')+'</button>')+
      '<div id="tariff-cost-notice" aria-live="polite">'+(this.tariffCostError?this.runtimeNoticeHtml("warning",this.tariffCostError):'')+'</div>'+
      '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,320px),1fr));gap:20px;align-items:start">'+
      '<form id="tariff-cost-form">'+pricing+sourceInfo+entityField+
      (ratesCollapsed
        ? '<button type="button" data-edit-tariff-rates '+(this.tariffCostBusy?'disabled':'')+'>Zmień stawki</button>'+
          TARIFF_RATE_KEYS.map(id=>'<input type="hidden" name="'+id+'" value="'+esc(draft[id]??"")+'">').join('')
        : '<p class="legend">Stawki łączne brutto w zł/kWh, sprzedaż i dystrybucja zmienna.</p>'+
          TARIFF_COST_GROUPS.map(([tariff,zones])=>'<fieldset style="min-width:0;margin-block:0 10px"><legend>'+tariff+
            '</legend><div style="display:grid;grid-template-columns:repeat('+zones.length+',minmax(0,1fr));gap:8px">'+zones.map(([zone,label])=>{
              const id=tariff+":"+zone;
              return '<label style="min-width:0">'+label+'<input name="'+id+
                '" type="number" step="any" min="0" max="100" required value="'+esc(draft[id]??"")+'"></label>';
            }).join('')+'</div></fieldset>').join(''))+
      '<p class="legend">EMS dobiera źródło zgodnie z konfiguracją GRID/CT. Możesz wskazać własny licznik na przyłączu. Bez licznika wynik jest szacunkiem z pomiarów mocy.</p></form>'+
      '<div aria-label="Wyniki porównania"><p class="legend">Porównanie stosuje stawki za energię pobraną po wyczerpaniu wirtualnego magazynu w systemie opustów. Wszystkie taryfy są liczone dla tych samych zakończonych godzin poboru. Kwoty nie obejmują opłat stałych ani rozliczenia energii oddanej do sieci.</p>'+
      '<div id="tariff-cost-result" aria-live="polite">'+
      (result?report("Od początku miesiąca",result.month,"month")+report("Od początku roku",result.year,"year"):
        (this.tariffCostBusy?'<p>Odczytuję historię…</p>':this.tariffCostError?'':'<p>Koszt zostanie obliczony automatycznie dla dostępnych pomiarów.</p>'))+'</div></div></div></section>';
  }
  savedTariffCostEntity(entity){
    const entryId=this.payload?.entry_id;
    if(!entryId)return "";
    // Keep this calculator preference per HA integration in the current browser.
    // Blocked browser storage still allows calculations and edits in this session.
    const key="deye-ems:tariff-import-entity:"+entryId;
    try{
      if(entity!==undefined)window.localStorage.setItem(key,entity);
      const stored=window.localStorage.getItem(key);
      return /^sensor\.[a-z0-9_]+$/.test(stored??"")?stored:"";
    }catch{
      return "";
    }
  }
  savedTariffCostRates(fields,year=tariffCostYear()){
    const entryId=this.payload?.entry_id;
    if(!entryId)return null;
    const legacy="deye-ems:tariff-rates:"+entryId, key=legacy+":"+year;
    try{
      const preset=(this.payload?.price_catalog?.[year]??TAURON_PRICES[year])?.rates;
      const custom=values=>!preset||TARIFF_RATE_KEYS.some(id=>Number(values?.[id])!==Number(preset[id]));
      if(fields===null||(fields!==undefined&&!custom(fields))){
        window.localStorage.removeItem?.(key);
        const previous=JSON.parse(window.localStorage.getItem(legacy)??"null");
        if(previous?.year===year)window.localStorage.removeItem?.(legacy);
        return null;
      }
      if(fields!==undefined)window.localStorage.setItem(key,JSON.stringify({year,fields}));
      const stored=JSON.parse(window.localStorage.getItem(key)??window.localStorage.getItem(legacy)??"null");
      if(!custom(stored?.fields))return null;
      if(stored?.year!==year)return null;
      const rates=TARIFF_RATE_KEYS.map(id=>[id,stored.fields?.[id]]);
      return rates.every(([,value])=>typeof value==="string"&&value.trim()!==""&&Number(value)>=0&&Number(value)<=100)
        ?Object.fromEntries(rates):null;
    }catch{
      return null;
    }
  }
  async calculateTariffCost(draft,force=false){
    // The backend selects the physical boundary and validates the optional
    // counter. The browser does not assume the GRID port is the utility meter.
    if(!this._hass||!draft||(!force&&!this.dashboardEmbedded&&this.activePanelSection!=="ems-tariff"))return;
    const entity=draft.entity?.trim()||"",rates={},fields={},year=tariffCostYear();
    if(this.costScope&&JSON.parse(this.costScope)[1]!==year){this.render();return;}
    if(entity&&!/^sensor\.[a-z0-9_]+$/.test(entity))return;
    const boundarySource=this.payload?.sources?.[this.payload?.options?.topology==="load_with_external_ct"?"ct_grid_power":"grid_power"];
    if(!entity&&!boundarySource)return;
    for(const key of TARIFF_RATE_KEYS){
      const v=draft[key];
      if(typeof v!=="string"||!v.trim()||!Number.isFinite(Number(v))||Number(v)<0||Number(v)>100)return;
      const [tariff,zone]=key.split(":");
      (rates[tariff]??={})[zone]=Number(v);
      fields[key]=v;
    }
    const entry=this.payload?.entry_id, basis=this.payload?.options?.tariff_clock_basis;
    // Match the backend's completed hours. The UTC hour number distinguishes
    // the two local 02:00 readings at the autumn clock change.
    const signature=JSON.stringify([entry,entity,basis,rates,this.payload?.options?.topology,this.payload?.data?.inputs?.inverter_work_mode,this.payload?.sources?.grid_power,this.payload?.sources?.ct_grid_power,Math.floor(Date.now()/3600000)]);
    if(this.tariffCostBusy||(!force&&this.costSignature===signature&&
        (!this.tariffCostError||Date.now()<this.costRetry)))return;
    const seq=this.costSeq=(this.costSeq??0)+1;
    this.costSignature=signature;this.tariffCostBusy=true;this.tariffCostError="";this.tariffCostResult=null;
    try{
      const result=await this._hass.callWS({type:"deye_ems/tariff_costs",entity,rates,year});
      if(seq!==this.costSeq||entry!==this.payload?.entry_id||year!==tariffCostYear())return;
      this.tariffCostResult=result;
      this.tariffCostEntity=entity;
      this.savedTariffCostEntity(entity);
      this.savedTariffCostRates(fields);
      if(force||!this.shadowRoot.activeElement?.closest?.("#tariff-cost-form")){
        this.tariffCostEditing=false;
        this.tariffCostRatesCollapsed=true;
      }
    }catch(error){
      if(seq===this.costSeq){
        this.costRetry=Date.now()+300000;
        this.tariffCostError=error?.message||"Nie udało się przeliczyć kosztów. Sprawdź pomiary poboru i stawki.";
      }
    }finally{
      if(seq===this.costSeq){this.tariffCostBusy=false;this.render();}
    }
  }
  bindTariffCosts(){
    const form=this.shadowRoot.getElementById("tariff-cost-form");
    if(!form)return;
    const read=()=>Object.fromEntries(new FormData(form));
    form.querySelector?.("[data-official-rates]")?.addEventListener("click",()=>{
      this.savedTariffCostRates(null);this.tariffCostDraft=undefined;this.tariffCostResult=null;
      this.costSeq=(this.costSeq??0)+1;this.costSignature=null;this.tariffCostBusy=false;
      this.tariffCostRatesCollapsed=false;this.render();
    });
    this.shadowRoot.querySelector("#tariff-cost-form [data-edit-tariff-entity]")?.addEventListener("click",()=>{
      this.tariffCostDraft=read();
      this.tariffCostEditing=true;
      this.render();
      this.shadowRoot.querySelector('#tariff-cost-form input[name="entity"]')?.focus();
    });
    this.shadowRoot.querySelector("#tariff-cost-form [data-edit-tariff-rates]")?.addEventListener("click",()=>{
      this.tariffCostDraft=read();
      this.tariffCostRatesCollapsed=false;
      this.render();
      this.shadowRoot.querySelector('#tariff-cost-form input[name="G11:flat"]')?.focus();
    });
    form.addEventListener("input",()=>{
      this.costSeq=(this.costSeq??0)+1;this.costSignature=null;this.tariffCostBusy=false;
      this.costInputs=this.tariffCostDraft=read();this.tariffCostResult=null;this.tariffCostError="";
      this.tariffCostEditing=true;
      const output=this.shadowRoot.getElementById("tariff-cost-result");
      if(output)output.textContent="Oczekiwanie na kompletne dane.";
      const notice=this.shadowRoot.getElementById("tariff-cost-notice");
      if(notice)notice.textContent="";
    });
    form.addEventListener("change",()=>{void this.calculateTariffCost(read());});
    form.addEventListener("submit",async event=>{
      event.preventDefault();
      await this.calculateTariffCost(read(),true);
    });
    void this.calculateTariffCost(this.costInputs);
  }
  tariffSlotTargetsHtml(window=this.tariffPlanWindow()){
    const now=Date.now();
    const raw=this.payload?.data?.plan?.tariff_slot_targets;
    if(!Array.isArray(raw)||!raw.length)return "";
    if(!this.snapshotFresh())return '<p class="notice warning" data-severity="warning">'+this.noticeSeverityLabel("warning")+'Brak bieżącej tabeli celów SoC. Poczekaj na aktualny odczyt, zanim ocenisz plan.</p>';
    const rows=raw.slice(0,96).filter(row=>row&&typeof row==="object"&&!Array.isArray(row)&&updateTimestamp(row.start)!==null&&updateTimestamp(row.end)>updateTimestamp(row.start));
    if(!rows.length)return '<p>Brak poprawnych przedziałów celów SoC.</p>';
    rows.sort((a,b)=>updateTimestamp(a.start)-updateTimestamp(b.start));
    const positions=new Map(rows.map((row,index)=>[row,index]));
    const visible=this.tariffPlanRows(rows,window);
    if(!visible.length)return "";
    const groups=[["Dziś",visible.filter(row=>this.slotDateKey(row.start)<=window.today)],["Noc · do 07:00",visible.filter(row=>this.slotDateKey(row.start)>window.today)]];
    return groups.filter(([,items])=>items.length).map(([label,items])=>{
      return '<div class="slot-day"><h3>'+label+'</h3><div class="slot-grid">'+items.map(row=>{
      const historyKey=key=>"tariff_slot_"+positions.get(row)+"_"+key;
      const value=(key,html,label)=>this.historyValue(historyKey(key),html,label);
      const start=updateTimestamp(row.start),end=updateTimestamp(row.end),past=row.quality==="past"||row.quality==="historical"||end<=now;
      const historical=past&&row.quality==="historical",forecast=!past&&row.quality==="forecast",fallback=!past&&row.quality==="fallback",known=forecast||fallback||historical;
      const cheap=row.grid_charge_allowed===true,protectedSlot=row.grid_charge_allowed===false;
      const target=known&&cheap?soc(row.charge_target_soc_percent):null,reserve=!past||historical?soc(row.reserve_soc_percent):null;
      // Keep the history index and use a projection only at its actual endpoint.
      const endsInWindow=end<=window.end;
      const from=updateTimestamp(row.projection_from),projection=endsInWindow&&(forecast||historical)&&from!==null&&from>=start&&from<end;
      const projectedStart=projection?soc(row.projected_soc_start_percent):null,projectedEnd=projection?soc(row.projected_soc_end_percent):null;
      const completeProjection=projection&&projectedStart!==null&&projectedEnd!==null;
      const calculatedValue=projectedEnd!==null?projectedEnd:target;
      const calculatedLabel=projectedEnd!==null||target===null?'Wyliczony SoC':'Wyliczony cel SoC';
      const current=!past&&start<=now&&now<end;
      const dynamicReserve=cheap&&DYNAMIC_RESERVE_PROFILES.has(this.payload?.options?.tariff_profile);
      const ringLabel=past&&!historical?'Przedział miniony':protectedSlot?'Minimalny zapas':dynamicReserve?'Rezerwa na szczyt':'Cel ładowania';
      const slotValue=past&&!historical?null:protectedSlot?reserve:target;
      const permission=cheap?'Możliwe doładowanie z sieci':protectedSlot?'Bez doładowania z sieci':'Zgoda na doładowanie niepotwierdzona';
      const deadline=known&&updateTimestamp(row.deadline)!==null&&updateTimestamp(row.deadline)<=window.end?time(row.deadline):null;
      const activeLabel=past&&!historical?"Przedział miniony":ringLabel;
      const sourceDetail=past?(historical?"Zapisany cel"+(deadline?" na "+value("deadline",esc(deadline),"Termin celu"):"")+".":"Przedział miniony — brak zapisanych wyliczeń."):protectedSlot?(reserve!==null?"Dom może korzystać z baterii do tego poziomu.":"Brak potwierdzonego minimalnego zapasu."):target!==null?(dynamicReserve?"Dom może korzystać z baterii powyżej tej rezerwy."+(deadline?" Termin celu "+value("deadline",esc(deadline),"Termin celu")+".":""):deadline?"Cel ładowania na "+value("deadline",esc(deadline),"Termin celu"):"Cel wybranego planu"):"Brak celu SoC";
      const goal=past?'<div class="slot-col"><span>Rzeczywisty SoC</span>'+this.slotNumberHtml(soc(row.actual_soc_end_percent),"Rzeczywisty SoC","reserve",historyKey("actual_soc_end_percent"))+(soc(row.actual_soc_end_percent)===null?'<small>Brak odczytu historycznego dla zakończenia okna</small>':"")+'</div>':
        '<div class="slot-col"><span>'+activeLabel+'</span>'+this.slotNumberHtml(slotValue,ringLabel,cheap?"charge":"reserve",historyKey(protectedSlot?"reserve_soc_percent":"charge_target_soc_percent"))+(fallback&&target!==null?'<small>Cel zachowawczy</small>':"")+(!past&&cheap&&reserve!==null?'<small>Rezerwa: '+value("reserve_soc_percent",num(reserve)+"%","Rezerwa SoC")+'</small>':"")+'</div>';
      const projectionLabel=historical?"Zapisana prognoza SoC":"Prognoza SoC";
      const projectionHtml=completeProjection?'<div class="slot-col" aria-label="'+esc(calculatedLabel+': '+num(projectedEnd)+"%")+'"><span>'+projectionLabel+'</span><b>'+value("projected_soc_start_percent",num(projectedStart)+"%","Początkowy SoC")+" → "+value("projected_soc_end_percent",num(projectedEnd)+"%","Końcowy SoC")+'</b><small>Prognoza SoC na '+value("end",esc(time(row.end)),"Koniec przedziału")+' · Od '+value("projection_from",esc(time(row.projection_from)),"Początek prognozy")+' do '+value("end",esc(time(row.end)),"Koniec przedziału")+'</small></div>':
        '<div class="slot-col" aria-label="'+esc(calculatedLabel+': '+(calculatedValue!==null?num(calculatedValue)+"%":"brak danych"))+'"><span>'+projectionLabel+'</span>'+(target!==null&&historical?'<b>'+value("charge_target_soc_percent",num(target)+"%",calculatedLabel)+'</b><small>Cel planu zapisany wcześniej; brak projekcji końca okna</small>':"")+'<small>'+(past?"Brak zapisanej prognozy":fallback?"Brak wyliczonej prognozy":"Brak prognozy dla tego przedziału")+'</small></div>';
      return '<article class="slot-card '+(past?"is-past":current?"is-current":"")+'" data-tariff-slot="true"'+(current?' aria-current="time"':"")+'><div class="slot-col slot-time"><h4 title="'+esc(this.tariffInterval(row))+'">'+value("interval",esc(this.tariffSlotHours(endsInWindow?row:{...row,end:new Date(window.end).toISOString()})),"Przedział taryfy")+'</h4><span class="slot-zone">'+value("zone",esc(this.tariffZone(row)),"Strefa przedziału")+'</span>'+(current?'<span class="slot-badge current">Teraz</span>':past?'<span class="slot-badge">Zakończony</span>':"")+'<p class="slot-permission '+(cheap?"charge-allowed":"charge-protected")+'">'+value("grid_charge_allowed",permission,"Zgoda na ładowanie")+'</p></div>'+goal+projectionHtml+'<p class="slot-row-note">'+sourceDetail+'</p></article>';

    }).join("")+'</div></div>';
    }).join("")+'<p class="legend slot-plan-note">Taryfa wyznacza możliwe okna. O ładowaniu decydują też SoC, produkcja PV i limity.</p>';
  }
  touOverrideHtml(){
    const mismatches=this.payload?.data?.tou_switch_mismatches;
    const warnings=Array.isArray(mismatches)?mismatches.map(row=>{
      const slot=Number(row.slot);
      if(!Number.isInteger(slot)||slot<1||slot>6||typeof row.actual!=="boolean"||typeof row.expected!=="boolean")return "";
      const state=flag=>flag?"Włączone":"Wyłączone";
      const actual=this.entityHistoryValue(this.payload?.sources?.["tou_gc_"+slot],state(row.actual),"Odczyt Grid Charge dla slotu "+slot);
      return '<p class="ems-message" data-severity="warning">'+this.noticeSeverityLabel("warning")+'Slot '+slot+' · Grid Charge: '+actual+' · według taryfy: '+state(row.expected)+'.</p>';
    }).join(""):"";
    return warnings?'<div class="tou-override-notices" aria-label="Rozbieżności Grid Charge">'+warnings+'</div>':"";
  }
  physicalTariffHtml(){
    const program=this.payload?.options?.physical_tou;
    if(!program||typeof program!=="object"||Array.isArray(program))return "";
    const title='<section aria-label="Plan wpisów TOU falownika"><h2>Plan wpisów TOU falownika</h2>';
    const rows=(Array.isArray(program.rows)?program.rows:[]).slice(0,7);
    const valid=program.valid===true&&rows.length===6&&rows.every(row=>row&&Number.isInteger(row.slot)&&row.slot>=1&&row.slot<=6&&typeof row.time==="string"&&/^(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d$/.test(row.time)&&typeof row.grid_charge_allowed==="boolean")&&new Set(rows.map(row=>row.slot)).size===6&&new Set(rows.map(row=>row.time)).size===6;
    if(!valid)return title+'<p class="notice warning" data-severity="warning">'+this.noticeSeverityLabel("warning")+'Brak kompletnego, poprawnego planu sześciu wpisów TOU. Sprawdź kalendarz i diagnostykę przed sterowaniem.</p></section>';
    if(program.custom_g11===true){
      const readback=this.snapshotFresh()?this.payload?.options?.g11_schedule_status?.readback||[]:[];
      const display=(v,suffix="")=>v===null||v===undefined?"Brak odczytu":esc(String(v)+suffix);
      return title+'<p>Harmonogram G11 · zapisane skuteczne cele i odczyty HA.</p><div class="table"><table><thead><tr><th>Slot</th><th>Godzina<br>cel / odczyt</th><th>SoC<br>cel / odczyt</th><th>Grid Charge<br>cel / odczyt</th></tr></thead><tbody>'+rows.map(r=>{const actual=readback.find(a=>a.slot===r.slot),flag=v=>v==="on"?"WŁ.":v==="off"?"WYŁ.":"Brak odczytu";return '<tr><td>'+r.slot+'</td><td>'+esc(r.time.slice(0,5))+' / '+display(actual?.time?.slice(0,5))+'</td><td>'+num(r.soc)+'% / '+display(actual?.soc,"%")+'</td><td>'+flag(r.grid_charge_allowed?"on":"off")+' / '+flag(actual?.grid_charge)+'</td></tr>';}).join("")+'</tbody></table></div></section>';
    }
    // The operator calendar supplies the actual TOU template. Neither
    // today's weather nor the browser month is a tariff clock.
    const period=program.template_season==="winter"?"Godziny zimowe":program.template_season==="summer"?"Godziny letnie":"";
    const description=period?'<p>'+this.historyValue("tou_period",period,"Historia okresu godzin TOU")+'</p>':"";
    return title+description+'<div class="table"><table><thead><tr><th>Wpis TOU</th><th>Godzina TOU</th><th>Strefa tego dnia</th><th>Sieć → bateria</th></tr></thead><tbody>'+[...rows].sort((a,b)=>a.slot-b.slot).map(row=>{
      const cell=(key,value,label)=>'<td>'+this.historyValue("tou_"+row.slot+"_"+key,value,label)+'</td>';
      return '<tr>'+cell("slot",row.slot,"Wpis TOU")+cell("time",esc(row.time),"Godzina TOU")+cell("zone",esc(this.tariffZone(row)),"Strefa TOU")+cell("grid_charge_allowed",this.tariffPermission(row.grid_charge_allowed),"Ładowanie w slocie TOU")+'</tr>';
    }).join("")+'</tbody></table></div></section>';
  }
  targetRiskHtml(row,index){
    const low=numeric(row.projected_p10_deadline_soc_percent);
    const central=numeric(row.projected_p50_deadline_soc_percent);
    if(low===null&&central===null)return "";
    const deficit=numeric(row.projected_p10_protected_import_kwh);
    const brief=deficit!==null&&deficit>.005
      ?'<b>Ryzyko niedoboru przy słabszej produkcji PV · '+this.historyValue('target_'+index+'_projected_p10_protected_import_kwh',num(deficit)+' kWh','Niedobór według prognozy P10')+'</b>'
      :row.unreachable===true?'<b>Ryzyko nieosiągnięcia celu SoC</b>'
      :deficit===null?'':'Ostrożna prognoza nie wskazuje niedoboru';
    const bar=(kind,label,value,historyKey)=>'<div class="target-scenario"><span>'+label+'</span><b>'+this.historyValue('target_'+index+'_'+historyKey,value===null?'—':num(value)+'%','Prognozowany SoC '+kind.toUpperCase())+'</b>'+
      (soc(value)!==null?'<div class="target-gauge" aria-hidden="true"><i class="'+kind+'" style="width:'+soc(value)+'%"></i></div>':"")+'</div>';
    return '<div class="target-projection" aria-label="Prognozowany SoC przed oknem">'+bar("p10","Ostrożna prognoza (P10)",low,"projected_p10_deadline_soc_percent")+
      bar("p50","Typowa prognoza (P50)",central,"projected_p50_deadline_soc_percent")+(brief?'<p class="target-risk" data-target-risk="'+(deficit!==null&&deficit>.005||row.unreachable===true?"warning":"ok")+'">'+brief+'</p>':"")+'</div>';
  }
  loadProfileHtml(load){
    const entry=this.payload?.data?.profiles?.extra_loads?.find(row=>row.energy_entity===load.energy_entity);
    if(!entry||!Number.isInteger(entry.available_hours))return "";
    return '<div class="legend">Recorder: '+this.historyValue('load_profile_'+load.id+'_used_hours',esc(entry.used_hours),'Wykorzystane godziny')+' z '+this.historyValue('load_profile_'+load.id+'_available_hours',esc(entry.available_hours),'Dostępne godziny')+
      ' godzin wykorzystanych · osobny profil: '+this.historyValue('load_profile_'+load.id+'_profile_hours',esc(entry.profile_hours),'Godziny modelu')+'/48 godzin modelu</div>';
  }
  pvMetricsHtml(){
    const view=this.snapshotFresh()?this.payload?.data?.pv_observation:null;
    const power=value=>{
      const kw=numeric(value);
      return kw===null?"Brak danych":this.meteringPowerHtml(kw);
    };
    // A stale measurement is historical. Keep its time attached and never
    // infer a live zero from darkness or from the forecast.
    const stamp=updateTimestamp(view?.last_at),last=numeric(view?.last_kw);
    const historical=numeric(view?.actual_kw)===null&&last!==null&&last>=0&&stamp!==null&&stamp<=Date.now();
    const label=historical?"PV · ostatni pomiar":"Produkcja PV teraz";
    const measured=historical?power(last)+' <small>· '+esc(new Date(stamp).toLocaleString("pl-PL",{
      timeZone:"Europe/Warsaw",day:"2-digit",month:"2-digit",year:"numeric",hour:"2-digit",minute:"2-digit",second:"2-digit"}))+'</small>':power(view?.actual_kw);
    const metrics=[
      [label,this.entityHistoryValue(this.payload?.sources?.pv_power,measured,historical?"Ostatni pomiar PV":"Aktualna moc PV")],
      ["P10 · bieżące 30 min",this.historyValue("forecast_pv_current_p10",power(view?.expected_p10_kw),"Bieżąca prognoza PV P10")],
      ["P50 · bieżące 30 min",this.historyValue("forecast_pv_current",power(view?.expected_kw),"Bieżąca prognoza PV P50")]
    ];
    // Both locations use the same readings, ordering and per-entity history.
    return '<dl class="pv-metrics" aria-label="Moc fotowoltaiki">'+metrics.map(([label,value])=>
      '<div><dt>'+label+'</dt><dd>'+value+'</dd></div>').join("")+'</dl>';
  }
  pvObservationHtml(){
    const data=this.payload?.data,view=data?.pv_observation;
    if(!view||!this.snapshotFresh())return "";
    const actual=numeric(view.actual_kw),expected=numeric(view.expected_kw);
    const adjusted=data.plan?.quality==="valid"&&data.plan.pv_shortfall===true;
    const warning=adjusted&&!view.night&&view.significant===true&&actual!==null&&!view.recovery_threshold_met;
    const severity=warning?"warning":"info";
    let message;
    if(view.night&&actual===0)message="Słońce jest pod horyzontem. Brak produkcji PV o tej porze jest spodziewany.";
    else if(view.night)message="Słońce jest pod horyzontem.";
    else if(expected===null)message="Brak prognozy PV dla bieżącego przedziału.";
    else if(actual===null)message="Brak świeżego pomiaru produkcji PV.";
    else if(expected===0)message=actual===0?"Prognoza na ten przedział zakłada brak produkcji PV.":"Instalacja produkuje mimo prognozowanych 0 kW.";
    else if(!view.significant)message="Prognoza na ten przedział przewiduje niewielką produkcję PV.";
    else if(view.below_threshold)message="Bieżąca produkcja PV jest znacznie niższa od prognozy.";
    else if(adjusted&&view.recovery_threshold_met)message="Produkcja PV wraca.";
    else if(adjusted)message="Produkcja PV nadal jest znacznie niższa od prognozy.";
    const correction=adjusted?"Po wcześniejszym niedoborze plan zakłada 0 kW do potwierdzenia powrotu produkcji w dzień.":"";
    if(!message&&!correction)return "";
    return '<div role="status" class="notice pv-observation ems-message" data-severity="'+severity+'">'+
      (message?'<p>'+this.noticeSeverityLabel(severity)+esc(message)+'</p>':'')+
      (correction?'<p>'+esc(correction)+'</p>':'')+'</div>';
  }
  modelTargetNoticesHtml(){
    const plan=this.payload?.data?.plan||{};
    if(plan.quality!=="valid"||!this.snapshotFresh())return "";
    // The rolling 48-hour horizon normally ends in a partial future window.
    // It is diagnostic metadata, not an operator warning. Only a missing
    // nearest real target within the next day is operationally relevant.
    const now=Date.now(),partial=updateTimestamp(plan.forecast_coverage?.partial_protected_window?.start);
    const targetBefore=Object.values(plan.targets||{}).some(row=>{
      const deadline=updateTimestamp(row?.deadline);
      return row?.virtual_checkpoint!==true&&deadline!==null&&deadline>now&&deadline<=partial;
    });
    const info=partial!==null&&partial>now&&partial<=now+86400000&&!targetBefore
      ?'<p class="notice warning" data-severity="warning">'+this.noticeSeverityLabel("warning")+'Brak pełnej prognozy potrzebnej do wyliczenia najbliższego celu SoC.</p>':"";
    const maintenance=plan.maintenance_active===true||this.payload?.data?.top_balance?.enabled===true?'<p class="notice" data-severity="info">TOP BALANCE działa. Wykres przewiduje zwykłą pracę EMS, bez założenia kiedy zakończy się wyrównywanie.</p>':"";
    return info+maintenance;
  }
  modelDeadlineLabel(value,now=Date.now()){
    const stamp=updateTimestamp(value), key=this.slotDateKey(stamp);
    const days=(Date.parse(key)-Date.parse(this.slotDateKey(now)))/86400000;
    const day=days===0?"DZIŚ":days===1?"JUTRO":days===2?"POJUTRZE":
      new Intl.DateTimeFormat("pl-PL",{timeZone:"Europe/Warsaw",weekday:"long"}).format(stamp).toUpperCase();
    const clock=new Intl.DateTimeFormat("pl-PL",{timeZone:"Europe/Warsaw",hour:"2-digit",minute:"2-digit",hourCycle:"h23"});
    return day+" · "+key.slice(8)+"."+key.slice(5,7)+", "+clock.format(stamp);
  }
  modelTargetsHtml(includeNotices=true){
    const plan=this.payload?.data?.plan||{};
    if(plan.quality!=="valid"||!this.snapshotFresh())return "";
    const targets=Object.values(plan.targets||{}).filter(row=>row&&typeof row==="object"&&updateTimestamp(row.deadline)!==null).sort((a,b)=>updateTimestamp(a.deadline)-updateTimestamp(b.deadline)).slice(0,24);
    const floor=soc(this.payload?.options?.effective_min_soc_percent??this.payload?.options?.min_soc_percent);
    return (includeNotices?this.modelTargetNoticesHtml():"")+(targets.length?'<div class="grid model-target-grid">'+targets.map((row,index)=>'<article class="meter-tile '+(row.virtual_checkpoint===true?'meter-info':'meter-target')+'"><span class="label">'+(row.virtual_checkpoint===true?'Planistyczny punkt kontrolny':'Modelowy cel SoC')+'</span><strong>'+this.historyValue('target_'+index+'_soc_percent',num(numeric(row.soc_percent)!==null&&numeric(row.soc_percent)>=0&&numeric(row.soc_percent)<=100?row.soc_percent:null)+'<small>%</small>','Cel modelowy SoC')+'</strong><div class="model-deadline" style="margin-block:6px;font-size:16px;font-weight:800;line-height:1.4;font-variant-numeric:tabular-nums;color:inherit">'+this.historyValue('target_'+index+'_deadline',esc(this.modelDeadlineLabel(row.deadline)),'Termin celu')+'</div>'+(row.virtual_checkpoint===true?'<span class="sub">nie jest granicą strefy operatora</span>':'')+''+(Number.isFinite(row.maximum_prefix_deficit_kwh)?'<p class="legend">Energia potrzebna na okno: '+esc(num(row.maximum_prefix_deficit_kwh,1))+' kWh z magazynu (P10)'+(floor!==null?' · Rezerwa '+esc(num(floor))+'%':"")+(Number.isFinite(row.weather_target_percent)&&Number.isFinite(row.winter_share)&&row.winter_share>0?' · Cel zimowy '+esc(num(row.weather_target_percent,1))+'%':"")+(Number.isFinite(row.required_soc_percent)&&row.required_soc_percent>row.soc_percent? ' · Zapotrzebowanie przekracza cel ('+esc(num(row.required_soc_percent,1))+'%)':'')+'</p>':"")+this.targetRiskHtml(row,index)+'</article>').join("")+'</div>':"");
  }
  tariffNoticeText(value){
    // Older snapshots and config flows may still carry this retired catalog notice.
    return typeof value==="string"?value.replaceAll(
      "Wybranie profilu EMS nie zmienia umowy ani systemu opustów. Potwierdź grupę i zegar licznika z własną umową.",""
    ).split("\n").map(line=>line.trim()).filter(Boolean).join("\n"):"";
  }
  tariffCalendarWarning(calendar){
    const issues={tariff_contract_confirmation_required:"Brak potwierdzenia zgodności taryfy z umową. Otwórz wybór operatora i taryfy, sprawdź podgląd oraz zapisz potwierdzenie.",tariff_clock_confirmation_required:"Brak potwierdzonego zegara licznika. Wybierz czas lokalny albo stały CET i zapisz potwierdzenie.",tariff_outside_validity:"Brak zweryfikowanego kalendarza na tę datę. EMS nie przyjmuje niepotwierdzonych godzin; sprawdź aktualizację taryfy.",unverified_region_schedule:"Brak zweryfikowanego harmonogramu dla regionu; ten profil nie może sterować ładowaniem.",dynamic_feed_required:"Ta taryfa wymaga zewnętrznego źródła aktualnych cen lub stref.",invalid_tariff_configuration:"Konfiguracja taryfy jest nieprawidłowa. Sprawdź operatora, taryfę i zegar."};
    return Object.hasOwn(issues,calendar.issue)?issues[calendar.issue]:calendar.within_validity===false?issues.tariff_outside_validity:calendar.valid===false?"Kalendarz taryfy nie jest zatwierdzony do sterowania. Sprawdź konfigurację.":"Profil wymaga sprawdzenia warunków umowy lub zegara.";
  }
  forecastPlanHtml(){
    if(this.g11Configured())return "";
    const calendar=this.payload?.options?.tariff_calendar;
    const heading='<section aria-labelledby="ems-morning-plan"><h2 id="ems-morning-plan">Plan do 07:00</h2>';
    if(!calendar||typeof calendar!=="object"||Array.isArray(calendar))return heading+'<p>Oczekiwanie na zapisany kalendarz silnika.</p></section>';
    const window=this.tariffPlanWindow();
    const rows=(values,day)=>(Array.isArray(values)?values:[]).slice(0,48).map((row,index)=>{
      if(!this.tariffPlanRows([row],window).length)return "";
      const cell=(key,value,label)=>'<td>'+this.historyValue("calendar_"+day+"_"+index+"_"+key,value,label)+'</td>';
      return '<tr>'+cell("interval",esc(this.tariffSlotHours({...row,end:new Date(Math.min(updateTimestamp(row.end),window.end)).toISOString()})),"Przedział taryfy")+cell("zone",esc(this.tariffZone(row)),"Strefa taryfy")+cell("grid_charge_allowed",this.tariffPermission(row.grid_charge_allowed),"Ładowanie w przedziale")+cell("reason",esc(this.tariffReason(row.reason)),"Reguła taryfy")+'</tr>';
    }).join("");
    const tables=[["Dziś",calendar.today,"today"],["Noc · do 07:00",calendar.tomorrow,"tomorrow"]].map(([label,values,day])=>'<h3>'+label+'</h3><div class="table"><table><thead><tr><th>Przedział</th><th>Strefa operatora</th><th>Sieć → bateria</th><th>Reguła</th></tr></thead><tbody>'+(rows(values,day)||'<tr><td colspan="4">Brak poprawnych przedziałów.</td></tr>')+'</tbody></table></div>').join("");
    return heading+this.tariffTimelineHtml(calendar,window)+
      '<div class="tn-details" role="region" aria-label="Szczegóły wyliczeń">'+
      (this.tariffSlotTargetsHtml(window)||tables)+'</div></section>';
  }
  tariffCalendarHtml(){
    const calendar=this.payload?.options?.tariff_calendar;
    if(this.g11Configured()){
      const status=this.payload?.options?.g11_schedule_status||{},program=status.program||{},row=program.rows?.find(item=>item.slot===program.active_slot);
      return '<section aria-label="Taryfa G11"><h2 id="ems-tariff" tabindex="-1">G11 · taryfa całodobowa</h2><p>'+esc(this.savedTariffName())+' · jedna stawka przez całą dobę. Sterowanie zgodnie z własnym harmonogramem UPS.</p>'+
        this.infoListHtml("Bieżący harmonogram",[["source","Aktywny slot",row?String(row.slot):"Brak odczytu"],["forecast",row?.grid_charge_allowed?"Cel ładowania":"Dolny próg",soc(row?.soc)!==null?num(row.soc)+"%":"Brak odczytu"],["read","Następna zmiana slotu",program.active_end?esc(time(program.active_end)):"Brak terminu"]])+
        '<p class="legend">Godziny i progi zmienisz w zakładce Harmonogram G11. Prognoza modelu pokazuje przewidywany przebieg SoC, nie zmienia ustawień.</p></section>'+this.tariffCostsHtml()+this.savingsHtml();
    }
    const heading='<section aria-label="Harmonogram taryfy"><h2 id="ems-tariff" tabindex="-1">Taryfa</h2>';
    if(!calendar||typeof calendar!=="object"||Array.isArray(calendar))return heading+'<p>Oczekiwanie na zapisany kalendarz silnika.</p></section>'+this.tariffCostsHtml()+this.savingsHtml();
    const operator=calendar.operator_label||this.tariffCatalog?.operators?.find(row=>row.operator_id===(calendar.operator_id||calendar.operator))?.label||calendar.operator||"Dotychczasowy profil własny";
    const window=this.tariffPlanWindow();
    const source=typeof calendar.source_url==="string"&&/^https:\/\/[A-Za-z0-9.-]+\/[^\s<>"']*$/.test(calendar.source_url)?calendar.source_url:null;
    const warning=this.tariffCalendarWarning(calendar);
    const annual=calendar.annual_update;
    const renewal=annual?.pending===true&&calendar.within_validity!==false&&Number.isInteger(annual.next_year)
      ?'<p class="notice warning" data-severity="warning">'+this.noticeSeverityLabel("warning")+'EMS oczekuje na zweryfikowany kalendarz TAURON na '+esc(annual.next_year)+' r. Dotychczasowe reguły obowiązują do '+esc(annual.validated_until)+'.</p>':"";
    const requirements=(Array.isArray(calendar.requirements)?calendar.requirements:[]).filter(value=>typeof value==="string").slice(0,12);
    const notice=this.tariffNoticeText(calendar.notice);
    const noticeHtml=(notice?'<p class="notice" data-severity="info">'+this.noticeSeverityLabel("info")+esc(notice)+'</p>':'');const notes=(requirements.length?'<p class="legend">Warunki profilu: '+requirements.map(esc).join("; ")+'.</p>':'')+(calendar.valid_from||calendar.valid_until?'<p class="legend">Ważność profilu: '+esc(calendar.valid_from||"niepotwierdzona")+' – '+esc(calendar.valid_until||"bez podanej daty końcowej")+'.</p>':'');
    const tariffSummary=this.infoListHtml("Taryfa",[
      ["forecast","Operator i taryfa",esc(operator)+" · "+esc(calendar.tariff||calendar.label||"Zachowany harmonogram")],
      ["source","Aktualna strefa",esc(this.snapshotFresh()?this.tariffZone({zone:calendar.current_zone,zone_label:calendar.current_interval?.zone_label}):"Brak bieżącego odczytu")],
      ["read","Następna zmiana",this.snapshotFresh()&&updateTimestamp(calendar.next_change)!==null?esc(time(calendar.next_change)):"Brak potwierdzonego terminu zmiany"]
    ]);
    const dayLabel=t=>new Intl.DateTimeFormat("pl-PL",{timeZone:"Europe/Warsaw",day:"numeric",month:"short"}).format(t);
    const dates=dayLabel(window.start)+" – "+dayLabel(window.end);
    return heading.replace("</h2>",'<small class="tn-dates">'+esc(dates)+'</small></h2>')+
      (calendar.valid===false||calendar.preview_only===true||calendar.runtime_allowed===false||calendar.within_validity===false?'<p class="notice warning" data-severity="warning">'+this.noticeSeverityLabel("warning")+esc(warning)+' Ten podgląd nie potwierdza zgody na sterowanie.</p>':'')+
      (calendar.profile_id==="legacy_g13"?'<p class="notice" data-severity="info">'+this.noticeSeverityLabel("info")+'Zachowany własny harmonogram G13 z wcześniejszej wersji. Reguły operatora zaczną obowiązywać po wyborze i potwierdzeniu taryfy.</p>':'')+
      renewal+this.touOverrideHtml()+
      '<div class="tn-details" role="region" aria-labelledby="tariff-zone-details-heading"><h3 id="tariff-zone-details-heading">Strefy i profil taryfy</h3>'+noticeHtml+tariffSummary+
      '<p class="legend">'+esc(this.tariffClock(calendar.clock_basis))+'. Godziny: Europe/Warsaw. Wersja reguł: '+esc(calendar.version||"niepotwierdzona")+'.'+(source?' <a href="'+esc(source)+'" target="_blank" rel="noopener noreferrer">Dokument taryfowy</a>.':'')+'</p>'+notes+'</div></section>'+this.tariffCostsHtml()+this.savingsHtml();
  }
  solcastForecastHtml(){
    const solcast=this.payload?.data?.solcast||{},summary=solcast.forecast_summary||{};
    const date=new Intl.DateTimeFormat("en-CA",{timeZone:"Europe/Warsaw",year:"numeric",month:"2-digit",day:"2-digit"}).format(new Date(Date.now()));
    const valid=this.snapshotFresh()&&summary.date===date;
    const card=(label,key)=>{const row=summary[key]||{},ok=valid&&row.complete===true;
      const value=k=>ok&&typeof row[k]==="number"&&Number.isFinite(row[k])&&row[k]>=0?row[k]:null;
      let note="";
      if(value("p50_kwh")===null) note="Brak pełnego pokrycia prognozą";
      else if(Number.isFinite(row.estimated_minutes)&&row.estimated_minutes>0) note="Szacunek (uzupełniono "+num(row.estimated_minutes,0)+" min)";
      const forecasts=["P10","P50"].map(scenario=>{
        const field=scenario.toLowerCase()+"_kwh";
        const reading=value(field);
        return '<div><dt>'+scenario+'</dt><dd>'+this.historyValue("solcast_"+key+"_"+field,
          reading===null?"—":num(reading,1)+' <small>kWh</small>',"Historia prognozy "+scenario+" "+label)+'</dd></div>';
      }).join("");
      return '<article class="meter-tile '+(value("p50_kwh")===null?'meter-info':'meter-load')+'"><span class="label">'+label+'</span><dl class="pv-metrics pv-energy">'+forecasts+'</dl>'+(note?'<p class="legend">'+note+'</p>':'')+'</article>';};
    const metadata=[
      ["forecast","Dzień prognozy",valid?summary.date:null],
      ["read","Dane użyte przez EMS",valid&&updateTimestamp(summary.as_of)!==null?time(summary.as_of):null],
      ["source",solcast.status==="ha_entities"?"Aktualizacja źródła":"Ostatnie pobranie API",
        valid&&updateTimestamp(summary.source_updated_at)!==null?time(summary.source_updated_at):null]
    ];
    const details='<ul class="panel-info-list solcast-metadata" aria-label="Daty prognozy">'+metadata.map(([tone,label,value])=>
      '<li class="solcast-meta-'+tone+(value===null?' is-missing':'')+'"><span>'+esc(label)+'</span><time>'+esc(value??"Brak danych")+'</time></li>').join("")+'</ul>';
    return '<div role="group" aria-label="Prognoza Solcast"><h3>Prognoza Solcast</h3><div class="grid solcast-forecast-grid">'+card('Dziś','today')+card('Jutro','tomorrow')+'</div>'+details+'<p class="legend">P10: wariant ostrożny · P50: prognoza typowa. Dzisiejsza prognoza obejmuje czas do północy.</p></div>';
  }
  solcastUsageHtml(){
    const solcast=this.payload?.data?.solcast||{},quota=solcast.quota||{},utc=quota.utc||{};
    const today=new Date(Date.now()).toISOString().slice(0,10),day=utc.day;
    const validDay=typeof day==="string"&&/^\d{4}-\d{2}-\d{2}$/.test(day)&&day===today;
    const count=value=>typeof value==="number"&&Number.isSafeInteger(value)&&value>=0;
    const invalidState=["invalid_quota_state","clock_moved_backwards"].includes(solcast.reason);
    const fresh=this.snapshotFresh(),valid=fresh&&!invalidState&&validDay&&count(utc.used)&&count(quota.limit)&&quota.limit>0;
    const used=valid?utc.used:null,limit=valid?quota.limit:null,remaining=valid?Math.max(limit-used,0):null;
    const reset=valid?new Date(Date.parse(day+"T00:00:00Z")+86400000).toISOString():null;
    const configured=solcast.api_configured===true,enabled=solcast.api_enabled===true;
    const ha=solcast.status==="ha_entities";
    const source=enabled?"Licznik klienta API EMS.":configured?
      "Pobieranie API EMS wyłączone. Prognoza z encji HA.":ha?
      "Prognoza z encji HA. EMS nie otrzymuje licznika zapytań tej integracji.":
      solcast.api_configured===false||solcast.status==="not_configured"?
      "Klient API EMS nie jest skonfigurowany.":"Licznik klienta API EMS.";
    const missing=!fresh?"Brak aktualnego odczytu licznika.":invalidState?"Stan licznika wymaga sprawdzenia. Liczba dostępnych zapytań jest nieznana.":
      utc.day&&utc.day!==today?"Licznik dotyczy innej doby UTC. Oczekiwanie na aktualny odczyt.":
      "Brak danych licznika API EMS.";
    // The limit and usage are informative. Only the remaining budget can warn about exhaustion.
    const card=(name,value,key,tone="info")=>'<article class="meter-tile meter-'+tone+'"><span class="label">'+name+'</span><strong>'+this.historyValue('solcast_quota_'+key,num(value,0),name)+'</strong></article>';
    return '<div class="api-usage" role="group" aria-label="Zapytania API Solcast"><h3>Zapytania API Solcast</h3><p class="legend">'+source+'</p>'+
      (valid&&(remaining===0||solcast.reason==="daily_quota_exhausted")?'<p class="notice warning" role="status" data-severity="warning">'+this.noticeSeverityLabel("warning")+'Limit zapytań API EMS wyczerpany.</p>':'')+
      '<div class="grid">'+card("Wykorzystano dziś",used,"used")+card("Limit na dobę UTC",limit,"limit")+card("Pozostało",remaining,"remaining",remaining===null?"info":remaining===0||solcast.reason==="daily_quota_exhausted"?"alert":"good")+'</div>'+
      (valid?'<p class="legend">Doba UTC: '+esc(day)+' · Odnowienie limitu: '+esc(time(reset))+' (Europe/Warsaw).</p>':
        '<p class="legend" role="status">'+missing+'</p>')+
      '</div>';
  }
  clearSolcastSecret(){
    this.solcastSecret="";
    this.shadowRoot.querySelectorAll("[data-solcast-secret]").forEach(input=>{input.value="";});
  }
  async cleanupSolcastFlow(id){
    if(typeof id!=="string"||!id)return;
    try{await this._hass.callApi("DELETE","config/config_entries/options/flow/"+encodeURIComponent(id));}catch{/* A completed or already cancelled flow may be absent. */}
  }
  async cancelSolcast(render=true,force=false){
    if(this.solcastCommitting&&!force)return;
    ++this.solcastSequence;
    const id=this.solcastFlow?.flow_id;
    clearTimeout(this.solcastRefreshTimer);this.solcastRefreshTimer=null;
    this.clearSolcastSecret();this.solcastOpen=false;this.solcastFlow=null;this.solcastDraft={};
    this.solcastError="";this.solcastNotice="";this.solcastConfirmDisable=false;
    if(this.solcastBusy)this.busy=false;
    this.solcastBusy=false;this.solcastCommitting=false;
    if(render)this.render();
    await this.cleanupSolcastFlow(id);
    if(render)await this.finishConfigurationEdit();
  }
  applySolcastResult(result,sequence){
    if(sequence!==this.solcastSequence||!this.solcastOpen){
      if(result?.flow_id!==this.solcastFlow?.flow_id)void this.cleanupSolcastFlow(result?.flow_id);
      return false;
    }
    if(!result||!["menu","form","abort","create_entry"].includes(result.type))throw Error("unsupported_flow");
    const previous=this.solcastFlow;
    // Never retain raw flow results: a terminal result may contain private
    // server-side data. Password defaults/suggestions are discarded as well.
    const flow={type:result.type,flow_id:typeof result.flow_id==="string"?result.flow_id:previous?.flow_id,
      step_id:result.step_id,reason:Object.hasOwn(solcastMessages,result.reason)?result.reason:undefined,menu_options:[],data_schema:[],errors:[],note:""};
    this.solcastFlow=flow;
    if(result.type==="menu"){
      flow.menu_options=(Array.isArray(result.menu_options)?result.menu_options:[])
        .filter(name=>["solcast","solcast_manual","solcast_import","solcast_disable"].includes(name));
    }
    if(result.type==="form"){
      try{
        if(!Array.isArray(result.data_schema))throw Error("unsupported_schema");
        flow.data_schema=result.data_schema.map(field=>{
        if(!field||!Object.hasOwn(solcastFields,field.name))throw Error("unsupported_field");
        const selector=field.selector||{},types=Object.keys(selector);
        if(types.length!==1||!["text","number","boolean","select"].includes(types[0]))throw Error("unsupported_selector");
        const type=types[0],config=selector[type]||{},secret=field.name==="api_key"||field.secret===true||type==="text"&&config.type==="password";
        const clean={name:field.name,type,required:field.required===true,secret};
        if(type==="number")for(const key of ["min","max","step"])if(numeric(config[key])!==null)clean[key]=Number(config[key]);
        if(type==="select"){
          if(!Array.isArray(config.options))throw Error("unsupported_options");
          clean.options=config.options.map(option=>typeof option==="string"?{value:option,label:option}:
            {value:option.value,label:String(option.label??option.value)});
          if(clean.options.some(option=>!["string","number"].includes(typeof option.value)))throw Error("unsupported_option");
        }
        if(!secret){
          const value=Object.hasOwn(field,"default")?field.default:field.description?.suggested_value;
          if(["string","number","boolean"].includes(typeof value))clean.default=value;
        }
        return clean;
        });
      }catch{
        flow.type="abort";flow.data_schema=[];this.clearSolcastSecret();this.solcastDraft={};
        this.solcastError="Kreator zawiera nieobsługiwane pole. Zaktualizuj panel albo użyj konfiguracji integracji HA.";
        return true;
      }
      const retain=previous?.type==="form"&&previous.step_id===flow.step_id;
      const draft={};
      for(const field of flow.data_schema)if(!field.secret){
        draft[field.name]=retain&&Object.hasOwn(this.solcastDraft,field.name)?this.solcastDraft[field.name]:
          field.default??(field.type==="boolean"?false:"");
      }
      this.solcastDraft=draft;
      flow.errors=Object.values(result.errors||{}).map(code=>Object.hasOwn(solcastMessages,code)?solcastMessages[code]:"Sprawdź dane formularza i spróbuj ponownie.");
      if(typeof result.description_placeholders?.import_note==="string")flow.note=result.description_placeholders.import_note;
    }
    if(result.type==="abort"){
      this.clearSolcastSecret();this.solcastDraft={};
      this.solcastError=Object.hasOwn(solcastMessages,result.reason)?solcastMessages[result.reason]:"Kreator został zakończony. Otwórz go ponownie, aby spróbować jeszcze raz.";
    }
    if(result.type==="create_entry"){
      this.clearSolcastSecret();this.solcastDraft={};flow.flow_id=null;
      this.savedWizard("solcast",this.solcastConfirmDisable?"wyłączenie pobierania Solcast":"konfigurację Solcast");
      this.solcastConfirmDisable=false;
    }
    return true;
  }
  async runSolcast(operation,committing=false){
    if(this.busy||this.payload?.mode==="active")return false;
    if(committing&&this.configurationEditId){
      this.busy=true;
      try{await this._hass.callWS({type:"deye_ems/command",command:"edit_validate",edit_id:this.configurationEditId});}
      catch{this.error="Sesja edycji wygasła. Anuluj kreator i otwórz go ponownie.";this.busy=false;this.render();return false;}
      this.busy=false;
    }
    const sequence=++this.solcastSequence;
    this.solcastBusy=true;this.solcastCommitting=committing;this.busy=true;this.solcastError="";this.render();
    try{await operation(sequence);return sequence===this.solcastSequence;}
    catch{
      if(sequence===this.solcastSequence&&this.solcastOpen)this.solcastError="Nie udało się wykonać kroku konfiguracji. Sprawdź połączenie z HA i spróbuj ponownie.";
      return false;
    }finally{
      if(sequence===this.solcastSequence){
        this.solcastBusy=false;this.solcastCommitting=false;this.busy=false;this.render();
        if(this.solcastFlow?.type==="create_entry"){void this.finishConfigurationEdit();void this.refresh();}
      }
    }
  }
  async openSolcast(){
    if(this.busy)return;
    if(this.tariffOpen)await this.cancelTariff(false);
    if(this.hardwareOpen)await this.cancelHardware(false);
    if(this.sourceOpen)await this.cancelSources(false);
    const cleanup=this.cancelSolcast(false),openingSequence=this.solcastSequence;
    await cleanup;
    if(openingSequence!==this.solcastSequence)return;
    if(!await this.beginConfigurationEdit())return;
    this.solcastOpen=true;
    if(typeof this.payload?.entry_id!=="string"||!this.payload.entry_id){this.solcastError="Poczekaj na odczyt integracji i ponów otwarcie kreatora.";this.render();return;}
    return this.runSolcast(async sequence=>{
      const first=await this._hass.callApi("POST","config/config_entries/options/flow",{handler:this.payload.entry_id});
      if(!this.applySolcastResult(first,sequence))return;
      if(first.type==="menu"&&first.step_id==="init"&&this.solcastFlow.menu_options.includes("solcast")){
        const result=await this._hass.callApi("POST","config/config_entries/options/flow/"+encodeURIComponent(this.solcastFlow.flow_id),{next_step_id:"solcast"});
        this.applySolcastResult(result,sequence);
      }
    });
  }
  async advanceSolcast(data){
    if(!this.solcastOpen||!this.solcastFlow?.flow_id||this.busy||this.payload?.mode==="active")return;
    const id=this.solcastFlow.flow_id;
    const committing=this.solcastFlow.type==="form"&&this.solcastFlow.step_id==="solcast_manual"||data.next_step_id==="solcast_disable";
    if(committing){this.solcastSavedAt=Date.now();this.solcastPreviousPlan=this.payload?.data?.plan?.generated_at;}
    return this.runSolcast(async sequence=>{
      const result=await this._hass.callApi("POST","config/config_entries/options/flow/"+encodeURIComponent(id),data);
      this.applySolcastResult(result,sequence);
    },committing);
  }
  async submitSolcast(){
    if(this.solcastFlow?.type!=="form"||this.busy||this.payload?.mode==="active")return;
    const data={};
    for(const field of this.solcastFlow.data_schema){
      if(field.secret){if(this.solcastSecret)data[field.name]=this.solcastSecret;continue;}
      const value=this.solcastDraft[field.name];
      if(field.type==="boolean")data[field.name]=value===true;
      else if(field.type==="number"){
        if(value===""&&!field.required)continue;
        const number=numeric(value);
        if(number===null||field.min!==undefined&&number<field.min||field.max!==undefined&&number>field.max){this.solcastError="Uzupełnij poprawnie pola liczbowe formularza.";this.render();return;}
        data[field.name]=number;
      }else if(field.type==="select"){
        const option=field.options.find(item=>String(item.value)===String(value));
        if(!option){if(!field.required&&value==="")continue;this.solcastError="Wybierz pozycję z listy.";this.render();return;}
        data[field.name]=option.value;
      }else data[field.name]=String(value??"");
    }
    return this.advanceSolcast(data);
  }
  async refreshAfterSolcast(sequence,attempt=0){
    if(sequence!==this.solcastSequence||!this.solcastOpen)return;
    const request=++this.requestSequence;
    let ready=false;
    try{
      const payload=await this._hass.callWS({type:"deye_ems/status"});
      if(sequence!==this.solcastSequence||request!==this.requestSequence||!this.solcastOpen)return;
      this.payload=this.mergeUpdateStatus(payload);this.error="";
      ready=this.solcastPlanReady();
    }catch{/* Reload can briefly remove the coordinator; status is retried. */}
    if(sequence!==this.solcastSequence||!this.solcastOpen)return;
    this.render();
    if(!ready&&attempt<5)this.solcastRefreshTimer=setTimeout(()=>void this.refreshAfterSolcast(sequence,attempt+1),1000*Math.min(2**attempt,8));
  }
  solcastPlanReady(){
    const plan=this.payload?.data?.plan||{},generated=new Date(plan.generated_at).getTime();
    return this.snapshotFresh()&&plan.quality==="valid"&&plan.status==="ok"&&!this.payload?.data?.planning&&Number.isFinite(generated)&&generated>=this.solcastSavedAt&&plan.generated_at!==this.solcastPreviousPlan;
  }
  solcastFieldHtml(field){
    const value=this.solcastDraft[field.name]??"",label=esc(solcastFields[field.name]),name=esc(field.name),required=field.required?'required':'';
    if(field.type==="boolean")return '<label class="check"><input type="checkbox" data-solcast-field="'+name+'" '+(value===true?'checked':'')+'> '+label+'</label>';
    if(field.type==="select")return '<label>'+label+'<select data-solcast-field="'+name+'" '+required+'><option value="">Wybierz…</option>'+field.options.map(option=>'<option value="'+esc(option.value)+'" '+(String(option.value)===String(value)?'selected':'')+'>'+esc(option.label)+'</option>').join("")+'</select></label>';
    if(field.secret)return '<label>'+label+'<input type="password" data-solcast-field="'+name+'" data-solcast-secret="true" autocomplete="new-password" placeholder="'+(this.solcastSecret?'Wpisany klucz pozostaje w pamięci do zapisu':'Puste pole zachowuje zapisany klucz')+'"></label>';
    const attributes=field.type==="number"?["min","max","step"].filter(key=>field[key]!==undefined).map(key=>key+'="'+field[key]+'"').join(" "):'';
    return '<label>'+label+'<input type="'+(field.type==="number"?'number':'text')+'" data-solcast-field="'+name+'" '+required+' '+attributes+' value="'+esc(value)+'"></label>';
  }
  solcastSettingsHtml(){
    const api=this.payload?.data?.solcast||{},enabled=api.api_enabled===true;
    const saved=api.api_configured===true||enabled,ha=api.status==="ha_entities";
    // A stored key only confirms setup. A cached forecast is usable even
    // when the last refresh failed, so it cannot prove a live connection.
    const setup=enabled?"Pobieranie włączone":saved?"Pobieranie wyłączone":
      ha?"Prognoza z Home Assistanta":api.api_configured===false?"Brak połączenia z Solcast":"Brak informacji";
    const fresh=this.snapshotFresh();
    const status=!fresh?"Brak aktualnego odczytu":!enabled&&ha?"Encje Home Assistanta":
      !enabled?"Brak danych":api.status==="ok"?"Pobrano z Solcast":
      api.status==="cached"?"Z ostatniego pobrania":api.status==="unavailable"?"Prognoza niedostępna":"Oczekiwanie na pobranie";
    const stamp=api.forecast_summary?.source_updated_at,ms=updateTimestamp(stamp);
    const dated=(enabled||ha)&&ms!==null&&ms<=Date.now();
    const rows=[
      ["source",saved?"Solcast jest skonfigurowany":"Źródło prognozy",this.historyValue("solcast_setup",esc(setup),"Konfiguracja Solcast")],
    ];
    // A successful delivery with a date needs only one line. Keep an
    // explicit status for stored, unavailable and pending forecasts.
    if(saved&&!(fresh&&enabled&&api.status==="ok"&&dated)){
      rows.push(["read","Prognoza PV",this.historyValue("solcast_feed",esc(status),"Źródło i stan prognozy PV")]);
    }
    if(dated){
      // For multiple sites Solcast reports the oldest contributing fetch.
      const label=ha?"Ostatnia aktualizacja":"Ostatnie pobranie z Solcast";
      rows.push(["read",label,this.historyValue("solcast_source_updated",esc(time(stamp)),label)]);
    }
    const error=fresh&&enabled&&(api.status==="unavailable"||["ok","cached"].includes(api.status)&&api.reason&&!["ok","poll_interval"].includes(api.reason));
    return (error?this.runtimeNoticeHtml("warning",
      api.reason==="daily_quota_exhausted"?"Limit zapytań API EMS wyczerpany.":"Nie udało się odświeżyć całej prognozy Solcast. Sprawdź prognozę i limit zapytań."):"")+this.infoListHtml("Stan konfiguracji Solcast",rows);
  }
  solcastActionHtml(){
    const api=this.payload?.data?.solcast||{};
    const action=api.api_configured||api.api_enabled?"Zmień ustawienia Solcast":api.status==="ha_entities"?"Ustawienia Solcast w EMS":
      api.api_configured===false?"Połącz z Solcast":"Ustawienia Solcast";
    return this.solcastOpen?'<button id="solcast-cancel" type="button" class="secondary" '+(this.solcastCommitting?'disabled':'')+'>Anuluj kreator</button>':
      '<button id="solcast-open" class="secondary" '+(this.busy?'disabled':'')+'>'+action+'</button>';
  }
  solcastHtml(){
    if(!this.solcastOpen)return "";
    const api=this.payload?.data?.solcast||{};
    const flow=this.solcastFlow,active=this.payload?.mode==="active",disabled=this.busy||active;
    const locked="";
    let body='';
    if(flow?.type==="menu")body='<div class="actions">'+[["solcast_manual",api.api_configured?"Edytuj połączenie":"Wpisz dane połączenia"],["solcast_import","Importuj ustawienia z HA"],["solcast_disable","Wyłącz pobieranie przez EMS"]].filter(([key])=>flow.menu_options.includes(key)).map(([key,label])=>'<button type="button" class="secondary" data-solcast-step="'+key+'" '+(disabled?'disabled':'')+'>'+label+'</button>').join("")+'</div>';
    if(flow?.type==="form")body='<form id="solcast-form">'+flow.errors.map(message=>'<p role="alert" class="notice error" data-severity="error">'+this.noticeSeverityLabel("error")+esc(message)+'</p>').join("")+'<fieldset '+(disabled?'disabled':'')+'><div class="fields">'+flow.data_schema.map(field=>this.solcastFieldHtml(field)).join("")+'</div></fieldset>'+(flow.note?'<p class="notice solcast-note" data-severity="info">'+this.noticeSeverityLabel("info")+esc(flow.note)+'</p>':'')+'<p class="legend">Pobieranie po zapisie może zużyć limit API. Nieznane wykorzystanie pozostaw jako pełny limit doby UTC. Import nie wyłącza pobierania przez inne integracje.</p><div class="actions"><button type="submit" '+(disabled?'disabled':'')+'>'+(flow.step_id==="solcast_import"?'Wczytaj ustawienia do podglądu':'Zapisz i włącz pobieranie API')+'</button></div></form>';
    if(this.solcastConfirmDisable)body='<div role="alert" class="notice" data-severity="info">'+this.noticeSeverityLabel("info")+'Wyłączyć pobieranie prognozy przez EMS? Zapisany klucz i kalibracja pozostaną zachowane.<div class="actions"><button id="solcast-disable-confirm" '+(disabled?'disabled':'')+'>Tak, wyłącz pobieranie</button><button id="solcast-disable-back" class="secondary" '+(this.busy?'disabled':'')+'>Wróć</button></div></div>';
    if(flow?.type==="abort")body='<button id="solcast-reopen" class="secondary" '+(disabled?'disabled':'')+'>Otwórz kreator ponownie</button>';
    return '<div class="solcast-editor"><h3>Konfiguracja Solcast</h3>'+locked+(this.solcastError?'<p role="alert" class="notice error" data-severity="error">'+this.noticeSeverityLabel("error")+esc(this.solcastError)+'</p>':'')+(this.solcastNotice?'<p role="status" class="notice" data-severity="info">'+this.noticeSeverityLabel("info")+esc(this.solcastNotice)+'</p>':'')+(this.solcastBusy?'<p role="status">'+(this.solcastCommitting?'Zapisywanie ustawień w HA…':'Łączenie z kreatorem HA…')+'</p>':'')+body+'</div>';
  }
  bindSolcast(){
    const root=this.shadowRoot;
    root.getElementById("solcast-open")?.addEventListener("click",()=>this.openSolcast());
    root.getElementById("solcast-reopen")?.addEventListener("click",()=>this.openSolcast());
    root.getElementById("solcast-cancel")?.addEventListener("click",()=>this.cancelSolcast());
    root.querySelectorAll("[data-solcast-step]").forEach(button=>button.addEventListener("click",()=>{if(this.busy||this.payload?.mode==="active")return;if(button.dataset.solcastStep==="solcast_disable"){this.solcastConfirmDisable=true;this.render();}else this.advanceSolcast({next_step_id:button.dataset.solcastStep});}));
    root.getElementById("solcast-disable-confirm")?.addEventListener("click",()=>this.advanceSolcast({next_step_id:"solcast_disable"}));
    root.getElementById("solcast-disable-back")?.addEventListener("click",()=>{this.solcastConfirmDisable=false;this.render();});
    root.querySelectorAll("[data-solcast-field]").forEach(input=>input.addEventListener("input",()=>{
      const field=this.solcastFlow?.data_schema.find(item=>item.name===input.dataset.solcastField);
      if(!field)return;
      if(field.secret)this.solcastSecret=input.value;
      else this.solcastDraft[field.name]=field.type==="boolean"?input.checked:input.value;
    }));
    root.getElementById("solcast-form")?.addEventListener("submit",event=>{event.preventDefault();this.submitSolcast();});
  }
  async cancelTariff(render=true,force=false){
    if(this.tariffCommitting&&!force)return;
    ++this.tariffSequence;const id=this.tariffFlow?.flow_id;
    this.tariffOpen=false;this.tariffFlow=null;this.tariffDraft={};this.tariffSelection="";this.tariffError="";this.tariffNotice="";
    if(this.tariffBusy)this.busy=false;
    this.tariffBusy=false;this.tariffCommitting=false;
    if(render)this.render();await this.cleanupSolcastFlow(id);
    if(render)await this.finishConfigurationEdit();
  }
  applyTariffResult(result,sequence){
    if(sequence!==this.tariffSequence||!this.tariffOpen){void this.cleanupSolcastFlow(result?.flow_id);return false;}
    if(!result||!["menu","form","abort","create_entry"].includes(result.type))throw Error("unsupported_flow");
    const previous=this.tariffFlow,flow={type:result.type,flow_id:typeof result.flow_id==="string"?result.flow_id:previous?.flow_id,step_id:result.step_id,fields:[],errors:[],note:""};
    if(result.type==="menu"&&(result.step_id!=="init"||!result.menu_options?.includes("tariff")))throw Error("unsupported_menu");
    if(result.type==="form"){
      const expected={tariff_operator:["operator_id"],tariff_plan:["profile_id","clock_basis"],tariff_confirm:["confirm_tariff"]}[result.step_id];
      if(!expected||!Array.isArray(result.data_schema)||result.data_schema.length!==expected.length)throw Error("unsupported_form");
      const names=new Set();
      flow.fields=result.data_schema.map(field=>{
        const selector=field?.selector||{},type=Object.keys(selector)[0],confirm=result.step_id==="tariff_confirm";
        if(!field||Object.keys(selector).length!==1||names.has(field.name)||!expected.includes(field.name)||field.required!==true||
          (confirm?type!=="boolean":type!=="select"||selector.select?.multiple===true))throw Error("unsupported_field");
        names.add(field.name);
        const value=Object.hasOwn(field,"default")?field.default:field.description?.suggested_value;
        let options=type==="select"&&Array.isArray(selector.select.options)?selector.select.options.slice(0,128).map(option=>typeof option==="string"?{value:option,label:option}:{value:option?.value,label:typeof option?.label==="string"?option.label:option?.value}):[];
        if(field.name==="operator_id")options=options.filter(option=>option.value==="tauron_dystrybucja");
        if(field.name==="profile_id")options=options.filter(option=>TAURON_TARIFF_IDS.has(option.value));
        if(type==="select"&&(!options.length||options.some(option=>typeof option.value!=="string"||!option.value||option.value.length>200||typeof option.label!=="string")||new Set(options.map(option=>option.value)).size!==options.length))throw Error("unsupported_options");
        if(field.name==="clock_basis"&&options.some(option=>!["local","fixed_cet"].includes(option.value)))throw Error("unsupported_clock");
        return {name:field.name,type,options,required:true,value:type==="boolean"?false:field.name==="operator_id"?"tauron_dystrybucja":typeof value==="string"&&options.some(option=>option.value===value)?value:""};
      });
      if(expected.some(name=>!names.has(name)))throw Error("incomplete_form");
      const retain=previous?.type==="form"&&previous.step_id===flow.step_id;
      this.tariffDraft=Object.fromEntries(flow.fields.map(field=>[field.name,retain&&Object.hasOwn(this.tariffDraft,field.name)?this.tariffDraft[field.name]:field.value]));
      if(flow.step_id==="tariff_plan")this.updateTariffSelection(flow);
      flow.errors=Object.values(result.errors||{}).map(code=>Object.hasOwn(tariffMessages,code)?tariffMessages[code]:"Sprawdź taryfę TAURON, zegar i warunki umowy. Ustawienia nie zostały zapisane.");
      if(typeof result.description_placeholders?.tariff_preview==="string")flow.note=this.tariffNoticeText(result.description_placeholders.tariff_preview);
      else if(typeof result.description_placeholders?.tariff_notices==="string"&&result.description_placeholders.tariff_notices)flow.note="Pozycje niedostępne do sterowania: "+result.description_placeholders.tariff_notices.replaceAll("unverified_region_schedule","brak zweryfikowanego harmonogramu dla regionu").replaceAll("dynamic_feed_required","wymaga zewnętrznego źródła aktualnych cen / stref");
    }
    if(result.type==="abort")this.tariffError=Object.hasOwn(tariffMessages,result.reason)?tariffMessages[result.reason]:"Kreator zakończono bez zapisu. Otwórz go ponownie, aby sprawdzić taryfę.";
    if(result.type==="create_entry"){
      flow.flow_id=null;this.tariffSelection="";this.savedWizard("tariff","taryfę");
    }
    this.tariffFlow=flow;return true;
  }
  async runTariff(operation,committing=false){
    if(this.busy||this.payload?.mode==="active")return false;
    if(committing&&this.configurationEditId){
      this.busy=true;
      try{await this._hass.callWS({type:"deye_ems/command",command:"edit_validate",edit_id:this.configurationEditId});}
      catch{this.error="Sesja edycji wygasła. Anuluj kreator i otwórz go ponownie.";this.busy=false;this.render();return false;}
      this.busy=false;
    }
    const sequence=++this.tariffSequence;this.tariffBusy=true;this.tariffCommitting=committing;this.busy=true;this.tariffError="";this.render();
    try{await operation(sequence);return sequence===this.tariffSequence;}
    catch{if(sequence===this.tariffSequence&&this.tariffOpen)this.tariffError="Nie udało się otworzyć lub zapisać taryfy. Sprawdź połączenie z HA i aktualną wersję integracji.";return false;}
    finally{if(sequence===this.tariffSequence){this.tariffBusy=false;this.tariffCommitting=false;this.busy=false;this.render();if(this.tariffFlow?.type==="create_entry"){void this.finishConfigurationEdit();void this.refresh();}}}
  }
  async readTariffCatalog(sequence){
    try{
      const result=await this._hass.callWS({type:"deye_ems/tariff_catalog"});
      if(sequence!==this.tariffSequence||!this.tariffOpen||result?.backend_version!==this.payload?.backend_version||!Array.isArray(result.operators)||!Array.isArray(result.profiles))return;
      const operators=result.operators.slice(0,16).filter(row=>row&&row.operator_id==="tauron_dystrybucja"&&typeof row.label==="string").map(row=>({operator_id:row.operator_id,label:row.label}));
      const profiles=result.profiles.slice(0,128).filter(row=>row&&TAURON_TARIFF_IDS.has(row.profile_id)&&row.operator_id==="tauron_dystrybucja"&&typeof row.label==="string").map(row=>({profile_id:row.profile_id,operator_id:row.operator_id,label:row.label,tariff:typeof row.tariff==="string"?row.tariff:"",supported:row.supported===true,runtime_allowed:row.runtime_allowed===true}));
      this.tariffCatalog={operators,profiles};
    }catch{/* The native wizard validates its own choices if optional catalog lookup fails. */}
  }
  async openTariff(){
    if(this.busy)return;
    if(this.solcastOpen)await this.cancelSolcast(false);
    if(this.sourceOpen)await this.cancelSources(false);
    if(this.hardwareOpen)await this.cancelHardware(false);
    const cleanup=this.cancelTariff(false),sequence=this.tariffSequence;await cleanup;if(sequence!==this.tariffSequence)return;
    if(!await this.beginConfigurationEdit())return;
    this.tariffOpen=true;
    if(typeof this.payload?.entry_id!=="string"||!this.payload.entry_id){this.tariffError="Poczekaj na odczyt integracji i ponów otwarcie kreatora.";this.render();return;}
    return this.runTariff(async request=>{
      await this.readTariffCatalog(request);
      if(request!==this.tariffSequence||!this.tariffOpen)return;
      const first=await this._hass.callApi("POST","config/config_entries/options/flow",{handler:this.payload.entry_id});
      if(!this.applyTariffResult(first,request)||first.type!=="menu")return;
      const result=await this._hass.callApi("POST","config/config_entries/options/flow/"+encodeURIComponent(this.tariffFlow.flow_id),{next_step_id:"tariff"});
      this.applyTariffResult(result,request);
    });
  }
  async submitTariff(){
    if(this.tariffFlow?.type!=="form"||!this.tariffFlow.flow_id||this.busy||this.payload?.mode==="active")return;
    const data={},id=this.tariffFlow.flow_id,confirm=this.tariffFlow.step_id==="tariff_confirm";
    for(const field of this.tariffFlow.fields){
      if(field.type==="boolean"){
        if(this.tariffDraft[field.name]!==true){this.tariffError=tariffMessages.confirm_tariff_required;this.render();return;}
        data[field.name]=true;
      }else{
        const value=String(this.tariffDraft[field.name]??"").trim();
        if(!field.options.some(option=>option.value===value)){this.tariffError="Wybierz taryfę TAURON i potwierdź zegar licznika.";this.render();return;}
        data[field.name]=value;
      }
    }
    return this.runTariff(async sequence=>{const result=await this._hass.callApi("POST","config/config_entries/options/flow/"+encodeURIComponent(id),data);this.applyTariffResult(result,sequence);},confirm);
  }
  updateTariffSelection(flow=this.tariffFlow){
    // Keep the display label when the confirmation step replaces the select fields.
    const options=flow?.fields.find(field=>field.name==="profile_id")?.options;
    this.tariffSelection=options?.find(option=>option.value===this.tariffDraft.profile_id)?.label||"";
    const value=this.shadowRoot.getElementById("tariff-selected");
    if(value)value.textContent=this.tariffSelection||"Nie wybrano taryfy";
  }
  tariffSelectionHtml(){
    // Only the engine snapshot identifies the saved calendar. Preview and failed writes leave it intact.
    const calendar=this.payload?.options?.tariff_calendar;
    const saved=calendar?.tariff||calendar?.label;
    const savedLabel=saved?[calendar.operator_label,saved].filter(Boolean).join(" · "):"Brak odczytu zapisanej taryfy";
    const selected=this.tariffOpen?'<p role="status">Wybrana taryfa: <b id="tariff-selected">'+esc(this.tariffSelection||"Nie wybrano taryfy")+'</b></p>':'';
    return '<p>Zapisana taryfa: <b>'+this.historyValue("saved_tariff",esc(savedLabel),"Zapisana taryfa")+'</b></p>'+selected;
  }
  tariffActionHtml(){
    if(this.tariffOpen)return '<button id="tariff-cancel" type="button" class="secondary" '+(this.tariffCommitting?'disabled':'')+'>Anuluj kreator</button>';
    return '<button id="tariff-open" class="secondary" '+(this.busy?'disabled':'')+'>'+(this.payload?.options?.tariff_contract_confirmed===true?"Zmień taryfę":"Wybierz taryfę TAURON")+'</button>';
  }
  tariffEditorHtml(){
    if(!this.tariffOpen)return "";
    const flow=this.tariffFlow,active=this.payload?.mode==="active",disabled=this.busy||active;
    let body="";
    if(flow?.type==="form"){
      const fields=flow.fields.map(field=>field.name==="operator_id"?'<p>Operator: <b>TAURON Dystrybucja</b></p>':field.type==="boolean"?'<label class="check"><input type="checkbox" data-tariff-field="'+esc(field.name)+'" '+(this.tariffDraft[field.name]===true?'checked':'')+'>'+esc(tariffLabels[field.name])+'</label>':'<label>'+esc(tariffLabels[field.name])+'<select data-tariff-field="'+esc(field.name)+'" required><option value="" disabled '+(!this.tariffDraft[field.name]?'selected':'')+'>Wybierz…</option>'+field.options.map(option=>'<option value="'+esc(option.value)+'" '+(option.value===this.tariffDraft[field.name]?'selected':'')+'>'+esc(option.label)+'</option>').join("")+'</select></label>').join("");
      const stages={tariff_operator:"Dostępny operator: TAURON Dystrybucja. Wybierz taryfę zgodną z umową.",tariff_plan:"Wybierz taryfę i zegar potwierdzony dla Twojego licznika. Czas lokalny zmienia się lato/zima; stały CET pozostaje czasem zimowym. Podgląd nie zapisuje ustawień.",tariff_confirm:"Sprawdź harmonogram, dni wolne, sezon i zegar. Zapis zmieni wyłącznie profil taryfy i jego potwierdzenia; pozostałe ustawienia zostaną zachowane."};
      const buttons={tariff_operator:"Wybierz taryfę",tariff_plan:"Pokaż harmonogram",tariff_confirm:"Zapisz potwierdzoną taryfę"};
      body+='<form id="tariff-form">'+(flow.note?'<p class="notice solcast-note" data-severity="info">'+this.noticeSeverityLabel("info")+esc(flow.note)+'</p>':'')+flow.errors.map(error=>'<p role="alert" class="notice error" data-severity="error">'+this.noticeSeverityLabel("error")+esc(error)+'</p>').join("")+'<fieldset '+(disabled?'disabled':'')+'><div class="fields">'+fields+'</div></fieldset>'+'<p class="legend">'+stages[flow.step_id]+'</p><button type="submit" '+(disabled?'disabled':'')+'>'+buttons[flow.step_id]+'</button></form>';
    }
    if(flow?.type==="abort")body+='<button id="tariff-reopen" class="secondary" '+(disabled?'disabled':'')+'>Otwórz kreator ponownie</button>';
    return '<div class="tariff-editor"><h3>Taryfa TAURON</h3><p>Operator: <b>TAURON Dystrybucja</b> · dostępne taryfy: G11, G13, G12w i G12.</p>'+(this.tariffError?'<p role="alert" class="notice error" data-severity="error">'+this.noticeSeverityLabel("error")+esc(this.tariffError)+'</p>':'')+(this.tariffNotice?'<p role="status" class="notice" data-severity="info">'+this.noticeSeverityLabel("info")+esc(this.tariffNotice)+'</p>':'')+(this.tariffBusy?'<p role="status">'+(this.tariffCommitting?'Zapisywanie taryfy w HA…':'Otwieranie podglądu taryfy…')+'</p>':'')+body+'</div>';
  }
  bindTariff(){
    const root=this.shadowRoot;
    root.getElementById("tariff-open")?.addEventListener("click",()=>this.openTariff());
    root.getElementById("tariff-reopen")?.addEventListener("click",()=>this.openTariff());
    root.getElementById("tariff-cancel")?.addEventListener("click",()=>this.cancelTariff());
    root.querySelectorAll("[data-tariff-field]").forEach(input=>input.addEventListener("input",()=>{this.tariffDraft[input.dataset.tariffField]=input.type==="checkbox"?input.checked:input.value;
      if(input.dataset.tariffField==="profile_id")this.updateTariffSelection();
    }));
    root.getElementById("tariff-form")?.addEventListener("submit",event=>{event.preventDefault();return this.submitTariff();});
  }
  async cancelHardware(render=true,force=false){
    if(this.hardwareCommitting&&!force)return;
    ++this.hardwareSequence;const id=this.hardwareFlow?.flow_id;
    this.hardwareOpen=false;this.hardwareFlow=null;this.hardwareDraft={};this.hardwareError="";this.hardwareNotice="";
    if(this.hardwareBusy)this.busy=false;
    this.hardwareBusy=false;this.hardwareCommitting=false;
    if(render)this.render();await this.cleanupSolcastFlow(id);
    if(render)await this.finishConfigurationEdit();
  }
  applyHardwareResult(result,sequence){
    if(sequence!==this.hardwareSequence||!this.hardwareOpen){void this.cleanupSolcastFlow(result?.flow_id);return false;}
    if(!result||!["menu","form","abort","create_entry"].includes(result.type))throw Error("unsupported_flow");
    const previous=this.hardwareFlow,flow={type:result.type,flow_id:typeof result.flow_id==="string"?result.flow_id:previous?.flow_id,step_id:result.step_id,fields:[],errors:[],note:""};
    if(result.type==="menu"&&(result.step_id!=="init"||!result.menu_options?.includes("inverter")))throw Error("unsupported_menu");
    if(result.type==="form"){
      if(!["inverter","inverter_confirm"].includes(result.step_id)||!Array.isArray(result.data_schema)||!result.data_schema.length)throw Error("unsupported_form");
      const names=new Set();
      flow.fields=result.data_schema.map(field=>{
        const selector=field?.selector||{},type=Object.keys(selector)[0],confirm=result.step_id==="inverter_confirm";
        if(!field||Object.keys(selector).length!==1||names.has(field.name)||!Object.hasOwn(hardwareLabels,field.name)||
          (field.name==="confirm_model"? !confirm||type!=="boolean":type!=="select"||((field.name==="inverter_phase")!==confirm)))throw Error("unsupported_field");
        names.add(field.name);
        const value=Object.hasOwn(field,"default")?field.default:field.description?.suggested_value;
        const options=type==="select"&&Array.isArray(selector.select.options)?selector.select.options.map(option=>typeof option==="string"?{value:option,label:option}:{value:option?.value,label:String(option?.label??option?.value)}):[];
        if(type==="select"&&(!options.length||options.some(option=>typeof option.value!=="string")))throw Error("unsupported_options");
        return {name:field.name,type,options,required:field.required===true,value:type==="boolean"?false:typeof value==="string"?value:""};
      });
      const expected=result.step_id==="inverter_confirm"?["confirm_model",...(names.has("inverter_phase")?["inverter_phase"]:[])]:["inverter_model","inverter_phases","connection_phases"];
      if(expected.some(name=>!names.has(name))||names.size!==expected.length)throw Error("incomplete_form");
      const retain=previous?.type==="form"&&previous.step_id===flow.step_id;
      this.hardwareDraft=Object.fromEntries(flow.fields.map(field=>[field.name,retain&&Object.hasOwn(this.hardwareDraft,field.name)?this.hardwareDraft[field.name]:field.value]));
      flow.errors=Object.values(result.errors||{}).map(code=>Object.hasOwn(hardwareMessages,code)?hardwareMessages[code]:"Sprawdź wybór modelu i parametry instalacji.");
      if(typeof result.description_placeholders?.model_preview==="string")flow.note=result.description_placeholders.model_preview;
    }
    if(result.type==="abort")this.hardwareError=Object.hasOwn(hardwareMessages,result.reason)?hardwareMessages[result.reason]:"Kreator został zakończony. Otwórz go ponownie, aby sprawdzić konfigurację.";
    if(result.type==="create_entry"){
      flow.flow_id=null;this.savedWizard("hardware","model falownika");
    }
    this.hardwareFlow=flow;return true;
  }
  async runHardware(operation,committing=false){
    if(this.busy||this.payload?.mode==="active")return false;
    if(committing&&this.configurationEditId){
      this.busy=true;
      try{await this._hass.callWS({type:"deye_ems/command",command:"edit_validate",edit_id:this.configurationEditId});}
      catch{this.error="Sesja edycji wygasła. Anuluj kreator i otwórz go ponownie.";this.busy=false;this.render();return false;}
      this.busy=false;
    }
    const sequence=++this.hardwareSequence;this.hardwareBusy=true;this.hardwareCommitting=committing;this.busy=true;this.hardwareError="";this.render();
    try{await operation(sequence);return sequence===this.hardwareSequence;}
    catch{if(sequence===this.hardwareSequence&&this.hardwareOpen)this.hardwareError="Nie udało się otworzyć lub zapisać modelu. Sprawdź połączenie z HA i spróbuj ponownie.";return false;}
    finally{if(sequence===this.hardwareSequence){this.hardwareBusy=false;this.hardwareCommitting=false;this.busy=false;this.render();if(this.hardwareFlow?.type==="create_entry"){void this.finishConfigurationEdit();void this.refresh();}}}
  }
  async openHardware(){
    if(this.busy)return;
    if(this.tariffOpen)await this.cancelTariff(false);
    if(this.solcastOpen)await this.cancelSolcast(false);
    if(this.sourceOpen)await this.cancelSources(false);
    const cleanup=this.cancelHardware(false),sequence=this.hardwareSequence;await cleanup;if(sequence!==this.hardwareSequence)return;
    if(!await this.beginConfigurationEdit())return;
    this.hardwareOpen=true;
    if(typeof this.payload?.entry_id!=="string"||!this.payload.entry_id){this.hardwareError="Poczekaj na odczyt integracji i ponów otwarcie kreatora.";this.render();return;}
    return this.runHardware(async request=>{
      const first=await this._hass.callApi("POST","config/config_entries/options/flow",{handler:this.payload.entry_id});
      if(!this.applyHardwareResult(first,request)||first.type!=="menu")return;
      const result=await this._hass.callApi("POST","config/config_entries/options/flow/"+encodeURIComponent(this.hardwareFlow.flow_id),{next_step_id:"inverter"});
      this.applyHardwareResult(result,request);
    });
  }
  async submitHardware(){
    if(this.hardwareFlow?.type!=="form"||!this.hardwareFlow.flow_id||this.busy||this.payload?.mode==="active")return;
    const id=this.hardwareFlow.flow_id,data={},confirm=this.hardwareFlow.step_id==="inverter_confirm";
    for(const field of this.hardwareFlow.fields){
      if(field.type==="boolean"){
        if(this.hardwareDraft[field.name]!==true){this.hardwareError=hardwareMessages.confirm_model_required;this.render();return;}
        data[field.name]=true;
      }else{
        const value=String(this.hardwareDraft[field.name]??"").trim();
        if(!field.options.some(option=>option.value===value)){this.hardwareError="Wybierz poprawne pozycje z list modelu, faz i przyłącza.";this.render();return;}
        data[field.name]=value;
      }
    }
    return this.runHardware(async sequence=>{
      const result=await this._hass.callApi("POST","config/config_entries/options/flow/"+encodeURIComponent(id),data);
      this.applyHardwareResult(result,sequence);
    },confirm);
  }
  hardwareEditorHtml(){
    if(!this.hardwareOpen)return "";
    const flow=this.hardwareFlow,active=this.payload?.mode==="active",disabled=this.busy||active;
    const observation="";
    let body="";
    if(flow?.type==="form"){
      const fields=flow.fields.map(field=>field.type==="boolean"?'<label class="check"><input type="checkbox" data-hardware-field="'+esc(field.name)+'" '+(this.hardwareDraft[field.name]===true?'checked':'')+'>'+esc(hardwareLabels[field.name])+'</label>':'<label>'+esc(hardwareLabels[field.name])+'<select data-hardware-field="'+esc(field.name)+'" '+(field.required?'required':'')+'>'+field.options.map(option=>'<option value="'+esc(option.value)+'" '+(option.value===this.hardwareDraft[field.name]?'selected':'')+'>'+esc(option.label)+'</option>').join("")+'</select></label>').join("");
      body+='<form id="hardware-form">'+(flow.note?'<p class="notice solcast-note" data-severity="info">'+this.noticeSeverityLabel("info")+esc(flow.note)+'</p>':'')+flow.errors.map(error=>'<p role="alert" class="notice error" data-severity="error">'+this.noticeSeverityLabel("error")+esc(error)+'</p>').join("")+'<fieldset '+(disabled?'disabled':'')+'><div class="fields">'+fields+'</div></fieldset>'+'<p class="legend">'+(flow.step_id==="inverter"?'Wybór modelu określa liczbę faz falownika. Dla modelu własnego ustaw ją ręcznie. Dla falownika jednofazowego na przyłączu trójfazowym wybór fazy pojawi się w następnym kroku. Podgląd nie zapisuje konfiguracji.':'Sprawdź model i moc na fazę w podglądzie. Zapis zachowa rezerwę SoC, topologię oraz przypisania encji; po zapisie silnik sprawdzi warunki automatycznego włączenia.')+'</p><button type="submit" '+(disabled?'disabled':'')+'>'+(flow.step_id==="inverter"?'Pokaż parametry modelu':'Zapisz model i ograniczenia')+'</button></form>';
    }
    if(flow?.type==="abort")body+='<button id="hardware-reopen" class="secondary" '+(disabled?'disabled':'')+'>Otwórz kreator ponownie</button>';
    return '<div class="hardware-editor">'+observation+(this.hardwareError?'<p role="alert" class="notice error" data-severity="error">'+this.noticeSeverityLabel("error")+esc(this.hardwareError)+'</p>':'')+(this.hardwareNotice?'<p role="status" class="notice" data-severity="info">'+this.noticeSeverityLabel("info")+esc(this.hardwareNotice)+'</p>':'')+(this.hardwareBusy?'<p role="status">'+(this.hardwareCommitting?'Zapisywanie modelu w HA…':'Łączenie z kreatorem HA…')+'</p>':'')+body+'</div>';
  }
  bindHardware(){
    const root=this.shadowRoot;
    root.getElementById("hardware-open")?.addEventListener("click",()=>this.openHardware());
    root.getElementById("hardware-reopen")?.addEventListener("click",()=>this.openHardware());
    root.getElementById("hardware-cancel")?.addEventListener("click",()=>this.cancelHardware());
    root.querySelectorAll("[data-hardware-field]").forEach(input=>input.addEventListener("input",()=>{this.hardwareDraft[input.dataset.hardwareField]=input.type==="checkbox"?input.checked:input.value;}));
    root.getElementById("hardware-form")?.addEventListener("submit",event=>{event.preventDefault();return this.submitHardware();});
  }
  async cancelSources(render=true,force=false){
    if(this.sourceCommitting&&!force)return;
    this.sourceSequence=(this.sourceSequence||0)+1;
    const id=this.sourceFlow?.flow_id;
    this.sourceEditGroup=null;this.sourceProfileEdit=false;this.sourceReview=null;
    this.sourceOpen=false;this.sourceFlow=null;this.sourceDraft={};this.sourceError="";this.sourceNotice="";
    if(this.sourceBusy)this.busy=false;
    this.sourceBusy=false;this.sourceCommitting=false;
    if(render)this.render();
    await this.cleanupSolcastFlow(id);
    if(render)await this.finishConfigurationEdit();
  }
  applySourcesResult(result,sequence){
    if(sequence!==this.sourceSequence||!this.sourceOpen){void this.cleanupSolcastFlow(result?.flow_id);return false;}
    if(!result||!["menu","form","abort","create_entry"].includes(result.type))throw Error("unsupported_flow");
    const previous=this.sourceFlow;
    const flow={type:result.type,flow_id:typeof result.flow_id==="string"?result.flow_id:previous?.flow_id,step_id:result.step_id,fields:[],errors:[],note:""};
    if(result.type==="menu"&&(result.step_id!=="init"||!result.menu_options?.includes(this.sourceEditGroup?"source_group":this.sourceProfileEdit?"entity_prefix":"sources")))throw Error("unsupported_menu");
    if(result.type==="form"){
      if(!["entity_prefix","sources"].includes(result.step_id)||!Array.isArray(result.data_schema)||!result.data_schema.length)throw Error("unsupported_form");
      flow.fields=result.data_schema.map(field=>{
        const prefix=result.step_id==="entity_prefix",selector=field?.selector||{},type=Object.keys(selector)[0];
        if(!field||Object.keys(selector).length!==1||
          (prefix?!(field.name==="entity_prefix"&&type==="text"||field.name==="battery_source_profile"&&type==="select"):type!=="entity"||!/^[a-z][a-z0-9_]*$/.test(field.name)))throw Error("unsupported_field");
        // HA may place the restriction under filter. A null default is
        // not an instruction to erase an existing suggested entity.
        const config=selector.entity||{},filters=[config.filter||[]].flat();
        const domains=[config.domain??filters.flatMap(item=>item?.domain??[])].flat();
        const value=field.default??field.description?.suggested_value??field.suggested_value;
        const options=type==="select"&&Array.isArray(selector.select.options)?selector.select.options.map(option=>typeof option==="string"?{value:option,label:option}:{value:option?.value,label:String(option?.label??option?.value)}):[];
        if(type==="select"&&(!options.length||options.some(option=>typeof option.value!=="string")))throw Error("unsupported_options");
        return {name:field.name,type,options,required:field.required===true,domains:domains.filter(item=>/^[a-z_]+$/.test(item)),value:typeof value==="string"?value:""};
      });
      const retain=previous?.type==="form"&&previous.step_id===flow.step_id;
      if(this.sourceEditGroup){
        // A group form may never submit fields from another group or a
        // legacy full-mapping response. Keep the saved baseline after errors.
        const keys=sourceGroups.find(([id])=>id===this.sourceEditGroup)?.[3];
        if(flow.step_id!=="sources"||!keys||!flow.fields.length||flow.fields.some(field=>!keys.includes(field.name)))throw Error("unsupported_group");
        flow.original=retain?previous.original:Object.fromEntries(flow.fields.map(field=>[field.name,field.value]));
      }
      // The applied profile still belongs to the read-only table while
      // the preview is open. Remember the choice for this draft separately.
      if(result.step_id==="sources")flow.profile=retain?previous.profile:this.sourceDraft.battery_source_profile||this.payload?.options?.battery_source_profile;
      this.sourceDraft=Object.fromEntries(flow.fields.map(field=>[field.name,retain&&Object.hasOwn(this.sourceDraft,field.name)?this.sourceDraft[field.name]:field.value]));
      flow.errors=Object.entries(result.errors||{}).map(([name,code])=>{
        const label=flow.fields.some(field=>field.name===name)?this.sourceFieldLabel(name)+" — ":"";
        const entity=flow.fields.some(field=>field.name===name&&field.type==="entity")?this.sourceDraft[name]:"";
        return label+(entity?entity+" — ":"")+(typeof code==="string"&&Object.hasOwn(sourceMessages,code)?sourceMessages[code]:"Sprawdź przypisania i spróbuj ponownie.");
      });
      if(typeof result.description_placeholders?.prefix_preview==="string")flow.note=result.description_placeholders.prefix_preview;
    }
    if(result.type==="abort")this.sourceError=Object.hasOwn(sourceMessages,result.reason)?sourceMessages[result.reason]:"Kreator został zakończony. Otwórz go ponownie, aby spróbować jeszcze raz.";
    if(result.type==="create_entry"){
      flow.flow_id=null;this.savedWizard("source",this.sourceEditGroup?"przypisania grupy":this.sourceProfileEdit?"profil i przypisania":"przypisania");
      this.sourceEditGroup=null;this.sourceReview=null;
    }
    this.sourceFlow=flow;return true;
  }
  sourceFailure(error,committing){
    // Native schema violations arrive as HTTP 400 before the options step
    // runs. Only display labels from this form, never the raw server body.
    const rejected=error?.body?.errors??error?.errors??error?.data?.errors;
    const fields=this.sourceFlow?.fields?.filter(field=>Object.hasOwn(rejected||{},field.name))||[];
    if(fields.length)return "HA odrzucił pola „"+fields.map(field=>this.sourceFieldLabel(field.name)).join("”, „")+"”. Sprawdź typ i identyfikator encji. Wpisane wartości zachowano.";
    const status=Number(error?.status_code??error?.status);
    if(status===401||status===403)return "Brak uprawnień do zmiany konfiguracji. Sprawdź sesję administratora HA.";
    if(status===404)return "Sesja kreatora wygasła. Otwórz kreator ponownie.";
    if(status===400||rejected)return "HA odrzucił formularz. Sprawdź przypisania i typy encji. Wpisane wartości zachowano.";
    if(committing)return "HA nie potwierdził zapisu. Sprawdź bieżące przypisania przed ponowną próbą.";
    return "Nie udało się pobrać formularza. Sprawdź połączenie z HA oraz wersje panelu i integracji.";
  }
  async runSources(operation,committing=false){
    if(this.busy||this.payload?.mode==="active")return false;
    if(committing&&this.configurationEditId){
      this.busy=true;
      try{await this._hass.callWS({type:"deye_ems/command",command:"edit_validate",edit_id:this.configurationEditId});}
      catch{this.error="Sesja edycji wygasła. Anuluj kreator i otwórz go ponownie.";this.busy=false;this.render();return false;}
      this.busy=false;
    }
    const sequence=++this.sourceSequence;
    this.sourceBusy=true;this.sourceCommitting=committing;this.busy=true;this.sourceError="";this.render();
    try{await operation(sequence);return sequence===this.sourceSequence;}
    catch(error){
      if(sequence===this.sourceSequence&&this.sourceOpen)this.sourceError=this.sourceFailure(error,committing);
      return false;
    }
    finally{if(sequence===this.sourceSequence){this.sourceBusy=false;this.sourceCommitting=false;this.busy=false;this.render();if(this.sourceFlow?.type==="create_entry"){void this.finishConfigurationEdit();void this.refresh();}}}
  }
  async openSources(group=null,profileEdit=group===null){
    if(this.busy)return;
    if(this.tariffOpen)await this.cancelTariff(false);
    if(this.hardwareOpen)await this.cancelHardware(false);
    if(this.solcastOpen)await this.cancelSolcast(false);
    const cleanup=this.cancelSources(false),sequence=this.sourceSequence;
    await cleanup;if(sequence!==this.sourceSequence)return;
    this.sourceEditGroup=group;
    this.sourceProfileEdit=profileEdit;
    if(!await this.beginConfigurationEdit())return;
    this.sourceOpen=true;
    if(typeof this.payload?.entry_id!=="string"||!this.payload.entry_id){this.sourceError="Poczekaj na odczyt integracji i ponów otwarcie kreatora.";this.render();return;}
    return this.runSources(async request=>{
      const first=await this._hass.callApi("POST","config/config_entries/options/flow",{handler:this.payload.entry_id});
      if(!this.applySourcesResult(first,request))return;
      if(first.type!=="menu")return;
      const route="config/config_entries/options/flow/"+encodeURIComponent(this.sourceFlow.flow_id);
      let result=await this._hass.callApi("POST",route,{next_step_id:group?"source_group":profileEdit?"entity_prefix":"sources"});
      if(group&&result.type!=="abort"){
        if(request!==this.sourceSequence||!this.sourceOpen)return;
        if(result.type!=="form"||result.step_id!=="source_group"||result.flow_id!==this.sourceFlow.flow_id)throw Error("unsupported_group");
        result=await this._hass.callApi("POST",route,{group});
      }
      this.applySourcesResult(result,request);
    });
  }
  async submitSources(){
    if(this.sourceFlow?.type!=="form"||!this.sourceFlow.flow_id||this.busy||this.payload?.mode==="active")return;
    const id=this.sourceFlow.flow_id,data={};
    for(const field of this.sourceFlow.fields){
      const value=String(this.sourceDraft[field.name]??"").trim();
      if(field.type==="select"&&!field.options.some(option=>option.value===value)){this.sourceError="Wybierz źródło danych baterii z listy.";this.render();return;}
      if(field.type==="entity"&&value){
        const valid=/^[a-z][a-z0-9_]*\.[a-z0-9_]+$/.test(value);
        if(!valid||(field.domains.length&&!field.domains.includes(value.split(".")[0]))){
          const expected=field.domains.length?field.domains.map(domain=>domain+".…").join(" lub "):"domena.nazwa";
          this.sourceError=this.sourceFieldLabel(field.name)+" — wpisz identyfikator encji w formacie "+expected+".";
          this.render();return;
        }
      }
      if(value||field.required)data[field.name]=value;
    }
    if(this.sourceEditGroup){
      // A review is local. Never submit a draft that changed since it was
      // displayed. Omitted optional fields explicitly clear a mapping in HA.
      const changes=this.sourceFlow.fields.filter(({name})=>(data[name]||"")!==this.sourceFlow.original[name]);
      if(!changes.length){this.sourceError=sourceMessages.source_group_unchanged;this.render();return;}
      if(this.sourceReview?.signature!==JSON.stringify(data)){
        this.sourceError="";
        this.sourceReview={signature:JSON.stringify(data),changes:changes.map(({name})=>({
          name,before:this.sourceFlow.original[name],after:data[name]||""}))};
        this.render();return;
      }
      this.sourceReview=null;
    }
    // Prefix submission only previews HA's proposed mappings. Only the sources
    // form confirmation saves them. HA requires empty optional entity selectors
    // to be omitted; the native sources step clears those omitted selections.
    return this.runSources(async sequence=>{
      const result=await this._hass.callApi("POST","config/config_entries/options/flow/"+encodeURIComponent(id),data);
      this.applySourcesResult(result,sequence);
    },this.sourceFlow.step_id==="sources");
  }
  sourceFieldLabel(name){
    if(name==="entity_prefix")return "Prefiks encji Deye";
    if(name==="battery_source_profile")return "Źródło danych baterii";
    if(Object.hasOwn(sourceLabels,name))return sourceLabels[name];
    const phase=/^(grid|load|ct_grid)_l([123])_power$/.exec(name),tou=/^tou_(soc|gc|time)_([1-6])$/.exec(name);
    if(phase)return ({grid:"GRID",load:"LOAD",ct_grid:"CT"})[phase[1]]+" — moc L"+phase[2];
    if(tou)return "TOU "+tou[2]+" — "+({soc:"cel SoC",gc:"ładowanie z sieci",time:"godzina"})[tou[1]];
    return name.replaceAll("_"," ");
  }
  sourceReading(entity){
    // Use HA's own state for this mapping. Never copy a planner estimate
    // or another source's value into an unavailable or unassigned row.
    const state=this._hass?.states?.[entity],raw=String(state?.state??"").trim();
    if(!state||raw==="unavailable")return "Niedostępna";
    if(!raw||raw==="unknown")return "Brak odczytu";
    if(numeric(raw)!==null){
      const unit=state.attributes?.unit_of_measurement;
      return num(raw,6)+(typeof unit==="string"&&unit?" "+unit:"");
    }
    if(entity.startsWith("time.")&&/^\d\d:\d\d(:\d\d)?$/.test(raw))return raw;
    const names={on:"Wł.",off:"Wył.","load first":"Najpierw dom","battery first":"Najpierw bateria",
      "zero export to load":"Zero Export To Load","zero export to ct":"Zero Export To CT",
      "selling first":"Priorytet sprzedaży"};
    const key=raw.toLowerCase().replaceAll("_"," ");
    if(Object.hasOwn(names,key))return names[key];
    // Unknown device status codes are not user-facing text.
    const formatted=this._hass?.formatEntityState?.(state);
    return typeof formatted==="string"&&formatted!==raw&&!formatted.includes("_")?formatted:"Sprawdź stan w HA";
  }
  sourceRecordHtml(key,entity,description){
    const label=description||(key==="battery_low_soc"?"Próg niskiego SoC":this.sourceFieldLabel(key));
    let reading,identifier="";
    if(!entity)reading='<span class="source-empty">Nie przypisano</span>';
    else if(typeof entity!=="string"||!/^\w+\.\w+$/.test(entity)){
      reading='<span class="source-missing">Sprawdź przypisanie</span>';
    }else{
      const raw=this._hass?.states?.[entity]?.state;
      const alarm=key==="battery_alarm"||key==="battery_fault";
      const value=alarm&&raw==="off"?"Brak":alarm&&raw==="on"?"Aktywny":this.sourceReading(entity);
      const missing=(alarm&&raw==="on")||["Niedostępna","Brak odczytu","Sprawdź stan w HA"].includes(value);
      reading='<strong'+(missing?' class="source-missing'+(alarm&&raw==="on"?' source-alarm':'')+'"':'')+'>'+
        this.entityHistoryValue(entity,esc(value),label+" · "+value)+'</strong>';
      identifier=this.entityHistoryValue(entity,'<code>'+esc(entity)+'</code>',label+" · "+entity);
    }
    // A missing entity with a known 1P alternative and a temporarily
    // unavailable, registered entity require different user actions.
    const state=this._hass?.states?.[entity];
    let note="";
    if(entity&&!state&&this.payload?.options?.source_alternatives?.includes(key)){
      note="Brakuje encji. Wybierz „Zmień przypisania” i potwierdź odpowiednik dla falownika jednofazowego.";
    }else if(entity&&(!state||["unknown","unavailable",""].includes(state.state))){
      note=state?"Encja chwilowo niedostępna.":"Brak encji w HA. Zmień przypisanie.";
    }
    const message=note?'<span class="source-note ems-current-message ems-message-body" role="cell">'+
      this.entityHistoryValue(entity,this.runtimeNoticeHtml("warning",note),label+" · "+note)+'</span>':"";
    return '<div class="source-record" role="row"><span role="rowheader">'+esc(label)+'</span>'+
      '<span role="cell">'+reading+'</span><span class="source-id" role="cell">'+identifier+'</span>'+message+'</div>';
  }
  sourceSummaryHtml(){
    // The readings follow the applied mappings, never unsaved wizard
    // suggestions. With a partial payload only offer groups that actually exist.
    const sources=this.payload?.sources||{};
    // Match the acquisition path used by the planner. Direct Solcast does
    // not read HA forecast entities. Optional meters come from saved rows only.
    const direct=(this.payload?.data?.solcast?.api_enabled??this.payload?.options?.solcast_configured)===true;
    const loads=Array.isArray(this.payload?.effective_loads)?this.payload.effective_loads:[];
    const groups=sourceGroups.map(([id,name,icon,keys])=>{
      let rows="";
      if(id==="loads"){
        for(const load of loads){
          if(!load?.energy_entity)continue;
          const title=(load.name||"Odbiornik")+(load.enabled===false?" (wyłączony)":"");
          rows+=this.sourceRecordHtml("energy",load.energy_entity,title+" · energia");
          if(load.power_entity)rows+=this.sourceRecordHtml("power",load.power_entity,title+" · moc");
        }
      }else{
        if(id==="solar"&&direct){
          rows='<div class="source-record" role="row"><span role="rowheader">Prognoza PV</span><strong role="cell">'+
            this.historyValue("solcast_feed","Solcast","Pobieranie prognozy z Solcast")+
            '</strong><span role="cell" class="source-id">Bezpośrednio z API</span></div>';
        }
        for(const key of keys){
          if(!Object.hasOwn(sources,key)||!sourceActive(key,this.payload?.options))continue;
          // A saved Deye flag is still useful for diagnostics, even though
          // only the external numeric charge block is used in this profile.
          if(["yambms","manual"].includes(this.payload?.options?.battery_source_profile)&&["battery_alarm","battery_fault"].includes(key)){
            if(sources[key])rows+=this.sourceRecordHtml(key,sources[key],this.sourceFieldLabel(key)+" (Deye, informacyjnie)");
            continue;
          }
          if(id==="solar"&&key!=="pv_power"&&(direct||!sources[key]))continue;
          rows+=this.sourceRecordHtml(key,sources[key]);
        }
      }
      return [id,name,icon,rows];
    }).filter(([,,,rows])=>rows);
    if(!groups.length)return '<p class="legend">Brak informacji o przypisaniach.</p>';
    const current=groups.some(([id])=>id===this.sourceGroup)?this.sourceGroup:groups[0][0];
    const buttons=groups.map(([id,name,icon])=>
      '<button type="button" id="source-choice-'+id+'" data-source-group="'+id+'" aria-controls="source-sheet-'+id+'" aria-pressed="'+(id===current)+'">'+
      panelLineIcon(icon)+esc(name)+'</button>').join("");
    const tools=(id,name)=>{
      if(this.sourceOpen)return "";
      const action=id==="loads"?"Edytuj odbiorniki":"Edytuj encje";
      const hint=id==="loads"?"Wybierz odbiornik w sekcji Dodatkowe źródła zużycia.":"";
      return '<div class="source-edit-tools" role="row">'+(hint?'<span>'+hint+'</span>':'')+'<button type="button" data-edit-sources="'+id+'" aria-label="'+action+' · '+esc(name)+'" '+
        (this.busy?"disabled":"")+'>'+action+'</button></div>';
    };
    const sheets=groups.map(([id,name,,rows])=>
      '<div class="source-sheet" id="source-sheet-'+id+'" role="table" aria-label="'+esc(name)+'"'+(id===current?'':' hidden')+'>'+tools(id,name)+rows+'</div>').join("");
    return '<div class="source-browser"><div class="source-groups" role="group" aria-label="Grupy źródeł">'+buttons+
      '</div><div id="source-readings" data-expanded="'+Boolean(this.showSourceIds)+'">'+sheets+'</div></div>';
  }
  sourceHeaderHtml(){
    const options=this.payload?.options||{};
    const profiles={deye:"Deye",yambms:"YamBMS",manual:"Ręczne przypisanie"};
    const profile=Object.hasOwn(profiles,options.battery_source_profile)?profiles[options.battery_source_profile]:"Brak informacji";
    const prefix=options.entity_prefix||"Brak informacji";
    const edit=this.sourceOpen?"":'<button type="button" id="sources-open" '+(this.busy?'disabled':'')+'>'+
      panelLineIcon("M4 16L16 4l4 4L8 20H4z M14 6l4 4")+'Zmień przypisania</button> <button type="button" id="sources-profile" '+(this.busy?'disabled':'')+'>Wybierz profil</button>';
    const toggle='<button type="button" id="source-identifiers" aria-controls="source-readings" aria-expanded="'+
      Boolean(this.showSourceIds)+'">'+(this.showSourceIds?"Ukryj encje":"Pokaż encje")+'</button>';
    return this.sectionHeaderHtml("Źródła danych",toggle+edit)+'<div class="source-meta">'+
      '<span>Profil baterii <b>'+this.historyValue("battery_source_profile",esc(profile),"Źródło danych baterii")+'</b></span>'+
      '<span>Prefiks encji <b>'+this.historyValue("entity_prefix",esc(prefix),"Prefiks encji Deye")+'</b></span></div>';
  }
  sourcesHtml(sourceStageChanged=true){
    const active=this.payload?.mode==="active",disabled=this.busy||active,flow=this.sourceFlow;
    let body="";
    if(this.sourceOpen){
      body="";
      if(flow?.type==="form"){
        const external=["yambms","manual"].includes(flow.profile)&&!this.sourceEditGroup&&this.sourceProfileEdit;
        const editingGroup=Boolean(this.sourceEditGroup);
        const batteryKeys=["soc","voltage","bms_charge_current","bms_blocking_charge"];
        const lists=new Map(),renderField=field=>{
          if(field.type==="select")return '<label>'+esc(this.sourceFieldLabel(field.name))+'<select data-source-field="'+esc(field.name)+'" '+(field.required?'required':'')+'>'+field.options.map(option=>'<option value="'+esc(option.value)+'" '+(option.value===this.sourceDraft[field.name]?'selected':'')+'>'+esc(option.label)+'</option>').join("")+'</select></label>';
          const prefix=field.name==="entity_prefix",list="source-"+(field.domains.join("-")||"all");
          if(!prefix&&!lists.has(list))lists.set(list,'<datalist id="'+list+'">'+Object.entries(this._hass?.states||{}).filter(([id])=>!field.domains.length||field.domains.includes(id.split(".")[0])).map(([id,state])=>'<option value="'+esc(id)+'">'+esc(state.attributes?.friendly_name||id)+'</option>').join("")+'</datalist>');
          const hint=external&&batteryKeys.includes(field.name)?"Wybierz encję czujnika":"Brak przypisania (opcjonalnie)";
          return '<label>'+esc(this.sourceFieldLabel(field.name))+'<input type="text" data-source-field="'+esc(field.name)+'" '+(field.required?'required':'')+' value="'+esc(this.sourceDraft[field.name])+'" '+(prefix?'placeholder="np. deye_dom_" autocomplete="off"':'list="'+list+'" placeholder="'+hint+'"')+'></label>';
        };
        // Keep all submitted fields in the form. Folding the inverter section
        // must never clear a selector when the user only edits the BMS.
        const group=items=>'<div class="fields">'+items.map(renderField).join("")+'</div>';
        const battery=flow.fields.filter(field=>batteryKeys.includes(field.name));
        const other=flow.fields.filter(field=>!batteryKeys.includes(field.name));
        const separate=external&&battery.length===4;
        // Read the native state before replacing the DOM. A queued toggle may
        // arrive after a poll. Reveal a new error once, then respect a manual
        // collapse even if the same message is still visible on the next poll.
        const otherOpen=this.shadowRoot.getElementById("sources-other")?.open||
          (sourceStageChanged&&(this.sourceError||flow.errors.length));
        const fields=separate?'<h4>'+(flow.profile==="yambms"?"YamBMS":"Ręczne przypisanie baterii")+'</h4>'+group(battery)+
          (other.length?'<details id="sources-other" class="other-sources" '+(otherOpen?"open":"")+'><summary id="sources-other-toggle">Pozostałe źródła ('+other.length+')</summary>'+group(other)+'</details>':""):group(flow.fields);
        if(editingGroup&&this.sourceReview){
          const describe=value=>value?'<code>'+esc(value)+'</code>':'Brak przypisania';
          body+='<form id="sources-form"><h4>Sprawdź zmiany</h4><ul class="source-changes">'+
            this.sourceReview.changes.map(({name,before,after})=>'<li>'+esc(this.sourceFieldLabel(name))+
              '<br>'+describe(before)+' → '+describe(after)+'</li>').join("")+'</ul>'+
            '<p class="legend">Po zapisie EMS sprawdzi pomiary, plan i zabezpieczenia przed automatycznym włączeniem sterowania.</p>'+
            '<button type="submit" '+(disabled?'disabled':'')+'>Potwierdź i zapisz</button> '+
            '<button type="button" class="secondary" id="sources-back">Wróć do edycji</button></form>';
        }else body+='<form id="sources-form">'+flow.errors.map(error=>'<p role="alert" class="notice error" data-severity="error">'+this.noticeSeverityLabel("error")+esc(error)+'</p>').join("")+'<fieldset '+(disabled?'disabled':'')+'>'+fields+[...lists.values()].join("")+'</fieldset>'+(flow.note?'<p class="notice solcast-note" data-severity="info">'+this.noticeSeverityLabel("info")+esc(flow.note)+'</p>':'')+'<p class="legend">'+(flow.step_id==="entity_prefix"?'Wpisz prefiks bez sensor., np. deye_dom_. YamBMS jest opcjonalny.':'Sprawdź przypisania. Puste pole wyłącza dane źródło opcjonalne.')+'</p><button type="submit" '+(disabled?'disabled':'')+'>'+(editingGroup?'Sprawdź zmiany':flow.step_id==="entity_prefix"?'Pokaż przypisania dla prefiksu':this.sourceProfileEdit?'Zapisz profil i przypisania':'Zapisz przypisania')+'</button></form>';
      }
      if(flow?.type==="abort"||this.sourceError)body+='<button id="sources-reopen" class="secondary" '+(disabled?'disabled':'')+'>Otwórz kreator ponownie</button>';
      body=(this.sourceError?'<p role="alert" class="notice error" data-severity="error">'+this.noticeSeverityLabel("error")+esc(this.sourceError)+'</p>':'')+(this.sourceNotice?'<p role="status" class="notice" data-severity="info">'+this.noticeSeverityLabel("info")+esc(this.sourceNotice)+'</p>':'')+(this.sourceBusy?'<p role="status">'+(this.sourceCommitting?'Zapisywanie przypisań w HA…':'Łączenie z kreatorem HA…')+'</p>':'')+body+'<div class="actions"><button id="sources-cancel" type="button" class="secondary" '+(this.sourceCommitting?'disabled':'')+'>'+'Anuluj kreator'+'</button></div>';
    }
    const name=sourceGroups.find(([id])=>id===this.sourceEditGroup)?.[1];
    const editor=this.sourceOpen?'<div class="source-editor" id="sources-editor"><h3>Edycja przypisań'+(name?' · '+esc(name):'')+'</h3>'+body+'</div>':"";
    return '<section class="source-panel" aria-label="Źródła danych">'+this.sourceHeaderHtml()+editor+this.sourceSummaryHtml()+'</section>';
  }
  bindSources(){
    const root=this.shadowRoot;
    // Changing the group is local. Avoid recreating the form or moving
    // keyboard focus, and keep the selection across regular status refreshes.
    // Keep details collapsed by default. This is purely a display preference,
    // so toggling it must not submit or recreate a pending source editor.
    const toggle=root.getElementById("source-identifiers");
    toggle?.addEventListener("click",()=>{
      this.showSourceIds=!this.showSourceIds;
      toggle.textContent=this.showSourceIds?"Ukryj encje":"Pokaż encje";
      toggle.setAttribute("aria-expanded",String(this.showSourceIds));
      const rows=root.getElementById("source-readings");
      if(rows)rows.dataset.expanded=String(this.showSourceIds);
    });
    const choices=[...root.querySelectorAll("[data-source-group]")];
    const select=choice=>{
      this.sourceGroup=choice.dataset.sourceGroup;
      for(const button of choices){
        const selected=button===choice;
        button.setAttribute("aria-pressed",String(selected));
        root.getElementById("source-sheet-"+button.dataset.sourceGroup).hidden=!selected;
      }
    };
    choices.forEach((button,index)=>{
      button.addEventListener("click",()=>select(button));
      button.addEventListener("keydown",event=>{
        if(event.altKey||event.ctrlKey||event.metaKey)return;
        const next={ArrowDown:index+1,ArrowRight:index+1,ArrowUp:index-1,ArrowLeft:index-1,Home:0,End:choices.length-1};
        if(!Object.hasOwn(next,event.key))return;
        event.preventDefault();
        const choice=choices[(next[event.key]+choices.length)%choices.length];
        select(choice);
        choice.focus();
      });
    });
    root.getElementById("sources-open")?.addEventListener("click",()=>this.openSources(null,false));
    root.getElementById("sources-profile")?.addEventListener("click",()=>this.openSources());
    root.querySelectorAll("[data-edit-sources]").forEach(button=>button.addEventListener("click",async()=>{
      if(this.busy||this.sourceOpen)return;
      const group=button.dataset.editSources;
      if(group==="loads"){
        root.getElementById("loads-section")?.scrollIntoView?.({block:"start"});return;
      }
      await this.openSources(group);
      if(this.sourceEditGroup===group)root.getElementById("sources-editor")?.scrollIntoView?.({block:"nearest"});
    }));
    root.getElementById("sources-back")?.addEventListener("click",()=>{this.sourceReview=null;this.render();});
    root.getElementById("sources-reopen")?.addEventListener("click",()=>this.openSources(this.sourceEditGroup,this.sourceProfileEdit));
    root.getElementById("sources-cancel")?.addEventListener("click",()=>this.cancelSources());
    root.querySelectorAll("[data-source-field]").forEach(input=>{
      // Some mobile pickers commit on change without a preceding input.
      const capture=()=>{this.sourceDraft[input.dataset.sourceField]=input.value;};
      input.addEventListener("input",capture);input.addEventListener("change",capture);
    });
    root.getElementById("sources-form")?.addEventListener("submit",event=>{event.preventDefault();return this.submitSources();});
  }
  async editLoad(channel=null,revision=this.payload?.loads_revision){
    if(this.busy||!Array.isArray(this.payload?.effective_loads))return;
    if((this.payload?.mode==="active"||this.postSavePending())&&!await this.beginConfigurationEdit())return;
    this.loadDraft={original_energy_entity:channel?.energy_entity||"",name:channel?.name||"",energy_entity:channel?.energy_entity||"",power_entity:channel?.power_entity||"",enabled:channel?.enabled!==false,revision};
    this.loadDelete=null;this.loadError="";this.render();
  }
  async saveLoad(){
    if(!this.loadDraft||this.busy)return;
    const draft={...this.loadDraft};
    const ok=await this.command({command:"load_save",original_energy_entity:draft.original_energy_entity,
      channel:{name:draft.name.trim(),energy_entity:draft.energy_entity.trim(),power_entity:draft.power_entity.trim(),included_in_load:true,enabled:draft.enabled},expected_loads_revision:draft.revision});
    if(ok){this.loadDraft=null;this.loadError="";}else this.loadError=this.error;
    this.render();
  }
  async deleteLoad(){
    if(!this.loadDelete||this.busy)return;
    const chosen=this.loadDelete;
    const ok=await this.command({command:"load_delete",original_energy_entity:chosen.energy_entity,expected_loads_revision:chosen.revision});
    if(ok){this.loadDelete=null;this.loadError="";}else this.loadError=this.error;
    this.render();
  }
  async toggleLoad(channel,enabled,revision){
    if(this.busy)return;
    const ok=await this.command({command:"load_toggle",original_energy_entity:channel.energy_entity,enabled,expected_loads_revision:revision});
    this.loadError=ok?"":this.error;this.render();
  }
  loadsHtml(){
    const p=this.payload||{},ready=Array.isArray(p.effective_loads),loads=ready?p.effective_loads:[],active=p.mode==="active",disabled=this.busy||!ready;
    const locked="";
    const list=loads.map((load,index)=>{
      const name=load.name||load.energy_entity,enabled=load.enabled!==false;
      const attrs=disabled?'disabled':'';
      const reading=(entity,power)=>{
        const state=this._hass?.states?.[entity];
        const unit=state?.attributes?.unit_of_measurement;
        const value=numeric(state?.state);
        const label=power?"Moc bieżąca":"Licznik energii";
        const units=power?["W","kW"]:["Wh","kWh"];
        // A configured device that stops reporting contributes zero to extra loads.
        const shown=units.includes(unit)?num(value??0)+" "+unit:value===null?"0 "+units[0]:"—";
        return '<div class="load-reading"><span>'+label+'</span><b>'+
          this.historyValue("load_"+load.id+"_"+(power?"True":"False"),esc(shown),"Historia: "+label)+
          '</b><small>'+esc(entity)+'</small></div>';
      };
      const toggle='<label class="load-switch"><input type="checkbox" data-load-toggle="'+index+
        '" aria-label="Uwzględniaj '+esc(name)+' w prognozie SoC" '+(enabled?'checked':'')+' '+attrs+
        '><b>'+(enabled?'W prognozie SoC':'Poza prognozą SoC')+'</b></label>';
      const actions='<button class="secondary" data-load-edit="'+index+'" '+attrs+'>Edytuj</button><button class="secondary" data-load-delete="'+index+'" '+attrs+'>Usuń</button>';
      return '<li class="meter-tile load-row">'+this.sectionHeaderHtml(name,actions,3)+toggle+
        '<div class="load-readings">'+reading(load.energy_entity,false)+(load.power_entity?reading(load.power_entity,true):'')+'</div>'+
        this.loadProfileHtml(load)+'</li>';
    }).join("");
    const choices=units=>Object.entries(this._hass?.states||{}).filter(([id,s])=>id.startsWith("sensor.")&&units.includes(s.attributes?.unit_of_measurement)).map(([id,s])=>'<option value="'+esc(id)+'" label="'+esc(s.attributes?.friendly_name||id)+' · '+esc(s.attributes?.unit_of_measurement)+'"></option>').join("");
    const draft=this.loadDraft;
    const editor=draft?'<form id="load-form"><h3>'+(draft.original_energy_entity?'Edytuj odbiornik':'Nowy odbiornik')+'</h3><fieldset '+(disabled?'disabled':'')+'><div class="fields"><label>Nazwa odbiornika<input data-load-field="name" required maxlength="80" value="'+esc(draft.name)+'"></label><label>Encja licznika energii (Wh / kWh)<input data-load-field="energy_entity" required pattern="sensor\\.[a-z0-9_]+" list="load-energy-options" placeholder="sensor.licznik_energii" value="'+esc(draft.energy_entity)+'"></label><label>Encja pomiaru mocy (W / kW, opcjonalna)<input data-load-field="power_entity" pattern="sensor\\.[a-z0-9_]+" list="load-power-options" placeholder="Opcjonalna" value="'+esc(draft.power_entity)+'"></label></div><p class="legend">Profil odbiornika trafia do prognozy SoC. Zużycie musi być w bilansie domu.</p></fieldset><div class="actions"><button type="submit" '+(disabled?'disabled':'')+'>Zapisz odbiornik</button><button type="button" id="load-cancel" class="secondary" '+(this.busy?'disabled':'')+'>Anuluj</button></div><datalist id="load-energy-options">'+choices(["Wh","kWh"])+'</datalist><datalist id="load-power-options">'+choices(["W","kW"])+'</datalist></form>':'';
    const confirmation=this.loadDelete?'<div role="alert" class="notice" data-severity="warning">'+this.noticeSeverityLabel("warning")+'Usunąć „'+esc(this.loadDelete.name)+'” z EMS? Źródłowe encje pomiarowe i ich historia pozostaną w HA.<div class="actions"><button id="load-confirm-delete" '+(disabled?'disabled':'')+'>Usuń z EMS</button><button id="load-cancel-delete" class="secondary" '+(this.busy?'disabled':'')+'>Anuluj</button></div></div>':'';
    const action=!draft?'<button id="load-add" class="secondary" '+(disabled?'disabled':'')+'>Dodaj odbiornik</button>':'';
    return '<section id="loads-section">'+this.sectionHeaderHtml("Dodatkowe źródła zużycia",action)+locked+(this.loadError?'<div role="alert" class="notice error" data-severity="error">'+this.noticeSeverityLabel("error")+esc(this.loadError)+'</div>':'')+confirmation+editor+(loads.length?'<ul class="loads">'+list+'</ul>':'<p class="legend">'+(ready?'Brak skonfigurowanych odbiorników. Podstawą pozostaje pomiar domu.':'Oczekiwanie na listę odbiorników…')+'</p>')+'</section>';
  }
  bindLoads(){
    const root=this.shadowRoot,loads=this.payload?.effective_loads||[],revision=this.payload?.loads_revision;
    root.getElementById("load-add")?.addEventListener("click",()=>this.editLoad(null,revision));
    root.querySelectorAll("[data-load-edit]").forEach(button=>button.addEventListener("click",()=>this.editLoad(loads[Number(button.dataset.loadEdit)],revision)));
    root.querySelectorAll("[data-load-delete]").forEach(button=>button.addEventListener("click",async()=>{if(this.busy)return;if((this.payload?.mode==="active"||this.postSavePending())&&!await this.beginConfigurationEdit())return;const load=loads[Number(button.dataset.loadDelete)];this.loadDelete={energy_entity:load.energy_entity,name:load.name||load.energy_entity,revision};this.loadDraft=null;this.loadError="";this.render();}));
    root.querySelectorAll("[data-load-toggle]").forEach(input=>input.addEventListener("change",()=>this.toggleLoad(loads[Number(input.dataset.loadToggle)],input.checked,revision)));
    root.getElementById("load-cancel")?.addEventListener("click",async()=>{this.loadDraft=null;this.loadError="";this.render();await this.finishConfigurationEdit();});
    root.getElementById("load-cancel-delete")?.addEventListener("click",async()=>{this.loadDelete=null;this.loadError="";this.render();await this.finishConfigurationEdit();});
    root.getElementById("load-confirm-delete")?.addEventListener("click",()=>this.deleteLoad());
    root.querySelectorAll("[data-load-field]").forEach(input=>input.addEventListener("input",()=>{if(this.loadDraft)this.loadDraft[input.dataset.loadField]=input.value;}));
    root.getElementById("load-form")?.addEventListener("submit",event=>{event.preventDefault();this.saveLoad();});
  }
  g11Available(){return this.payload?.options?.g11_schedule_status?.available===true;}
  g11Configured(){return this.g11Available()&&this.payload?.options?.g11_schedule_status?.configured===true;}
  g11DefaultRows(){
    const saved=this.payload?.options?.g11_schedule;
    if(Array.isArray(saved)&&saved.length===6&&saved.every(r=>r&&typeof r.time==="string"&&typeof r.mode==="string"&&Number.isInteger(r.soc)))return saved.map(r=>({...r,soc:String(r.soc),grid_current_a:r.grid_current_a==null?"":String(r.grid_current_a)}));
    const defaults=["00:00","04:00","07:00","13:00","16:00","21:00"];
    return defaults.map((time,i)=>({time:i===0?"00:00":time,mode:"",soc:"",grid_current_a:""}));
  }
  g11Validation(rows){
    const o=this.payload?.options||{},floor=numeric(o.effective_min_soc_percent),max=numeric(o.grid_max_soc_percent);
    if(floor===null||max===null||floor>max||o.min_soc_bound_valid!==true)return "Brak potwierdzonego zakresu rezerwy i maksymalnego celu EMS.";
    if(!Array.isArray(rows)||rows.length!==6)return "Wypełnij sześć slotów.";
    let previous=-1;
    for(let i=0;i<6;i++){
      const r=rows[i],m=/^([01]\d|2[0-3]):([0-5]\d)$/.exec(r.time||""),n=m?Number(m[1])*60+Number(m[2]):-1, v=r.soc===""?null:Number(r.soc);
      if(n<=previous||i===0&&n!==0)return "Slot 1 musi zaczynać się o 00:00, a kolejne godziny muszą rosnąć.";
      if(!["charge","discharge"].includes(r.mode)||!Number.isInteger(v)||v<floor||v>max)return "Slot "+(i+1)+": wybierz tryb i całkowity SoC w zakresie "+num(floor)+"–"+num(max)+"%.";
      if(r.mode==="charge"&&r.grid_current_a!=null&&r.grid_current_a!==""&&(!Number.isInteger(Number(r.grid_current_a))||Number(r.grid_current_a)<0||Number(r.grid_current_a)>1000))return "Slot "+(i+1)+": wpisz całkowity prąd ładowania z sieci od 0 do 1000 A albo pozostaw Auto.";
      previous=n;
    }
    return "";
  }
  async editG11(){
    if(this.busy||!this.g11Available()||this.g11Draft)return;
    this.g11Draft=this.g11DefaultRows();this.g11Error="";
    if(!await this.beginConfigurationEdit()){this.g11Draft=null;this.g11Error="Nie udało się rozpocząć bezpiecznej edycji.";}
    this.render();
  }
  async cancelG11(){this.g11Draft=null;this.g11Error="";await this.finishConfigurationEdit();this.render();}
  async saveG11(){
    const rows=this.g11Draft;
    if(!rows||this.busy)return;
    this.g11Error=this.g11Validation(rows);
    if(this.g11Error){this.render();return;}
    const saved=await this.command({command:"g11_schedule",g11_schedule:rows.map(r=>({time:r.time,mode:r.mode,soc:Number(r.soc),...(r.mode==="charge"&&r.grid_current_a!=null&&r.grid_current_a!==""?{grid_current_a:Number(r.grid_current_a)}:{})}))},null,"Home Assistant odrzucił harmonogram G11. Sprawdź wartości, taryfę i stan sterowania.");
    if(saved){this.g11Draft=null;this.g11Error="";this.render();}
  }
  g11ScheduleHtml(){
    const options=this.payload?.options||{},status=options.g11_schedule_status||{},program=status.program||{},editing=Boolean(this.g11Draft),rows=this.g11Draft||this.g11DefaultRows();
    const statusLabels={unconfigured:"Nie zapisano własnego harmonogramu. EMS pozostaje w obserwacji i nie zmienia TOU w Deye do zapisu.",confirmed:"Potwierdzony odczyt wszystkich sześciu slotów Deye.",pending:"Zapisano harmonogram. EMS uzgadnia godziny, SoC i Grid Charge; oczekuje na odczyt zwrotny.",waiting_for_control:"Zapisano harmonogram. Włącz sterowanie EMS, aby zaprogramować Deye.",invalid:"Nieprawidłowy harmonogram lub brak potwierdzenia taryfy/limitów.",top_balance:"TOP BALANCE ma pierwszeństwo. Harmonogram wróci po zakończeniu."};
    const visualStatus=this.snapshotFresh()?status.status:"unknown";
    const text=visualStatus==="unknown"?"Oczekiwanie na aktualny odczyt stanu harmonogramu.":statusLabels[visualStatus]||"Oczekiwanie na aktualny stan harmonogramu.";
    const action=editing?'<button id="g11-cancel"'+(this.busy?' disabled':'')+'>Anuluj</button><button id="g11-save"'+(this.busy?' disabled':'')+'>Sprawdź i zapisz</button>':'<button id="g11-edit"'+(this.busy||status.valid!==true||Boolean(this.payload?.data?.top_balance?.enabled)?' disabled':'')+'>Edytuj harmonogram</button>';
    const fixed=editing?"":" disabled",modes={charge:"Ładuj i utrzymuj",discharge:"Zasilaj dom z magazynu"};
    const minute=t=>/^\d{2}:\d{2}$/.test(t||"")?Number(t.slice(0,2))*60+Number(t.slice(3)):null;
    const end=i=>i===5?"24:00":rows[i+1]?.time||"—";
    const timelineValid=rows.every((r,i)=>minute(r.time)!==null&&(i===0?minute(r.time)===0:minute(r.time)>minute(rows[i-1].time)));
    const bar=timelineValid?'<div class="g11-timeline" aria-label="Plan doby">'+rows.map((r,i)=>'<div class="g11-period '+(r.mode==="charge"?"g11-charge":r.mode==="discharge"?"g11-use":"g11-empty")+'" style="flex-grow:'+((i===5?1440:minute(end(i)))-minute(r.time))+'"><small>'+esc(r.time)+'–'+esc(end(i))+'</small><b>'+esc(r.soc!==""?r.soc+"%":"—")+'</b></div>').join("")+'</div>':"";
    const limit=numeric(options.effective_min_soc_percent),max=numeric(options.grid_max_soc_percent);
    const table=rows.map((r,i)=>{const actual=program.rows?.[i],clamped=!editing&&actual&&actual.soc!==Number(r.soc);
      // Keep the native accessible select; a visible caption prevents clipped closed-select text in embedded browsers.
      const select=editing?'<span class="g11-mode-choice"><select aria-label="Tryb pracy slotu '+(i+1)+'" data-g11-field="mode" data-g11-slot="'+i+'"'+fixed+'><option value=""'+(!r.mode?' selected':'')+'>Wybierz tryb</option>'+Object.entries(modes).map(([v,label])=>'<option value="'+v+'"'+(r.mode===v?' selected':'')+'>'+label+'</option>').join("")+'</select><span aria-hidden="true" data-g11-mode-caption="'+i+'">'+esc(modes[r.mode]||"Wybierz tryb")+'</span></span>':'<div class="g11-value">'+esc(modes[r.mode]||"Nie wybrano")+'</div>';
      const start=editing?'<input aria-label="Początek slotu '+(i+1)+'" data-g11-field="time" data-g11-slot="'+i+'" type="text" inputmode="numeric" maxlength="5" placeholder="HH:MM" value="'+esc(r.time)+'"'+(i===0?' disabled':fixed)+'>':'<div class="g11-value">'+esc(r.time)+'</div>';
      const goal=editing?'<input aria-label="SoC slotu '+(i+1)+'" type="number" min="'+(limit??0)+'" max="'+(max??100)+'" step="1" data-g11-field="soc" data-g11-slot="'+i+'" value="'+esc(r.soc)+'"'+fixed+'>':'<div class="g11-value">'+esc(r.soc!==""?r.soc+"%":"Nie wpisano")+'</div>';
      const amps=r.grid_current_a??"",charge=r.mode==="charge";
      const current='<label class="g11-current" data-g11-current="'+i+'"'+(charge?'':' hidden')+'>Maks. prąd z sieci (A)'+(editing?'<input aria-label="Maksymalny prąd ładowania z sieci slotu '+(i+1)+'" type="number" min="0" max="1000" step="1" placeholder="Auto" data-g11-field="grid_current_a" data-g11-slot="'+i+'" value="'+esc(amps)+'"'+(!charge?' disabled':'')+'>':'<div class="g11-value">'+esc(amps!==""?amps+" A":"Auto")+'</div>')+'</label>';
      return '<div class="g11-row" data-g11-row="'+(i+1)+'"><b class="g11-slot">Slot '+(i+1)+(program.active_slot===i+1?' <small>· aktywny</small>':'')+'</b><label>Od'+start+'</label><div><span class="g11-label">Do · auto</span><b data-g11-end="'+i+'">'+esc(end(i))+'</b></div><label class="g11-mode">Tryb pracy'+select+'</label><label>SoC (%)'+goal+(clamped?'<small>Efektywnie '+num(actual.soc)+'%</small>':'')+'</label>'+current+'<div class="g11-gc"><span class="g11-label">Grid Charge</span><b data-g11-gc="'+i+'" class="'+(r.mode==="charge"?'g11-on':'g11-off')+'">'+(r.mode==="charge"?"WŁ.":r.mode==="discharge"?"WYŁ.":"—")+'</b></div></div>';
    }).join("");
    return '<section id="ems-g11" tabindex="-1" aria-label="Harmonogram G11 / UPS">'+this.sectionHeaderHtml("Harmonogram G11 / UPS",action)+
      '<p class="notice" data-severity="'+(visualStatus==="confirmed"?"success":visualStatus==="invalid"?"warning":"info")+'" data-g11-status="'+esc(visualStatus||"unknown")+'">'+this.noticeSeverityLabel(visualStatus==="confirmed"?"success":visualStatus==="invalid"?"warning":"info")+esc(text)+'</p>'+
      (this.g11Error?'<p role="alert" class="notice warning" data-severity="warning">'+esc(this.g11Error)+'</p>':"")+
      '<p>Harmonogram powtarza się codziennie. Planista tylko prognozuje, nie nadpisuje celów G11. Slot 1 zawsze zaczyna się o 00:00.</p>'+
      (program.clamped?'<p class="notice warning" data-severity="warning">Zmienione limity EMS ograniczają zapisane wartości; widoczne są efektywne progi.</p>':"")+
      '<h3>Plan doby</h3><div id="g11-preview-bar">'+bar+'</div><div class="g11-legend"><span>Ładuj i utrzymuj SoC</span><span>Zasilaj dom do progu SoC</span></div><h3>Przedziały Deye TOU</h3><div class="g11-table">'+table+'</div><p class="legend">Kolejny początek wyznacza koniec poprzedniego slotu. Puste pole (Auto) pozostawia prąd do wyliczenia przez EMS.</p><p class="legend"><b>Dlaczego prąd może być niższy?</b> Wpisana wartość jest maksimum dla ładowania magazynów z sieci w tym slocie. EMS ograniczy ją, gdy dom wykorzystuje część dostępnej mocy przyłącza, BMS zgłasza niższy limit lub ogranicza ją falownik. Po osiągnięciu ustalonego SoC albo przy braku bezpiecznych warunków ładowanie z sieci zostanie wstrzymane (0 A). Ładowanie z PV pozostaje niezależne. TOP BALANCE ma pierwszeństwo.</p><p class="legend">Po zapisie aktywny EMS uzgodni godziny, progi SoC i Grid Charge przy potwierdzonym 0 A i odczycie zwrotnym. W obserwacji zapis czeka na włączenie sterowania.</p></section>';
  }
  bindG11(){
    const root=this.shadowRoot;
    root.getElementById("g11-edit")?.addEventListener("click",()=>this.editG11());
    root.getElementById("g11-cancel")?.addEventListener("click",()=>this.cancelG11());
    root.getElementById("g11-save")?.addEventListener("click",()=>this.saveG11());
    root.querySelectorAll("[data-g11-field]").forEach(el=>el.addEventListener("input",()=>{
      if(!this.g11Draft)return;
      const i=Number(el.dataset.g11Slot),k=el.dataset.g11Field;
      if(!this.g11Draft[i]||!["time","mode","soc","grid_current_a"].includes(k)||i===0&&k==="time")return;
      this.g11Draft[i][k]=el.value;this.g11Error="";
      if(k==="time"&&i>0){const prev=root.querySelector('[data-g11-end="'+(i-1)+'"]');if(prev)prev.textContent=el.value;}
      if(k==="mode"){const caption=root.querySelector('[data-g11-mode-caption="'+i+'"]');if(caption)caption.textContent=el.selectedOptions[0]?.textContent||"Wybierz tryb";const current=root.querySelector('[data-g11-current="'+i+'"]');if(current){current.hidden=el.value!=="charge";const input=current.querySelector("input");if(input)input.disabled=current.hidden;}const gc=root.querySelector('[data-g11-gc="'+i+'"]');if(gc){gc.textContent=el.value==="charge"?"WŁ.":el.value==="discharge"?"WYŁ.":"—";gc.className=el.value==="charge"?"g11-on":"g11-off";}}
      // Do not replace a focused input while typing. Update only the timeline.
      const temp=globalThis.document?.createElement?.("div");
      if(temp){temp.innerHTML=this.g11ScheduleHtml();const bar=root.getElementById("g11-preview-bar");if(bar)bar.innerHTML=temp.querySelector("#g11-preview-bar")?.innerHTML||"";}
    }));
  }
  colorScheme(){return this.payload?.appearance?.color_scheme==="technical"?"technical":"royal";}
  colorSchemeHtml(){
    const scheme=this.colorSchemeDraft??this.colorScheme();
    // This is a presentation preference, not an inverter/energy setting.
    const choice=(value,label)=>'<label for="color-scheme-'+value+'"><input type="radio" name="ems-color-scheme" id="color-scheme-'+value+'" value="'+value+'"'+(scheme===value?" checked":"")+(this.busy?" disabled":"")+'>'+label+'</label>';
    return '<section aria-label="Kolorystyka EMS">'+this.sectionHeaderHtml("Kolorystyka EMS",'<button id="color-scheme-save"'+(this.busy?" disabled":"")+'>Zapisz</button>')+'<div role="radiogroup" aria-label="Motyw" class="color-scheme-options">'+choice("technical","Techniczny")+choice("royal","Royal")+'</div></section>';
  }
  render(){
    this.restorePanelSection();
    // The G11-only tab must disappear when a different tariff is saved.
    if(this.activePanelSection==="ems-g11"&&!this.g11Available())this.activePanelSection="ems-tariff";
    const technical=this.colorScheme()==="technical";
    this.setAttribute?.("data-ems-color-scheme",this.colorScheme());
    // A polling response must not replace a focused input or its caret. Drafts
    // also survive rendering after blur, failed commands and later refreshes.
    const solcastStage=[this.solcastOpen,this.solcastFlow?.type,this.solcastFlow?.step_id,this.solcastConfirmDisable].join(":");
    const sourceStage=[this.sourceOpen,this.sourceEditGroup,Boolean(this.sourceReview),this.sourceFlow?.type,this.sourceFlow?.step_id,this.sourceError,this.sourceNotice,this.sourceFlow?.errors?.join("|")].join(":");
    const sourceStageChanged=this.renderedSourceStage!==sourceStage;
    const hardwareStage=[this.hardwareOpen,this.hardwareFlow?.type,this.hardwareFlow?.step_id,this.hardwareError,this.hardwareNotice,this.hardwareFlow?.errors?.join("|")].join(":");
    const tariffStage=[this.tariffOpen,this.tariffFlow?.type,this.tariffFlow?.step_id,this.tariffError,this.tariffNotice,this.tariffFlow?.errors?.join("|")].join(":");
    const telemetryStage=this.telemetryDiagnosticStage();
    const hardwareNotices=JSON.stringify(this.payload?.hardware_notices??this.payload?.data?.hardware_notices);
    const hardwareNoticesChanged=hardwareNotices!==this.renderedHardwareNotices;
    const noticeStage=JSON.stringify([this.postSaveHtml(true),this.postSaveHtml(),this.actionErrorVisible(),this.savedNoticeVisible()]);
    const urgent=this.renderedNoticeStage!==noticeStage||this.renderedPostSave!==JSON.stringify(this.payload?.post_save_activation)||this.renderedSavedNotice!==this.savedWizardNotice||this.renderedTariffStage!==tariffStage||this.renderedActionError!==this.actionError?.message||this.renderedRuntimeError!==this.payload?.data?.error||this.renderedCurrentError!==this.payload?.data?.current_error||this.renderedRuntimeActivity!==this.payload?.data?.runtime_activity||this.renderedRuntimeNotice!==this.payload?.data?.runtime_notice||this.renderedTouSwitchNotice!==this.payload?.data?.tou_switch_notice||this.renderedConfigurationNotice!==this.payload?.data?.configuration_notice||this.renderedMode!==this.payload?.mode||this.renderedError!==this.error||this.renderedLoadsReady!==Array.isArray(this.payload?.effective_loads)||this.renderedSolcastStage!==solcastStage||sourceStageChanged||this.renderedSolcastError!==this.solcastError||this.renderedSolcastNotice!==this.solcastNotice||this.renderedHardwareStage!==hardwareStage||this.renderedTelemetryStage!==telemetryStage;
    if(!urgent&&!hardwareNoticesChanged&&!this.busy&&this.shadowRoot.activeElement?.matches?.("input[data-g11-field],select[data-g11-field],input[data-key],input[data-season-retention],input[data-top-balance-field],input[data-load-field],input[data-source-field],select[data-source-field],input[data-hardware-field],select[data-hardware-field],input[data-tariff-field],select[data-tariff-field],input[data-solcast-field],select[data-solcast-field],select[data-topology],select[data-season-day],select[data-season-month]")){this.refreshLiveHeader();return;}
    this.renderedHardwareNotices=hardwareNotices;
    this.renderedMode=this.payload?.mode;this.renderedError=this.error;this.renderedLoadsReady=Array.isArray(this.payload?.effective_loads);
    this.renderedSolcastStage=solcastStage;this.renderedSolcastError=this.solcastError;this.renderedSolcastNotice=this.solcastNotice;
    this.renderedNoticeStage=noticeStage;this.renderedPostSave=JSON.stringify(this.payload?.post_save_activation);this.renderedSavedNotice=this.savedWizardNotice;
    this.renderedTouSwitchNotice=this.payload?.data?.tou_switch_notice;
    this.renderedTariffStage=tariffStage;this.renderedActionError=this.actionError?.message;this.renderedRuntimeError=this.payload?.data?.error;this.renderedCurrentError=this.payload?.data?.current_error;this.renderedRuntimeActivity=this.payload?.data?.runtime_activity;this.renderedRuntimeNotice=this.payload?.data?.runtime_notice;this.renderedConfigurationNotice=this.payload?.data?.configuration_notice;
    this.renderedSourceStage=sourceStage;this.renderedHardwareStage=hardwareStage;this.renderedTelemetryStage=telemetryStage;
    const p=this.payload||{},d=p.data||{},plan=d.plan||{},c=d.control||{},o=p.options||{},batteryLimit=this.batteryLimitInfo();
    const active=p.mode==="active",pendingStart=this.postSavePending(),rows=plan.rows||[];
    const chart=this.modelChartWindow(plan,rows);
    const balance=d.top_balance_request||d.top_balance||{},balancing=balance.enabled===true;
    const restoring=balance.enabled===false;
    const balanceTarget=balance.target??this.drafts.topBalance??100;
    const balanceVoltage=balance.max_voltage_v??this.drafts.topBalanceVoltage??56;
    const balanceModules=Array.isArray(p.top_balance_modules)?p.top_balance_modules:[];
    const balanceEndCurrent=balance.end_current_a??this.drafts.topBalanceEndCurrent??2;
    const lowerBound=numeric(o.min_soc_lower_bound),boundValid=o.min_soc_bound_valid===true&&lowerBound!==null&&lowerBound>=5&&lowerBound<=90;
    const inverterThreshold=numeric(o.min_soc_inverter_threshold);
    const reserveMin=numeric(o.min_soc_write_min),reserveMax=numeric(o.min_soc_write_max),reserveStep=numeric(o.min_soc_write_step);
    const reserveWritable=boundValid&&reserveMin!==null&&reserveMax!==null&&reserveStep>0;
    const rawFloor=numeric(o.effective_min_soc_percent)??numeric(o.min_soc_percent),floor=rawFloor!==null&&rawFloor>=5&&rawFloor<=90?rawFloor:null;
    const fresh=this.snapshotFresh(),request=fresh?c.next_a:null,readSetting=fresh&&d.inputs?.telemetry_valid===true?c.read_setting_a??d.inputs.current_a:this.measurement("current_a");
    const {voltage,current}=this.deyeBatteryReadings();
    // The signed Deye reading is negative during charging. Only interpret
    // its sign for the status and the charging-only display.
    const batteryChargeAmps=current.value===null?null:Math.max(0,-current.value);
    const voltageHtml=this.entityHistoryValue(voltage.entity,num(voltage.value,2)+" V","Napięcie baterii Deye");
    const chargeCurrentHtml=this.entityHistoryValue(current.entity,num(batteryChargeAmps,2)+" A","Prąd ładowania baterii Deye");
    const deyeLimitValid=fresh&&d.inputs?.grid_charge_limit_valid===true;
    const deyeLimit=deyeLimitValid?numeric(d.inputs.deye_grid_charge_limit_a):null;
    const deyeSetting=deyeLimitValid?numeric(d.inputs.deye_max_charge_current_a):null;
    // A validated readback remains useful in observation while control awaits telemetry.
    const observedDeyeSetting=!deyeLimitValid?this.observedChargeSetting("max_charge_current_number"):null;
    const card=(name,value,unit,sub,tone,historyKey,valueHtml,subHtml)=>'<article class="meter-tile meter-'+tone+'"><span class="label">'+esc(name)+'</span><strong>'+(valueHtml??this.historyValue(historyKey,esc(value)+'<small>'+esc(unit)+'</small>',name))+'</strong><span class="sub">'+(subHtml??esc(sub||""))+'</span></article>';
    const deyeLimitCard=observedDeyeSetting===null
      ?card("Maksymalny prąd ładowania Deye",num(deyeLimit,2),"A",'Nastawa Deye: '+num(deyeSetting,2)+' A.','load','deye_grid_charge_limit')
      :card("Maksymalny prąd ustawiony w Deye",num(observedDeyeSetting,2),"A","Odczyt nastawy falownika. Automatyczny limit czeka na komplet pomiarów.","load","diagnostic_max_charge_current_number_value");
    // Use the same confirmed pause condition for the label and its warning tile.
    const chargePaused=fresh&&active&&d.inputs?.telemetry_valid===true&&Object.hasOwn(chargePauseMessages,c.current_hold_reason);
    const sourceNames={g11_schedule:"własny harmonogram G11",own_plan:"bieżący plan",dated_cache:"ostatni poprawny plan",dated_cache_with_retained_raise:"plan z dodatkowym zapasem",unreachable_plan_raise:"podwyższony zapas",winter_fallback:"zapas na zimę",summer_emergency_fallback:"awaryjne doładowanie",own_deterministic_planner:"bieżący plan"};
    const selectedSource=Object.hasOwn(sourceNames,c.target_source)?sourceNames[c.target_source]:"oczekiwanie na plan";
    // Green requires fresh validated measurements and an active regulator; a mode flag alone is insufficient.
    const phaseModel=c.phase_model==="aggregate_ct"?"Budżet sumaryczny w trybie Zero Export To CT":c.phase_model==="aggregate_load"?"Budżet sumaryczny w trybie Zero Export To Load":o.hardware_profile?.phases===1?"Falownik jednofazowy — faza "+(o.hardware_profile.inverter_phase||"niepotwierdzona"):fresh&&d.inputs?.grid_charge_balanced===true?"Bilansowanie poboru GRID potwierdzone":"Wariant zachowawczy — bilansowanie GRID niepotwierdzone";
    const basicField=(key,button)=>{const r=key==="min_soc_percent"&&reserveWritable?[reserveMin,reserveMax,reserveStep]:ranges[key],value=Object.hasOwn(this.drafts,key)?this.drafts[key]:(key==="min_soc_percent"?(floor??40):o[key]??"");return '<label>'+esc(labels[key])+'<input data-key="'+key+'" type="number" min="'+r[0]+'" max="'+r[1]+'" step="'+r[2]+'" value="'+esc(value)+'"><button data-save="'+key+'" '+(this.busy||key==="min_soc_percent"&&!reserveWritable?'disabled':'')+'>'+esc(button)+'</button>'+this.settingHistory(key,labels[key])+'</label>';};
    const focusOtherSources=this.shadowRoot.activeElement?.id==="sources-other-toggle";
    const focusedSourceGroup=this.shadowRoot.activeElement?.dataset?.sourceGroup;
    const tabScroll=this.shadowRoot.querySelector(".ems-dashboard-links")?.scrollLeft||0;
    const previousChart=this.shadowRoot.querySelector(".season-chart-scroll");
    const archiveScroll=!this.seasonChartResetScroll&&previousChart?.clientWidth>0?
      {left:previousChart.scrollLeft,atEnd:previousChart.scrollLeft+previousChart.clientWidth>=previousChart.scrollWidth-1}:null;
    this.seasonChartResetScroll=false;
    const settingsDisclosure='<details><summary id="settings-toggle">Ustawienia zaawansowane i szczegóły</summary>';
    const renderedSections=new Set();
    const view=(section,content)=>{
      if(this.dashboardEmbedded)return content;
      // Only the first block of each standalone tab loses its leading margin.
      // Later groups of the same tab retain their regular inter-card spacing.
      const first=!renderedSections.has(section);
      renderedSections.add(section);
      return '<div data-ems-view="'+section+'"'+(first?' data-ems-first-view="true"':'')+'>'+content+'</div>';
    };
    const sectionStyles=this.panelSections().map(([section])=>
      'main[data-ems-section]:not([data-ems-section="'+section+'"]) [data-ems-view="'+section+'"]{display:none}').join("");
    this.shadowRoot.innerHTML='<style>'+
      ".meter-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}.meter-tile{padding:16px;border-inline-start:3px solid var(--divider-color,#d2d8df)}.meter-tile h3{margin:0 0 3px;font-size:16px}.meter-tile strong{font-variant-numeric:tabular-nums}.meter-info{border-inline-start-color:var(--ems-info);background:linear-gradient(#ffd60a14,#ffd60a14),var(--ems-surface)}.meter-load{border-inline-start-color:var(--ems-load);background:linear-gradient(#0984ff16,#0984ff16),var(--ems-surface)}.meter-good{border-inline-start-color:var(--ems-ok);background:linear-gradient(#30d15820,#30d15820),var(--ems-surface)}.meter-target{border-inline-start-color:#90ed9c;background:linear-gradient(#90ed9c3d,#90ed9c3d),var(--ems-surface)}.meter-alert{border-inline-start-color:var(--ems-bad);background:linear-gradient(#ff453a30,#ff453a30),var(--ems-surface)}.grid.model-target-grid{grid-template-columns:repeat(auto-fit,minmax(min(100%,205px),1fr))}.solcast-panel h3{margin:0 0 12px}.solcast-panel .api-usage{margin-top:16px;padding-top:16px;border-top:1px solid var(--divider-color)}.solcast-panel .solcast-forecast-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.solcast-panel strong{overflow-wrap:anywhere} .panel-info-list{list-style:none;margin:14px 0 10px;padding:0;display:grid;gap:6px}.panel-info-list li{--metadata-tone:#71bcff;--metadata-tint:#318bd029;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:5px 14px;padding:8px 12px;border-inline-start:3px solid var(--metadata-tone);border-radius:8px;background:linear-gradient(var(--metadata-tint),var(--metadata-tint)),var(--ems-surface)}.panel-info-list .info-read,.panel-info-list .solcast-meta-read{--metadata-tone:#c5a5ff;--metadata-tint:#845bd52b}.panel-info-list .info-source,.panel-info-list .solcast-meta-source{--metadata-tone:#62d6bd;--metadata-tint:#269e842b}.panel-info-list .info-warning,.panel-info-list .is-missing{--metadata-tone:#e4c36f;--metadata-tint:#dcad3430}.panel-info-list :is(time,b){font-weight:650;font-variant-numeric:tabular-nums} .hardware-summary-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,370px),1fr));gap:16px}.hardware-summary-grid h3{margin:8px 0 0}.hardware-summary-grid .panel-info-list{margin-top:8px}.command-attempts{list-style:none;display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,290px),1fr));gap:10px;padding:0;margin:10px 0 16px}.command-attempt{padding:13px;border:1px solid var(--divider-color);border-radius:var(--ha-card-border-radius,12px);background:var(--ems-surface)}.command-attempt-top,.command-attempt-setting{display:flex;align-items:center;justify-content:space-between;gap:6px 12px;flex-wrap:wrap}.command-attempt-top time,.command-attempt-setting span{color:var(--secondary-text-color);font-size:13px}.command-attempt-setting{margin:3px 0 8px}.command-attempt-setting strong{font-size:26px}.command-outcome{padding:3px 7px;border-radius:7px;font-size:12px;background:#d8a34131}.command-outcome.is-accepted{background:#30d15827}.command-attempt p.ems-message{margin:0}.meter-direction{font-size:13px;font-weight:650}.meter-phases{display:flex;flex-wrap:wrap;gap:6px;margin:12px 0 0}.meter-phases div{flex:1 1 70px;background:var(--secondary-background-color,#edf1f5);padding:6px 8px;border-radius:6px}.meter-phases dt{color:var(--secondary-text-color);font-size:12px}.meter-phases dd{margin:1px 0 0;font-weight:650;font-variant-numeric:tabular-nums}.meter-phases small{font-size:11px;font-weight:400}@media(max-width:560px){.meter-grid{grid-template-columns:1fr}}"+
      ".model-power{margin-top:16px}.model-power .grid{grid-template-columns:repeat(2,minmax(0,1fr))}.model-power .label{font-size:14px}.model-power .model-power-value{font-size:clamp(27px,3.5vw,36px)}.model-power-value small{font-size:16px}@media(max-width:480px){.model-power .grid{grid-template-columns:1fr}}"+
      ".model-chart{display:grid;grid-template-columns:auto minmax(0,1fr);gap:8px;margin-top:28px}.model-chart-scale{position:relative;height:230px;color:var(--secondary-text-color);font-size:12px}.model-chart-scale span{position:absolute;right:0;transform:translateY(-50%)}.model-chart-scale{min-width:36px}.model-chart-scale span:nth-child(2){top:50%}.model-chart-scale span:last-child{top:100%}.model-chart-plot{position:relative;border-left:1px solid var(--divider-color);border-bottom:1px solid var(--divider-color)}#model-chart{cursor:crosshair;touch-action:pan-y;overflow:visible}#model-chart-crosshair line{stroke:var(--secondary-text-color);stroke-dasharray:4 4;vector-effect:non-scaling-stroke}#model-chart-readout{position:absolute;top:4px;margin:4px;padding:6px 8px;border-radius:6px;background:var(--card-background-color,var(--primary-background-color));color:var(--primary-text-color);border:1px solid var(--divider-color);font-size:12px;pointer-events:none}.model-chart-times{position:relative;height:19px;margin-top:6px;color:var(--secondary-text-color);font-size:12px}.model-chart-times time{position:absolute;white-space:nowrap;transform:translateX(-50%)}.model-chart-times time:first-child{transform:none}.model-chart-times time:last-child:not(:first-child){transform:translateX(-100%)}.model-chart-body>p{margin:0 0 8px}@media(max-width:520px){.model-chart-times time:not(:first-child):not(:last-child){display:none}}"+
      ":host{display:block;min-height:100vh;background:var(--ha-panel-background,var(--lovelace-background,var(--background-image,var(--ems-dashboard-background,var(--primary-background-color,#fafafa)))));color:var(--primary-text-color,#212121);font:15px var(--primary-font-family,var(--ha-font-family-body,system-ui))}:host([dashboard-embedded]){min-height:0;background:transparent}*{box-sizing:border-box}main{max-width:1180px;margin:auto;padding:32px 24px 64px}header{position:sticky;top:0;z-index:3;display:flex;align-items:center;justify-content:space-between;gap:18px;margin-bottom:24px}h1{font-size:28px;margin:0}h2{font-size:19px;margin:0 0 16px}.eyebrow{color:var(--secondary-text-color);font-size:12px;letter-spacing:1.7px;text-transform:uppercase;margin-bottom:8px}.pill{padding:9px 14px;border-radius:var(--ha-border-radius-pill,100px);background:var(--label-badge-background-color,var(--secondary-background-color));color:var(--label-badge-text-color,var(--primary-text-color));border:1px solid var(--divider-color);font-weight:650}.grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px}.stats{grid-template-columns:repeat(4,minmax(0,1fr))}header,article,section{background:var(--ha-card-background,var(--card-background-color,#fff));backdrop-filter:var(--ha-card-backdrop-filter,none);border-width:var(--ha-card-border-width,1px);border-style:solid;border-color:var(--ha-card-border-color,var(--divider-color,#e0e0e0));border-radius:var(--ha-card-border-radius,var(--ha-border-radius-lg,12px));box-shadow:var(--ha-card-box-shadow,none);color:var(--primary-text-color);padding:22px}.label,.sub{display:block;color:var(--secondary-text-color);font-size:13px}.sub{margin-top:10px;min-height:16px}strong{display:block;font-size:32px;line-height:1.5;letter-spacing:-1px}strong small{font-weight:450;letter-spacing:0;font-size:16px;margin-left:5px}section{margin-top:18px}.notice{padding:14px 18px;background:var(--secondary-background-color);color:var(--primary-text-color);border-radius:var(--ha-card-border-radius,12px);line-height:1.6;margin:18px 0}.warning{border-inline-start:4px solid var(--warning-color)}.error{border-inline-start:4px solid var(--error-color)}.actions{display:flex;gap:10px;flex-wrap:wrap;margin:18px 0}"+
      "button,.button-link{font:inherit;display:inline-flex;align-items:center;justify-content:center;text-align:center;text-decoration:none;line-height:normal;cursor:pointer;border:1px solid transparent;border-radius:var(--ha-button-border-radius,var(--ha-border-radius-pill,20px));padding:11px 16px;background:var(--ems-button-background,var(--ha-color-fill-primary-normal-resting,var(--secondary-background-color)));color:var(--ems-button-text,var(--ha-color-on-primary-normal,var(--primary-color)));font-weight:var(--ha-font-weight-medium,600);box-shadow:var(--ha-button-box-shadow,none)}button.secondary,.button-link.secondary{background:transparent;color:var(--primary-color);border-color:var(--divider-color)}button:hover:not(:disabled),.button-link:hover{background:var(--ems-button-hover,var(--ha-color-fill-primary-normal-hover,var(--secondary-background-color)))}button:focus-visible,a:focus-visible,input:focus-visible,select:focus-visible,summary:focus-visible{outline:2px solid var(--ha-color-focus,var(--primary-color));outline-offset:3px}button:disabled,input:disabled,select:disabled{opacity:1;color:var(--input-disabled-ink-color,var(--secondary-text-color));background:var(--input-disabled-fill-color,var(--secondary-background-color));border-color:var(--divider-color);cursor:not-allowed} input:is([data-key=inverter_max_power_kw],[data-key=inverter_phase_max_power_kw]):disabled{color:var(--primary-text-color);-webkit-text-fill-color:var(--primary-text-color)} .mode-controls{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;width:100%}.mode-controls button{white-space:normal}svg{width:100%;height:230px;display:block}svg polyline{stroke:var(--primary-color)}svg line{stroke:var(--warning-color,var(--secondary-text-color))}.legend{font-size:12px;color:var(--secondary-text-color)}.fields{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:18px}label{display:block;font-size:13px;color:var(--input-label-ink-color,var(--secondary-text-color))}input,select{margin-top:7px;width:100%;border:1px solid var(--input-idle-line-color,var(--divider-color));border-radius:var(--ha-border-radius-md,8px);background:var(--input-fill-color,var(--ha-color-form-background,var(--secondary-background-color)));color:var(--input-ink-color,var(--primary-text-color));padding:10px;font:inherit;caret-color:var(--primary-color);accent-color:var(--primary-color)}select option,optgroup{background:var(--primary-background-color,Canvas);color:var(--primary-text-color,CanvasText)}select option:disabled{color:var(--secondary-text-color,GrayText)}label button{margin-top:8px;padding:7px 10px;font-size:12px}.table{overflow-x:auto}table{width:100%;border-collapse:collapse;font-size:13px}#telemetry-diagnostics-table td:last-child{white-space:normal;min-width:12ch}th,td{text-align:right;white-space:nowrap;padding:9px 12px;border-bottom:1px solid var(--divider-color)}th:first-child,td:first-child{text-align:left}footer{color:var(--secondary-text-color);font-size:12px;line-height:1.7;margin-top:24px}a{color:var(--primary-color);text-underline-offset:3px}summary{cursor:pointer;padding:18px 2px;font-weight:650}.reserve label{max-width:320px}.loads{display:grid;gap:12px;list-style:none;padding:0}.load-row{display:grid;gap:12px;min-width:0}.load-title{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}.load-title h3{margin:0}.load-readings{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,170px),1fr));gap:8px}.load-reading{display:grid;gap:4px;padding:10px 12px;border-radius:10px;background:var(--secondary-background-color);overflow-wrap:anywhere}.load-reading b{font-size:1.2em}.load-reading small,.load-reading span{color:var(--secondary-text-color)}.load-row .actions{margin:0}.load-switch{display:flex;align-items:center;gap:7px;min-width:65px}.load-switch input{width:20px;height:20px;margin:0}code{overflow-wrap:anywhere}fieldset{border:0;padding:0;margin:0}.check{display:flex;align-items:center;gap:10px;margin-top:20px}.check input{width:auto;margin:0}form,.solcast-editor{border-top:1px solid var(--divider-color);margin-top:18px;padding-top:6px}.solcast-note{white-space:pre-line}"+
      ".hardware-heading{display:flex;align-items:center;justify-content:space-between;gap:8px 12px;flex-wrap:wrap;margin-bottom:12px}.hardware-heading h2{flex:1 1 155px;min-width:0;margin:0!important}.hardware-heading button{flex:0 0 auto;margin:0 0 0 auto;max-width:100%;white-space:normal}.hardware-editor{margin:0 0 12px}.hardware-editor .notice:first-child{margin-top:0}@media(max-width:420px){.hardware-heading{gap:6px}.hardware-heading h2{flex-basis:100px}.hardware-heading button{font-size:13px;padding:7px 9px}}"+
      ".season-chart{margin:12px 0 16px}.season-chart h4{font-size:15px;margin:6px 0;font-weight:650}.season-indicators [data-season-trend=up] strong{color:#43b963}.season-indicators [data-season-trend=down] strong{color:#f4b65b}.season-indicators strong .history-value{color:inherit}.season-chart-heading{display:flex;align-items:center;justify-content:space-between;gap:12px}.season-chart-heading label{display:flex;align-items:center;gap:8px}.season-chart-heading select{margin:0;width:auto;max-width:145px}.season-chart-status,.season-chart-readout{font-size:13px;margin:6px 0 10px;color:var(--primary-text-color)}.season-chart-readout{font-variant-numeric:tabular-nums;padding:7px 10px;background:var(--secondary-background-color);border-radius:5px}.season-trend-line{position:absolute;inset:0 auto auto 0;width:100%;height:220px;pointer-events:none;overflow:visible}.season-trend-line path{fill:none;stroke:#e5a6ff;stroke-width:2.5}.season-trend-line circle{fill:#e5a6ff;stroke:#e5a6ff;stroke-width:1}.season-chart-legend .season-trend-key{background:#e5a6ff;width:20px;height:3px;border-radius:1px}.season-chart-legend .season-p10{width:20px;height:2px;border-radius:0}.season-chart-legend{display:flex;flex-wrap:wrap;gap:6px 16px;font-size:13px;margin:6px 0 12px}.season-chart-legend span{display:inline-flex;align-items:center;gap:6px}.season-chart-legend i{display:inline-block;width:12px;height:12px;border-radius:2px}.season-chart .actual{background:#43b963}.season-chart .p50{background:#5aa9de}.season-chart .season-p10{background:#f4b65b}.season-chart-grid{display:grid;grid-template-columns:48px minmax(0,1fr);gap:8px}.season-chart-axis{display:flex;flex-direction:column;justify-content:space-between;text-align:right;font-size:12px;height:224px}.season-chart-scroll{min-width:0;overflow-x:auto;padding-bottom:4px}.season-chart-days{display:grid;grid-template-columns:repeat(var(--season-days),minmax(24px,1fr));min-width:calc(var(--season-days)*34px);gap:3px;position:relative}.season-chart-days[data-window=all]{min-width:calc(var(--season-days)*26px)}.season-day{min-width:0;outline-offset:-2px;text-align:center}.season-bars{height:220px;display:flex;justify-content:center;align-items:flex-end;position:relative;background:linear-gradient(to top,var(--divider-color) 1px,transparent 1px 50%,var(--divider-color) 50% calc(50% + 1px),transparent calc(50% + 1px));gap:2px}.season-bar{display:block;width:40%;border-radius:3px 3px 0 0}.season-bar.zero{min-height:2px}.season-bar.missing{background:transparent;height:0}.season-bars .season-p10{position:absolute;width:40%;height:2px;right:5%;z-index:1}.season-day small{display:block;white-space:nowrap;font-size:12px;text-align:center;min-height:16px;margin-top:3px}.season-indicators>div,.season-complete-tile{background:var(--secondary-background-color);border:1px solid var(--divider-color);border-radius:8px;padding:10px;overflow-wrap:anywhere}.season-indicators strong,.season-complete-tile strong{display:block;font-size:1.15em;margin-top:5px}.season-completeness{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(150px,100%),1fr));gap:8px;margin-top:12px}.season-complete-tile small{font-size:.75em;color:var(--secondary-text-color)}.season-complete-track{height:6px;border-radius:4px;background:var(--divider-color);margin-top:8px;overflow:hidden}.season-complete-track i{height:100%;display:block;background:var(--primary-color);border-radius:4px}@media(max-width:420px){.season-chart-heading{flex-wrap:wrap;gap:6px}.season-chart-heading label{margin-inline-start:auto}.season-chart-grid{grid-template-columns:38px minmax(0,1fr)}.season-chart-legend{gap:4px 10px}.season-indicators>div{padding:8px}}"+
      ".top-balance{margin-bottom:24px}.top-balance .balance-header{display:flex;align-items:center;justify-content:space-between;gap:8px 14px;flex-wrap:wrap;margin-bottom:12px}.top-balance .balance-heading{font-size:19px!important;font-weight:650!important;color:var(--primary-text-color);line-height:1.35;margin:16px 0 8px!important}.top-balance .balance-header h2{margin:0!important;flex:1 1 270px}.balance-header #top-balance{margin-inline-start:auto;flex:0 0 auto}.top-balance .balance-editor-label{display:block}.top-balance .panel-info-list{margin:8px 0 10px}.top-balance .panel-info-list b{text-align:start}.top-balance .balance-module-row{flex-wrap:nowrap;gap:8px 12px}.balance-module-name{flex:1 1 0;min-width:0;overflow-wrap:anywhere}.top-balance .balance-module-name .history-value{max-width:100%;min-width:0;white-space:normal;overflow-wrap:anywhere;text-align:start}.balance-row-actions{display:flex;align-items:center;gap:6px;flex:0 0 auto;margin-inline-start:auto}.balance-row-actions button{padding:7px 10px;white-space:nowrap}.top-balance #top-balance-modules{flex:1 1 0;width:100%;min-width:0;max-width:none}.top-balance .balance-settings{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,180px),1fr));align-items:end;gap:12px;margin:8px 0 0}.balance-settings label{display:grid;gap:4px;font-size:15px;min-width:0}.balance-settings input{width:100%;max-width:none}.top-balance .legend{font-size:15px;line-height:1.4}@media(max-width:420px){.top-balance .balance-module-row{gap:6px}.balance-row-actions{gap:4px}.balance-row-actions button{padding:5px 7px}.top-balance .balance-heading{overflow-wrap:anywhere}}"+
      // Keep each day on one track. Scroll the row when the cards reach their readable minimum.
      ".slot-plan-heading{margin-top:24px}.slot-plan-heading h3{font-size:21px;margin-bottom:6px}.slot-plan-heading p,.slot-plan-note{line-height:1.6;color:var(--secondary-text-color);font-size:13px;max-width:760px}.slot-day{margin-top:22px}.slot-day>h3{font-size:16px;margin:0 0 12px}.slot-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:12px}.slot-card{border-top:3px solid var(--divider-color)}.slot-card:has(.charge-allowed){border-top-color:var(--success-color,#4caf85)}.slot-card:has(.charge-protected){border-top-color:var(--info-color,#64a6e8)}.slot-card .charge-allowed{color:var(--success-color,#4caf85)}.slot-card .charge-protected{color:var(--info-color,#64a6e8)}.slot-card{padding:18px 14px;text-align:center;min-width:0;box-shadow:none;border-radius:16px}.slot-card.is-current{border-color:var(--primary-color);background:var(--ha-color-fill-primary-quiet-resting,var(--ha-card-background,var(--card-background-color,#fff)))}.slot-card.is-past{background:var(--secondary-background-color);color:var(--secondary-text-color)}.slot-card-top{display:flex;justify-content:space-between;align-items:center;gap:6px;text-align:left;min-height:26px}.slot-zone{font-size:12px;font-weight:650;color:var(--secondary-text-color)}.slot-card h4{font-size:15px;line-height:1.5;margin:10px 0 6px}.slot-permission{font-size:12px;min-height:36px;line-height:1.5;margin:0 0 10px;color:var(--secondary-text-color)}.slot-badge{display:inline-block;font-size:10px;line-height:1.5;font-weight:650;padding:3px 7px;border-radius:20px;background:var(--secondary-background-color);color:var(--secondary-text-color)}.slot-badge.current{background:var(--ha-color-primary-90,var(--secondary-background-color));color:var(--primary-text-color)}.slot-badge.fallback{background:var(--ha-color-warning-90,var(--secondary-background-color));color:var(--primary-text-color);margin:6px 0}.slot-number{font-size:23px;font-weight:650}.slot-role{font-size:13px;font-weight:650;margin:10px 0 4px}.slot-explanation{font-size:11px;line-height:1.5;color:var(--secondary-text-color);min-height:33px;margin:0}.slot-reserve{font-size:11px;color:var(--secondary-text-color);margin:7px 0}.slot-projection{margin-top:14px;padding-top:12px;border-top:1px solid var(--divider-color)}.slot-projection span,.slot-projection small{display:block;color:var(--secondary-text-color);font-size:11px;line-height:1.5}.slot-projection b{display:block;font-size:15px;line-height:1.7;font-weight:600}.slot-plan-note{margin-bottom:0}.stats article{padding:18px}.stats strong{font-size:28px;overflow-wrap:anywhere}.stats .sub{line-height:1.5}.slot-grid article strong{font-size:28px}details>summary{font-size:17px;line-height:1.5}details{border-top:1px solid var(--divider-color);margin-top:24px}details[open]>summary{margin-bottom:4px}@media(max-width:480px){.slot-card{padding:14px 9px}.slot-card h4{font-size:13px}.slot-zone{font-size:10px}.slot-card-top{align-items:flex-start;flex-direction:column}.slot-explanation{min-height:48px}.stats strong{font-size:24px}}@media(prefers-reduced-motion:reduce){*{scroll-behavior:auto}}.slot-card .slot-permission,.slot-card .slot-explanation,.slot-card .slot-card-top{min-height:0}.slot-card .slot-projection{margin-top:8px;padding-top:7px}.slot-card .slot-role{margin-top:5px}.slot-badge.current{background:var(--primary-color);color:var(--text-primary-color,#111)}"+
      // Use the HA theme surface and its switch/slider accents. Keep explicit semantic labels and iOS status fallbacks.
      ":host{--ems-ok:var(--switch-checked-track-color,#30d158);--ems-bad:var(--error-color,#ff453a);--ems-info:#ffd60a;--ems-load:var(--paper-slider-active-color,#0984ff);--ems-surface:var(--ha-card-background,var(--card-background-color,#fff))}.notice{--ems-tone:var(--ems-info);--ems-tint:#ffd60a20;border-inline-start:4px solid var(--ems-tone);background:linear-gradient(var(--ems-tint),var(--ems-tint)),var(--ems-surface)}.ems-message,.notice.ems-message{--ems-tone:#e6c75c;--ems-tint:#f6d95d35;background:linear-gradient(var(--ems-tint),var(--ems-tint)),var(--ems-surface)}.ems-message,.notice.ems-message,.notice[data-severity]{display:block;padding:14px 18px;border-inline-start:4px solid var(--ems-tone);border-radius:var(--ha-card-border-radius,12px);font-size:15px;line-height:1.6;white-space:normal;text-align:start}.ems-message p{margin:3px 0}.ems-message small{color:var(--secondary-text-color)}.runtime-history-toggle,.runtime-history-toggle:hover:not(:disabled){display:block;width:100%;padding:0;border:0;background:none;color:inherit;box-shadow:none;font:inherit;text-align:start}.runtime-history-toggle .notice{display:block}.history-value,.history-value:hover:not(:disabled){padding:0;border:0;background:none;color:inherit;box-shadow:none;font:inherit;text-align:start;text-decoration:none}.setting-history,.setting-history:hover:not(:disabled){margin-inline-start:12px;color:var(--primary-color)}.notice.runtime-idle{--ems-tone:#5aa7e6;--ems-tint:#5aa7e622}.notice.error{--ems-tone:var(--ems-bad);--ems-tint:#ff453a33}.notice.success{--ems-tone:var(--ems-ok);--ems-tint:#30d15824}.pill.status-good,.pill.status-info{border-color:var(--ems-tone);background:linear-gradient(var(--ems-tint),var(--ems-tint)),var(--ems-surface)}.pill.status-good{--ems-tone:var(--ems-ok);--ems-tint:#30d15824}.pill.status-info{--ems-tone:var(--ems-info);--ems-tint:#ffd60a24}"+
      // Only the opaque HA toolbar is sticky. Keeping the EMS header in normal
      // flow prevents its translucent background from showing cards beneath it.
      ".ems-header{position:static;flex-direction:column;align-items:stretch;gap:12px}.ems-ha-bar{--ems-ha-bar-height:calc(var(--header-height,56px) + var(--safe-area-inset-top,0px));position:sticky;top:0;z-index:5;height:var(--ems-ha-bar-height);background-color:var(--app-header-background-color,var(--primary-color));color:var(--app-header-text-color,white);backdrop-filter:var(--app-header-backdrop-filter,none);font-family:var(--ha-font-family-body,Roboto,sans-serif);font-size:var(--ha-font-size-m,14px);font-weight:var(--ha-font-weight-medium,500)}.ems-ha-bar.dashboard-views{--ems-ha-side:108px;--ems-ha-safe-inline:max(var(--safe-area-inset-left,0px),var(--safe-area-inset-right,0px));display:grid;grid-template-columns:minmax(var(--ems-ha-side),1fr) minmax(0,max-content) minmax(var(--ems-ha-side),1fr);align-items:center;gap:6px;padding:var(--safe-area-inset-top,0px) calc(12px + var(--ems-ha-safe-inline)) 0;border-bottom:var(--app-header-border-bottom,none)}.ems-dashboard-strip{grid-column:2;grid-row:1;position:relative;min-width:0;height:100%}.ems-bar-version{grid-column:3;grid-row:1;justify-self:end;padding-inline:4px;white-space:nowrap;font-size:16px;font-weight:650;font-variant-numeric:tabular-nums}.ems-dashboard-links{display:flex;align-items:center;gap:6px;overflow-x:auto;min-width:0;height:100%;scrollbar-width:none;scroll-padding-inline:32px}.ems-scroll-views{position:absolute;inset-block:0;inset-inline-end:0;width:28px;padding:0;border:0;border-radius:0;color:#e0fff3;background:#16594d;font-size:24px}.ems-scroll-views[hidden]{display:none}#ems-views-back{inset-inline-start:0;inset-inline-end:auto}.ems-scroll-views:dir(rtl){transform:scaleX(-1)}.ems-ha-bar a{display:inline-flex;align-items:center;gap:6px;white-space:nowrap;text-decoration:none;padding:0 14px;font-weight:650}.ems-ha-bar a{height:36px;color:var(--ems-section-text,#e0fff3);border:1px solid var(--ems-section-border,#69bda6);border-radius:var(--ems-section-radius,6px);background:var(--ems-section-fill,linear-gradient(180deg,#206a5a,#12453e))}.ems-ha-bar a[aria-current=location]{border-color:var(--ems-section-active-border,#a5ffe0);box-shadow:inset 0 3px var(--ems-section-active-border,#a5ffe0);background:var(--ems-section-active-fill,linear-gradient(180deg,#288672,#155f52))}.ems-ha-bar a:hover{border-color:var(--ems-section-active-border,#a5ffe0)}.ems-ha-bar+main .ems-layout{grid-template-columns:minmax(0,1fr)}.ems-ha-bar :is(a,.ems-scroll-views):focus-visible{outline:2px solid #ffe6ab;outline-offset:-4px}.ems-ha-bar #ems-ha-menu{display:none;grid-column:1;grid-row:1;justify-self:start;width:40px;height:40px;margin:0;padding:0;background:transparent;color:inherit;border:0;border-radius:50%}.ems-ha-bar #ems-ha-menu:hover{background:var(--ha-ripple-hover-color,transparent)}@media(max-width:870px){.ems-ha-bar.dashboard-views{--ems-ha-side:80px;padding-inline:calc(4px + var(--ems-ha-safe-inline))}.ems-bar-version{font-size:13px;padding:0}.ems-ha-bar #ems-ha-menu{display:inline-flex}}.ems-side-nav{display:flex;gap:6px}.ems-side-nav a{display:block;padding:8px 12px;border-radius:10px;color:var(--primary-text-color);text-decoration:none;font-weight:600}.ems-side-nav a:hover{background:var(--secondary-background-color);color:var(--primary-color)}.ems-layout{display:grid;grid-template-columns:154px minmax(0,1fr);gap:16px}.ems-side-nav{position:sticky;top:calc(var(--header-height,56px) + var(--safe-area-inset-top,0px) + 12px);align-self:start;flex-direction:column;padding:8px;background:var(--ems-surface);border-radius:var(--ha-card-border-radius,12px)}.ems-content{min-width:0}.ems-menu-toggle{display:none}[data-panel-section]:focus-visible{outline-offset:1px}[id^=ems-][tabindex]{scroll-margin-top:calc(var(--header-height,56px) + var(--safe-area-inset-top,0px) + 16px)}@media(max-width:900px){.ems-layout{display:block}.ems-menu-toggle{display:inline-flex}.ems-side-nav{display:none;position:static;margin-bottom:12px}.ems-side-nav.menu-open{display:flex;flex-flow:row wrap}}"+
      // A standalone tab always starts at the natural top of main. The
      // controls' own bottom margin is the single source of vertical spacing.
      "main[data-ems-section]{scroll-margin-top:var(--ems-ha-offset)}main[data-ems-section] [data-ems-first-view]>:first-child,main[data-ems-section] .ems-content>[data-action-error]{margin-block-start:0}"+
      // The controls share the theme's translucent card surface. Blur the
      // content behind the sticky row so its text never competes with controls.
      "main{--ems-controls-height:76px;--ems-ha-offset:calc(var(--header-height,56px) + var(--safe-area-inset-top,0px))}.ems-controls{position:sticky;top:var(--ems-ha-offset);z-index:4;min-height:var(--ems-controls-height);display:flex;flex-direction:column;align-items:stretch;gap:6px;padding:8px 16px;margin-bottom:24px;background:var(--ha-card-background,var(--card-background-color,#fff));backdrop-filter:blur(14px);border:1px solid var(--divider-color);border-radius:var(--ha-card-border-radius,12px)}.ems-current-message .notice{display:block;margin:0;padding-block:7px}.ems-current-message .notice+.notice{margin-top:4px}.ems-controls .ems-header{width:100%;margin:0;padding:0;background:transparent;border:0;box-shadow:none;backdrop-filter:none}.ems-controls .mode-controls{flex-wrap:nowrap}.ems-controls .pill,.ems-controls #mode{white-space:nowrap;font-size:16px}.ems-controls .pill{padding:10px 16px}.ems-controls #mode{padding:12px 18px}[id^=ems-][tabindex],section:has(>[id^=ems-][tabindex]){scroll-margin-top:calc(var(--ems-ha-offset) + var(--ems-sticky-height,var(--ems-controls-height)) + 24px)}.ems-side-nav{top:calc(var(--ems-ha-offset) + var(--ems-sticky-height,var(--ems-controls-height)) + 12px)}@media(max-width:900px){main{--ems-controls-height:106px}.ems-controls{padding:8px 12px}.ems-controls .ems-header{gap:4px}.ems-controls .ems-menu-toggle{align-self:flex-start;padding:4px 9px}.ems-side-nav.menu-open{position:fixed;top:calc(var(--ems-ha-offset) + var(--ems-sticky-height,var(--ems-controls-height)) + 8px);inset-inline:14px;z-index:6;max-height:50vh;overflow:auto;background:var(--primary-background-color,#2c2c2e)}}@media(max-width:420px){.ems-controls .pill,.ems-controls #mode{font-size:14px;padding:9px 10px}}"+
      // Lovelace supplies the surrounding navigation. The card retains the
      // panel theme's own background, including a configured wallpaper.
      ":host([dashboard-embedded]){min-height:0}:host([dashboard-embedded]) main{padding-top:14px}"+
      "@media(max-width:760px){main{padding:24px 14px}.grid,.stats,.fields{grid-template-columns:repeat(2,minmax(0,1fr))}header{align-items:flex-start}h1{font-size:24px}header,article,section{padding:16px}strong{font-size:27px}}@media(max-width:600px){header{flex-direction:column;gap:10px}.mode-controls{width:100%;justify-content:space-between}}@media(max-width:420px){.fields{grid-template-columns:1fr}.pill{font-size:12px;padding:8px}header{gap:8px}.sub{font-size:11px}}"+
      TECHNICAL_PANEL_CSS+sectionStyles+
      ".tn-cockpit{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:1px;background:var(--tn-line);border-top:1px solid var(--tn-line)}.tn-kpi{background:var(--ems-surface);padding:14px 18px;min-width:0}.tn-kpi>span,.tn-kpi small{display:block;color:var(--secondary-text-color);font-size:13px}.tn-nums strong .tn-missing{font-size:14px;letter-spacing:normal;line-height:1.35;display:block;white-space:normal;max-width:130px}.tn-kpi b{display:block;font-size:clamp(15px,2.1cqw,20px);line-height:1.35;margin:5px 0;overflow-wrap:anywhere}.tn-kpi.low b{color:var(--tn-good)}.tn-kpi.high b{color:var(--tn-bad)}.tn-kpi.target b{color:var(--tn-proj)}.tn-key>div{flex-wrap:wrap;gap:8px 14px!important}.tn-key .reserve-key:before{border-top:2px dashed #e2a351!important}.tn-plot .tn-reserve-line{stroke:#e2a351;stroke-dasharray:4 4;stroke-width:1.5}.tn-wrap .tn-band.low{background-color:color-mix(in srgb,var(--tn-good) 10%,transparent)!important}.tn-wrap .tn-band.high{background-color:color-mix(in srgb,var(--tn-bad) 10%,transparent)!important}.slot-grid{display:grid;grid-template-columns:1fr!important;gap:7px}.slot-grid .slot-card{display:grid;grid-template-columns:minmax(0,1.05fr) minmax(0,.8fr) minmax(0,1.25fr);gap:8px 14px;text-align:left;padding:12px 14px;border:1px solid var(--divider-color);border-inline-start-width:3px;border-radius:6px;min-width:0}.slot-grid .slot-card:has(.charge-allowed){border-inline-start-color:var(--success-color,#4caf85)}.slot-grid .slot-card:has(.charge-protected){border-inline-start-color:var(--info-color,#64a6e8)}.slot-grid .slot-card.is-current{border-color:var(--primary-color);border-inline-start-width:3px}.slot-col{min-width:0}.slot-col>span,.slot-col>small{display:block;font-size:12px;line-height:1.35;color:var(--secondary-text-color);margin:2px 0 4px;overflow-wrap:anywhere}.slot-col>b,.slot-grid .slot-number{font-size:17px;font-weight:650;line-height:1.35;overflow-wrap:anywhere}.slot-grid .slot-number b{font:inherit}.slot-time h4{margin:0 0 4px;font-size:16px}.slot-time .slot-badge{display:inline-block;margin:4px 0}.slot-time .slot-permission{margin:3px 0;font-size:12px}.slot-row-note{grid-column:1/-1;margin:0;font-size:12px;color:var(--secondary-text-color);overflow-wrap:anywhere}.slot-col .history-value{max-width:100%;min-width:0;white-space:normal;overflow-wrap:anywhere}@container(max-width:500px){.tn-cockpit{grid-template-columns:1fr}.tn-kpi{padding:9px 13px}.tn-kpi b{font-size:16px}.tn-kpi small{font-size:12px}}@media(max-width:580px){.slot-grid .slot-card{grid-template-columns:1fr 1fr}.slot-time{grid-column:1/-1}.slot-col>small{font-size:11px}.slot-row-note{font-size:11px}}"+
      ".tn-head .tn-battery{height:auto!important;aspect-ratio:68 / 42}.tn-wrap .tn-row strong{font-size:1em!important;font-weight:650;line-height:1.35}.tn-wrap .tn-row span{font-size:1em!important}.tn-wrap .tn-point .history-value,.tn-wrap .tn-band .history-value{padding:0!important;min-height:0!important}.tn-wrap .tn-story h3{margin-bottom:5px!important}.tn-wrap .tn-status>div{font-size:15px}.tn-plot .tn-point.trough{margin-top:calc(1.4em + 17px)}.tn-plot .tn-point.trough:after{top:-14px}.tn-dates{font-weight:500;display:inline-block;font-size:15px;opacity:.88;margin-left:12px}.tn-wrap .tn-band.low{background-color:color-mix(in srgb,var(--tn-good) 6%,transparent)}@container(max-width:500px){.tn-wrap .tn-status>div{font-size:14px}.tn-chart .tn-plot .tn-band span{font-size:11px}.tn-wrap .tn-row time{font-size:12px}}"+
      ".tn-wrap{--tn-good:light-dark(#00604f,#68f0ce);--tn-proj:light-dark(#245593,#b8d5ff);--tn-bad:light-dark(#942c3d,#ffb5b6);--tn-line:color-mix(in srgb,currentColor 18%,transparent);--tn-now:light-dark(#925400,#ffda8c);container-type:inline-size;margin:12px 0 18px;font-size:15px;line-height:1.4;border:1px solid var(--tn-line);border-radius:13px;background:color-mix(in srgb,var(--ems-surface) 86%,#1b4577 14%);font-variant-numeric:tabular-nums}\n.tn-wrap h3{margin:0!important;font-size:18px!important;letter-spacing:normal;text-align:left}\n.tn-head,.tn-nums,.tn-key,.tn-key>div,.tn-story{display:flex;align-items:center;gap:21px}\n.tn-head{padding:21px 26px;background:linear-gradient(95deg,#17d8ab1e,transparent 68%)}\n.tn-battery{width:63px;color:var(--tn-good);flex-shrink:0}\n.tn-status{flex:1}.tn-live-info{font-weight:650;margin-block:3px}\n.tn-status>span,.tn-nums>span:first-child strong{color:var(--tn-good);font-weight:650}\n.tn-status>span{font-size:14px}\n.tn-status h3{font-size:clamp(20px,2.4cqw,26px)!important;margin:3px 0!important;line-height:1.26}\n.tn-nums{gap:26px;font-size:14px;flex-shrink:0}\n.tn-nums strong{display:block;font-size:clamp(34px,4cqw,48px);letter-spacing:-1px;line-height:1.14;margin-top:3px}\n.tn-nums i{font-size:32px;font-style:normal;opacity:.72}\n.tn-nums small{font-size:.65em}\n.tn-wrap .history-value{font:inherit!important;color:inherit!important;text-decoration:none!important;letter-spacing:inherit}\n.tn-head.out .tn-battery,.tn-head.out .tn-nums>span:first-child strong{color:var(--tn-bad)}\n.tn-chart{padding:18px 26px;border-block:1px solid var(--tn-line)}\n.tn-key{justify-content:space-between;font-size:14px}\n.tn-key>div span:before{content:\"\";display:inline-block;width:25px;border-top:3px solid var(--tn-good);vertical-align:middle;margin-right:7px}\n.tn-key>div span+span:before{border-top:3px dashed var(--tn-proj)}\n.tn-plot{position:relative;margin:56px 10px 33px 46px;height:clamp(175px,18cqw,230px);font-size:13px}\n.tn-plot>svg,.tn-band,.tn-now,.tn-grid,.tn-plot time,.tn-grid span,.tn-clock,.tn-point{position:absolute}\n.tn-plot>svg{inset:0;width:100%;height:100%;overflow:visible;pointer-events:none}\n.tn-plot path{stroke:var(--tn-good);fill:none;stroke-width:3.3;stroke-linecap:round;stroke-linejoin:round}\n.tn-plot path.predicted{stroke:var(--tn-proj);stroke-dasharray:7 7}\n.tn-grid{left:0;right:0;border-top:1px solid var(--tn-line);pointer-events:none}\n.tn-grid span{right:calc(100% + 6px);transform:translateY(-55%)}\n.tn-band{top:0;bottom:0;background:color-mix(in srgb,currentColor 6%,transparent);border-bottom:4px solid currentColor;box-shadow:inset 1px 0 var(--tn-line);display:flex;align-items:flex-end;justify-content:center;padding-bottom:7px;box-sizing:border-box}\n.tn-band span{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:96%;font-weight:600}\n.tn-band.low{color:var(--tn-good)}.tn-band.high{color:var(--tn-bad)}\n.tn-now{top:-13px;bottom:30px;border-left:1.6px dashed var(--tn-now);pointer-events:none}\n.tn-clock,.tn-plot time{transform:translateX(-50%);white-space:nowrap}\n.tn-clock{top:-44px;color:#152239;background:#ffda8c;padding:4px 11px;font-weight:700;border-radius:6px;left:clamp(52px,var(--at),100% - 52px)}\n.tn-plot time{top:calc(100% + 9px)}\n.tn-point{color:var(--tn-good);font-size:14px;font-weight:700;transform:translate(-50%,calc(-100% - 7px));white-space:nowrap}\n.tn-point:after{content:\"\";position:absolute;left:50%;bottom:-12px;width:9px;height:9px;transform:translateX(-50%);border-radius:50%;background:currentColor;box-shadow:0 0 0 2px var(--ems-surface)}\n.tn-point.pred{color:var(--tn-proj)}\n.tn-point.live{color:var(--tn-now);z-index:1}\n.tn-point.live:after{box-shadow:0 0 0 2px var(--ems-surface),0 0 0 6px #ffda8c47}\n.tn-point.under{margin-top:calc(1.4em + 17px)}.tn-point.under:after{top:-14px}\n.tn-plot .left{translate:50% 0}.tn-plot .right{translate:-50% 0}\n.tn-point.left:after{left:0}.tn-point.right:after{left:100%}\n.tn-story{align-items:stretch;padding:19px 26px;gap:26px}\n.tn-story>div{flex:1;min-width:0}.tn-story>div+div{border-left:1px solid var(--tn-line);padding-left:26px}\n.tn-row{display:grid;grid-template-columns:110px 1fr max-content;gap:8px;align-items:center;font-size:15px;padding:11px 0;border-bottom:1px solid var(--tn-line)}\n.tn-row:last-child{border-bottom:none}.tn-row time{font-size:14px}\n.tn-row span{display:flex;align-items:center;gap:9px}.tn-row span b{font-size:18px}\n.tn-row .plus{color:var(--tn-good)}.tn-row .minus{color:var(--tn-bad)}.tn-row strong{white-space:nowrap}\n.tn-details{padding:8px 0}.tn-details>h3{margin:0 0 8px}\n.tn-wrap :focus-visible{outline:2px solid currentColor;outline-offset:3px}\n@container(max-width:1040px){.tn-row{grid-template-columns:1fr max-content;gap:3px 6px}.tn-row time{grid-column:1/-1}.tn-nums{gap:14px}.tn-head{gap:14px}.tn-battery{width:48px}}\n@container(max-width:760px){.tn-head{display:grid;grid-template-columns:1fr auto;padding:15px;gap:8px}.tn-status{display:contents}.tn-status h3,.tn-status>div,.tn-nums{grid-column:1/-1}.tn-battery{grid-column:2;grid-row:1;width:40px}.tn-nums{justify-content:space-between;border-top:1px solid var(--tn-line);padding-top:10px;font-size:13px}.tn-nums>span+ i+span{text-align:right}.tn-nums i{font-size:23px}\n.tn-chart,.tn-story{padding:14px}.tn-story{display:block}.tn-story>div+div{border:none;border-top:1px solid var(--tn-line);padding:14px 0 0;margin-top:7px}.tn-row,.tn-status>div{font-size:14px}.tn-row time{font-size:13px}.tn-plot{margin:54px 4px 30px 32px;font-size:11px}.tn-key{flex-direction:column;align-items:flex-start;gap:7px;font-size:13px}.tn-plot .secondary{display:none}.tn-point{font-size:12px}.tn-band span{font-size:10px}.tn-clock{padding:4px 8px}.tn-nums strong{font-size:32px}}\n@container(max-width:400px){.tn-row{font-size:13px}.tn-row span{gap:4px}.tn-nums{gap:3px}.tn-nums strong{font-size:29px}.tn-nums i{font-size:19px}.tn-head,.tn-story,.tn-chart{padding:12px}.tn-nums{font-size:12px}}"+
      ".ems-engine-overview,.ems-engine-diagnostics{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,390px),1fr));gap:12px}.ems-engine-overview section,.ems-engine-diagnostics section{margin-bottom:0!important}.ems-engine-overview .panel-info-list,.ems-engine-diagnostics .panel-info-list{margin-bottom:0}#tariff-cost-form>button{margin:4px 8px 4px 0}.flow-values:not([hidden]){display:grid;grid-template-columns:repeat(auto-fit,minmax(min(126px,100%),1fr));gap:10px;margin:12px 0}.flow-values strong{display:block;font-size:1.13em;margin-top:3px}.flow-values i{display:inline-block;width:19px;border-width:2px 0 0;vertical-align:middle;margin-right:6px}.flow-scroll{overflow:auto}.flow-grid{display:grid;grid-template-columns:60px 1fr 54px;min-width:716px;margin:18px 0 35px;gap:6px}.flow-scale{display:flex;flex-direction:column;justify-content:space-between;font-size:12px;line-height:0;text-align:right}.flow-scale:last-child{text-align:left}.flow-plot{height:240px;position:relative}.flow-plot svg,.flow-hours{width:100%;height:100%;position:absolute;inset:0;overflow:visible}.flow-hours{display:flex}.flow-hours .flow-hour{flex:1;min-width:0;padding:0;border:0;border-radius:0;box-shadow:none;background:transparent;color:inherit;position:relative}.flow-hours .flow-hour:hover,.flow-hours .flow-hour[aria-pressed=true]{background:rgba(78,187,230,.16);box-shadow:inset 0 -3px #38c7ed}.flow-hour:focus-visible{outline:2px solid currentColor;outline-offset:-2px}.flow-hour span{position:absolute;top:calc(100% + 6px);left:50%;transform:translateX(-50%);font:12px sans-serif}.season-data{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px 18px;margin:12px 0 16px}.season-data>div{border-left:2px solid var(--primary-color);padding-left:10px;overflow-wrap:anywhere}.season-data strong{display:block;font-size:1.04em;margin-top:3px}#ems-seasons .ems-message-body>.history-value{display:block;width:100%;text-align:left}@media(max-width:850px){.season-data{grid-template-columns:repeat(2,minmax(0,1fr))}}.season-dates{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,205px),1fr));gap:12px;margin:12px 0}.season-dates fieldset{margin:0;padding:8px 10px 12px;border:1px solid var(--divider-color);border-radius:6px;min-width:0}.season-dates legend{font-size:13px;font-weight:650;padding-inline:4px}.season-date{display:grid;grid-template-columns:minmax(60px,.7fr) minmax(0,1.3fr);gap:8px}.season-date select{padding:7px}.season-date label{min-width:0}.ems-section-content{display:contents}.ems-message-row{display:flex;align-items:flex-start;gap:8px;margin-block:4px}.ems-message-label{flex:0 0 125px;padding:5px 2px;font-size:13px;font-weight:600}.ems-message-body{flex:1;min-width:0}.ems-message-body .notice{min-height:27px}:is(.notice,.ems-message)[data-severity=warning]{--ems-tone:#f49735;--ems-tint:#f4973530}:is(.notice,.ems-message):is([data-severity=error],[data-severity=blocking]){--ems-tone:#ef5350;--ems-tint:#ef535032}.ems-severity-label{font-size:.875em;margin-inline-end:.4em}@media(max-width:580px){.ems-message-row{display:block}.ems-message-label{display:block;padding:2px}.ems-message-body{display:block}}" +
      '.notice.pv-observation[data-severity=warning]{--ems-tone:#e6c75c;--ems-tint:#f6d95d35}'+
      '.pv-metrics{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px;margin:8px 0}.pv-metrics.pv-energy{grid-template-columns:repeat(2,minmax(0,1fr))}.pv-metrics div{--pv-accent:#d9e3ff;--pv-border:#8caaff;--pv-start:#3559aa;--pv-end:#263c74;min-width:0;padding:8px 10px 6px;border:1px solid var(--pv-border);border-radius:5px;background:linear-gradient(135deg,var(--pv-start),var(--pv-end));box-shadow:inset 0 2px var(--pv-border)}.pv-metrics:not(.pv-energy) div:first-child{--pv-accent:#bcffe9;--pv-border:#6de3c0;--pv-start:#176a59;--pv-end:#204b5a}.pv-metrics dt{font-size:12px;font-weight:650;color:var(--pv-accent);line-height:1.25}.pv-metrics dd{margin:2px 0 0;font-weight:750;font-size:clamp(15px,2.1vw,21px);font-variant-numeric:tabular-nums}.pv-metrics .history-value{display:inline}.pv-metrics small{font-size:.77em}.ems-controls .pv-metrics{margin-bottom:0}@media(max-width:540px){.solcast-panel .solcast-forecast-grid{grid-template-columns:1fr}}@media(max-width:420px){.pv-metrics div{padding:6px 5px 5px}.pv-metrics dt{font-size:11px}.grid.stats strong{font-size:clamp(19px,5.6vw,23px)!important}}'+
      '.charge-stop-list{display:grid;gap:12px}.charge-stop-list summary{cursor:pointer;padding:6px 0}.charge-stop-list table td:first-child{white-space:normal;overflow-wrap:anywhere}'+
      '.hardware-notices{display:grid;gap:6px;margin-block:6px}.ems-current-message .hardware-notice{display:flex;align-items:center;justify-content:space-between;gap:8px}.hardware-notice>span{min-width:0;flex:1}.hardware-notice [data-dismiss-hardware-notice]{min-width:32px;min-height:32px;padding:0;flex:none;font-size:20px;line-height:1}'+
      /* A restrained data palette. Labels remain neutral; reading, setting,
         and fault colors are independent of navigation and card backgrounds. */
      `:host{--ems-value-read:#b5ed9c;--ems-value-setting:${technical?"#ffe18a":"var(--gaszu-gold)"};--ems-value-fault:#ffb1b1;--ems-value-muted:#c0ccdf;--ems-action-color:${technical?"#ffffff":"var(--ems-value-setting)"};--ems-action-bg:${technical?"#1c4451":"#2b2e32"};--ems-action-hover:${technical?"#245b55":"#3c4147"};--ems-action-border:${technical?"#30d158":"#6b6d70"};--ems-action-disabled-bg:${technical?"#263b3c":"#25282c"};--ems-action-disabled-color:${technical?"#a8bcb3":"#a8aeb5"};--ems-action-disabled-border:${technical?"#506b62":"#575b61"}}
      main :is(.meter-tile strong,.grid.stats strong,.flow-values strong,.model-power strong,.meter-phases dd,.load-reading b,.season-summary strong,.season-base strong,.season-complete-tile strong,.panel-info-list b,.source-record strong,.command-attempt-setting strong,.pv-metrics dd,.tn-row strong){color:var(--ems-value-read)}
      main :is(.meter-target strong,.model-target-grid strong,.panel-info-list .info-forecast b,.panel-info-list .info-source b,.source-record code,.source-meta b,.source-id,.balance-module-name,.load-reading small,.slot-card .slot-col strong,.tn-kpi.target b){color:var(--ems-value-setting)}
      main :is(input:not([type=checkbox],[type=radio],[type=range],[type=hidden],[type=button],[type=submit]),select):not(:disabled){color:var(--ems-value-setting);caret-color:var(--ems-value-setting)}
      main :is(input[data-key=inverter_max_power_kw],input[data-key=inverter_phase_max_power_kw]):disabled{color:var(--ems-value-setting);-webkit-text-fill-color:var(--ems-value-setting)}
      main :is(.source-empty,.source-record .source-empty){color:var(--ems-value-muted)}
      main :is(.source-missing,.panel-info-list .info-warning b,.panel-info-list .is-missing b,.meter-info strong){color:var(--ems-value-setting)}
      main :is(.meter-alert strong,.source-record .source-alarm,.tn-kpi.high b,.tn-head.out .tn-nums>span:first-child strong){color:var(--ems-value-fault)}
      main :is(.notice,.ems-message,[role=alert]) :is(b,strong),main [data-severity] strong.ems-severity-label{color:inherit}
      /* Info is independent of setting colors. Keep nested history links
         and secondary details in the same tone without recoloring actions. */
      :is(.notice,.ems-message)[data-severity=info],.panel-info-list .info-message{
        --ems-tone:#69d5a5;--ems-tint:#69d5a51a;--metadata-tone:var(--ems-tone);--metadata-tint:var(--ems-tint);color:#a6f3c3}
      .legend[data-store-info]{color:#a6f3c3!important}
      main :is(.notice,.ems-message)[data-severity=info] :is(strong,b,span,small,.history-value),
      main .panel-info-list .info-message :is(span,b){color:inherit}
      main :is(.notice,.ems-message)[data-severity=success]{--ems-tone:#80d982;--ems-tint:#80d98226;color:var(--ems-value-read)}
      main :is(.notice,.ems-message)[data-severity=warning]{--ems-tone:#f5ae5d;--ems-tint:#f5ae5d24;color:#ffca91}
      main :is(.notice,.ems-message):is([data-severity=error],[data-severity=blocking]){--ems-tone:#f37c7c;--ems-tint:#f37c7c26;color:var(--ems-value-fault)}
      main .panel-info-list .info-success{--metadata-tone:#80d982;--metadata-tint:#80d98222}
      main .panel-info-list .info-success :is(span,b){color:var(--ems-value-read)}
      main .top-balance .panel-info-list .info-warning b{color:#ffca91}
      main :is(.history-value,.history-value:hover:not(:disabled)){color:inherit}
      main :is(button,.button-link):not([data-history-entity],.flow-hour,.ems-scroll-views,#ems-ha-menu,.ems-menu-toggle,.source-groups button,[data-dismiss-hardware-notice]):focus-visible{outline:2px solid var(--ems-value-setting);outline-offset:3px}
      main :is(button,.button-link):not([data-history-entity],.flow-hour,.ems-scroll-views,#ems-ha-menu,.ems-menu-toggle,.source-groups button,[data-dismiss-hardware-notice]):is(:disabled,[aria-disabled=true]){background:var(--ems-action-disabled-bg)!important;color:var(--ems-action-disabled-color)!important;border-color:var(--ems-action-disabled-border)!important}
      main .model-power strong.model-power-unavailable{font-size:clamp(16px,2.1vw,21px)!important;letter-spacing:0;color:var(--ems-value-setting)}
      .balance-cvl{margin:12px 0;overflow-wrap:anywhere}
      .balance-cvl :is(fieldset,label,input,select,legend){box-sizing:border-box;min-width:0;max-width:100%}
      .balance-cvl .balance-settings,.balance-cvl fieldset,.balance-cvl label{display:grid;gap:8px;grid-template-columns:minmax(0,1fr)}
      .balance-cvl fieldset{margin:0;border:1px solid var(--gaszu-edge)}.balance-cvl button{margin-top:10px}
      .tn-wrap{--tn-good:var(--ems-value-read);--tn-proj:var(--ems-value-setting)}
      .tn-key .measured-key{color:var(--tn-good)}.tn-key .measured-key::before{border-top:3px solid var(--tn-good)}
      .tn-key .predicted-key{color:var(--tn-proj)}.tn-key .predicted-key::before{border-top:3px dashed var(--tn-proj)}
      .tn-key .reserve-key{color:var(--ems-reserve-line,#e2a351)}
      .flow-values .flow-missing{font-size:13px;font-weight:500;line-height:1.35;color:var(--ems-value-setting)}
      .flow-plot>svg>line{stroke:currentColor}`+
      (technical?`/* Technical palette: retain the pre-Royal HA background and blue console cards. */
:host{--gaszu-panel:#192d50;--gaszu-node:#284e98;--gaszu-edge:#617fbc;--gaszu-ink:#f4f8ff;--gaszu-muted:#d1dff6;--gaszu-live:#b5ed9c;--gaszu-gold:#ffe18a;--gaszu-inverter:#165b50;--gaszu-inverter-border:#54ae99;--gaszu-wire:#63dfc7;--gaszu-idle-wire:#8194b2;--ems-section-text:#e0fff3;--ems-section-border:#69bda6;--ems-section-active-border:#a5ffe0;--ems-section-radius:6px;--ems-section-fill:linear-gradient(180deg,#206a5a,#12453e);--ems-section-active-fill:linear-gradient(180deg,#288672,#155f52)}
/* Technical-only auxiliary button chrome. History values and chart hit areas remain readings, not action buttons. */
.source-groups button,.ems-menu-toggle,[data-dismiss-hardware-notice]{background:var(--ems-action-bg);border-color:var(--ems-action-border);color:var(--ems-action-color)}
.source-groups button:hover:not(:disabled),.ems-menu-toggle:hover:not(:disabled),[data-dismiss-hardware-notice]:hover:not(:disabled){background:var(--ems-action-hover);border-color:var(--ems-action-border)}
.source-groups button[aria-pressed=true],.source-groups button[aria-pressed=true]:hover{background:linear-gradient(112deg,#116858,#13505b);border-color:#56c9b5;color:#fff}
.source-groups button:disabled,.ems-menu-toggle:disabled,[data-dismiss-hardware-notice]:disabled{background:var(--ems-action-disabled-bg);color:var(--ems-action-disabled-color);border-color:var(--ems-action-disabled-border)}
`:`/* GASZU shared emerald surface. Preserve semantic series colors and all
   existing controls. The HA host is not restyled; embedded cards stay transparent. */
:host{
  --gaszu-bg:#091210;--gaszu-panel:#0e241c;--gaszu-node:#194b38;--gaszu-edge:#337b5e;
  --gaszu-ink:#e0fff3;--gaszu-muted:#a6c4be;--gaszu-live:#b5ed9c;--gaszu-gold:#e7dfc7;--gaszu-inverter:#196347;--gaszu-inverter-border:#69bda6;--gaszu-wire:#93e5ad;--gaszu-idle-wire:#739d87;
  --console-line:var(--gaszu-edge);--console-panel:var(--gaszu-panel);--console-ink:var(--gaszu-ink);
  --console-muted:var(--gaszu-muted);--console-cyan:#69d5a5;--ems-surface:var(--gaszu-panel);--ems-info:var(--gaszu-gold);
  --primary-text-color:var(--gaszu-ink);--secondary-text-color:var(--gaszu-muted);
  --primary-color:#69d5a5;--primary-background-color:var(--gaszu-bg);--secondary-background-color:#132f25;
  --card-background-color:var(--gaszu-panel);--ha-card-background:var(--gaszu-panel);--divider-color:#356954;
  --input-fill-color:#122f25;--input-ink-color:var(--gaszu-ink);--input-idle-line-color:#43826a;
  --input-label-ink-color:var(--gaszu-muted);--ems-button-hover:#3c4147;
  --app-header-background-color:#091210;--app-header-text-color:var(--gaszu-ink);
  --ems-section-text:var(--gaszu-ink);--ems-section-border:#337b5e;
  --ems-section-active-border:#a5ffe0;--ems-section-fill:linear-gradient(180deg,#194b38,#112d23);
  --ems-section-active-fill:linear-gradient(180deg,#27855c,#175b40);
}
:host(:not([dashboard-embedded])){background:var(--gaszu-bg);color:var(--gaszu-ink);color-scheme:dark}
:host([dashboard-embedded]){background:transparent;color:var(--gaszu-ink)}
main{color:var(--gaszu-ink);color-scheme:dark}
.ems-controls{background:#112e24;border-color:var(--gaszu-edge);border-radius:11px}
.ems-header{background:transparent}
.ems-side-nav{background:#142f26;border-color:var(--gaszu-edge)}
.ems-side-nav a:hover,.ems-side-nav a:focus-visible{background:#18432e;color:var(--gaszu-ink)}
.ems-ha-bar{border-bottom:1px solid var(--gaszu-edge)}
section,article{--console-card-start:var(--gaszu-panel);--console-card-end:var(--gaszu-panel);--console-card-line:var(--gaszu-edge);border-radius:11px!important}
.meter-info{--console-card-start:#252d21;--console-card-end:#172b22;--console-card-line:#8d8350}
.meter-good,.meter-load,.meter-target{--console-card-start:var(--gaszu-node);--console-card-end:#153d2d;--console-card-line:#3b8565}
.meter-alert{--console-card-start:#402824;--console-card-end:#292422;--console-card-line:#b26d66}
.season-summary,.season-base>div,.season-share>div{background:#173e30;border-color:#337b5e}
.source-groups button,.source-record{background:#193a2e;border-color:#337b5e;color:var(--gaszu-ink)}
.source-record:hover,.source-record:focus-within,.source-groups button:hover:not(:disabled){background:#23513c}
.source-groups button[aria-pressed=true],.source-groups button[aria-pressed=true]:hover{background:#196347;border-color:#69bda6;color:var(--gaszu-ink)}
#source-identifiers{color:#b1e6cd}
.meter-phases div,.load-reading{background:#112c22!important}
th{background:#132f25}tr:hover td{background:#1d4434}
.pv-metrics div{--pv-accent:var(--gaszu-ink);--pv-border:#438b6c;--pv-start:#194b38;--pv-end:#153d2d}
.pv-metrics:not(.pv-energy) div:first-child{--pv-accent:var(--gaszu-ink);--pv-border:#69bda6;--pv-start:#206a5a;--pv-end:#12453e}
.panel-info-list li{--metadata-tone:#71aa91;--metadata-tint:#1d4b333f}
.panel-info-list .info-read,.panel-info-list .solcast-meta-read{--metadata-tone:#76ba95;--metadata-tint:#2967432c}
.panel-info-list .info-source,.panel-info-list .solcast-meta-source{--metadata-tone:#69bda6;--metadata-tint:#269e842b}
`)+`/* Shared branding and diagram layout, independent of color palette. */
:host{font-family:system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
.color-scheme-options{display:flex;flex-wrap:wrap;gap:12px 24px}.color-scheme-options label{display:flex;align-items:center;gap:8px;min-height:36px;color:var(--console-ink);font-size:15px;cursor:pointer}.color-scheme-options input[type=radio]{appearance:auto;width:18px;height:18px;margin:0;padding:0;accent-color:var(--ems-value-setting);flex:none}.color-scheme-options input:focus-visible{outline:2px solid var(--ems-value-setting);outline-offset:3px}
.g11-table{display:grid;gap:6px;margin-block:12px}.g11-row{display:grid;grid-template-columns: minmax(50px,.7fr) minmax(103px,1fr) minmax(60px,.8fr) minmax(145px,2.4fr) minmax(66px,.85fr) minmax(86px,1fr) minmax(68px,.85fr);gap:10px;align-items:end;padding:10px;border:1px solid var(--gaszu-edge);border-radius:6px;background:var(--gaszu-panel);min-width:0}.g11-row label,.g11-row>div{min-width:0}.g11-row .g11-current[hidden]{display:none!important}.g11-row .g11-gc{grid-column:7}.g11-row input,.g11-row select,.g11-row .g11-value{box-sizing:border-box;min-width:0;min-height:40px!important;height:40px!important;margin-top:3px;padding:7px!important;font-size:13px!important;line-height:1.35!important}.g11-mode-choice{display:block;position:relative}.g11-mode-choice>span{position:absolute;inset:3px 28px 0 10px;display:flex;align-items:center;color:var(--ems-value-setting);font-size:13px;pointer-events:none;overflow:hidden}.g11-row select{appearance:none;color:transparent!important;padding:0 28px 0 10px!important;line-height:normal!important;background-image:linear-gradient(45deg,transparent 50%,var(--ems-value-setting) 50%),linear-gradient(135deg,var(--ems-value-setting) 50%,transparent 50%);background-position:calc(100% - 13px) 50%,calc(100% - 8px) 50%;background-size:5px 5px;background-repeat:no-repeat}.g11-row .g11-value{display:flex;align-items:center;color:var(--ems-value-setting);border:1px solid var(--gaszu-edge);border-radius:5px;overflow-wrap:anywhere;background:var(--gaszu-node)}#ems-g11 :is(input,select,button){scroll-margin-block-start:calc(var(--ems-ha-offset,56px) + var(--ems-sticky-height,106px) + 24px)}.g11-row .g11-slot{align-self:center;overflow-wrap:anywhere}.g11-slot small,.g11-label{display:block;color:var(--gaszu-muted);font-size:12px}.g11-row>div{align-self:center}.g11-on{color:var(--ems-value-read)}.g11-off{color:var(--gaszu-muted)}.g11-timeline{display:flex;gap:2px;min-height:50px;border:1px solid var(--gaszu-edge);border-radius:6px;overflow:hidden;background:var(--gaszu-panel)}.g11-period{flex-basis:0;min-width:0;display:flex;flex-direction:column;justify-content:center;text-align:center;overflow:hidden;color:var(--gaszu-ink);padding:4px 0}.g11-period small{font-size:11px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.g11-period b{font-size:14px}.g11-charge{background:#205a40}.g11-use{background:#2b4146}.g11-empty{background:var(--gaszu-node)}.g11-legend{display:flex;gap:10px 24px;flex-wrap:wrap;font-size:12px;margin:6px 0 16px}.g11-legend span:before{content:"";display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px;background:#205a40}.g11-legend span+span:before{background:#2b4146}@media(max-width:850px){.g11-row{grid-template-columns:minmax(0,1fr) minmax(0,1fr)}.g11-slot,.g11-mode{grid-column:1/-1}.g11-row .g11-gc{grid-column:auto}.g11-period small{display:none}}
.ems-brand{display:flex;align-items:center;gap:8px;min-width:0;font-size:19px;font-weight:720;letter-spacing:-.3px}
.ems-brand img{display:block;width:38px;height:38px;flex:none}
.mode-controls{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,40%) minmax(0,1fr);align-items:center;gap:8px}
.mode-controls #mode{justify-self:end}
.ems-controls .ems-tariff-mode{justify-self:center;min-width:0;white-space:normal;padding:7px 12px;border-radius:6px;display:flex;flex-direction:column;align-items:center;text-align:center;gap:2px;line-height:1.3;overflow-wrap:anywhere;max-width:100%}
.ems-header-tariff{font-size:13px;font-weight:720;color:var(--ems-value-setting)}
.ems-header-mode{font-size:13px;font-weight:650;color:var(--gaszu-ink)}
.ems-header-mode .history-value{white-space:normal;color:inherit;text-align:center}
.panel-info-list b>span[role=status]{display:inline-block;max-width:100%;overflow-wrap:anywhere}
.ems-content :is(button,input,select,.button-link,summary){scroll-margin-block-start:calc(var(--ems-ha-offset,56px) + var(--ems-sticky-height,106px) + 24px)}
.gaszu-topology{font-size:13px;color:var(--gaszu-muted);text-align:end;max-width:48%}
.gaszu-flow-grid{position:relative;display:grid;grid-template-columns:26% 10% 28% 10% 26%;grid-template-rows:repeat(2,minmax(150px,1fr));min-width:0;isolation:isolate}
.gaszu-flow-grid[data-gaszu-topology=ct]{grid-template-rows:repeat(3,minmax(126px,1fr))}
.gaszu-node{z-index:1;position:relative;align-self:stretch;min-width:0;padding:13px 15px;margin-block:8px;border:1px solid var(--gaszu-edge);border-radius:11px;background:var(--gaszu-node);display:flex;flex-direction:column;justify-content:center;gap:6px;overflow-wrap:anywhere;line-height:1.35}
.gaszu-node h3{display:flex;align-items:center;gap:7px;margin:0!important;font-size:15px!important;line-height:1.3}
.gaszu-node .panel-line-icon{color:var(--gaszu-gold);width:23px;height:23px;flex:none}
.gaszu-node .gaszu-value{font-size:clamp(23px,3vw,34px);font-weight:750;color:var(--gaszu-live);line-height:1.18;font-variant-numeric:tabular-nums}
.gaszu-node[data-flow-tone=historical] .gaszu-value{color:var(--gaszu-gold)}
.gaszu-node[data-flow-tone=missing] .gaszu-value,.gaszu-missing{font-size:clamp(14px,2vw,20px);color:var(--gaszu-gold);font-weight:650}
.gaszu-node-detail{font-size:13px;color:var(--gaszu-ink)}
.gaszu-node small{display:block;font-size:12px;line-height:1.35;color:var(--gaszu-muted)}
.gaszu-node .history-value{white-space:normal;overflow-wrap:anywhere;color:inherit}
.gaszu-node .gaszu-value small{display:inline;font-size:.57em;color:inherit}
.gaszu-node-detail small,.gaszu-node small small,.gaszu-desktop-port b small{display:inline;color:inherit;font-size:.9em}
.gaszu-node-detail .history-value,.gaszu-node small .history-value{display:inline}
.gaszu-node-pv{grid-column:1;grid-row:1}.gaszu-node-utility{grid-column:1;grid-row:2}
.gaszu-node-inverter{grid-column:3;grid-row:1/3;align-self:center;min-height:110px;background:var(--gaszu-inverter);border:2px solid var(--gaszu-inverter-border)}
.gaszu-node-inverter h3{font-size:18px!important}.gaszu-model,.gaszu-node-inverter small{font-size:12px;color:var(--gaszu-ink)}
.gaszu-node-load{grid-column:5;grid-row:1}.gaszu-node-battery{grid-column:5;grid-row:2}
.gaszu-flow-grid[data-gaszu-topology=ct] .gaszu-node-inverter{grid-row:2;align-self:stretch}
.gaszu-flow-grid[data-gaszu-topology=ct] .gaszu-node-battery{grid-row:3}
.gaszu-node-outside{grid-column:1;grid-row:3}
.gaszu-node-port{display:none}
.gaszu-desktop-port{font-variant-numeric:tabular-nums;color:var(--gaszu-ink);font-size:13px}
.gaszu-wires{position:absolute;inset:0;width:100%;height:100%;z-index:0;pointer-events:none;overflow:visible}
.gaszu-wires path[data-gaszu-edge]{fill:none;stroke:var(--gaszu-wire);stroke-width:2.5;stroke-linejoin:round;vector-effect:non-scaling-stroke}
.gaszu-wires marker path{fill:var(--gaszu-wire);stroke:none}
.gaszu-wires .gaszu-flow-head{stroke:var(--gaszu-wire);stroke-width:2.5;fill:none;vector-effect:non-scaling-stroke}
.gaszu-wires path[data-direction=idle]{stroke:var(--gaszu-idle-wire)}
.gaszu-wires path:is([data-direction=unknown],[data-direction=historical]){stroke:var(--gaszu-idle-wire);stroke-dasharray:6 5}
.gaszu-wires-mobile{display:none}
.gaszu-flow-legend{display:flex;justify-content:space-between;flex-wrap:wrap;gap:5px 16px;font-size:12px;color:var(--gaszu-muted);margin:7px 0 0}
.gaszu-summary-details{grid-template-columns:repeat(3,minmax(0,1fr));margin-top:14px}
.gaszu-summary-details .panel-info-list{font-size:13px}
@media(max-width:850px){
  .gaszu-summary-details{grid-template-columns:repeat(2,minmax(0,1fr))}
  .gaszu-node{padding:10px 11px}
  .gaszu-flow-grid{grid-template-columns:46% 8% 46%;grid-template-rows:repeat(3,minmax(142px,1fr))}
  .gaszu-flow-grid[data-gaszu-topology=ct]{grid-template-rows:repeat(4,minmax(138px,1fr))}
  .gaszu-node-pv{grid-column:1;grid-row:1}.gaszu-node-utility{grid-column:3;grid-row:1}
  .gaszu-node-inverter{grid-column:1/4;grid-row:2;justify-self:center;width:70%;align-self:center}
  .gaszu-node-load{grid-column:1;grid-row:3}.gaszu-node-battery{grid-column:3;grid-row:3}
  .gaszu-flow-grid[data-gaszu-topology=ct] .gaszu-node-utility{grid-column:1;grid-row:1}
  .gaszu-flow-grid[data-gaszu-topology=ct] .gaszu-node-outside{grid-column:3;grid-row:1}
  .gaszu-flow-grid[data-gaszu-topology=ct] .gaszu-node-pv{grid-column:1;grid-row:2}
  .gaszu-flow-grid[data-gaszu-topology=ct] .gaszu-node-port{display:flex;grid-column:3;grid-row:2}
  .gaszu-flow-grid[data-gaszu-topology=ct] .gaszu-node-inverter{grid-row:3;align-self:center}
  .gaszu-flow-grid[data-gaszu-topology=ct] .gaszu-node-load,.gaszu-flow-grid[data-gaszu-topology=ct] .gaszu-node-battery{grid-row:4}
  .gaszu-desktop-port{display:none}
  .gaszu-wires-desktop{display:none}.gaszu-wires-mobile{display:block}
}
@media(max-width:560px){
  .gaszu-summary-details{grid-template-columns:minmax(0,1fr)}
  .gaszu-node{font-size:12px;padding:8px;gap:4px}
  .gaszu-node h3{font-size:13px!important;gap:5px}
  .gaszu-node .panel-line-icon{width:18px;height:18px}
  .gaszu-node .gaszu-value{font-size:clamp(20px,5.4vw,25px)}
  .gaszu-node[data-flow-tone=missing] .gaszu-value{font-size:15px}
  .gaszu-node small,.gaszu-node-detail{font-size:11px}
  .mode-controls{grid-template-columns:minmax(0,1fr) auto}
  .ems-brand{font-size:16px;grid-column:1;grid-row:1}.ems-brand img{width:32px;height:32px}
  .mode-controls .ems-tariff-mode{grid-column:1/-1;grid-row:2;justify-self:center;padding:6px 8px}
  .mode-controls #mode{grid-column:2;grid-row:1}
  .ems-header-tariff,.ems-header-mode{font-size:12px}
}
`+
      '</style>'+this.homeAssistantBarHtml()+'<main'+(this.dashboardEmbedded?'':' data-ems-section="'+this.activePanelSection+'"')+'><div class="ems-controls"><header class="ems-header" aria-label="Sterowanie EMS"><div class="mode-controls">'+this.modeControlsHtml()+'</div>' +(this.dashboardEmbedded?'<button class="secondary ems-menu-toggle" id="ems-menu-toggle" aria-controls="ems-section-menu" aria-expanded="'+Boolean(this.sectionMenuOpen)+'">Sekcje</button>':'')+'</header><div class="ems-current-message">'+this.hardwareNoticesHtml()+this.runtimeMessagesHtml()+this.seasonStatusHtml()+'</div></div>'+
      '<div class="ems-layout">'+(this.dashboardEmbedded?'<nav id="ems-section-menu" aria-label="Sekcje Deye EMS" class="ems-side-nav'+(this.sectionMenuOpen?' menu-open':'')+'">'+
      this.navigationHtml(this.panelSections())+'</nav>':'')+'<div class="ems-content">'+
      (this.actionErrorVisible()?'<div role="alert" class="notice error" data-action-error="true" data-severity="error">'+this.noticeSeverityLabel("error")+'<p><b>Ostatnia nieudana akcja</b></p><p>'+esc(this.actionError.message)+'</p><button id="action-error-dismiss" class="secondary">Zamknij komunikat</button></div>':'')+
      view('ems-overview',this.energyFlowHtml({floor,voltageHtml,chargePaused})+this.engineOverviewHtml({request,batteryChargeAmps,chargeCurrentHtml,floor,chargePaused}))+
      view('ems-meters',this.topologyHtml()+
      '<section><h2>Ładowanie akumulatora z sieci</h2>'+(!deyeLimitValid?'<p class="notice warning" data-severity="warning">'+this.noticeSeverityLabel("warning")+'EMS czeka na komplet pomiarów, żeby wyznaczyć automatyczny limit i dostępny prąd.</p>':'')+'<div class="grid stats">'+deyeLimitCard+card(batteryLimit.label,num(fresh&&d.inputs?.bms_valid===true?d.inputs.bms_cap_a:null,2),"A",batteryLimit.note,"info","battery_bms_cap")+card("Bieżący dostępny prąd",num(deyeLimitValid&&d.inputs?.telemetry_valid===true?c.cap_a:null,2),"A","Po uwzględnieniu ograniczeń baterii, falownika i przyłącza.",deyeLimitValid&&d.inputs?.telemetry_valid===true&&c.cap_a>0?"good":"info","charge_cap")+card("Aktualny prąd ładowania baterii",num(batteryChargeAmps,2),"A","Dane pobrane z falownika Deye.",batteryChargeAmps>0?"good":"info",null,chargeCurrentHtml)+'</div><p class="legend">Ładowanie z PV i z sieci korzysta ze wspólnego limitu baterii.</p>'+this.observationChargeReadingsHtml()+'</section>')+
      view('ems-balance',this.topBalanceHtml({balancing,restoring,balanceTarget,balanceVoltage,balanceEndCurrent,balanceModules,completed:d.top_balance_completed===true,endedAt:d.top_balance_ended_at,active,fresh,inputs:d.inputs,control:c,voltageHtml,chargeCurrentHtml}))+
      view('ems-forecast','<section><h2 id="ems-forecast" tabindex="-1">Prognoza modelu</h2>'+
        '<p class="legend" data-pv-probability><b>P10</b> – ostrożna prognoza: 90% szans, że produkcja PV będzie co najmniej taka. <b>P50</b> – typowa prognoza: 50% szans na co najmniej tę produkcję. To szacunki dostawcy prognozy, nie gwarancja.</p>'+
        this.pvObservationHtml()+(this.g11Configured()?'<p class="notice" data-severity="info">Prognoza według harmonogramu G11. Nie zmienia godzin ani progów użytkownika.</p>':this.modelTargetNoticesHtml())+this.pvMetricsHtml()+this.modelTargetsHtml(false)+
      this.modelChartHtml(chart.points,floor,chart.limited)+
      '</section>'+this.forecastPlanHtml()+
      '<section class="solcast-panel" aria-label="Solcast"><h2>Solcast</h2>'+this.solcastForecastHtml()+this.solcastUsageHtml()+'</section>')+
      view('ems-tariff',this.tariffCalendarHtml())+(this.g11Available()?view('ems-g11',this.g11ScheduleHtml()):"")+
      // Only the embedded card uses a shared disclosure. Standalone tabs own their content.
      (this.dashboardEmbedded?settingsDisclosure:'<div class="ems-section-content">')+
      // Standalone tabs isolate the calendar; the embedded card keeps it with settings.
      (this.dashboardEmbedded?"":view("ems-seasons",this.seasonSettingsHtml()))+
      view('ems-settings',this.startupControlHtml()+this.postSaveHtml()+(this.actionError&&!this.actionErrorVisible()?'<details><summary>Ostatnia nieudana akcja · historia</summary><p>'+esc(this.actionError.message)+'</p><button id="action-error-dismiss" class="secondary">Usuń wpis</button></details>':'')+'<section id="ems-settings" tabindex="-1" aria-label="O panelu"><div><h2>Konfiguracja EMS</h2></div></section>'+this.colorSchemeHtml()+(this.dashboardEmbedded?this.seasonSettingsHtml():""))+
      // Keep tariff selection with the configuration wizards; the tariff plan remains an independent read-only view.
      view('ems-settings','<section>'+this.sectionHeaderHtml("Taryfa energii",this.tariffActionHtml())+this.tariffSelectionHtml()+this.tariffEditorHtml()+'</section>')+
      view('ems-settings',this.hardwareHtml()+this.updatesHtml()+
      this.meteringSettingsHtml()+
      this.sourcesHtml(sourceStageChanged)+
      '<section class="reserve"><h2>Magazyn energii</h2><div class="fields" style="grid-template-columns:repeat(auto-fit,minmax(220px,1fr))">'+basicField("min_soc_percent","Zapisz rezerwę w EMS i Deye")+basicField("capacity_kwh","Zapisz pojemność")+'</div>'+this.infoListHtml("Rezerwa baterii",[
        ["read","Battery Low SOC z Deye",boundValid&&inverterThreshold!==null?this.entityHistoryValue(p.sources?.battery_low_soc,num(inverterThreshold,2)+"%","Battery Low SOC z Deye"):"—"],
        [reserveWritable?"forecast":"warning","Minimum obliczone z bieżącego progu Deye",boundValid?this.historyValue("minimum_soc_bound",num(lowerBound)+"%","Minimum obliczone z bieżącego progu Deye"):"Brak poprawnego odczytu Battery Low SOC"],
        ["source","Skuteczna rezerwa",this.historyValue("min_soc_percent",num(floor)+"%","Skuteczna rezerwa")]
      ])+'</section>'+
      '<section>'+this.sectionHeaderHtml("Fotowoltaika i Solcast",this.solcastActionHtml())+this.solcastHtml()+this.solcastSettingsHtml()+'<div class="fields">'+basicField("pv_peak_kwp","Zapisz moc PV")+'</div></section>'+
      '<section><h2>Przyłącze sieciowe</h2><div class="fields">'+basicField("grid_import_limit_kw","Zapisz limit łączny")+basicField("grid_phase_limit_kw","Zapisz limit fazowy")+'</div><p class="legend">Maksymalny dozwolony pobór całej instalacji z sieci, niezależny od mocy falownika. Obowiązuje w trybach Zero Export To Load i Zero Export To CT. W trybie Zero Export To CT obejmuje również odbiory między przyłączem a portem GRID. Regulator respektuje wpisany limit łączny i fazowy bez dodatkowych marginesów. Moc falownika, limit ładowarki i BMS pozostają osobnymi ograniczeniami.</p></section>'+
      this.loadsHtml()+
      '<section>'+this.sectionHeaderHtml("Limity ładowania i parametry falownika",'<button id="recalculate" class="secondary" '+(this.busy?'disabled':'')+'>Przelicz plan</button>')+'<div class="fields">'+Object.entries(labels).filter(([key])=>!["min_soc_percent","capacity_kwh","pv_peak_kwp","grid_import_limit_kw","grid_phase_limit_kw"].includes(key)&&(key!=="pv_forecast_reference_kwp"||o.pv_forecast_mode==="specific_profile")).map(([key,label])=>{
        // Use the saved profile so an unconfirmed wizard choice cannot lock these fields.
        const model=o.hardware_profile?.model_id;
        const locked=Boolean(model&&model!=="custom"&&
          ["inverter_max_power_kw","inverter_phase_max_power_kw"].includes(key));
        const r=ranges[key];
        const catalogPhase=key==="inverter_phase_max_power_kw"?o.hardware_profile?.phase_max_power_kw:null;
        const value=locked?(catalogPhase??o.effective_hardware_limits?.[key]??o[key]??""):
          (Object.hasOwn(this.drafts,key)?this.drafts[key]:o[key]??"");
        // A placeholder is never persisted as an override when panel power changes.
        const reference=key==="pv_forecast_reference_kwp";
        const defaultHint=reference?' placeholder="'+esc(this.drafts.pv_peak_kwp??o.pv_peak_kwp??"")+'"':'';
        return '<label>'+esc(label)+(reference?' <small>(domyślnie moc paneli PV)</small>':'')+'<input'+defaultHint+' data-key="'+key+'" type="number" min="'+r[0]+'" max="'+r[1]+'" step="'+r[2]+'" value="'+esc(value)+'"'+(locked?' disabled':'')+'><button data-save="'+key+'" class="secondary" '+(locked||this.busy?'disabled':'')+'>Zapisz</button>'+this.settingHistory(key,label)+'</label>';
      }).join("")+ '</div></section>')+
      view('ems-diagnostics',this.engineDiagnosticsHtml({readSetting,selectedSource,balancing,restoring})+this.telemetryDiagnosticsHtml()+this.summerControlHtml()+this.chargeStopsHtml()+this.commandDiagnosticsHtml()+this.physicalTariffHtml())+
      view('ems-meters','<section aria-label="Regulacja ładowania"><h2>Regulacja ładowania</h2>'+this.infoListHtml("Nastawy ładowania",[
        ["forecast","Żądany limit ładowania",this.historyValue("charge_request",num(request,2)+" A","Żądany limit ładowania")],
        ["read","Odczyt nastawy",num(readSetting,2)+" A"],
        ["source","Dostępny prąd",this.historyValue("charge_cap",num(fresh?c.cap_a:null,2)+" A","Dostępny prąd")],
        ["forecast","Moc portu GRID falownika",this.historyValue("measurement_grid_port_power",num(this.kw("grid_port_power"))+" kW","Moc portu GRID falownika")],
        ["forecast","Moc baterii",this.historyValue("measurement_battery_power",num(this.kw("battery_power"))+" kW","Moc baterii")],
        ["read","Tryb bilansowania",esc(phaseModel)]
      ])+'</section>')+
      view('ems-forecast',(this.g11Configured()?"":this.summerStrategyHtml())+this.flowChartHtml(rows))+(this.dashboardEmbedded?'</details>':'</div>')+'<footer>Własny silnik Deye EMS · Wersja '+PANEL_VERSION+'.</footer></div></div></main>';
    const details=this.dashboardEmbedded
      ? this.shadowRoot.getElementById("settings-toggle")?.parentElement??this.shadowRoot.querySelector("details")
      : null;
    this.settingsElement=details;
    if(details){
      details.open=this.settingsExpanded;
      // Native toggle is queued. Preserve a summary click before its default
      // action so a synchronous theme/status render cannot lose that intent.
      this.shadowRoot.getElementById("settings-toggle")?.addEventListener("click",event=>{
        if(!event.defaultPrevented&&this.settingsElement===details)this.settingsExpanded=!details.open;
      });
      details.addEventListener("toggle",()=>{
        // A queued toggle from a replaced node must not close the new section.
        if(this.settingsElement===details)this.settingsExpanded=details.open;
      });
    }
    this.bindPanelScroll();
    this.updatePanelClip();
    this.bindNavigation(details,tabScroll);
    this.bindSeasonSettings(archiveScroll);
    this.openDashboardSection(details);
    this.bindModelChart(chart.points);
    this.bindLoads();
    this.bindSolcast();
    this.bindSources();
    this.bindHardware();
    this.bindTariff();
    this.shadowRoot.getElementById("action-error-dismiss")?.addEventListener("click",()=>this.dismissActionError());
    this.bindLiveControls();
    this.bindG11();
    if(focusOtherSources)this.shadowRoot.getElementById("sources-other-toggle")?.focus({preventScroll:true});
    if(focusedSourceGroup)this.shadowRoot.getElementById("source-choice-"+focusedSourceGroup)?.focus({preventScroll:true});
    for(const value of ["technical","royal"]){
      this.shadowRoot.getElementById("color-scheme-"+value)?.addEventListener("change",()=>{this.colorSchemeDraft=value;});
    }
    this.shadowRoot.getElementById("color-scheme-save")?.addEventListener("click",async()=>{
      const value=this.colorSchemeDraft??this.colorScheme();
      if(!["technical","royal"].includes(value)||value===this.colorScheme()){this.colorSchemeDraft=null;return;}
      if(await this.command({command:"color_scheme",value},null,"Nie udało się zapisać kolorystyki EMS.")){this.colorSchemeDraft=null;this.render();}
    });
    this.bindUpdates();
    this.bindTelemetryDiagnostics();
    // Bubble through both shadow roots to Home Assistant's native entity dialog.
    this.bindFlowChart();
    this.bindTariffCosts();this.bindSavings();
    this.shadowRoot.getElementById("recalculate")?.addEventListener("click",()=>this.command({command:"recalculate"}));
    const balanceInput=this.shadowRoot.getElementById("top-balance-target");
    this.bindCvl();
    balanceInput?.addEventListener("input",()=>{this.drafts.topBalance=balanceInput.value;});
    const voltageInput=this.shadowRoot.getElementById("top-balance-voltage");
    const moduleInput=this.shadowRoot.getElementById("top-balance-modules");
    moduleInput?.addEventListener("input",()=>{
      this.drafts.topBalanceModule={...this.drafts.topBalanceModule,value:moduleInput.value};
    });
    const saveModule=this.shadowRoot.getElementById("top-balance-module-save");
    saveModule?.addEventListener("click",()=>{
      const entity=moduleInput?.value.trim()??"", original=this.drafts.topBalanceModule?.original;
      if(!/^sensor\.[a-z0-9_]+$/.test(entity)||balanceModules.some(saved=>saved!==original&&saved===entity)){
        this.error="Wpisz unikalny identyfikator encji prądu w formacie sensor.nazwa.";this.render();return;
      }
      void this.command({command:"top_balance_module",module_entity:entity,...(original?{original_module_entity:original}:{})},
        "topBalanceModule","Nie udało się zapisać encji modułu. Sprawdź aktualną listę.");
    });
    moduleInput?.addEventListener("keydown",event=>{
      if(event.key==="Enter"){event.preventDefault();saveModule?.click();}
    });
    for(const button of this.shadowRoot.querySelectorAll("button[data-module-edit]"))button.addEventListener("click",()=>{
      const entity=button.dataset.moduleEdit;
      this.drafts.topBalanceModule={original:entity,value:entity};this.render();
      this.shadowRoot.getElementById("top-balance-modules")?.focus();
    });
    for(const button of this.shadowRoot.querySelectorAll("button[data-module-delete]"))button.addEventListener("click",()=>{
      const entity=button.dataset.moduleDelete;
      void this.command({command:"top_balance_module",original_module_entity:entity},
        this.drafts.topBalanceModule?.original===entity?"topBalanceModule":null,"Nie udało się usunąć encji modułu. Sprawdź aktualną listę.");
    });
    this.shadowRoot.getElementById("top-balance-module-cancel")?.addEventListener("click",()=>{
      delete this.drafts.topBalanceModule;this.render();
    });
    const endCurrentInput=this.shadowRoot.getElementById("top-balance-end-current");
    voltageInput?.addEventListener("input",()=>{this.drafts.topBalanceVoltage=voltageInput.value;});
    endCurrentInput?.addEventListener("input",()=>{this.drafts.topBalanceEndCurrent=endCurrentInput.value;});
    this.shadowRoot.getElementById("top-balance")?.addEventListener("click",()=>{
      if(balancing||d.top_balance_request){void this.command({command:"top_balance",enabled:false});return;}
      const value=Number(balanceInput?.value);
      if(Number.isInteger(value)&&value>=1&&value<=100){
        const max_voltage_v=Number(voltageInput?.value),end_current_a=Number(endCurrentInput?.value);
        if(Number.isFinite(max_voltage_v)&&max_voltage_v>0&&Number.isFinite(end_current_a)&&end_current_a>0){
          void this.command({command:"top_balance",enabled:true,value,max_voltage_v,end_current_a});
          return;
        }
        this.error="Wpisz dodatnie napięcie maksymalne i prąd końcowy.";
        this.render();
      }else{
        this.error="Wpisz całkowity docelowy SoC od 1 do 100%.";
        this.render();
      }
    });
    this.shadowRoot.getElementById("topology")?.addEventListener("change",event=>{this.drafts.topology=event.target.value;});
    this.shadowRoot.getElementById("topology-save")?.addEventListener("click",()=>{
      if(!this.topologyEditReady())return;
      const value=this.shadowRoot.getElementById("topology")?.value;
      if(["load_only","load_with_external_ct"].includes(value))
        this.command({command:"option",key:"topology",value},"topology");
    });
    this.shadowRoot.querySelectorAll("input[data-key]").forEach(input=>input.addEventListener("input",()=>{this.drafts[input.dataset.key]=input.value;
      if(input.dataset.key==="pv_peak_kwp"){
        const reference=this.shadowRoot.querySelector('[data-key="pv_forecast_reference_kwp"]');
        if(reference)reference.placeholder=input.value;
      }
    }));
    this.shadowRoot.querySelectorAll("[data-save]").forEach(b=>b.addEventListener("click",()=>{
      const key=b.dataset.save,input=this.shadowRoot.querySelector('input[data-key="'+key+'"]');
      if(!input.reportValidity())return;
      // The suggested capacity is a default only. Clearing the override restores it.
      const value=key==="pv_forecast_reference_kwp"&&input.value===""?null:Number(input.value);
      this.command({command:"option",key,value},key);
    }));
  }
}
if(!customElements.get(PANEL_TAG))customElements.define(PANEL_TAG,DeyeEMSPanel);


class DeyeEMSDashboardCard extends DeyeEMSPanel {
  get dashboardEmbedded(){return true;}
  setConfig(config){
    if(config?.type!=="custom:deye-ems-dashboard-card")throw new Error("Nieprawidłowy typ karty Deye EMS.");
    const sections={overview:"ems-overview",meters:"ems-meters",forecast:"ems-forecast",settings:"ems-settings"};
    const section=config.section??"overview";
    if(!Object.hasOwn(sections,section))throw new Error("Nieprawidłowa sekcja karty Deye EMS.");
    if(this.dashboardSection!==sections[section]){
      this.dashboardSection=sections[section];
      this.pendingDashboardSection=section==="overview"?null:this.dashboardSection;
    }
    this.setAttribute("dashboard-embedded","");
    if(this.isConnected&&this.payload)this.render();
  }
  getCardSize(){return 10;}
}

if(!customElements.get("deye-ems-dashboard-card"))
  customElements.define("deye-ems-dashboard-card",DeyeEMSDashboardCard);
