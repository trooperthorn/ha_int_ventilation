"""Select platform for Ventilation Assistant."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import (
    VentilationCoordinator,
    async_update_device_options,
    config_subentry_id_for,
    device_coordinators_for_entry,
)
from .const import CONF_GLOBAL, CONF_KIND, CONF_PRIORITY, Priority
from .entity import VentilationEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Ventilation Assistant selects."""

    for coordinator in device_coordinators_for_entry(hass, entry):
        async_add_entities(
            [VentilationPrioritySelect(entry, coordinator)],
            config_subentry_id=config_subentry_id_for(entry, coordinator),
        )


class VentilationPrioritySelect(VentilationEntity, SelectEntity):
    """Priority selector for Ventilation Assistant advice."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "priority"

    def __init__(self, entry: ConfigEntry, coordinator: VentilationCoordinator) -> None:
        """Initialize the select."""

        super().__init__(coordinator, "priority")
        self._entry = entry
        self._attr_options = [priority.value for priority in Priority]

    @property
    def current_option(self) -> str:
        """Return the current configured priority."""

        return self.coordinator.comfort_settings.priority.value

    async def async_select_option(self, option: str) -> None:
        """Update the configured priority."""

        if option not in self.options:
            return

        options = (
            dict(self.coordinator.config.options)
            if self._entry.data.get(CONF_KIND) == CONF_GLOBAL
            else dict(self._entry.options)
        )
        options[CONF_PRIORITY] = option
        async_update_device_options(self.hass, self._entry, self.coordinator, options)
