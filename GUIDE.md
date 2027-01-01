# Deye EMS – przewodnik użytkownika / User guide

Wydanie / Release **5.2.7** · [Strona projektu / Project](README.md) · [Polski](#polski) · [English](#english)

## Polski

### 1. Do czego służy EMS?

EMS dobiera sposób wykorzystania magazynu energii do pogody, zużycia domu i taryfy. Na przykład zimą może doładować magazyn w tańszych godzinach, żeby dom zużył energię z baterii w droższych. Latem, gdy prognoza PV jest dobra, zostawia miejsce w magazynie na produkcję słoneczną i pozwala oddawać nadwyżkę PV do sieci.

To nie zastępuje zabezpieczeń BMS ani falownika. EMS zarządza ładowaniem w granicach ustawionych i dostępnych limitów. Jest przeznaczony przede wszystkim do instalacji rozliczanych w systemie opustów.

![Przepływ energii w EMS](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.7/preview/screenshots/5.2.7/technical/podsumowanie-pv.png)

### 2. Zanim zainstalujesz

Potrzebujesz działającego Home Assistant, hybrydowego falownika Deye, magazynu energii oraz mostka Modbus RS-485 (po Wi-Fi lub LAN), który przekazuje pomiary i umożliwia zapis ustawień falownika. Sprawdź najpierw, czy Home Assistant widzi aktualne pomiary i czy integracja falownika działa.

1. Otwórz Marketplace i zainstaluj Deye EMS. Możesz użyć [tego odnośnika](https://my.home-assistant.io/redirect/marketplace_repository/?owner=gaszu&repository=deye-ems&category=integration).
2. Uruchom ponownie **Home Assistant Core**.
3. W Ustawienia → Urządzenia i usługi dodaj integrację Deye EMS. Znajdziesz ją też w menu bocznym HA.
4. W Konfiguracji wybierz model falownika, taryfę, układ pomiarowy i źródła danych. Uzupełnij pojemność magazynu, rezerwę energii i rzeczywisty limit przyłącza.
5. Zweryfikuj odczyty i warunki uruchomienia. Jeśli brakuje ważnego parametru, EMS pokaże, co trzeba uzupełnić, i nie przejmie sterowania. W G11 najpierw zapisz sześć slotów harmonogramu.

[Jak zainstalować i skonfigurować EMS krok po kroku](INSTALL.md)

### 3. Wybierz właściwe źródła danych

W **Konfiguracja → Źródła danych** zobaczysz, które pomiary są dostępne. Wybierz profil Deye, YamBMS lub przypisanie ręczne. Jeśli korzystasz z YamBMS, wybierz pomiary całego magazynu, nie jednej baterii: SoC, napięcie, maksymalny prąd ładowania i blokadę ładowania.

- **SoC** to ilość energii pozostałej w magazynie, podana w procentach.
- **Zero Export To Load**: odbiory są za wyjściem LOAD falownika. Pomiar GRID służy do określenia poboru z sieci.
- **Zero Export To CT**: zewnętrzny licznik CT mierzy całe przyłącze, również odbiory poza LOAD. EMS musi wiedzieć, który układ masz w domu.
- Instalacja jednofazowa nie wymaga encji nieużywanych faz falownika. Wybierz prawidłowy model i podłączenie.

Nie podmieniaj pomiarów przypadkowo. Kliknij odczyt, aby zobaczyć jego historię. Jeśli encja jest niedostępna, sprawdź przede wszystkim komunikację z urządzeniem.

### 4. Jak korzystać z panelu

| Zakładka | Co w niej znajdziesz |
| --- | --- |
| Podsumowanie | Co teraz produkuje PV, ile pobiera dom, czy bateria się ładuje lub rozładowuje i ile energii zostało. |
| Układ instalacji | Szczegółowe pomiary domu, falownika, sieci i faz. |
| TOP BALANCE | Opcjonalne pełne ładowanie magazynu w celu wyrównania ogniw przez BMS. |
| Prognoza modelu | Plan do 07:00, historia dnia i prognoza dalszej pracy, przewidywane przepływy energii. |
| Taryfa | Strefy, stawki, porównanie taryf oraz symulacja oszczędności dzięki EMS. |
| Harmonogram G11 | Własny plan ładowania i rozładowania w sześciu slotach; widoczny tylko przy G11. |
| Sezony | Okres pracy i dostosowanie planu do produkcji PV. |
| Konfiguracja | Źródła danych, taryfa, magazyn, limity, prognoza, wygląd. |
| Diagnostyka | Co ogranicza lub blokuje sterowanie i dlaczego. |

Pasek na górze pokazuje taryfę oraz stan sterowania. W trybie **Obserwacja** EMS oblicza plan, ale nie zmienia ustawień falownika. Ręczne STOP jest respektowane także po restarcie. Zielone komunikaty informują o normalnej pracy, żółte ostrzegają o problemie, czerwone oznaczają błąd lub blokadę.

### 5. Taryfy i własny harmonogram G11

Dla G12, G12w i G13 EMS planuje ładowanie z uwzględnieniem stref taryfowych, produkcji PV, zużycia domu i sezonu. Nie musisz ręcznie zmieniać godzin przy każdym przejściu między zimą a latem.

G11 to taryfa całodobowa: EMS nie ma tańszych i droższych stref do wykorzystania. Dlatego w **Harmonogram G11** ustawiasz sześć slotów według własnych potrzeb. Pierwszy zaczyna się zawsze o 00:00. W każdym slocie określasz godzinę, cel lub rezerwę SoC i tryb: ładuj z sieci i utrzymuj poziom albo korzystaj z magazynu do ustawionej rezerwy. W slocie ładowania możesz też ograniczyć prąd z sieci.

Ustawiony prąd jest maksimum, nie obietnicą stałego prądu. EMS obniży go, gdy dom wykorzysta część dostępnej mocy, falownik ma niższy limit lub BMS ogranicza ładowanie. PV nie jest ograniczane przez wpisany limit prądu z sieci. W G11 harmonogram jest nadrzędny przez cały rok; plan sezonowy go nie nadpisuje.

![Harmonogram G11](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.7/preview/screenshots/5.2.7/technical/g11-harmonogram.png)

[Strefy taryfowe i zasady EMS](TARIFFS.md)

### 6. Prognoza PV i plan magazynu

W **Prognoza modelu** sprawdzisz przebieg SoC od północy do teraz i przewidywania na dalszy okres. „Co było” opiera się na pomiarach z historii; „Co dalej” to plan, który może się zmienić, gdy pojawią się nowe dane o pogodzie lub zużyciu domu. Plan dotyczy magazynu, nie łącznego poboru domu. Przy zapisanym w historii limicie ładowania z sieci 0 A i potwierdzonym ładowaniu z PV panel nie przypisuje ładowania do sieci. Pobór całego przyłącza w układzie CT jest pokazany osobno.

Wybierz dostępne źródło prognozy PV w Konfiguracji. Możesz użyć Solcast albo własnych encji z prognozami w Home Assistant. Bez prognozy EMS korzysta z dostępnych informacji i sygnalizuje ograniczenia planu.

#### Co oznaczają P10 i P50?

P10 to ostrożna prognoza: około 90% szans, że produkcja PV będzie co najmniej taka. P50 to typowy scenariusz: około 50% szans na co najmniej tę produkcję. Nie są to pomiary ani gwarancja produkcji. EMS bierze pod uwagę ostrożniejszą prognozę przy wyliczaniu potrzebnej rezerwy.

![Plan magazynu](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.7/preview/screenshots/5.2.7/technical/plan.png)

### 7. Jak sprawdzić oszczędności?

W zakładce **Taryfa** znajdują się dwa różne porównania:

- **Oszczędność na G13**: ten sam zarejestrowany pobór z sieci jest przeliczany według stawek G11, G12, G12w i G13. Pokazuje, ile kosztowałaby ta sama energia w innej taryfie.
- **Oszczędności dzięki EMS**: porównuje rzeczywisty pobór z sieci z symulacją własnego stałego TOU. Wpisz sześć slotów, zapisz parametry, wybierz daty Od i Do, kliknij Zastosuj i Oblicz oszczędności. Symulacja nie zmienia ustawień Deye. Porównanie bierze tylko pełne godziny z poprawnymi pomiarami i aktywnym sterowaniem EMS. Wynik pokazuje liczbę wybranych, uwzględnionych i pominiętych godzin wraz z powodami. Każdy ciągły okres zaczyna się od rzeczywistego poziomu magazynu.

Jeśli stałe TOU zostawiło mniej energii w magazynie niż EMS, uwzględniamy koszt uzupełnienia tej różnicy. Jeśli jest odwrotnie, koszt doliczamy do wariantu EMS. W ten sposób porównujemy oba warianty przy tej samej ilości energii na końcu. Wynik pokazuje rzeczywisty koszt, koszt symulacji, koszt wyrównania energii w każdym okresie i końcową różnicę. To szacunek, nie faktura.

Historia pochodzi z Recorder. Poziom magazynu bierzemy z rzeczywistej historii falownika Deye. Godziny bez wiarygodnych odczytów pomijamy. Nie musisz mieć osobnego licznika AmiPlus: EMS dobiera GRID albo CT zgodnie z konfiguracją. Jeżeli nie ma wystarczających danych, wynik podaje przyczynę zamiast wstawiać zero.

![Przykładowy wynik symulacji TOU](https://raw.githubusercontent.com/gaszu/deye-ems/v5.2.7/preview/screenshots/5.2.7/technical/symulacja-tou-wynik.png)

### 8. TOP BALANCE

TOP BALANCE umożliwia zaplanowanie pełnego ładowania magazynu w celu wyrównania ogniw. Ustaw zadaną wartość SoC, napięcie i warunek zakończenia odpowiedni dla swojej baterii. Zanim EMS rozpocznie doładowanie, sprawdzi pomiary i dopuszczalne limity. Może czekać na brakujący odczyt; komunikat mówi, na co czeka. Po zakończeniu wraca do normalnego planu.

Sam proces balansowania wykonuje BMS, nie EMS. Jeżeli korzystasz z opcjonalnej czasowej korekty CVL, zapamiętana nastawa BMS jest przywracana po zakończeniu. Nie zmieniaj limitów ochronnych ogniw na podstawie przykładowego zrzutu ekranu.

[TOP BALANCE – ustawienia i obsługa](INSTALL.md#top-balance)

### 9. Gdy coś nie działa

- **EMS jest w obserwacji:** sprawdź komunikat na górnym pasku i brakujące parametry w Konfiguracji. W G11 upewnij się, że zapisałeś kompletny harmonogram.
- **Magazyn ładuje się wolniej niż zadano:** sprawdź dostępny prąd i limit BMS, obciążenie domu oraz dostępne zasilanie z PV. Wpisana wartość jest maksimum.
- **Plan lub wynik porównania nie jest dostępny:** odczytaj powód pod wykresem lub przy przycisku obliczeń; sprawdź historię źródła w HA. Niepełna historia nie musi oznaczać problemu z bieżącym sterowaniem.
- **Po aktualizacji widzisz starą wersję:** zrestartuj Core i odśwież panel; sprawdź wersję integracji i interfejsu w Konfiguracji.
- **Istnieje konflikt sterowania:** sprawdź starsze automatyzacje TOU lub inne sterowniki. EMS nie wyłączy ich sam.

[Więcej informacji o konfiguracji](INSTALL.md) · [Zasady działania silnika i ograniczenia](SPECIFICATION.md) · [Zgłoś błąd](https://github.com/gaszu/deye-ems/issues)

## English

### Getting started

Deye EMS uses solar forecasts, household demand and tariff periods to plan charging and preserve an energy reserve. It runs locally in Home Assistant and respects the Deye inverter, service connection and BMS limits. It is primarily designed for Polish legacy net-metering installations.

Install via [Marketplace](https://my.home-assistant.io/redirect/marketplace_repository/?owner=gaszu&repository=deye-ems&category=integration), restart Home Assistant Core, add the integration and open **Deye EMS** in the sidebar. Configure the inverter model, tariff, service connection, metering layout, battery capacity, reserve and measurement sources. A working RS-485 Modbus bridge is required; active control also requires writable inverter charging entities. Start control only when the configuration is complete and the measurements and safety checks are confirmed. If something is missing, EMS stays in observation and explains what is needed.

### Using EMS

- **Overview:** live solar, house, grid and battery power, reserve and planned charge target.
- **System layout:** individual measurements and phases. Select Zero Export To Load if the loads are behind the inverter's LOAD output; select Zero Export To CT when an external CT measures the full utility connection.
- **Model forecast:** the battery's recorded history and predicted operation. P10 is a conservative forecast (about 90% chance of at least that output); P50 is typical (about 50%). Forecasts are not measurements or guarantees. The battery timeline is separate from total grid import. When the recorded grid-charge setting is 0 A and PV charging is confirmed, the battery history shows PV, not grid charging. Solcast or existing HA forecast entities can be used.
- **Tariffs:** compare the same measured grid imports under different tariffs or estimate what your own fixed TOU schedule would have cost compared with EMS.
- **G11 schedule:** flat-rate tariff, with six daily slots selected by the user; slot 1 starts at 00:00. Configure charging or discharge, SoC threshold and optional grid-current limit. The schedule takes priority over seasonal rules; hardware and BMS limits still apply.
- **Top balance:** request a maximum battery charge for balancing by the BMS. EMS checks the measurements and limits, displays what is pending and returns to regular operation when finished. It does not balance individual cells itself.
- **Settings and diagnostics:** select Deye or YamBMS measurements, limits, forecasts and appearance. Check the reason if control is blocked, measurements are missing, or available charge current is lower than requested. Observation mode forecasts without changing inverter settings. Manual stop remains authoritative.

### Energy costs

The tariff comparison uses the same recorded import profile for G11, G12, G12w and G13 rates. The TOU comparison estimates the difference between grid import costs under actual EMS operation and a user-defined static schedule. Save six hypothetical slots, choose the dates, apply them and calculate. This never changes physical TOU.

A fair comparison values the difference in stored energy at the end: if either variant finishes with less energy, the cost of replacing that energy is added to that variant. The result explains costs, reserves, replacement costs and the difference. Only complete hours with verified EMS control and reliable measurements are counted. The result lists included and excluded hours and reasons. Each continuous segment starts from actual Deye battery SoC and its closing energy reserve is valued separately. Hours without reliable SoC are excluded. EMS chooses the GRID/CT import boundary automatically. Missing data are reported, not invented. The result remains an estimate, not an electricity bill.

[Installation](INSTALL.md) · [Tariff and simulation details](TARIFFS.md) · [Engine specification](SPECIFICATION.md) · [Troubleshooting](INSTALL.md) · [Report an issue](https://github.com/gaszu/deye-ems/issues)

## Pliki projektu / Repository layout

| Ścieżka / Path | Zawartość / Contents |
| --- | --- |
| [custom_components/deye_ems](custom_components/deye_ems) | Kod integracji / Integration source · **5.2.7** |
| [tests](tests) | Testy offline / Offline tests · **5.2.7** |
| [preview](preview) | Podgląd panelu / Panel preview · **5.2.7** |
| [release-notes](release-notes) | Opis wydania / Release notes · **5.2.7** |

[Wydania / Releases](https://github.com/gaszu/deye-ems/releases) · [MIT License](LICENSE)
