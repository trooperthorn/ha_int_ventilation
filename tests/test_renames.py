"""Source and own-entity renames must not leave sensors unavailable."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry

from custom_components.ventilation_assistant.const import (
    CONF_DEVICE,
    CONF_DOOR_WINDOW_ENTITIES,
    CONF_INDOOR_HUMIDITY_ENTITIES,
    CONF_INDOOR_TEMP_ENTITIES,
    CONF_KIND,
    CONF_OUTDOOR_HUMIDITY_ENTITIES,
    CONF_OUTDOOR_TEMP_ENTITIES,
    DOMAIN,
    GLOBAL_OUTDOOR_DEVICE_ID,
)

from .conftest import (
    AREA_SUBENTRY_ID,
    add_source,
    entity_id_for,
    global_entry,
    rename_source,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

OLD_TEMP = "sensor.utilities_davis_vantage_temperature"
OLD_HUMIDITY = "sensor.utilities_davis_vantage_humidity"
NEW_TEMP = "sensor.outdoor_weather_station_temperature"
NEW_HUMIDITY = "sensor.outdoor_weather_station_humidity"


def _global_state(hass: HomeAssistant, key: str) -> str:
    entity_id = entity_id_for(hass, "sensor", f"{GLOBAL_OUTDOOR_DEVICE_ID}_{key}")
    state = hass.states.get(entity_id)
    assert state is not None, entity_id
    return state.state


async def test_renamed_global_sources_keep_outdoor_sensors_available(
    hass: HomeAssistant,
) -> None:
    """The renames that broke the live install: Davis sensors moved to new IDs."""

    add_source(hass, OLD_TEMP, "20", "°C")
    add_source(hass, OLD_HUMIDITY, "50", "%")
    entry = global_entry(
        {
            CONF_OUTDOOR_TEMP_ENTITIES: [OLD_TEMP],
            CONF_OUTDOOR_HUMIDITY_ENTITIES: [OLD_HUMIDITY],
        }
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert _global_state(hass, "global_outdoor_temperature") == "20.0"

    rename_source(hass, OLD_TEMP, NEW_TEMP)
    rename_source(hass, OLD_HUMIDITY, NEW_HUMIDITY)
    await hass.async_block_till_done()

    assert entry.options[CONF_OUTDOOR_TEMP_ENTITIES] == [NEW_TEMP]
    assert entry.options[CONF_OUTDOOR_HUMIDITY_ENTITIES] == [NEW_HUMIDITY]
    assert entry.state is ConfigEntryState.LOADED
    assert _global_state(hass, "global_outdoor_temperature") == "20.0"
    assert _global_state(hass, "global_outdoor_humidity") == "50.0"

    # The state listener follows the new ID, not just the stored option.
    hass.states.async_set(NEW_TEMP, "22", {"unit_of_measurement": "°C"})
    await hass.async_block_till_done()
    assert _global_state(hass, "global_outdoor_temperature") == "22.0"


async def test_back_to_back_renames_are_all_migrated(hass: HomeAssistant) -> None:
    """A bulk rename must not lose renames that land while the entry reloads."""

    add_source(hass, OLD_TEMP, "20", "°C")
    add_source(hass, OLD_HUMIDITY, "50", "%")
    entry = global_entry(
        {
            CONF_OUTDOOR_TEMP_ENTITIES: [OLD_TEMP],
            CONF_OUTDOOR_HUMIDITY_ENTITIES: [OLD_HUMIDITY],
        }
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    rename_source(hass, OLD_TEMP, NEW_TEMP)
    # Let the first reload start before the second rename arrives.
    await hass.async_block_till_done()
    rename_source(hass, OLD_HUMIDITY, NEW_HUMIDITY)
    rename_source(hass, NEW_HUMIDITY, "sensor.outdoor_humidity_renamed_twice")
    await hass.async_block_till_done()

    assert entry.options[CONF_OUTDOOR_TEMP_ENTITIES] == [NEW_TEMP]
    assert entry.options[CONF_OUTDOOR_HUMIDITY_ENTITIES] == [
        "sensor.outdoor_humidity_renamed_twice"
    ]
    assert _global_state(hass, "global_outdoor_humidity") == "50.0"


async def test_renamed_area_sources_are_migrated_in_the_subentry(
    hass: HomeAssistant,
) -> None:
    """Per-area sources live in subentry data and must follow renames too."""

    add_source(hass, "sensor.office_temp", "21", "°C")
    add_source(hass, "sensor.office_humidity", "45", "%")
    add_source(hass, "binary_sensor.office_window", "on", None)
    entry = global_entry(
        area_data={
            CONF_INDOOR_TEMP_ENTITIES: ["sensor.office_temp"],
            CONF_INDOOR_HUMIDITY_ENTITIES: ["sensor.office_humidity"],
            CONF_DOOR_WINDOW_ENTITIES: ["binary_sensor.office_window"],
        }
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    rename_source(hass, "sensor.office_temp", "sensor.office_climate_temperature")
    rename_source(hass, "binary_sensor.office_window", "binary_sensor.office_north")
    await hass.async_block_till_done()

    data = entry.subentries[AREA_SUBENTRY_ID].data
    assert data[CONF_INDOOR_TEMP_ENTITIES] == ["sensor.office_climate_temperature"]
    assert data[CONF_INDOOR_HUMIDITY_ENTITIES] == ["sensor.office_humidity"]
    assert data[CONF_DOOR_WINDOW_ENTITIES] == ["binary_sensor.office_north"]

    indoor = hass.states.get(
        entity_id_for(hass, "sensor", f"{AREA_SUBENTRY_ID}_indoor_temperature")
    )
    assert indoor is not None
    assert indoor.state == "21.0"
    window = hass.states.get(
        entity_id_for(hass, "binary_sensor", f"{AREA_SUBENTRY_ID}_any_door_window_open")
    )
    assert window is not None
    assert window.state == "on"


async def test_renamed_sources_are_migrated_in_legacy_area_entries(
    hass: HomeAssistant,
) -> None:
    """Area entries created before subentries keep their sources in options."""

    add_source(hass, "sensor.office_temp", "21", "°C")
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Office",
        data={CONF_KIND: CONF_DEVICE, "name": "Office"},
        options={CONF_INDOOR_TEMP_ENTITIES: ["sensor.office_temp"]},
        version=1,
        minor_version=2,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    rename_source(hass, "sensor.office_temp", "sensor.office_climate_temperature")
    await hass.async_block_till_done()

    assert entry.options[CONF_INDOOR_TEMP_ENTITIES] == [
        "sensor.office_climate_temperature"
    ]
    indoor = hass.states.get(
        entity_id_for(hass, "sensor", f"{entry.entry_id}_indoor_temperature")
    )
    assert indoor is not None
    assert indoor.state == "21.0"


async def test_rename_onto_an_already_configured_source_does_not_duplicate(
    hass: HomeAssistant,
) -> None:
    """Averages must not count one sensor twice after a merge-style rename."""

    add_source(hass, "sensor.temp_a", "20", "°C")
    entry = global_entry(
        {CONF_OUTDOOR_TEMP_ENTITIES: ["sensor.temp_a", "sensor.temp_b"]}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    # sensor.temp_b was never registered, so only the stored list can collide.
    rename_source(hass, "sensor.temp_a", "sensor.temp_b")
    await hass.async_block_till_done()

    assert entry.options[CONF_OUTDOOR_TEMP_ENTITIES] == ["sensor.temp_b"]


@pytest.mark.parametrize(
    ("key", "new_entity_id"),
    [
        ("global_outdoor_temperature", "sensor.outdoor_temperature"),
        ("global_outdoor_humidity", "sensor.outdoor_humidity"),
    ],
)
async def test_renaming_the_global_sensors_keeps_area_outdoor_values(
    hass: HomeAssistant, key: str, new_entity_id: str
) -> None:
    """The live install renamed the integration's own global sensors.

    Areas read the global coordinator object, never the global sensors' entity
    IDs, so the rename must leave the area's outdoor values intact and move the
    global sensor in place.
    """

    add_source(hass, NEW_TEMP, "68", "°F")
    add_source(hass, NEW_HUMIDITY, "50", "%")
    add_source(hass, "sensor.office_temp", "21", "°C")
    entry = global_entry(
        {
            CONF_OUTDOOR_TEMP_ENTITIES: [NEW_TEMP],
            CONF_OUTDOOR_HUMIDITY_ENTITIES: [NEW_HUMIDITY],
        },
        area_data={CONF_INDOOR_TEMP_ENTITIES: ["sensor.office_temp"]},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    ent_reg = er.async_get(hass)
    old_entity_id = entity_id_for(hass, "sensor", f"{GLOBAL_OUTDOOR_DEVICE_ID}_{key}")
    ent_reg.async_update_entity(old_entity_id, new_entity_id=new_entity_id)
    await hass.async_block_till_done()

    assert hass.states.get(old_entity_id) is None
    renamed = hass.states.get(new_entity_id)
    assert renamed is not None
    assert renamed.state != STATE_UNAVAILABLE

    area_outdoor = hass.states.get(
        entity_id_for(hass, "sensor", f"{AREA_SUBENTRY_ID}_outdoor_temperature")
    )
    assert area_outdoor is not None
    assert area_outdoor.state == "20.0"

    # Still live after the rename: a source change reaches both devices.
    hass.states.async_set(NEW_TEMP, "77", {"unit_of_measurement": "°F"})
    await hass.async_block_till_done()
    area_outdoor = hass.states.get(area_outdoor.entity_id)
    assert area_outdoor is not None
    assert area_outdoor.state == "25.0"


async def test_global_sensor_rename_survives_a_reload(hass: HomeAssistant) -> None:
    """The suggested entity ID must not win over the registry on the next setup."""

    add_source(hass, NEW_TEMP, "20", "°C")
    entry = global_entry({CONF_OUTDOOR_TEMP_ENTITIES: [NEW_TEMP]})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    ent_reg = er.async_get(hass)
    old_entity_id = entity_id_for(
        hass, "sensor", f"{GLOBAL_OUTDOOR_DEVICE_ID}_global_outdoor_temperature"
    )
    ent_reg.async_update_entity(
        old_entity_id, new_entity_id="sensor.outdoor_temperature"
    )
    await hass.async_block_till_done()
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get(old_entity_id) is None
    state = hass.states.get("sensor.outdoor_temperature")
    assert state is not None
    assert state.state == "20.0"
