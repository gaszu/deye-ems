# Aktualizacja, migracja i powrót do poprzedniej wersji

Dla falownika 1F EMS używa łącznej mocy GRID i LOAD, także przy podłączeniu do L2 lub L3. Bilansowanie faz dotyczy tylko falownika 3F. Osobne pomiary CT L1–L3 dotyczą przyłącza 3F. Panel i kreator pomijają nieużywane pola fazowe i zachowują ich zapisane przypisania.

## Aktualizacja do 5.2.6

Zmiana wyłącznie dokumentacji i numeru wydania. Marketplace pokazuje krótki opis, a pełny przewodnik użytkownika jest osobno. Sterowanie i porównanie kosztów z 5.2.5 pozostają bez zmian.

## Aktualizacja do 5.2.5

Porównanie EMS ze stałym TOU uwzględnia tylko pełne godziny z potwierdzonym sterowaniem i poprawnymi pomiarami. Pokazuje godziny pominięte oraz powody, a ciągłe okresy liczy oddzielnie z rzeczywistym SoC. Bez zmian nastaw i encji. Restart Core po aktualizacji.

## Aktualizacja do 5.2.4

Symulacja TOU pobiera początkowy i końcowy SoC z historii przypisanego falownika Deye. Jeśli dokładnych odczytów już nie ma, wykorzystuje dostępne statystyki tego samego sensora i oznacza je jako szacunek. Nie zmienia to źródła SoC używanego do sterowania. Po kliknięciu Oblicz oszczędności panel informuje o oczekiwaniu, zakończeniu lub konkretnej przyczynie przerwania. Zapisane sloty, limity, źródła i tryb bez migracji; restart Core po aktualizacji.

## Aktualizacja do 5.2.3

Porównanie EMS ze stałym TOU dolicza koszt uzupełnienia energii do wariantu, który kończy z mniejszym zapasem. Wynik pokazuje oddzielnie koszty, zapas, koszt wyrównania i oszczędność. Ujednolicono opis ładowania z PV w planie. Zapisane sloty, źródła, limity i tryb sterowania pozostają bez zmian. Po aktualizacji zrestartuj Core i odśwież panel. Powrót do 5.2.2 nie wymaga migracji.

## Aktualizacja do 5.2.2

Oba porównania kosztów dobierają pomiar poboru zgodnie z trybem Zero Export To Load albo Zero Export To CT. Własny licznik na przyłączu pozostaje opcjonalny. Nie trzeba zmieniać nastaw falownika ani przypisania istniejących źródeł.

## Aktualizacja do 5.2.1

Marketplace pobiera tylko pełną integrację z dedykowanej paczki deye-ems.zip, bez galerii. Instalacja ręczna z dotychczasowej wersjonowanej paczki nie zmienia się. Bez migracji encji i ustawień; restart Core nadal wymagany po aktualizacji. G11 bez zapisanego harmonogramu pozostaje w obserwacji aż do jego uzupełnienia. Wszystkie taryfy blokują start przy brakujących kluczowych parametrach.

## Aktualizacja do 5.1.3

Komunikaty G11 podają aktywny slot i jego cel; okres EMS znika przy zapisanym harmonogramie. Sterowanie G11 nie konsultuje sezonu, a limity BMS i falownika pozostają nadrzędne. Bez migracji nastaw i encji.

## Aktualizacja do 5.1.2

Zmiana wyłącznie opisu i etykiety maksymalnego prądu w harmonogramie G11. Bez migracji ustawień, encji i algorytmu regulatora.

## Aktualizacja do 5.1.1

Zapisany harmonogram G11 z 5.1.0 zachowuje godziny, tryby i SoC; brak prądu oznacza Auto. Nowe pole prądu ładowania z sieci działa tylko w slocie ładowania i nie zmienia globalnych limitów bezpieczeństwa. Przed powrotem do 5.1.0 wyczyść pola prądu (Auto) w slotach i zapisz harmonogram, ponieważ wcześniejszy schemat nie rozpoznaje nowego klucza.

## Aktualizacja do 5.1.0

G11 otrzymuje osobną zakładkę Harmonogram G11 / UPS. Istniejące instalacje zachowują poprzedni mechanizm do jawnego zapisu sześciu slotów. Zapis w aktywnym EMS korzysta z kontrolowanej pauzy i wznowienia; ręczny STOP nie jest obchodzony. Po wznowieniu EMS potwierdza zero, bezpiecznie uzgadnia godziny, progi SoC i Grid Charge oraz sprawdza wszystkie odczyty przed dodatnim prądem. Zmiana taryfy nie kasuje zapisanego harmonogramu, ale nie używa go poza G11. Pozostałe limity i encje bez migracji. Powrót do [wydania 5.0.6](https://github.com/gaszu/deye-ems/releases/tag/v5.0.6) przywraca starszą politykę G11; po powrocie sprawdź wpisy TOU przed uruchomieniem.

## Aktualizacja do 5.0.6

G11 uzgadnia wszystkie sześć slotów TOU z bieżącym celem lub rezerwą EMS, bez zmiany godzin, taryfy, przypisań i zapisanych limitów. Nowy dodatni prąd wymaga potwierdzenia aktualnej nastawy aktywnego slotu; pozostałe taryfy oraz TOP BALANCE zachowują dotychczasowe reguły. Powrót do [wydania 5.0.5](https://github.com/gaszu/deye-ems/releases/tag/v5.0.5) zachowuje konfigurację.

## Aktualizacja do 5.0.5

Regulator G11 kończy zwykłe doładowanie z sieci przy aktualnym celu SoC planisty, bez oczekiwania na kolejne kroki wygaszania. Wspólny regulator dopuszcza mniejszy krok redukcji podczas prawidłowego wygaszania. Konfiguracja, mapowania, nastawy TOU i pozostałe zasady taryf nie wymagają migracji. Powrót do [wydania 5.0.4](https://github.com/gaszu/deye-ems/releases/tag/v5.0.4) zachowuje konfigurację.

## Aktualizacja do 5.0.4

Zmiana dotyczy prezentacji Taryfy: wszystkie okresy pod wykresem pozostają widoczne, a informacja o brakach jednoznacznie dotyczy historii SoC. Nie wymaga migracji, nowych encji ani zmiany nastaw. Powrót do [wydania 5.0.3](https://github.com/gaszu/deye-ems/releases/tag/v5.0.3) zachowuje konfigurację.

## Aktualizacja do 5.0.3

Zmiana dotyczy wyłącznie kolorystyki interfejsu. Royal pozostaje domyślny po aktualizacji; w Konfiguracja → Kolorystyka EMS można wybrać Techniczny. Zapis zachowuje tryb silnika, dotychczasowe ustawienia i encje. Powrót do [wydania 5.0.2](https://github.com/gaszu/deye-ems/releases/tag/v5.0.2) nie zmienia konfiguracji energetycznej; starszy panel używa Royal.

## Aktualizacja do 5.0.2

EMS odróżnia zapisany zamiar aktywnego sterowania od chwilowej obserwacji podczas edycji. Ręczny STOP pozostaje nadrzędny. Jeżeli starsza instalacja była zapisana jako obserwacja bez informacji o zamiarze operatora, pozostaje w obserwacji; po sprawdzeniu warunków włącz sterowanie raz ręcznie. Od tej pory zamiar jest zachowywany po restarcie, a wznowienie wymaga zwykłej kontroli pomiarów, konfiguracji i własności sterowania. Nie zmieniaj nastaw falownika ani przypisań encji na potrzeby migracji. Powrót do [wydania 5.0.1](https://github.com/gaszu/deye-ems/releases/tag/v5.0.1) zachowuje dotychczasową konfigurację, ale starszy silnik nie korzysta z nowego zapisu zamiaru.

## Aktualizacja do 5.0.1

Zmiana dotyczy wyłącznie prezentacji faz w Układzie instalacji. Nie wymaga migracji, nowych encji ani zmiany nastaw. Powrót do [wydania 5.0.0](https://github.com/gaszu/deye-ems/releases/tag/v5.0.0) zachowuje konfigurację.

## Aktualizacja do 5.0.0

Wydanie 5.0.0 wprowadza wspólny znak GASZU, motyw GASZU Royal i żywy diagram przepływu energii dla obu topologii. Nie zmienia silnika, konfiguracji, przypisań encji ani ustawień. Do poprzedniej wersji można wrócić z [wydania 4.6.2](https://github.com/gaszu/deye-ems/releases/tag/v4.6.2).

## Aktualizacja do 4.6.2

Zmiana 4.6.2 nie migruje ustawień HA. Panel boczny przechowuje wyłącznie identyfikator ostatniej sekcji w sesji przeglądarki. Po F5 w tej samej karcie wraca do zapamiętanej sekcji.

Nie zmieniamy encji ani konfiguracji. Planista korzysta z istniejącej prognozy do 48 godzin i nie wymaga zwiększenia limitu zapytań Solcast. W Prognozie modelu sprawdź, do kiedy dostępne są dane i czy wszystkie cele pełnych okien są widoczne.

Dotychczasowe daty sezonów, decyzje, konfiguracja i encje zostają zachowane. Nowe archiwum dzienne PV odbuduje dostępne uzyski ze statystyk Recorder i dostępne bezsporne prognozy z historii. Nie wykluczaj encji dziennego archiwum ani wersji prognozy. Starsze brakujące prognozy nie są rekonstruowane. Domyślna retencja EMS to 42 dni pomiarów i 21 dni porównań; można ją zmienić w Sezonach. Nie zmieniamy globalnej retencji HA.


Aktualizacja nie uruchamia ponownego wykrywania baterii. Nowy edytor grup nie wymaga migracji przypisań. Po aktualizacji sprawdź wersję backendu i panelu, zanim wybierzesz **Edytuj encje**. Zachowaj kopię wcześniejszego katalogu i konfiguracji przed zmianą.

Kontrola konfliktów rozpoznaje też inne pojemności i taryfy w nazwach starszych sterowników EMS. Brak wcześniej zaobserwowanego sterownika wciąż wymaga ponownego potwierdzenia.

Przejście z 4.3.1 do 4.3.2 zachowuje identyfikatory taryf, potwierdzenie zegara, tryb, nastawy i przypisania. Profile TAURON G11, G12, G12w, G13 oraz wcześniej zapisane G12as i G13s są ważne do końca 2027 r.; nie trzeba ponownie przechodzić kreatora. Mechanizm rocznego odnowienia zachowuje ten sam identyfikator, reguły i potwierdzenie zegara, także po restarcie i bez dostępu do sieci (o ile dane zostały już zapisane). Nie migruje stawek ani konfiguracji instalacji.

Przejście z 4.2.14 do 4.3.0 zachowuje tryb, przypisania, cele, rezerwę i taryfę. Aby wrócić do [4.2.14](https://github.com/gaszu/deye-ems/releases/tag/v4.2.14), przywróć poprzedni katalog integracji z kopii, uruchom ponownie HA i sprawdź wersję panelu oraz tryb.

EMS używa wewnętrznego CT Deye (suma i wymagane fazy) do pomiaru portu GRID w obu trybach. Zewnętrzne CT jest wymagane tylko w Zero Export To CT, gdzie mierzy przyłącze. Zapisane niestandardowe przypisania pozostają w użyciu. EMS blokuje sterowanie bez wymaganych świeżych pomiarów. Jeżeli zmieniły się efektywne źródła, EMS przechodzi do obserwacji. Przed ponowną aktywacją sprawdź przypisania i bilans mocy.

Instrukcja dla wydania [Deye EMS 5.0.6](https://github.com/gaszu/deye-ems/releases/tag/v5.0.6). Wybierz niżej procedurę odpowiednią do tego, czy aktualizujesz istniejący Deye EMS, przechodzisz z innego sterownika, czy wracasz do poprzedniej wersji.

W 4.3.0 pozostają zapisane limity, rezerwa, tryb pracy, ręcznie dodane odbiorniki i ustawienia Solcast. Przed aktualizacją zachowaj kopię ustawień bez danych dostępu. Przy powrocie do 4.2.1 obniż zimowy cel do najwyżej 95%, jeśli wybrano więcej. Przed powrotem do 4.2.0 przywróć poprzedni maksymalny cel ładowania z sieci, jeśli wybrano powyżej 95%. Starsza wersja dopuszcza najwyżej 95%. Sprawdź plan i odczyty po zmianie.

Od 3.7.1 historia bieżącego P10 zaczyna się zapisywać po uruchomieniu integracji. Dotychczasowa encja P50 zachowuje swoją historię, a produkcja PV korzysta z już przypisanej encji.

Historia zatrzymań doładowania zaczyna się zapisywać po uruchomieniu wersji 3.4.0. Zdarzenia z wcześniejszych wydań pozostają w dotychczasowej historii Home Assistant.

Przed aktualizacją z 4.1.0 zanotuj rezerwę EMS, Battery Low SOC, stary bufor prognozy, przypisania i tryb sterowania. Zabezpiecz ustawienia bez danych dostępowych. W 4.2.0 aktywny EMS uzgadnia Battery Low SOC bezpośrednio z zapisaną rezerwą. Przy rezerwie 30% stary próg 25% może więc wzrosnąć do 30%. Wymagany jest zgodny zakres i krok encji. Zweryfikuj odczyt. Aktualizacja nie włącza ręcznie zatrzymanego silnika.

Przy uruchomieniu 4.3.0 integracja usuwa stare ustawienie bufora prognozy i jego własną encję liczbową. Usuwa też dawne trzy pola pompy. Jeżeli pompa była dodawana wyłącznie automatycznie, jej energia nadal jest w łącznym pomiarze domu. Aby analizować ją osobno, użyj **Dodaj odbiornik**. Ręcznie zapisane odbiorniki i ich stan włączenia zostają.

Trzy dawne domyślne identyfikatory prognozy są czyszczone tylko wtedy, gdy brakuje zarówno wpisu w rejestrze HA, jak i stanu encji. Sprawdź prognozę i plan po aktualizacji. Przy powrocie do starszych wersji przywróć potrzebne przypisania z kopii. W 4.1.0 ponownie obowiązuje odstęp od rezerwy. Sprawdź próg falownika i plan przed wznowieniem sterowania.

Po przejściu z 4.0.0 daty w **Sezonach** pozostają bazą. Korekty z historii PV są zapisane osobno. Sprawdź datę analizy i obie daty przejścia. Nie trzeba zmieniać mapowania, godzin, rezerwy ani trybu pracy. Nowe encje prognozy zaczną gromadzić historię po aktualizacji. Przy powrocie do 4.0.0 silnik korzysta z dat bazowych bez korekt PV. Po powrocie sprawdź ponownie plan i udział zimowy.

Zmiana 3.7.8 dotyczy nowych wpisów historii. Wcześniejszych uciętych komunikatów nie można odtworzyć z samego stanu encji.

Od 3.5.0 aktywny EMS przywraca zarządzane ustawienia Deye, w tym stany Grid Charge wynikające z wybranego profilu taryfowego. Przed aktualizacją sprawdź zapisany tryb falownika, taryfę, rezerwę i przypisania encji. Ręczne korekty wykonuj w obserwacji. Ostrzeżenie o godzinie startu slotu TOU znika po zgodnym odczycie z HA, także po przerwie w komunikacji. Każdy slot jest sprawdzany oddzielnie. Aktualizacja do 4.3.0 nie wymaga zmiany przypisań ani ponownego zapisu taryfy.

Od 3.6.0 EMS może szybciej zwiększyć nastawę podczas trwającego doładowania w dowolnym dozwolonym oknie. Korzysta z dotychczasowych limitów, przypisań i celów SoC.

Od 3.7.0 aktywna sesja TOP BALANCE zachowuje cel podczas automatycznej korekty trybu Deye lub godzin TOU. Po powrocie zgodnych odczytów wznawia ładowanie w tej samej sesji i potwierdza je ponownie pomiarem.

Wydanie 3.3.2 zapisuje czas potwierdzenia ładowania TOP BALANCE. Sesja zapisana we wcześniejszej wersji przejdzie ponownie przez przygotowanie i potwierdzenie ładowania. Po restarcie tego samego wydania potwierdzenie w bieżącym slocie pozostaje ważne.

Wydanie 3.3.0 zapisuje Battery Low SOC po ręcznej zmianie rezerwy EMS. Przed zmianą zanotuj obie wartości. Jeśli wracasz do poprzedniego wydania, sprawdź również bieżący próg w Deye i w razie potrzeby przywróć wcześniej zapisaną wartość.

Po aktualizacji aktywny EMS ze strefowym profilem TAURON obsługującym sterowanie użyje dotychczasowych przypisań TOU do zapisu rezerwy na szczyt. Sprawdź wartości w zakładce Taryfa i odczyty SoC slotów na falowniku.

W Zero Export To CT użyj encji Deye Load Power dla sumy i faz. Jeśli wcześniej przypisano osobny licznik tylko wyjścia LOAD/UPS, zmień przypisanie na łączny pomiar Deye. Po aktualizacji EMS przelicza plan i profil zużycia z poprawionego bilansu. Historia Deye Load Power obejmuje zakres pomiaru właściwy dla trybu używanego w danej godzinie.

Od wydania 2.8.0 świeżość pomiarów ESPHome wynika z raportów encji Home Assistant. Po aktualizacji zweryfikuj w **Diagnostyce pomiarów**, czy wymagane encje raportują wystarczająco często. Zapisane ustawienia źródeł i konfiguracja Solcast pozostają dostępne.

## Aktualizacja istniejącego Deye EMS

1. Zapisz prywatną kopię aktualnej konfiguracji, przypisań i trybu pracy. Kopię przeznaczoną do porównania przygotuj bez kluczy i danych dostępowych. Odtwarzalną kopię Home Assistant przechowuj prywatnie. Zachowaj paczkę obecnie używanego wydania oraz zapisane dane runtime.
2. Jeśli działa TOP BALANCE, zakończ sesję i poczekaj na potwierdzenie przywrócenia nastaw slotu.
3. Zaktualizuj przez Marketplace lub zainstaluj właściwą paczkę ZIP zgodnie z [instrukcją instalacji](INSTALL.md). Zachowaj istniejący wpis integracji, przypisania encji i magazyn runtime. Sam pobrany ZIP nie potwierdza załadowania nowego kodu.
4. Uruchom kontrolę konfiguracji Home Assistant. Po poprawnym wyniku wykonaj wymagany restart. Falownik może zachować ostatnie nastawy w czasie restartu.
5. W ustawieniach zaawansowanych panelu sprawdź wersję **Uruchomiona w HA** i odśwież kartę, aby załadować zgodną wersję panelu. Potwierdź zapisany tryb pracy, aktualność telemetrii, jakość planu, brak konfliktów oraz zachowane ustawienia i przypisania. Jeżeli EMS sygnalizuje blokadę, sprawdź jej przyczynę przed ręcznym wznowieniem.

Wydanie 2.7.0 przyspiesza ładowanie w zimowym oknie G13 13:00–16:00 i manualny start TOP BALANCE. Wydania 2.6.8 i 2.6.9 poprawiają przewijanie panelu. Wydanie 2.6.7 doprecyzowuje komunikat o wstrzymaniu doładowania przy braku zapasu mocy na przyłączu lub porcie GRID falownika. Wydanie 2.4.1 umożliwia wykorzystanie poprawnego profilu odbiornika, gdy inny licznik ma braki w historii. Harmonogram G13 nadal używa tych samych godzin sterowania każdego dnia sezonu. Po aktualizacji sprawdź zgodność wyświetlanego planu z potwierdzonym profilem i zegarem licznika. [Taryfy i zegar](TARIFFS.md)

## Przejście z innego EMS

1. Zapisz kopię konfiguracji dotychczasowego EMS. Spisz wszystkie automatyzacje, aplikacje i inne systemy zapisujące nastawy falownika, w tym mechanizmy automatycznego ponownego uruchamiania.
2. Dodaj Deye EMS w obserwacji. Sprawdź tryb Zero Export To Load lub Zero Export To CT, encje pomiarowe i zapisywalne, jednostki oraz znaki mocy, limity przyłącza i falownika, rezerwę, dane BMS i źródło prognozy. Zweryfikuj plan względem odczytów.
3. Przed końcowym zapisem, który może uzbroić automatyczne włączenie sterowania, zatrzymaj konkurujące regulatory. Deye EMS sprawdza znane konflikty i warunki startu. Zatrzymaj oczekujący start przyciskiem **Zatrzymaj i obserwuj**, jeśli przejęcie ma nastąpić później.
4. Po przejęciu sprawdź oddzielnie wyliczone żądanie, przyjęcie polecenia, odczyt nastawy i rzeczywisty przepływ energii. Jeśli wykryjesz konflikt, wstrzymaj przejęcie i ustal, który system zapisuje nastawy.

Przed usunięciem starych automatyzacji lub helperów sprawdź ich zależności. Zachowaj integrację dostarczającą pomiary falownika, BMS, statystyki Recorder i używane encje prognozy. Przy przejściu na wbudowany Solcast pamiętaj o wspólnym budżecie zapytań API. [Konfiguracja Solcast](INSTALL.md#solcast--konfiguracja-w-panelu)

TOP BALANCE z wcześniejszego wydania zapisany bez limitu napięcia najpierw przywraca nastawy slotu. Przed kolejną sesją wpisz maksymalne napięcie baterii i prąd końcowy.

Sesja TOP BALANCE rozpoczęta w starszej wersji musi po aktualizacji zarejestrować prąd ładowania na poziomie progu lub wyższy, zanim zaliczy jego spadek.

## Powrót do poprzedniego wydania Deye EMS

1. Przejdź do obserwacji. Potwierdź zatrzymanie ładowania sieciowego i sprawdź odczyty nastawy prądu oraz Grid Charge. Sam restart lub wyładowanie integracji nie zeruje falownika.
2. Zabezpiecz bieżący stan. Wybierz dokładną wersję z wcześniej zachowanej paczki lub z [GitHub Releases](https://github.com/gaszu/deye-ems/releases). Dla powrotu z 4.3.2 do bezpośredniego poprzednika użyj [Deye EMS 4.3.1](https://github.com/gaszu/deye-ems/releases/tag/v4.3.1). Uwaga: kalendarze tej starszej wersji wygasają z końcem 2027 r. Jeżeli aktualizujesz bezpośrednio z 2.3.07, zachowaj paczkę 2.3.07 jako własny punkt powrotu.
3. Zainstaluj poprzednią wersję, sprawdź konfigurację HA i uruchom ponownie. Zachowaj wpis integracji. Jeżeli dana ścieżka wymaga starszego formatu konfiguracji lub runtime, odtwórz pasującą kopię zgodnie z notatkami konkretnego wydania. Pełne przywrócenie kopii HA może cofnąć też niezwiązane zmiany.
4. Potwierdź wersję załadowaną przez HA i wersję panelu, ustawienia i przypisania, bieżące pomiary oraz plan. Po sprawdzeniu jawnie przywróć sterowanie, jeżeli było wcześniej włączone.

Przy powrocie do innego EMS pozostaw Deye EMS w obserwacji. Odtwórz poprzedniego wykonawcę i jego zależności z prywatnej kopii. Sprawdź, czy tylko wybrany sterownik wysyła polecenia.

## Starsze ścieżki migracji

Uwagi dotyczące dawnych wydań są dostępne w [archiwum instrukcji](https://github.com/gaszu/deye-ems/blob/d3bfe209c8150ffa636305f85659b31dcdfb9c88/MIGRATION.md) oraz w [historii wydań](https://github.com/gaszu/deye-ems/releases).

Po aktualizacji panel używa układu Technicznego oraz kolorów aktywnego motywu HA. Wcześniejsze preferencje wyglądu pozostają w zapisie na potrzeby powrotu do wcześniejszej wersji.

W wydaniu 2.12.6 obsługa starszego napięcia i SoC działa z istniejącymi przypisaniami profilu Deye. Po restarcie sprawdź wynik kontroli w panelu. [Diagnostyka po aktualizacji](INSTALL.md#świeżość-odczytów-baterii-i-raporty-esphome)

Aktualizacja z 2.8.x do 2.12.6 zachowuje zapisany tryb pracy mimo dodania opcjonalnego pomiaru PV. Jeśli 2.9.0 zapisało już Obserwację, po aktualizacji włącz Sterowanie ręcznie po sprawdzeniu warunków startu.

Po aktualizacji EMS usuwa dawną automatyczną zakładkę Przeglądu, jeśli ma ona dokładnie pierwotną konfigurację. Ręcznie edytowane widoki i samodzielnie dodane karty pozostają dostępne.

Jeżeli aktualizujesz EMS w trakcie TOP BALANCE, lista przypisana do istniejącej sesji zostanie przeniesiona, jeśli wcześniej nie zapisano konfiguracji modułów. Sesja używa własnego zapisanego zestawu pomiarów.

Po instalacji 3.2.7 i restarcie Core stabilny identyfikator panelu umożliwia odświeżanie wyglądu niezależnie od wersji Core. Własny arkusz w `www` zachowuje pierwszeństwo. [Aktualizacje wyglądu](INSTALL.md#drobne-zmiany-wyglądu-bez-restartu).

Wydanie 3.2.6 odłącza encje komórek tabel i punktów wykresów od listy głównego urządzenia Deye EMS. Przy aktualizacji jednorazowo ukrywa istniejące wpisy bez personalizacji. Zachowuje ich identyfikatory, historię i stan włączenia. Po powrocie poprzednia wersja przypisuje te same encje z powrotem do urządzenia. Ich widoczność pozostaje zapisana w rejestrze HA i można ją przywrócić w ustawieniach encji.

Od 3.2.7 przeglądarka zapamiętuje stawki po pierwszym udanym przeliczeniu na tej wersji, z przypisaniem do instancji HA i bieżącego roku. Po odświeżeniu dostępny jest przycisk **Zmień stawki**.

Wpisy sprzed 4.2.8 zachowują przyczynę zatrzymania. EMS nie odtwarza dawnych ustawień z bieżących odczytów.

Po aktualizacji do 4.3.0 letni poranny cel domyślnie wynosi 40%, a modelowy limit eksportu 9 kW (ograniczony mocą falownika). Ustaw je zgodnie z instalacją. W aktywnym EMS pełny letni okres może czasowo zmieniać ogólny limit ładowania przy włączonym Solar Sell. Przed powrotem do starszego wydania przejdź do obserwacji i potwierdź przywrócenie pierwotnego limitu.

TOP BALANCE nie wymaga migracji przypisań. Zapis CVL wymaga osobnej konfiguracji. Po restarcie ponów jedynie polecenie, które wciąż oczekiwało na pomiary. Przy rozpoczętej sesji sprawdź stan odzyskiwania i powrót do pierwotnego CVL.

Wydanie 5.2.7 nie wymaga zmiany przypisań ani ustawień. Historia z Recorder jest odczytywana ponownie po aktualizacji; poprawia oznaczenie źródła ładowania bez zmiany sterowania.
