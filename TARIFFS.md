# Taryfy i koszty energii w Deye EMS

Opis dotyczy wydania [Deye EMS 5.2.7](https://github.com/gaszu/deye-ems/releases/tag/v5.2.7).

EMS zarządza magazynem energii tak, aby w tańszych godzinach przygotować zapas potrzebny na droższe okresy. Uwzględnia produkcję PV, zużycie domu i ustaloną rezerwę magazynu. W taryfie G11, gdzie cena energii nie zależy od godziny, pracuje według harmonogramu ustawionego przez użytkownika.

## Wybór taryfy

W Konfiguracji wybierz taryfę zgodną z umową i potwierdź zegar licznika. Dla nowych instalacji dostępne są cztery taryfy TAURON Dystrybucja:

| Taryfa | Godziny |
| --- | --- |
| **G11** | Jedna stawka przez całą dobę. |
| **G12** | Taniej od 13:00 do 15:00 i od 22:00 do 06:00, każdego dnia. |
| **G12w** | W dni robocze jak G12. W soboty, niedziele i święta ustawowe tania strefa przez całą dobę. |
| **G13** | Szczyt poranny od 07:00 do 13:00. Szczyt wieczorny od 16:00 do 21:00 w okresie październik–marzec i od 19:00 do 22:00 w okresie kwiecień–wrzesień. Pozostałe godziny są pozaszczytowe. |

Dla G13 EMS zachowuje powyższe godziny sterowania również w weekendy i święta. Przy porównywaniu kosztów uwzględnia natomiast obowiązującą w te dni niższą stawkę G13. To rozróżnienie jest celowe.

Godziny w tabeli odnoszą się do zegara taryfowego. Jeśli licznik pracuje przez cały rok według czasu zimowego (CET), latem granice stref wypadają o godzinę później na zegarze lokalnym. Zmiana sezonów EMS związana z produkcją PV nie zmienia godzin taryfy operatora.

## G11 – własny harmonogram magazynu

Po wybraniu G11 pojawia się zakładka **Harmonogram G11**. W tej taryfie EMS pełni przede wszystkim rolę zarządcy rezerwy energii, podobnie jak UPS.

W tabeli ustawiasz sześć okresów pracy. Pierwszy zawsze zaczyna się o 00:00, a każdy kolejny trwa do rozpoczęcia następnego. Dla każdego wybierasz poziom naładowania (SoC) i sposób pracy:

- **Ładowanie i utrzymywanie poziomu** – magazyn może ładować się z sieci do ustawionego celu.
- **Zasilanie domu z magazynu** – magazyn może oddawać energię do ustawionego progu, bez ładowania z sieci.

W okresie ładowania możesz dodatkowo wpisać maksymalny prąd z sieci w amperach lub pozostawić Auto. Prąd rzeczywisty może być niższy, ponieważ EMS uwzględnia pobór domu, dostępną moc przyłącza, falownik, produkcję PV i ograniczenia BMS (również YamBMS). Prąd ustawiony w slocie nie ogranicza ładowania z PV.

Zapisany harmonogram obowiązuje przez cały rok, niezależnie od planisty i sezonów, z zachowaniem rezerwy i maksymalnego celu ustawionego w EMS oraz zabezpieczeń. Jeżeli sterowanie jest aktywne, EMS przenosi harmonogram do Deye i sprawdza jego odczyt. Bez kompletnej zapisanej tabeli nie zmienia dotychczasowych nastaw falownika. Zapis tabeli po ręcznym STOP nie uruchamia sterowania.

## G12, G12w i G13 – automatyczne planowanie

W taryfach wielostrefowych EMS sam dobiera potrzebny poziom magazynu na podstawie prognozowanej produkcji PV, historii zużycia domu i rezerwy energii.

W tanich okresach może doładować magazyn do wyliczonego celu. Po osiągnięciu celu zatrzymuje ładowanie z sieci. W drogich okresach korzysta z przygotowanej energii, pozostawiając ustaloną rezerwę. Limit dostępnej mocy i zabezpieczenia zawsze mają pierwszeństwo. TOP BALANCE jest osobną, czasową sesją wyrównywania ogniw.

Deye ma sześć slotów TOU. EMS dostosowuje ich godziny i ustawienia do taryfy; kilka slotów może należeć do tej samej strefy cenowej. W trybie Obserwacja pokazuje plan bez przywracania nastaw falownika.

W **Prognozie modelu** wykres i część „Co było” pokazują historię od północy, a „Co dalej” przedstawia aktualny plan. Historia rozróżnia ładowanie magazynu z PV, z sieci oraz z obu źródeł. Przy potwierdzonej historycznej nastawie 0 A chwilowy pobór GRID lub CT nie oznacza ładowania z sieci. Pobór całego przyłącza jest opisany osobno. Jeśli dane potwierdzają ładowanie z sieci, panel wskazuje, czy było ono w dozwolonej strefie.

## Stawki i aktualizacja taryf

EMS ma wbudowane zweryfikowane stawki TAURON dla lat 2026 i 2027. Przy obliczaniu kosztów automatycznie wybiera cennik odpowiedni dla daty pomiaru i sprawdza aktualizacje cen co 12 godzin. Ostatni poprawny cennik pozostaje dostępny bez internetu. Oddzielnie, raz dziennie, sprawdzane są potwierdzone odnowienia kalendarza taryf.

Domyślne ceny obejmują sprzedaż energii i zmienne opłaty dystrybucyjne wraz z podatkami. Dotyczą taryfy TAURON Sprzedaż poza obszarem gliwickim. Jeśli masz inną umowę, możesz podać własne stawki. Przycisk „Przywróć automatyczne” przywraca wartości z katalogu.

Nie stosujemy niezweryfikowanych cen ani godzin taryfowych. Jeśli zabraknie stawki dla wybranego roku, EMS poinformuje o braku danych. Jeśli za 45 dni kończy się ważność kalendarza, a kolejny rok nie jest jeszcze potwierdzony, panel ostrzega użytkownika. Po wygaśnięciu EMS blokuje sterowanie oparte na tym kalendarzu.

## Porównanie taryf i oszczędności EMS

W zakładce **Taryfa** znajdują się dwa różne zestawienia.

### Oszczędność na G13

To porównanie kosztu **tego samego rzeczywistego poboru energii** według stawek G11, G12, G12w i G13. Pokazuje, ile zapłaciłbyś za tę samą energię w innej taryfie, bez symulowania innego sposobu pracy magazynu. Kwota dodatnia oznacza przewagę G13, ujemna oznacza, że porównywana taryfa była tańsza.

### Oszczędności dzięki EMS

To porównanie rzeczywistej pracy EMS z wybranym przez Ciebie stałym harmonogramem TOU, w tej samej taryfie.

Zapisz sześć slotów symulacji, wybierz daty Od i Do (maksymalnie 31 dni), kliknij „Zastosuj”, a następnie „Oblicz oszczędności”. Symulacja korzysta z rzeczywistych danych zapisanych w historii Home Assistant, również sprzed aktualizacji EMS. Nie zmienia nastaw falownika.

Porównanie uwzględnia tylko pełne godziny z potwierdzonym działaniem EMS, poprawnymi pomiarami i wiarygodnym poziomem naładowania Deye. Panel podaje, ile godzin wybrano, ile uwzględniono i dlaczego pominięto pozostałe. Błędne decyzje EMS przy poprawnych danych nie są usuwane z wyniku.

Aby porównanie było uczciwe, oba warianty rozpoczynają każdy ciągły okres od tego samego rzeczywistego poziomu naładowania magazynu. Jeżeli jeden wariant kończy z mniejszym zapasem energii, doliczamy mu szacunkowy koszt uzupełnienia tej różnicy, według ceny taniej strefy (w G11 całodobowej), z uwzględnieniem strat ładowania. Nie jest to dodatkowe ładowanie falownika, tylko wyrównanie kosztów na potrzeby porównania.

### Skąd pochodzą pomiary?

EMS automatycznie dobiera właściwe źródło poboru z sieci:

- W **Zero Export To Load** korzysta z pomiaru importu na GRID.
- W **Zero Export To CT** korzysta z pomiaru całego przyłącza na CT.

Nie wymaga osobnego licznika AmiPlus. Można wskazać inny wiarygodny licznik na przyłączu. Gdy dostępna jest jedynie historia mocy, EMS może oszacować pobór energii i oznacza taki wynik jako szacunek. Brakujących pomiarów nie zastępuje zerami.

Oba zestawienia dotyczą kosztów zmiennych energii pobranej z sieci. Przyjmują stawki za energię płatną po wyczerpaniu wirtualnego magazynu w systemie opustów, ale nie rozliczają samego opustu, eksportu ani opłat stałych. Nie są rachunkiem za prąd. Symulacja TOU korzysta z rzeczywistych pomiarów, ale tam, gdzie brakuje historycznych limitów, uwzględnia aktualne ustawienia instalacji.

## Źródła i dodatkowe informacje

- [Katalog taryf EMS](custom_components/deye_ems/tariff_profiles.json) – również wcześniej skonfigurowane profile G12as, G13s i starsze harmonogramy.
- [Oficjalny kalendarz TAURON Dystrybucja na 2027 r.](https://www.tauron-dystrybucja.pl/-/media/offer-documents/dystrybucja/aktualna-taryfa/wyciag-dla-odbiorcow-g-z-taryfy-td-sa-2027.ashx)
- [Cennik w EMS wraz ze źródłami na 2026 i 2027 r.](custom_components/deye_ems/tauron_prices.json)
- [Przewodnik użytkownika](GUIDE.md) · [Instalacja](INSTALL.md) · [Szczegółowe zasady działania](SPECIFICATION.md)
