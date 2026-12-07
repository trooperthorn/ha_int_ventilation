"""Temperature units: Celsius math inside, the unit system's unit outside."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from homeassistant.components.number import ATTR_VALUE, SERVICE_SET_VALUE
from homeassistant.components.number import DOMAIN as NUMBER_DOMAIN
from homeassistant.const import ATTR_ENTITY_ID, ATTR_UNIT_OF_MEASUREMENT
from homeassistant.helpers import entity_registry as er
from homeassistant.util.unit_system import METRIC_SYSTEM, US_CUSTOMARY_SYSTEM

from custom_components.ventilation_assistant.calculations import (
    absolute_humidity,
    dew_point,
)
from custom_components.ventilation_assistant.const import (
    CONF_COMFORT_TEMP_MIN,
    CONF_INDOOR_HUMIDITY_ENTITIES,
    CONF_INDOOR_TEMP_ENTITIES,
    CONF_OUTDOOR_HUMIDITY_ENTITIES,
    CONF_OUTDOOR_TEMP_ENTITIES,
    DOMAIN,
    GLOBAL_OUTDOOR_DEVICE_ID,
)

from .conftest import AREA_SUBENTRY_ID, add_source, entity_id_for, global_entry

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant, State


def _state(hass: HomeAssistant, platform: str, unique_id: str) -> State:
    state = hass.states.get(entity_id_for(hass, platform, unique_id))
    assert state is not None, unique_id
    return state


async def _setup(hass: HomeAssistant, entry_options: dict, area: dict | None = None):
    entry = global_entry(entry_options, area_data=area)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


@pytest.mark.parametrize(
    ("value", "unit"),
    [("68", "°F"), ("20", "°C"), ("293.15", "K")],
)
async def test_source_temperatures_are_converted_before_the_humidity_math(
    hass: HomeAssistant, value: str, unit: str
) -> None:
    """Issue 12: a Fahrenheit (or Kelvin) source must enter the math as Celsius."""

    hass.config.units = METRIC_SYSTEM
    add_source(hass, "sensor.outdoor_temp", value, unit)
    add_source(hass, "sensor.outdoor_humidity", "50", "%")
    await _setup(
        hass,
        {
            CONF_OUTDOOR_TEMP_ENTITIES: ["sensor.outdoor_temp"],
            CONF_OUTDOOR_HUMIDITY_ENTITIES: ["sensor.outdoor_humidity"],
        },
    )

    temperature = _state(
        hass, "sensor", f"{GLOBAL_OUTDOOR_DEVICE_ID}_global_outdoor_temperature"
    )
    assert float(temperature.state) == pytest.approx(20.0)
    ah = _state(
        hass, "sensor", f"{GLOBAL_OUTDOOR_DEVICE_ID}_global_absolute_outdoor_humidity"
    )
    assert float(ah.state) == pytest.approx(absolute_humidity(20.0, 50.0))
    dew = _state(hass, "sensor", f"{GLOBAL_OUTDOOR_DEVICE_ID}_global_outdoor_dew_point")
    assert float(dew.state) == pytest.approx(dew_point(20.0, 50.0), abs=0.01)


async def test_source_with_a_non_temperature_unit_is_ignored(
    hass: HomeAssistant,
) -> None:
    """Unavailable beats wrong: an unknown unit is not guessed to be Celsius."""

    add_source(hass, "sensor.outdoor_temp", "20", "%")
    await _setup(hass, {CONF_OUTDOOR_TEMP_ENTITIES: ["sensor.outdoor_temp"]})

    temperature = _state(
        hass, "sensor", f"{GLOBAL_OUTDOOR_DEVICE_ID}_global_outdoor_temperature"
    )
    assert temperature.state == "unavailable"


async def test_fahrenheit_install_shows_fahrenheit(hass: HomeAssistant) -> None:
    """On a US customary install every temperature reads in Fahrenheit."""

    hass.config.units = US_CUSTOMARY_SYSTEM
    add_source(hass, "sensor.outdoor_temp", "56.1", "°F")
    add_source(hass, "sensor.outdoor_humidity", "65", "%")
    add_source(hass, "sensor.office_temp", "68", "°F")
    add_source(hass, "sensor.office_humidity", "40", "%")
    await _setup(
        hass,
        {
            CONF_OUTDOOR_TEMP_ENTITIES: ["sensor.outdoor_temp"],
            CONF_OUTDOOR_HUMIDITY_ENTITIES: ["sensor.outdoor_humidity"],
        },
        area={
            CONF_INDOOR_TEMP_ENTITIES: ["sensor.office_temp"],
            CONF_INDOOR_HUMIDITY_ENTITIES: ["sensor.office_humidity"],
        },
    )

    outdoor = _state(
        hass, "sensor", f"{GLOBAL_OUTDOOR_DEVICE_ID}_global_outdoor_temperature"
    )
    assert outdoor.attributes[ATTR_UNIT_OF_MEASUREMENT] == "°F"
    assert float(outdoor.state) == pytest.approx(56.1, abs=0.05)

    indoor = _state(hass, "sensor", f"{AREA_SUBENTRY_ID}_indoor_temperature")
    assert indoor.attributes[ATTR_UNIT_OF_MEASUREMENT] == "°F"
    assert float(indoor.state) == pytest.approx(68.0, abs=0.05)

    dew = _state(hass, "sensor", f"{AREA_SUBENTRY_ID}_indoor_dew_point")
    assert dew.attributes[ATTR_UNIT_OF_MEASUREMENT] == "°F"
    # 20 C at 40 percent has its dew point near 6.0 C, which is about 42.8 F.
    assert float(dew.state) == pytest.approx(
        dew_point(20.0, 40.0) * 9 / 5 + 32, abs=0.1
    )


async def test_temperature_difference_is_scaled_not_offset(
    hass: HomeAssistant,
) -> None:
    """A 5 degree C difference is 9 degrees F; as a plain temperature it read 41."""

    hass.config.units = US_CUSTOMARY_SYSTEM
    add_source(hass, "sensor.outdoor_temp", "77", "°F")
    add_source(hass, "sensor.office_temp", "68", "°F")
    await _setup(
        hass,
        {CONF_OUTDOOR_TEMP_ENTITIES: ["sensor.outdoor_temp"]},
        area={CONF_INDOOR_TEMP_ENTITIES: ["sensor.office_temp"]},
    )

    delta = _state(
        hass, "sensor", f"{AREA_SUBENTRY_ID}_indoor_outdoor_temperature_difference"
    )
    assert delta.attributes[ATTR_UNIT_OF_MEASUREMENT] == "°F"
    assert float(delta.state) == pytest.approx(9.0, abs=0.05)


async def test_temperature_difference_stays_celsius_on_metric(
    hass: HomeAssistant,
) -> None:
    hass.config.units = METRIC_SYSTEM
    add_source(hass, "sensor.outdoor_temp", "25", "°C")
    add_source(hass, "sensor.office_temp", "20", "°C")
    await _setup(
        hass,
        {CONF_OUTDOOR_TEMP_ENTITIES: ["sensor.outdoor_temp"]},
        area={CONF_INDOOR_TEMP_ENTITIES: ["sensor.office_temp"]},
    )

    delta = _state(
        hass, "sensor", f"{AREA_SUBENTRY_ID}_indoor_outdoor_temperature_difference"
    )
    assert delta.attributes[ATTR_UNIT_OF_MEASUREMENT] == "°C"
    assert float(delta.state) == pytest.approx(5.0)


async def test_comfort_temperature_number_reads_and_writes_fahrenheit(
    hass: HomeAssistant,
) -> None:
    """The config number shows Fahrenheit and stores Celsius."""

    hass.config.units = US_CUSTOMARY_SYSTEM
    entry = await _setup(hass, {}, area={})

    number_id = entity_id_for(hass, "number", f"{AREA_SUBENTRY_ID}_comfort_temp_min")
    number = hass.states.get(number_id)
    assert number is not None
    assert number.attributes[ATTR_UNIT_OF_MEASUREMENT] == "°F"
    # The built-in default is 19 C.
    assert float(number.state) == pytest.approx(66.2)

    await hass.services.async_call(
        NUMBER_DOMAIN,
        SERVICE_SET_VALUE,
        {ATTR_ENTITY_ID: number_id, ATTR_VALUE: 68},
        blocking=True,
    )
    await hass.async_block_till_done()

    stored = entry.subentries[AREA_SUBENTRY_ID].data[CONF_COMFORT_TEMP_MIN]
    assert stored == pytest.approx(20.0)
    number = hass.states.get(number_id)
    assert number is not None
    assert float(number.state) == pytest.approx(68.0)


async def test_upgraded_difference_sensor_keeps_fahrenheit(
    hass: HomeAssistant,
) -> None:
    """An upstream install registered the difference as a plain temperature.

    On a Fahrenheit install, upstream's registry entry carries °F as its
    suggested unit. After the upgrade the value must stay in °F and become a
    correctly scaled delta.
    """

    hass.config.units = US_CUSTOMARY_SYSTEM
    er.async_get(hass).async_get_or_create(
        "sensor",
        DOMAIN,
        f"{AREA_SUBENTRY_ID}_indoor_outdoor_temperature_difference",
        suggested_object_id="office_projected_indoor_temperature_difference",
        original_device_class="temperature",
        unit_of_measurement="°F",
        get_initial_options=lambda: {
            "sensor.private": {"suggested_unit_of_measurement": "°F"}
        },
    )
    add_source(hass, "sensor.outdoor_temp", "77", "°F")
    add_source(hass, "sensor.office_temp", "68", "°F")
    await _setup(
        hass,
        {CONF_OUTDOOR_TEMP_ENTITIES: ["sensor.outdoor_temp"]},
        area={CONF_INDOOR_TEMP_ENTITIES: ["sensor.office_temp"]},
    )

    delta = hass.states.get("sensor.office_projected_indoor_temperature_difference")
    assert delta is not None
    assert delta.attributes[ATTR_UNIT_OF_MEASUREMENT] == "°F"
    assert float(delta.state) == pytest.approx(9.0, abs=0.05)
