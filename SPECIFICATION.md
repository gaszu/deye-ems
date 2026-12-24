# Specyfikacja silnika Deye EMS

## Edycja grup źródeł

W trybie obserwacji panel otwiera osobny formularz HA dla jednej grupy. Zmiana grupy odczytów i rozwinięcie „Pozostałych źródeł” nie zapisują konfiguracji. Przed przebudową formularza panel odczytuje stan rozwinięcia. Nowy błąd może odsłonić pola do poprawy. Kolejne odświeżenia respektują ręczne zwinięcie.

Panel pokazuje różnice przed potwierdzeniem. Backend ogranicza formularz do wybranej grupy, sprawdza domeny i obecność nowych encji oraz odrzuca zmianę po przejściu w tryb aktywny lub zmianie przypisań w tej samej grupie. Edycja obejmuje również encje z kreatora. Pozostałe źródła zachowują zapisane wartości. Zewnętrzny BMS pomija flagi diagnostyczne Deye, a bezpośredni Solcast pozostawia zapisane czujniki prognozy HA bez zmian.

## Źródła baterii

Kreator wykrywa w HA zbiorcze czujniki z jednym wspólnym prefiksem zakończonym `yambms_N` lub `yam_bms_N`. Wybór istniejącego magazynu ma pierwszeństwo. Przy kilku zestawach bez jednoznacznego wyboru kreator pozostawia pola do ręcznego uzupełnienia. Zachowuje własne identyfikatory w tym samym profilu. Wykrywanie działa przy instalacji i jawnym otwarciu podglądu, poza pętlą sterowania.

YamBMS i ręczne przypisania wykorzystują SoC, napięcie, limit prądu i liczbową blokadę. Dodatnia blokada albo limit 0 A uniemożliwia ładowanie. Brak wymaganych pomiarów nie uruchamia zastępczego limitu Deye. Flagi alarmu i błędu falownika pozostają poza formularzem zewnętrznego BMS. Zapis zachowuje ich poprzednie przypisania.

Kontrola wyłączności odczytuje indeks automatyzacji HA. Rozpoznaje starsze role sterowania magazynem, TOU i EMHASS bez przechowywania identyfikatorów instalacji w kodzie. Uwzględnia też sterowniki zapamiętane lokalnie przy załączeniu.

## Plan do najbliższej 07:00

W czasie Europe/Warsaw od 07:00 widok zaczyna się o 07:00, a od 16:00 o 16:00. Do 07:00 następnego dnia zachowuje wieczór. Oś używa czasu rzeczywistego, także w obie noce zmiany czasu. Kolory pokazują strefy z kalendarza operatora, osobno od nastaw TOU. W osobnym panelu wszystkie zakładki wracają do wspólnego początku panelu; górny margines pierwszej karty nie kumuluje się z odstępem paska sterowania. Zwykłe zatrzymania zależne od celu i taryfy mają styl Info, ochronne i niepotwierdzone polecenia styl ostrzeżenia; historia nie jest aktywnym alarmem.

Odczyt Recorder w tle obejmuje od północy lub od wczoraj od 16:00. Wykres pobiera stan zapisany na granicach kwadransów i na końcu odczytu. Przerwa w dostępności rozdziela linię. Zmiana źródła odcina poprzednią historię. Bieżące wskazanie pochodzi wyłącznie ze świeżych danych. Prognoza P50 używa końców przedziałów modelu. Po pięciu minutach lub przy braku aktualnego planu nie zastępujemy jej celem. Zmiana SoC w historii opisuje wyłącznie kierunek. Oznaczenie bieżącego ładowania z sieci wymaga ujemnej mocy baterii, importu, ważnych pomiarów, włączonego Grid Charge, dodatniej nastawy i odczytu zerowej mocy PV. Osiągnięcie dolnego progu porównuje aktualny SoC z faktyczną rezerwą używaną przez EMS; nie z celem prognozy. Pobór sieci jest odrębnym pomiarem z GRID w Zero Export To Load lub CT w Zero Export To CT. Strefa pochodzi z przedziału kalendarza zawierającego aktualny czas, nie z fizycznych nastaw TOU. Brak lub nieaktualność danych nie potwierdza importu ani osiągnięcia progu.

## Źródła i kalendarz

Panel grupuje odczyty i rozwija identyfikatory lokalnie. Odczyty pochodzą z przypisanych encji HA. Przy włączonym bezpośrednim Solcast panel pomija nieużywane pola prognozy HA. Nowe instalacje nie mają wstępnie wybranych encji prognozy. Podczas aktualizacji nieistniejące dawne domyślne przypisania prognozy są czyszczone. Odbiorniki w podglądzie, statystykach i telemetrii pochodzą z listy zapisanej przez użytkownika. Do modelu trafiają tylko włączone kanały.

Profil i prefiks proponują identyfikatory źródeł, lecz wszystkie przypisania pozostają niezależnie edytowalne. Zapis w obserwacji weryfikuje domenę i istnienie encji; błędne pola zachowują wpisane wartości. Zewnętrzny CT nadal jest wymagany tylko w Zero Export To CT. Dla falownika jednofazowego brak oryginalnej encji i obecność obsługiwanego odpowiednika umożliwiają potwierdzenie poprawki. Zapis wybranej grupy zachowuje pozostałe przypisania.

Następny okres to pierwsze przyszłe przejście kalendarza w strefie Europe/Warsaw po korektach PV. Analiza PV może jeszcze dotyczyć trwającego przejścia albo zmiany samego zapasu. Nazwa kolejnego okresu i data mają własne encje historii.

Kafelki układu pod podsumowaniem pokazują moc i kierunek przepływu portu GRID, a w trybie Zero Export To CT także przyłącza. Odczyty faz są na tych samych kafelkach.

EMS używa wewnętrznego CT Deye (suma i wymagane fazy) do pomiaru portu GRID w obu trybach. Zewnętrzne CT jest wymagane tylko w Zero Export To CT, gdzie mierzy przyłącze. Zapisane niestandardowe przypisania pozostają w użyciu. EMS blokuje sterowanie bez wymaganych świeżych pomiarów.

Specyfikacja wydania [Deye EMS 4.2.14](https://github.com/gaszu/deye-ems/releases/tag/v4.2.14). Silnik planowania i regulacji działa lokalnie w Home Assistant. Prognozy, statystyki Recorder i panel korzystają z tego samego modelu instalacji. Komunikat regulatora i jego historia rozróżniają świeży pomiar mocy ładowania baterii, odczyt nastawy i oczekiwanie na ponowienie polecenia. Pomiar mocy baterii nie identyfikuje źródła energii. Odczyt historii i pobieranie Solcast odbywają się w tle, poza ścieżką ochronnej regulacji prądu.

Ręczny zapis trybu w obserwacji używa `select.select_option` na przypisanej encji **System Work Mode**. EMS zapisuje układ po odczycie zgodnego stanu encji. Gdy stan już odpowiada żądanemu trybowi, polecenie jest zbędne. Potwierdzeniem jest stan encji w HA. Fizyczny tryb można dodatkowo sprawdzić w odczycie rejestru falownika.

## Maksymalny cel ładowania z sieci

Zakres pola w panelu, kreatorze i encji liczbowej to 45–100% z krokiem 1 p.p. Domyślnie pozostaje 95%. Oba planery ograniczają cel do zapisanego maksimum. Odczyt planu, cel zapamiętany, podniesienie celu i regulator obsługują 100%. Zmiana limitu w panelu unieważnia poprzednie cele. Pozostają osobne warunki taryfy, prądu, BMS, rezerwy i histerezy. Zimowy cel pogodowy ma zakres 45–100% i domyślną wartość 75%. Po uwzględnieniu udziału reguł zimowych plan i cel awaryjny są ograniczone maksymalnym celem z sieci.

Panel pobiera przypisania używane przez silnik i stany tych encji w HA. Formularz edycji przechowuje propozycje oddzielnie. Informacja o konfiguracji Solcast pochodzi z zapisanych ustawień. Wynik pobierania i czas prognozy pochodzą z danych klienta. Dla kilku instalacji wyświetlany czas odpowiada najstarszemu pobraniu użytemu we wspólnej prognozie. Otwieranie sekcji nie wywołuje zapytania do Solcast.

## Rezerwa i prezentacja planu w 4.2.14

Dla rezerwy 30% silnik żąda Battery Low SOC 30%. Zakres rezerwy EMS to 5–90%, ograniczony dodatkowo przez zakres i krok encji oraz maksymalny cel. Dolna granica 5% jest absolutna. Do odczytu nie dodajemy punktów procentowych. W czasie niepotwierdzonego zapisu zachowujemy wcześniejszą granicę. Nowe cele P10, korekty pogodowe, cele awaryjne i obliczenia energii wystarczającej do odłożenia ładowania pomijają dawny bufor. Przed uruchomieniem koordynatora integracja usuwa stare ustawienie bufora. Platforma liczbowa usuwa własny wpis bufora po sprawdzeniu identyfikatora integracji i właściciela. Po zmianie polityki odrzucamy wcześniejsze cele. Histereza restartu i ograniczenia prądu działają niezależnie.

Wykres przepływów zachowuje dotychczasowe próbki godzinowe z pierwszych 24 godzin planu. Braki przerywają linię. Okres godzin TOU pochodzi z szablonu taryfy. Historia HA przechowuje okres TOU oraz ostatnie udane porównania kosztów miesięcznych i rocznych. Odczyty kosztów są oddzielone od regulatora. Panel pokazuje tylko ostatni poprawny wpis zatrzymania, a encja historii zachowuje kolejne zdarzenia w zakresie retencji Recorder.

## Sterowanie sezonowe w 4.2.14

W zakładce **Sezony** ustaw początek zimy i wiosny. Domyślnie zima trwa od 15 listopada do 14 lutego włącznie. Poza nią EMS zachowuje wcześniejsze sterowanie, które od października do marca również stosuje reguły zimowe. Przy ustawieniach domyślnych bez korekt PV udział tych reguł zmienia się wokół 1 kwietnia i 1 października. Przejście trwa 7 dni przed zmianą i 7 dni po niej. Krótsze okresy mogą skrócić przejście. Wskaźnik udziału reguł zimowych w górnym pasku pokazuje wpływ na planowany zapas energii. Harmonogram taryfy i minimalny SoC pozostają niezależne.

Przedziały są lewostronnie domknięte, w strefie Europe/Warsaw. Obliczenia łączą okres od początku zimy do początku wiosny z dotychczasowym okresem od 1 października do 1 kwietnia. Dzięki temu przesunięcie zimy poza ten przedział może go wydłużyć. Przesunięcie wewnątrz niego zmienia nazwę okresu bez sztucznego obniżenia zapasu. Początki lata i jesieni porządkują kalendarz. Nie przełączają jeszcze odrębnych algorytmów.

Dla każdej rzeczywistej granicy połowa okna to najmniejsza z trzech długości — 7 dni, połowa odstępu do poprzedniej granicy oraz połowa odstępu do następnej granicy. Udział rośnie według wzoru `w = x²(3 − 2x)` lub maleje jako `1 − w`. Środek przypada o północy czasu lokalnego, kiedy udział wynosi 50%. Każda połowa ma własną skalę sekund, również przy zmianie czasu. Obliczenia używają jednej wagi dla całego przebiegu planowania. Panel zaokrągla ją do 0,1 punktu procentowego.

Dla każdego terminu planista liczy zapotrzebowanie z P10 wraz z rezerwą. Jeśli symulacja bez doładowania przewiduje import w chronionym okresie lub naruszenie rezerwy, zapotrzebowanie stanowi dolną granicę celu. W pozostałych przypadkach bazą jest minimalny SoC. Cel zimowy uwzględnia większą z wartości zapotrzebowania i zapasu pogodowego. EMS liczy `baza + w × (cel zimowy − baza)`, zaokrągla w górę i ogranicza do maksimum doładowania. Niewykonalny cel nadal zgłasza niedobór. Bez prognozy pierwszeństwo ma prawidłowy zapis dla tego samego terminu. W przeciwnym razie waga łączy dotychczasowe cele awaryjne. Nie stosuje się tej wagi do prądu, limitów BMS ani godzin TOU.

Po zmianie dat zimy lub wiosny EMS odrzuca spóźniony wynik planowania i zleca przeliczenie w kolejnym cyklu. Zmieniona waga unieważnia stary plan, cele oraz podwyższony zapas. Przy zgodnej wadze dotychczasowy cel może pozostać do przeliczenia. Zapis dat sam nie wysyła poleceń. Przy końcu przejścia ważny plan może zachować klasyfikację do 300 sekund, by zmiana samej etykiety nie wymusiła celu awaryjnego.

## Jak EMS koryguje daty według produkcji PV

Dla wiosny, lata, jesieni i zimy terminami bazowymi są odpowiednio 15 lutego, 1 kwietnia, 1 października i 15 listopada. Można je zmienić w panelu. Adaptacja działa także na rzeczywistych granicach dotychczasowego zapasu zimowego. Najpierw łączymy przedziały zimowe. Dopiero potem przesuwamy powstałe krawędzie. Daty przypadające na ten sam dzień mają jedną korektę. Dzięki temu zmiana etykiety wewnątrz zimy nie tworzy dodatkowego przejścia.

### Pomiar i prognoza

Po 04:00 w strefie Europe/Warsaw zadanie w tle pobiera z Recorder godzinowe średnie mocy PV w W z ostatnich 42 zakończonych dób. Każda godzina musi wystąpić dokładnie raz i mieć prawidłowy zakres od 0 do 150% mocy znamionowej PV. Suma średnich godzinowych podzielona przez 1000 daje energię dobową w kWh. Doba ma 23, 24 lub 25 godzin. Brak odczytu wyklucza dobę, a prawidłowe zero zostaje.

Potrzeba co najmniej 21 kompletnych dni, w tym 5 w każdym z ostatnich dwóch tygodni i co najmniej jednego z ostatnich dwóch dni. Odniesienie R to lokalny 75. percentyl energii dobowej z dostępnych dni, element o indeksie ⌊0,75 × (n − 1)⌋ po uporządkowaniu rosnącym. Przy R równym zero nie powstaje sygnał. Zmiana w panelu to różnica średnich ostatniego i poprzedniego tygodnia podzielona przez R, wyrażona w procentach. Obliczenie sezonu nie używa pojemności magazynu, jego mocy ani bieżącego SoC.

EMS zbiera prognozę P50 z tych samych odpowiedzi Solcast (bez dodatkowych wywołań) albo ze skonfigurowanych encji HA dla kolejnych dni. Planista zachowuje horyzont 72 godzin. Analiza sezonowa przyjmuje do 7 kolejnych pełnych dni od jutra z prognozy nie starszej niż 24 godziny. Horyzont zależy od dostawcy. Nie uzupełniamy luk zerami ani starymi wersjami. Każdy punkt obejmuje 30 minut i spełnia 0 ≤ P10 ≤ P50 ≤ 1,5 × moc odniesienia. Dla profilu wzorcowego skalujemy wynik do mocy instalacji. Dla encji HA czas aktualizacji zastępuje czas wydania.

Recorder przechowuje kolejne wersje w atrybutach encji **Sezony · prognoza PV na jutro**. Uwzględniamy ostatnią prognozę wydaną i zaobserwowaną przed rozpoczęciem przewidywanego dnia, maksymalnie z 10 dni historii. Po co najmniej trzech dopasowaniach mnożymy prognozę sezonową przez medianę ilorazów pomiaru i dodatniej prognozy z poprzedniego dnia, ograniczoną do 0,75–1,25. Nie zmieniamy prognozy planisty. Wersje o innym źródle lub skali PV są odrzucane.

### Decyzja o terminie

Poniższe progi są ustawieniami algorytmu 4.2.14, bez kalibracji dla konkretnego domu. L oznacza średnią energię z ostatniego tygodnia podzieloną przez R, a T zmianę tygodniową jako ułamek R. Dodatni wynik oznacza wcześniejszy termin, ujemny późniejszy.

| Początek | Sygnał |
| --- | --- |
| Wiosna | T, a przy L poniżej 0,35 mniejsza z wartości T i L − 0,35 |
| Lato | Mniejsza z wartości L − 0,75 i 0,45 + T |
| Jesień | −T |
| Zima | Mniejsza z wartości 0,35 − L i 0,45 − T |

Wartość bezwzględna musi wynosić przynajmniej 0,10. Ten sam warunek i kierunek muszą spełnić co najmniej 5 z 7 par dni porównanych tydzień do tygodnia. Dla prognozy przyjmujemy jako L średnią z kolejnych dni względem R i jako T jej różnicę względem poprzedniego tygodnia podzieloną przez R. Przy co najmniej dwóch dniach prognozy wymagamy zgodnego kierunku i wartości bezwzględnej od 0,05. Przy co najmniej czterech dniach sprawdzamy też zmianę od pierwszej do ostatniej połowy prognozy, pomijając środkowy dzień przy nieparzystej długości. Przeciwny trend o co najmniej 15% R wstrzymuje zmianę.

Słabszy z dwóch sygnałów wyznacza wielkość korekty. Od 0,30 to 21 dni, od 0,20 to 14 dni, niżej 7 dni. Przy braku pełnej prognozy same pomiary pozwalają na maksymalnie 7 dni. Bez dostatecznych pomiarów EMS nie wprowadza nowej korekty.

Ocena zaczyna się 42 dni przed datą bazową. Trzy kolejne dni analiz muszą potwierdzić ten sam kierunek. Obowiązuje najmniejsza potwierdzona wielkość. Restart nie dodaje głosu, a przerwa przerywa serię. Niejednoznaczny wynik zachowuje ostatni potwierdzony termin, początkowo bazowy. Zmiana dat lub źródła PV unieważnia zapisane decyzje. Przesunięcie ograniczamy do ±21 dni oraz do połowy odstępu od bliższego sąsiada po odjęciu dnia. Początek przesuniętego okna może wypaść najwcześniej następnej nocy. Siedem dni przed skorygowanym terminem blokujemy go dla dalszych analiz pogody. Zapis harmonogramu nie wywołuje usługi falownika.

## Kolejne etapy projektu czterech algorytmów

Obecna wersja wybiera termin i wygładza zapas. Odrębne zasady planowania na wiosnę, lato i jesień pozostają do ustalenia. Każdy przyszły algorytm powinien zwracać dodatkowy zapas dla tych samych terminów, aby można było łączyć propozycje przed wspólną kontrolą wykonalności. Sezon taryfowy OSD nadal niezależnie wyznacza strefy i program TOU. Etykiety zimy i lata w zapisach planisty opisują odpowiednio dodatni lub zerowy udział zimowy. Sam okres kalendarza i wartość procentowa mają oddzielne encje historii.

## Pomiary i topologie

Po potwierdzeniu wszystkich pomiarów, SoC i BMS panel ukrywa zakończone ostrzeżenie rozruchowe. Problemy wykryte w trakcie pracy pozostają widoczne w diagnostyce. EMS odróżnia osiągnięcie celu planu od dojścia do maksymalnego SoC ładowania z sieci. Poprawny odczyt PV starszy niż 90 sekund pojawia się z datą i godziną jako ostatni pomiar. Nie zastępuje świeżego odczytu w obliczeniach. Ograniczenie slotu TOU może odpowiadać celowi planu. Do opisu przyczyny zatrzymania regulator porównuje SoC również z niezależnym maksimum zapisanym przez użytkownika. Nie zmienia to żądanego prądu.

- W **Zero Export To Load** dom jest mierzony na wyjściu LOAD. Mierniki portu GRID opisują wymianę falownika z siecią.
- W **Zero Export To CT** wymianę przyłącza mierzy CT. Port GRID oznacza port falownika. Oba pomiary mają znak dodatni dla importu do odpowiednio instalacji i falownika. Obciążenie pomiędzy portem GRID a CT wynika z bilansu CT minus GRID, a zapotrzebowanie domu pochodzi bezpośrednio z Deye Load Power. Fizyczne wyjście LOAD jest szacowane po odjęciu odbiorów między licznikami.
- Konwerter falownika ma wspólny budżet mocy. Silnik sprawdza sumy i spójność pomiarów faz oraz osobne limity falownika i przyłącza. W układzie trójfazowym ocena możliwości zwiększenia prądu może uwzględnić bilansowanie potwierdzone pomiarami natywnego portu GRID. W układzie jednofazowym używa przypisanej fazy falownika.
- Ochrona sprawdza aktualność i spójność odczytów, BMS, konfigurację i zgodność trybów pracy. Skuteczna rezerwa uwzględnia aktualny próg Battery Low SOC i zapisaną rezerwę. Obowiązuje wyższa wartość.
- Zmiana rezerwy sprawdza zakres i krok przypisanej encji Battery Low SOC oraz własność sterowania. EMS utrwala polecenie przed zapisem progu równego nowej rezerwie. Zapis konfiguracji następuje po zgodnym raporcie encji Home Assistanta. Trwały zapis poprzedniej granicy chroni ją po przerwanym zapisie lub restarcie między potwierdzeniem raportu i zmianą konfiguracji. Mostek może zgłosić stan encji przed niezależnym odczytem rejestru.

[Katalog falowników](custom_components/deye_ems/inverter_models.py) · [Limity i bilans mocy](custom_components/deye_ems/grid_control.py)

## Prognoza zużycia

Recorder dostarcza godzinowe statystyki z maksymalnie 42 dni. Model wyznacza średnią dla danej godziny osobno dla dni roboczych i weekendów, kiedy dostępnych jest co najmniej kilka porównywalnych dni. Przy krótszej historii korzysta z dostępnej wspólnej próbki. Dla powtarzającej się lokalnej godziny przy zmianie czasu próbki z tej samej daty są uśredniane razem.

Kiedy próbka pozwala porównać ostatnie dni z wcześniejszymi tygodniami, silnik dodaje połowę obserwowanej różnicy, ograniczoną do większej z wartości 100 W i 30% średniej bazowej. Korekta ma tłumić jednorazowe skoki i zachować reakcję na powtarzający się wzrost lub spadek obciążenia. Przy niewystarczających danych do porównania model bazuje na średniej z dostępnych próbek.

Dla dodatkowych odbiorników silnik oddziela ich historyczne zużycie od pomiaru łącznego tylko tam, gdzie dane godzinowe są wystarczające i spójne. Suma prognoz odbiorników i pozostałego zużycia tworzy prognozę domu. Gdy nie można bezpiecznie wydzielić kanałów, używany jest profil łączny. Limity importu opierają się na bieżących pomiarach instalacji. [Profil zużycia i źródła danych](custom_components/deye_ems/coordinator.py)

Encje mocy i energii dodatkowych odbiorników pokazują ostatnią prawidłową wartość udostępnianą przez Home Assistant, również gdy czujnik raportuje rzadko. Gdy źródło jest niedostępne, nieznane lub nieliczbowe, encja EMS pokazuje zero. Prognoza nadal pobiera rzeczywiste dane energii ze statystyk Recorder, aby brak raportu nie wyzerował licznika używanego do obliczeń.

## Prognoza PV i cele SoC

- P10 modeluje słabszą produkcję PV. Planer używa go do doboru zapasu energii na chronione przedziały, sprawdzenia osiągalności celu i wykrycia ryzyka niedoboru.
- P50 jest scenariuszem środkowym. Na jego podstawie powstaje wykres przewidywanego SoC, a zimą także ocena pokrycia zużycia przez PV używana przy celu pogodowym.
- Pomiary ESPHome pochodzą ze stanów encji w Home Assistant. EMS używa czasu raportu encji i dotychczasowych limitów świeżości.
- Wbudowany Solcast korzysta z lokalnie skonfigurowanego klucza API, identyfikatorów instalacji, limitu zapytań i cache powiązanego z instalacją. Można użyć także prognozy udostępnianej przez encje HA. Planer sprawdza horyzont i jakość danych. Niedostępne wartości pozostają nieznane, a plan zachowawczy jest oznaczany osobno.
- Cel planu, skuteczna rezerwa i maksymalny dopuszczalny SoC służą odrębnym funkcjom. Twardy limit ładowania ma pierwszeństwo przed całą optymalizacją.

[Planer](custom_components/deye_ems/planner.py) · [Klient Solcast](custom_components/deye_ems/solcast.py)

## Taryfa i TOU

Nowa konfiguracja może wybrać profile TAURON Dystrybucja G11, G12, G12w i G13. Kalendarz wymaga zgodności z zapisanym profilem, potwierdzenia i właściwego zegara. Sterowanie G13 używa tego samego harmonogramu w każdym dniu danego sezonu. Profil G12w może mieć niską strefę przez całą dobę taryfową w sobotę, niedzielę lub święto ustawowe.

Panel oznacza rodzaj dnia dla dziś i jutra według czasu lokalnego. Informacja o całodobowej niskiej strefie zależy od rzeczywistego pokrycia doby przedziałami potwierdzonego kalendarza, również przy stałym CET. Taryfa płaska G11 ma jedną strefę. Sześć slotów fizycznego TOU opisuje techniczny podział używany przez falownik. [Profile, dni wolne i zegar licznika](TARIFFS.md)

Porównanie G13 z G11, G12 i G12w używa kolejnych godzinowych przyrostów licznika importu z Recorder. Obliczenia pomijają przyrosty obejmujące luki. Porównanie stosuje stawki za energię pobraną po wyczerpaniu wirtualnego magazynu w systemie opustów. Obliczenia nie wyznaczają salda wirtualnego magazynu. Po udanym przeliczeniu przeglądarka zapamiętuje stawki dla instancji HA i bieżącego roku. Po odświeżeniu pola pozostają zwinięte, a ponowne przeliczenie używa zapamiętanych stawek. W nowym roku formularz otwiera pola do sprawdzenia. Kalendarz rozliczeniowy G13 stosuje niską strefę w weekendy i święta niezależnie od harmonogramu sterowania falownikiem.

W strefowych profilach TAURON dostępnych do sterowania nastawa SoC taniego slotu TOU wynika z zaakceptowanego celu dla najbliższego następującego szczytu. Nastawa ogranicza rozładowanie przed szczytem i ładowanie z sieci w tym slocie. Chronione sloty używają minimalnej rezerwy EMS. Zwiększenie prądu wymaga zgodnego odczytu nastawy aktywnego slotu. Ponowne wyliczenie wyższego celu może wznowić ładowanie po spełnieniu zwykłych limitów i czasów regulatora.

## Regulacja ładowania

- **Grid Charge.** W wybranej taryfie aktywny EMS przywraca dozwolone stany slotów po wykryciu rozbieżności. Podczas TOP BALANCE sesja zarządza własnym slotem, a pozostałe przełączniki podlegają taryfie. Przed włączeniem nieaktywnego slotu przy dodatniej nastawie EMS potwierdza jego próg SoC, godziny TOU i bezpieczny prąd. Po oddaniu slotu przez sesję obowiązuje wartość z aktualnej taryfy. Bez wybranego profilu regulatory slotów zachowują dotychczasowe reguły.
- **Szybkie okna ładowania.** W dozwolonym oknie potwierdzonej taryfy od 21:00 do 07:00 oraz zimą w G13 od 13:00 do 16:00 EMS dąży do celu SoC z bieżącą bezpieczną mocą. Między dodatnimi poleceniami zachowuje co najmniej 120 s. Po osiągnięciu celu ustawia 0 A. Zatrzask celu stosuje histerezę 5 p.p. z uwzględnieniem rezerwy.
- **Zwykły rozruch i trwające ładowanie.** Poza szybkim oknem EMS może odłożyć rozruch zgodnie z celem i prognozą. Do chwili odczytania dodatniej nastawy, włączonego Grid Charge, bieżącego ładowania baterii oraz importu na porcie GRID obowiązują kroki do 10 A i co najmniej 600 s między dodatnimi poleceniami. Poniżej celu, gdy PV nie pokrywa zaplanowanej potrzeby, trwające ładowanie korzysta z dostępnego limitu. Dodatnia korekta zaczyna się od kroku 5 A i wymaga co najmniej 120 s od ostatniego dodatniego polecenia. Przed zapisem regulator sprawdza jeszcze raz odczyty, okno, cel i dostępny zapas. Budżety przyłącza, portu GRID, falownika, baterii i BMS pozostają ograniczeniami. Ocena osiągalności celu wynika z luki energii i pozostałego czasu. Po miękkim celu prąd może być stopniowo wygaszany. Twardy limit SoC może zatrzymać go od razu.
- **Ochrona.** Nagły wzrost obciążenia, ograniczenie BMS albo nieprawidłowe dane mogą spowodować natychmiastową redukcję. Po ustaniu ograniczenia dodatnie korekty podlegają odstępom regulatora. Przed wysłaniem polecenia EMS ponownie sprawdza pomiary, uprawnienie i nastawy.
- **Diagnostyka.** Silnik rozróżnia wyliczoną nastawę, próbę polecenia, przyjęcie przez usługę, odczyt urządzenia i fizyczną moc baterii. Trwały zapis prób wspiera wznowienie po restarcie i ogranicza powtarzanie poleceń. Tryb obserwacji umożliwia weryfikację planu, a start sterowania wymaga prawidłowych danych i braku wykrytego konfliktu właścicieli.

## TOP BALANCE

Tryb ręczny w aktywnym EMS. Cel jest liczbą całkowitą do 100% w granicach akceptowanych przez falownik i konfigurację. EMS zapisuje oryginalne nastawy slotu, może włączyć Grid Charge także podczas drogiej strefy i dobiera prąd do aktualnych limitów. Operator ustawia maksymalne napięcie baterii (panel podpowiada 56 V) i dodatni próg prądu końcowego. EMS sprawdza aktualne napięcie także bezpośrednio przed wysłaniem nastawy i wstrzymuje doładowanie z sieci po osiągnięciu limitu. Sterowanie produkcją PV i ochrona BMS należą do falownika i baterii. Po potwierdzonym spadku prądu poniżej progu (w tym do 0 A), niezależnie od osiągnięcia celu SoC i limitu napięcia, albo po ręcznym zakończeniu wraca do zwykłego regulatora. Jeśli sesja kończy się w tym samym dozwolonym slocie, zwykły plan nadal wymaga energii, rzeczywisty SoC jest poniżej jego bieżącego celu, Grid Charge potwierdzony jako włączony i pomiary potwierdzają trwające bezpieczne ładowanie, EMS nie zeruje prądu. Przy niższym dostępnym limicie najpierw ogranicza dodatnią nastawę i czeka na odczyt. Zapisuje próg wynikający z aktualnego zwykłego planu (nie jego dawną wartość) przed oddaniem slotu i ponownie kontroluje warunki po utrwaleniu próby. Bez tych warunków odtwarza zapisany próg SoC i Grid Charge po potwierdzeniu 0 A. Zatrzymanie całego EMS oraz zmiana slotu nadal wymagają zerowania przed odtworzeniem nastaw. Po restarcie zachowuje cel i aktywną sesję. Przed kontynuacją sprawdza aktualny slot, tożsamość encji, poprawność pomiarów i bezpieczeństwo zapisu. Brak odczytu następnego slotu wstrzymuje przejście. Ten sam warunek zakończenia obowiązuje w Zero Export To Load i Zero Export To CT. EMS musi najpierw potwierdzić ładowanie w tej sesji. Gdy w dozwolonym slocie trwa ładowanie według zwykłego EMS, TOP BALANCE przejmuje dodatnią nastawę bez zerowania, po sprawdzeniu faktycznej mocy ładowania, stanu Grid Charge i rejestru prądu z uwzględnieniem historii poleceń. W razie niższego limitu prąd można najpierw bezpiecznie ograniczyć; nowy cel SoC nie jest zapisywany przed potwierdzeniem bezpiecznego prądu. Rozładowanie nie potwierdza spadku prądu ładowania. Nowe sesje w panelu korzystają z zapisanej listy encji prądu modułów. Lista przetrwa restart HA, a bieżąca sesja zachowuje kopię przypisań z chwili uruchomienia. Po potwierdzeniu ładowania ocenie podlega wartość bezwzględna niezaokrąglonego odczytu każdego modułu. Wszystkie odczyty muszą być w amperach, mieć najwyżej 30 sekund i być ściśle poniżej progu, domyślnie 2 A na moduł. Brak odczytu blokuje oznaczenie sukcesu. Zapisane wcześniej sesje bez listy modułów zachowują poprzedni warunek uzgodniony przy uruchomieniu, oparty na mocy i napięciu całego magazynu. Po osiągnięciu SoC utrzymuje lub obniża nastawę prądu, czekając na końcowy spadek prądu. Wyjątkiem jest wznowienie po przerwie ochronnej: dokładnie przy celu SoC można odtworzyć co najwyżej poprzednią dodatnią nastawę pomniejszoną przez bieżące limity, wyłącznie po potwierdzeniu zerowej nastawy, poprawnego napięcia poniżej limitu i pozostałych zabezpieczeń. Wyrównywanie ogniw realizuje BMS.

Pomiary napięcia i prądu w obliczeniach używają do dwóch miejsc po przecinku po sprawdzeniu zakresów i jednostek. Limity prądu są zaokrąglane w dół. Zabezpieczenia TOP BALANCE porównują progi z odczytem źródłowym, a zapisy respektują krok falownika. Pozostałe wartości pomiarowe zachowują dotychczasową dokładność. Nastawy odczytywane z rejestrów falownika, sygnały blokad, próg rezerwy i potwierdzenie osiągnięcia celu TOP BALANCE zachowują precyzję źródła. Liczniki energii są sumowane przed zaokrągleniem prezentacji. EMS nie odczytuje napięć poszczególnych cel.

## Dokumenty powiązane

[Instalacja](INSTALL.md) · [Taryfy](TARIFFS.md) · [Migracja i powrót](MIGRATION.md) · [Walidacja](VALIDATION.md) · [Archiwum specyfikacji](https://github.com/gaszu/deye-ems/blob/9c31606c64830fbc868c778e385cffb8cfe551c7/SPECIFICATION.md)

## Ryzyko i diagnostyka planu

Panel pokazuje SoC w P10/P50 przed terminem oraz ewentualny niedobór energii w chronionym oknie. Silnik ocenia osiągalność każdego celu osobno, a panel rozróżnia cel planu i cel używany przez regulator. Podniesienie celu ochronnego na podstawie nieosiągalnego planu wymaga ryzyka wyczerpania rezerwy. Diagnostyka odbiornika podaje dostępne i wykorzystane godziny Recorder oraz zakres osobnego profilu. Problemy telemetrii podczas startu i w czasie pracy są rozróżniane.

Przy doborze osobnych profili zużycia każdy licznik jest sprawdzany osobno. Kanał z brakami pozostaje w zużyciu łącznym. Profile mogą korzystać tylko ze wspólnych godzin, w których ich łączne zużycie mieści się w pomiarze domu.

Panel wylicza aktualny prąd ładowania z wartości mocy i napięcia DC baterii. Uwzględnia wszystkie źródła energii; przy rozładowaniu pokazuje 0 A, a przy braku świeżej wartości pokazuje kreskę.

Encje nastaw liczbowych HA zapisują opcje dla nowego koordynatora. Dotychczasowy koordynator stosuje poprzednie limity do czasu potwierdzonej pauzy, a wznowienie wymaga standardowej weryfikacji po zapisie.

### Starsze odczyty falownika

Standardowy limit wieku raportu napięcia baterii wynosi 240 sekund, również w TOP BALANCE. Standardowy limit użycia starszych odczytów faz wynosi 600 sekund od raportu. Starsze napięcie baterii w profilu Deye może pozostać ważne ponad ten czas, gdy moc GRID i baterii nadal mają świeże, zgodne czasowo raporty z tego samego urządzenia ESPHome. Starszy SoC może wtedy pozostać ważny, jeśli pochodzi z tego samego urządzenia. Każda kontrola ponownie sprawdza te warunki oraz dostępność, zakres i jednostkę zachowanych wartości. Jedna starsza faza LOAD wymaga świeżych odczytów pozostałych dwóch faz i mocy całkowitej z tego samego urządzenia oraz zgodności sumy do 50 W. Diagnostyka oznacza użycie starszej wartości i pokazuje jej rzeczywisty wiek. Sam ruch na pozostałych kanałach nie pozwala wykryć zamrożenia pojedynczego rejestru.

W trójfazowym układzie LOAD każda z faz portu GRID (L1, L2 lub L3) może skorzystać ze starszego odczytu do 600 s. Świeże odczyty pozostałych dwóch faz, sumy GRID i mocy baterii muszą pochodzić z tego samego urządzenia ESPHome i mieścić się w oknie synchronizacji. Suma trzech faz musi zgadzać się z odczytem całkowitym do 50 W. Diagnostyka zachowuje rzeczywisty wiek odczytu. Dla dwóch starszych faz zgodność bilansu potwierdza wyłącznie ich sumę. Diagnostyka oznacza oba ostatnie odczyty i pokazuje ich wiek, a sterowanie nadal wymaga potwierdzenia wartości poszczególnych faz. Układ z zewnętrznym CT nadal wymaga synchronizacji jego pomiarów z portem GRID.

Ostatni prawidłowy odczyt 0 W jednej fazy LOAD może pozostać użyteczny po upływie 600 sekund. Wymaga świeżych raportów sumy i dwóch pozostałych faz z tego samego urządzenia, zgodnych czasowo i spełniających tolerancję bilansu 50 W. Każda kontrola sprawdza te warunki ponownie.

Styl panelu jest zapisywany niezależnie od nastaw sterowania. Wybór z instalacji jest domyślny do chwili zmiany w sekcji „Wygląd panelu”.

W trójfazowym Zero Export To Load regulator liczy budżet z sumarycznej mocy LOAD i kontroluje bieżący import przez sumaryczne internal CT. Nierówny rozkład faz i stan przełącznika Asymmetric Phase Feeding nie zmieniają tego rachunku. W trójfazowym Zero Export To CT budżet portu GRID jest kontrolowany na sumarycznym internal CT, a budżet przyłącza na sumarycznym external CT. Różnica sum CT i GRID służy do wydzielenia odbioru między licznikami z łącznego odczytu Deye Load Power. Fazy nadal służą do kontroli zgodności każdej sumy i kierunku pomiarów. W układzie 3/3 wyjątek dotyczy jedynie porównania CT−GRID faz z rozłącznych grup: raporty każdej grupy mają odstęp najwyżej 1 s, grupy dzieli ponad 1 s, wszystkie raporty są świeże i mieszczą się w istniejącym limicie 20 s. Jeśli oba niezależne pomiary sumaryczne przechodzą wszystkie kontrole (wraz z właściwym kierunkiem bilansu i obciążeniem LOAD), ujemna różnica pojedynczej fazy jest wówczas ostrzeżeniem diagnostycznym, nie blokadą. W tej sytuacji nie odejmuje się rozbieżnych różnic faz od LOAD; tylko estymacja sumaryczna wyjścia jest miarodajna. Ujemna różnica sum, niespójna suma faz, ujemne różnice faz w raportach z tej samej chwili, nadmierny odstęp, nieprawidłowa jednostka i brak pomiaru zachowują dotychczasowe blokady. Układy z falownikiem jednofazowym nie korzystają z wyjątku. Wszystkie limity sumaryczne, prądowe i BMS pozostają bez zmian. Łączny zapas przyłącza wynosi 0,5 kW. Moc wyjściowa na fazę z katalogu opisuje zdolność konwersji przy obciążeniu asymetrycznym. Odczyt fizycznego LOAD może zawierać przepust z sieci. W obu trybach trójfazowych limit mocy czynnej portu GRID pozostaje sumaryczny. Dla SG04LP3-EU i SG05LP3-EU-SM2 instrukcje opisują ustawienie Asymmetric phase feeding jako wyrównanie poboru z sieci przy niesymetrycznym obciążeniu LOAD w pracy sieciowej. W Zero Export To CT zewnętrzne odbiory mogą zmienić rozkład faz zmierzony przy przyłączu. [Instrukcja SG04LP3](https://www.deyeinverter.com/deyeinverter/2026/03/19/BManualSUN-5-12K-SG04LP3-EU20260319en.pdf#page=45) · [Instrukcja SG05LP3](https://www.deyeinverter.com/deyeinverter/2026/10/30/BManualSUN-3-12K-SG05LP3-EU-SM220261029en.pdf#page=45) W obu trybach trójfazowych budżet przetwarzania pochodzi z łącznej mocy falownika, z jednym zapasem 500 W dla modelu katalogowego. Konkurujące limity są porównywane przez wybór niższego, więc zapasy się nie sumują.

Potwierdzenie modelu katalogowego ustawia jego moc na fazę w sekcji „Limity używane przez EMS”. Przy falowniku jednofazowym moc na fazę nie przekracza ustawionego limitu łącznego falownika.

## Trwały niedobór produkcji PV

EMS porównuje świeżą łączną moc PV z P50 w bieżącym półgodzinnym przedziale, po przeliczeniu profilu referencyjnego na moc instalacji. Porównanie jest aktywne przy prognozie co najmniej 300 W oraz 10% mocy instalacji. Jeżeli przez 30 minut aktualne pomiary wynoszą najwyżej 10% P50, plan doładowania i bilans energii liczą oba scenariusze (P10 i P50) z zerową produkcją. Stan niedoboru pozostaje aktywny w nocy oraz po restarcie po zapisaniu stanu. Przywrócenie prognozowanej produkcji wymaga 30 minut pomiarów co najmniej 35% P50 przy użytecznej prognozie dziennej. Przerwa ponad 90 sekund, odczyt przywrócony z pamięci albo niedostępne dane przerywają zbieranie dowodów. Sam pomiar nie określa przyczyny niedoboru. Prognoza źródłowa zachowuje własne wartości i nadal przechodzi walidację, a plan podlega dotychczasowym ograniczeniom taryfy, przyłącza, falownika i BMS.

Przypisanie pomiaru mocy PV ma oddzielny kontekst wykrywania niedoboru. Uaktualnienie domyślnego przypisania nie zmienia zapisanego trybu pracy silnika.

**Prognoza modelu** i górna belka EMS pokazują świeży pomiar PV oraz źródłowe P10 i P50 z bieżącego półgodzinnego przedziału po przeskalowaniu na moc instalacji. Brak wartości jest widoczny oddzielnie dla każdego odczytu. Kliknięcie pomiaru otwiera źródłową encję, a każde z P10 i P50 otwiera historię własnego czujnika Recorder. Bilans planu może w tym samym czasie używać 0 kW jako założenia ochronnego. Wykrywanie niedoboru i powrotu produkcji nadal opiera się na porównaniu pomiaru z P50. Po zachodzie, ustalonym ze stanu encji Słońce w Home Assistant, panel podaje informację o nocy, a silnik przerywa zbieranie dowodów niedoboru lub powrotu PV. Bez tej encji prognoza 0 kW lub niewielka prognozowana produkcja daje neutralną informację. Brak danych, bieżący niedobór i powrót produkcji mają własne komunikaty.

Górny pasek oraz encja „Komunikat silnika” pokazują błędy wykonania i ważne powody wstrzymania sterowania, w tym brak zapasu na przyłączu lub porcie GRID, brak pomiarów i przerwy TOP BALANCE. Pole w osobnym panelu pokazuje wszystkie aktywne komunikaty w kolejności: blokady i błędy, korekty wymagające reakcji, bieżąca praca silnika. Puste grupy są pomijane. Zielony oznacza informację, pomarańczowy ostrzeżenie, a czerwony błąd lub blokadę. Przy nieaktualnym odczycie panel informuje o oczekiwaniu na stan silnika. Stan panelu jest pobierany po zmianie natywnej encji komunikatu lub trybu EMS i co 5 s niezależnie od tych zdarzeń. Jedno żądanie naraz; po 8 s bez odpowiedzi panel oznacza utratę aktualności i automatycznie ponawia odczyt. Po powrocie do karty pobiera aktualny stan, a w trakcie edycji taryfy aktualizuje górną belkę bez wymiany formularza. Czas decyzji pozostaje czasem raportu silnika, nie czasem odczytu przez przeglądarkę. Przeliczanie planu w tle nie zasłania bieżącego pomiaru baterii ani oczekiwania na następne polecenie. Potwierdzone ładowanie baterii nie jest dowodem ładowania z sieci; ograniczenie nastawy nie oznacza fizycznego zatrzymania. Interwały i zabezpieczenia sterowania falownikiem nie zmieniają się.

Brak osobnej mocy referencyjnej w trybie skalowania oznacza użycie mocy paneli PV, również w metadanych planu i kontroli zgodności pamięci podręcznej. Jawna moc referencyjna jest zachowywana.

EMS sprawdza wszystkie sześć godzin TOU przed korektą i po niej. Brak odczytu, czas raportu z przyszłości lub nieprawidłowa kolejność godzin blokują doładowanie. Gdy stan encji „Komunikat silnika” przekroczyłby 255 znaków, EMS pokazuje skrót i zapisuje pełne teksty w atrybucie `komunikaty`. Przed wywołaniem usługi zapisu godziny EMS ponownie porównuje cały odczyt z zestawem sprzed zapisu dziennika. Sprawdza też kolejność po proponowanej zmianie. Następny krok wymaga zgodności całego programu pośredniego. Kontrola zerowego prądu i wyłączonego Grid Charge nadal obowiązuje.

Po uruchomieniu EMS sprawdza ustawienia falownika na podstawie bieżącego odczytu z Home Assistanta. Komunikaty o ustawieniach z poprzedniego uruchomienia pozostają w historii encji. Odczyty oznaczone jako odtworzone lub niedostępne nie potwierdzają rozbieżności ani zgodności. Komunikat startowy znika po zgodnym odczycie. Ostrzeżenie o godzinie startu slotu TOU znika po zgodnym odczycie z HA, także po przerwie w komunikacji. Każdy slot jest sprawdzany oddzielnie. Raport musi pochodzić co najmniej z chwili wykrycia rozbieżności. Potwierdzona korekta innej nastawy wykryta później w trakcie sterowania pozostaje widoczna do zamknięcia przez użytkownika lub do kolejnego uruchomienia.

Przeładowanie ustawień utrzymuje program TOU i bieżący limit prądu. Po przeładowaniu EMS sprawdza warunki aktywacji i stosuje nastawę wyznaczoną przez aktualny plan oraz zabezpieczenia.

Odczyt Solar Sell służy do informowania o ustawieniu eksportu nadwyżek PV. Nie jest warunkiem aktywacji ani wysyłania nastaw ładowania.

Aktywne sterowanie uzgadnia jawnie zarządzane rejestry Deye. Tryb pracy wynika z ustawionej topologii, EMS wymaga włączonego TOU i priorytetu Load First, a Battery Low SOC odpowiada zapisanej rezerwie. Zapis podstawowych nastaw i godzin TOU wymaga poprawnych odczytów, wyłączonego Grid Charge we wszystkich slotach i potwierdzonej nastawy 0 A. EMS ponownie sprawdza te warunki po trwałym zapisaniu próby. Podczas TOP BALANCE utrwala przerwę sesji przed zerowaniem prądu i odrzuca wcześniejsze potwierdzenie ładowania. Po zgodnym raporcie trybu i godzin zezwala na ponowne rozpoczęcie ładowania w tej samej sesji. Próg końcowy jest ponownie sprawdzany po pomiarowym potwierdzeniu ładowania. Obserwacja służy wyłącznie do odczytu rozbieżności. Solar Sell i asymetria faz pozostają nastawami falownika. Ostrzeżenia o godzinach TOU są automatycznie usuwane po powrocie zgodności. Zgodny raport HA potwierdza stan encji.

Komunikat o oczekiwaniu na okno występuje tylko przy potwierdzonym zamknięciu okna. Blokada falownika i harmonogramu TOU oraz wstrzymanie sterowania mają osobne komunikaty.

Historia zatrzymań zachowuje w pamięci trwałej pięć ostatnich wpisów. EMS zapisuje przyczynę zerowania nastawy lub wyłączenia Grid Charge w aktywnym slocie, SoC, dane pomiarów przy decyzji i odczyt nastawy sprzed polecenia. Zgodny albo rozbieżny raport HA z następnych 120 sekund jest pokazywany jako późniejszy odczyt. Wznowienie przez nowe polecenie dodatnie zamyka powiązanie ze wcześniejszym zatrzymaniem. Jeżeli HA odnotuje zmianę nastawy z dodatniej na 0 A bez powiązanego polecenia EMS, wpis wskazuje nieustalone źródło polecenia. Wynik usługi i stan encji HA pozostają oddzielnymi informacjami.

### Przełączniki Grid Charge i obserwacja

- Ręczne przejście do obserwacji przekazuje nastawę ładowania z sieci na poziomie 90% odczytanego limitu baterii, bez zmieniania przełączników slotów.
- Zapisana taryfa i jej program sezonowy wyznaczają godziny TOU oraz dozwolone stany Grid Charge. W aktywnym sterowaniu te nastawy są ponownie uzgadniane po rozbieżności.
- Gdy TOP BALANCE oddaje slot, przywraca stan Grid Charge właściwy dla zapisanej taryfy.

TOP BALANCE utrwala blokadę zakończenia i unieważnia wcześniejsze potwierdzenie ładowania przed zatrzymaniem ochronnym, m.in. z powodu nieaktualnego lub brakującego napięcia, limitu napięcia, BMS, pomiarów, GRID lub przyłącza. Sesja czeka na bezpieczne warunki wznowienia. Przed kolejną oceną spadku prądu wymaga nowej potwierdzonej dodatniej nastawy oraz raportów nowszych od polecenia, wykazujących ładowanie na poziomie progu lub wyżej. Rzeczywisty spadek prądu na limicie napięcia przed zatrzymaniem może nadal potwierdzić zakończenie, jeśli wszystkie pozostałe warunki są poprawne. Blokada pozostaje zapisana podczas restartu; zmiana slotu wymaga nowego potwierdzenia.

Wyłącznie podczas uruchamiania TOP BALANCE raport prądu modułu o dowolnej wartości może mieć więcej niż 30 sekund niezależnie od nastawy Deye. Jeżeli brak potwierdzenia trwającego ładowania w dozwolonym slocie, EMS odczytuje zerową nastawę przed przygotowaniem slotu i zapamiętuje własną dodatnią nastawę wysłaną w sesji. Przy przejęciu ładowania bez zerowania zapisuje równoważny punkt odniesienia po odczycie nowego celu SoC i dodatniej nastawy. Potwierdzenie ładowania wymaga zgodnego odczytu tej nastawy oraz raportów mocy baterii i prądu modułów nowszych od polecenia lub punktu przejęcia. Próg końcowy obowiązuje dla raportów nowszych od zapisanego potwierdzenia. Po zmianie slotu EMS ponawia przygotowanie i potwierdzenie ładowania. EMS zapisuje czas decyzji o zakończeniu przed przywróceniem nastaw i przenosi go do wyniku po przywróceniu. Starsze wyniki mogą nie mieć czasu.

Panel i osadzona karta pobierają arkusz z paczki integracji pod `/deye_ems_static/appearance.css`. Opcjonalny arkusz `/local/deye-ems/appearance.css` jest pobierany równolegle i stosowany na końcu. Przeglądarka pobiera arkusze raz na dokument, z pominięciem pamięci podręcznej i ograniczeniem czasu. Style obowiązują w Shadow DOM panelu, a błąd pobrania pozostawia wbudowane wartości. Stały identyfikator elementu panelu pozwala zachować rejestrację HA przy aktualizacji samego wyglądu.

Techniczne encje poszczególnych komórek i punktów wykresów pozostają źródłami historii Recorder. Ich ustawienie widoczności nie uczestniczy w obliczeniach ani w sterowaniu.

W **Diagnostyka → Zatrzymania doładowania** wpis „Ostatnie zatrzymanie · historia” opisuje zdarzenie z podanego czasu. Gdy EMS nie potwierdzi zgodności trybów, zapisuje nazwę ustawienia, encję, odczyt i wymaganą wartość. Sekcja „Tryby falownika teraz” pokazuje osobno aktualny wynik kontroli Time of Use, priorytetu energii i trybu pracy. Brak świeżych danych nie oznacza potwierdzenia zgodności. Starsze wpisy mogą nie zawierać szczegółów.
