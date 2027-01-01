# Taryfy i harmonogram sterowania Deye EMS

Po potwierdzeniu umowy w sekcji **Taryfa energii** obok zapisanej taryfy pojawia się przycisk **Zmień taryfę**. Podniesienie maksymalnego celu do 100% nie zmienia godzin, zasad TOU ani dostępności ładowania w strefach.

W 4.3.0 pogoda i historia produkcji mogą przesunąć granice sezonowego zapasu energii do 21 dni w obie strony. Nie przesuwają stref G13, zegara, godzin TOU ani przyspieszonego ładowania przed godziną 16. Bez korekty przy domyślnych datach udział zimowy 1 kwietnia o północy wynosi 50%. Przy korekcie o −14 dni ta sama wartość wypada 18 marca, a harmonogram taryfowy nadal wynika z kalendarza operatora.

Sekcja **Taryfa energii** pokazuje ostatnią zapisaną taryfę odczytaną z Home Assistanta oraz bieżący wybór w kreatorze. Zapisana wartość odświeża się po odczycie konfiguracji z HA.

W zakładce **Prognoza modelu → Plan do 07:00** oś czasu kończy się najbliższej 07:00 w Polsce. Od 16:00 do rana pokazuje poprzedzający wieczór. Pomiar jest linią ciągłą, prognoza przerywaną. Wiersze pod osią rozdzielają historię i dalszy plan. Strefa informuje o taryfie. Samo pozwolenie na ładowanie z sieci nie potwierdza przepływu. Panel informuje o osiągnięciu dolnego progu SoC EMS oraz o zmierzonym poborze z sieci z oznaczeniem taniej, drogiej lub całodobowej strefy; uwzględnia kalendarz świąt i zegar licznika. Rozwiń szczegóły, aby sprawdzić reguły i wartości z poszczególnych przedziałów. Godziny sterowania pozostają bez zmian.

Opis dotyczy wydania [Deye EMS 5.2.6](https://github.com/gaszu/deye-ems/releases/tag/v5.2.6). Nową konfigurację można zapisać dla **TAURON Dystrybucja G11, G12, G12w lub G13**. Wybierz profil zgodny z umową i potwierdź zegar licznika. EMS używa profilu do planowania i sterowania ładowaniem. Rozliczenie energii odbywa się zgodnie z umową z dostawcą. [Dostępne profile](custom_components/deye_ems/tariff_settings.py)

Podczas zmiany programu TOU wszystkie sześć godzin musi tworzyć ściśle rosnący ciąg. EMS nie przyjmuje raportu z przyszłości, nawet gdy podana w nim godzina pasuje do taryfy.

W aktywnym sterowaniu EMS przywraca godziny TOU i stany Grid Charge z wybranej taryfy. Komunikat o wykrytej rozbieżności pokazuje godzinę lub stan odczytany oraz oczekiwany. Ostrzeżenie o godzinie startu slotu TOU znika po zgodnym odczycie z HA, także po przerwie w komunikacji. Każdy slot jest sprawdzany oddzielnie. W obserwacji integracja pokazuje rozbieżności bez przywracania nastaw.

TOP BALANCE przejmuje Grid Charge wyłącznie swojego slotu. Po zakończeniu w tym samym dozwolonym slocie EMS może bez zerowania zachować bezpieczne trwające ładowanie, gdy SoC pozostaje poniżej bieżącego celu zwykłego planu i plan nadal wymaga energii. Pozostałe sloty nadal podlegają zapisanej taryfie. Jeśli trzeba skorygować godziny TOU, EMS wstrzymuje ładowanie w sesji do potwierdzenia przełączników, 0 A i poprawnych godzin.

Każde dozwolone okno może wykorzystać dostępny zapas mocy po potwierdzeniu trwającego ładowania i potrzeby dalszego doładowania. Profil i plan nadal wyznaczają zgodę na ładowanie, czas rozruchu oraz cel SoC.

## Godziny zapisane w profilach EMS

Godziny w tabeli odnoszą się do wybranego zegara taryfowego. Profile TAURON G11, G12, G12w i G13 oraz wcześniej zapisane G12as i G13s mają ciągły zakres ważności od 1 stycznia 2026 do 31 grudnia 2027 r. na podstawie [kalendarza TAURON 2027](https://www.tauron-dystrybucja.pl/-/media/offer-documents/dystrybucja/aktualna-taryfa/wyciag-dla-odbiorcow-g-z-taryfy-td-sa-2027.ashx). Identyfikatory profilów z 2026 r. pozostają bez zmian, aby zachować istniejące konfiguracje i ciągłość prognozy. Pozostałe historyczne profile zachowują dotychczasowe daty ważności. EMS automatycznie pobiera potwierdzone odnowienia TAURON na kolejne lata. Po upływie ważności bez nowego potwierdzenia EMS blokuje sterowanie oparte na wygasłym profilu; nie wymyśla nowych godzin. [Katalog profili i źródeł](custom_components/deye_ems/tariff_profiles.json)

| Profil | Okna taryfowe używane przez EMS | Weekendy i święta ustawowe |
| --- | --- | --- |
| **G11** | Jedna strefa przez całą dobę. | Ta sama strefa każdego dnia. Panel opisuje ją jako taryfę jednostrefową. |
| **G12** | Niższa strefa 13:00–15:00 oraz 22:00–06:00. | Te same godziny każdego dnia. |
| **G12w** | W dni robocze niższa strefa 13:00–15:00 oraz 22:00–06:00. | Niższa strefa przez całe soboty, niedziele i święta ustawowe w zegarze licznika. |
| **G13** | Szczyt poranny 07:00–13:00. Szczyt wieczorny 16:00–21:00 od października do marca oraz 19:00–22:00 od kwietnia do września. Pozostałe godziny są pozaszczytowe w harmonogramie EMS. | EMS stosuje te same godziny sterowania przez cały dany sezon. |

## Automatyczne odnowienie kalendarza TAURON

EMS raz dziennie sprawdza [zweryfikowane dane roczne](tariffs/tauron_annual_updates.json) z własnego repozytorium i zachowuje ostatni prawidłowy katalog w trwałym magazynie danych HA. Nie jest potrzebne ponowne przejście kreatora, pobieranie integracji co roku ani restart w noc sylwestrową. Brak internetu nie usuwa już zweryfikowanego okresu. Przedłużenie ważności dotyczy tylko sześciu dotychczas potwierdzonych profilów TAURON. Nie zmienia wybranego profilu ani jego trwałego identyfikatora, umowy, zegara, godzin TOU, rezerwy SoC ani pracy G13 we wszystkie dni sezonu.

Weryfikator korzysta z [oficjalnego wykazu taryf TAURON Dystrybucja](https://www.tauron-dystrybucja.pl/uslugi-dystrybucyjne/stawki-oplat-dystrybucyjnych), pobiera wyciąg dla odbiorców G i sprawdza numer decyzji URE, datę jej wydania, pełny nowy rok, reguły stref i warunki oraz kolejność stawek dystrybucyjnych. Do katalogu trafia tylko informacja o zweryfikowanej ważności, z adresem i skrótem źródłowego dokumentu. Jeśli godziny, warunki umowy, kolejność stref albo układ dokumentu się zmienią, potrzebna jest weryfikacja nowej taryfy i wydanie EMS. Nie są automatycznie stosowane nieznane zasady ani nowe ceny.

Na 45 dni przed upływem zweryfikowanej ważności, gdy nie ma jeszcze kolejnego roku, panel informuje o oczekiwaniu na potwierdzony kalendarz. Dotychczasowy działa do ostatniego zweryfikowanego dnia; po nim mechanizm pozostaje bezpiecznie zablokowany aż do potwierdzenia. Stawki z indywidualnej umowy w porównaniu kosztów trzeba nadal sprawdzać oddzielnie.

*English:* The data-only updater downloads verified date extensions daily, retains the last valid data offline and preserves IDs, TOU clocks, meter confirmation, SoC reserves and the every-day G13 control policy. Actual changes to hours, conditions or rate ordering are not installed blindly; they require a reviewed EMS release. The panel warns 45 days before expiry. User-specific prices remain separate.

## Zegar licznika i rodzaj dnia

- **Czas lokalny** stosuje godziny stref bezpośrednio w strefie Europe/Warsaw, z automatyczną zmianą czasu.
- **Stały CET** stosuje UTC+01:00 przez cały rok. Latem granice stref mogą wypadać o godzinę później na lokalnym zegarze. Doba widoczna w panelu jest warszawska, więc przy stałym CET może obejmować fragmenty dwóch dat taryfowych.

W sekcji **Plan na dziś i jutro** panel oznacza dzień roboczy, weekend albo święto ustawowe według daty lokalnej. Komunikat **Tania strefa przez całą dobę** pojawia się, gdy niska strefa potwierdzonego harmonogramu faktycznie pokrywa całą dobę widoczną w panelu. Dzień wolny udzielony indywidualnie przez pracodawcę nie jest świętem ustawowym w kalendarzu EMS.

## Wpływ taryfy na plan i falownik

Plan TOU podpisuje godziny według programu taryfowego. Dla G13 w szablonie zimowym dwa ostatnie wpisy zaczynają się o 16:00 i 21:00, a w letnim o 19:00 i 22:00 przy zegarze lokalnym. Dodatkowe podziały do sześciu slotów nie oznaczają zmiany ceny. Okres obliczeń PV nie zmienia tych godzin.

Przy kompletnych stawkach panel automatycznie dobiera źródło poboru i odczytuje zakończone godziny po otwarciu zakładki, po zmianie danych oraz w nowej godzinie. Odświeżenia telemetrii w tej samej godzinie nie powtarzają udanego zapytania. Po błędzie panel może ponowić próbę po pięciu minutach. Ręczne odświeżenie pozostaje dostępne. Rok rozliczenia wybiera cennik automatycznie.

Porównanie kosztów liczy różnicę **koszt wariantu − koszt G13**. Kwota dodatnia oznacza oszczędność na G13. W prawej kolumnie panel podaje kwotę oraz procent liczony względem kosztu taryfy porównawczej. Przy koszcie porównawczym 0 zł procent jest niedostępny. Domyślne stawki brutto pochodzą z [taryfy TAURON Sprzedaż](https://bip.ure.gov.pl/download/3/20340/TauronSprzedaz.pdf#page=9) oraz [taryfy TAURON Dystrybucja](https://www.tauron.pl/-/media/offer-documents/produkty/tarcza/2022_02_01_TS-GZE_InfCenyBruttoWycTarTD_G_BAZA.ashx#page=1) na 2026 rok i dotyczą taryfy sprzedawcy poza obszarem gliwickim. Uwzględniają akcyzę, VAT, zmienną stawkę sieciową, opłatę jakościową, OZE i kogeneracyjną. Dla 2027 r. obowiązują [decyzja URE, pkt 5.1](https://bip.ure.gov.pl/download/3/21400/TauronSprzedaz.pdf#page=11) oraz [dystrybucja brutto](https://www.tauron-dystrybucja.pl/-/media/offer-documents/dystrybucja/aktualna-taryfa/stawki-brutto-w-grupach-g-na-rok-2027.ashx). Zmienione stawki dotyczą całego porównywanego okresu. Wynik obejmuje koszt zmienny importu, bez opłat stałych i rozliczenia eksportu. G13 i G12w stosują do rozliczeń niską strefę w weekendy i święta. Po udanym przeliczeniu przeglądarka zapamiętuje licznik dla tej instancji HA i zwija pole wyboru. Użyj przycisku **Zmień encję**, aby wskazać inny licznik. Po przeliczeniu panel zwija też stawki. Przycisk **Zmień stawki** otwiera edycję z osobnym wierszem dla każdej taryfy. Po odświeżeniu strony pola nadal są zwinięte, a przeglądarka pamięta ostatnie użyte stawki dla danego roku. Porównanie stosuje stawki za energię pobraną po wyczerpaniu wirtualnego magazynu w systemie opustów.

W **TAURON G12, G12w i G13** próg SoC Deye w tanim slocie odpowiada celowi na najbliższy szczyt. Dom może wykorzystywać energię powyżej tego progu. W szczycie obowiązuje minimalna rezerwa EMS, co pozwala wykorzystać przygotowaną energię. EMS używa kolejnych celów dla slotów porannych i popołudniowych. Gdy prognoza jest niedostępna, stosuje cel zachowawczy. W G12w przy całodobowej niskiej strefie używa punktu kontrolnego pogody, jeśli rzeczywisty początek droższej strefy jest poza horyzontem planu. Ten mechanizm obejmuje również wcześniej zapisane profile G12as i G13s z potwierdzonym harmonogramem. G11 przed zapisaniem własnego harmonogramu używa jednej ciągłej strefy o sześciu technicznych slotach. W okresie utrzymywania celu wszystkie sloty otrzymują bieżący cel planisty ograniczony skonfigurowanym maksimum, także po ustawieniu prądu 0 A. Gdy plan przewiduje zwykłe korzystanie z magazynu bez utrzymywania celu (np. normalna praca letnia), obowiązuje minimalna rezerwa EMS. Przed zwiększeniem prądu EMS potwierdza dokładny odczyt celu w aktywnym slocie. Przy osiągnięciu celu regulator od razu żąda 0 A Max A Grid Charge; zachowuje histerezę 5 p.p., zabezpieczenia i osobny TOP BALANCE.

### Własny harmonogram G11

Po wybraniu G11 przejdź do zakładki Harmonogram G11. Zapisz sześć slotów, pierwszy o 00:00, kolejne ściśle rosnące w lokalnym zegarze falownika. Każdy ma SoC oraz tryb ładowania/utrzymania (Grid Charge WŁ.) lub zasilania z magazynu do progu (Grid Charge WYŁ.). Tylko slot ładowania ma opcjonalne pole prądu z sieci w A. Puste pole Auto zachowuje regulację, wpisana wartość jest dodatkowym ograniczeniem globalnej nastawy Max A Grid Charge w aktywnym slocie. Pobór domu zmniejsza dostępną moc przyłącza, a BMS i falownik mogą zgłosić niższy limit; EMS uwzględnia je podczas regulacji. Osiągnięcie progu SoC zatrzymuje ładowanie z sieci (0 A). Po zapisaniu w aktywnym EMS program jest potwierdzany przez sześć odczytów godzin, SoC i przełączników, przy 0 A przed zmianą. Bez kompletnej tabeli EMS tylko obserwuje istniejące nastawy Deye; żadna godzina, SoC, flaga Grid Charge ani prąd nie są zmieniane. Zapis po ręcznym STOP nie przejmuje sterowania. Zmiana sezonów i planista nie mogą nadpisać celów klienta; prognoza tylko symuluje jego wybór. Nagłówek zapisanego harmonogramu pokazuje aktywny slot i jego cel zamiast okresu EMS. Wymagany jest ważny, potwierdzony profil G11, rezerwa EMS i maksymalny cel ograniczają nastawy, TOP BALANCE oraz zabezpieczenia mają pierwszeństwo. Taryfa nadal ma jedną strefę; własne sloty to harmonogram użytkownika, nie strefy operatora.

Kalendarz wskazuje, w których przedziałach planer może rozważyć ładowanie z sieci. Planer wylicza cele SoC na podstawie prognozy PV, historii zużycia i rezerwy baterii. Jeżeli ma odpowiednią historię, może wyliczyć inny cel dla weekendu nawet przy jednakowych godzinach sterowania G13. Prognoza zużycia nie zmienia reguł taryfy.

Sześć slotów TOU falownika odwzorowuje techniczny szablon doby. Podział na sloty może rozdzielić jedną strefę taryfową na kilka części. Grid Charge zależy od dopuszczenia danego slotu oraz warunków sterowania. Bieżący prąd EMS dobiera z uwzględnieniem celu i limitów instalacji oraz BMS. Sam komunikat o taniej strefie przez całą dobę nie oznacza ciągłego ładowania. [Opis regulacji i konfiguracji](INSTALL.md)

## Istniejące profile i archiwum

Silnik zachowuje wcześniej zapisane profile zgodnie z ich dostępnością, ważnością i regułami. Dotychczasowy własny harmonogram `legacy_g13` jest oddzielnym profilem od TAURON G13. Pełny katalog, w tym profile innych operatorów, jest dostępny w źródłach. Historyczne zestawienia i źródła są dostępne w archiwalnej wersji dokumentu. [Katalog profili](custom_components/deye_ems/tariff_profiles.json) · [Archiwalna dokumentacja](https://github.com/gaszu/deye-ems/blob/c20c92cac6ffbd62432102594d39d0a02f7487ef/TARIFFS.md)

W zimowym oknie G13 13:00–16:00 EMS ładuje do popołudniowego celu z możliwie wysokim bezpiecznym prądem. Po dojściu do celu zatrzymuje ładowanie i wznawia je po spadku o 5 p.p. w otwartym oknie.

W trybach Zero Export To Load i Zero Export To CT ostatni odrzucony bilans w Diagnostyce pomiarów pokazuje przyczynę z chwili błędu. Wpis może podawać źródła rozbieżnych czasów raportowania, moc całkowitą i sumę faz albo różnicę CT − GRID na wskazanej fazie. Bieżący wynik kontroli jest wyświetlany osobno.

### Przełączniki Grid Charge i obserwacja

- Ręczne przejście do obserwacji przekazuje dokładną odczytaną nastawę maksymalnego prądu Deye (w zakresie i kroku encji), bez zmieniania przełączników slotów.
- Zapis taryfy i sezonowa zmiana programu synchronizują godziny TOU oraz domyślne stany Grid Charge. Panel pokazuje trwałe rozbieżności dla pozostałych ręcznych zmian.
- Gdy TOP BALANCE oddaje slot, przywraca stan Grid Charge właściwy dla zapisanej taryfy.

## Cennik i kopia lokalna

Wbudowany katalog obejmuje pełne lata 2026 i 2027. Cena zmienna to sprzedaż netto z akcyzą i VAT oraz dystrybucja brutto z opłatami jakościową, OZE i kogeneracyjną. W 2027 r. G11 kosztuje 0,96386 zł/kWh. Porównaj swoją umowę. Po przeliczeniu własne ceny mają pierwszeństwo w tej przeglądarce dla instancji i roku. „Przywróć automatyczne” usuwa wyjątek.

Przy starcie i co 12 godzin HA sprawdza publiczny plik [tauron_prices.json](custom_components/deye_ems/tauron_prices.json) na main. Opiekun projektu dodaje komplet sprawdzonych danych na kolejny rok bez wydawania integracji. Żądanie HTTPS nie wysyła konfiguracji ani pomiarów. Limit wynosi 32 KiB i 8 sekund. Katalog może tylko rozszerzyć zweryfikowaną kopię lokalną. Brak ceny dla roku wstrzymuje obliczenia do aktualizacji lub podania własnych stawek. Godziny taryf mają oddzielny mechanizm weryfikacji.

## Pomiar poboru dla obu porównań

EMS sprawdza zapisaną topologię i zgłoszony tryb falownika. Przy Zero Export To Load wykorzystuje licznik importu na GRID, a przy Zero Export To CT pomiar całego przyłącza na CT. Licznik portu GRID nie zastępuje CT. Można wskazać własny licznik energii na przyłączu; jeśli jego dane są niepełne lub sprzeczne z pomiarem, EMS szuka właściwego źródła. Gdy nie ma odpowiedniego licznika, wykorzystuje dostępne statystyki mocy pobieranej (najpierw pięciominutowe, później godzinowe) i oznacza wynik jako szacunek. Nie uzupełnia braków zerami. Zmiana kierunku wewnątrz przedziału może zaniżyć wynik z mocy; nie jest to licznik rozliczeniowy. Szacunek nie jest potwierdzoną oszczędnością EMS.

## Symulacja TOU

Zapisz sześć slotów TOU przyciskiem „Zapisz parametry symulacji”. Wybierz daty Od i Do, kliknij „Zastosuj”, a następnie „Oblicz oszczędności”. Obie daty są włączne, a zakres obejmuje maksymalnie 31 dni. Dla dzisiejszego dnia brane są zakończone godziny. EMS odczytuje historyczne pomiary z Recorder w Home Assistant, także z czasu przed aktualizacją; nie tworzy własnej kopii historii symulacji. Zapis parametrów nie wymaga dostępności pomiarów. Po rozpoczęciu obliczeń panel pokazuje informację o pobieraniu danych, a po zakończeniu wynik lub konkretną przyczynę braku wyniku. Wynik uwzględnia wyłącznie pełne godziny z potwierdzonym sterowaniem EMS, poprawnymi pomiarami, wiarygodnym SoC i kompletnymi danymi mocy oraz importu. Braki nie przerywają obliczeń dla pozostałych godzin. Panel podaje liczbę godzin wybranych, uwzględnionych i pominiętych oraz przyczyny. Ograniczenia bez historii są szacowane na podstawie aktualnych ustawień. Symulacja korzysta z rzeczywistych pomiarów PV, obciążenia i importu fizycznego z uwzględnieniem topologii. Dodatkowa generacja poza pomiarem może zniekształcić wynik.

Obsługiwane są strefy TAURON G11, G12, G12w i G13. Sloty działają według czasu warszawskiego, a obie strony mają ten sam zegar rozliczeń. Symulacja używa początkowego i końcowego SoC z historii skonfigurowanego falownika Deye (nie z bieżącego źródła BMS), pojemności, mocy falownika, rezerwy, napięcia, limitu ładowania BMS i zapasu przyłącza. Godzina bez wiarygodnych odczytów SoC na obu granicach lub z niemożliwym fizycznie skokiem SoC jest pomijana. Nie zastępujemy granic średnią. Nie zmienia bieżących źródeł sterowania. Przyjmuje symetryczne obciążenie ładowaniem, 96% sprawności PV do AC, 90% AC do DC i 95% w każdym kierunku magazynu. Każdy ciągły okres zaczynamy niezależnie od tego samego rzeczywistego SoC w obu wariantach, a na końcu wyrównujemy zapas. Nie przenosimy wirtualnej energii przez pominięte godziny. Jeśli jeden kończy z mniejszym zapasem, do jego kosztu doliczamy wyłącznie wartość brakującej energii. Wyceniamy ją według stawki taniej strefy (G11: całodobowej) z roku ostatniej rozliczonej godziny. Uwzględniamy straty ładowania: różnicę kWh w magazynie dzielimy przez 0,90 × 0,95. To umowne wyrównanie kosztów, nie dodatkowe rzeczywiste ładowanie. Różnica kosztów po wyrównaniu wskazuje, który wariant był korzystniejszy. Godziny bez potwierdzenia pracy EMS pomijamy; nie pomijamy błędnych decyzji przy poprawnych danych. Jeśli import jest szacowany z mocy, przedstawiamy szacowaną różnicę, nie potwierdzoną oszczędność. Bez rozliczeń eksportu, opustu, net-billingu i opłat stałych. Harmonogram symulacji nie zmienia sterowania ani fizycznego TOU.

Historia źródła ładowania wymaga pokrycia co najmniej 75% czasu i energii ładowania przez spójne odczyty, bez długich luk. Przy niepełnej historii stanów EMS sprawdza także pełne, zgodne pięciominutowe statystyki mocy. Sam import przy równoczesnej produkcji PV nie potwierdza ładowania z sieci.
