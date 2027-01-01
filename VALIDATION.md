# Jak sprawdzamy Deye EMS

Opis dotyczy wydania [Deye EMS 5.2.7](https://github.com/gaszu/deye-ems/releases/tag/v5.2.7).

Przed publikacją każdej wersji sprawdzamy, czy EMS poprawnie planuje pracę magazynu, reaguje na zmiany w instalacji i zachowuje ustalone zabezpieczenia. Sprawdzamy również, czy panel jest czytelny, a aktualizacja nie usuwa zapisanych ustawień.

## Wynik ostatniego wydania

| Rodzaj sprawdzenia | Wynik 5.2.7 |
| --- | --- |
| Silnik EMS (Python) | 1208 zaliczone |
| Panel użytkownika (JavaScript) | 367 zaliczonych |
| Zgodność z wymaganiami Home Assistant i HACS | Zaliczone |
| Panel na komputerze i telefonie | Sprawdzony w obu motywach |
| Paczki instalacyjne | Sprawdzone |

Łącznie zaliczono 1575 automatycznych testów silnika i panelu. Wyniki można sprawdzić w [GitHub Actions – testy i wydania](https://github.com/gaszu/deye-ems/actions/workflows/release.yml) oraz w [raporcie zgodności z HA i HACS](https://github.com/gaszu/deye-ems/actions/workflows/validate.yml).

## Co obejmują testy?

**Konfiguracja i uruchomienie.** EMS nie przejmuje sterowania, dopóki nie ma niezbędnych ustawień i danych. Sprawdzamy nowe instalacje, aktualizacje, ponowne uruchomienie Home Assistant, ręczny STOP oraz zachowanie zapisanych parametrów. Przy niekompletnym harmonogramie G11 dotychczasowe ustawienia falownika pozostają bez zmian.

**Planowanie energii.** Testy obejmują taryfy G11, G12, G12w i G13, zmiany czasu, weekendy, święta i przełom roku. Sprawdzamy wykorzystanie prognozy PV, historii zużycia oraz zmian sezonu. W G11 własny harmonogram użytkownika pozostaje nadrzędny przez cały rok.

**Sterowanie i zabezpieczenia.** Sprawdzamy pracę w instalacjach jedno- i trójfazowych, Zero Export To Load oraz Zero Export To CT. EMS musi uwzględniać moc przyłącza, falownika, ustawioną rezerwę magazynu i ograniczenia BMS, w tym YamBMS. Testujemy również utratę i powrót pomiarów, zmianę dostępnej mocy i potwierdzanie nastaw Deye przed rozpoczęciem ładowania.

**TOP BALANCE.** Testy obejmują przyjęcie polecenia, oczekiwanie na pomiary, ładowanie w granicach dopuszczalnych limitów, zakończenie sesji i powrót do zwykłego sterowania. Sprawdzamy także odtworzenie poprzedniego limitu napięcia BMS, jeżeli włączono jego czasową zmianę.

**Koszty i oszczędności.** Sprawdzamy dobór właściwego pomiaru poboru z sieci, stawki dla odpowiedniego roku oraz korzystanie z historii Home Assistant. Symulacja TOU obejmuje ładowanie i rozładowanie magazynu, pomijanie godzin bez wiarygodnych danych i uczciwe porównanie końcowych zapasów energii. Nie zmienia ustawień falownika. Sprawdzamy też, że podczas ładowania z PV przy nastawie 0 A chwilowe pobory z sieci nie są błędnie przypisywane magazynowi.

**Panel użytkownika.** Sprawdzamy wygląd obu motywów, działanie przycisków, zapisywanie formularzy, nawigację, pełną widoczność wykresu SoC przy 100% i komunikaty na dużym ekranie oraz telefonach o szerokości 412 i 320 pikseli.

## Czego nie potwierdzają testy?

Testy automatyczne korzystają z przykładowych danych i symulowanych urządzeń. Nie wysyłają poleceń do rzeczywistych instalacji. Sprawdzają działanie programu, ale nie zastępują kontroli komunikacji z konkretnym falownikiem, konfiguracji BMS i rzeczywistych limitów instalacji po wdrożeniu. Wyniki symulacji kosztów nie są gwarancją oszczędności na rachunku.

## Więcej informacji

- [Przewodnik użytkownika](GUIDE.md)
- [Instalacja i konfiguracja](INSTALL.md)
- [Zasady działania EMS](SPECIFICATION.md)
- [Taryfy i porównanie kosztów](TARIFFS.md)
- [Kod testów](tests)
- [Zgłoś problem](https://github.com/gaszu/deye-ems/issues)
