"""Shared fixtures and helpers for the pytest-homeassistant suites."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry

from custom_components.ventilation_assistant.const import (
    CONF_DEVICE,
    CONF_GLOBAL,
    CONF_KIND,
    DOMAIN,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

AREA_SUBENTRY_ID = "area_office"


def add_source(
    hass: HomeAssistant,
    entity_id: str,
    state: str,
    unit: str | None,
    *,
    device_class: str | None = None,
) -> None:
    """Register a source sensor in the entity registry and give it a state.

    Registry entries matter here: a rename is an entity registry update, so a
    source that only exists in the state machine could never be renamed.
    """

    domain, object_id = entity_id.split(".", 1)
    er.async_get(hass).async_get_or_create(
        domain,
        "test_source",
        object_id,
        suggested_object_id=object_id,
    )
    attributes: dict[str, Any] = {}
    if unit is not None:
        attributes["unit_of_measurement"] = unit
    if device_class is not None:
        attributes["device_class"] = device_class
    hass.states.async_set(entity_id, state, attributes)


def rename_source(hass: HomeAssistant, old_entity_id: str, new_entity_id: str) -> None:
    """Rename a source the way the UI does and move its state along.

    A real integration rewrites its state under the new ID once the registry
    reports the rename; the bare registry entries used here cannot, so the
    test moves the state itself.
    """

    state = hass.states.get(old_entity_id)
    er.async_get(hass).async_update_entity(old_entity_id, new_entity_id=new_entity_id)
    if state is not None:
        hass.states.async_remove(old_entity_id)
        hass.states.async_set(new_entity_id, state.state, dict(state.attributes))


def global_entry(
    options: dict[str, Any] | None = None,
    area_data: dict[str, Any] | None = None,
) -> MockConfigEntry:
    """Return the singleton global entry, optionally with one area subentry."""

    subentries = []
    if area_data is not None:
        subentries.append(
            {
                "data": area_data,
                "subentry_id": AREA_SUBENTRY_ID,
                "subentry_type": CONF_DEVICE,
                "title": "Office",
                "unique_id": None,
            }
        )
    return MockConfigEntry(
        domain=DOMAIN,
        title="Ventilation Assistant",
        data={CONF_KIND: CONF_GLOBAL},
        options=options or {},
        unique_id=CONF_GLOBAL,
        version=1,
        minor_version=2,
        subentries_data=subentries,
    )


def entity_id_for(hass: HomeAssistant, platform: str, unique_id: str) -> str:
    """Resolve one of this integration's entities through the registry."""

    entity_id = er.async_get(hass).async_get_entity_id(platform, DOMAIN, unique_id)
    assert entity_id is not None, unique_id
    return entity_id
