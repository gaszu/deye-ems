# Deye EMS

![GASZU](custom_components/deye_ems/brand/icon-128.png)

> Wszystkie zrzuty galerii pochodzą z bieżącego wydania 5.2.5 wyłącznie w kolorystyce Techniczny; dane syntetyczne. / All gallery screenshots show the current 5.2.5 release in the Technical palette with synthetic data.

Galeria na bieżącej gałęzi zachowuje trzy ostatnie wydania; starsze obrazy są dostępne w tagach, paczkach [wydań](https://github.com/gaszu/deye-ems/releases) i [archiwum galerii sprzed porządkowania](https://github.com/gaszu/deye-ems/tree/be47d18ea02f7d4afdff23b31df198261be81de0/preview/screenshots). / The current branch keeps three release galleries; older screenshots remain available in the tagged releases and the linked historical snapshot.

[Polski](#polski) · [English](#english) · [Wydania / Releases](https://github.com/gaszu/deye-ems/releases) · [Licencja / License](#licencja--license)

**Aktualne wydanie / Current release:** [Deye EMS 5.2.5](https://github.com/gaszu/deye-ems/releases/tag/v5.2.5)

Dla falownika 1F EMS używa łącznej mocy GRID i LOAD, także przy podłączeniu do L2 lub L3. Bilansowanie faz dotyczy tylko falownika 3F. Osobne pomiary CT L1–L3 dotyczą przyłącza 3F. Panel i kreator pomijają nieużywane pola fazowe i zachowują ich zapisane przypisania.

A single-phase inverter uses total GRID and LOAD readings even on L2 or L3. Phase balancing applies only to three-phase inverters. Individual CT readings follow the utility connection and remain available on a three-phase supply. The panel and wizard hide unused phase fields and preserve their saved mappings.

**GASZU EMS:** wspólne godło i żywy diagram przepływu energii w Podsumowaniu. Diagram rozróżnia fizyczny port GRID od zewnętrznego licznika CT; pokazuje kierunki wyłącznie na podstawie świeżych i zgodnych pomiarów. / Shared GASZU mark and live energy flow diagram. The physical GRID port and external CT meter remain distinct; arrows reflect only valid measurements.

![Techniczny — przepływ energii / Technical live energy flow (Zero Export To Load)](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/podsumowanie-pv.png)

[Telefon / Phone](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/podsumowanie-telefon.png) · [Zero Export To CT — komputer / Desktop](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/podsumowanie-ct.png) · [CT — telefon / Phone](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/podsumowanie-ct-telefon.png).

**Kolorystyka / Color scheme:** Konfiguracja → Kolorystyka EMS: Techniczny (poprzednie tło, niebieskie karty i zielone przyciski) lub Royal (aktualna paleta). Techniczny ma zielone przyciski z białymi napisami, Royal grafitowe. Logo GASZU i interfejs bez zmian; wybór nie przerywa pracy silnika. / Choose Technical (previous background, blue cards and green buttons) or Royal (current palette) in Configuration; Technical uses green, white-lettered actions; Royal retains charcoal actions. The same branding and controls are retained.

![Techniczny — podsumowanie / Technical overview](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/kolorystyka-techniczny.png)

[Techniczny — telefon / Technical phone](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/kolorystyka-techniczny-telefon.png) · [Wybór kolorystyki / Color selection](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/kolorystyka-ustawienia.png).

**Planista 48 h:** dla zweryfikowanej taryfy operatora EMS wykorzystuje do 48 kolejnych wiarygodnych godzin, bez dodatkowych zapytań Solcast. Cele obejmują pełne chronione okna taryfowe; niepełna końcówka prognozy jest osobno oznaczona. Wykres SoC zestawia P10 i P50 z rezerwą i terminami celów. / For verified operator tariffs, the planner uses up to 48 consecutive reliable forecast hours without additional Solcast requests. Targets cover complete protected tariff windows; a partial forecast tail is marked separately. The SoC chart shows P10 and P50, reserve and target deadlines.

[Podglądy obecnego wydania / Current release previews](https://github.com/gaszu/deye-ems/releases/tag/v5.2.5) · [Podgląd planisty / Planner preview](preview/index.html?styl=techniczny&planista=48h#ems-forecast).

![Planista 48 h — cele i projekcje P10/P50 / 48-hour planner](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/planista-desktop.png)

[Planista na telefonie / Planner on a phone](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/planista-telefon.png) · [Wąski telefon / Narrow phone](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/planista-waski-telefon.png).

**Konfiguracja / Configuration:** [Taryfa energii / Tariff](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/taryfa.png) · [Wersja i aktualizacje / Updates](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/konfiguracja-wersja.png) · [Pomiar i sterowanie / Metering](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/konfiguracja-pomiar.png) · [Solcast](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/konfiguracja-solcast.png) · [Odbiorniki / Loads](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/konfiguracja-odbiorniki.png) · [Limity na telefonie / Limits on phone](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/konfiguracja-limity-telefon.png).

Wbudowane kalendarze TAURON obejmują 2027 r. w G11, G12, G12w, G13 oraz zapisanych wcześniej G12as i G13s. EMS automatycznie pobiera zweryfikowane odnowienia na kolejne lata, jeśli reguły są niezmienione. Nie zmienia cen, ustawień ani polityki sterowania. [Szczegóły](TARIFFS.md#automatyczne-odnowienie-kalendarza-tauron). / The bundled TAURON calendars cover 2027; Deye EMS automatically downloads verified annual renewals when the operating rules are unchanged. Existing settings, prices and control policy are preserved.

Letnia strategia: osobny cel SoC przed kolejną produkcją PV, minimalizacja poboru przez całą dobę i maksymalizacja eksportu nadwyżek. W pełnym okresie letnim EMS reguluje ogólny prąd ładowania, zachowując pierwotny limit i priorytet rezerwy; prognoza i potwierdzona nastawa są odrębne. [Założenia algorytmu](SPECIFICATION.md#algorytm-letni--ustalona-zasada-503).

![Letnia prognoza i regulacja PV](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/letni-plan.png)

W **Prognozie modelu** wybierz godzinę na wykresie przepływów, aby odczytać moc PV, domu i poboru z sieci w kW oraz SoC w procentach. Wartości nad wykresem otwierają historię własnych encji.

In **Model forecast**, select an hour on the flow chart to read PV, household demand and grid imports in kW alongside battery SoC in percent. Each displayed value opens its own entity history.

![Prognozowane przepływy w okresie 24 godzin / Hourly energy flow forecast](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/przeplywy.png)

W **Sezonach** widać bieżący okres, następny okres z datą po korekcie i udział reguł zimowych. **Zmień daty** otwiera edycję terminów bazowych. Domyślnie to 15 lutego, 1 kwietnia, 1 października i 15 listopada. Historia produkcji i prognoza PV mogą przesunąć termin o maksymalnie 21 dni w każdą stronę. Pojemność magazynu nie wpływa na daty. Retencję dobowych uzysków (21–42 dni) i par prognoza–uzysk (3–21 dni) ustawisz w Sezonach.

Analiza PV pokazuje domyślnie 14 ostatnich dni (lub całe archiwum), przebieg średniej z 7 pełnych kolejnych dni i porównanie dostępnych par uzysk–P50. Najważniejsze wyniki oraz kompletność są nad wykresem; brak pomiaru nie jest zerem. Aktualna tabela jest zapisana w Recorderze HA, a jej najnowszy rekord zawiera całe skonfigurowane okno niezależnie od typowego purge starszej historii (15–31 dni). Wynik korekty i analiza PV są stale widoczne. Wykres dobowy zestawia uzysk z P50 i P10 z poprzedniego dnia na jednej skali kWh, a pod retencją widać kompletność pomiarów, prognoz i par. Przy mniej niż dwóch kolejnych pełnych dniach prognozy analiza korzysta z historii produkcji i może proponować przesunięcie najwyżej o 7 dni.

Zapas zimowy zmienia się płynnie przez 14 dni wokół rzeczywistej granicy, krócej przy bliskich datach. Nadal obowiązują wspólne ograniczenia, minimalny SoC i godziny taryfy. W pełnym okresie letnim działa osobny regulator podziału energii PV między magazyn i eksport. W okresach przejściowych zachowano wcześniejsze sterowanie; szczegółowe strategie wiosenna i jesienna pozostają w przygotowaniu.

**Seasons** shows the current period, the next period with its adjusted start date and the winter rule weight. **Change dates** edits the base dates. The defaults are 15 February, 1 April, 1 October and 15 November. Local PV production and forecasts can move a boundary by up to 21 days either way, independently of battery capacity. In Seasons, configure 21–42 days of actual yield and 3–21 days of forecast/actual pairs.

The chart defaults to the last 14 days with an option for the full archive and a rolling mean of seven consecutive complete measured days. Key interpretation and forecast coverage appear above the chart. The latest daily Recorder archive contains the full configured window independently of a normal 15–31-day purge of old history. The adjustment result and PV analysis are always visible. The daily chart compares actual yield with day-ahead P50 and P10 on one kWh scale. Retention indicators show the completeness of measurements, forecasts and matched days. With fewer than two consecutive complete forecast days, only production history is used to propose a shift of up to seven days.

The winter reserve changes gradually over 14 days around an effective boundary, with shorter transitions for closely spaced dates. Minimum SoC, safeguards and tariff hours stay in force. The full summer period uses a separate PV allocation controller for battery charging and export. The existing control remains in force during the transition periods; dedicated spring and autumn strategies remain under development.

![Zima i następny okres od 15 lutego / Winter and the next period starting on 15 February](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/sezony.png)

[Przykład korekty terminu z 1 kwietnia na 18 marca / Example of a PV adjustment from 1 April to 18 March](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/sezony-pv.png)

[Sezony na telefonie / Seasons on a phone](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/sezony-telefon.png).

![Diagnostyka po rozruchu i osiągnięty cel planu / Diagnostics after startup and plan target reached](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/po-starcie.png)

Zakładki Deye EMS są wyśrodkowane w panelu niezależnie od szerokości ekranu. Mają intensywniejsze zielono-turkusowe gradienty, a wybraną zakładkę wyróżnia jasna ramka. Na wąskim ekranie strzałki przewijają zakładki w obie strony. / The Deye EMS tabs stay centered in the panel at every screen width. They use richer green and teal gradients, with a bright outline around the active tab. On narrow screens, arrows scroll the tabs in both directions.

Panel boczny zapamiętuje ostatnią sekcję po F5 w bieżącej sesji przeglądarki, niezależnie dla każdego adresu HA. / The sidebar panel restores the last selected section on refresh in the current browser-tab session, independently for each Home Assistant origin.

Samodzielny EMS domyślnie korzysta z ciemnej palety GASZU Royal; w motywie Techniczny przywrócono poprzednie tło Home Assistanta. / The standalone EMS defaults to Royal; Technical uses the previous Home Assistant background. Embedded cards do not change the surrounding dashboard background.

Komunikat ładowania odróżnia pomiar mocy baterii od odczytu nastawy i podaje czas możliwego ponowienia polecenia. / The charging status distinguishes measured battery power from a setting readback and shows the earliest retry time.

Ostrzeżenie o godzinie startu slotu TOU znika po zgodnym odczycie z HA, także po przerwie w komunikacji. Każdy slot jest sprawdzany oddzielnie. / Each TOU start-time warning clears independently when Home Assistant reports the expected time, including after a connection loss.

EMS sprawdza wszystkie sześć godzin TOU przed korektą i po niej. Brak odczytu, czas raportu z przyszłości lub nieprawidłowa kolejność godzin blokują doładowanie. Gdy stan encji „Komunikat silnika” przekroczyłby 255 znaków, EMS pokazuje skrót i zapisuje pełne teksty w atrybucie `komunikaty`. / EMS checks all six TOU start times before and after each correction. Missing readings, future report timestamps or out-of-order times block grid charging. If the engine message would exceed 255 characters, the state shows a summary and the `komunikaty` attribute keeps the full messages.

![Nieprawidłowy odczyt godzin TOU / Invalid TOU clock readings](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/tou-invalid.png)

![Slot TOU 3 przed powrotem prawidłowej godziny / TOU slot 3 before recovery](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/start-tou.png)

[![Zainstaluj Deye EMS / Install Deye EMS](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=gaszu&repository=deye-ems&category=integration)

Standardowa paczka EMS zawiera arkusz wyglądu. Przy zmianach samego CSS panel pobiera nowy arkusz po odświeżeniu przeglądarki. / The standard EMS package includes its stylesheet. For CSS-only changes, the panel reads the new stylesheet on browser refresh.

## Polski

**Deye EMS jest przeznaczony dla „starych” prosumentów rozliczanych w systemie opustów (net-metering).**

**Deye EMS to lokalny system zarządzania energią dla Home Assistant, przeznaczony do instalacji z hybrydowym falownikiem Deye i magazynem energii.** Wyznacza cele naładowania baterii (SoC) na podstawie prognozy produkcji PV, przewidywanego zużycia domu, taryfy i zadanej rezerwy. Następnie dopasowuje ładowanie z sieci do bieżących warunków. Silnik działa w Home Assistant. Solcast jest opcjonalnym źródłem prognozy PV. Profil **YamBMS** pozwala wykorzystać zbiorcze pomiary i ograniczenia magazynu dostępne w Home Assistant. [Konfiguracja współpracy z YamBMS](#bateria-bms-i-yambms)

### Jak działa

1. **Planowanie.** EMS łączy prognozę PV, profil zużycia z historii Home Assistant i kalendarz taryfy. Panel pokazuje prognozę SoC, cele ładowania i plan na dziś oraz jutro.
2. **Sterowanie.** W slotach dopuszczających ładowanie EMS zarządza ustawieniem Grid Charge i reguluje prąd. Bierze pod uwagę aktualne pomiary, dostępną moc, limity falownika i przyłącza oraz ograniczenia BMS. W dozwolonym oknie nocnym oraz zimą w G13 od 13:00 do 16:00 EMS dochodzi do celu możliwie szybko przy bezpiecznym prądzie. Po osiągnięciu celu histereza zapobiega częstemu wznawianiu ładowania.
3. **Zabezpieczenia.** Ustawienia rezerwy, stan baterii, aktualność pomiarów i zgodność odczytów z konfiguracją ograniczają działanie regulatora. Tryb obserwacji pokazuje plan i diagnostykę bez przejmowania sterowania falownikiem.
4. **TOP BALANCE.** Operator może zadać własny cel SoC do 100%, w zakresie akceptowanym przez falownik, wpisać maksymalne napięcie baterii (domyślnie 56 V) i wskazać encje prądu wszystkich modułów i ustawić próg końcowy (domyślnie 2 A na moduł). Przy limicie napięcia EMS wstrzymuje doładowanie z sieci. Po potwierdzonym spadku prądu każdego modułu poniżej zadanej wartości, również przed osiągnięciem celu SoC, przywraca nastawy slotu i wraca do zwykłego planu. Balansowaniem ogniw zajmuje się BMS.

### Panel w Home Assistant

W natywnym menu **Konfiguruj** integracji Home Assistant ustawienia są u góry, a **Parametry i bezpieczny SoC** na końcu listy.

Deye EMS z menu bocznego otwiera osobny panel w głównej części Home Assistanta. Pozycja Deye EMS jest zaznaczona w menu bocznym. Pozioma nawigacja u góry przełącza treść środkowego panelu na wybraną sekcję. Każda zakładka zaczyna się na tej samej wysokości i zachowuje wspólny odstęp od paska sterowania. Pasek sterowania pozostaje widoczny przy przewijaniu. Na środku pokazuje zapisaną taryfę i bieżący tryb EMS, a po prawej przycisk włączania lub zatrzymywania sterowania. Po zapisaniu modelu katalogowego oba pola mocy falownika w sekcji „Limity ładowania i parametry falownika” są nieaktywne. W konfiguracji własnej można je edytować.

Podsumowanie pokazuje rzeczywisty przepływ PV, GRID, LOAD i baterii, a w układzie CT także odrębne przyłącze i odbiory poza LOAD. SoC, napięcie i świeży prąd są przy magazynie, rezerwa i cele przy taryfie. Linie bez strzałek oznaczają stan bez potwierdzonego przepływu; rzeczywiste zero nie jest brakiem danych. Zielony oznacza potwierdzony odczyt, jasny kremowo-złoty prognozę lub nastawę, czerwony blokadę lub błąd. Po zapisie nastawy liczbowej w integracji HA aktywny EMS przechodzi w obserwację i wznawia sterowanie po potwierdzeniu bezpiecznej pauzy, świeżych pomiarów i aktualnego planu. [Instrukcja konfiguracji](INSTALL.md)

Zakładka **Konfiguracja** od razu pokazuje ustawienia i szczegóły w środkowej części panelu.

W **Konfiguracja → Pomiar i sterowanie** można przełączyć Deye między **Zero Export To Load** i **Zero Export To CT**. Zapis działa w obserwacji. EMS zapisuje układ pomiarowy po zgodnym odczycie encji trybu falownika w Home Assistant.

W **Źródłach danych** wybierz grupę, np. **Bateria**. Zobaczysz nazwy i odczyty. [Pokaż encje](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/zrodla-encje.png) rozwija identyfikatory. Wynik i identyfikator otwierają historię pomiaru. Wybierz **Zmień przypisania**, aby edytować każdą encję niezależnie od profilu, albo **Edytuj encje** w wybranej grupie. **Wybierz profil** jedynie proponuje wartości. Zapis sprawdza identyfikatory oraz domeny i wskazuje błędne pola. [Jak przypisać cztery encje YamBMS](#bateria-bms-i-yambms) · [Komunikaty przy pomiarach](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/zrodla-komunikaty.png) odróżniają chwilowy brak odczytu od brakującej encji z dostępnym odpowiednikiem jednofazowym. [Widok na telefonie](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/zrodla-telefon.png).

Przy [bezpośrednim połączeniu z Solcast](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/zrodla-pv.png) panel pokazuje Solcast jako źródło prognozy. Przy korzystaniu z HA wybierz własne encje prognozy. Lista odbiorników zawiera tylko zapisane pozycje. EMS nie dodaje już automatycznie pompy ciepła.

![Zapisany model i limity mocy](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/falownik.png)

W trybie **Obserwacja** wybierz **Edytuj encje** w grupie **Bateria**, **Falownik**, **Sieć i dom**, **Fotowoltaika** lub **Godziny TOU**. [Wybierz encję](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/edycja-encji.png), kliknij **Sprawdź zmiany** i [porównaj stare i nowe identyfikatory](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/potwierdzenie-encji.png). Dopiero **Potwierdź i zapisz** zapisuje zmiany. Przycisk **Edytuj odbiorniki** prowadzi do sekcji **Dodatkowe źródła zużycia**.

![Źródła danych w grupie Bateria, odczyty i przycisk Edytuj encje](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/zrodla.png)

[Pełna edycja przypisań](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/zrodla-pelna-edycja.png) · [Komunikat o nieistniejącej encji](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/zrodla-blad-encji.png).

W sekcji **Limity ładowania i parametry falownika** zimowy cel i maksymalny cel z sieci można ustawić od **45 do 100%** (domyślnie 75% i 95%). Letni cel przed produkcją PV można ustawić od **5 do 100%** (domyślnie 40%); nadrzędna jest rezerwa użytkownika. Przy zimowym celu 100% i limicie z sieci 85% EMS zaplanuje najwyżej 85%. Aktualizacja zachowuje Twoje ustawienia.

Ustawienie rezerwy 30% w EMS oznacza 30% dla **Battery Low SOC** w Deye. Po aktualizacji aktywny silnik może wyrównać wcześniejszy, niższy próg do zapisanej rezerwy. Planista i mechanizm odkładania ładowania korzystają z tej rezerwy bez dodatkowego bufora. Aktualizacja usuwa stare ustawienie bufora prognozy i jego encję EMS. Histereza ponownego startu nadal wynosi 5 p.p. EMS przyjmuje nową rezerwę po zgodnym odczycie encji w Home Assistant.

![Bilans w trybie Zero Export To CT](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/bilans-zero-export-to-ct.png)

*Zrzuty panelu w stylu Technicznym, z danymi syntetycznymi. Odrębne kolory serii wykresów i odpowiadające im legendy odróżniają pomiar i prognozy.*

We wszystkich taryfach niekompletna konfiguracja blokuje ręczny i automatyczny start; komunikat wskazuje brakujące niezbędne parametry lub źródła. Do czasu uzupełnienia ustawień nie programujemy falownika. Zamiar aktywnego sterowania jest zachowywany po restarcie, również po przerwaniu edycji; wznowienie przechodzi istniejące zabezpieczenia. Ręczny STOP pozostaje nadrzędny, a stara obserwacja bez zapisanego zamiaru wymaga jednorazowego ręcznego włączenia. Przeładowanie konfiguracji zachowuje program TOU i bieżący limit prądu. Po ponownym uruchomieniu EMS wylicza potrzebną nastawę. Przy ręcznej i automatycznej próbie włączenia sterowania górne pole wskazuje niespełniony warunek konfiguracji. Ręczne włączenie może zaakceptować naprawialne rozbieżności rejestrów i oczekiwać na świeże pomiary. Na czas korekty TOU doładowanie z sieci pozostaje zabezpieczone; dodatnia nastawa wymaga zgodnych odczytów i aktualnych zabezpieczeń. Górne pole jest wspólne dla wszystkich sekcji i mieści wszystkie aktywne komunikaty. Kalendarz okresów jest widoczny na górze panelu i edytowalny w zakładce Sezony. Udział reguł zimowych ma własną historię w HA. Pasek najpierw pokazuje blokady i błędy, dalej ustawienia wymagające reakcji, a na końcu bieżącą pracę, w tym etap TOP BALANCE. Komunikaty w każdej sekcji używają tych samych etykiet i kolorów. Jasny kremowo-złoty oznacza informację, pomarańczowy ostrzeżenie, a czerwony błąd lub blokadę. Górne pole komunikatów pokazuje też przyczyny wstrzymanego przeładowania konfiguracji lub automatycznego startu. Dla prognozy całej instalacji wystarczy moc paneli PV. Pole mocy referencyjnej jest dostępne w trybie skalowania profilu i domyślnie przyjmuje moc paneli.

Gdy odczyt falownika wskazuje wyłączone **Solar Sell**, górny komunikat informuje o wyłączonym eksporcie nadwyżek PV. EMS może sterować baterią. Komunikat pozostaje widoczny do potwierdzenia włączenia Solar Sell przez odczyt EMS. Kliknięcie otwiera historię komunikatów.

![Informacja o wyłączonym Solar Sell](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/solar-sell.png)

![Odmowa sterowania z powodu wyłączonego Time of Use](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/time-of-use.png)

![Blokada przeładowania konfiguracji EMS](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/konfiguracja.png)

![Bieżący etap TOP BALANCE i ostrzeżenie o limicie przyłącza](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/komunikaty.png)

Podsumowanie w osobnym panelu i karcie Lovelace pokazuje bieżącą taryfę i strefę, cele SoC oraz zmierzony, żądany i dostępny prąd. Problemy z planem pojawiają się w górnej belce komunikatów. Szczegóły planu i odczytu nastawy są w Diagnostyce, a szczegółowe limity falownika i BMS w Układzie instalacji. Limit BMS jest również widoczny w Podsumowaniu. Pomiary poszczególnych faz są w kafelkach układu instalacji; tabela regulacji ładowania nie powtarza ich ani stałych reguł algorytmu.

![Podsumowanie EMS z bieżącą produkcją PV oraz P10 i P50](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/podsumowanie-pv.png)

[Podsumowanie na telefonie](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/podsumowanie-telefon.png).

[Podsumowanie w osadzonej karcie Lovelace](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/summary-lovelace.png)

![Plan na noc w Prognozie modelu o 02:15 na danych przykładowych](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/plan.png)

Silnik odróżnia zamknięte okno taryfy od wstrzymania doładowania przez warunki sterowania.

![Informacja o wstrzymaniu doładowania w otwartym oknie](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/okno-taryfy.png)

Przy zatrzymaniu EMS przekazuje odczytaną nastawę maksymalnego prądu Deye bez odliczeń, w zakresie encji. W aktywnym sterowaniu EMS synchronizuje godziny TOU i Grid Charge z zapisaną taryfą. W obserwacji panel pokazuje odczytane rozbieżności.

![Plan TOU z oznaczeniem godzin zimowych](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/tou.png)

W Zero Export To CT odbiory między GRID a CT są zasilane bezpośrednio z sieci; falownik może wspomagać je przez dwukierunkowy GRID swoją pozostałą mocą. Limit konwersji dotyczy łącznie LOAD i mocy oddawanej w kierunku CT, nie całego importu. W Zero Export To Load wszystkie odbiory są za LOAD. Karta Dom · LOAD pokazuje moc każdej podłączonej fazy; w CT karta Dom · łącznie pokazuje fazy całego domu, nie wyłącznie LOAD. Brak odczytu jest oznaczony tekstem, nie zerem. Reguła obowiązuje dla jednej i trzech faz.

![Port GRID i wyjście LOAD w Zero Export To Load](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/grid-load.png)

![Port GRID i zewnętrzny CT w Zero Export To CT](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/grid-ct.png)

![Podsumowanie podczas TOP BALANCE](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/podsumowanie.png)

Górny pasek pokazuje aktualną pracę silnika, błędy i powody ograniczenia lub wstrzymania ładowania. Reaguje na zmianę encji komunikatu EMS, awaryjnie pobiera stan co 3 sekundy i wyświetla czas odczytu. Aktualizuje się także podczas edycji taryfy, bez F5. Jednorazowe komunikaty wygasają po 10 sekundach przy kolejnym odczycie, a rzeczywiste problemy pozostają widoczne do potwierdzonego ustąpienia. Rozwiązany problem pomiarów przechodzi do rozwijanej historii w Diagnostyce. Kliknięcie otwiera historię encji „Komunikat silnika”.

![Górny pasek z komunikatem o braku zapasu mocy na przyłączu](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/komunikat.png)

Zasób modułu karty zapisany w Lovelace jest odświeżany po zmianie wersji EMS. Pole komunikatów silnika jest zawsze widoczne. W motywach Techniczny i Royal komunikaty Info mają zielony akcent, nagłówek i treść. Ostrzeżenia pozostają żółto-bursztynowe, a błędy i blokady czerwone. Kliknij je, aby otworzyć natywne okno encji Home Assistanta i zobaczyć historię zapisaną przez Recorder. Decyzje i błędy są opisane po polsku w jednolitych polach Info, Ostrzeżenie, Błąd lub Blokada, również w historii i diagnostyce. Osiągnięcie celu SoC jest informacją, a nie aktywnym alarmem. Pomiary, liczniki, prognozy i wartości w tabelach otwierają natywną historię encji bez podkreśleń. Encje pomocnicze tabel i wykresów są domyślnie ukryte i nie zajmują listy encji głównego urządzenia Deye EMS. Historia z panelu nadal jest dostępna. Pasek pokazuje bieżący komunikat, a gdy silnik nie zgłasza zdarzenia, wyświetla „Brak komunikatów” na jasnoniebieskim tle.

Pole komunikatów pozostaje widoczne podczas przechodzenia między sekcjami. Solcast i diagnostyka pomiarów używają krótkich, kolorowych podsumowań. Każda z pięciu ostatnich prób zapisu do falownika ma kartę z prądem, powodem i wynikiem.

W **Diagnostyce → Zatrzymania doładowania** widać ostatnie zdarzenie z datą, przyczyną, wiekiem i statusem pomiarów; bieżące ostrzeżenia są niezależne od historii. Wybierz **Historia zatrzymań**, aby otworzyć historię HA. Wpis zawiera powód decyzji EMS, aktywny slot TOU, SoC, czasy raportów, żądaną nastawę i odczyty nastawy w HA przed decyzją i po niej, jeśli są dostępne. Gdy stan zegarów Deye jest niepotwierdzony, wpis oznacza slot jako wybrany według EMS. Pięć ostatnich zdarzeń zachowuje się po restarcie.

W aktywnym sterowaniu EMS przywraca ustawienia Deye wynikające z konfiguracji, w tym tryb Zero Export To Load lub Zero Export To CT, priorytet zasilania domu i harmonogram TOU. U góry panelu pokazuje wartość odczytaną, oczekiwaną i wynik potwierdzenia w HA. Ostrzeżenie o godzinie startu slotu TOU znika po zgodnym odczycie z HA, także po przerwie w komunikacji. Każdy slot jest sprawdzany oddzielnie. Przyciskiem **×** można ukryć bieżące ostrzeżenie.

Podczas TOP BALANCE zmiana trybu lub godzin TOU wstrzymuje doładowanie do potwierdzenia 0 A i wyłączenia doładowania w slotach. EMS poprawia nastawę i wznawia tę samą sesję. Stany Grid Charge pozostałych slotów nadal wynikają z taryfy.

![TOP BALANCE czeka na potwierdzenie korekty trybu Deye](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/uzgadnianie-top-balance.png)

Gdy ładowanie w dozwolonym oknie już trwa i PV nie pokrywa potrzeby planu, EMS wykorzystuje bezpieczny zapas mocy do osiągnięcia celu SoC. Wykorzystuje sumaryczne pomiary przyłącza i portu GRID falownika trójfazowego oraz limity Deye i BMS.

![Wykorzystanie dostępnego prądu w trwającym doładowaniu](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/dostepna-moc-ladowania.png)

![Komunikat o przywróceniu trybu Zero Export To CT w aktywnym EMS](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/uzgadnianie-ustawien.png)

W **Diagnostyka → Zatrzymania doładowania** wpis „Ostatnie zatrzymanie · historia” opisuje zdarzenie z podanego czasu. Gdy EMS nie potwierdzi zgodności trybów, zapisuje nazwę ustawienia, encję, odczyt i wymaganą wartość. Sekcja „Tryby falownika teraz” pokazuje osobno aktualny wynik kontroli Time of Use, priorytetu energii i trybu pracy. Brak świeżych danych nie oznacza potwierdzenia zgodności. Starsze wpisy mogą nie zawierać szczegółów.

![Wyłączone TOU przy zatrzymaniu i prawidłowe ustawienia obecnie](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/tryby-falownika.png)

![Wpis diagnostyczny po osiągnięciu maksymalnego SoC](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/zatrzymanie-doladowania.png)

![Po wznowieniu ładowania poprzednie zatrzymanie pozostaje w historii (widok 5.2.5)](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/zatrzymanie-odzyskane.png)

Po potwierdzeniu wszystkich pomiarów, SoC i BMS panel ukrywa zakończone ostrzeżenie rozruchowe. Problemy wykryte w trakcie pracy pozostają widoczne w diagnostyce. EMS odróżnia osiągnięcie celu planu od dojścia do maksymalnego SoC ładowania z sieci. Poprawny odczyt PV starszy niż 90 sekund pojawia się z datą i godziną jako ostatni pomiar. Nie zastępuje świeżego odczytu w obliczeniach.

Diagnostyka wskazuje starsze odczyty, których silnik użył po sprawdzeniu pomiarów z tego samego falownika. Nieobciążona faza LOAD może pozostać na 0 W, gdy świeże pomiary potwierdzają bilans. W trybie Zero Export To Load bilans może też potwierdzić starszy odczyt dowolnej fazy portu GRID. Gdy starsze są dwa odczyty, regulator może potwierdzić ich sumę, a diagnostyka nadal oznacza poszczególne fazy jako nieaktualne.

W trójfazowym Zero Export To Load regulator liczy budżet z sumarycznej mocy LOAD i kontroluje bieżący import przez sumaryczne internal CT. Także budżet przetwarzania wynika z łącznej mocy falownika. Rozkład obciążenia i stan przełącznika Asymmetric Phase Feeding nie zmieniają tych obliczeń. W trójfazowym Zero Export To CT internal CT mierzy dwukierunkowy przepływ GRID, a external CT rzeczywisty import całego przyłącza. EMS nie utożsamia mocy konwersji z limitem importu przez GRID. Sumaryczny odczyt Deye Load Power zawiera odbiory między licznikami. EMS używa różnicy CT − GRID do pokazania tej części poboru i oszacowania mocy wyjścia LOAD. EMS stosuje dokładne limity przyłącza i GRID, bez dodatkowego zapasu. Jeśli w układzie trójfazowym Zero Export To CT osobne, świeże i wewnętrznie zgodne raporty CT i GRID pochodzą z rozłącznych chwil, ujemna różnica pojedynczej fazy przy poprawnym bilansie sum jest ostrzeżeniem, nie powodem zerowania ładowania. Ujemny bilans sumaryczny lub zgodne czasowo ujemne różnice faz, brak pomiaru, nadmierny odstęp czasu i przekroczenie limitów nadal wymagają ochrony.

![Diagnostyka starszych odczytów GRID](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/diagnostyka-grid.png)

![Ostrzeżenie o różnoczasowych raportach CT i GRID bez blokady ładowania](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/diagnostyka-ct-rozne-czasy.png)

Stabilne napięcie i SoC baterii w profilu Deye mogą pozostać ważne, gdy aktualne i spójne raporty mocy GRID i baterii nadal napływają z tego samego urządzenia ESPHome. Diagnostyka pokazuje rzeczywisty wiek zachowanych odczytów.

![Diagnostyka starszych odczytów baterii przy świeżych raportach mocy](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/diagnostyka-baterii.png)

Status ładowania, w tym komunikat o osiągnięciu celu, pojawia się nad pomiarami układu Zero Export To Load.

Wykres SoC kończy się na ostatnim okresie taryfowym objętym wyliczonym celem. Oś pokazuje czas końca przedziału.

Panel zachowuje jeden układ. W Konfiguracja → Kolorystyka EMS wybierz Techniczny (poprzednie tło, niebieskie karty i zielone przyciski) lub Royal (szmaragdowa paleta domyślna). Zapis nie przerywa sterowania; godło GASZU jest identyczne w obu.

Wybór fazy L1/L2/L3 pojawia się na ekranie potwierdzenia tylko dla falownika jednofazowego podłączonego do przyłącza trójfazowego.

Panel pokazuje katalogową moc falownika na fazę. Regulator stosuje ją również do modeli zapisanych wcześniej, bez dodatkowego marginesu od budżetu sumarycznego w obu układach trójfazowych. Przy falowniku jednofazowym moc używana przez EMS jest dodatkowo ograniczona limitem łącznym.

![Przykład ustawienia obu celów na 100%](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/limit-soc.png)

![Budżet sumaryczny w trybie Zero Export To Load](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/regulacja-ladowania.png)

![Budżet sumaryczny w trybie Zero Export To CT](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/regulacja-ct.png)

**Limit napięcia BMS (CVL)** jest domyślnie wyłączony. W trybie obserwacji otwórz TOP BALANCE → Limit napięcia BMS → Ustawienia. Możesz wskazać tylko czujnik limitu widzianego przez falownik w V. Kiedy napięcie baterii zbliża się do tego limitu, prąd może być mały mimo dużego prądu zadanego.

Opcjonalnie wskaż żądane napięcie jednego JK na ogniwo albo Bulk Voltage wspólnego YamBMS dla pakietu. Sprawdź przypisanie każdego modułu i dopuszczalne napięcie pracy w dokumentacji producenta. Bez pewnych danych wybierz sam odczyt. EMS może podnieść limit do celu sesji po sprawdzeniu zabezpieczeń. Po zakończeniu lub przerwaniu przywraca poprzednią wartość. Podczas awarii łączności podwyższona nastawa może pozostać w BMS. Sprawdź potwierdzenie powrotu w panelu. [Warunki i odzyskiwanie](SPECIFICATION.md#top-balance).

W sekcji TOP BALANCE przycisk uruchamiania jest w nagłówku, encje prądu mają czytelne paski z edycją i usuwaniem, a cel, napięcie i prąd końcowy są w osobnej grupie nastaw. W aktywnym EMS polecenie startu TOP BALANCE z poprawnymi nastawami jest przyjmowane od razu. Jeśli brakuje pomiarów lub potwierdzeń, panel pokazuje, na co czeka EMS. Po ich uzyskaniu EMS ponownie sprawdza cel i bieżący slot, a następnie sam rozpoczyna sesję. Przycisk „Anuluj oczekiwanie” lub zatrzymanie sterowania wycofuje polecenie. Oczekiwanie przetrwa odświeżenie panelu, ale nie restart HA ani przeładowanie integracji. Jeżeli w bieżącym dozwolonym slocie trwa ładowanie według EMS, sesja przejmuje bezpieczną dodatnią nastawę bez przerwy na 0 A. W razie ograniczenia prądu najpierw obniża nastawę do dostępnego limitu. Sprawdza prąd końcowy dopiero po odczycie ustawień TOP BALANCE i potwierdzeniu ładowania przez nowe raporty prądu i baterii. Rozruch bez potwierdzonego ładowania nadal wymaga przygotowania przy 0 A. Potwierdzenie przetrwa restart w tym samym slocie. Te zasady obowiązują w Zero Export To Load i Zero Export To CT.

Po wyłączeniu TOP BALANCE (ręcznie lub po potwierdzonym zakończeniu) aktywny EMS nie zeruje trwającego doładowania, jeżeli bieżący slot nadal je dopuszcza, SoC jest niższy od aktualnego celu zwykłego planu i pomiary potwierdzają bezpieczną dodatnią nastawę. Przywraca bieżący cel planu zamiast celu zapamiętanego przed sesją. Jeśli trzeba, najpierw obniża prąd do bezpiecznego limitu. Brak zapasu, osiągnięty cel, nieprawidłowe pomiary, zmiana slotu i zatrzymanie całego sterowania zachowują procedurę zerowania.

Pomiary napięcia i prądu w panelu, diagnostyce i historii mają do dwóch miejsc po przecinku. Listę encji prądu modułów można zapisywać, edytować i usuwać z niej pozycje. Zmiany obowiązują od następnej sesji.

![TOP BALANCE podczas potwierdzania ładowania](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/top-balance-start.png)

Przy braku zapasu na GRID lub przyłączu, blokadzie BMS, nieaktualnym napięciu lub innym zatrzymaniu ochronnym TOP BALANCE czeka na możliwość wznowienia. Spadek prądu w przerwie nie kończy sesji. Po wznowieniu potrzebne są nowe odczyty potwierdzające rzeczywiste ładowanie co najmniej na poziomie progu; przy osiągniętym dokładnie celu SoC można odtworzyć co najwyżej poprzedni bezpieczny limit prądu. Na starcie poprawny odczyt prądu modułu o dowolnej wartości może pochodzić sprzed ponad 30 sekund niezależnie od nastawy Deye. Zakończenie wymaga świeżych pomiarów. Panel pokazuje datę i godzinę decyzji o zakończeniu ostatniej sesji. Standardowa ważność odczytu napięcia baterii w całym EMS wynosi 240 s.

![TOP BALANCE z czasem zakończenia sesji](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/top-balance.png)

[TOP BALANCE na telefonie](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/top-balance-telefon.png).

### Zintegrowany Solcast

W **Fotowoltaika i Solcast** zobaczysz, czy pobieranie jest włączone i kiedy EMS pobrał prognozę. Zapisane połączenie można edytować. Przy korzystaniu z encji HA panel podaje źródło prognozy.

![Skonfigurowany Solcast i godzina pobrania prognozy](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/solcast.png)

Deye EMS ma własnego klienta Solcast API, dostępnego z panelu Home Assistant. Można skonfigurować jedną lub kilka instalacji PV, ustalić odstęp pobierania i dopasować budżet zapytań do konta. Panel pokazuje prognozy P50 i P10 na dziś, pozostałą część dnia i jutro oraz wskazuje, czy dane pochodzą z API, lokalnego cache czy encji Home Assistant. EMS sprawdza aktualność i pokrycie prognozy przed użyciem jej do planowania. Można też korzystać z prognozy udostępnianej przez istniejące encje Home Assistant. [Konfiguracja Solcast](INSTALL.md#solcast--konfiguracja-w-panelu)

#### Co oznaczają P10 i P50

Poza oknem ładowania **Bieżąca praca** pokazuje, kiedy magazyn zasila dom. Pora i cel kolejnego ładowania z sieci pojawiają się tylko przy potwierdzeniu w aktualnym planie. Ostrzeżenie P10 porównuje prognozowany SoC z celem o podanej godzinie.

- **P10** to dolny, 10. percentyl prognozy PV, czyli scenariusz ze słabszą produkcją. Silnik używa go do wyliczenia zapasu energii potrzebnego przed okresem bez planowego ładowania z sieci. Sprawdza na nim także, czy bateria dojdzie do celu na czas i czy latem grozi niedobór uzasadniający awaryjne doładowanie.
- **P50** to mediana prognozy PV, czyli scenariusz środkowy. Silnik używa go do rysowania prognozy SoC w panelu i do oceny, jaką część oczekiwanego zużycia pokryje PV przy wyznaczaniu zimowego celu pogodowego.

Dokładna nastawa prądu uwzględnia bieżące pomiary i limity. Percentyle są danymi wejściowymi scenariuszy planowania. Nie określają prawdopodobieństwa osiągnięcia celu SoC dla całej doby. [Parametry Solcast](https://docs.solcast.com.au/docs/output-parameters) · [Implementacja planera](custom_components/deye_ems/planner.py)

Pod każdym celem w prognozie modelu panel pokazuje SoC w P10 i P50 oraz ryzyko niedoboru. Podsumowanie pokazuje cel faktycznie używany przez regulator.

### Falowniki i układy pomiarowe

Katalog zawiera profile wybranych europejskich, niskonapięciowych falowników hybrydowych Deye. Przy konfiguracji wybierz dokładny model z listy.

| Rodzina | Fazy | Zakres mocy modeli w katalogu |
| --- | --- | --- |
| SUN-SG04LP1-EU | 1 | 3–6 kW |
| SUN-SG05LP1-EU-SM2-P | 1 | 3,6–10 kW |
| SUN-SG04LP3-EU | 3 | 5–12 kW |
| SUN-SG05LP3-EU-SM2 | 3 | 3–20 kW |

Konfiguracja własna pozwala ręcznie określić parametry falownika i przypisać wymagane encje. Integracja obsługuje **Zero Export To Load**, gdzie dom jest mierzony na wyjściu LOAD, oraz **Zero Export To CT**, gdzie osobne odczyty portu GRID i licznika CT pozwalają uwzględnić również odbiorniki między falownikiem a przyłączem. Możliwość sterowania zależy od dostępności wymaganych pomiarów i nastaw TOU w Home Assistant. [Katalog modeli](custom_components/deye_ems/inverter_models.py)

W trybie obserwacji panel pokazuje poprawne pomiary także wtedy, gdy inny odczyt wymaga sprawdzenia. Panel pokazuje również poprawne odczyty źródłowe nastaw Deye i limitu BMS. Brakujące wartości oraz niepotwierdzony bilans w trybie Zero Export To CT są oznaczone kreską.

Przy trwałym niedoborze rzeczywistej mocy PV EMS przelicza plan magazynu z zerową produkcją. Prognozę przywraca po potwierdzonym powrocie produkcji. Aktualizacja z 2.8.x zachowuje zapisany tryb pracy. [Warunki wykrywania](SPECIFICATION.md)

**Prognoza modelu** i **Podsumowanie** pokazują bieżącą moc PV obok równorzędnych prognoz P10 i P50 dla bieżącego półgodzinnego przedziału. Kliknięcie wartości otwiera historię jej encji. P50 pozostaje punktem odniesienia do wykrywania niedoboru. Po zachodzie słońca panel wyświetla informację o nocy i wskazuje, czy wcześniejszy niedobór nadal wpływa na plan.

![P10, P50 i bieżąca produkcja po wykryciu niedoboru PV, dane syntetyczne](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/niedobor-pv.png)

![Prognoza modelu w nocy po niedoborze PV, dane syntetyczne](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/prognoza-pv-noca.png)

W obserwacji potwierdzona nastawa Deye pojawia się w głównym kafelku także wtedy, gdy brakuje wyliczonego limitu.

Panel taryfy pokazuje uwagi przypisane do wybranego profilu.

### Własne odbiorniki

W panelu wybierz **Dodaj odbiornik**. Podaj nazwę, wybierz licznik energii w Wh lub kWh i opcjonalnie encję chwilowej mocy w W lub kW. Możesz w ten sposób osobno modelować np. pompę ciepła, grzałkę CWU lub ładowarkę samochodu. Konfigurację zmieniasz w trybie obserwacji. Przełącznik ON/OFF włącza lub wyłącza osobne modelowanie kanału z zachowaniem konfiguracji. Nie przełącza fizycznego urządzenia.

- **Zero Export To Load** — podstawą jest zużycie mierzone na wyjściu LOAD. Dodawaj kanały odbiorników ujętych w tym pomiarze. Odbiornik po stronie GRID nie wchodzi do tej prognozy przez samo dodanie jego licznika.
- **Zero Export To CT** — prognoza korzysta z historii łącznego poboru raportowanego przez Deye Load Power. Kanał może dotyczyć odbiornika po dowolnej z tych stron, o ile jego zużycie jest już częścią tego bilansu.

Przy kolejnych przeliczeniach planu EMS pobiera z historii Home Assistant nowe dostępne statystyki godzinowe i aktualizuje profil zużycia. Sięga do 42 dni wstecz. Porównuje ostatni tydzień z wcześniejszymi tygodniami dla danej godziny i, gdy danych jest wystarczająco dużo, osobno dla dni roboczych i weekendów. Ograniczona korekta trendu stopniowo uwzględnia trwały wzrost lub spadek poboru. Regulator może natychmiast ograniczyć ładowanie po skoku poboru, a prąd przywraca zgodnie z odstępami i progami sterowania. Odbiornik bez użytecznej historii pozostaje w profilu łącznym i nie blokuje innych liczników. Zmiana prognozy może wpłynąć na przewidywany SoC, potrzebny zapas i cele ładowania.

Żeby uniknąć podwójnego doliczania energii, EMS odejmuje historyczne zużycie osobno modelowanego odbiornika od pomiaru łącznego, a następnie sumuje prognozę odbiornika z prognozą pozostałego zużycia. Ograniczanie importu nadal korzysta z bieżących pomiarów instalacji. [Konfiguracja odbiorników](INSTALL.md#dodatkowe-zużycia)

Encje mocy i energii dodatkowych odbiorników pokazują zero, gdy źródło nie podaje prawidłowej liczby. Dostępny odczyt pozostaje widoczny między raportami.

Kafelki dodatkowych odbiorników pokazują energię, bieżącą moc i status udziału w prognozie SoC. Odczyty otwierają historię encji.

### Taryfy

**Oszczędności dzięki EMS** porównują fizyczny import z symulacją własnych sześciu slotów TOU. Uzupełnij godziny, rezerwy lub cele SoC, zgodę i maksymalny prąd ładowania z sieci. Zapisz parametry symulacji, wybierz daty Od i Do, kliknij Zastosuj, a następnie Oblicz oszczędności. EMS wykorzystuje wcześniejsze pomiary zapisane w Recorder Home Assistant; nie gromadzi drugiej kopii historii. Porównuje tylko pełne godziny, w których EMS sterował i pomiary były poprawne. Pokazuje, ile godzin wybrano, ile uwzględniono oraz powody pominięcia pozostałych. Każdy ciągły okres zaczyna od rzeczywistego SoC z Deye i rozlicza oddzielnie. Informacja pod przyciskiem wskazuje trwające obliczenia, wynik albo brakujące pomiary. Jeśli jeden wariant kończy z mniej naładowanym magazynem, EMS dolicza mu koszt uzupełnienia brakującej energii, według taniej strefy (G11: stawki całodobowej) z uwzględnieniem strat ładowania. Wynik wyjaśnia koszty obu wariantów, zapas oraz różnicę po wyrównaniu. Zobacz [zasady i ograniczenia](TARIFFS.md#symulacja-tou). Stawki własne dotyczą wyłącznie wybranego roku i instancji w tej przeglądarce.

[Wynik porównania TOU – komputer](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/symulacja-tou-wynik.png) · [telefon](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/symulacja-tou-wynik-telefon.png). Dane syntetyczne.


Po otwarciu zakładki **Taryfa** koszt przelicza się automatycznie, jeśli są dostępne licznik i stawki.

W zakładce Prognoza modelu widać aktualną strefę, dopuszczalne okno ładowania z kalendarza i najbliższy cel SoC EMS. Zgoda taryfy nie oznacza uruchomienia ładowania. Wykres odróżnia pomiar, prognozę i rezerwę EMS; krótkie wiersze szczegółów pod wykresem rozdzielają cel, zarejestrowany pomiar i prognozę. Panel ponawia obliczenia po zmianie danych i po każdej pełnej godzinie. Plan wpisów TOU falownika znajdziesz w Diagnostyce. Oznaczenie godzin zimowych lub letnich w planie TOU pochodzi z programu taryfowego, niezależnie od korekt PV.

Zakładka **Taryfa** porównuje koszt tego samego importu w G13, G11, G12 i G12w. EMS automatycznie dobiera pomiar importu zgodnie z trybem Zero Export To Load (GRID) lub Zero Export To CT (CT); opcjonalnie wskaż własny licznik na przyłączu. Bez wiarygodnego licznika wynik jest szacunkiem z mocy. Sprawdź automatycznie wybrane stawki brutto TAURON poza obszarem gliwickim, aby w prawej kolumnie zobaczyć oszczędność lub dopłatę w złotych i procentach od początku miesiąca i roku. Po udanym przeliczeniu przeglądarka zapamiętuje licznik dla tej instancji HA i zwija pole wyboru. Użyj przycisku **Zmień encję**, aby wskazać inny licznik. Po przeliczeniu panel zwija też stawki. Przycisk **Zmień stawki** otwiera edycję z osobnym wierszem dla każdej taryfy. Po odświeżeniu strony pola nadal są zwinięte, a przeglądarka pamięta ostatnie użyte stawki dla danego roku. Porównanie stosuje stawki za energię pobraną po wyczerpaniu wirtualnego magazynu w systemie opustów.

![Porównanie kosztów taryf TAURON](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/koszty-taryf.png)

W **TAURON G12, G12w i G13** EMS zapisuje w tanich slotach TOU dynamiczną rezerwę na najbliższy szczyt. Dom może korzystać z energii powyżej tej rezerwy. EMS doładowuje magazyn według prognozowanego deficytu i sprawdza odczyt nowej nastawy przed zwiększeniem prądu.

![Dynamiczna rezerwa na szczyt w TAURON G12](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/rezerwa-g12.png)

[Podgląd G12w przed poniedziałkową zmianą strefy](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/rezerwa-g12w.png) · [Podgląd G13](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/rezerwa-g13.png)

Sekcja **Konfiguracja → Taryfa energii** pokazuje ostatnią zapisaną taryfę odczytaną z Home Assistanta oraz bieżący wybór w kreatorze. Zapisana wartość odświeża się po odczycie konfiguracji z HA.

![Zapisana taryfa G13 i przycisk zmiany taryfy](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/taryfa.png)

Do nowej konfiguracji można wybrać **TAURON Dystrybucja G11, G12, G12w i G13**. Kalendarz stosuje reguły danego profilu, w tym sezonowość, dni tygodnia i święta tam, gdzie przewiduje je taryfa. Przy zapisie trzeba potwierdzić zgodność profilu z umową oraz wybrać sposób pracy zegara licznika. Katalog zawiera też profile informacyjne innych operatorów i zachowuje wcześniej zapisane profile zgodnie z ich regułami. Zakres dostępny dla nowej konfiguracji określa selektor taryf. [Katalog taryf](custom_components/deye_ems/tariff_profiles.json) · [Reguły wyboru](custom_components/deye_ems/tariff_settings.py)

### Harmonogram G11 / UPS

Po wybraniu G11 pojawia się osobna zakładka **Harmonogram G11**. Do zapisu kompletnej tabeli EMS pozostaje w obserwacji i nie zmienia dotychczasowych nastaw Deye. Wpisz sześć rosnących godzin (slot 1 zawsze 00:00), tryb ładowania i utrzymywania albo zasilanie domu z magazynu oraz próg SoC dla każdego slotu. W trybie „Ładuj i utrzymuj” możesz wpisać osobny maksymalny prąd ładowania z sieci w A; puste pole Auto pozostawia dotychczasową regulację. EMS dostosowuje Max A Grid Charge do aktywnego slotu, bez ograniczania ładowania z PV. Jest to wartość maksymalna: pobór domu, limit przyłącza, BMS i falownik mogą wymusić mniejszy prąd, a po osiągnięciu SoC EMS ustawia 0 A. Zapis w aktywnym EMS uruchamia bezpieczne uzgodnienie zegara, progów i Grid Charge; panel potwierdza odczyt zwrotny wszystkich sześciu slotów. Po ręcznym STOP zapis czeka na Start; po dokończeniu nowej konfiguracji zachowany zamiar automatycznego uruchomienia przechodzi pełne zabezpieczenia. Przez cały rok obowiązuje ta sama ścieżka regulatora; sezon i prognoza P10/P50 nie nadpisują harmonogramu. YamBMS, jeżeli wybrano go jako źródło magazynu, przekazuje bieżący maksymalny prąd i blokadę ładowania. Nagłówek pokazuje numer aktywnego slotu, zmierzony SoC i jego cel; po zapisaniu harmonogramu nie pokazuje okresu sezonowego. TOP BALANCE i rzeczywiste limity pozostają nadrzędne. [Komputer](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/g11-harmonogram.png) · [Telefon](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/g11-harmonogram-telefon.png).

W **Prognoza modelu → Plan do 07:00 → Co było** przy wzroście SoC zobaczysz źródło ładowania. Przy PV nie ma dopisku o strefie. Przy ładowaniu z sieci lub z PV i sieci panel podaje, czy taryfa dopuszczała wtedy ładowanie z sieci. Sam pobór energii przez dom nie wystarcza do przypisania ładowania do sieci. Gdy w historii HA brakuje zgodnych pomiarów, panel pokazuje „Ładowanie – źródło nieustalone”.

**Prognoza modelu → Plan do 07:00** pokazuje, co robi magazyn, z jaką mocą pracuje i ile energii ma zostać rano. Linia ciągła przedstawia pomiary, a przerywana prognozę. Po osiągnięciu dolnego progu EMS panel pokazuje jego wartość i rzeczywisty pobór z sieci w aktualnej taniej, drogiej lub całodobowej strefie taryfy. Odczyt CT lub GRID jest niezależny od oznaczenia ładowania baterii. Historia zaczyna się o północy bieżącego dnia. W G11 do zapisania własnego harmonogramu EMS pozostaje w obserwacji. Osiągnięcie celu kończy doładowanie z sieci (Max A Grid Charge = 0 A). Pod wykresem **Co było** i **Co dalej** pokazują wszystkie okresy w kolejności chronologicznej, bez zwijania. „Niepełna historia SoC w wyświetlanym okresie” dotyczy wyłącznie historii Recorder, nie bieżącego sterowania. Pod planem sekcje **Dziś** i **Noc · do 07:00** pokazują cele, rezerwę i godziny. W zakładce **Taryfa** znajdziesz operatora, profil, strefy, daty, stawki i oba porównania kosztów. [Widok na telefonie](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/plan-telefon.png) · [Osiągnięty dolny próg i pobór z sieci w drogiej strefie](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/plan-dolny-prog.png).

Sam wzrost poziomu naładowania nie mówi, skąd pochodziła energia. Gdy źródło jest niepewne, panel pokazuje ładowanie bez przypisywania go sieci. Ustawienia pomiaru można edytować po potwierdzeniu trybu obserwacji przez EMS.

### Bateria, BMS i YamBMS

EMS wykrywa starsze automatyzacje sterowania magazynem według wzorców nazw w lokalnej instalacji HA. Nie wyłącza ich samoczynnie.

- **Deye** jest domyślnym źródłem danych. EMS odczytuje z encji falownika SoC, napięcie, bieżący limit prądu ładowania oraz alarmy i błędy baterii dostępne z komunikacji falownika z BMS.
- **YamBMS** wybierz jako źródło danych baterii w kreatorze instalacji lub w sekcji **Źródła danych**. Profil proponuje encje zbiorczego SoC, napięcia, maksymalnego prądu ładowania (CCL) i blokady ładowania. W **Zmień przypisania** zobaczysz cztery pola baterii, także wcześniej zapisane. Przy kilku magazynach bez wcześniejszego wyboru wskaż cztery encje tego samego zestawu. EMS respektuje limit i blokadę YamBMS, a nastawę ładowania wysyła do falownika Deye. [Projekt YamBMS](https://github.com/Sleeper85/esphome-yambms) · [Przypisania i wymagania](INSTALL.md#pierwsza-konfiguracja)
- **Ręczne przypisanie** pozwala wskazać encje z własnej integracji BMS. Wskaż SoC, napięcie, limit prądu w amperach i liczbową blokadę ładowania. Alarm i błąd Deye są tu tylko informacyjne. Jeżeli HA odrzuci pole, popraw je bez przepisywania reszty formularza.

W trybie **Obserwacja** otwórz **Konfiguracja → Źródła danych → Wybierz profil**. W polu **Źródło danych baterii** wybierz **YamBMS** i kliknij **Pokaż przypisania dla prefiksu**.

[Pozostałe źródła](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/kreator-zwiniety.png) możesz rozwinąć lub zwinąć. Odświeżanie pomiarów zachowuje ten wybór i wpisane wartości do końca edycji.

[![Kreator YamBMS w Deye EMS 5.2.5 z czterema polami magazynu nr 2 i wynikiem 4/4](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/kreator-yambms.png)](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/kreator-yambms.png)

*Deye EMS 5.2.5 · Dane syntetyczne magazynu nr 2.* Wynik **4/4** oznacza, że HA znalazł wszystkie cztery encje. Przed kliknięciem **Zapisz profil i przypisania** sprawdź, czy odczyty są aktualne i dotyczą tego samego magazynu. Dla limitu prądu wybierz czujnik podający wartość w amperach, a dla blokady czujnik podający liczbę BMS blokujących ładowanie.

Sekcja **Ładowanie akumulatora z sieci**, zaraz pod pomiarami instalacji, pokazuje cztery wartości. Są to „Maksymalny prąd ładowania Deye”, limit baterii, dostępny prąd i aktualny prąd ładowania baterii. Kafelek odczytuje prąd bezpośrednio z encji Deye i obejmuje ładowanie zarówno z PV, jak i z sieci. Sekcja **Wyrównywanie ogniw** pokazuje także aktualne napięcie z Deye.

![Limit ładowania podany przez YamBMS obok limitu Deye i pomiaru baterii](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/bateria-yambms.png)

### Instalacja i dokumentacja

Instalacja wymaga fizycznego mostka **Modbus RS‑485** podłączonego do portu RS‑485 falownika. Mostek przekazuje dane do Home Assistant przez Wi‑Fi lub przewodowy LAN. Deye EMS korzysta z encji udostępnionych przez integrację obsługującą mostek. Do aktywnego sterowania te encje muszą również umożliwiać zapis nastaw ładowania.

Marketplace pobiera lekką paczkę `deye-ems.zip` zawierającą samą integrację, bez archiwalnych zrzutów i instrukcji. Alternatywnie użyj wersjonowanej paczki `deye-ems-<wersja>.zip` do instalacji ręcznej. Po dodaniu integracji panel Deye EMS jest dostępny w menu bocznym administratora.

[Instrukcja instalacji](INSTALL.md) · [Specyfikacja silnika](SPECIFICATION.md) · [Podgląd na danych syntetycznych](preview/README.md) · [Wydania](https://github.com/gaszu/deye-ems/releases)

## English

Summer strategy uses a configurable pre-PV morning SoC, all-day import priority and surplus export. In the full summer period EMS regulates charging current within the original captured limit; the forecast is separate from the confirmed register reading.

![Summer forecast and PV allocation](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/letni-plan.png)

**Deye EMS is designed for Polish prosumers on the legacy net metering scheme (system opustów).**

**Deye EMS is a local energy management system for Home Assistant installations with a Deye hybrid inverter and battery storage.** It sets battery state-of-charge (SoC) targets using the PV forecast, expected household demand, the electricity tariff and a configured reserve. It then adjusts grid charging to measured conditions. The engine runs in Home Assistant. Solcast is an optional source of PV forecasts. The **YamBMS** profile uses aggregated battery readings and limits available in Home Assistant. [YamBMS setup](#battery-bms-and-yambms)

### How it works

1. **Planning.** The engine combines the PV forecast, a demand profile derived from Home Assistant history and the tariff calendar. The dashboard shows the projected SoC, charge targets and the plan for today and tomorrow.
2. **Control.** In slots that allow grid charging, EMS manages the inverter’s Grid Charge setting and adjusts the charge current. It uses live measurements, available power, inverter and service connection limits, and BMS constraints. In eligible overnight windows and the winter G13 window from 13:00 to 16:00, EMS charges to the target at the safe available current. After reaching the target, hysteresis avoids frequent restarts.
3. **Safeguards.** The battery reserve, battery status, measurement freshness and consistency with the configured installation all constrain control. Observation mode shows the plan and diagnostics without taking control of the inverter.
4. **TOP BALANCE.** An operator can set an SoC target up to 100%, within the inverter’s accepted range, enter the battery voltage ceiling (56 V by default), and select the current sensors for all modules and a threshold (2 A per module by default). EMS pauses grid charging at the voltage ceiling. It restores the slot settings and resumes the normal plan once all selected module current readings fall below the configured threshold, even if SoC is below target. The BMS handles cell balancing.

### Home Assistant dashboard

In the native Home Assistant integration menu, **Configure** lists integration settings first and **Parameters and safe SoC** last.

The Deye EMS sidebar entry opens a dedicated panel in the main Home Assistant area. The sidebar highlights Deye EMS. The horizontal section bar shows the selected section in the main panel. The control bar stays visible while scrolling. It shows the saved tariff and current EMS mode in the center, with the control start/stop button on the right. The panel displays the current calendar season. Users can edit the transition dates in the Seasons tab. Winter and spring dates affect the planned reserve. The effective winter weight has its own HA history. All tabs share a status area that shows active errors and blockers, settings that need attention, and the engine’s current activity in that order. Messages use the same labels and colors in every section. Green marks information, orange marks warnings and red marks errors or blockers. After saving a catalog model, the inverter total and per-phase power fields under Charging limits and inverter settings are disabled. They remain editable for a custom model.

The overview shows measured PV, GRID, LOAD and battery flows, plus the separate utility CT and external branch when applicable. SoC, voltage and fresh current appear at the battery; reserve and targets stay beside the tariff. Wires without arrows do not imply a verified flow. True zero is distinct from missing data. Green denotes confirmed readings, pale cream gold denotes forecasts and settings, and red denotes a block or error. When a numeric setting is saved from the HA integration, an active EMS enters observation mode and resumes control after confirming a safe pause, fresh measurements and a current plan. [Setup guide](INSTALL.md)

The **Configuration** tab immediately shows the settings and details in the main panel.

Use **Configuration → Metering and control** in observation mode to switch Deye between **Zero Export To Load** and **Zero Export To CT**. EMS saves the metering layout when the inverter mode entity in Home Assistant reports the requested value.

In **Data sources**, select a group such as **Battery** to see names and current readings. [Show entities](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/zrodla-encje.png) reveals IDs. Select a reading or ID for its history. Choose **Change mappings** to edit every entity independently of the profile, or edit a single group. **Choose profile** only proposes values. Saving checks IDs and domains and identifies invalid fields. [How to map the four YamBMS entities](#battery-bms-and-yambms) · [Notices beside readings](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/zrodla-komunikaty.png) distinguish a temporary outage from a missing entity with a single-phase alternative. [Phone view](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/zrodla-telefon.png).

[Edit every mapping](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/zrodla-pelna-edycja.png) · [Per-entity validation error](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/zrodla-blad-encji.png).

With [direct Solcast](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/zrodla-pv.png), the panel shows Solcast as the forecast source. For HA forecasts, choose your own entities. Only saved loads appear. EMS no longer adds a heat pump automatically.

![Saved inverter profile and power limits](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/falownik.png)

In **Observation** mode, choose **Edit entities** under **Battery**, **Inverter**, **Grid and home**, **Solar** or **TOU periods**. [Select an entity](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/edycja-encji.png), click **Review changes** and [compare the old and new IDs](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/potwierdzenie-encji.png). Only **Confirm and save** applies the changes. **Edit consumers** opens the separate consumption editor.

![Battery group with current Home Assistant readings and the Edit entities button](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/zrodla.png)

Under **Charging limits and inverter settings**, the winter target and grid charging ceiling range from **45 to 100%** (75% and 95% by default). The summer pre-PV target ranges from **5 to 100%** (40% by default), subject to the user's reserve. A winter target of 100% with an 85% grid ceiling allows a plan of at most 85%. Upgrades keep your settings.

A 30% EMS reserve means 30% **Battery Low SOC** on Deye. After an upgrade, active control can align an older, lower threshold with the saved reserve. Planning and charge deferral use the reserve directly. Upgrading removes the old forecast margin and its EMS entity. Restart hysteresis remains five percentage points. EMS applies the new reserve once the Home Assistant entity reports the requested value.

![Metering in Zero Export To CT](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/bilans-zero-export-to-ct.png)

*Screenshots use synthetic data and the Technical palette. Chart series retain distinct colors and their matching legends.*

An active control intent survives restart, including interrupted configuration editing, and resume uses the existing guards. Manual STOP remains authoritative; a legacy observation state without known intent requires one explicit activation. Reloading settings preserves the TOU schedule and current limit. After restart, EMS calculates the required setting. For a manual or automatic start, the top banner names the failed configuration check. A manual start accepts repairable register discrepancies and can wait for fresh measurements. Grid charging remains safely suspended during TOU reconciliation; positive charging requires verified settings and live safety checks. The first line reports the current controller activity, including the TOP BALANCE phase. Subsequent lines show current warnings and errors. The top message area also shows why a configuration reload or automatic start was blocked. Whole-system forecasts only need the installed PV capacity. Profile scaling exposes a reference capacity that defaults to the installed capacity.

When the inverter reports **Solar Sell** off, the top banner reports that surplus PV export is disabled. EMS can still control battery charging. The notice stays visible until EMS reads back Solar Sell on. Selecting the banner opens its message history.

![Solar Sell off notice](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/solar-sell.png)

![Control refused because Time of Use is off](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/time-of-use.png)

![Blocked configuration reload](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/konfiguracja.png)

![Current TOP BALANCE phase and connection power warning](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/komunikaty.png)

The Overview in both the standalone panel and the Lovelace card shows the current tariff and zone, SoC targets and measured, requested and available charging current. Plan problems appear in the shared top message bar. Plan details and setpoint readback are in Diagnostics; detailed inverter and BMS limits are in System layout. The BMS limit is also visible in Overview. The layout tiles show individual phase readings; the charging regulation table does not duplicate them or the static algorithm rules.

![EMS Overview with live PV power, P10 and P50](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/podsumowanie-pv.png)

[Overview on a phone](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/podsumowanie-telefon.png).

[Overview in the embedded Lovelace card](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/summary-lovelace.png)

![Overnight tariff plan at 02:15 with synthetic data](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/plan.png)

The controller distinguishes a closed tariff window from a charging hold caused by control conditions.

![Charging hold message during an open window](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/okno-taryfy.png)

A manual stop hands off the configured Deye maximum current without deductions, within the actuator range. During active control EMS synchronizes TOU clocks and Grid Charge with the selected tariff. In observation mode the panel reports discrepancies.

![TOU plan showing winter hours](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/tou.png)

In Zero Export To CT, the utility can supply consumers between GRID and external CT directly. The inverter can support them through its bidirectional GRID port using the remaining output conversion capacity, shared with LOAD. The nominal conversion rating is not a utility import limit. In Zero Export To Load, all consumers are behind LOAD. The Home · LOAD card shows each connected phase; in CT the Home · total card shows whole-house phases, not only the LOAD output. Missing phase readings are explicitly marked, never replaced with zero. This distinction applies to both single- and three-phase inverters.

![GRID port and LOAD output in Zero Export To Load](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/grid-load.png)

![GRID port and external CT in Zero Export To CT](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/grid-ct.png)

![Overview during TOP BALANCE with confirmed grid charging status](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/podsumowanie.png)

The top banner shows current engine activity, errors and reasons for limiting or pausing charging. It reacts to changes in the EMS message entity, polls status every three seconds as a fallback and displays the observation time. It keeps updating during tariff editing, without a page reload. One-off notices expire after ten seconds on the next refresh; genuine problems remain visible until confirmed recovery. Resolved measurement incidents move to expandable history in Diagnostics. Click it to open the engine message entity history.

![Top banner showing insufficient utility connection headroom](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/komunikat.png)

The stored Lovelace card module follows the installed EMS version. The engine message area stays visible. In both Technical and Royal, Info messages use a green accent, heading and text. Warnings stay amber. Errors and blocks stay red. Click it to open the native Home Assistant entity dialog and view the history stored by Recorder. Engine messages, history and command diagnostics use the same severity-labelled Polish notices. Reaching the SoC target is informational, not an active alarm. Measurements, counters, forecasts, and table values link to native entity history without underlining. Supporting entities for tables and charts are hidden by default and kept off the main Deye EMS device page. Their history remains available from the panel. The standalone tabs share the same top alignment and first-card spacing. The message area shows “Brak komunikatów” on a light blue background when there is no active message.

The message area remains visible when navigating between sections. Solcast and measurement diagnostics use short, color-coded summaries. The five most recent inverter write attempts have cards with the requested current, reason, and result.

**Diagnostics → Charging stops** shows the latest dated history entry with the original reason, measurement age and status; live warnings are independent of this history. Select the history link to open earlier events in Home Assistant. Each record includes the reason for the EMS decision, active TOU slot, battery SoC, measurement report times, requested current and available Home Assistant readbacks before and after the decision. If the Deye clock settings are unconfirmed, the entry labels the slot as selected by EMS. The five latest entries survive a restart.

During active control EMS restores Deye settings defined by setup, including Zero Export To Load or Zero Export To CT, Load First and the TOU schedule. The banner shows the observed and expected values and whether Home Assistant reported a match. Each TOU start-time warning clears independently when Home Assistant reports the expected time, including after a connection loss. Use **×** to dismiss the current notice.

During TOP BALANCE, correcting the work mode or TOU clocks pauses grid charging until Home Assistant reports 0 A and disabled charging slots. EMS applies the correction and resumes the same session. Grid Charge in the other slots continues to follow the selected tariff.

![TOP BALANCE waits for confirmation of the restored Deye work mode](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/uzgadnianie-top-balance.png)

Once charging is underway in an allowed window and PV leaves remaining demand, EMS uses the available safe power to reach the SoC target. It uses three-phase totals at the connection and inverter GRID port alongside the Deye and BMS limits.

![Available current used during an ongoing grid charge](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/dostepna-moc-ladowania.png)

![Persistent notice after restoring Zero Export To CT during active control](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/uzgadnianie-ustawien.png)

In **Diagnostics → Charging stops**, the last stop is a historical event. If EMS cannot confirm the inverter settings, new records show the setting, entity, reading and expected value. A separate section shows the current checks for Time of Use, energy priority and work mode. Stale data cannot confirm a match. Older records may lack details.

![TOU off at the stop and matching settings now](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/tryby-falownika.png)

![Charging stop diagnostic after reaching the maximum SoC](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/zatrzymanie-doladowania.png)

![After charging resumes, the previous stop remains in history (5.2.5 view)](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/zatrzymanie-odzyskane.png)

Diagnostics validate the freshness of measurements published by HA entities and show the latest fault, its first detection time, severity and current impact on control.

Once all measurements, SoC and BMS checks pass, the panel hides the resolved startup warning. Runtime incidents remain visible in diagnostics. EMS distinguishes reaching the planned target from reaching the grid charging ceiling. A valid PV report older than 90 seconds appears as a time-stamped previous reading and stays out of live calculations.

Diagnostics marks older readings that the engine used after checking other measurements from the same inverter. An unloaded LOAD phase may retain 0 W while fresh readings confirm the total. In Zero Export To Load, the balance can also confirm an older reading from any GRID port phase. When two readings are older, the controller can confirm their sum while diagnostics continues to mark the individual phase readings as stale.

With a three-phase inverter and connection in Zero Export To Load, the controller budgets against the aggregate LOAD reading and checks import on aggregate internal CT. Conversion headroom uses the total inverter rating. Neither phase imbalance nor the Asymmetric Phase Feeding switch changes these limits. In three-phase Zero Export To CT, aggregate internal CT measures bidirectional inverter GRID exchange and aggregate external CT measures utility import. The nominal inverter conversion rating is not a GRID input power ceiling. Deye Load Power already includes demand between the meters. EMS uses CT minus GRID to display that portion and estimate backup output power. With three-phase Zero Export To CT, a negative phase difference between fresh, internally consistent meter batches taken at separate instants is a diagnostic warning rather than a zero-current trigger, provided the aggregate balance is valid. Negative aggregate balance, simultaneous negative phase differences, missing or excessively separated readings and actual limit violations retain protection.

![Diagnostics for older GRID readings](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/diagnostyka-grid.png)

![Warning for staggered CT and GRID reports without a charging block](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/diagnostyka-ct-rozne-czasy.png)

In the Deye profile, unchanged battery voltage and SoC can remain valid while fresh, time-consistent GRID and battery power reports arrive from the same ESPHome device. Diagnostics show the original age of the retained values.

![Diagnostics for retained battery readings with fresh power reports](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/diagnostyka-baterii.png)

Charging status, including the target reached message, appears above the Zero Export To Load readings.

The SoC chart ends at the last tariff period covered by a calculated target. The time axis shows each interval’s ending time.

The panel retains one layout. In Configuration → EMS colors choose Technical (previous background, blue cards and green buttons) or Royal (default emerald palette). Saving does not interrupt control; both use the same GASZU mark.

The L1/L2/L3 selector appears on the confirmation screen only for a single-phase inverter on a three-phase connection.

The inverter phase power field shows the catalog rating. The controller also uses that rating for previously saved models, without an additional reserve deducted from the inverter rating. For a single-phase inverter, its configured total still caps the power used by EMS.

![Example with both winter and grid targets set to 100%](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/limit-soc.png)

![Aggregate grid-charging budget in Zero Export To Load](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/regulacja-ladowania.png)

![Aggregate grid-charging budget in Zero Export To CT](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/regulacja-ct.png)

**BMS charge voltage limit (CVL)** is disabled by default. In observation mode open TOP BALANCE → Limit napięcia BMS → Ustawienia. You can select just the inverter's effective CVL sensor in volts. Current can drop close to that voltage even with a high current request.

Optional control supports a single JK per-cell request or a shared YamBMS pack Bulk Voltage. Check every module mapping and the manufacturer's operating limit. Use read-only mode if uncertain. EMS checks protection data before requesting the session voltage and restores the saved setting when the session ends or is interrupted. A lost connection can leave the higher setting in place. Check the panel for confirmation after recovery.

The TOP BALANCE start control sits in the heading, the module current entities use the same readout rows with edit and delete controls, and the target, ceiling and end-current values have a separate settings group. With EMS control active, TOP BALANCE accepts valid start requests immediately. The panel lists missing measurements and confirmations. Once they arrive, EMS rechecks the target and current slot and starts automatically. Cancel the pending request or stop EMS to prevent that start. A panel refresh preserves a pending request. An integration reload or HA restart clears it. If EMS is already charging in an authorized slot, the session adopts the safe positive setpoint without a 0 A interruption. It first reduces the setpoint if the available current limit is lower. EMS evaluates the end-current threshold only after reading back the TOP BALANCE settings and verifying charging with new current and battery reports. A cold start without confirmed charging still uses the zero-current preparation. The confirmation survives a restart in the same slot. The rule applies in Zero Export To Load and Zero Export To CT.

When TOP BALANCE ends manually or after confirmed taper, active EMS keeps a running grid charge without setting 0 A if the current slot still permits it, SoC is below the current normal-plan target, and measurements confirm a safe positive setpoint. It restores the live plan target instead of the pre-session target, reducing current to the safe limit first if needed. No charging headroom, a reached target, invalid readings, slot changes and stopping EMS itself retain the zero-current restoration procedure.

Voltage and current readings use up to two decimal places in the panel, diagnostics and history. Add, edit or remove module current sensors in the persistent list. Changes apply to the next session.

![TOP BALANCE while verifying that charging has started](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/top-balance-start.png)

During a GRID or service connection power hold, BMS restriction, stale voltage report or other protective stop, TOP BALANCE waits to resume. A drop in current during the hold does not finish the session. Fresh reports must confirm actual charging at or above the taper threshold after resumption; at exactly the SoC target, only the previous safe current ceiling can be restored. At startup, a valid module current reading of any magnitude may be older than 30 seconds regardless of the Deye setpoint. Completion still requires fresh readings. The panel shows the date and time of the decision to end the last session. The standard battery voltage freshness limit across EMS is 240 s.

![TOP BALANCE showing the session end time](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/top-balance.png)

[TOP BALANCE on a phone](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/top-balance-telefon.png).

### Built-in Solcast

**PV and Solcast** shows whether retrieval is enabled and when the forecast was downloaded. You can edit an existing connection. The panel also identifies forecasts supplied by Home Assistant entities.

![Configured Solcast connection and forecast retrieval time](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/solcast.png)

Deye EMS includes a Solcast API client configured from its Home Assistant panel. You can configure one or more PV sites, set the polling interval and match the request budget to your account. The panel shows P50 and P10 forecasts for today, the rest of today and tomorrow, and identifies whether the data came from the API, the local cache or Home Assistant entities. EMS checks forecast freshness and coverage before using it to plan charging. Forecasts exposed by existing Home Assistant entities are also supported. [Solcast setup](INSTALL.md#solcast--konfiguracja-w-panelu)

#### What P10 and P50 mean

Outside charging windows, the activity message reports when the battery supplies the home. The next grid charge time and target appear only when confirmed by the current plan. The P10 warning compares the projected SoC with the target at the stated time.

- **P10** is the lower, 10th percentile of the PV forecast, a scenario with weaker production. The engine uses it to size the energy buffer for periods without scheduled grid charging, check whether the battery can reach its target on time, and detect summer shortfalls that may warrant an emergency top-up.
- **P50** is the median PV forecast, the central scenario. The engine uses it for the projected SoC chart and to estimate how much expected demand PV can cover when setting the winter weather-based target.

Live measurements and limits inform the actual charge current. The percentiles are inputs to planning scenarios. They do not give a probability of reaching an SoC target over an entire day. [Solcast output parameters](https://docs.solcast.com.au/docs/output-parameters) · [Planner implementation](custom_components/deye_ems/planner.py)

Each target in the model forecast shows P10 and P50 SoC and any shortage risk. The Overview shows the target actually used by the controller.

### Inverters and metering layouts

The catalogue includes profiles for selected European low-voltage Deye hybrid inverters. Choose the exact model during setup.

| Family | Phases | Power range of listed models |
| --- | --- | --- |
| SUN-SG04LP1-EU | 1 | 3–6 kW |
| SUN-SG05LP1-EU-SM2-P | 1 | 3.6–10 kW |
| SUN-SG04LP3-EU | 3 | 5–12 kW |
| SUN-SG05LP3-EU-SM2 | 3 | 3–20 kW |

A custom profile allows manual entry of inverter parameters and mapping of the required entities. The integration supports **Zero Export To Load**, where household demand is measured at the LOAD output, and **Zero Export To CT**, where separate GRID-port and CT readings also account for loads between the inverter and the service connection. Control requires the relevant measurements and writable Time of Use (TOU) settings in Home Assistant. [Inverter catalogue](custom_components/deye_ems/inverter_models.py)

In observation mode, the panel shows valid readings when another input fails validation. The panel also exposes individually valid Deye settings and the reported BMS limit. Missing readings and an unverified meter balance in Zero Export To CT are shown as dashes.

When measured PV power remains far below the forecast, EMS recalculates the battery plan with zero PV generation. It restores the forecast after measured production recovers. Upgrading from 2.8.x preserves the saved operating mode. [Detection criteria](SPECIFICATION.md)

The **Model forecast** and **Overview** show live PV power alongside equally prominent P10 and P50 forecasts for the current half-hour. Each value opens its own entity history. Shortfall detection continues to use P50. After sunset, the panel shows a night-time message and indicates whether an earlier shortfall still affects the plan.

![P10, P50 and live PV power after a shortfall, synthetic data](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/niedobor-pv.png)

![Night-time model forecast after a PV shortfall, synthetic data](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/prognoza-pv-noca.png)

In observation mode, the main card shows the validated Deye setting while the calculated limit is unavailable.

The tariff panel shows notes specific to the selected profile.

### Custom loads

In the panel, select **Add load**. Enter a name, choose an energy meter in Wh or kWh, and optionally select a live power entity in W or kW. This lets you model devices such as a heat pump, water heater or EV charger separately. Edit the configuration in observation mode. The ON/OFF switch enables or disables separate modelling for the channel and preserves its configuration. It does not switch the physical device.

- **Zero Export To Load** — the forecast starts from demand measured at the LOAD output. Add channels for devices already included in that measurement. Adding a GRID-side meter alone does not bring that load into the forecast.
- **Zero Export To CT** — the forecast uses the history of total household demand reported by Deye Load Power. A channel can represent a device on either side, provided its demand is already part of that balance.

When recalculating the plan, EMS reads the latest available hourly statistics from Home Assistant and updates the demand profile. It looks back up to 42 days and compares the latest week with earlier weeks for the same hour, separately for weekdays and weekends where enough data is available. A bounded trend adjustment gradually accounts for persistent changes. The controller can reduce charge current immediately in response to a demand spike and restores it according to the dispatch intervals and thresholds. A device with insufficient history stays in the aggregate demand profile and does not block other meters. The updated forecast can affect projected SoC, the required energy buffer and charge targets.

To avoid double-counting, EMS subtracts each separately modelled device’s historical demand from the aggregate measurement, then adds the device forecast to the forecast for the remaining demand. Import limiting continues to use live installation measurements. [Load setup](INSTALL.md#dodatkowe-zużycia)

Custom load power and energy entities show zero when the source has no valid numeric reading. An available reading stays visible between reports.

Extra load cards show energy, current power, and whether each load contributes to the SoC forecast. Readings open the entity history.

### Tariffs

Opening **Tariff** automatically recalculates costs with a configured meter and rates. A change to the inputs or a new completed hour triggers another comparison. The inverter TOU register plan is in Diagnostics. Winter or summer hours in the TOU plan follow the tariff template independently of PV adjustments.

The separate EMS savings estimate compares physical import against six user-defined static TOU slots. Save the simulation settings separately, select the start and end dates, apply them and calculate. The data come from Home Assistant Recorder, including earlier periods. The beginning and ending SoC come from the configured Deye inverter, with retained statistics as an explicitly estimated fallback; this does not change the live BMS source. The button is accompanied by a clear progress, success or error notice. The lower closing reserve is valued at the low tariff rate (G11: flat rate), including charging losses, so both costs are compared at the same stored energy. The result explains the cost of each variant, reserve difference and adjustment. Verified EMS operation and a reliable energy counter are still required to attribute estimated savings to EMS. It never writes to the inverter. [Desktop example](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/symulacja-tou-wynik.png) · [phone example](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/symulacja-tou-wynik-telefon.png). Synthetic data.

The **Tariff** tab compares the same metered imports under G13, G11, G12 and G12w. EMS selects utility import at GRID in Zero Export To Load or at CT in Zero Export To CT. You can optionally specify your own utility-boundary meter; without a reliable counter, costs are estimated from measured power. Check the automatic TAURON rates including VAT outside the Gliwice area to see month-to-date and year-to-date savings or additional cost in PLN and percentages in the results column. After a successful calculation, the browser remembers the import sensor for this HA instance. Use **Zmień encję** to edit it. Rates also collapse after calculation. Use **Zmień stawki** to edit them in separate rows for each tariff. The browser keeps the last calculated rates and the collapsed view after a page refresh during the same year. The comparison uses the rates charged for imported energy after the virtual energy bank is depleted under the Polish net-metering scheme.

![TAURON tariff cost comparison](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/koszty-taryf.png)

In **TAURON G12, G12w and G13**, EMS writes the forecast reserve for the next peak to off-peak TOU slots. The home can use stored energy above that reserve. EMS charges to cover a forecast shortfall and checks the new setting before increasing charging current.

![Dynamic peak reserve in TAURON G12](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/rezerwa-g12.png)

[G12w before Monday’s rate change](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/rezerwa-g12w.png) · [G13 preview](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/rezerwa-g13.png)

The **Configuration → Energy tariff** section shows the last saved tariff read from Home Assistant and the current selection in the wizard. The saved value updates when the panel reads the configuration back from HA.

![Saved G13 tariff with the option to change it](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/taryfa.png)

New configurations can select **TAURON Dystrybucja G11, G12, G12w and G13**. The calendar applies each profile’s rules, including seasons, weekdays and public holidays where relevant. Setup asks the operator to confirm that the tariff matches their contract and to select the meter’s clock basis. The catalogue also contains reference profiles for other operators. Existing saved profiles are retained according to their own rules. The tariff selector determines which profiles are available for new configurations. [Tariff catalogue](custom_components/deye_ems/tariff_profiles.json) · [Selection rules](custom_components/deye_ems/tariff_settings.py)

In **Model forecast → Plan until 07:00 → History**, rising SoC intervals show the observed charging source. Grid and combined PV + grid charging include the tariff permission for that time. PV alone has no zone label. Household imports alone do not prove grid charging. Missing or inconclusive historical measurements produce an unknown source label.

**Model forecast → Plan until 07:00** shows current battery power and the expected morning charge. The solid line shows measurements and the dashed line shows the forecast.

### G11 schedule / UPS

Selecting G11 adds a dedicated **Harmonogram G11** tab. Configure six increasingly ordered start times (slot 1 fixed at midnight), charge/maintain or supply-from-battery mode, and a SoC threshold. Each charge/maintain slot can have its own grid-only charging current ceiling in A; Auto retains the previous regulation. EMS applies the active slot to Max A Grid Charge without limiting PV charging. This is a maximum: household demand, utility connection, BMS and inverter limits can reduce it, and reaching the SoC target stops grid charging. Saving in active control resumes through the safe zero/readback sequence and confirms all six Deye times, SoC thresholds and Grid Charge switches. When stopped, saving waits for Start. The same regulation path applies year-round; seasons and P10/P50 forecasts never overwrite the user schedule. When selected as the battery source, YamBMS supplies the live charge current limit and charge blocking status. The header shows the active slot and measured/target SoC, with no seasonal status once a G11 schedule is saved. TOP BALANCE and safety limits retain priority. Until a complete schedule is saved, G11 remains in observation and never writes the inverter. In every tariff, missing essential settings and inputs prevent manual and automatic activation; the header identifies what needs attention. [Desktop](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/g11-harmonogram.png) · [Phone](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/g11-harmonogram-telefon.png).

For time-of-use tariffs the tariff cockpit shows the current rate zone, the permitted charging window and the next EMS SoC target. Calendar permission is not a charging command. A separate reserve line marks the configured floor; compact always-visible rows distinguish targets, recorded measurements and projections. When the EMS reserve is reached, the panel shows its value and measured utility import in the current low, high or flat tariff zone. The CT or GRID reading is independent of battery charging status. The history starts at local midnight of the current day. In flat-rate G11, all six TOU slots use the current planned target while grid charging is permitted, and the EMS minimum reserve during ordinary battery use. Reaching the target stops grid charging (Max A Grid Charge = 0 A). **What happened** and **What comes next** show all periods below the chart in chronological order without collapsing. The incomplete SoC history notice concerns Recorder history only, not current control. The always-visible tariff details show targets, the reserve and hours. [Phone view](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/plan-telefon.png) · [Reserve reached and grid import in the high-rate zone](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/plan-dolny-prog.png).

A rising state of charge alone cannot identify the energy source. When the source is uncertain the panel reports charging without attributing it to the grid. EMS must confirm observation mode before measurement settings can be edited.

### Battery, BMS and YamBMS

EMS recognizes earlier battery controllers by their naming patterns in the local HA installation. It never turns them off automatically.

- **Deye** is the default battery data source. EMS reads the SoC, voltage, current charge limit, alarms and faults that the inverter exposes from its BMS link.
- Select **YamBMS** as the battery data source in the setup wizard or under **Data sources**. The profile suggests entities for aggregated SoC, voltage, charge current limit (CCL) and charge blocking. Open **Change mappings** to review all four battery inputs, including saved selections. With multiple banks and no previous choice, select all four sensors from one bank. EMS respects the YamBMS limit and charge block and sends charging setpoints to the Deye inverter. [YamBMS project](https://github.com/Sleeper85/esphome-yambms) · [Mappings and requirements](INSTALL.md#pierwsza-konfiguracja)
- **Manual mapping** allows entities from a separate BMS integration. Select SoC, voltage, charge limit in amperes and a numeric charge block. Deye alarm and fault readings are informational in this profile. If HA rejects a field, you can correct it without re-entering the other values.

In **Observation** mode, open **Configuration → Data sources → Choose profile**. Set **Battery data source** to **YamBMS**, then select **Show mappings for the prefix**.

Expand or collapse [Other sources](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/kreator-zwiniety.png). Status updates preserve your choice and draft values during editing.

[![Deye EMS 5.2.5 YamBMS wizard showing four fields for battery bank 2 and a 4/4 result](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/kreator-yambms.png)](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/kreator-yambms.png)

*Deye EMS 5.2.5 · Simulated data for battery bank 2.* **4/4** means HA found all four entities. Before selecting **Save profile and mappings**, check that the readings are current and belong to the same bank. Use the charge current limit in amperes and the number of BMS units blocking charging.

The **Grid battery charging** section, just below the installation readings, shows four values. These are the configured Deye limit without additional deductions, the battery limit, the available current and the current battery charging rate. The tile reads current directly from the Deye entity, including charging from both PV and grid. The **Cell balancing** section also shows live battery voltage from Deye.

![YamBMS charge limit alongside Deye limits and battery current](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.5/preview/screenshots/5.2.5/technical/bateria-yambms.png)

### Installation and documentation

The installation requires a physical **Modbus RS‑485** bridge connected to the inverter’s RS‑485 port. The bridge delivers data to Home Assistant over Wi‑Fi or wired LAN. Deye EMS uses the entities exposed by the integration that handles the bridge. For active control, those entities must also allow writing charge settings.

Marketplace downloads the compact `deye-ems.zip` containing only the integration, without archived screenshots and manuals. Alternatively use the versioned `deye-ems-<version>.zip` for manual installation. Once the integration has been added, the Deye EMS panel appears in the administrator’s sidebar.

[Installation guide](INSTALL.md) · [Engine specification](SPECIFICATION.md) · [Demo with synthetic data](preview/README.md) · [Releases](https://github.com/gaszu/deye-ems/releases)

## Pliki projektu / Repository layout

W obu trybach wewnętrzne CT Deye mierzy port GRID. W Zero Export To CT zewnętrzne CT mierzy przyłącze. In both modes, Deye internal CT measures the GRID port. External CT measures the utility connection in Zero Export To CT.

Deye EMS można również osadzić w natywnym pulpicie Home Assistant. Deye EMS can also be embedded in a native Home Assistant dashboard. [Instalacja / Setup](INSTALL.md#deye-ems-w-natywnym-pulpicie-home-assistant)

Poniższy przewodnik opisuje wydanie **5.2.5**. The layout below describes release **5.2.5**.

| Ścieżka / Path | Zawartość / Contents |
| --- | --- |
| [custom_components/deye_ems](custom_components/deye_ems) | Kod integracji / Integration source · **5.2.5** |
| [tests](tests) | Testy offline / Offline tests · **5.2.5** |
| [preview](preview) | Aktualny panel z danymi syntetycznymi / Current panel with synthetic data · **5.2.5** |
| [release-notes](release-notes) | Notatki bieżącego wydania / Current release notes · **5.2.5** |

Paczki ZIP i archiwum wersji są w [GitHub Releases](https://github.com/gaszu/deye-ems/releases). Published ZIPs and release history are available in [GitHub Releases](https://github.com/gaszu/deye-ems/releases). Pełny opis zmian / Full changelog: [5.2.5](release-notes/5.2.5.md).


## Licencja / License

**PL:** Deye EMS jest projektem open source, udostępnianym na licencji [MIT](LICENSE). Możesz korzystać z kodu, modyfikować go i rozpowszechniać zgodnie z jej warunkami, zachowując informację o prawach autorskich i treść licencji. Oprogramowanie jest udostępniane bez gwarancji.

**EN:** Deye EMS is open-source software released under the [MIT License](LICENSE). You may use, modify, and redistribute it under the MIT terms, retaining the copyright notice and license text. The software is provided without warranty.
