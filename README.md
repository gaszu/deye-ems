# Deye EMS

![GASZU](custom_components/deye_ems/brand/icon-128.png)

**Aktualna wersja / Current release:** [Deye EMS 5.2.7](https://github.com/gaszu/deye-ems/releases/tag/v5.2.7)

[Polski](#polski) · [English](#english)

## Polski

Deye EMS to system zarządzania energią dla Home Assistant, falownika hybrydowego Deye i magazynu energii. Działa lokalnie, korzysta z prognozy produkcji PV, zużycia domu i taryfy, aby ładować magazyn wtedy, gdy jest to potrzebne i opłacalne. Projekt powstał z myślą o prosumentach rozliczanych w systemie opustów.

**Co potrafi?**

- Planuje ładowanie i rozładowanie magazynu oraz pilnuje ustawionej rezerwy energii.
- Uwzględnia limity falownika, przyłącza i BMS (również YamBMS).
- Obsługuje taryfy TAURON G11, G12, G12w i G13. W G11 możesz ustawić własny harmonogram TOU.
- Pokazuje produkcję PV, zużycie, prognozę i porównanie kosztów z sieci.
- Pozwala obserwować pracę bez sterowania falownikiem. Obsługuje falowniki 1- i 3-fazowe oraz układy Zero Export To Load i Zero Export To CT.

**Instalacja**

[![Zainstaluj Deye EMS](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=gaszu&repository=deye-ems&category=integration)

Potrzebujesz Home Assistant oraz połączenia falownika Deye z HA przez Modbus RS-485. Do aktywnego sterowania potrzebne są również encje umożliwiające zmianę jego nastaw. Po instalacji uruchom ponownie Home Assistant Core i dodaj integrację Deye EMS. Panel znajdziesz w menu bocznym.

- [Przewodnik użytkownika](https://github.com/gaszu/deye-ems/blob/main/GUIDE.md#polski)
- [Instrukcja instalacji](https://github.com/gaszu/deye-ems/blob/v5.2.7/INSTALL.md)
- [Taryfy i zasady działania](https://github.com/gaszu/deye-ems/blob/main/TARIFFS.md)
- [Jak sprawdzamy EMS](https://github.com/gaszu/deye-ems/blob/main/VALIDATION.md)
- [Specyfikacja techniczna](https://github.com/gaszu/deye-ems/blob/v5.2.7/SPECIFICATION.md)

## English

Deye EMS is a local energy management system for Home Assistant, Deye hybrid inverters and battery storage. It uses solar production forecasts, household demand and electricity tariffs to plan battery charging while maintaining the configured energy reserve. It is designed primarily for Polish prosumers on the legacy net-metering scheme.

It supports single- and three-phase inverters, Zero Export To Load and Zero Export To CT, BMS/YamBMS limits, Solcast forecasts, TAURON G11/G12/G12w/G13, custom G11 TOU schedules, monitoring without inverter control and energy-cost comparisons.

Install through Marketplace, restart Home Assistant Core, add the Deye EMS integration and configure your inverter and measurements. A working Modbus RS-485 connection with writable charging settings is required for control.

- [User guide](https://github.com/gaszu/deye-ems/blob/main/GUIDE.md#english)
- [Installation](https://github.com/gaszu/deye-ems/blob/v5.2.7/INSTALL.md)
- [Tariffs and operation](https://github.com/gaszu/deye-ems/blob/main/TARIFFS.md)

[Archiwalny przewodnik 5.2.7 / Release guide](https://github.com/gaszu/deye-ems/blob/v5.2.7/GUIDE.md) · [Releases](https://github.com/gaszu/deye-ems/releases) · [Issues](https://github.com/gaszu/deye-ems/issues) · [MIT License](https://github.com/gaszu/deye-ems/blob/main/LICENSE)
