"""Persistent engine parameters, including the reserve synchronized with Deye."""
from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import EntityCategory
from homeassistant.helpers import entity_registry as er
from .const import DOMAIN, DEFAULT_OPTIONS, OPTION_LABELS, OPTION_RANGES
from .entity import DeyeEMSEntity


async def async_setup_entry(hass, entry, async_add_entities):
    registry = er.async_get(hass)
    # The forecast margin no longer has a control or a sensor. Resolve it by
    # platform and stable unique ID, including renamed or already disabled rows.
    # Never remove a similarly named helper or a record owned by another entry.
    margin_id = registry.async_get_entity_id("number", DOMAIN, f"{entry.entry_id}_reserve_margin_soc_percent")
    margin = registry.async_get(margin_id) if margin_id else None
    if margin is not None and margin.config_entry_id == entry.entry_id:
        registry.async_remove(margin_id)
    # Retain the unrelated retired power limits for rollback as before.
    for key in ("grid_current_max_a", "charge_max_kw"):
        legacy_id = registry.async_get_entity_id("number", DOMAIN, f"{entry.entry_id}_{key}")
        legacy = registry.async_get(legacy_id) if legacy_id else None
        if legacy is not None and legacy.config_entry_id == entry.entry_id and legacy.disabled_by is None:
            registry.async_update_entity(legacy_id, disabled_by=er.RegistryEntryDisabler.INTEGRATION)
    async_add_entities([DeyeEMSNumber(entry.runtime_data, entry, key) for key in OPTION_RANGES])


class DeyeEMSNumber(DeyeEMSEntity, NumberEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator, entry, key):
        super().__init__(coordinator, entry, key, OPTION_LABELS[key])
        self.key = key
        low, high, step, unit = OPTION_RANGES[key]
        self._attr_native_min_value, self._attr_native_max_value = low, high
        self._attr_native_step, self._attr_native_unit_of_measurement = step, unit

    @property
    def native_value(self):
        if self.key == "min_soc_percent":
            return self.coordinator.options["effective_min_soc_percent"]
        return self.coordinator.options.get(self.key, DEFAULT_OPTIONS[self.key])

    @property
    def native_min_value(self):
        if self.key == "min_soc_percent":
            return self.coordinator.options["min_soc_write_min"] or self._attr_native_min_value
        return self._attr_native_min_value

    @property
    def native_max_value(self):
        if self.key == "min_soc_percent":
            return self.coordinator.options["min_soc_write_max"] or self._attr_native_max_value
        return self._attr_native_max_value

    @property
    def native_step(self):
        if self.key == "min_soc_percent":
            return self.coordinator.options["min_soc_write_step"]
        return self._attr_native_step

    @property
    def available(self):
        return super().available and (self.key != "min_soc_percent" or
                                     self.coordinator.options["min_soc_write_min"] is not None)

    async def async_set_native_value(self, value):
        await self.coordinator.async_set_option(self.key, value, from_number_entity=True)

