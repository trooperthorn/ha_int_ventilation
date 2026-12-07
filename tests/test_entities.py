"""Entity lifecycle and the upstream paths the ported tests did not reach."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from homeassistant.components.select import ATTR_OPTION, SERVICE_SELECT_OPTION
from homeassistant.components.select import DOMAIN as SELECT_DOMAIN
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.helpers.entity import _entity_class_requires_readd
from pytest_homeassistant.common import MockConfigEntry

from custom_components.ventilation_assistant.binary_sensor import (
    AnyDoorWindowOpenBinarySensor,
)
from custom_components.ventilation_assistant.const import (
    CONF_GLOBAL,
    CONF_KIND,
    CONF_PRIORITY,
    DOMAIN,
)
from custom_components.ventilation_assistant.number import VentilationNumber
from custom_components.ventilation_assistant.select import VentilationPrioritySelect
from custom_components.ventilation_assistant.sensor import VentilationSensor

from .conftest import AREA_SUBENTRY_ID, entity_id_for, global_entry

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant


# Core removes the remove-and-re-add fallback, and this private helper with
# it, in 2027.11. When the import above fails, delete this test.
@pytest.mark.parametrize(
    "entity_class",
    [
        VentilationSensor,
        VentilationNumber,
        AnyDoorWindowOpenBinarySensor,
        VentilationPrioritySelect,
    ],
)
def test_entities_are_renamed_in_place(entity_class: type) -> None:
    assert not _entity_class_requires_readd(entity_class)


async def test_priority_select_writes_the_area_subentry(hass: HomeAssistant) -> None:
    entry = global_entry(area_data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    select_id = entity_id_for(hass, "select", f"{AREA_SUBENTRY_ID}_priority")
    state = hass.states.get(select_id)
    assert state is not None
    assert state.state == "temperature"

    await hass.services.async_call(
        SELECT_DOMAIN,
        SERVICE_SELECT_OPTION,
        {ATTR_ENTITY_ID: select_id, ATTR_OPTION: "humidity"},
        blocking=True,
    )
    await hass.async_block_till_done()

    assert entry.subentries[AREA_SUBENTRY_ID].data[CONF_PRIORITY] == "humidity"
    state = hass.states.get(select_id)
    assert state is not None
    assert state.state == "humidity"


async def test_minor_version_one_priorities_are_lowercased(
    hass: HomeAssistant,
) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Ventilation Assistant",
        data={CONF_KIND: CONF_GLOBAL},
        options={CONF_PRIORITY: "Humidity"},
        unique_id=CONF_GLOBAL,
        version=1,
        minor_version=1,
        subentries_data=[
            {
                "data": {CONF_PRIORITY: "Temperature"},
                "subentry_id": AREA_SUBENTRY_ID,
                "subentry_type": "device",
                "title": "Office",
                "unique_id": None,
            }
        ],
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.minor_version == 2
    assert entry.options[CONF_PRIORITY] == "humidity"
    assert entry.subentries[AREA_SUBENTRY_ID].data[CONF_PRIORITY] == "temperature"
