# GASZU Royal — wspólny standard wizualny projektów GASZU

Wersja standardu: 1.0, 28.12.2026.
Punkty odniesienia: zatwierdzony podgląd GASZU Bridge oraz podgląd Deye EMS (komputer i telefon). Motyw ma być rozpoznawalny, techniczny i elegancki, bez ozdobników konkurujących z danymi.

## Godło i paleta
Stosować zatwierdzone godło GASZU ze złotym wieńcem na zielonym gradiencie (#206a5a → #12453e); logo w nagłówku i ikonach własnych aplikacji. Zachować identyczną geometrię znaku oraz autorstwo i licencję oryginalnego projektu w forkach. Nie przypisywać sobie autorstwa upstream.

| Rola | Kolor |
|---|---|
| Tło | #091210 |
| Powierzchnia sekcji | #0e241c |
| Węzeł / karta | #194b38 |
| Wyróżniony węzeł | #196347 |
| Obrys | #337b5e |
| Tekst | #e0fff3 |
| Opis drugorzędny | #a6c4be |
| Jasny kremowo-złoty akcent interfejsu | #e7dfc7 |
| Odczyt | #b5ed9c |
| Potwierdzony przepływ | #93e5ad |
| Niepotwierdzony przepływ | #739d87 |

Kremowo-złoty akcent interfejsu stosować oszczędnie: ustawienia i ważne akcje; oryginalnego złota w godle nie zmieniać. Zieleń dla komunikatów Info i poprawnego działania. Błędy i ostrzeżenia muszą mieć odrębne semantyczne kolory oraz tekst, niezależne od barw marki. Niedostępny pomiar oznaczać przyczyną, nigdy pozorowanym zerem lub samą kreską. Teksty zwykłe muszą zachować kontrast co najmniej 4,5:1; na wyróżnionym węźle #196347 stosować główny tekst #e0fff3 zamiast opisu #a6c4be (kontrast 3,86:1). #739d87 jest wyłącznie kolorem linii/elementów dekoracyjnych przy ciemnej powierzchni; ważną informację zawsze opisać jasnym tekstem.

## Układ i zachowanie
- Wspólny charakter wszystkich projektów, niezależnie od stosu technologicznego. Spójne typografie, odstępy, obramowania i kontrolki; bez wymuszenia zmiany architektury aplikacji.
- Używać żywych diagramów przepływu tam, gdzie ilustrują działanie mechanizmu; węzły zawierają rzeczywiste wartości i status. Kierunek połączeń wynika z aktualnego pomiaru i rzeczywistej topologii, nie z animacji dekoracyjnej. Stan niepotwierdzony jasno oznaczyć.
- Nagłówek sekcji po lewej, ujednolicony przycisk akcji po prawej. Komunikaty bezpośrednio u góry sekcji, reagują na stan i znikają po rozwiązaniu przyczyny. Stan istotny dla całego systemu w górnym pasku. Unikać zbędnych stałych opisów.
- Telefon nie jest pomniejszoną wersją desktopu: responsywny układ, czytelne węzły, brak poziomego przewijania. Sprawdzać oba wymiary.
- Zachować funkcjonalność, dane i istniejące mechanizmy zabezpieczeń. Zmiana wyglądu nie jest zmianą logiki silnika ani upoważnieniem do publikowania/instalowania wersji.
- Aktualizować AGENTS.md i dokumentację danego projektu. Każde wydanie UI weryfikować testami, rzeczywistymi podglądami komputer/telefon oraz spójnością wersji zrzutów, README i paczki. Nie publikować mylących zrzutów pochodzących ze starego wydania.
