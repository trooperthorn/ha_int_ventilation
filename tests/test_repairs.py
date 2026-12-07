"""Configured sources that no longer exist raise a repair issue."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.helpers import issue_registry as ir

from custom_components.ventilation_assistant.const import (
    CONF_INDOOR_TEMP_ENTITIES,
    CONF_OUTDOOR_HUMIDITY_ENTITIES,
    CONF_OUTDOOR_TEMP_ENTITIES,
    DOMAIN,
    ISSUE_MISSING_SOURCES,
)

from .conftest import add_source, global_entry

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant


async def test_stale_sources_raise_an_issue_naming_them(hass: HomeAssistant) -> None:
    """The live install: the global entry still points at the pre-rename IDs."""

    add_source(hass, "sensor.outdoor_weather_station_temperature", "56.1", "°F")
    entry = global_entry(
        {
            CONF_OUTDOOR_TEMP_ENTITIES: ["sensor.utilities_davis_vantage_temperature"],
            CONF_OUTDOOR_HUMIDITY_ENTITIES: ["sensor.utilities_davis_vantage_humidity"],
        },
        area_data={CONF_INDOOR_TEMP_ENTITIES: ["sensor.gone_office_temp"]},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    issue = ir.async_get(hass).async_get_issue(
        DOMAIN, f"{ISSUE_MISSING_SOURCES}_{entry.entry_id}"
    )
    assert issue is not None
    assert issue.severity is ir.IssueSeverity.WARNING
    assert issue.translation_key == ISSUE_MISSING_SOURCES
    assert issue.translation_placeholders == {
        "entry_title": "Ventilation Assistant",
        "entities": (
            "sensor.gone_office_temp, "
            "sensor.utilities_davis_vantage_humidity, "
            "sensor.utilities_davis_vantage_temperature"
        ),
    }


async def test_issue_clears_once_the_sources_are_fixed(hass: HomeAssistant) -> None:
    """Choosing the current entities in the options reloads and clears it."""

    add_source(hass, "sensor.outdoor_weather_station_temperature", "56.1", "°F")
    entry = global_entry(
        {CONF_OUTDOOR_TEMP_ENTITIES: ["sensor.utilities_davis_vantage_temperature"]}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    issue_id = f"{ISSUE_MISSING_SOURCES}_{entry.entry_id}"
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is not None

    hass.config_entries.async_update_entry(
        entry,
        options={
            **entry.options,
            CONF_OUTDOOR_TEMP_ENTITIES: ["sensor.outdoor_weather_station_temperature"],
        },
    )
    await hass.async_block_till_done()

    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is None


async def test_state_only_sources_do_not_count_as_missing(
    hass: HomeAssistant,
) -> None:
    """A YAML template sensor without a unique ID has a state but no registry entry."""

    hass.states.async_set(
        "sensor.yaml_outdoor_temp", "20", {"unit_of_measurement": "°C"}
    )
    entry = global_entry({CONF_OUTDOOR_TEMP_ENTITIES: ["sensor.yaml_outdoor_temp"]})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert (
        ir.async_get(hass).async_get_issue(
            DOMAIN, f"{ISSUE_MISSING_SOURCES}_{entry.entry_id}"
        )
        is None
    )


async def test_removing_the_entry_removes_its_issue(hass: HomeAssistant) -> None:
    entry = global_entry({CONF_OUTDOOR_TEMP_ENTITIES: ["sensor.does_not_exist"]})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    issue_id = f"{ISSUE_MISSING_SOURCES}_{entry.entry_id}"
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is not None

    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()

    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is None
