"""Shared base entity for Ventilation Assistant."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN

if TYPE_CHECKING:
    from . import VentilationCoordinator


class VentilationEntity(Entity):
    """Entity that renders state from a ventilation coordinator.

    Every value is computed on read from the coordinator snapshot, and the
    coordinator pushes a refresh whenever a source entity changes, so entities
    never poll.
    """

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(
        self,
        coordinator: VentilationCoordinator,
        key: str,
        *,
        device_translation_key: str | None = None,
    ) -> None:
        """Initialize the entity for one coordinator."""

        self.coordinator = coordinator
        self._attr_unique_id = f"{coordinator.device_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.device_id)},
            name=coordinator.device_name,
            manufacturer="Ventilation Assistant",
        )
        if device_translation_key is not None:
            self._attr_device_info.translation_key = device_translation_key

    async def async_added_to_hass(self) -> None:
        """Subscribe to coordinator updates."""

        self.async_on_remove(
            self.coordinator.async_add_listener(self._async_coordinator_updated)
        )

    @callback
    def async_entity_id_changed(self, old_entity_id: str) -> None:
        """Accept an entity ID rename in place.

        The coordinator subscription is keyed on the coordinator, not on this
        entity's ID, so there is nothing to re-key. Defining this hook opts the
        entity in to the in-place rename that core applies since 2026.11;
        without it, core removes and re-adds custom entities on every rename,
        a fallback that core drops in 2027.11.
        """

        super().async_entity_id_changed(old_entity_id)

    @callback
    def _async_coordinator_updated(self) -> None:
        """Write the latest state."""

        self.async_write_ha_state()
