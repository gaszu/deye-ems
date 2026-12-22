"""Portable Deye naming with an explicit preview/save boundary."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
import test_installable as boundary


def source_input(form):
    """Submit the full form, omitting blanks as HA EntitySelector requires."""
    return {marker.key: marker.kw["description"]["suggested_value"]
            for marker in form["data_schema"]
            if marker.kw.get("description", {}).get("suggested_value")}


class EntityPrefix(unittest.IsolatedAsyncioTestCase):
    def flow(self, active=False):
        values = boundary.Installation().flow()
        flow = values["DeyeEMSOptionsFlow"]()
        flow.config_entry = SimpleNamespace(data={}, options={
            "capacity_kwh": 80, "sources": {"soc": "sensor.custom_bms_soc",
                                          "load_power": "sensor.old_load"}},
            runtime_data=SimpleNamespace(mode="active" if active else "shadow"))
        flow.hass = SimpleNamespace(states=SimpleNamespace(get=lambda entity:
            object() if entity == "time.second_time_of_use_1_start" else None))
        return flow, values

    async def test_saved_wizard_sources_cannot_be_overwritten_by_the_manual_form(self):
        flow, _ = self.flow()
        options = flow.config_entry.options
        options.update(entity_prefix="site_", battery_source_profile="yambms",
                       solcast={"api_key": "test-key", "enabled": True})
        options["sources"].update(grid_power="sensor.site_internal_ct_power",
            pv_today="sensor.manual_forecast", soc=boundary.C["YAMBMS_SOURCES"]["soc"])
        form = await flow.async_step_sources()
        keys = {marker.key for marker in form["data_schema"]}
        self.assertTrue({"grid_power", "soc", "pv_today"}.isdisjoint(keys))
        self.assertIn("load_power", keys)
        user = {**source_input(form), "soc": "sensor.other", "load_power": "sensor.changed"}
        saved = (await flow.async_step_sources(user))["data"]["sources"]
        self.assertEqual(saved["load_power"], "sensor.changed")
        for key in ("grid_power", "pv_today", "soc"):
            self.assertEqual(saved[key], options["sources"][key])
        form = await flow.async_step_entity_prefix({"entity_prefix": "house", "battery_source_profile": "manual"})
        self.assertIn("soc", {marker.key for marker in form["data_schema"]})
        saved = (await flow.async_step_sources({**source_input(form), "soc": "sensor.custom"}))["data"]["sources"]
        self.assertEqual(saved["soc"], "sensor.custom")
        self.assertEqual(saved["grid_power"], "sensor.house_internal_ct_power")

    def yam_flow(self, groups, current="deye", saved=None):
        flow, _ = self.flow()
        flow.config_entry.options.update(entity_prefix="demo_", battery_source_profile=current,
            sources={"grid_power": "sensor.demo_internal_ct_power", **(saved or {})})
        states = {entity: object() for group in groups for entity in group.values() if entity}
        flow.hass.states = SimpleNamespace(get=states.get,
            async_entity_ids=lambda domain: [e for e in states if e.startswith(domain + ".")])
        return flow

    @staticmethod
    def bank(prefix):
        return {key: value.replace("yambms_1", prefix)
                for key, value in boundary.C["YAMBMS_SOURCES"].items() if value}

    async def test_old_locked_yam_bindings_are_visible_in_profile_review_only(self):
        bank = self.bank("yambms_1")
        flags = {"battery_alarm": "sensor.demo_device_alarm",
                 "battery_fault": "sensor.demo_device_fault"}
        for choice in ("yambms", "manual"):
            flow = self.yam_flow([bank], "yambms", {**bank, **flags})
            before = deepcopy(flow.config_entry.options)
            form = await flow.async_step_entity_prefix({"entity_prefix": "demo_",
                                                       "battery_source_profile": choice})
            fields = source_input(form)
            self.assertEqual({k: fields[k] for k in bank}, bank)
            self.assertTrue(set(flags).isdisjoint(marker.key for marker in form["data_schema"]))
            self.assertIn("4/4", form["description_placeholders"]["prefix_preview"])
            self.assertEqual(flow.config_entry.options, before)
            result = await flow.async_step_sources({**fields, "soc": "sensor.demo_soc",
                "grid_power": "sensor.intruder", "battery_alarm": "sensor.wrong"})
            saved = result["data"]["sources"]
            self.assertEqual(saved["soc"], "sensor.demo_soc")
            self.assertEqual(saved["grid_power"], before["sources"]["grid_power"])
            self.assertEqual({k: saved[k] for k in flags}, flags)
            self.assertEqual(result["data"]["battery_source_profile"], choice)

    async def test_find_one_aggregate_without_requested_current_or_module_aliases(self):
        for prefix in ("garage_yambms_2", "yam_bms_12"):
            bank = self.bank(prefix)
            flow = self.yam_flow([bank, {"module": "sensor.yambms_1_bms_4_battery_soc",
                "request": "sensor.yambms_1_requested_charge_current"}])
            shown = await flow.async_step_entity_prefix({"entity_prefix": "demo_",
                                                        "battery_source_profile": "yambms"})
            fields = source_input(shown)
            self.assertEqual({key: fields[key] for key in bank}, bank)
            saved = (await flow.async_step_sources(fields))["data"]
            self.assertEqual({key: saved["sources"][key] for key in bank}, bank)
            self.assertEqual(saved["sources"]["battery_power"], "sensor.demo_battery_power")

    async def test_never_mix_two_aggregates_or_replace_a_saved_custom_id(self):
        first, second = self.bank("yambms_1"), self.bank("shed_yambms_2")
        draft = {"entity_prefix": "demo_", "battery_source_profile": "yambms"}
        flow = self.yam_flow([first, second])
        form = await flow.async_step_entity_prefix(draft)
        self.assertTrue(set(first).isdisjoint(source_input(form)))
        self.assertIn("0/4", form["description_placeholders"]["prefix_preview"])
        flow = self.yam_flow([first, second], "yambms", {"soc": second["soc"], "voltage": "sensor.custom"})
        fields = source_input(await flow.async_step_entity_prefix(draft))
        self.assertEqual(fields["voltage"], "sensor.custom")
        self.assertEqual(fields["bms_charge_current"], second["bms_charge_current"])
        flow = self.yam_flow([first], "yambms", {"soc": second["soc"]})
        fields = source_input(await flow.async_step_entity_prefix(draft))
        self.assertEqual(fields["soc"], second["soc"])
        self.assertNotIn("voltage", fields)

    async def test_single_bank_partial_discovery_and_fresh_install_use_the_same_source(self):
        bank = self.bank("garage_yambms_3")
        del bank["bms_charge_current"]
        flow = self.yam_flow([bank])
        form = await flow.async_step_entity_prefix({"entity_prefix": "demo_", "battery_source_profile": "yambms"})
        self.assertIn("3/4", form["description_placeholders"]["prefix_preview"])
        self.assertNotIn("bms_charge_current", source_input(form))
        setup = boundary.Installation().flow()["DeyeEMSConfigFlow"]()
        setup.hass = flow.hass
        result = await setup.async_step_user({"battery_source_profile": "yambms"})
        data = (await boundary.complete_initial_tariff(setup, result))["data"]
        self.assertEqual(data["sources"]["bms_charge_current"], "")
        self.assertEqual({key: data["sources"][key] for key in bank}, bank)

    def test_prefix_changes_only_deye_object_names_and_preserves_domains(self):
        _, values = self.flow()
        prefix, mapping = values["_deye_prefix_sources"](" Second_ ")
        self.assertEqual(prefix, "second_")
        self.assertEqual(mapping["load_power"], "sensor.second_load_power")
        self.assertEqual(mapping["grid_current_number"], "number.second_maximum_battery_grid_charge_current")
        self.assertEqual(mapping["tou_time_1"], "time.second_time_of_use_1_start")
        self.assertEqual(mapping["tou_gc_6"], "switch.second_time_of_use_6_grid_charge")
        for key in ("bms_blocking_charge", "pv_today", "pc_energy_total"):
            self.assertNotIn(key, mapping)
        self.assertEqual(mapping["soc"], "sensor.second_battery_bms_soc")
        self.assertEqual(mapping["voltage"], "sensor.second_battery_voltage")
        self.assertEqual(mapping["bms_charge_current"], "sensor.second_battery_bms_charging_current")

    def test_invalid_prefixes_are_rejected(self):
        _, values = self.flow()
        for prefix in (None, True, "", "___", "sensor.second_", "second inverter", "zażółć", "a"*101):
            with self.subTest(prefix=prefix), self.assertRaises(ValueError):
                values["_deye_prefix_sources"](prefix)

    async def test_preview_counts_missing_and_does_not_save_or_mutate_entry(self):
        flow, _ = self.flow()
        before = deepcopy(flow.config_entry.options)
        result = await flow.async_step_entity_prefix({"entity_prefix": "second_"})
        self.assertEqual(result["type"], "form")
        self.assertEqual(result["step_id"], "sources")
        preview = result["description_placeholders"]["prefix_preview"]
        self.assertIn("Znaleziono 1/", preview)
        self.assertIn("number.second_maximum_battery_grid_charge_current", preview)
        self.assertNotIn("load_power", flow._source_mapping_draft)
        fields = {marker.key: marker for marker in result["data_schema"]}
        self.assertEqual(fields["load_power"].kw["description"]["suggested_value"],
                         "sensor.old_load")
        self.assertEqual(flow.config_entry.options, before)

    async def test_previous_prefix_from_data_or_options_updates_its_generated_mappings(self):
        for location in ("data", "options"):
            with self.subTest(location=location):
                flow, _ = self.flow()
                stored = getattr(flow.config_entry, location)
                stored["entity_prefix"] = "first_"
                stored.setdefault("sources", {}).update(
                    grid_current_number="number.first_maximum_battery_grid_charge_current",
                    tou_time_1="time.first_time_of_use_1_start")
                before_data, before_options = (deepcopy(flow.config_entry.data),
                                               deepcopy(flow.config_entry.options))
                shown = await flow.async_step_entity_prefix()
                marker = next(marker for marker in shown["data_schema"] if marker.key == "entity_prefix")
                self.assertEqual(marker.kw["default"], "first_")
                shown = await flow.async_step_entity_prefix({"entity_prefix": "second"})
                saved = (await flow.async_step_sources(source_input(shown)))["data"]
                self.assertEqual(saved["entity_prefix"], "second_")
                self.assertEqual(saved["sources"]["grid_current_number"],
                                 "number.second_maximum_battery_grid_charge_current")
                self.assertEqual(saved["sources"]["tou_time_1"], "time.second_time_of_use_1_start")
                self.assertEqual(saved["sources"]["load_power"], "sensor.old_load")
                self.assertEqual(flow.config_entry.data, before_data)
                self.assertEqual(flow.config_entry.options, before_options)

    async def test_options_prefix_takes_precedence_over_initial_data_prefix(self):
        flow, _ = self.flow()
        flow.config_entry.data["entity_prefix"] = "initial_"
        flow.config_entry.options.update(entity_prefix="current_")
        flow.config_entry.options["sources"]["grid_current_number"] = (
            "number.current_maximum_battery_grid_charge_current")
        shown = await flow.async_step_entity_prefix()
        marker = next(marker for marker in shown["data_schema"] if marker.key == "entity_prefix")
        self.assertEqual(marker.kw["default"], "current_")
        shown = await flow.async_step_entity_prefix({"entity_prefix": "second"})
        saved = (await flow.async_step_sources(source_input(shown)))["data"]
        self.assertEqual(saved["sources"]["grid_current_number"],
                         "number.second_maximum_battery_grid_charge_current")

    async def test_prefix_preserves_explicitly_disabled_and_manual_sources(self):
        flow, _ = self.flow()
        preserved = {"ct_grid_power": "", "load_power": "sensor.old_load",
                     "soc": "sensor.custom_bms_soc", "voltage": "sensor.custom_bms_voltage",
                     "bms_charge_current": "sensor.custom_bms_charge_current",
                     "bms_blocking_charge": "sensor.custom_bms_blocking_charge",
                     "pv_today": "sensor.saved_pv_forecast"}
        flow.config_entry.options["sources"].update(preserved)
        shown = await flow.async_step_entity_prefix({"entity_prefix": "second"})
        saved = (await flow.async_step_sources(source_input(shown)))["data"]
        self.assertEqual({key: saved["sources"][key] for key in preserved}, preserved)
        self.assertFalse(set(preserved) & set(flow._source_mapping_draft))

    async def test_save_allows_manual_override_and_preserves_other_sources_options(self):
        flow, _ = self.flow()
        shown = await flow.async_step_entity_prefix({"entity_prefix": "second"})
        result = await flow.async_step_sources({**source_input(shown),
                                              "load_power": "sensor.manual_load"})
        saved = result["data"]
        self.assertEqual(saved["entity_prefix"], "second_")
        self.assertEqual(saved["sources"]["load_power"], "sensor.manual_load")
        self.assertEqual(saved["sources"]["soc"], "sensor.custom_bms_soc")
        self.assertEqual(saved["sources"]["pv_today"], boundary.C["DEFAULT_SOURCES"]["pv_today"])
        self.assertEqual(saved["capacity_kwh"], 80)
        self.assertEqual(flow.config_entry.runtime_data.mode, "shadow")

    async def test_clearing_optional_fields_omits_entity_ids_and_disables_saved_sources(self):
        flow, _ = self.flow()
        flow.config_entry.options["sources"]["pv_today"] = "sensor.saved_forecast"
        before = deepcopy(flow.config_entry.options)
        shown = await flow.async_step_sources()
        submitted = source_input(shown)
        submitted.pop("pv_today")
        submitted.pop("load_power")
        self.assertTrue(all(submitted.values()))
        self.assertEqual(flow.config_entry.options, before)
        result = await flow.async_step_sources(submitted)
        self.assertEqual(result["data"]["sources"]["pv_today"], "")
        self.assertEqual(result["data"]["sources"]["load_power"], "")
        self.assertEqual(result["data"]["sources"]["soc"], "sensor.custom_bms_soc")
        self.assertEqual(flow.config_entry.options, before)

    async def test_active_mode_blocks_preview_and_later_confirmation(self):
        flow, _ = self.flow(True)
        result = await flow.async_step_entity_prefix({"entity_prefix": "second"})
        self.assertEqual(result["reason"], "stop_before_mapping")
        flow.config_entry.runtime_data.mode = "shadow"
        await flow.async_step_entity_prefix({"entity_prefix": "second"})
        flow.config_entry.runtime_data.mode = "active"
        result = await flow.async_step_sources({})
        self.assertEqual(result["reason"], "stop_before_mapping")

    async def test_initial_setup_supports_prefix_and_starts_with_default_observation(self):
        _, values = self.flow()
        flow = values["DeyeEMSConfigFlow"]()
        result = await flow.async_step_user({"entity_prefix": "second", "min_soc_percent": 40})
        result = await boundary.complete_initial_tariff(flow, result)
        self.assertEqual(result["type"], "create_entry")
        self.assertEqual(result["data"]["sources"]["work_mode"], "select.second_system_work_mode")
        self.assertEqual(result["data"]["entity_prefix"], "second_")
        self.assertNotIn("active", result["data"])

    async def test_invalid_input_keeps_form_open(self):
        flow, values = self.flow()
        result = await flow.async_step_entity_prefix({"entity_prefix": "sensor.bad"})
        self.assertEqual(result["errors"], {"base": "invalid_entity_prefix"})
        result = await values["DeyeEMSConfigFlow"]().async_step_user({"entity_prefix": "sensor.bad"})
        self.assertEqual(result["errors"]["entity_prefix"], "invalid_entity_prefix")
