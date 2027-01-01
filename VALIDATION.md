# Walidacja Deye EMS

Zasymuluj 42 doby uzysków i 21 par prognoza–uzysk, później pozostaw tylko najnowszy rekord archiwum i 15 dni surowej historii. Po restarcie sprawdź zachowanie pełnego okna i usunięcie najstarszej daty przy następnej dobie. Sprawdź zmianę konfiguracji PV, brakujący dzień, prawidłowe zero, późną wersję prognozy, awarię odczytu Recorder, zapis/odrzucenie retencji i brak drugiego głosu tej doby. Symulacja nie wywołuje purge ani usług falownika.

Każdą zmianę widoku sprawdź w rzeczywiście wyrenderowanym panelu na komputerze (ok. 1200 px) i telefonie (412 oraz 320 px). Zweryfikuj czytelność, zawijanie treści, dostępność akcji, edycję i brak przewijania całej strony w poziomie; wyjątkiem są celowo przewijane wykresy i nawigacja.

Sprawdź na wszystkich zakładkach obu motywów (1200, 412 i 320 px), że zapisana taryfa i tryb EMS pozostają obok jednego przycisku Start/Stop, niezależnie od zmian sekcji i odczytów. Niezapisana taryfa nie może pojawić się w nagłówku.

W TOP BALANCE sprawdź ujednolicone nagłówki, paski zapisanych encji, wpisywanie nowej encji i edycję, listę pustą i wielomodułową. Na telefonie długi identyfikator zawija się, a akcje pozostają na tym samym pasku. Sprawdź nagłówek sesji w stanach startu, trwania i przywracania nastaw oraz osobną grupę trzech nastaw.

W Układzie instalacji sprawdź, że Regulacja ładowania zawiera tylko tabelę nastaw, bez powielonego odczytu faz GRID/CT i stałego opisu korekty. Kafelki portu GRID i licznika CT nadal pokazują właściwe fazy, w tym układy jedno- i trójfazowe oraz brak aktualnego pomiaru.

W podglądzie YamBMS i ręcznym rozwiń **Pozostałe źródła**. Sprawdź stan po odświeżeniu co 5 s, podczas pisania, po utracie fokusu i po ręcznym zwinięciu. Po anulowaniu otwórz nowy formularz. Przetestuj ponowne rozwinięcie po błędzie.

W każdej z pięciu grup sprawdź **Edytuj encje** w obserwacji. Zmień przypisanie wcześniej dobrane przez profil, wróć z podglądu, popraw wybór i dopiero wtedy zatwierdź. Sprawdź zachowanie pozostałych pól i grup. Offline zasymuluj błędną domenę, nieistniejącą encję, równoległą zmianę i przejście do sterowania przed zapisem. Żaden z tych przypadków nie może nadpisać konfiguracji.

W trybie obserwacji sprawdź wykrycie pojedynczego YamBMS z prefiksem, drugiego banku, brakującego limitu i odłączenia zapisanego banku. Zmień profil na ręczny. W symulacji sprawdź odrzucenie niewłaściwej domeny, odpowiedź HA z błędem pola, brak potwierdzenia, poprawkę i zapis. Porównaj też ukryte pola, alarmy Deye i przypisania TOU sprzed zapisu. Sprawdź, że próba w trybie aktywnym kończy kreator bez zapisu.

Dla starszych sterowników sprawdź lokalne wykrywanie, brak reakcji na zwykłe powiadomienia i blokadę po utracie wcześniej obecnej automatyzacji.

Sprawdź, że **Plan wpisów TOU falownika** jest tylko w Diagnostyce i zawiera sześć planowanych wpisów oraz ostrzeżenie przy niepoprawnym planie. Sprawdź, że **Dziś** i **Noc · do 07:00** w Prognozie modelu oraz **Strefy i profil taryfy** w Taryfie są stale widoczne na komputerze i telefonie, bez rozwijania lub zmiany tła.

W **Prognozie modelu** porównaj 23:59, 00:00, 06:59 i 07:00 czasu polskiego oraz obie zmiany czasu. Po północy historia nadal obejmuje wieczór. Nieznany stan przerywa linię. Sprawdź brak prognozy dla 07:00, zerową moc, pomiar podczas samej zgody Grid Charge, historię encji po kliknięciu i widok telefonu. Użyj danych przykładowych.

W podglądzie offline wybierz wszystkie grupy, rozwiń identyfikatory i otwórz historię wyniku. Sprawdź zmianę grupy po odświeżeniu, obsługę klawiaturą i ekran 320 px. Zapis niezależnego pola ma zachować pozostałe przypisania. Sprawdź pełną edycję bez zmiany profilu, błędne identyfikatory w kilku polach naraz, zachowanie wpisanych wartości i poprawiony zapis. Sprawdź osobno Solcast API, własne encje prognozy i pustą listę odbiorników. W symulacji aktualizacji sprawdź, że stare pola pompy nie tworzą odbiornika, a usunięcie bufora nie dotyka obcej encji.

W kalendarzu sprawdź równą typografię nagłówków, stale widoczne dane PV i komunikat wyniku korekty nad danymi. Gdy prognoza zawiera mniej niż dwa kolejne pełne dni, opis dotyczy analizy sezonowej i nie oznacza niesprawności całego planu. W kalendarzu porównaj grudzień, luty i przesunięcie 1 kwietnia na 18 marca. Zmiana daty w formularzu przed zapisem nie może przestawiać trwającego okresu. Sprawdź ustawienia 100% dla obu celów i 85% limitu z sieci przy zimowym celu 100%.

W symulacji sprawdź limit 100% w obu planerach oraz odrzucenie 101%. Przy celu 100% regulator żąda 0 A po jego osiągnięciu. W zwykłym oknie, bez zmiany terminu i trybu, sprawdź utrzymanie zatrzymania przy 96% i możliwość wznowienia przy 95%. Powtórz z blokadą BMS. Po obniżeniu limitu dawny cel 100% nie może wrócić z pamięci.

Porównaj zapisane przypisania z propozycjami w kreatorze i sprawdź osobno odczyt 0 W, brak przypisania oraz niedostępność encji. W Solcast przetestuj konfigurację zapisaną, wyłączone pobieranie, encje HA, zapisaną prognozę oraz nieudane pobranie. Dla nowej instalacji sprawdź automatyczny start po potwierdzeniu taryfy, blokadę startu i anulowanie ręczne. Aktualizacja i restart mają zachować wybrany tryb.

W 5.2.5 sprawdź offline zachowanie rezerwy po zmianie wersji, brak starego bufora także w celu awaryjnym i możliwość odłożenia ładowania 3 p.p. nad rezerwą przy zerowym poborze z baterii. Zasymuluj też rozładowanie zagrażające rezerwie. Sprawdź wykres przepływów z luką, wybór godziny klawiaturą, automatyczny koszt G13 bez powielania zapytań, obie etykiety TOU i pojedynczy wpis z odnośnikiem do historii zatrzymań.

W symulacji G13 bez korekty terminu przy SoC 85%, rezerwie 35%, celu zimowym 75%, obciążeniu 0,5 kW i zerowej prognozie PV sprawdź dla 1 kwietnia o północy udział 50% i cel 55%. Zweryfikuj monotoniczność przy zmianie czasu, pełne pokrycie niedoboru P10 w granicach limitów, zapis dat, restart i niezmienione przedziały taryfy.

W testach offline 5.2.5 porównaj względny trend dla instalacji 3 i 28 kWp z magazynami 9 i 112 kWh. Zmień wyłącznie pojemność i sprawdź, czy termin zostaje ten sam. Sprawdź 1–4 pochmurne dni, powrót słońca, trzy kolejne analizy, przerwę między nimi, niepełną dobę, brak prognozy, prognozę przeciwną do trendu i zatrzymanie przesunięcia na ±21 dniach. Porównaj program TOU przed korektą i po niej. W podglądzie sprawdź datę po korekcie i historię każdej wartości. Wyniki symulacji nie potwierdzają reakcji urządzeń.

Sprawdź, czy autonomiczna paleta GASZU Royal pozostaje ciemna niezależnie od motywu HA. Karta EMS osadzona w pulpicie nadal odsłania otaczające tło widoku. Zweryfikuj godło z lokalnego zasobu, a następnie diagram CT i LOAD dla świeżych, zerowych, odwrotnych i brakujących pomiarów.

W symulacji G13 zmień sąsiednią godzinę podczas utrwalania próby, a następnie zasymuluj zanik odczytu po wywołaniu usługi. Sprawdź przerwanie synchronizacji. Raport z przyszłości nie może uruchomić doładowania. Przy sześciu ostrzeżeniach stan ma najwyżej 255 znaków, a atrybut zawiera pełne opisy.

Sprawdź ręczne włączenie przy rozbieżnych trybach, Battery Low SOC, sześciu flagach oraz godzinach TOU. Wymagaj zerowej nastawy prądu z sieci i wyłączonych flag przed korektą trybów lub godzin, ponownej walidacji przed każdym zapisem i braku dodatniej nastawy do czasu uzgodnienia. Powtórzone godziny wymagają dwóch niezależnych pełnych świeżych raportów. Zasymuluj nieaktualne pomiary, powrót świeżych odczytów, anulowanie polecenia startu oraz przejęcie przez innego właściciela.

Test pracy po ponownym połączeniu symuluje chwilowe 00:00 dla slotów 2, 3, 4 i 6. Sprawdza osobne usuwanie ostrzeżeń, odrzucenie odtworzonego stanu i ponowne zgłoszenie nowej rozbieżności. Test nie wywołuje usług falownika.

Test startu symuluje odtworzoną godzinę slotu TOU 3, aktualny odczyt 07:05 przy wymaganej 07:00 oraz powrót do 07:00. Sprawdza brak komunikatu odtworzonego, widoczność rzeczywistej rozbieżności i automatyczne usunięcie ostrzeżenia po zgodnym odczycie. Test obejmuje również potwierdzone korekty z poprzedniego uruchomienia i ręczne zamykanie powiadomień z bieżącej pracy.

Otwórz natywne menu **Konfiguruj** integracji Deye EMS w Home Assistant. Sprawdź, czy zaczyna się od ustawień panelu bocznego i taryfy, a kończy pozycją **Parametry i bezpieczny SoC**. Sprawdź, czy otwarcie menu zachowuje zapisane opcje.

W sekcji **Taryfa energii** wybierz inną taryfę. Sprawdź bieżący wybór i wcześniejszy zapis także na ekranie potwierdzenia. Po zapisie sprawdź nową wartość po odczycie z HA. Powtórz próbę z anulowaniem.

Regresja trybu Zero Export To CT sprawdza 13 kW na przyłączu i 6 kW na porcie GRID oraz blokadę sterowania po utracie wewnętrznego CT.

Testy prognozy modelu obejmują porównanie PV ze źródłowym P50 przed korektą planu, noc po wcześniejszym niedoborze, prognozę 0 kW, słabą prognozę dzienną, brak świeżego pomiaru, powrót produkcji i zmianę bieżącego przedziału. Symulacja sprawdza też, czy dodatnia prognoza przy Słońcu pod horyzontem może uruchomić korektę. W podglądzie sprawdź identyczne wartości w **Podsumowaniu** i w **Prognozie modelu** oraz ich brak w stałej górnej belce i pozostałych zakładkach. Pomiar otwiera przypisaną encję PV, a każda prognoza własną historię. Potwierdź równe wyróżnienie P10 i P50 oraz czytelność krótszej belki komunikatów na telefonie.

Automatyczne sprawdzenia obejmują testy silnika w Pythonie, testy panelu w Node.js oraz walidację Hassfest i HACS. Wynik konkretnego wydania jest widoczny w przebiegu GitHub Actions przypisanym do jego commitu.

Sprawdź położenie zakładek względem środka panelu na komputerze i telefonie.

W Prognozie modelu sprawdź stan strefy, okno dopuszczone przez kalendarz i cel EMS. Okno całodobowe nie ma sztucznego końca, a koniec poza dostępnym horyzontem jest oznaczony jako „co najmniej do”. Rezerwa ma odrębną linię; wiersze szczegółów rozdzielają cel, pomiar i prognozę. Wartości niepotwierdzone mają opis przyczyny. Sprawdź widoczność wszystkich elementów na telefonie.

W Sezonach wymuś komunikat korekty i wykluczenie encji Recorder: komunikaty muszą poprzedzać dane w swoich sekcjach. Sprawdź również ostrzeżenia układu, falownika, prognozy i Solcast. Wykres domyślnie 14 dni; przełącz na 42 i z powrotem. Przy braku pełnych siedmiu kolejnych dni nie rysuj średniej. Zweryfikuj wyróżnienie aktywnej zakładki, fokus klawiatury, dostęp do obu końców listy strzałkami oraz przejście do wybranej sekcji.

Sprawdź F5 po wyborze każdej sekcji na komputerze i telefonie. Aktywna sekcja i jej zakładka muszą pozostać wskazane; na małym ekranie zakładka pozostaje widoczna po odświeżeniu. Przy wyłączonym magazynie sesji panel działa normalnie bez trwałego wyboru. Karty Lovelace zachowują własną nawigację. W Home Assistant sprawdź zaznaczenie integracji w bocznym menu i górny pasek widoków z kolejnością i widocznością skonfigurowaną przez administratora.

Testy zatrzymań sprawdzają zapis przyczyny, slotu TOU, SoC i czasów pomiaru przy żądaniu 0 A. Oddzielnie testy trybu pracy sprawdzają trwałość zamiaru wznowienia po restarcie w trakcie edycji, oczekiwanie na świeży pomiar bez zapisów, odrzucenie właściciela, trwałą odmowę oraz STOP w trakcie edycji; testy panelu sprawdzają porzucony edytor i stary identyfikator po ponownym połączeniu. Oddzielny raport z HA dopisuje późniejszy odczyt. Test sprawdza ponowne wczytanie wpisu po restarcie oraz zaobserwowaną zmianę na 0 A bez żądania EMS.

Przy weryfikacji panelu 5.2.5 przejdź do każdej sekcji z menu i sprawdź podczas przewijania, czy poprzednie karty znikają przed półprzezroczystym paskiem. Testy obejmują szybkie zimowe ładowanie G13 od 13:00 do 16:00 i uruchomienie TOP BALANCE bez zwykłej zwłoki. Testy regulacji sprawdzają komunikat o braku zapasu na fazie, na całym przyłączu lub na porcie GRID falownika przy świeżych pomiarach i pomijalnej mocy ładowania. Zestaw sprawdza też, że brak historii jednego licznika nie blokuje pozostałych ani nie zwiększa prognozy przez podwójne doliczenie energii. Testy Zero Export To CT sprawdzają łączny odczyt Deye Load Power, moc wyjścia LOAD wyznaczaną z bilansu, prognozę bez podwójnego doliczania oraz odrzucenie wyraźnie niespójnego bilansu. Zestaw obejmuje także test niezależnej akceptacji celu porannego i test komunikatu ryzyka P10/P50. Regresja kalendarza obejmuje rozpoznanie weekendu i święta, całodobową niską strefę G12w, zwykły sezonowy harmonogram G13 oraz rozróżnienie taryfy płaskiej G11. Testy korzystają z danych syntetycznych. Sprawdź automatyczne wygaszenie jednorazowego komunikatu po 10 sekundach, odczyt awaryjny co 3 sekundy, zwinięcie historii po odzyskaniu pomiarów i zachowanie rzeczywistej blokady przy niewczytanych ustawieniach. Sprawdź, czy po aktualizacji encja komórki prognozy znika z listy urządzenia, nadal zapisuje historię i otwiera się z panelu. Główny pomiar, podsumowanie i nastawa zachowują dotychczasową widoczność. W porównaniu kosztów przelicz stawki, sprawdź zwinięcie pól, otwórz **Zmień stawki** i sprawdź cztery oddzielne wiersze z zachowanymi wartościami. Sprawdź również opis stawek po wyczerpaniu wirtualnego magazynu. Zmień stawkę, przelicz i odśwież stronę. Sprawdź, czy pola pozostały zwinięte oraz czy edycja i ponowne przeliczenie używają zapisanej stawki. Stan wdrożenia i fizyczna odpowiedź falownika wymagają osobnej weryfikacji na danej instalacji.

Testy dynamicznej rezerwy TAURON obejmują zmianę strefy G12 i G12w o 06:00 i 15:00, przejście z niedzieli do poniedziałku w G12w i zakres wcześniej zapisanych profili. Regresje G13 sprawdzają różne cele przed szczytem porannym i popołudniowym, zachowanie minimum w szczycie, brak doładowania przy SoC powyżej celu i kolejność odczytu nastawy przed zwiększeniem prądu.

Porównanie kosztów weryfikuje weekendową klasyfikację stawek, znak różnicy względem G13 oraz pomijanie przyrostów obejmujących luki w Recorder.

Symulacja zapisu trybu obejmuje oba kierunki, ponowienie zapisu układu zgodnego z EMS przy rozbieżności z Deye oraz pozostawienie układu bez zmian przy braku potwierdzenia ze stanu encji Home Assistanta.

Symulacja zapisu rezerwy sprawdza panel, formularz HA i encję liczbową. Przy zmianie rezerwy z 40% na 30% atrapa usługi otrzymuje Battery Low SOC 30%. Zestaw uwzględnia brak zgodnego raportu, błąd usługi, spóźniony raport, zakres i krok nastawy oraz blokadę podczas TOP BALANCE.

- [Przebiegi walidacji i publikacji](https://github.com/gaszu/deye-ems/actions/workflows/release.yml)
- [Wydanie 5.2.5](https://github.com/gaszu/deye-ems/releases/tag/v5.2.5)

Regresję uzgadniania nastaw wykonuj wyłącznie offline. Sprawdź zmianę trybu Deye w aktywnym sterowaniu dopiero po odczycie 0 A i wyłączonych slotach, ponowną kontrolę przed zapisem, brak korekt w obserwacji oraz przechowanie komunikatu po restarcie i jego trwałe zamknięcie z panelu. Wywołania w tych testach trafiają do symulacji Home Assistant.

Testy wykorzystania dostępnej mocy obejmują rozruch w popołudniowym oknie G12 i przejście z 10 A do 105 A po 120 s oraz korektę ze 155 A do 160 A przy bezpiecznym limicie 164 A. Sprawdzają też zerowanie po osiągnięciu celu, zamknięcie okna, pokrycie potrzeby przez PV i brak przyspieszonej korekty bez potwierdzenia ładowania.

Testy TOP BALANCE wywołują rozbieżność Zero Export To CT i Zero Export To Load w obu kierunkach, potwierdzają kolejność zapisu 0 A i trybu oraz wznowienie tej samej sesji. Obejmują też korektę godzin TOU oraz włączenie i wyłączenie nieaktywnych slotów Grid Charge według taryfy. Wszystkie wywołania weryfikuje symulacja offline.
- [Archiwalne raporty walidacji](https://github.com/gaszu/deye-ems/blob/761398b9f798db75a2ebb71f777dad0f84eb1fad/VALIDATION.md)

W Diagnostyce pomiarów sprawdź, czy czas wykrycia pozostaje stały podczas kolejnych kontroli tego samego problemu. Po odzyskaniu pomiarów wpis nadal pokazuje pierwotną ważność, a bieżący wpływ wskazuje, czy wpis jest aktywny. Po utracie świeżego odczytu panel nie ocenia bieżącej gotowości sterowania.

W sekcji Wyrównywanie ogniw sprawdź etapy osobno. Polecenie ręczne rozpoczyna przygotowanie od razu. Dodatnia nastawa wymaga potwierdzenia zera, docelowego SoC i zgody na ładowanie z sieci oraz przejścia kontroli limitów. Panel rozróżnia przyjęcie polecenia przez HA i odczyt nastawy falownika.

W podglądzie sprawdź domyślne 56 V oraz zgodność wartości w kafelku Akumulator i sekcji Wyrównywanie ogniw z encjami napięcia i prądu Deye. Test interfejsu obejmuje ładowanie, rozładowywanie, brak przepływu i brak odczytu. Kliknięcie napięcia lub prądu powinno otworzyć historię odpowiadającej encji Deye.

W obserwacji wywołaj offline brak jednego pomiaru mocy. Świeże, indywidualnie zweryfikowane odczyty powinny pozostać widoczne. Brakująca faza i niepoprawny bilans w trybie Zero Export To CT powinny pozostać bez wartości. Regulator nadal wymaga całego zestawu prawidłowych danych.

W prognozie modelu sprawdź, czy po ostatnim drogim okresie z wyliczonym celem wykres pomija dalszą część bez celu. Punkty SoC powinny mieć czas końca interwału, a plan taryfy powinien nadal pokazywać okna do 07:00. Sprawdź równy i niższy od rezerwy SoC, pobór CT zamiast portu GRID przy Zero Export To CT, import w taniej i drogiej strefie, G11 oraz brak potwierdzenia po utracie pomiarów. Zmiana odczytu ma aktualizować plan również podczas edycji kosztów.

W obserwacji z brakującym napięciem baterii sprawdź widoczność potwierdzonych nastaw źródłowych Deye i limitu BMS oraz brak wyliczonego dostępnego prądu.

W teście offline profilu Deye użyj napięcia sprzed ponad 10 minut i SoC sprzed ponad 20 minut przy świeżych, zgodnych czasowo raportach mocy GRID i baterii z tego samego urządzenia ESPHome. Oba odczyty powinny mieć status „Starszy odczyt uwzględniony” i zachować rzeczywisty wiek. Sprawdź osobno zanik raportów mocy, rozjazd czasowy, niedostępne napięcie i starszy SoC z innego urządzenia.

Podgląd testuje stały układ Techniczny na danych syntetycznych. Sprawdź oba motywy w Konfiguracja → Kolorystyka EMS: Techniczny przywraca poprzednie tło i niebieskie karty, ma zielone przyciski akcji; Royal zachowuje grafitowe przyciski. Zapis ma zachować tryb pracy i znak GASZU, a wybór pozostać po odświeżeniu i restarcie. Przełączaj wszystkie osiem zakładek po przewinięciu na komputerze i telefonie: pierwsza karta ma ten sam odstęp od paska. Sprawdź również etykiety i tło Info / Ostrzeżenie przy zatrzymaniach i uzgodnieniu nastaw; normalne osiągnięcie celu SoC nie jest alarmem. Po wznowieniu ładowania wcześniejsze zatrzymanie ochronne pozostaje zwiniętym, datowanym wpisem historii, nie aktywnym ostrzeżeniem. Sprawdź ręczne rozwinięcie podczas cyklicznego odświeżania oraz ponowne zwinięcie po nowym zdarzeniu.

Testy niedoboru PV sprawdzają 30 minut niskiej produkcji, zachowanie stanu w nocy, odzyskanie prognozy po powrocie produkcji, nieświeże i przywrócone odczyty, skalowanie profilu i wynik planu z zerową produkcją.

Test wyboru modelu sprawdza zmianę z 5 kW na 6 kW na fazę dla SUN-12K-SG04LP3-EU, podgląd przed zapisem i zachowanie oddzielnego limitu fazowego przyłącza.

Test kreatora sprawdza widoczność wyboru fazy dla falownika trójfazowego oraz jednofazowego na obu typach przyłącza.

Zestaw TOP BALANCE obejmuje wznowienie zapisanej sesji po przeładowaniu, oczekiwanie na odczyt kolejnego slotu oraz rozróżnienie między SoC wyświetlanym a rzeczywistym osiągnięciem celu. Testy sprawdzają wstrzymanie doładowania przy limicie napięcia i zakończenie po spadku prądu poniżej progu (także do 0 A przy SoC 97% i na limicie napięcia) w Zero Export To Load i Zero Export To CT. Początkowe 0 A, rozładowanie i prąd równy progowi nie kończą sesji. Regresja przerwy ochronnej sprawdza nieaktualne napięcie (248 s), limit napięcia, BMS 0 A, zapis blokady przed poleceniem zerowym, restart, wznowienie przy dokładnie 100% SoC z ograniczeniem bieżącym BMS, ponowną weryfikację rzeczywistego ładowania oraz zakaz wznowienia powyżej celu lub bez świeżego napięcia.

Testy regulatora obejmują rozbieżność wskazań faz i encji sumarycznych w trybie Zero Export To Load przy wyłączonym Asymmetric Phase Feeding oraz CT bliskie zeru z niesymetrycznym eksportem na wewnętrznym liczniku. Sprawdzają również, czy brak potwierdzenia bilansowania w trójfazowym Zero Export To Load zachowuje łączny budżet falownika i respektuje limity Deye, BMS i portu GRID. Osobne testy sprawdzają ograniczenia sumarycznego external CT i internal CT przy niesymetrycznych odbiorach między licznikami. Testy układu jednofazowego obejmują limity fazowe. Regresja gwałtownych zmian rozkładu obciążenia w Zero Export To CT obejmuje rozłączne raporty CT i GRID oddalone o 6 s, zgodne sumy, ujemną różnicę jednej lub kilku faz i brak zerowania trwającej nastawy. Ujemna suma, niespójność wewnątrz grupy, raporty tej samej chwili, brak encji, odstęp ponad 20 s, układ jednofazowy i faktyczne przekroczenia limitów pozostają objęte zabezpieczeniami. Test panelu odróżnia ostrzeżenie od blokady.

Test telemetrii sprawdza każdą starszą fazę GRID osobno, rozbieżność sumy, przesunięcie czasowe świeżych raportów i dwie starsze fazy jednocześnie.

Test aktualizacji potwierdza zachowanie zapisanego Sterowania przy dodaniu lub zmianie opcjonalnego pomiaru PV oraz przejście do Obserwacji po zmianie encji wykonawczej.

Czujniki tekstowe i czasy w historii panelu nie deklarują precyzji liczbowej Home Assistant. Test regresji sprawdza te przypadki oraz zachowanie dwóch miejsc po przecinku dla napięcia i prądu. Test regulatora sprawdza zaokrąglenie napięcia i zaokrąglenie limitu BMS w dół.

Testy pola komunikatów obejmują aktywną blokadę ładowania, brak aktualnego stanu i zapis ważnego stanu regulatora w tekstowej encji Home Assistant.

Sprawdź na danych syntetycznych, że przeładowanie zachowuje włączone flagi TOU i bieżący limit prądu, także po ponowieniu zapisu. Sprawdź komunikat po nieudanym przeładowaniu.

Sprawdź na danych syntetycznych, że wyłączone Solar Sell jest wskazane w górnym polu i że sterowanie można włączyć bez zmiany tego ustawienia. Sprawdź zniknięcie komunikatu po odczycie włączonego Solar Sell.

Po potwierdzeniu wyłączonego Solar Sell zasymuluj utratę odczytu i ponowne uruchomienie integracji. Komunikat znika po odczycie włączonego ustawienia z falownika.

W symulacji odmowy ręcznego startu sprawdź polski opis warunku w górnym polu komunikatów.

Otwórz Deye EMS z menu bocznego i sprawdź zaznaczenie Deye EMS, panel pod adresem `/deye-ems` oraz brak automatycznej zakładki w Przeglądzie. Sprawdź zachowanie ręcznie edytowanych widoków.

Sprawdź na danych syntetycznych początek TOP BALANCE, zmianę etapu, współistnienie komunikatu i błędu oraz zniknięcie zdarzenia po ustąpieniu.

W symulacji nawigacji sprawdź kolejność sekcji na górnym pasku, wyróżnienie ramki wybranej sekcji, wyświetlenie wyłącznie zawartości wybranej sekcji, trzy wiersze komunikatów oraz odsłanianie zakładek strzałkami przy małej szerokości.

Regresja TOP BALANCE sprawdza potwierdzenie przełącznika slotu i próg każdego modułu osobno. Odczyt równy 2 A, nieaktualny lub niedostępny wstrzymuje rozpoznanie sukcesu.

Test diagnostyki odróżnia potwierdzone zamknięcie okna od wstrzymania ładowania w otwartym oknie i od niepotwierdzonych warunków TOU.

Test TOP BALANCE sprawdza trwałość listy encji po restarcie, odrzucanie duplikatów, zapis zmian i usuwanie bez zmiany przypisań rozpoczętej sesji.

Testy używają symulowanych encji Deye do sprawdzenia ręcznego przekazania nastawy 162 A z limitu 180 A, powtórnego zapisu taryfy i zmiany sezonu.

Regresja rozdziela limit sumaryczny GRID i fazę LOAD w obu trybach, także z asymetrycznym pomiarem portu i odrębnym odczytem external CT.

Test TOP BALANCE odtwarza brak zapasu na GRID przy spadku odczytów modułów do 0 A, wznowienie ładowania i późniejsze potwierdzenie naturalnego spadku każdego odczytu poniżej 2 A.

Regresja powrotu do zwykłego EMS sprawdza ręczny stop i potwierdzone zakończenie TOP BALANCE, wyższy bieżący cel planu niż zapamiętany, redukcję do dodatniego limitu BMS, obie topologie, odrzucenie zapisu po zmianie SoC podczas utrwalania próby, osiągnięty cel, zamknięte okno, limit napięcia, blokadę BMS, nadmierny pobór GRID oraz zatrzymanie całego EMS. W dozwolonym slocie z potwierdzonym ładowaniem i nadal potrzebną energią prąd pozostaje dodatni.

Regresja rozruchu rozróżnia przypadek bez potwierdzonego ładowania od faktycznego ładowania w dozwolonym slocie G13. W Zero Export To Load i Zero Export To CT przejęcie zachowuje dodatnią nastawę i włączony Grid Charge, potwierdza nowy cel i wymaga późniejszych świeżych pomiarów. Testy obejmują obniżenie prądu do niższego limitu BMS bez zerowania, późniejsze zwiększenie do dostępnego limitu, przerwanie przy limicie napięcia oraz odrzucenie starego dodatniego odczytu po poleceniu 0 A. Rozruch bez potwierdzonego ładowania nadal wymaga 0 A, a niższy prąd przed potwierdzeniem nie kończy sesji.

Test startu dopuszcza starsze odczyty +24 A i −18 A przy nastawie Deye 0 A. Sprawdza, że pozostają niedostępne dla oceny zakończenia i że start odrzuca złą jednostkę, stan odtworzony oraz starszy odczyt przy nastawie Deye 1 A. Test zakończenia sprawdza zapis czasu decyzji po przywróceniu nastaw.

Test wyglądu sprawdza automatyczne zastosowanie CSS z paczki, pierwszeństwo arkusza użytkownika i użycie wartości wbudowanych, gdy arkusze są niedostępne. Symulacja przeglądarkowa sprawdza zmianę dostarczonego koloru po ponownym wczytaniu na tym samym serwerze.

W symulacji sprawdź, że ostrzeżenie przy starcie znika dopiero po uzyskaniu pełnego zestawu poprawnych odczytów. Przy celu 75% i maksimum 95% oczekuj dwóch różnych przyczyn zatrzymania oraz w obu przypadkach żądania 0 A. Dla ostatniego raportu PV sprzed 120 sekund sprawdź etykietę i czas oraz brak wykorzystania tej wartości do wykrywania niedoboru.

W podglądzie sprawdź zapis wyłączonego TOU po powrocie do prawidłowych ustawień oraz brak potwierdzenia przy nieaktualnych danych.

Regresja niekonfigurowanego G11: przy celu 86%, bieżącym SoC 86%, wcześniejszym TOU 100% i 108 A regulator wysyła 0 A oraz ustawia wszystkie sloty na 86%; zatrzask po osiągnięciu celu pozostaje aktywny. Test potwierdza też zmianę celu, minimalną rezerwę przy zwykłym korzystaniu z baterii, brak zwiększenia prądu bez zgodnego odczytu TOU i powrót z TOP BALANCE. Wspólny test granicy wysyłki potwierdza korektę 108 → 100 A oraz 12 → 5 A podczas wygaszania, ale nadal odrzuca zbyt mały zwykły krok i nie zmienia reguł taryf strefowych.

W Prognozie modelu sprawdź, że wszystkie okresy pod wykresem „Co było” i „Co dalej” są stale widoczne w kolejności chronologicznej, również po cyklicznym odświeżeniu i po powrocie z edycji stawek.

Sprawdź zmianę komunikatu silnika bez F5 (przy zmianie natywnej encji i po upływie 5 s bez niej), utratę odpowiedzi WebSocket, automatyczny powrót po ponownym odczycie oraz zachowanie wpisanej stawki i fokusu. Porównaj komunikat podczas pomiarowego ładowania i równoległego przeliczania planu; rzeczywiste limity pozostają aktywne.

Letnia strategia 5.2.5: testy modelu pokrywają słoneczny dzień z obcięciem, pochmurny dzień i nocne ryzyko rezerwy, zmianę celu, brak świtu w prognozie i realny kalendarz taryfowy. Testy koordynatora obejmują zmianę w pełnym lecie, daty adaptowane, utratę pomiarów, zapis przed poleceniem, odczyt nastawy, ręczną zmianę, powrót limitu przed TOP BALANCE, po nocy, przejściu sezonu i wstrzymaniu EMS. Zgodność symulacji nie jest potwierdzeniem fizycznego falownika; na instalacji weryfikuj aktualny bilans i nastawę podczas produkcji.

Kalendarz 2027: [testy przełomu lat](tests/test_tariff_rollover.py) obejmują 24-godzinną prognozę przed i po wejściu jej horyzontu w 2027 r., bieżący kalendarz przed i po północy, oba zegary, sześć slotów TOU, święta G12w i codzienną politykę G13. Nieweryfikowane profile nadal wygasają. Testy [rocznego odnowienia](tests/test_tariff_annual_calendar.py) oraz [weryfikatora](tests/test_tariff_annual_verifier.py) obejmują syntetyczne przejście do 2028 r., aktualizację kontekstu w tej samej minucie, ciągłość planu, brak zmiany reguł/ID i nastaw, cache przed wdrożeniem, awarie sieci i dysku, brak cofnięcia oraz odmowę niejednoznacznych dokumentów, zmienionych godzin i kolejności stref. Próby przyszłych dokumentów są syntetyczne; tylko wyciąg 2027 został pobrany i sprawdzony z rzeczywistego oficjalnego źródła.

### Gotowość przed sterowaniem

Testy wszystkich czterech taryf TAURON sprawdzają brak niezbędnego parametru lub źródła: start automatyczny i ręczny są blokowane, a komunikat identyfikuje brak. Test czystego G11 zachowuje wszystkie istniejące godziny, SoC, Grid Charge i prąd Deye, również przez zapis lokalnych parametrów, aż do jawnego zapisu sześciu slotów. Sprawdza wznowienie po uzupełnieniu i nadrzędność ręcznego STOP.

### Retencja galerii

Workflow zachowuje trzy najnowsze katalogi wersji w preview/screenshots; starsze znikają jedynie z bieżącego drzewa Git. Testy sprawdzają kolejność wersji, komplet aktualnej galerii i linki README na niezmienny tag wydania.

### Paczka Marketplace

Test instalacyjny uruchamia generator, porównuje zawartość obu ZIP-ów do plików integracji i wypakowuje automatyczną paczkę bezpośrednio do katalogu custom_components/deye_ems, zgodnie z mechanizmem HA. Sprawdza manifest, pliki panelu, tłumaczenia, brak dodatkowych katalogów i stałą nazwę assetu w poleceniu publikacji.

### Własny harmonogram G11

Testy G11 sprawdzają sześć rosnących godzin, stały początek 00:00, zakres SoC, ładowanie w lecie i zimie, zatrzymanie prądu w slocie rozładowania, brak nadpisania przez planistę, zmianę czasu, nieudany odczyt, potwierdzenie wszystkich rejestrów i przywrócenie po TOP BALANCE. Przeglądarka testuje edycję, anulowanie, walidację, zapis, zmianę taryfy i oba motywy w tym 320 px. Panel pokazuje etykietę „Maks. prąd z sieci (A)” tylko w slocie ładowania i wyjaśnienie ograniczeń bezpośrednio pod tabelą. Dla zapisanego G11 ukrywa okres EMS i pokazuje rzeczywisty SoC oraz cel aktywnego slotu; test odtwarza 87% przy celu 60% i wznowienie ładowania po północy do 90%. Test całoroczny porównuje identyczny przebieg sterowania w styczniu, kwietniu, lipcu, październiku i grudniu: limit slotu 60 A, YamBMS 25 A, blokada lub niedostępność daje 0 A. Test rozwiązuje slot bez odczytu sezonu. Testy limitów prądu sprawdzają Auto, 0 A, niezależne sloty, natychmiastową redukcję przy przejściu do niższego limitu, wyłączony edytor w trybie rozładowania, prognozę, pierwszeństwo TOP BALANCE i przywrócenie limitu slotu jeszcze przed przekazaniem sterowania po TOP BALANCE.

### Planista 48 h (5.2.5)

Testy regresji taryfy weryfikują ciągłe 24/48 h, ucięte chronione okno, rzeczywisty niedobór w trwającym oknie, obcięcie niewiarygodnego dodatkowego horyzontu i plan zachowawczy dla braku w pierwszych 24 h. Testy panelu sprawdzają P10/P50, rzeczywistą oś czasu, znaczniki celu, komunikat o niepełnym oknie i TOP BALANCE. Porównaj podgląd desktop/telefon z danymi syntetycznymi.

Weryfikacja limitów 5.2.5: 200 A Max A Charge daje 200 A ograniczenia Deye (150,5 A → 150 A), 0 A pozostaje 0 A. Limit API, rzeczywisty CCL, alarmy i brak pomiarów pozostają nadrzędne. Dla każdej topologii sprawdź dokładnie wyczerpany budżet mocy przyłącza/GRID i przekroczenie granicy. Nie odejmujemy stałych marginesów. Symulacja nie potwierdza reakcji sprzętu.

W Układzie instalacji porównaj fazy domu z odczytami falownika: LOAD-only pokazuje fizyczne LOAD, CT pokazuje całkowite zapotrzebowanie na każdej fazie. Sprawdź rzeczywiste 0 W, brak odczytu i falownik jednofazowy.

W TOP BALANCE osobno sprawdź restart podczas oczekiwania i przy aktywnej sesji, ochronny STOP bez fałszywego zakończenia oraz powrót CVL przy utracie łączności. Uruchom `python tools/verify_top_balance_cvl.py` na syntetycznych danych JK i YamBMS.

### Symulacja TOU i historia planu (5.2.5)

Sprawdź komunikat podczas trwania obliczeń, po błędzie, po przekroczeniu czasu i po sukcesie oraz brak spóźnionego wyniku po zmianie parametrów. Sprawdź historyczny SoC z Deye w instalacji z bieżącym YamBMS, nazywanie własnego prefiksu, jednofazowy alias oraz pominięcie godzin bez wiarygodnego SoC, przy skoku SoC, braku sterowania lub błędnych pomiarach. Sprawdź liczbę godzin i rozliczenie oddzielnych okresów bez przenoszenia SoC przez lukę. Sprawdź zapis sześciu slotów bez dostępnych pomiarów, ponowne otwarcie formularza, zakres Od–Do, Zastosuj i Oblicz oszczędności. Przejdź przez zmianę roku, brak danych Recorder, porównanie nierównych końcowych zapasów i wcześniejszy okres. W obu kierunkach różnicy SoC koszt uzupełnienia trafia do mniej naładowanego wariantu; przy równych zapasach wynosi zero. Sprawdź G11 i tanią strefę pozostałych taryf, straty ładowania, brak stawki i zmianę roku. Wynik nie przypisuje oszczędności EMS bez potwierdzenia trybu pracy lub wiarygodnego licznika. W Prognozie modelu wykres i Co było zaczynają się o lokalnej północy, również po 07:00 i 16:00; Co dalej zaczyna się teraz. Sprawdź oba motywy i daty w kafelkach Modelowy SoC.
