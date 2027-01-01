# Podgląd panelu Deye EMS

[Planista 48 h — syntetyczne okna i projekcje P10/P50](index.html?styl=techniczny&planista=48h#ems-forecast).

Na bieżącej gałęzi przechowujemy tylko trzy ostatnie galerie. Starsze wersje pozostają w tagach i archiwalnych wydaniach.

> Wszystkie zrzuty galerii pochodzą z bieżącego wydania 5.2.5 wyłącznie w kolorystyce Techniczny; dane syntetyczne. / All gallery screenshots show the current 5.2.5 release in the Technical palette with synthetic data.

W **Konfiguracja → Źródła danych → Bateria** otwórz [Edytuj encje](screenshots/5.2.5/technical/edycja-encji.png). Zmień napięcie na `sensor.deye_inverter_battery_voltage`, [sprawdź różnice](screenshots/5.2.5/technical/potwierdzenie-encji.png) i wróć do edycji albo potwierdź. Symulacja zmienia tylko dane strony.

W [podglądzie panelu](index.html?styl=techniczny) otwórz **Konfiguracja → Źródła danych → Wybierz profil**. W polu **Źródło danych baterii** wybierz **YamBMS** i kliknij **Pokaż przypisania dla prefiksu**. Porównaj [cztery encje przykładowego magazynu nr 2 w wersji 5.2.5](screenshots/5.2.5/technical/kreator-yambms.png). Rozwiń [Pozostałe źródła](screenshots/5.2.5/technical/kreator-zwiniety.png) i odczekaj co najmniej 10 sekund. Formularz pozostaje rozwinięty. Zapisz, wybierz źródło ręczne i zmień napięcie. Odświeżenie strony przywraca przykład.

[Plan do 07:00](index.html?styl=techniczny&plan=noc#ems-forecast) · [komputer](screenshots/5.2.5/technical/plan.png) · [telefon](screenshots/5.2.5/technical/plan-telefon.png). Wszystkie okresy „Co było” i „Co dalej” pozostają widoczne po odświeżeniu. Przykładowa noc używa zegara przeglądarki przed 07:00 czasu polskiego. Zrzuty przedstawiają godzinę 02:15 w stylu Technicznym. [Przykładowy wieczór z osiągniętym progiem 30%](index.html?styl=techniczny&plan=prog#ems-tariff) używa zegara przeglądarki w zimowym oknie 16:00–21:00 i syntetycznych pomiarów · [zrzut](screenshots/5.2.5/technical/plan-dolny-prog.png).

W [konfiguracji](index.html?styl=techniczny#ems-settings) sprawdź [zapisany model](screenshots/5.2.5/technical/falownik.png), [przypisania i odczyty](screenshots/5.2.5/technical/zrodla.png), [połączenie Solcast](screenshots/5.2.5/technical/solcast.png) i [oba cele 100%](screenshots/5.2.5/technical/limit-soc.png). Domyślnie zimowy cel wynosi 75%, a maksymalny cel z sieci 95%. Zobacz [komunikaty dla falownika jednofazowego](screenshots/5.2.5/technical/zrodla-komunikaty.png). Porównaj z [widokiem na telefonie](screenshots/5.2.5/technical/zrodla-telefon.png) i [źródłem prognozy PV](screenshots/5.2.5/technical/zrodla-pv.png).

[Wykres przepływów](screenshots/5.2.5/technical/przeplywy.png) · [Automatyczne porównanie G13](index.html?styl=techniczny&koszt=auto#ems-tariff). Wybierz odpowiednią sekcję w górnym menu. Dane są syntetyczne.

[Zima 22 grudnia](index.html?styl=techniczny&sezony=zima#ems-seasons) · [kalendarz](screenshots/5.2.5/technical/sezony.png). Analiza PV i retencja danych są stale widoczne; **Zmień daty** otwiera edycję terminów bazowych. Zapis retencji w tym podglądzie jest wyłącznie symulowany.

[Adaptacja terminu](index.html?styl=techniczny&sezony=adaptacja#ems-seasons) · [zrzut 5.2.5](screenshots/5.2.5/technical/sezony-pv.png). Dane syntetyczne pokazują przesunięcie o 14 dni na 18 marca i udział zimowy 50%. [Wariant bez korekty](index.html?styl=techniczny&sezony=przejscie#ems-seasons) pokazuje połowę przejścia 1 kwietnia. Dokładne obliczenia czasu i zapasu wykonuje silnik w HA.

W zakładce Sezony dobowe słupki uzysku i P50 z poprzedniego dnia korzystają ze wspólnej skali kWh, a znacznik P10 pokazuje wariant ostrożny. Przerwa oznacza brak pełnego dnia, nie zero. Pod nastawami retencji są liczniki pełnych pomiarów, zapisanych prognoz i par do porównań.

Kreator taryfy znajduje się w zakładce Konfiguracja; rozdziela bieżący wybór i zapisaną taryfę na danych syntetycznych. [Zrzut sekcji Taryfa energii](screenshots/5.2.5/technical/taryfa.png).

[Podgląd limitów modelu trójfazowego w motywie Technicznym](screenshots/5.2.5/technical/falownik.png).

Menu boczne EMS zawiera odnośniki do sekcji. Na telefonie jest dostępne pod przyciskiem „Sekcje”.

Kafelki układu pod podsumowaniem pokazują moc i kierunek przepływu portu GRID, a w trybie Zero Export To CT także przyłącza. Odczyty faz są na tych samych kafelkach. Niebieski grupuje odczyty odbiorów. W motywach Techniczny i Royal komunikaty Info mają zielony akcent, nagłówek i treść. Ostrzeżenia pozostają żółto-bursztynowe, a błędy i blokady czerwone.

Podgląd dokumentuje wydanie **5.2.5** i ładuje panel z bieżącego drzewa kodu. Wyśrodkowane zakładki mają zielono-turkusowy gradient i jasną ramkę aktywnej sekcji. Galeria pokazuje niebieskie karty i zielone przyciski motywu Techniczny. Na wąskim ekranie strzałki przewijają zakładki w obie strony. Kliknięcie zakładki przełącza zawartość panelu. Wspólny nagłówek pokazuje na środku zapisaną taryfę i stan EMS, przycisk sterowania po prawej. Techniczny używa zielonych przycisków z białymi napisami.

[Harmonogram G11 / UPS](index.html?styl=techniczny&g11=harmonogram) · [komputer](screenshots/5.2.5/technical/g11-harmonogram.png) · [telefon](screenshots/5.2.5/technical/g11-harmonogram-telefon.png). Podgląd używa danych syntetycznych, bez połączenia z Deye.

W Prognozie modelu odczytaj aktualną strefę, dopuszczalne okno i najbliższy cel EMS. Wykres pokazuje pomiar, prognozę i rezerwę, a zwięzłe wiersze szczegółów pozostają widoczne. / The Tariff view shows the current tariff zone, permitted charging window and next EMS target, with measured, projected and reserve levels on one chart.

W Sezonach komunikat korekty terminu jest bezpośrednio pod nagłówkiem. Wykres zaczyna się od ostatnich 14 dni, zakres całego archiwum jest dostępny z wyboru. Średnia 7 dni nie łączy luk.

Odświeżenie strony zachowuje ostatnią wybraną zakładkę w bieżącej sesji przeglądarki (ustawienia scenariusza syntetycznego nadal wracają do wartości początkowych). / Refresh restores the selected tab within the current browser session; the synthetic scenario still resets.

Podgląd dobiera identyfikator i wersję z załadowanego komponentu panelu, więc pokazuje interfejs z bieżącego drzewa kodu.

[Nieprawidłowe godziny TOU](index.html?styl=techniczny&diagnostyka=tou-invalid) · [komunikat o przyczynie wstrzymania](screenshots/5.2.5/technical/tou-invalid.png).

[Przykład ostrzeżenia startowego TOU](screenshots/5.2.5/technical/start-tou.png) pokazuje syntetyczny odczyt 07:05 przy wymaganej 07:00. Ostrzeżenie o godzinie startu slotu TOU znika po zgodnym odczycie z HA, także po przerwie w komunikacji. Każdy slot jest sprawdzany oddzielnie. Porównaj [stan przed korektą](index.html?styl=techniczny&diagnostyka=tou) i [stan po korekcie](index.html?styl=techniczny&diagnostyka=tou-ok).

[Podgląd zatrzymania doładowania po osiągnięciu maksymalnego SoC](index.html?styl=techniczny&diagnostyka=zatrzymanie) · [ostatnie zdarzenie i dostęp do historii](screenshots/5.2.5/technical/zatrzymanie-doladowania.png). [Podgląd po wznowieniu ładowania](index.html?styl=techniczny&diagnostyka=zatrzymanie-odzyskane#ems-diagnostics): wcześniejsze zatrzymanie jest historyczne (zrzut 5.2.5) · [zrzut](screenshots/5.2.5/technical/zatrzymanie-odzyskane.png).

[Podgląd komunikatu o uzgodnieniu nastaw w aktywnym EMS](index.html?styl=techniczny&diagnostyka=uzgodnienie) · [zrzut z przyciskiem zamknięcia](screenshots/5.2.5/technical/uzgadnianie-ustawien.png).

[Przykład wykorzystania mocy w aktywnym doładowaniu](index.html?styl=techniczny&diagnostyka=moc-ladowania) · [zrzut z dostępnym i żądanym prądem](screenshots/5.2.5/technical/dostepna-moc-ladowania.png).

[Przykład uzgadniania ustawień falownika podczas TOP BALANCE](index.html?styl=techniczny&diagnostyka=uzgodnienie-top-balance) · [zrzut z zachowaną sesją](screenshots/5.2.5/technical/uzgadnianie-top-balance.png).

Podgląd uruchamia ten sam komponent interfejsu co integracja, z przykładowymi
danymi i symulowanymi odpowiedziami. Nie łączy się z Home Assistantem,
Solcastem ani falownikiem. Nie wpisuj prawdziwych kluczy API.

Uruchom w katalogu głównym integracji:

```console
python -m http.server 8786 --bind 127.0.0.1 --directory .
```

- Panel: <http://127.0.0.1:8786/preview/>
- Przykład w szerokości telefonu: <http://127.0.0.1:8786/preview/phone.html>

Przełączniki nad panelem pozwalają porównać motyw, Zero Export To Load i Zero Export To CT, różne liczby
przedziałów taryfy i brakujące prognozy. Są to przykłady do oceny interfejsu;
nie zastępują kalendarza operatora obliczanego przez integrację.

Koło oznacza **cel ładowania** w przedziale dopuszczającym doładowanie albo
**minimalny zapas** w przedziale chronionym. Aktualny SoC i prognoza mają
osobne opisy. Brak danych pozostaje pustym wskaźnikiem, a cele zachowawcze
mają oznaczenie. Przedziały dobiera silnik według wybranej taryfy; panel nie
zakłada stałej liczby sześciu slotów.

Otwarcie podglądu nie instaluje ani nie aktualizuje integracji w HA.

Widok Lovelace korzysta z natywnego paska i menu Home Assistant. W panelu EMS jego boczne menu prowadzi do sekcji. Pasek przycisków sterowania pozostaje widoczny przy przewijaniu.

Prognozę i licznik zapytań pokazuje wspólna sekcja Solcast. Podsumowanie zawiera żywy diagram PV, GRID, LOAD i baterii oraz, w CT, odrębne przyłącze i odbiory poza LOAD. Cele i prognozy pozostają w oddzielnych grupach.

Kafelki limitów i bieżącego prądu ładowania są pod pomiarami instalacji. W podsumowaniu i sekcji wyrównywania panel korzysta z przykładowych stanów encji napięcia i prądu Deye.

[Aktualne zrzuty strony głównej](../README.md#panel-w-home-assistant) przedstawiają styl Techniczny i korzystają z danych syntetycznych. Przy zmianie interfejsu odśwież dotknięte zrzuty i oba opisy w głównym README.

Zrzuty planu i ustawień w [motywie Technicznym](screenshots/5.2.5/technical/plan.png) korzystają z danych syntetycznych.

[Techniczny — komputer](screenshots/5.2.5/technical/kolorystyka-techniczny.png) · [telefon](screenshots/5.2.5/technical/kolorystyka-techniczny-telefon.png) · [wybór kolorystyki](screenshots/5.2.5/technical/kolorystyka-ustawienia.png).

Podgląd używa jednego układu. W Konfiguracji można przełączyć kolorystykę Techniczny/Royal. Selektor motywu nad podglądem symuluje otoczenie Home Assistanta; Royal pozostaje ciemny, Techniczny korzysta z poprzedniego tła, niebieskich kart i zielonych przycisków akcji.

W polu **Jakość planu** wybierz **Trwały niedobór PV** lub **Noc po niedoborze PV**, potem otwórz **Prognozę modelu**. Oba przykłady pokazują źródłowe P10 i P50 obok pomiaru w widoku prognozy i podsumowaniu. Komunikat objaśnia wpływ wcześniejszego niedoboru na plan. [Produkcja i prognoza w podsumowaniu](screenshots/5.2.5/technical/podsumowanie-pv.png) · [Zrzut w dzień](screenshots/5.2.5/technical/niedobor-pv.png) · [Zrzut w nocy](screenshots/5.2.5/technical/prognoza-pv-noca.png).

[Diagnostyka różnoczasowych raportów CT i GRID](index.html?styl=techniczny&diagnostyka=ct-rozne-czasy#ems-diagnostics) pokazuje ostrzeżenie bez zerowania ładowania przy poprawnych sumach. [Zrzut](screenshots/5.2.5/technical/diagnostyka-ct-rozne-czasy.png).

[Diagnostyka GRID](index.html?pomiary=grid) pokazuje dwie starsze fazy z potwierdzoną sumą. [Zrzut danych syntetycznych w motywie Technicznym](screenshots/5.2.5/technical/diagnostyka-grid.png).

[Diagnostyka starszych odczytów napięcia przy bieżących pomiarach mocy](screenshots/5.2.5/technical/diagnostyka-baterii.png).

[Blokada przeładowania konfiguracji na danych syntetycznych](screenshots/5.2.5/technical/konfiguracja.png).

[Komunikat o wyłączonym Solar Sell](index.html?styl=techniczny&konfiguracja=solar-sell) na danych syntetycznych.

[Podsumowanie z TOP BALANCE](screenshots/5.2.5/technical/podsumowanie.png). [Diagram CT](screenshots/5.2.5/technical/podsumowanie-ct.png) · [telefon CT](screenshots/5.2.5/technical/podsumowanie-ct-telefon.png) · [wąski telefon CT](screenshots/5.2.5/technical/podsumowanie-ct-waski-telefon.png) · [wąski telefon LOAD](screenshots/5.2.5/technical/podsumowanie-waski-telefon.png).

[Podgląd bieżącego etapu TOP BALANCE i ostrzeżenia](index.html?styl=techniczny&komunikaty=top-balance).

[Podgląd TOP BALANCE z modułami](index.html?styl=techniczny&top-balance=moduly) pokazuje syntetyczny odczyt przełącznika slotu i listę encji prądu modułów. [Podsumowanie](screenshots/5.2.5/technical/podsumowanie.png) · [TOP BALANCE](screenshots/5.2.5/technical/top-balance.png).

[Podgląd komunikatu w otwartym oknie](index.html?styl=techniczny&komunikaty=otwarte-okno) · [zrzut](screenshots/5.2.5/technical/okno-taryfy.png).

W podglądzie TOP BALANCE można dodawać, edytować i usuwać syntetyczne encje modułów.

[Podgląd ręcznej zmiany Grid Charge](index.html?styl=techniczny&tou=rozbieznosc) · [plan godzin zimowych w Diagnostyce](screenshots/5.2.5/technical/tou.png).

[Bilans portu GRID i wyjścia LOAD](screenshots/5.2.5/technical/grid-load.png).
[Bilans z zewnętrznym CT](screenshots/5.2.5/technical/grid-ct.png).

[Podgląd wyniku TOP BALANCE z czasem zakończenia](index.html?styl=techniczny&top-balance=zakonczony) · [zrzut](screenshots/5.2.5/technical/top-balance.png).

[Podgląd potwierdzania ładowania w sesji TOP BALANCE](index.html?styl=techniczny&top-balance=start) · [zrzut](screenshots/5.2.5/technical/top-balance-start.png).

[Podgląd oczekiwania na zapas mocy w TOP BALANCE](index.html?styl=techniczny&top-balance=grid-hold) · [zrzut](screenshots/5.2.5/technical/top-balance-hold.png).

[Podgląd komunikatu o zmierzonej mocy ładowania](index.html?styl=techniczny&ladowanie=pomiar).

[Podsumowanie w osadzonej karcie Lovelace](screenshots/5.2.5/technical/summary-lovelace.png) korzysta z tych samych kart stanu silnika.

[Ustawienia magazynu w zakładce Konfiguracja](screenshots/5.2.5/technical/konfiguracja.png) pokazują zapis rezerwy EMS i progu Battery Low SOC. Podgląd symuluje zgodny odczyt encji.

W obserwacji przycisk zapisu zmienia syntetyczne wartości trybu falownika i układu pomiarowego.

[Bilans w trybie Zero Export To CT](screenshots/5.2.5/technical/bilans-zero-export-to-ct.png) pokazuje łączny pobór z Deye oraz wyjście LOAD oszacowane z bilansu.

Syntetyczne cele w tanich slotach pokazują zrzuty [G12](screenshots/5.2.5/technical/rezerwa-g12.png), [G12w](screenshots/5.2.5/technical/rezerwa-g12w.png) i [G13](screenshots/5.2.5/technical/rezerwa-g13.png).

[Porównanie kosztów taryf](screenshots/5.2.5/technical/koszty-taryf.png) używa danych syntetycznych. Porównanie stosuje stawki za energię pobraną po wyczerpaniu wirtualnego magazynu w systemie opustów. Zrzut pokazuje ponowne przeliczenie po odświeżeniu, ze zwiniętymi stawkami.

[Po rozruchu](index.html?styl=techniczny&diagnostyka=po-starcie#ems-diagnostics) · [diagnostyka 5.2.5](screenshots/5.2.5/technical/po-starcie.png). Przykład przedstawia osiągnięty cel planu i poprawne źródła po rozruchu.

[Tryby po usunięciu niezgodności](index.html?styl=techniczny&diagnostyka=zatrzymanie-tryby#ems-diagnostics) · [zrzut](screenshots/5.2.5/technical/tryby-falownika.png)

[Letni plan energii i regulacja PV](index.html?styl=techniczny&letni=plan#ems-forecast) · [zrzut](screenshots/5.2.5/technical/letni-plan.png). Przykładowe dane syntetyczne.

Nowe widoki telefoniczne: [Podsumowanie](screenshots/5.2.5/technical/podsumowanie-telefon.png), [TOP BALANCE](screenshots/5.2.5/technical/top-balance-telefon.png), [Sezony](screenshots/5.2.5/technical/sezony-telefon.png).

Przykładowy wynik wyrównania energii w symulacji TOU: [komputer](screenshots/5.2.5/technical/symulacja-tou-wynik.png) · [telefon](screenshots/5.2.5/technical/symulacja-tou-wynik-telefon.png). Dane syntetyczne.
