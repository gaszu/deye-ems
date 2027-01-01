# Testy Deye EMS 5.2.6

Własny harmonogram G11: [testy walidacji, regulatora i prognozy](test_g11_schedule.py), testy osobnych limitów prądu, Auto i zmiany aktywnego slotu, testy panelu i przeglądarkowy przypadek G11 w `tools/capture_gallery.py`.

[Testy grup](test_entity_prefix.py) sprawdzają zakres pól, edycję encji dobranych przez kreator, ochronę innych grup i odrzucanie nieaktualnych zmian. [Testy panelu](test_frontend.cjs) sprawdzają rozwinięcie „Pozostałych źródeł”, kursor, powrót do edycji i potwierdzanie zmian.

[Przypisania baterii](test_entity_prefix.py) obejmują pojedynczy i niejednoznaczny zestaw, zapisane identyfikatory, zachowanie flag Deye oraz częściowe wykrycie. [Panel](test_frontend.cjs) sprawdza krok po kroku zapis z podglądu, obsługę błędów HA i przejście na profil ręczny.

Testy wyłączności używają fikcyjnych nazw sterowników i sprawdzają blokadę po zaniku wcześniej zaobserwowanej automatyzacji. [Testy CT](test_ct_topology.py) odróżniają niesynchroniczne, ale zgodne sumarycznie pomiary trójfazowe od rzeczywistej niezgodności lub przekroczenia limitów; sprawdzają zachowanie dodatniej nastawy i ochronną redukcję.

[Historia SoC](test_actual_slot_soc.py) sprawdza poprzedni wieczór, luki i powtórzoną godzinę. [Testy panelu](test_frontend.cjs) obejmują zmianę dnia, obie zmiany czasu, rozdzielenie prognoz od pomiarów, odnośniki do historii, komunikat o niepełnej historii SoC i stale widoczne okresy.

[Przypisania](test_entity_prefix.py), [profil jednofazowy](test_single_phase_source_suggestions.py) i [migracja](test_current_limit_interface.py) obejmują edycję pól kreatora, walidację identyfikatorów i usuwanie starych powiązań. [Kalendarz](test_season_control.py) odróżnia przyszły okres od trwającej korekty. [Testy panelu](test_frontend.cjs) sprawdzają grupowanie, rozwijanie encji i źródło prognozy.

[Testy planowania](test_tariff_runtime.py) i [regulatora](test_scheduled_current.py) sprawdzają cel 100% i histerezę. [Testy panelu](test_frontend.cjs) sprawdzają odczyty źródeł, Solcast i edycję już zapisanych ustawień. [Historia](test_panel_history.py) rozróżnia zapis ustawień i czas pobrania.

W 5.2.6 [testy rezerwy](test_dynamic_soc.py) sprawdzają przypisanie Battery Low SOC w stosunku 1:1, zachowanie starej rezerwy do czasu potwierdzenia, migrację i granice nastawy. Testy panelu obejmują wykres, koszt G13, sezon TOU i zachowanie historii zatrzymań.

[Testy adaptacji](test_season_adaptation.py) sprawdzają także rotację dat w archiwum Recorder, symulację 15-dniowego purge i restart, niekompletne doby, zamrożenie prognoz i retencję bez wywołań falownika. Sprawdzają godzinowe pomiary, pełne dni prognozy, zmianę czasu, zgodność kierunku, krótkie zachmurzenie, potwierdzanie i blokadę terminu, restart oraz niezależność od pojemności baterii. [Testy Solcast](test_solcast.py) oddzielają horyzont sezonowy od 72 godzin planisty. [Testy panelu](test_frontend.cjs) sprawdzają encje historii i brakujące wartości.

Testy w [test_season_control.py](test_season_control.py) sprawdzają oba warianty planisty, granice zimy, zmianę czasu, pokrycie niedoboru P10, plany awaryjne i ponowne uruchomienie. Próby na danych syntetycznych nie wysyłają poleceń do falownika.

Testy kolorystyki obejmują trwały zapis, odrzucenie nieprawidłowej wartości, nieudany zapis, zmianę przy aktywnym silniku i zgodność identycznego logo. `tools/verify_color_schemes.py` sprawdza realny panel na szerokościach 1200, 412 i 320 px.

Testy korzystają z danych syntetycznych. W katalogu głównym repozytorium uruchom:

```sh
python -m unittest discover -s tests -p 'test_*.py'
node --test tests/test_frontend.cjs
```

[Regresje G11](test_tariff_runtime.py) i [regulatora](test_current_ramp.py) sprawdzają zakończenie doładowania przy celu 86%, zmianę wszystkich slotów z 100% na 86%, odczyt TOU przed zwiększeniem prądu, powrót do rezerwy i mniejszą redukcję podczas wygaszania bez zmiany zwykłej strefy nieczułości.

Testy TOU obejmują zmianę odczytu podczas zapisu dziennika i po wywołaniu atrapy usługi, przyszłe daty, priorytet komunikatu oraz przechowywanie długich treści w atrybucie encji.

Test `test_runtime_tou_reconnection_clears_only_recovered_clocks` sprawdza stopniowy powrót godzin TOU po przerwie w komunikacji.

[Zakres walidacji](../VALIDATION.md)

Testy diagnostyki odróżniają zakończony rozruch od bieżącego problemu i zapisu awarii w trakcie pracy. Obejmują też różnicę między celem TOU a limitem sieci oraz datowany ostatni pomiar PV.

W podglądzie sprawdź zapis wyłączonego TOU po powrocie do prawidłowych ustawień oraz brak potwierdzenia przy nieaktualnych danych.

Letnia prognoza i podział PV: [test_summer_strategy.py](test_summer_strategy.py) oraz [test_summer_control.py](test_summer_control.py). Testy działają na syntetycznych danych i koordynatorze, bez dostępu do realnej instalacji.

[Regresje przełomu lat](test_tariff_rollover.py) sprawdzają ważność 24-godzinnej prognozy i bieżącej taryfy, ciągłość okna G13, kalendarz świąt G12w oraz ścisłe wygaśnięcie niezweryfikowanych profili.

[Roczne odnowienie kalendarza](test_tariff_annual_calendar.py) i [weryfikator oficjalnych danych](test_tariff_annual_verifier.py) korzystają z syntetycznych, jawnie oznaczonych dowodów przyszłych lat, nie z nieistniejącej taryfy. Sprawdzają przełom roku, blokadę niezweryfikowanego okresu, zapis cache, błędy źródła i zachowanie planisty.

GASZU Royal: `python tools/verify_royal_ui.py` sprawdza realny panel na 1200, 412 i 320 px, wszystkie osiem sekcji, oba układy i zmianę kierunku przepływu. Dane są syntetyczne.

[Oczekiwanie TOP BALANCE](test_top_balance_pending.py) i [opcjonalny CVL](test_top_balance_cvl.py) sprawdzają polecenia panelu na danych syntetycznych. Z katalogu głównego uruchom także `python tools/verify_top_balance_cvl.py` z Playwright i Chromium dla obu motywów.

Testy symulacji TOU sprawdzają zapis parametrów niezależnie od historii, zakres dat, dane Recorder i ostrożne traktowanie niepełnych pomiarów. Testy panelu obejmują historię planu od północy i czytelne daty celów.
