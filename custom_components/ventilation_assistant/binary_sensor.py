"""Binary sensor platform for Ventilation Assistant."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import (
    VentilationCoordinator,
    config_subentry_id_for,
    device_coordinators_for_entry,
)
from .entity import VentilationEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Ventilation Assistant binary sensors."""

    for coordinator in device_coordinators_for_entry(hass, entry):
        async_add_entities(
            [AnyDoorWindowOpenBinarySensor(coordinator)],
            config_subentry_id=config_subentry_id_for(entry, coordinator),
        )


class AnyDoorWindowOpenBinarySensor(VentilationEntity, BinarySensorEntity):
    """Whether any configured door or window contact is open."""

    _attr_translation_key = "any_door_window_open"
    _attr_device_class = BinarySensorDeviceClass.OPENING

    def __init__(self, coordinator: VentilationCoordinator) -> None:
        """Initialize the binary sensor."""

        super().__init__(coordinator, "any_door_window_open")

    @property
    def available(self) -> bool:
        """Return whether the current contact state is available."""

        return self.coordinator.snapshot().any_open is not None

    @property
    def is_on(self) -> bool | None:
        """Return whether any configured contact is open."""

        return self.coordinator.snapshot().any_open
