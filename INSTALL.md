# Instalacja i obsługa Deye EMS

Dla falownika 1F EMS używa łącznej mocy GRID i LOAD, także przy podłączeniu do L2 lub L3. Bilansowanie faz dotyczy tylko falownika 3F. Osobne pomiary CT L1–L3 dotyczą przyłącza 3F. Panel i kreator pomijają nieużywane pola fazowe i zachowują ich zapisane przypisania.

> Wszystkie zrzuty galerii pochodzą z bieżącego wydania 5.2.7 wyłącznie w kolorystyce Techniczny; dane syntetyczne. / All gallery screenshots show the current 5.2.7 release in the Technical palette with synthetic data.

W **Konfiguracja → Źródła danych → Wybierz profil** wybierz **YamBMS** lub przypisanie ręczne w trybie obserwacji. Sprawdź [cztery przypisania dla jednego magazynu](preview/screenshots/5.2.7/technical/kreator-yambms.png). W YamBMS są to czujniki z końcówkami `battery_soc` (%), `total_voltage` (V), `max_charge_current` (A) i `bms_blocking_charge` (liczba blokujących BMS). Prąd żądany i nastawa maksymalna falownika to inne wartości.

Licznik znalezionych encji potwierdza ich obecność w HA. Sprawdź też jednostki i aktualność. W **Pozostałych źródłach** są inne edytowalne przypisania. Zapis następuje po **Zapisz profil i przypisania**. Gdy HA wskaże błędne pole, popraw jego identyfikator. Przy braku potwierdzenia najpierw sprawdź zapisany stan. Porównaj wersję uruchomionego EMS i panelu z wersją pobraną przez HACS.

EMS sprawdza lokalne automatyzacje sterowania magazynem i TOU oraz wcześniejsze sterowniki EMHASS według wzorców nazw. W razie konfliktu sprawdź automatyzacje w HA. EMS nie wyłączy ich sam.

Po aktualizacji dla taryf wielostrefowych otwórz **Prognoza modelu → Plan do 07:00**. W G11 przejdź do **Harmonogram G11**: wypełnij sześć slotów, wybierz tryb i SoC, a w trybie ładowania opcjonalnie wpisz maksymalny prąd ładowania baterii z sieci w A, następnie zapisz. Puste pole Auto zachowuje wcześniejszą regulację. EMS stosuje limit aktywnego slotu do Max A Grid Charge. Obciążenie domu, przyłącze, BMS i falownik mogą obniżyć prąd poniżej wpisanego maksimum. PV i pozostałe taryfy bez zmian. Potwierdzenie odczytu pojawi się po uzgodnieniu Deye; w obserwacji włącz sterowanie, jeśli chcesz zastosować harmonogram. Dla taryf wielostrefowych sprawdź w Prognozie modelu bieżący odczyt i wyliczenia **Dziś** oraz **Noc · do 07:00**. Kliknij procent, aby przejść do historii. Przy osiągniętym dolnym progu SoC panel pokazuje próg używany przez EMS i aktualny pobór z sieci oraz strefę taryfy. W zapisanym harmonogramie G11 sprawdź zgodność sześciu odczytów TOU z harmonogramem i prąd z sieci w aktywnym slocie. Osiągnięcie celu aktywnego slotu G11 (nie celu planisty) kończy doładowanie z sieci przez nastawę 0 A. Sezony nie wpływają na zapisany harmonogram G11; wybrane źródło BMS ogranicza prąd również w G11. Jeżeli pomiar mocy z sieci lub strefa nie są potwierdzone, panel nie zastępuje ich prognozą. Jeśli pojawi się „Niepełna historia SoC w wyświetlanym okresie”, sprawdź w Recorder historię wybranego źródła SoC. Brak danych nie zmienia sterowania. Przy potwierdzonych historycznych 0 A oraz pomiarach ładowania z PV, historia pokazuje PV, a nie ładowanie z sieci. Pobór całego przyłącza CT jest opisany osobno i nie potwierdza ładowania magazynu. [Przykładowa noc](preview/screenshots/5.2.7/technical/plan.png).

W **Konfiguracja → Źródła danych** wybierz grupę. **Pokaż encje** rozwija identyfikatory. Kliknij wynik lub identyfikator, aby otworzyć historię. „Nie przypisano” oznacza puste pole. „Niedostępna” oznacza brak dostępu do stanu przypisanej encji.

W trybie **Obserwacja** wybierz grupę i [Edytuj encje](preview/screenshots/5.2.7/technical/edycja-encji.png). Każde pole możesz zastąpić bez zmiany profilu lub prefiksu. **Zmień przypisania** otwiera wszystkie pola, a **Wybierz profil** jedynie proponuje wartości. Wskaż istniejącą encję tej samej domeny. Puste pole usuwa przypisanie. Wybierz [Sprawdź zmiany](preview/screenshots/5.2.7/technical/potwierdzenie-encji.png). Zweryfikuj każdą parę identyfikatorów, szczególnie nastawy falownika i harmonogram TOU. Kliknij **Potwierdź i zapisz** albo **Wróć do edycji**. Po zapisie EMS sprawdza aktualne pomiary, plan i zabezpieczenia przed automatycznym włączeniem sterowania.

Jeśli w międzyczasie zmieniono przypisania w tej grupie, otwórz ją ponownie. W grupie **Odbiorniki** wybierz **Edytuj odbiorniki**, a następnie konkretny odbiornik. W kreatorze profilu odświeżanie pomiarów zachowuje stan rozwinięcia **Pozostałych źródeł** i wprowadzone identyfikatory.

Chwilowa niedostępność encji nie zmienia jej przypisania. Jeśli brakuje encji, a HA zna jej jednofazowy odpowiednik, komunikat wskaże możliwość potwierdzenia go w kreatorze. Prefiks Deye i profil baterii zmienisz przez **Wybierz profil** w trybie obserwacji. Ręcznie ustawione, niezależne pola pozostają edytowalne. Aby samodzielnie przypisać czujniki baterii, wybierz profil ręczny. W przypadku Solcast API wystarczy skonfigurować połączenie w **Fotowoltaika i Solcast**. Przy prognozie z HA wskaż własne encje z danymi szczegółowymi. Odbiorniki dodaje się osobno przez **Dodaj odbiornik**.

W **Sezonach** sprawdź bieżący okres i następny termin. **Zmień daty** otwiera ustawienia bazowe. W stałej sekcji **Korekta terminu na podstawie PV** sprawdź bazową i przyjętą datę oraz wynik oceny; poniżej znajduje się zawsze widoczna analiza danych PV.

W sekcji **Limity ładowania i parametry falownika** ustaw **Zimowy cel przy słabym PV (%)** i **Maksymalny cel ładowania z sieci (%)**. Zakres obu pól to 45–100%. Domyślne wartości wynoszą odpowiednio 75% i 95%. Kliknij **Zapisz** przy zmienionym polu. EMS respektuje niższy limit z sieci, ograniczenia falownika i BMS.

Po aktualizacji do 5.2.7 sprawdź **Konfiguracja → Magazyn energii**. Aktywne sterowanie może dostosować Battery Low SOC do zachowanej rezerwy. Przykładowo wcześniejsze 25% przy ustawionej rezerwie 30% oznacza nastawę 30%. Przed zmianą zachowaj dane do powrotu zgodnie z [instrukcją migracji](MIGRATION.md).

W **Prognozie modelu** kliknij godzinę na wykresie lub użyj strzałek w lewo i w prawo. Po lewej odczytasz moc w kW, po prawej SoC w procentach. Kreska oznacza brak prognozy. W **Diagnostyce → Plan wpisów TOU falownika** sprawdź oznaczenie godzin zimowych lub letnich według programu taryfy. Pierwszy wpis nie musi rozpoczynać się o północy. Rzeczywiste potwierdzenie odczytu falownika sprawdzisz w Diagnostyce.

Po aktualizacji otwórz **Sezony** i sprawdź terminy bazowe oraz datę po korekcie. Domyślny początek zimy to 15 listopada, a wiosny 15 lutego. Udział reguł zimowych może wynosić 100% także poza zimą kalendarzową. Wybierz wartość w panelu, aby otworzyć historię jej encji.

Sprawdź przypisanie mocy PV w W lub kW i moc instalacji w kWp. Recorder powinien gromadzić godzinowe średnie mocy PV. Do oceny potrzeba przynajmniej 21 pełnych dni z ustawionego okna pomiarów (domyślnie 42). Gdy brakuje dwóch kolejnych pełnych dni prognozy PV, analiza sezonowa proponuje korektę na podstawie samych pomiarów, najwyżej o 7 dni. Przy zgodnej prognozie i historii przesunięcie może wynieść do 21 dni. Zmiana udziału reguł zimowych jest stopniowa (zwykle 14 dni), także w okresie od października do marca. Godziny taryfy nie zależą od tej korekty. Po 04:00 czasu polskiego sprawdź datę analizy i liczbę pełnych dni. Kreska oznacza brak wyniku. W **Sezony → Retencja danych sezonowych** ustaw 21–42 dni pomiarów i 3–21 dni par prognoza–uzysk. Poniżej nastaw retencji widać liczbę i procent pełnych dobowych uzysków, zapisanych P50/P10 oraz dni, które mają oba rodzaje danych. Wykres analizy pokazuje uzysk i prognozy D−1; luki nie są zerami. Nie wykluczaj z Recorder encji **Sezony · dzienne archiwum PV** ani **Sezony · prognoza PV na jutro**. Archiwum zawiera cały przesuwający się zakres w najnowszym stanie, niezależnie od globalnej retencji 15–31 dni przy codziennych zapisach. Nie usuwaj celowo najnowszego rekordu encji; brak historii nie blokuje startu silnika. Zwykły Recorder usuwa starsze stany, nie EMS; zmiana retencji skraca albo rozszerza okno analizy bez ingerencji w resztę bazy.

Po ukończeniu kreatora nowej instalacji EMS automatycznie włącza sterowanie dopiero po uzupełnieniu niezbędnych parametrów, sprawdzeniu pomiarów i zabezpieczeń. Dla taryf wielostrefowych sprawdza również plan. W G11 najpierw uzupełnij i zapisz sześć slotów Harmonogramu G11; przed zapisem EMS jedynie odczytuje falownik. Górny komunikat wskazuje brakujące parametry lub pomiary. Ręczne zatrzymanie pozostaje w mocy. Aktualizacja zachowuje tryb istniejącej instalacji.

Menu boczne EMS zawiera odnośniki do sekcji. Na telefonie jest dostępne pod przyciskiem „Sekcje”.

Kafelki układu pod podsumowaniem pokazują moc i kierunek przepływu portu GRID, a w trybie Zero Export To CT także przyłącza. Odczyty faz są na tych samych kafelkach. Niebieski grupuje odczyty odbiorów. W motywach Techniczny i Royal komunikaty Info mają zielony akcent, nagłówek i treść. Ostrzeżenia pozostają żółto-bursztynowe, a błędy i blokady czerwone.

EMS używa wewnętrznego CT Deye (suma i wymagane fazy) do pomiaru portu GRID w obu trybach. Zewnętrzne CT jest wymagane tylko w Zero Export To CT, gdzie mierzy przyłącze. Zapisane niestandardowe przypisania pozostają w użyciu. EMS blokuje sterowanie bez wymaganych świeżych pomiarów. Alternatywne nazwy encji miernika portu przypisz ręcznie.

Instrukcja dla wydania [Deye EMS 5.2.7](https://github.com/gaszu/deye-ems/releases/tag/v5.2.7). Aktualizację kalendarza TAURON zainstaluj przed 31 grudnia 2026 r.; zapisane identyfikatory taryf i ustawienia pozostają bez zmian. Kalendarze TAURON z mechanizmem rocznym sprawdzają w tle zweryfikowane odnowienia. Gdy reguły pozostają identyczne, EMS pobiera same daty ważności automatycznie, bez zmiany nastaw, potwierdzenia umowy i restartu. W razie braku potwierdzenia panel ostrzega 45 dni przed wygaśnięciem. [Opis](TARIFFS.md#automatyczne-odnowienie-kalendarza-tauron).

Pomocnicze encje tabel i wykresów nie zajmują listy głównego urządzenia Deye EMS i są domyślnie ukryte. Główne pomiary, liczniki i nastawy pozostają widoczne. Historia wartości jest dostępna po kliknięciu ich w panelu. Widoczność pojedynczej encji możesz przywrócić w jej ustawieniach w HA.

Do instalacji użyj [najnowszego stabilnego wydania](https://github.com/gaszu/deye-ems/releases/latest). Przed konfiguracją sprawdź połączenie falownika przez mostek Modbus RS-485, przypisanie encji Home Assistant i zgodność profilu taryfy z umową.

## Wymagania

- **Home Assistant 2026.11.0 lub nowszy** i konto administratora.
- Obsługiwany hybrydowy falownik Deye i magazyn energii. Wybierz dokładny model jedno- lub trójfazowy albo skonfiguruj model własny. [Katalog modeli](custom_components/deye_ems/inverter_models.py)
- Fizyczny mostek **Modbus RS-485** podłączony do falownika, połączony z HA przez Wi-Fi lub przewodowy LAN. Preferowane oprogramowanie mostka to [ESPHome Deye Inverter od Lewa-Reka](https://github.com/Lewa-Reka/esphome-deye-inverter). Sprawdź dostępność aktualnych odczytów i zapisywalnych encji ładowania oraz TOU.
- Dane baterii z Deye, YamBMS lub ręcznie przypisanych encji. Przed włączeniem automatyki sprawdź SoC, napięcie i sygnały ograniczeń BMS wymagane dla profilu.
- Zastosowanie docelowe to polski system opustów. Nowa konfiguracja taryfy obsługuje TAURON Dystrybucja G11, G12, G12w i G13.

## Marketplace

[![Zainstaluj Deye EMS przez Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=gaszu&repository=deye-ems&category=integration)

1. Kliknij przycisk i wskaż instancję HA.
2. Jeżeli repozytorium nie jest jeszcze dodane, zaakceptuj dodanie go jako **Integracja**.
3. Zainstaluj [najnowsze stabilne wydanie](https://github.com/gaszu/deye-ems/releases/latest). Od 5.1.4 Marketplace pobiera dedykowany ZIP `deye-ems.zip` z pełną integracją, bez galerii i instrukcji; aktualizacja nadal wymaga restartu Core.
4. [Dodaj Deye EMS](https://my.home-assistant.io/redirect/config_flow_start/?domain=deye_ems) przez **Ustawienia → Urządzenia i usługi → Dodaj integrację**.

Alternatywnie w Marketplace użyj **Dodaj z linku** i adresu `https://github.com/gaszu/deye-ems`. Jeżeli integracja ma już wpis, [otwórz istniejącą konfigurację](https://my.home-assistant.io/redirect/integration/?domain=deye_ems); nie dodawaj drugiego wpisu. Po instalacji odśwież przeglądarkę. Panel administratora pojawia się w menu bocznym.

## Instalacja z ZIP

1. Pobierz [wersjonowaną paczkę `deye-ems-<wersja>.zip` z najnowszego wydania](https://github.com/gaszu/deye-ems/releases/latest). To paczka ręczna z katalogiem `custom_components/deye_ems`; nie myl jej z automatyczną paczką Marketplace `deye-ems.zip`, której pliki są bezpośrednio w głównym katalogu archiwum.
2. Rozpakuj i skopiuj cały katalog `custom_components/deye_ems` do `/config/custom_components/deye_ems` swojej instancji.
3. Uruchom HA ponownie i dodaj integrację.

## Gdzie znaleźć panel po instalacji

**Po dodaniu integracji panel Deye EMS znajdziesz na pasku bocznym Home Assistanta.** Wymagane jest konto administratora. Jeśli wpis jest ukryty, sprawdź opcję „Panel boczny” integracji oraz edycję własnego paska HA. Panel można też otworzyć pod adresem `/deye-ems` swojej instancji.

## Regulacja prądu i zakończenie ładowania

W potwierdzonej taryfie, w dozwolonych oknach od 21:00 do 07:00 i zimą w G13 od 13:00 do 16:00, EMS priorytetowo ładuje do celu SoC z dostępną mocą. W innych dozwolonych oknach zachowuje zwykły rozruch. Gdy nastawa jest dodatnia, Grid Charge jest włączone, odczyty pokazują ładowanie baterii i pobór na porcie GRID, a PV nadal nie pokrywa potrzeby planu, regulator wykorzystuje dostępny zapas. W tym stanie może zwiększyć nastawę co 120 s, także o 5 A. Zwykłe korekty przed potwierdzeniem ładowania mają rampę do 10 A i co najmniej 600 s między dodatnimi poleceniami. Maksymalny SoC, niedozwolone okno, stan BMS, utrata prawidłowych pomiarów lub nagły wzrost poboru mogą spowodować natychmiastową redukcję.

EMS zapisuje domyślne stany Grid Charge przy zapisie taryfy i zmianie sezonowej po weryfikacji warunków synchronizacji. Między tymi zmianami operator wybiera stan przełączników, a potwierdzone rozbieżności pojawiają się w górnym komunikacie i jego historii. Szczegóły poszczególnych slotów są widoczne obok planu taryfy. Gdy wystarczy przerwać doładowanie po osiągnięciu celu, prąd 0 A pozwala zachować uzbrojenie slotu. Przy ocenie efektu rozróżniaj wysłane polecenie, odczyt nastawy i rzeczywistą moc baterii.

## TOP BALANCE

W aktywnym EMS ustaw docelowy SoC jako liczbę całkowitą od 1 do 100% w zakresie akceptowanym przez falownik. Przycisk **Uruchom wyrównywanie** znajduje się po prawej stronie nagłówka **TOP BALANCE - Wyrównywanie ogniw**. Trzy pola wprowadzania są w grupie **Nastawy wyrównywania**. Tryb włącza Grid Charge w bieżącym slocie także przy drogiej taryfie i wykorzystuje dostępną moc w granicach aktualnych pomiarów i limitów instalacji.

Przed uruchomieniem sprawdź maksymalne napięcie TOP BALANCE, domyślnie 56 V, i wpisz prąd końcowy odpowiedni dla baterii. Przy osiągnięciu napięcia EMS wstrzymuje doładowanie z sieci do spadku odczytu. W Zero Export To Load i Zero Export To CT do zakończenia wystarcza potwierdzony spadek prądu, nawet poniżej celu SoC. Po spadku prądu poniżej zadanego progu albo po ręcznym zakończeniu EMS wraca do zwykłego planu. Jeśli doładowanie już trwa w dozwolonym slocie, SoC jest niższy od bieżącego celu zwykłego EMS i zabezpieczenia pozwalają, zachowuje dodatni prąd (w razie potrzeby ograniczony do bezpiecznej wartości) i zapisuje aktualny cel planu. W pozostałych przypadkach przywraca zapamiętane nastawy po potwierdzeniu 0 A. Przy zmianie slotu najpierw odtwarza nastawy poprzedniego. Po restarcie EMS zachowuje aktywną sesję i kontynuuje ją po potwierdzeniu bieżących pomiarów, nastaw i zabezpieczeń. Gdy nastąpiła zmiana slotu, przywraca nastawy poprzedniego i czeka na poprawny odczyt nowego slotu.

## Pierwsza konfiguracja

Samodzielny panel EMS domyślnie ma ciemne tło Royal. W Konfiguracja → Kolorystyka EMS można wybrać Techniczny, który przywraca poprzednie tło HA, niebieskie karty i zielone przyciski akcji. Żaden wybór nie zmienia motywu Home Assistanta ani otaczającego tła kart Lovelace.

Potwierdzenie modelu katalogowego ustawia jego moc na fazę w sekcji „Limity używane przez EMS”. Przy falowniku jednofazowym moc na fazę nie przekracza ustawionego limitu łącznego falownika.

Wybór fazy L1/L2/L3 pojawia się na ekranie potwierdzenia tylko dla falownika jednofazowego podłączonego do przyłącza trójfazowego.

W natywnym menu **Ustawienia → Urządzenia i usługi → Deye EMS → Konfiguruj** opcje integracji są na górze. Model i topologia falownika oraz **Parametry i bezpieczny SoC** są na końcu.

1. Wybierz model falownika z listy albo wybierz konfigurację własną i wpisz parametry falownika, w tym moc łączną i moc na fazę. Ustaw minimalny bezpieczny SoC, pojemność baterii, moc instalacji PV oraz osobne limity poboru z sieci.
2. Uzupełniaj lub zmieniaj konfigurację po wybraniu trybu **Obserwacja**. W tym trybie integracja pokazuje obliczenia bez zwykłego sterowania ładowaniem.
3. W **Konfiguruj → Encje pomiarowe i sterujące** sprawdź lub zastąp przykładowe przypisania. Każde wyjście musi wskazywać właściwą, istniejącą encję, a wyjścia muszą mieć unikalne przypisania.
4. Skonfiguruj źródło prognozy PV i ewentualne dodatkowe profile zużycia.
5. Wybierz operatora, taryfę oraz zegar zgodne z umową i licznikiem. Sprawdź podgląd, a następnie zatwierdź końcowy zapis. Silnik sam sprawdzi świeże pomiary, plan i zabezpieczenia przed włączeniem sterowania. Jeśli nie może go włączyć, pozostanie w obserwacji z podaną przyczyną. Zasady przejścia i powrotu: [MIGRATION.md](MIGRATION.md).

Ustaw limit importu całej instalacji w sekcji **Przyłącze sieciowe**. Limit fazowy służy do obliczeń falownika jednofazowego. W trybie Zero Export To CT bilans uwzględnia też odbiory pomiędzy portem GRID a licznikiem CT. Dobierz limity do przyłącza i osobno wpisz właściwe parametry falownika.

Wymagane pomiary obejmują SoC i napięcie baterii, GRID/LOAD zgodnie z wybraną liczbą faz, moc baterii oraz odczyt nastawy prądu ładowania. Profile YamBMS i ręczny zachowują wymagania limitu i blokady BMS. Pierwsze uruchomienie sterowania wymaga zgodnych trybów falownika i prawidłowych mapowań TOU. Szczegółowe warunki opisuje [SPECIFICATION.md](SPECIFICATION.md).

Dla wybranego falownika jednofazowego i profilu baterii „Deye” formularz źródeł może zaproponować istniejące w HA encje `sensor.<prefiks>_battery`, `switch.<prefiks>_time_of_use_<n>_charge_enable` oraz `sensor.<prefiks>_device_alarm` i `sensor.<prefiks>_device_fault`. Są to nazwy używane przez [Lewa-Reka dla baterii 1P](https://github.com/Lewa-Reka/esphome-deye-inverter/blob/v0.13.0/pv_inverter/packages/deye_hybrid_1p/battery.yaml), [ładowania w slotach 1P](https://github.com/Lewa-Reka/esphome-deye-inverter/blob/v0.13.0/pv_inverter/packages/deye_hybrid_1p/tou.yaml) i [alarmów falownika 1P](https://github.com/Lewa-Reka/esphome-deye-inverter/blob/v0.13.0/pv_inverter/packages/deye_hybrid_1p/device.yaml). Propozycja dotyczy tylko brakującego domyślnego przypisania; własne encje i puste wyłączenia pozostają zachowane. Samo otwarcie formularza lub aktualizacja nie zmienia zapisanych źródeł.

Źródłowy sterownik 1P może nie publikować bieżącego limitu ładowania BMS (CCL). Gdy encja CCL nie istnieje albo jej przypisanie jest świadomie wyłączone, profil „Deye” korzysta z pełnego maksymalnego prądu ładowania odczytanego z ustawień Deye. Jeśli CCL jest dostępny, jego niższa wartość dodatkowo ogranicza ładowanie. Błędny lub niedostępny odczyt istniejącej encji nie uruchamia przejścia na sam limit Deye, a CCL równy 0 A blokuje ładowanie. Profile YamBMS i ręczny nie korzystają z tego zastępstwa. Alarm i błąd baterii nadal wymagają poprawnych źródeł; prawidłowy model i sam odczyt SoC nie wystarczą do aktywacji.

W jednofazowym profilu Deye sensory `device_alarm` i `device_fault` opisują stan całego falownika. Tylko prawidłowy stan `OK` potwierdza brak problemu. Opis błędu, `Error`, `N/A`, brak lub niedostępność odczytu blokują sterowanie; wymagane pozostają także żywe pomiary i pozostałe zabezpieczenia EMS.

Recorder HA dostarcza do 42 dni statystyk godzinowych LOAD i liczników energii. Planer porównuje ostatni tydzień z wcześniejszą historią dla tych samych godzin i ogranicza wpływ korekty trendu. Przy braku wystarczających danych stosuje profil łączny lub plan zachowawczy, zależnie od jakości dostępnych danych. W trybie Zero Export To CT prognoza używa historii Deye Load Power, czyli łącznego zużycia domu w tym trybie.

## Solcast — konfiguracja w panelu

Jeżeli widzisz **Solcast jest skonfigurowany**, możesz od razu sprawdzić stan pobierania i datę prognozy. Do edycji służy **Zmień ustawienia Solcast → Edytuj połączenie**. „Z ostatniego pobrania” oznacza korzystanie z zapisanych danych. Jeśli źródłem są encje HA, osobne połączenie w EMS jest opcjonalne.

P10 to ostrożna prognoza (około 90% szans na co najmniej tę produkcję), P50 to typowa prognoza (około 50%). EMS wykorzystuje P10 do wyznaczania zapasu i oceny ryzyka niedoboru, a P50 do prognozy SoC i oceny pokrycia zużycia przez PV. Prognozy nie są gwarancją. [Znaczenie P10 i P50](GUIDE.md#co-oznaczają-p10-i-p50)

1. W [Solcast Toolkit](https://toolkit.solcast.com.au/) skonfiguruj konto i instalacje. Moc AC/DC, azymut, nachylenie i sprawność należą do konfiguracji usługi Solcast.
2. W panelu wybierz **Połącz z Solcast** lub **Ustawienia Solcast w EMS**, a następnie **Wpisz dane połączenia**. Dostępna jest również droga **Integracje → Deye EMS → Konfiguruj → Solcast — połączenie i ustawienia**. Jeżeli działa sterowanie, najpierw jawnie wybierz **Przejdź do obserwacji**.
3. Wpisz klucz API i identyfikatory `rooftop_resource_id` oddzielone przecinkami. Puste identyfikatory pozwalają spróbować wykrywania; jeśli API go nie obsługuje, wpisz je ręcznie.
4. Dobierz odstęp pobierania i limit konta. Każda instalacja wymaga osobnego zapytania, a wykrywanie oraz nieudane próby mogą również zużyć limit. Dwie instalacje odpytywane co 6 h oznaczają zwykle 8 zapytań na dobę, bez dodatkowych prób. Domyślny limit wynosi 10 na dobę UTC; dopasuj go do planu konta zgodnie z [dokumentacją Solcast](https://docs.solcast.com.au/docs/section/rooftop-sites-hobbyist).
5. Podaj znane wykorzystanie bieżącej doby. Jeśli jest nieznane, pozostaw pełny limit i poczekaj na następną dobę UTC. Wartość ta nie obniża istniejącego rejestru, lecz może go podnieść.
6. Dla prognozy całej instalacji pozostaw skalowanie 1:1. Moc kWp nie mnoży ponownie prognozy obliczonej dla instalacji w portalu. Mnożnik stały i 24 korekty godzinowe zmieniaj świadomie; w trybie profilu referencyjnego EMS domyślnie używa mocy paneli PV. Wpisz odrębną moc tylko wtedy, gdy wejściowa prognoza odpowiada innej mocy. Puste pole przywraca wartość domyślną.
7. Wybierz **Zapisz i włącz pobieranie API**. Zapis włącza klienta i kolejne pobrania mogą zużyć limit. Kreator zamknie się, a silnik sprawdzi warunki automatycznego wznowienia. Obserwuj wynik przy trybie pracy u góry panelu.

Otwarcie lub anulowanie kreatora, a także aktualizacja wersji, nie przełączają źródła. **Anuluj kreator** odrzuca niezapisany szkic. Po zapisie kreator zamyka się automatycznie; wynik sprawdzania pozostaje widoczny w panelu. Wyłączenie pobierania w panelu wymaga osobnego potwierdzenia i zachowuje klucz oraz kalibrację.

Zapisany klucz pozostaje ukryty; puste pole zachowuje dotychczasowy. Klucz wpisany w formularzu jest przechowywany nietrwale i czyszczony po zakończeniu lub zamknięciu. Panel statusu, plan, cache i diagnostyka nie udostępniają klucza.

### Import istniejącej konfiguracji

Wybierz **Importuj ustawienia z HA** i wskaż wpis `solcast_solar`. Import przenosi limit konta, wykluczenia i bieżące 24/48 współczynników. W kolejnym kroku wpisz klucz API Solcast bezpośrednio w formularzu Deye EMS. Kalibracja jest odczytywana z encji przypisanej do wybranej integracji przez rejestr HA, bez zależności od jej wyświetlanej nazwy.

Jest to snapshot, bez historii i dalszego samouczenia poprzedniego klienta. Kreator pokazuje zakres importu, a wymagający przeglądu import wymaga dodatkowego potwierdzenia. Brak kompletnych korekt zatrzymuje import. Dane pozostają szkicem aż do zapisu formularza. Korekty są stosowane wyłącznie do surowego API EMS; prognozy odczytywane z encji HA nie są korygowane ponownie.

Import nie zatrzymuje innej integracji. Przy zmianie klienta użytkownik osobno zarządza jej odpytywaniem, aby nie współdzielić nieświadomie limitu konta. EMS utrwala wykorzystanie przed HTTP; restart, import i zapis konfiguracji nie zerują licznika bieżącej doby.

## Dodatkowe źródła zużycia

W panelu użyj **Dodaj odbiornik**, podaj nazwę, licznik energii Wh/kWh i opcjonalną moc W/kW. **Edytuj** zmienia konfigurację, **Usuń** usuwa kanał, a ON/OFF zachowuje jego dane i identyfikator. Zmiany wymagają obserwacji. Zapis zmienionych opcji uruchamia sprawdzenie warunków wznowienia; wynik jest widoczny u góry panelu.

W trybie Zero Export To Load dodawaj odbiorniki ujęte w pomiarze wyjścia LOAD. W trybie Zero Export To CT możesz dodać również odbiorniki między portem GRID a licznikiem CT, jeśli ich moc jest już ujęta w bilansie. EMS aktualizuje prognozę wraz z historią i oddziela prognozę odbiornika od prognozy reszty domu, aby nie doliczać jego energii podwójnie. Przełącznik kanału zmienia modelowanie. Chwilowy limit importu nadal wynika z bieżących pomiarów.

## Wygląd panelu

EMS korzysta z tego samego układu we wszystkich ośmiu sekcjach. W Konfiguracji w sekcji Kolorystyka EMS wybierz Techniczny lub Royal i zapisz. Wybór pozostaje po restarcie i nie zatrzymuje sterowania; godło GASZU pozostaje bez zmian.

## Drobne zmiany wyglądu bez restartu

Po jednorazowej instalacji 3.2.7 i restarcie Core zwykła paczka EMS dostarcza domyślny arkusz wyglądu. Po instalacji przyszłej zmiany dotyczącej wyłącznie CSS odśwież przeglądarkę. Panel pobierze zmieniony arkusz z integracji. Nie potrzeba dodatkowej paczki ani katalogu `www`.

Jeśli używasz własnego pliku `www/deye-ems/appearance.css`, jego reguły mają pierwszeństwo. Aktualizacja EMS nie zapisuje niczego w `www`. Żeby wrócić do stylu dostarczanego przez integrację, zmień nazwę własnego pliku i odśwież przeglądarkę. Przykładowy plik pozostaje dostępny w opcjonalnym ZIP-ie wyglądu.

## Aktualizacja integracji i zakończenie pracy

Zaktualizuj przez Marketplace albo podmień katalog integracji z ZIP i wykonaj wymagany restart HA. Zachowaj wpis konfiguracji i magazyn runtime, aby zachować ustawienia, cache oraz rejestr prób. Sama aktualizacja nie wybiera nowego źródła Solcast.

Przed usunięciem integracji jawnie wybierz obserwację i sprawdź odczyty urządzenia. Gdy EMS nadal ma wyłączną kontrolę, po przejściu z trybu Sterowanie do trybu Obserwacja EMS próbuje wyłączyć ładowanie z sieci i ustawić 0 A. Samo wyładowanie kodu nie wysyła poleceń sprzętowych; ostatnie ustawienia mogą pozostać w urządzeniu.

[Przewodnik użytkownika](GUIDE.md) · [Specyfikacja](SPECIFICATION.md) · [Przejście i powrót](MIGRATION.md) · [Testy](VALIDATION.md)

## Panel boczny

W ustawieniach integracji wybierz **Deye EMS → Konfiguruj → Panel boczny → Pokaż Deye EMS w panelu bocznym** i zapisz. Zmiana jest dostępna także przy aktywnym sterowaniu; nie przeładowuje sterownika ani nie zmienia jego trybu. Jest zapisana oddzielnie od ustawień energetycznych.

Panel jest dostępny tylko administratorom. Bezpośredni adres to `/deye-ems` na Twojej instancji, także przy wyłączonej widoczności wpisu. Jeżeli osobisty profil HA ukrywa tę pozycję, przywróć ją również w edycji menu bocznego. Samo pobranie plików z HACS wymaga restartu HA i dodania integracji w Urządzenia i usługi.

## Blokada włączenia sterowania: tryby falownika

W zakładce **Taryfa → Oszczędność na G13** wskaż narastający licznik poboru z sieci zapisany przez Recorder. Wpisz sumę ceny energii i opłat zmiennych brutto w każdej strefie, a koszt przeliczy się automatycznie. Przy kolejnym otwarciu zakładki i po każdej pełnej godzinie panel korzysta z zapisanego licznika i stawek dla bieżącego roku. Przycisk **Odśwież wynik** pozwala powtórzyć odczyt. Wyniki w złotych i procentach pojawią się po prawej stronie formularza, a na wąskim ekranie pod nim. Po udanym przeliczeniu przeglądarka zapamiętuje licznik dla tej instancji HA i zwija pole wyboru. Użyj przycisku **Zmień encję**, aby wskazać inny licznik. Po przeliczeniu panel zwija też stawki. Przycisk **Zmień stawki** otwiera edycję z osobnym wierszem dla każdej taryfy. Po odświeżeniu strony pola nadal są zwinięte, a przeglądarka pamięta ostatnie użyte stawki dla danego roku. Porównanie stosuje stawki za energię pobraną po wyczerpaniu wirtualnego magazynu w systemie opustów.

W TAURON G12, G12w lub G13 otwórz **Prognoza modelu → Plan do 07:00**. Kafelek **Rezerwa na szczyt** pokazuje planowany próg SoC w tanim slocie. Do zapisu progu EMS używa przypisanych, zapisywalnych encji SoC sześciu slotów TOU.

Przed aktywacją EMS sprawdza odczyty encji wybranych w **Konfiguruj → Źródła**:

| Źródło | Wymagany stan HA |
|---|---|
| Time of Use | `on` |
| Energy Management Priority | `Load First` |
| System Work Mode | `Zero Export To Load` lub `Zero Export To CT`, zgodnie z wybraną topologią |

W **Konfiguracja → Pomiar i sterowanie** przejdź do obserwacji, wybierz tryb i zapisz. Do zmiany w obu kierunkach przypisz zapisywalną encję `select` Deye **System Work Mode**. EMS zachowuje dotychczasowy układ pomiarowy, jeśli encja nie zgłosi żądanego trybu. Przed włączeniem sterowania sprawdź przypisanie pomiarów dla wybranego układu.

Nazwy encji na innej instancji mogą być inne — przypisz jej właściwe encje. Brak encji, stan `unavailable` albo `restored` również blokują aktywację. Przed aktywacją sprawdź stan TOU oraz priorytet zarządzania energią w Deye.

Panel wskazuje brakujące lub niezgodne odczyty potrzebne do aktywacji.

## Prefiks encji Deye

Prefiks można wpisać przy dodawaniu integracji lub w **Deye EMS → Konfiguruj → Prefiks encji Deye**. Wpisz część nazwy bez domeny, np. `deye_dom_`. Daje to m.in. `sensor.deye_dom_load_power`, `select.deye_dom_system_work_mode` oraz `number.deye_dom_maximum_battery_grid_charge_current`. Końcowe podkreślenie jest uzupełniane automatycznie.

Panel sam przechodzi do obserwacji przy rozpoczęciu zmiany przypisań. Kreator w istniejącej integracji pokazuje znalezione i brakujące encje, a następnie pełny formularz przypisań do sprawdzenia i ręcznej korekty. Zapis formularza sprawdza istnienie i domenę każdej encji oraz wskazuje błędne pola. Dopiero poprawny zapis zapisuje przypisania i ewentualnie wybrany profil oraz prefiks. Anulowanie nie zmienia konfiguracji. Prefiks dotyczy wyłącznie encji falownika Deye: nie przepisuje nazw BMS, Solcast ani odbiorników. Prefiks pomaga dobrać nazwy; nie zmienia trybu fizycznego falownika ani nie dodaje obsługi Zero Export To CT. Po końcowym zapisie kreatora silnik sprawdza warunki automatycznego wznowienia; anulowanie przywraca poprzedni aktywny tryb tylko po kontroli bezpieczeństwa; ręczny STOP nie jest odwoływany.

## Dom pod LOAD, CWU między GRID a CT

W obserwacji wybierz **Konfiguruj → Topologia i moc falownika → Dom pod LOAD i odbiory między GRID a CT**. Wpisz moc znamionową urządzenia (np.10kW) i wspólny limit modelu (np.10kW); limit obejmuje cały falownik, a nie osobno LOAD i port GRID. To parametry obliczeń, nie zapis ograniczenia mocy do urządzenia. Ograniczenia fizyczne zapewnia konfiguracja i znamionowa moc falownika.

W **Źródłach** przypisz niezależne pomiary CT przy przyłączu i portu GRID falownika: suma oraz L1/L2/L3. Dodatni znak CT oznacza import z sieci, dodatni znak GRID — dopływ do falownika. Dla standardowych nazw CT są to `external_ct_power` i `external_ct_l1_power`/`external_ct_l2_power`/`external_ct_l3_power` z prefiksem Deye. Jako pomiar LOAD przypisz Deye Load Power i jego fazy. W tym trybie te odczyty obejmują cały dom.

Moc odbiorów między CT a GRID = CT − GRID. Przykład: CT0W i GRID−2000W oznaczają2kW zasilania odbiorów przed falownikiem przy zerowej wymianie z siecią. Deye Load Power zawiera już tę moc. EMS odejmuje różnicę CT − GRID od odczytu Deye, żeby oszacować moc wyjścia LOAD/UPS. Historia prognozy korzysta z godzinowych średnich Deye Load Power.

Do bilansu EMS potrzebuje świeżych, spójnych pomiarów CT i portu GRID, z poprawnymi jednostkami, znakami i wartościami poszczególnych faz. Wspólny budżet mocy falownika obejmuje sumę faz oraz odbiorniki uwzględnione w bilansie. W układzie trójfazowym Zero Export To CT chwilowe rozbieżności faz z osobnych, świeżych i wewnętrznie spójnych raportów o poprawnych sumach nie przerywają doładowania. Diagnostyka wskazuje odstęp czasowy i obie sumy; sprawdź przypisania, jeżeli podobny problem występuje także przy odczytach z tej samej chwili. Błędne sumy, zbyt stare raporty, nieprawidłowa orientacja CT i faktyczne przekroczenia limitów nadal blokują lub ograniczają ładowanie. Regulator sprawdza zapas przyłącza i odczyty GRID przed zwiększeniem prądu. Tryb falownika **Zero Export To CT** możesz ustawić z panelu EMS w obserwacji.

Zmiana topologii lub przypisań unieważnia stary plan i cache celu. Zapis kreatora lub zmienionych opcji, także selektora trybu Zero Export To Load lub Zero Export To CT w panelu, może wznowić sterowanie dopiero po ponownym sprawdzeniu warunków. Panel pokazuje osobno sieć mierzoną na CT, łączny pobór domu, oszacowaną moc wyjścia LOAD, odbiory przed falownikiem i port GRID. Sekcja pomiarów pod podsumowaniem nosi nazwę zapisanego trybu, **Zero Export To Load** lub **Zero Export To CT**, i wyjaśnia znaczenie odczytów. W trybie Zero Export To Load odbiory między GRID a CT są nieobliczane. Nieaktualny lub niezgodny odczyt jest oznaczony jako brak danych. Testy offline nie potwierdzają kierunków rzeczywistych czujników ani reakcji sprzętu.

## Taryfa TAURON i automatyczny start po zapisie

Sekcja **Konfiguracja → Taryfa energii** pokazuje ostatnią zapisaną taryfę odczytaną z Home Assistanta oraz bieżący wybór w kreatorze. Zapisana wartość odświeża się po odczycie konfiguracji z HA.

1. Otwórz **Wybierz taryfę TAURON** lub **Zmień taryfę**, jeżeli taryfa została już potwierdzona. W panelu EMS tryb obserwacji jest włączany automatycznie przy otwarciu kreatora.
2. Operator jest stały: **TAURON Dystrybucja**. Wybierz zgodną z umową taryfę **G11, G13, G12w albo G12**. Nowego profilu innego operatora obecnie nie można wybrać; istniejąca obca lub własna konfiguracja nie jest automatycznie zastępowana.
3. Potwierdź zegar licznika. **Czas lokalny** uwzględnia zmianę lato/zima; **stały CET** pozostaje czasem zimowym. Nie dobieraj tego ustawienia na podstawie pory roku. Ustal je dla swojego układu pomiarowego. Zegary HA i falownika muszą być prawidłowe.
4. Sprawdź podgląd dni roboczych, wolnych, sezonu i godzin. Zaznacz potwierdzenie zgodności z umową i wybierz **Zapisz potwierdzoną taryfę**. Anulowanie odrzuca szkic, a zmiana konfiguracji w tle unieważnia stary podgląd.
5. Kreator zamknie się sam. Silnik HA oczekuje na nową konfigurację, pomiary i obliczenia, a następnie używa zwykłych zabezpieczeń aktywacji. Poprawny plan zachowawczy może być użyty jawnie bez udawania pełnej prognozy. Oczekiwanie i przyczyny blokady pozostają widoczne; przeglądarka nie musi być otwarta.
6. Przycisk **Zatrzymaj i obserwuj** u góry panelu anuluje oczekujący start, również gdy bieżący tryb nadal jest obserwacją. Zapis źródeł, modelu i Solcast podlega tej samej zasadzie; samo zamknięcie albo anulowanie bez zapisu nie aktywuje EMS.

Sprawdzanie po zapisie obejmuje wszystkie zmienione opcje wpisu integracji, także odbiorniki i parametry panelu. Motyw i widoczność menu bocznego są osobne: ich zapis, odczyty katalogu, podgląd, anulowanie oraz ręczny STOP nie inicjują automatycznej aktywacji.

Przy przeładowaniu aktywnej konfiguracji silnik zapisuje tryb obserwacji, zachowując program TOU i bieżący limit prądu. Nowy silnik sprawdza aktualne pomiary i plan przed aktywacją.

Tabela taryfy rozdziela zgodę strefy, cel doładowania, stałą rezerwę i projekcję SoC. Projekcja bieżącego przedziału zaczyna się od podanej chwili. Wartości minione lub nieznane nie otrzymują sztucznego 0%. Sześć wpisów TOU ma stałe godziny sezonowego szablonu. W G13 EMS zachowuje jednakowe godziny sterowania każdego dnia danego sezonu. W G12w weekend lub święto może oznaczać tanią strefę przez całą dobę. Panel pokazuje to dla dziś i jutra, gdy kalendarz jest potwierdzony. Podział nie tworzy nowych stref OSD ani sześciu nowych terminów celu. Dla cyklicznego szablonu lub stałego CET lokalna doba może pokazywać fragmenty jednego wpisu po obu stronach północy. Godziny i fragmenty pochodzą z backendu. Po instalacji osobno sprawdź przyjęcie programu i rzeczywiste odczyty godzin oraz flag; sam podgląd ich nie potwierdza. [Źródła i warunki taryf](TARIFFS.md).

## Sprawdzanie aktualizacji

EMS sprawdza najnowsze stabilne wydanie po uruchomieniu HA (około 30 s później), następnie co godzinę. Własna encja **Deye EMS — Nowe wydanie** przekazuje wynik do natywnej listy aktualizacji Home Assistanta bez funkcji instalowania. Sprawdzenie działa także po zamknięciu panelu i nie zależy od pracy regulatora. **Sprawdź aktualizacje** pozwala wywołać je wcześniej, z co najmniej 60 s przerwy i obsługą limitów GitHub.

Marketplace ma odrębną listę wersji: repozytoria dodane z linku zwykle co 48 h, katalog co 6 h. Gdy administrator otworzy panel EMS i jest potwierdzone nowe wydanie, panel może sam odświeżyć metadane wyłącznie naszego repozytorium przez oficjalny protokół sklepu. Żądania są deduplikowane, mają ograniczone ponowienia i nie instalują plików. Brak uprawnień lub niedostępność sklepu nie blokuje sterowania. Przy zamkniętym panelu ten etap czeka na jego otwarcie; własna encja update nadal powiadamia o wydaniu. Starsza wersja EMS wymaga jednorazowego zainstalowania 2.1.0, aby uzyskać ten mechanizm.

**Otwórz Marketplace** prowadzi do sklepu bieżącej instancji. Instalacja pozostaje jawną czynnością użytkownika. Przed nią zachowaj kopię ustawień bez danych dostępu i poprzednie wydanie. Zachowaj istniejący tryb przy zwykłej aktualizacji; jeśli przechodzisz do obserwacji w celu zmiany konfiguracji, potwierdź odczyty wyłączenia doładowania. Po instalacji sprawdź konfigurację, wykonaj wymagany restart i zweryfikuj pomiary, ustawienia i plan przed wznowieniem dotychczasowego trybu.

Przycisk **Odśwież interfejs** pobiera nowszą wersję otwartej karty; przy niezapisanych formularzach jest zablokowany. Nie zastępuje restartu backendu. Samo sprawdzanie wersji nie zmienia trybu EMS i nie uruchamia restartu ani instalacji.

## Automatyczna moc ładowania

Nie wpisuje się już „Modelowego limitu ładowania”. Prognoza korzysta z ogólnego limitu prądu Deye, BMS, napięcia baterii i mocy falownika, ze wspólnym budżetem dla PV i sieci. Dla sieci obowiązują nastawa Deye 1:1, zakres nastawy GRID i dostępna moc. EMS nie odejmuje sztucznych marginesów od ustawionych limitów. Przypisania niezależnego limitu Deye i sterowanej nastawy GRID pozostają rozdzielone. Dawna encja modelowego limitu jest wyłączana z zachowaniem historii; ustawienie modelowego rozładowania pozostaje osobne.

## Priorytet PV w bieżącym sterowaniu

Istniejące przypisania **battery_power** i natywnego **grid_power** oraz faz GRID służą do oszacowania nadwyżki lokalnej pomniejszającej potrzebę ładowania z sieci. Bateria ma znak minus podczas ładowania; port GRID ma znak plus przy dopływie do falownika. Nie przypisuj CT zamiast portu GRID ani jednej encji do obu pomiarów. Wymagane są niezależne, poprawne odczyty W do 30 s, rozbieżne czasowo najwyżej o 20 s. Brak poprawnych danych blokuje ładowanie sieciowe zamiast przyjmować PV równe zero.

Panel pokazuje zachowawczy szacunek nadwyżki i potrzebę doładowania po stronie baterii. Nie są to odczyty dokładnej produkcji PV ani AC importu. Pokrycie potrzeby przez PV może zatrzymać doładowanie bez osiągnięcia celu SoC; wznowienie respektuje odstęp właściwy dla bieżącego trybu oraz stabilizację pomiarów. Fizyczne ładowanie z PV pozostaje sterowane przez falownik.

## Redukcje ochronne i diagnostyka poleceń

Redukcja ochronna nie zwiększa wcześniejszego niższego żądania w reakcji na opóźnione echo HA. Dodatnie redukcje są zaokrąglane w dół do 5 A, z zachowaniem dopuszczalnej całkowitej nastawy 1–4 A, zaokrąglonej w dół przy limicie poniżej 5 A. Przyjęte powtórzenie tej samej redukcji nie rozpoczyna od nowa maksymalnego 30 s oczekiwania na odczyt. Jeżeli potrzebne jest surowsze zero, nie czeka ono na ten termin. Nie wymaga to zmiany firmware ani przypisań.

W osobnym panelu otwórz **Diagnostyka → Zapisy do falownika**. Sekcja tylko do odczytu pokazuje czas od uruchomienia, liczniki oraz pięć najnowszych prób; nie dodaje przycisków sterujących ani osobnych żądań przy renderowaniu.

W **Diagnostyce → Zatrzymania doładowania** zobaczysz stale widoczny wpis ostatniego zdarzenia wraz z przyczyną, wiekiem i statusem pomiarów. Wybierz **Historia zatrzymań**, aby otworzyć historię w HA. Pięć ostatnich zdarzeń pozostaje też w zapisie EMS po restarcie. **Czasy pomiarów przy zdarzeniu** pokazują znaczniki źródeł, wiek w chwili zdarzenia i status. Przyjęcie polecenia przez HA oraz późniejszy odczyt nastawy mają własne pola. Jeśli EMS wyłączył Grid Charge, wpis pokazuje działanie na przełączniku.

Pobrana diagnostyka udostępnia `data.command_diagnostics`: ostatnie 20 prób zmiany limitu prądu ładowania z sieci, liczniki wyników oraz oddzielne pominięcia i ostatni odczyt. Ten prywatny ślad jest przechowywany w RAM od bieżącego uruchomienia; po restarcie zaczyna się od nowa. Nie jest pełną ani odtworzoną wstecz historią instalacji. `accepted` oznacza przyjęcie wywołania usługi HA, a nie potwierdzenie nastawy przez urządzenie lub fizyczne ładowanie. Odczyt nastawy i pomiary mocy należy sprawdzać oddzielnie. Sam wykres encji HA może przedstawiać echo integracji źródłowej i nie dowodzi wykonania tylu zapisów Modbus. Nie publikuj eksportu diagnostyki zawierającego dane swojej instalacji.

## Rezerwa SoC i Battery Low SOC

Zmień rezerwę w panelu **Konfiguracja → Magazyn energii**, w parametrach integracji Home Assistanta lub w encji liczbowej rezerwy EMS. Dla rezerwy **30%** EMS ustawia w Deye **Battery Low SOC na 30%**. Dopuszczalne wartości uwzględniają zakres i krok encji falownika oraz maksymalną rezerwę EMS 90%. Domyślna rezerwa wynosi 40%. Formularz pierwszej instalacji korzysta z bieżącego odczytu progu.

W **Pomiar i sterowanie** przypisz encję zapisu progu, np. `number.deye_inverter_battery_low_soc`. EMS zapisuje nową rezerwę po zgodnym odczycie stanu encji w Home Assistant. Błąd usługi lub brak zgodnego odczytu zachowuje dotychczasową rezerwę. Zmiana jest wstrzymana podczas TOP BALANCE i przy konflikcie sterowników. Rezerwa nie może przekraczać maksymalnego celu ładowania. Aby potwierdzić przyjęcie wartości przez urządzenie, sprawdź próg także na samym falowniku.

Bieżący próg Deye wyznacza dolną granicę używaną w obliczeniach i TOU. Jeśli wynik ma część ułamkową, EMS zaokrągla go w górę do pełnego procenta. Utrata poprawnego odczytu blokuje zmianę rezerwy i aktywację. W trakcie pracy EMS utrzymuje poprzednią granicę, zeruje ładowanie z sieci i wyłącza zgodę na ładowanie z sieci w TOU.

Wybór trybu Zero Export To Load lub Zero Export To CT jest dostępny bezpośrednio w panelu w sekcji **Pomiar i sterowanie**. Selektor konfiguruje model EMS, a odczyt fizycznego trybu falownika jest pokazany oddzielnie. Zapis wymaga obserwacji i nie zmienia sam nastawy fizycznego trybu falownika. Zmienione opcje uruchamiają sprawdzanie warunków wznowienia; niezgodny tryb sprzętowy blokuje aktywację.

## Ryzyko i diagnostyka planu

W zakładce **Prognoza modelu** i w górnej belce EMS porównaj aktualną produkcję PV z prognozami P10 i P50 dla bieżącego półgodzinnego przedziału. Każda wartość otwiera historię własnej encji. Po zachodzie słońca wyświetla się informacja o nocy. Jeżeli plan po wcześniejszym niedoborze nadal przyjmuje zerową produkcję, zobaczysz to w **Prognozie modelu**. W razie braku odczytu sprawdź przypisanie łącznej mocy PV i źródło prognozy.

Panel pokazuje SoC w P10/P50 przed terminem oraz ewentualny niedobór energii w chronionym oknie. Silnik ocenia osiągalność każdego celu osobno, a panel rozróżnia cel planu i cel używany przez regulator. Podniesienie celu ochronnego na podstawie nieosiągalnego planu wymaga ryzyka wyczerpania rezerwy. Diagnostyka odbiornika podaje dostępne i wykorzystane godziny Recorder oraz zakres osobnego profilu. Problemy telemetrii podczas startu i w czasie pracy są rozróżniane.

Przy doborze osobnych profili zużycia każdy licznik jest sprawdzany osobno. Kanał z brakami pozostaje w zużyciu łącznym. Profile mogą korzystać tylko ze wspólnych godzin, w których ich łączne zużycie mieści się w pomiarze domu.

Widok Lovelace korzysta z natywnego paska i menu Home Assistant. W panelu EMS jego boczne menu prowadzi do sekcji. Pasek przycisków sterowania pozostaje widoczny przy przewijaniu.

Pasek HA pozostaje przy górnej krawędzi podczas przewijania. Przycisk menu steruje natywnym panelem bocznym Home Assistant.

## Deye EMS w natywnym pulpicie Home Assistant

1. W **Ustawienia → Pulpity → Zasoby** dodaj moduł JavaScript o adresie
   `/deye_ems_static/deye-ems-panel.js`. EMS aktualizuje numer wersji istniejącego zasobu modułu Lovelace zapisanego w interfejsie HA. W konfiguracji zasobów zarządzanej przez YAML ustaw wersję w adresie ręcznie.
2. Utwórz osobny pulpit administratora i wybierz układ widoku **Panel**.
3. Dodaj jedną kartę ręcznie, z konfiguracją `type: custom:deye-ems-dashboard-card`.

Lewy pasek, tytuł widoku i nawigację pulpitu renderuje Home Assistant. Wewnątrz
karty pozostają menu i styl GASZU Royal; otaczające tło pulpitu pozostaje własnością HA. Dostęp do sterowania wymaga
uprawnień administratora, tak jak w widoku samodzielnym.

Aby wyświetlić natywne zakładki u góry, w edytorze konfiguracji surowej pulpitu użyj wielu widoków:

```yaml
title: Deye EMS
views:
  - title: Przegląd
    path: przeglad
    type: panel
    cards:
      - type: custom:deye-ems-dashboard-card
  - title: Pomiary
    path: pomiary
    type: panel
    cards:
      - type: custom:deye-ems-dashboard-card
        section: meters
  - title: Prognoza
    path: prognoza
    type: panel
    cards:
      - type: custom:deye-ems-dashboard-card
        section: forecast
  - title: Ustawienia
    path: ustawienia
    type: panel
    cards:
      - type: custom:deye-ems-dashboard-card
        section: settings
```

### Otwieranie pulpitu z lewego menu

EMS rejestruje moduł karty, gdy HA zarządza zasobami Lovelace. Pozycja
„Deye EMS” w menu bocznym otwiera osobny panel pod adresem `/deye-ems`.
Jeśli chcesz użyć karty w swoim pulpicie, dodaj ją ręcznie. W pulpicie
zarządzanym przez YAML zarejestruj też moduł w konfiguracji zasobów.

Zapisana taryfa i stan sterowania są na środku szerokiego ekranu, a przycisk „Włącz sterowanie” / „Zatrzymaj i obserwuj” pozostaje po prawej stronie wspólnego paska pod natywnym nagłówkiem HA.

Przejście z bocznego menu przewija do górnej krawędzi sekcji, z odstępem pod paskiem sterowania.

Zapis nastawy liczbowej z okna integracji lub formularza parametrów HA uruchamia kontrolowane przejście w obserwację. Po przeładowaniu i sprawdzeniu pomiarów, planu i zabezpieczeń EMS może wznowić sterowanie. Ręczny STOP odwołuje oczekujące wznowienie. EMS zapisuje zamiar pracy oddzielnie od chwilowej obserwacji w czasie edycji. Po restarcie przerwanej edycji sprawdza ponownie odczyty i warunki uruchomienia; ręczny STOP i trwała blokada nie są obchodzone. Wyjście z sekcji edytora po potwierdzeniu odrzucenia niezapisanych zmian kończy sesję. Stara sesja przeglądarki nie może wstrzymać nowego silnika.

### Świeżość odczytów baterii i raporty ESPHome

Od wydania 2.12.6 profil **Deye** może nadal korzystać z ostatniego prawidłowego
napięcia baterii, gdy moc portu GRID i moc baterii mają świeże, zgodne czasowo
raporty z tego samego urządzenia ESPHome. Jeżeli SoC też jest starszy, EMS
uwzględnia go na tej podstawie, gdy pochodzi z tego samego urządzenia.
Regulator sprawdza te warunki w każdym cyklu. Zanik raportów potwierdzających
lub niedostępność encji kończy korzystanie ze starszego odczytu.

Po instalacji lub aktualizacji otwórz **Deye EMS → Diagnostyka pomiarów**.
Sprawdź przypisania napięcia, SoC, sumarycznej mocy portu GRID i mocy baterii.
W Zero Export To Load oraz Zero Export To CT pomiar portu GRID pochodzi
z wewnętrznego CT falownika. W Zero Export To CT osobna encja zewnętrznego CT
mierzy przyłącze. W kolumnie **Wynik kontroli** pozycja „Starszy odczyt
uwzględniony” oznacza, że EMS użył zachowanej wartości. Kolumna **Wiek przy
sprawdzeniu** nadal pokazuje jej rzeczywisty wiek.
[Przykład diagnostyki z danymi syntetycznymi](preview/screenshots/5.2.7/technical/diagnostyka-baterii.png)

#### Gdy brakuje nowych raportów mocy

Do korzystania ze starszego napięcia i SoC wystarcza aktualizacja EMS.
Poniższa konfiguracja ESPHome jest opcjonalna i dotyczy osobnego przypadku,
w którym same raporty mocy przestają odświeżać znacznik w HA.

Jeżeli moc baterii jest stabilna, porównaj `last_reported` encji w Home Assistant podczas kilku kolejnych cykli odpytywania falownika. Jeśli czas pozostaje bez zmian mimo kolejnych poprawnych odczytów Modbus, w konfiguracji ESPHome rozszerz istniejący sensor. Dla pakietu Lewa-Reka z identyfikatorem `battery_power` dodaj w lokalnym YAML:

```yaml
sensor:
  - id: !extend battery_power
    force_update: true
```

Jeśli plik ma już sekcję `sensor:`, dopisz do niej sam wpis listy. Sprawdź identyfikator w konfiguracji wynikowej ESPHome. Ustawienie przekazuje również ponowne odczyty o tej samej wartości. Każdy raport pochodzi z istniejącego sensora i zachowuje jego jednostkę, znak i przypisanie. Analogicznie sprawdź źródła mocy portu GRID, jeśli diagnostyka nadal sygnalizuje ich opóźnienie. Po aktualizacji firmware zweryfikuj, że `last_reported` przesuwa się również przy stałej wartości oraz że zmiana mocy trafia do HA w kolejnym cyklu. W razie utraty odczytów EMS nadal wymaga nowego raportu przed zwykłym doładowaniem z sieci.

[Opcje sensora ESPHome](https://esphome.io/components/sensor/#base-sensor-configuration) · [Rozszerzanie pakietów ESPHome](https://esphome.io/components/packages/)


### Pomiar produkcji PV

W źródłach sprawdź pole **Rzeczywista łączna moc PV (W lub kW)**. Domyślne przypisanie to `sensor.deye_inverter_pv_power`, z uwzględnieniem ustawionego prefiksu Deye. Jeśli używasz innej encji, wybierz pomiar całkowitej mocy odpowiadający zakresowi prognozy. Brak przypisania lub świeżego pomiaru uniemożliwia wykrycie nowego niedoboru.

Sprawdź, czy czas `last_reported` aktualizuje się również przy kolejnych odczytach 0 W. W ESPHome obowiązuje ta sama zasada przekazywania równych odczytów, którą opisano wyżej dla sensora mocy baterii.

Jeśli zapis ustawień zatrzyma się przed przeładowaniem, górne pole komunikatów pokaże przyczynę. Zapisane opcje mogą jeszcze oczekiwać na załadowanie.

Górne pole komunikatów informuje o wyłączonym Solar Sell. Ta opcja służy do eksportu nadwyżek PV i jest niezależna od aktywacji sterowania baterią. Kliknij pole, aby otworzyć historię encji.

Ostrzeżenie o wyłączonym Solar Sell pozostaje widoczne po przeładowaniu i restarcie integracji. Usuwa je potwierdzony odczyt włączonej opcji.

EMS sprawdza wszystkie sześć godzin TOU przed korektą i po niej. Brak odczytu, czas raportu z przyszłości lub nieprawidłowa kolejność godzin blokują doładowanie. Gdy stan encji „Komunikat silnika” przekroczyłby 255 znaków, EMS pokazuje skrót i zapisuje pełne teksty w atrybucie `komunikaty`. Panel pokazuje czas ostatniego stanu silnika, aktualizuje komunikaty bez ręcznego F5 i ponawia odczyt po utracie połączenia. W Narzędziach deweloperskich HA sprawdź stan i atrybuty encji. Strzałka w skrócie TOU prowadzi od odczytu do oczekiwanej godziny. Porównaj znaczniki czasu z zegarem HA. Po przywróceniu prawidłowych danych EMS ponownie ocenia warunki.

Podczas aktywnego sterowania EMS uzgadnia System Work Mode, Time of Use, Load First, zapisany próg Battery Low SOC oraz program TOU. Przed zapisem podstawowych ustawień czeka na odczyt 0 A i wyłączenie doładowania we wszystkich slotach. W górnym komunikacie sprawdzisz wartość odczytaną, oczekiwaną i potwierdzenie w Home Assistant. Tekst otwiera historię encji. Ostrzeżenie o godzinie startu slotu TOU znika po zgodnym odczycie z HA, także po przerwie w komunikacji. Każdy slot jest sprawdzany oddzielnie. Przycisk **×** ukrywa bieżący komunikat. Jeżeli ostrzeżenie wróci, porównaj historię encji godziny z zapisaną taryfą. Obserwacja pokazuje odczyty bez automatycznych zapisów.

Jeśli rozbieżność pojawi się podczas TOP BALANCE, panel pokazuje „Uzgadnianie ustawień falownika”. EMS zachowuje cel sesji i czeka na potwierdzenie nastaw przed wznowieniem ładowania. W tle dba o zgodność Grid Charge z taryfą w slotach poza bieżącą sesją, gdy pozwalają na to odczyty i warunki bezpieczeństwa.

Po odmowie ręcznego lub automatycznego startu górne pole komunikatów wskazuje niespełniony warunek konfiguracji, np. wyłączony Time of Use, brak mocy paneli PV albo nieprawidłowe przypisania zapisu.

Z menu bocznego otwórz osobny panel Deye EMS pod adresem `/deye-ems`. Pozycję zaznacza Home Assistant. Własną kartę EMS możesz dodać ręcznie na pulpicie.

Górne pole pokazuje kolejno aktywne blokady i błędy, ustawienia wymagające ręcznej reakcji oraz bieżącą pracę EMS. Liczba komunikatów zależy od stanu instalacji. Panel reaguje na zmiany encji EMS oraz pobiera stan awaryjnie co 3 sekundy. Jednorazowe komunikaty kończą się po 10 sekundach przy kolejnym odczycie. Niewczytana konfiguracja nadal wymaga ponownego zapisu lub przeładowania; potwierdzony nowy koordynator usuwa poprzedni błąd. Ustąpienie problemu pomiarów przenosi go do rozwijanej historii, bez F5. Zielony oznacza informację, pomarańczowy ostrzeżenie, a czerwony błąd lub blokadę. Kliknięcie pola otwiera historię encji komunikatów. Takie same kolory i etykiety są używane dla ostatniego zatrzymania oraz uzgodnienia nastaw; zakończenie ładowania po osiągnięciu celu SoC jest informacją, nie alarmem.

Górny pasek osobnego panelu EMS prowadzi do jego sekcji. Kliknięcie pokazuje treść wybranej sekcji na tej samej wysokości i z jednakowym odstępem od paska sterowania. Zakładka Konfiguracja od razu pokazuje ustawienia i szczegóły w środkowej części panelu. Zakładka Sezony pozwala zapisać osobną datę rozpoczęcia każdej pory roku. Początek zimy i wiosny wpływa na udział reguł zimowych w planie. Zapis dat nie zmienia godzin taryfy. Stan sterowania i wspólne pole komunikatów są widoczne w każdej sekcji.

Do nowej sesji TOP BALANCE przygotuj identyfikator encji rzeczywistego prądu w amperach dla każdego fizycznego modułu baterii. W sekcji **TOP BALANCE** wpisz jedną encję w polu **Nowa encja prądu** i wybierz **Dodaj i zapisz**. Powtórz dla pozostałych modułów. W tym samym kolorowym pasku każdej zapisanej encji dostępne są przyciski **Edytuj** i **Usuń**. Pole dodawania i edycji ma taki sam wygląd. Zapis obowiązuje po ponownym otwarciu panelu i restarcie HA.

### Przełączniki Grid Charge i obserwacja

- Ręczne przejście do obserwacji przekazuje dokładną odczytaną nastawę maksymalnego prądu Deye (w zakresie i kroku encji), bez zmieniania przełączników slotów.
- Zapisana taryfa wyznacza godziny TOU i dozwolone stany Grid Charge. Aktywny EMS przywraca je po ręcznej zmianie w Deye. W obserwacji możesz wprowadzać zmiany bez automatycznego przywracania.
- Gdy TOP BALANCE oddaje slot, przywraca stan Grid Charge właściwy dla zapisanej taryfy.

W obu trybach trójfazowych porównuj odczyt portu GRID z limitem sumarycznym. Katalogowa moc wyjściowa konwertera na fazę i przepust sieciowy do LOAD są osobnymi parametrami. W Zero Export To CT zewnętrzny CT mierzy przyłącze i obejmuje odbiory poza LOAD.

Komunikat o oczekiwaniu na zapas mocy oznacza, że sesja TOP BALANCE pozostaje aktywna i czeka na możliwość wznowienia ładowania.

Przy starcie TOP BALANCE starszy poprawny odczyt prądu modułu o dowolnej wartości jest dopuszczalny niezależnie od nastawy Deye. Do potwierdzenia ładowania potrzebne są świeże odczyty po potwierdzeniu ustawień TOP BALANCE i dodatniej nastawy. Jeżeli trwa dozwolone ładowanie według EMS, TOP BALANCE przejmuje bieżący, bezpieczny prąd lub najpierw ogranicza go do dostępnego limitu, bez przerwy na 0 A. Rozruch bez potwierdzonego ładowania i zmiana przełącznika Grid Charge nadal wymagają przygotowania przy 0 A. Próg końcowy jest sprawdzany na kolejnych świeżych pomiarach. Zatrzymanie ochronne (również przez brak aktualnego napięcia) nie kończy sesji: po bezpiecznym wznowieniu EMS ponownie potwierdza rzeczywiste ładowanie na poziomie progu lub wyżej. Dokładnie przy zadanym SoC może odtworzyć najwyżej poprzednią bezpieczną nastawę. Standardowa ważność napięcia baterii wynosi 240 s. Panel pokazuje napięcie i prąd do dwóch miejsc po przecinku, a pola limitu napięcia i prądu końcowego przyjmują nastawy z krokiem 0,01. W sekcji TOP BALANCE znajdziesz czas zakończenia, zapisany przed przywracaniem nastaw.

Po potwierdzeniu wszystkich pomiarów, SoC i BMS panel ukrywa zakończone ostrzeżenie rozruchowe. Problemy wykryte w trakcie pracy pozostają widoczne w diagnostyce. EMS odróżnia osiągnięcie celu planu od dojścia do maksymalnego SoC ładowania z sieci. Poprawny odczyt PV starszy niż 90 sekund pojawia się z datą i godziną jako ostatni pomiar. Nie zastępuje świeżego odczytu w obliczeniach.

W **Diagnostyka → Zatrzymania doładowania** wpis „Ostatnie zatrzymanie · historia” opisuje zdarzenie z podanego czasu. Gdy EMS nie potwierdzi zgodności trybów, zapisuje nazwę ustawienia, encję, odczyt i wymaganą wartość. Sekcja „Tryby falownika teraz” pokazuje osobno aktualny wynik kontroli Time of Use, priorytetu energii i trybu pracy. Brak świeżych danych nie oznacza potwierdzenia zgodności. Starsze wpisy mogą nie zawierać szczegółów.

### Letni podział PV

Ustaw poranny cel SoC i modelowy limit eksportu zgodny z instalacją. Pełny letni okres EMS w trybie aktywnym stosuje Load First i Solar Sell; nie wymusza sprzedaży z baterii. Zmiany ogólnej nastawy prądu mają zachowany pierwotny limit. Przed odinstalowaniem przejdź w obserwację i potwierdź przywrócenie pierwotnej nastawy. W prognozie i diagnostyce widoczny jest aktualny odczyt regulacji, niezależnie od modelu.

### Opcjonalny limit napięcia TOP BALANCE

Po aktualizacji zapis CVL pozostaje wyłączony. W trybie obserwacji otwórz TOP BALANCE → Limit napięcia BMS → Ustawienia. Zacznij od odczytu limitu falownika. Przed włączeniem zapisu sprawdź [wymagania wszystkich modułów](SPECIFICATION.md#top-balance). Przed odłączeniem urządzeń lub usunięciem integracji zakończ sesję i sprawdź potwierdzenie przywrócenia nastawy.
