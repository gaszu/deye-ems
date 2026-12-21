# Testy Deye EMS 3.7.8

Testy korzystają z danych syntetycznych. W katalogu głównym repozytorium uruchom:

```sh
python -m unittest discover -s tests -p 'test_*.py'
node --test tests/test_frontend.cjs
```

Testy TOU obejmują zmianę odczytu podczas zapisu dziennika i po wywołaniu atrapy usługi, przyszłe daty, priorytet komunikatu oraz przechowywanie długich treści w atrybucie encji.

Test `test_runtime_tou_reconnection_clears_only_recovered_clocks` sprawdza stopniowy powrót godzin TOU po przerwie w komunikacji.

[Zakres walidacji](../VALIDATION.md)
