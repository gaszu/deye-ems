"""Polskie opisy kodów diagnostycznych silnika."""

import re
from datetime import datetime
from math import isfinite

SOLAR_SELL_OFF_MESSAGE = "Solar Sell jest wyłączone w falowniku. Włącz je w ustawieniach Deye, jeśli instalacja ma oddawać nadwyżki PV do sieci."

# These fixed descriptions can cross the panel API. Exception details and
# entity states stay in diagnostics.
CONFIGURATION_MESSAGES = {
    "configuration_reload": "Zapisana konfiguracja EMS czeka na przeładowanie. Ponów zapis lub przeładuj integrację przed włączeniem sterowania.",
    "configuration_parameters": "Uzupełnij wymagane parametry EMS przed uruchomieniem sterowania.",
    "configuration_g11_schedule": "W zakładce Harmonogram G11 zapisz wszystkie sześć slotów TOU.",
    "configuration_tariff": "Sprawdź profil taryfy, potwierdzenie umowy i zegar licznika.",
    "configuration_hardware": "Sprawdź model falownika, liczbę faz i limity sprzętu.",
    "configuration_reserve_source": "Brak prawidłowego odczytu Battery Low SOC. Sprawdź przypisaną encję i jednostkę procentową.",
    "configuration_reserve_limit": "Rezerwa SoC przekracza maksymalny cel ładowania z sieci.",
    "configuration_topology": "Zapisany układ pomiarowy jest nieprawidłowy. Sprawdź wybór w konfiguracji.",
    "configuration_owner": "Wykryto inny aktywny lub niedostępny sterownik. Sprawdź poprzednie automatyzacje EMS.",
    "configuration_pv_capacity": "Uzupełnij moc paneli PV w konfiguracji EMS.",
    "configuration_pv_reference": "Sprawdź moc referencyjną profilu PV lub użyj mocy paneli PV.",
    "configuration_ct_measurements": "W układzie Zero Export To CT sprawdź świeżość, kierunek i bilans pomiarów CT oraz portu GRID falownika.",
    "configuration_measurements": "Brak kompletu świeżych pomiarów mocy i baterii. Otwórz Diagnostykę pomiarów.",
    "configuration_tou_enabled": "Falownik nie potwierdza włączonego harmonogramu Time of Use. Sprawdź ustawienie i przypisaną encję.",
    "configuration_energy_priority": "Falownik nie potwierdza priorytetu Load First. Sprawdź ustawienie i przypisaną encję.",
    "configuration_work_mode": "Tryb pracy odczytany z falownika nie odpowiada ustawieniom EMS. Sprawdź Zero Export To Load lub Zero Export To CT.",
    "configuration_writable_sources": "Sprawdź przypisania zapisu: limit prądu oraz godziny, cele SoC i flagi Grid Charge programów TOU. Każda encja musi być dostępna i przypisana tylko raz.",
    "configuration_option_range": "Wartość ustawienia znajduje się poza dopuszczalnym zakresem.",
    "configuration_reserve_option": "Wybrana rezerwa EMS nie odpowiada zakresowi lub krokowi nastawy Battery Low SOC.",
    "configuration_reserve_busy": "Zmiana rezerwy jest chwilowo niedostępna. Sprawdź TOP BALANCE i inne sterowniki falownika.",
    "configuration_reserve_write": "Nie udało się potwierdzić przyjęcia nastawy Battery Low SOC. EMS zachowuje dotychczasową rezerwę.",
    "configuration_reserve_readback": "Brak zgodnego odczytu Battery Low SOC po zapisie. EMS zachowuje dotychczasową rezerwę.",
}


class ConfigurationIssue(ValueError):
    def __init__(self, kind, detail=None):
        self.code = "configuration_" + kind
        super().__init__(detail if detail is not None else CONFIGURATION_MESSAGES[self.code])


RUNTIME_MESSAGES = {
    "top_balance_hold_store_failed": "Nie udało się zapisać stanu przerwy TOP BALANCE.",
    "observation_grid_limit_unavailable": "Nie można potwierdzić nastawy limitu prądu przy przejściu do obserwacji.",
    "attempt_store_failed": "Nie udało się zapisać próby sterowania.",
    "background_plan_failed": "Nie udało się przeliczyć planu ładowania.",
    "battery_low_soc_unavailable": "Brak poprawnego odczytu dolnego progu SoC baterii.",
    "command_failed": "Home Assistant nie potwierdził wykonania polecenia falownika.",
    "current_policy_store_failed": "Nie udało się zapisać stanu regulacji prądu ładowania.",
    "future_attempt_ledger": "Historia prób sterowania zawiera zapis z przyszłości.",
    "grid_outcome_store_failed": "Nie udało się zapisać wyniku polecenia ładowania z sieci.",
    "invalid_attempt_ledger": "Zapis historii prób sterowania jest nieprawidłowy.",
    "last_moment_charge_need_guard": "Po ponownym przeliczeniu zapotrzebowania EMS wstrzymał zmianę prądu ładowania.",
    "last_moment_current_guard": "EMS wstrzymał zmianę prądu ładowania z sieci po końcowej kontroli bezpieczeństwa.",
    "last_moment_dispatch_guard": "EMS wstrzymał wysłanie nastawy prądu ładowania po ponownym sprawdzeniu warunków.",
    "last_moment_gc_guard": "EMS wstrzymał włączenie ładowania z sieci po końcowej kontroli warunków.",
    "last_moment_grid_step_guard": "EMS wstrzymał zwiększenie prądu ładowania z sieci. Żądana nastawa przekroczyła limit wyliczony tuż przed wysłaniem polecenia.",
    "last_moment_initial_start_guard": "EMS wstrzymał rozpoczęcie ładowania po końcowej kontroli warunków startu.",
    "last_moment_initial_window_guard": "EMS wstrzymał zmianę nastawy po kontroli okna rozpoczęcia ładowania.",
    "last_moment_safety_direction_guard": "EMS odrzucił zmianę nastawy niezgodną z kierunkiem działania ochronnego.",
    "last_moment_tariff_program_guard": "EMS wstrzymał zapis programu taryfowego po końcowej kontroli warunków.",
    "load_profile_unavailable": "Nie udało się odczytać profilu zużycia energii.",
    "native_report_shutdown_failed": "Nie udało się poprawnie zamknąć połączenia odbierającego pomiary.",
    "ownership_conflict": "Wykryto inny sterownik. EMS pozostaje w trybie obserwacji.",
    "ownership_conflict_store_failed": "Wykryto inny sterownik i nie udało się zapisać stanu konfliktu.",
    "periodic_store_failed": "Nie udało się zapisać bieżącego stanu silnika.",
    "plan_store_failed": "Nie udało się zapisać planu ładowania.",
    "restored_active_preflight_failed": "Po uruchomieniu nie wznowiono sterowania, ponieważ nie potwierdzono wymaganych warunków.",
    "safety_current_intent_guard": "EMS wstrzymał zmianę prądu po kontroli bezpieczeństwa.",
    "stale_planning_snapshot": "Dane użyte do obliczenia planu straciły aktualność.",
    "top_balance_restore_invalid": "Nie można było wznowić zapisanego wyrównywania ogniw.",
}


def runtime_message(code):
    """Zwróć kod i opis bez treści wyjątku ani danych instalacji."""
    code = code.split(":", 1)[0]
    if not re.fullmatch(r"[a-z][a-z_0-9]{0,79}", code):
        code = "unknown_runtime_error"
    if re.fullmatch(r"last_moment_[a-z_]+_guard", code):
        fallback = "EMS wstrzymał polecenie po końcowej kontroli warunków sterowania."
    else:
        fallback = "Silnik zgłosił błąd. Sprawdź diagnostykę."
    return code, RUNTIME_MESSAGES.get(code, fallback)

# Additional notices describe conditions that can coexist with the current activity.
CHARGE_HOLD_MESSAGES = {
    "connection_headroom_blocked": "Doładowanie z sieci wstrzymane — brak zapasu mocy na przyłączu",
    "inverter_grid_headroom_blocked": "Doładowanie z sieci wstrzymane — brak zapasu mocy na porcie GRID falownika",
    "waiting_valid_measurements": "Oczekiwanie na poprawne, świeże pomiary.",
}
CHARGE_STOP_REASONS = {
    "maximum_soc_reached": "Osiągnięto maksymalny SoC ładowania z sieci",
    "target_reached": "Cel SoC osiągnięty",
    "target_hysteresis": "Cel osiągnięty — wznowienie po spadku o 5 p.p. SoC",
    "target_taper": "Stopniowe zakończenie ładowania po osiągnięciu celu",
    "pv_covers_charge_need": "PV pokrywa potrzebę ładowania",
    "tariff_window_closed": "Okno taryfy z dozwolonym ładowaniem jest zamknięte",
    "summer_charge_not_needed": "SoC wystarcza do kolejnego okna bez doładowania z sieci",
    "window_or_policy_blocked": "Warunki zwykłego doładowania nie są spełnione",
    "telemetry_invalid": "Brak poprawnych, świeżych pomiarów",
    "hardware_mode_mismatch": "Tryby falownika wymagają sprawdzenia",
    "invalid_tariff_configuration": "Konfiguracja taryfy wymaga sprawdzenia",
    "tariff_program_transition": "Przygotowanie zmiany programu TOU",
    "bms_blocked": "Blokada ładowania baterii",
    "bms_cap": "Limit baterii / falownika",
    "g11_slot_current_cap": "Limit prądu w aktywnym slocie G11",
    "deye_charge_cap": "Limit prądu ustawiony w Deye",
    "actuator_cap": "Zakres nastawy ładowania w Deye",
    "converter_cap": "Limit mocy konwersji falownika",
    "grid_headroom": "Ograniczenie poborem z sieci",
    "connection_other_phase_headroom": "Ograniczenie przyłącza na fazie poza falownikiem — ładowanie wstrzymane",
    "inverter_grid_headroom": "Limit mocy pobieranej przez port GRID falownika",
    "inverter_grid_load_headroom": "Zapas portu GRID po zasileniu LOAD",
    "load_headroom": "Priorytet zasilania domu",
    "battery_charge_headroom": "Ograniczenie łącznej mocy ładowania baterii",
    "grid_start_headroom": "Ograniczenie prądu przed włączeniem ładowania",
    "pending_current_invalid": "Brak poprawnego potwierdzenia poprzedniej nastawy",
    "top_balance_prepare": "TOP BALANCE przygotowuje slot i ustawia 0 A przed ładowaniem",
    "top_balance_voltage": "TOP BALANCE wstrzymuje doładowanie po osiągnięciu limitu napięcia",
    "top_balance_voltage_unavailable": "TOP BALANCE czeka na poprawny pomiar napięcia baterii",
    "top_balance_slot_transition": "TOP BALANCE przygotowuje przejście do następnego slotu TOU",
    "top_balance_completed": "TOP BALANCE potwierdził spadek prądu poniżej progu końcowego",
    "top_balance_manual_stop": "TOP BALANCE zakończony ręcznie",
    "top_balance_invalid_limits": "TOP BALANCE przywraca nastawy po utracie prawidłowych limitów sesji",
    "top_balance_safety": "TOP BALANCE wstrzymuje ładowanie do potwierdzenia warunków bezpieczeństwa",
    "mode_stop": "Przełączenie EMS w obserwację",
    "grid_charge_disabled": "EMS wyłączył doładowanie w aktywnym slocie TOU",
    "external_zero": "Home Assistant zgłosił zmianę nastawy na 0 A. Źródło polecenia nieustalone",
}


def charge_stop_reason(code):
    plain = code.removeprefix("safety_") if isinstance(code, str) else ""
    return CHARGE_STOP_REASONS.get(plain, "EMS wstrzymał doładowanie. Brak szczegółowej przyczyny")


TOP_BALANCE_MESSAGES = {
    "voltage_stopping": "TOP BALANCE wstrzymuje doładowanie po osiągnięciu limitu napięcia.",
    "voltage_limit": "TOP BALANCE czeka na spadek napięcia poniżej ustawionego limitu.",
    "waiting_for_taper": "TOP BALANCE czeka na spadek prądu ładowania poniżej ustawionego progu.",
    "waiting_for_safety": "TOP BALANCE czeka na potwierdzenie pomiarów i warunków ładowania.",
    "waiting_for_settings": "TOP BALANCE wstrzymuje doładowanie do potwierdzenia ustawień falownika.",
}


TOP_BALANCE_ACTIVITY = {
    "waiting_for_zero": "czeka na odczyt nastawy 0 A",
    "setting_target": "ustawia cel SoC i czeka na odczyt",
    "enabling_charge": "czeka na potwierdzenie włączenia doładowania",
    "current_requested": "czeka na odczyt nastawy przyjętej przez Home Assistant",
    "waiting_for_readback": "czeka na odczyt nastawy falownika",
    "waiting_for_charge_measurement": "czeka na świeży pomiar, który potwierdzi ładowanie w tej sesji",
    "waiting_for_dispatch": "czeka na możliwość wysłania nastawy",
    "waiting_for_grid_headroom": "czeka na zapas mocy na GRID lub przyłączu, aby wznowić ładowanie",
    "waiting_for_headroom": "czeka na dostępny prąd",
    "reducing_current": "ogranicza nastawę prądu",
    "charging_allowed": "falownik potwierdził dodatnią nastawę prądu",
    "waiting_for_safety": "sprawdza pomiary i warunki bezpieczeństwa",
    "waiting_for_settings": "czeka na potwierdzenie ustawień falownika",
    "waiting_for_slot": "czeka na odczyt ustawień bieżącego programu TOU",
    "voltage_stopping": "wstrzymuje doładowanie przy limicie napięcia",
    "voltage_limit": "czeka na spadek napięcia",
    "waiting_for_taper": "czeka na spadek prądu baterii",
    "restoring": "przywraca nastawy taryfy",
    "restore_error": "wstrzymał przywracanie nastaw taryfy",
}


def runtime_activity(mode, control, inputs, *, planning=False, next_charge=None):
    """Distinguish a measured battery response from a current setting."""
    reason = control.get("runtime_reason")
    phase = control.get("top_balance_phase")
    if mode != "active":
        if phase in TOP_BALANCE_ACTIVITY:
            return "Obserwacja · sesja TOP BALANCE czeka na warunki wznowienia."
        return ("Obserwacja · EMS przelicza plan." if planning
                else "Obserwacja · EMS odczytuje dane instalacji.")
    if reason == "top_balance_pending":
        return "TOP BALANCE czeka na spełnienie warunków startu."
    if reason == "waiting_for_startup_control":
        return "EMS sprawdza warunki wznowienia sterowania."
    if reason == "summer_limit_restoring":
        return "EMS przywraca ogólny limit ładowania baterii po letniej regulacji PV."
    # Invalid clocks block the whole schedule, even during a retry or TOP BALANCE.
    if reason == "invalid_tou_clock_readback":
        return "Doładowanie wstrzymane. Sprawdź dostępność i kolejność sześciu godzin TOU w Home Assistant."
    battery_w = control.get("actual_battery_w", inputs.get("battery_power"))
    measured = None
    if (inputs.get("telemetry_valid") is True
            and isinstance(battery_w, (int, float)) and isfinite(battery_w)
            and battery_w <= -100):
        power = f"{-battery_w / 1000:.1f}".replace(".", ",")
        measured = f"Pomiar potwierdza ładowanie baterii: {power} kW."
    if phase in TOP_BALANCE_ACTIVITY:
        return " ".join(filter(None, (f"TOP BALANCE · {TOP_BALANCE_ACTIVITY[phase]}.", measured)))
    summer = control.get("summer_control", {})
    if isinstance(summer, dict) and summer.get("status") == "active":
        limit = summer.get("read_a")
        if isinstance(limit, (int, float)) and not isinstance(limit, bool) and isfinite(limit):
            return " ".join(filter(None, (f"Letni eksport · limit ładowania PV {limit:g} A.", measured)))
    tou_activity = {
        "waiting_tou_charge_off_readback": "EMS czeka na potwierdzenie wyłączenia Grid Charge przed zmianą godzin TOU.",
        "waiting_tou_zero_current_readback": "EMS czeka na potwierdzenie 0 A przed synchronizacją TOU.",
        "waiting_tou_clock_readback": "EMS czeka na zgodny odczyt godzin TOU.",
        "waiting_tou_clock_repair_readback": "EMS wstrzymał doładowanie i uzgadnia kolejność godzin TOU. Czeka na świeże odczyty.",
        "waiting_g11_soc_readback": "EMS czeka na potwierdzenie wszystkich sześciu progów SoC harmonogramu G11.",
        "waiting_tou_charge_defaults": "EMS czeka na potwierdzenie stanów Grid Charge zapisanej taryfy.",
        "tariff_program_updated": "EMS sprawdza aktualny program TOU po zapisie.",
    }
    if reason in tou_activity:
        return tou_activity[reason]
    # A new forecast runs in the background. It must not replace the status of
    # the regulator or a real battery measurement while the plan is calculated.
    if reason in ("hardware_mode_mismatch", "correcting_inverter_settings"):
        return "EMS wstrzymuje doładowanie do uzgodnienia ustawień falownika."
    if inputs.get("telemetry_valid") is not True:
        return "EMS czeka na świeże pomiary przed następną decyzją o ładowaniu."
    slot = control.get("g11_slot")
    if isinstance(slot, dict) and slot.get("grid_charge_allowed") is False:
        prefix = f"G11 · slot {slot['slot']}: zasilanie domu z magazynu do {slot['soc']:g}%."
        status = ("Grid Charge wyłączone." if control.get("grid_charge_enabled") is False and inputs.get("current_a") == 0
                  else "Oczekiwanie na potwierdzenie wyłączenia doładowania z sieci.")
        return " ".join(filter(None, (prefix, status, measured)))
    hold = control.get("current_hold_reason")
    # In configured G11, the active user slot is the only ordinary target.
    # A cached forecast or a previous hysteresis latch must never present a
    # currently lower measured SoC as an achieved target.
    g11_prefix = None
    if isinstance(slot, dict) and slot.get("grid_charge_allowed") is True:
        target = slot.get("soc")
        soc = inputs.get("soc")
        if (type(target) in (int, float) and isfinite(target) and 0 <= target <= 100
                and type(soc) in (int, float) and isfinite(soc) and 0 <= soc <= 100
                and inputs.get("soc_valid") is True):
            soc_text, target_text = (f"{value:g}".replace(".", ",") for value in (soc, target))
            g11_prefix = f"G11 · slot {slot['slot']}: SoC {soc_text}%, cel slotu {target_text}%."
            if hold in ("target_reached", "maximum_soc_reached") or control.get("reason") in ("target_reached", "maximum_soc_reached", "target_hysteresis"):
                if soc >= target:
                    read = control.get("read_setting_a", inputs.get("current_a"))
                    message = ("Doładowanie z sieci wstrzymane (0 A)." if read == 0
                               else "EMS kończy doładowanie z sieci; czeka na potwierdzenie 0 A.")
                elif control.get("reason") == "target_hysteresis":
                    message = "Przerwa w ładowaniu zgodnie z histerezą SoC."
                else:
                    message = "EMS sprawdza aktualne warunki doładowania z sieci."
                return " ".join(filter(None, (g11_prefix, message, measured)))
        else:
            g11_prefix = f"G11 · slot {slot['slot']}: brak potwierdzonego odczytu SoC."
            if hold in ("target_reached", "maximum_soc_reached"):
                return g11_prefix
    if hold == "waiting_retry":
        retry_at = control.get("next_current_change_at")
        if isinstance(retry_at, str):
            try:
                local_time = datetime.fromisoformat(retry_at)
                message = f"Kolejna zmiana prądu możliwa najwcześniej o {local_time:%H:%M:%S}."
                return " ".join(filter(None, (g11_prefix, measured, message)))
            except ValueError:
                pass
    activities = {
        "batch_wait": "EMS czeka na końcową część taniego okna.",
        "tariff_window_closed": "EMS czeka na okno taryfy z dozwolonym ładowaniem.",
        "charging_conditions_unconfirmed": "EMS czeka na potwierdzenie ustawień falownika i harmonogramu TOU.",
        "policy_blocked": "EMS nie może teraz doładowywać z sieci.",
        "target_reached": "Cel SoC osiągnięty.",
        "maximum_soc_reached": "Osiągnięto maksymalny SoC ładowania z sieci.",
        "pv_covers_charge_need": "Produkcja PV wystarcza do ładowania baterii.",
        "waiting_readback": "EMS czeka na potwierdzenie nastawy z falownika.",
        "waiting_retry": "EMS czeka na możliwość ponowienia polecenia.",
        "waiting_valid_measurements": "EMS czeka na pomiary potrzebne do zmiany prądu.",
        "initial_start": "EMS przygotowuje start doładowania z sieci.",
        "connection_headroom_blocked": "EMS czeka na wolną moc na przyłączu.",
        "inverter_grid_headroom_blocked": "EMS czeka na wolną moc na porcie GRID falownika.",
        "scheduled_regular": "EMS utrzymuje nastawę do kolejnej dozwolonej korekty.",
    }
    if hold == "tariff_window_closed" and not slot:
        # Positive battery power is discharge. Ignore idle noise, export and
        # loads covered by utility imports before attributing power to the home.
        load, grid = inputs.get("load_power"), inputs.get("grid_power")
        battery = inputs.get("battery_power")
        if (all(type(v) in (int, float) and isfinite(v) for v in (battery_w, battery, load, grid))
                and min(battery, battery_w) >= 100 and grid >= 0 and load - grid >= 100):
            if grid > 50:
                message = "Magazyn wspomaga zasilanie domu."
            else:
                message = "Dom zasilany z magazynu."
        else:
            message = measured or activities[hold]
        if next_charge:
            start, target = next_charge
            level = f"{target:g}".replace(".", ",")
            message += f" Planowane ładowanie z sieci od {start}, do {level}% SoC."
        return message
    message = activities.get(hold)
    if message:
        # A pause in changing the current or in grid charging does not prove a
        # physical stop. PV and an earlier accepted setting can still charge.
        return " ".join(filter(None, (g11_prefix, measured, message)))
    if measured:
        return " ".join(filter(None, (g11_prefix, measured)))
    if control.get("grid_charge_enabled") is True:
        setting_a = control.get("read_setting_a", inputs.get("current_a"))
        if isinstance(setting_a, (int, float)) and isfinite(setting_a) and setting_a > 0:
            setting = f"{setting_a:.2f}".rstrip("0").rstrip(".").replace(".", ",")
            return " ".join(filter(None, (g11_prefix, f"Odczyt nastawy ładowania z sieci: {setting} A. Oczekiwanie na pomiar ładowania.")))
        return " ".join(filter(None, (g11_prefix, "Grid Charge jest włączone. Oczekiwanie na pomiar ładowania.")))
    if g11_prefix:
        return g11_prefix + " EMS nadzoruje harmonogram G11."
    if planning:
        return "EMS przelicza plan ładowania."
    return "EMS nadzoruje plan i limity instalacji."


def runtime_notice(mode, control, inputs):
    """Select one Polish status for both the panel and native entity history."""
    if mode != "active":
        return None
    reason = control.get("runtime_reason")
    if reason == "waiting_for_startup_control":
        return "EMS czeka na potwierdzenie warunków sterowania po uruchomieniu."
    if reason == "hardware_mode_mismatch":
        return "Doładowanie wstrzymane. Ustawienia falownika nie odpowiadają konfiguracji EMS."
    if reason == "correcting_inverter_settings":
        return "EMS wstrzymał doładowanie na czas uzgadniania ustawień falownika."
    if reason == "summer_limit_restoring":
        return "EMS czeka na przywrócenie pierwotnego limitu ładowania po regulacji letniej."
    if inputs.get("telemetry_valid") is not True:
        return "Brak poprawnych, świeżych pomiarów."
    cap_reason = control.get("reason")
    if cap_reason in ("bms_blocked", "safety_bms_blocked"):
        return "BMS nie zezwala na ładowanie baterii."
    # TOP BALANCE publishes its direct cap rather than the ordinary
    # scheduling hold. Use the same descriptions for either source.
    battery_w = control.get("actual_battery_w", inputs.get("battery_power"))
    charging = (isinstance(battery_w, (int, float)) and isfinite(battery_w)
                and battery_w <= -100)
    if cap_reason in ("grid_headroom", "connection_other_phase_headroom"):
        return ("EMS ogranicza doładowanie z sieci — limit mocy na przyłączu."
                if charging else CHARGE_HOLD_MESSAGES["connection_headroom_blocked"])
    if cap_reason == "inverter_grid_headroom":
        return ("EMS ogranicza doładowanie z sieci — limit mocy portu GRID falownika."
                if charging else CHARGE_HOLD_MESSAGES["inverter_grid_headroom_blocked"])
    phase = control.get("top_balance_phase")
    if phase in TOP_BALANCE_MESSAGES:
        return TOP_BALANCE_MESSAGES[phase]
    return CHARGE_HOLD_MESSAGES.get(control.get("current_hold_reason"))
