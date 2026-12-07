"""Config, options and subentry flows against the real flow manager.

These replace upstream's stubbed schema tests, which replaced the
homeassistant package in sys.modules and cannot share a session with the real
harness. The scenarios they covered are kept: selector shapes, CO2 bound
validation, normalizing selector values, and prefilling only configured
overrides.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_NAME
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import selector
from homeassistant.util.unit_system import METRIC_SYSTEM, US_CUSTOMARY_SYSTEM

from custom_components.ventilation_assistant import config_flow
from custom_components.ventilation_assistant.const import (
    CONF_COMFORT_CO2_MAX,
    CONF_COMFORT_CO2_MIN,
    CONF_COMFORT_RH_MAX,
    CONF_COMFORT_RH_MIN,
    CONF_COMFORT_TEMP_MAX,
    CONF_COMFORT_TEMP_MIN,
    CONF_DEVICE,
    CONF_GLOBAL,
    CONF_INDOOR_CO2_ENTITIES,
    CONF_INDOOR_HUMIDITY_ENTITIES,
    CONF_INDOOR_TEMP_ENTITIES,
    CONF_KIND,
    CONF_OUTDOOR_CO2_ENTITIES,
    CONF_OUTDOOR_TEMP_ENTITIES,
    CONF_PRIORITY,
    DOMAIN,
)

from .conftest import AREA_SUBENTRY_ID, global_entry

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

GLOBAL_INPUT_F = {
    CONF_OUTDOOR_TEMP_ENTITIES: ["sensor.outdoor_temp"],
    CONF_COMFORT_TEMP_MIN: 68.0,
    CONF_COMFORT_TEMP_MAX: 75.2,
    CONF_COMFORT_RH_MIN: 40,
    CONF_COMFORT_RH_MAX: 60,
    CONF_COMFORT_CO2_MIN: 400,
    CONF_COMFORT_CO2_MAX: 2000,
    CONF_PRIORITY: "temperature",
}


def _default(schema: Any, key: str) -> Any:
    for marker in schema.schema:
        if marker == key:
            default = getattr(marker, "default", None)
            return default() if callable(default) else None
    raise KeyError(key)


def _field(schema: Any, key: str) -> Any:
    for marker, value in schema.schema.items():
        if marker == key:
            return value
    raise KeyError(key)


async def test_user_flow_stores_fahrenheit_input_as_celsius(
    hass: HomeAssistant,
) -> None:
    hass.config.units = US_CUSTOMARY_SYSTEM
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "global"
    # The 19 C and 24 C built-in defaults, shown in Fahrenheit.
    assert _default(result["data_schema"], CONF_COMFORT_TEMP_MIN) == 66.2
    assert _default(result["data_schema"], CONF_COMFORT_TEMP_MAX) == 75.2
    temp_selector = _field(result["data_schema"], CONF_COMFORT_TEMP_MIN)
    assert temp_selector.config["unit_of_measurement"] == "°F"
    assert temp_selector.config["min"] == -22.0
    assert temp_selector.config["max"] == 122.0

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], GLOBAL_INPUT_F
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_KIND: CONF_GLOBAL}
    options = result["result"].options
    assert options[CONF_COMFORT_TEMP_MIN] == 20.0
    assert options[CONF_COMFORT_TEMP_MAX] == 24.0
    assert options[CONF_OUTDOOR_TEMP_ENTITIES] == ["sensor.outdoor_temp"]


async def test_user_flow_rejects_inverted_co2_bounds(hass: HomeAssistant) -> None:
    hass.config.units = METRIC_SYSTEM
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            **GLOBAL_INPUT_F,
            CONF_COMFORT_TEMP_MIN: 20.5,
            CONF_COMFORT_TEMP_MAX: 24,
            CONF_COMFORT_CO2_MIN: 2000,
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_co2_range"}
    # The rejected form keeps what the user typed.
    assert _default(result["data_schema"], CONF_COMFORT_TEMP_MIN) == 20.5


async def test_second_user_flow_aborts(hass: HomeAssistant) -> None:
    global_entry().add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_global_options_round_trip_in_fahrenheit(hass: HomeAssistant) -> None:
    hass.config.units = US_CUSTOMARY_SYSTEM
    entry = global_entry({**GLOBAL_INPUT_F, CONF_COMFORT_TEMP_MIN: 20.0})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert _default(result["data_schema"], CONF_COMFORT_TEMP_MIN) == 68.0

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {**GLOBAL_INPUT_F, CONF_COMFORT_TEMP_MIN: 64.4}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_COMFORT_TEMP_MIN] == 18.0


async def test_area_subentry_flow_creates_and_reconfigures(
    hass: HomeAssistant,
) -> None:
    hass.config.units = US_CUSTOMARY_SYSTEM
    entry = global_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, CONF_DEVICE), context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    # No override configured yet, so nothing is prefilled.
    assert _default(result["data_schema"], CONF_COMFORT_TEMP_MIN) is None

    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {
            CONF_NAME: "Bedroom",
            CONF_INDOOR_TEMP_ENTITIES: ["sensor.bedroom_temp"],
            CONF_COMFORT_TEMP_MIN: 68,
            CONF_PRIORITY: "",
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    subentry = next(sub for sub in entry.subentries.values() if sub.title == "Bedroom")
    # Omitted source lists are stored empty, and only typed overrides are kept.
    assert subentry.data[CONF_INDOOR_TEMP_ENTITIES] == ["sensor.bedroom_temp"]
    assert subentry.data[CONF_INDOOR_HUMIDITY_ENTITIES] == []
    assert subentry.data[CONF_COMFORT_TEMP_MIN] == 20.0
    assert CONF_COMFORT_TEMP_MAX not in subentry.data
    assert CONF_PRIORITY not in subentry.data

    result = await entry.start_subentry_reconfigure_flow(hass, subentry.subentry_id)
    assert result["step_id"] == "reconfigure"
    assert _default(result["data_schema"], CONF_COMFORT_TEMP_MIN) == 68.0
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {CONF_COMFORT_TEMP_MIN: 70.7, CONF_PRIORITY: ""}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert entry.subentries[subentry.subentry_id].data[CONF_COMFORT_TEMP_MIN] == 21.5


async def test_duplicate_area_name_aborts(hass: HomeAssistant) -> None:
    entry = global_entry(area_data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, CONF_DEVICE), context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {CONF_NAME: "office", CONF_PRIORITY: ""}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert set(entry.subentries) == {AREA_SUBENTRY_ID}


def test_co2_entity_selectors_only_allow_carbon_dioxide_sensors() -> None:
    selectors = [
        _field(config_flow._global_schema(), CONF_OUTDOOR_CO2_ENTITIES),
        _field(config_flow._device_schema(), CONF_INDOOR_CO2_ENTITIES),
        _field(config_flow._device_schema(), CONF_OUTDOOR_CO2_ENTITIES),
    ]
    for entity_selector in selectors:
        assert isinstance(entity_selector, selector.EntitySelector)
        assert entity_selector.config["domain"] == ["sensor"]
        assert entity_selector.config["device_class"] == ["carbon_dioxide"]
        assert entity_selector.config["multiple"] is True


@pytest.mark.parametrize(
    ("key", "expected"),
    [
        (CONF_COMFORT_TEMP_MIN, {"min": -30.0, "max": 50.0, "step": 0.5, "unit": "°C"}),
        (CONF_COMFORT_RH_MIN, {"min": 0, "max": 100, "step": 1, "unit": "%"}),
        (CONF_COMFORT_CO2_MIN, {"min": 1, "max": 10000, "step": 1, "unit": "ppm"}),
    ],
)
def test_comfort_overrides_use_box_number_selectors(
    key: str, expected: dict[str, Any]
) -> None:
    number = _field(config_flow._device_schema(), key)
    assert isinstance(number, selector.NumberSelector)
    assert number.config["min"] == expected["min"]
    assert number.config["max"] == expected["max"]
    assert number.config["step"] == expected["step"]
    assert number.config["unit_of_measurement"] == expected["unit"]
    assert number.config["mode"] == selector.NumberSelectorMode.BOX


def test_area_schema_prefills_only_configured_overrides() -> None:
    assert _default(config_flow._device_schema(), CONF_COMFORT_TEMP_MIN) is None
    configured = config_flow._device_schema({CONF_COMFORT_TEMP_MIN: 20.5})
    assert _default(configured, CONF_COMFORT_TEMP_MIN) == 20.5


def test_co2_bounds_require_minimum_below_maximum() -> None:
    assert config_flow._co2_bounds_valid(
        {CONF_COMFORT_CO2_MIN: 400, CONF_COMFORT_CO2_MAX: 2000}
    )
    assert not config_flow._co2_bounds_valid(
        {CONF_COMFORT_CO2_MIN: 2000, CONF_COMFORT_CO2_MAX: 2000}
    )
