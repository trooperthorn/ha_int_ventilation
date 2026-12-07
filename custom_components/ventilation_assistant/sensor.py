"""Sensor platform for Ventilation Assistant."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import UnitOfRatio, UnitOfTemperature

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import (
    GlobalOutdoorCoordinator,
    VentilationCoordinator,
    config_subentry_id_for,
    coordinators_for_entry,
)
from .const import (
    GLOBAL_OUTDOOR_ABSOLUTE_HUMIDITY_ENTITY_ID,
    GLOBAL_OUTDOOR_CO2_ENTITY_ID,
    GLOBAL_OUTDOOR_DEVICE_TRANSLATION_KEY,
    GLOBAL_OUTDOOR_DEW_POINT_ENTITY_ID,
    GLOBAL_OUTDOOR_HUMIDITY_ENTITY_ID,
    GLOBAL_OUTDOOR_TEMP_ENTITY_ID,
    Advice,
)
from .entity import VentilationEntity

ABSOLUTE_HUMIDITY_UNIT = "g/m³"


@dataclass(frozen=True, kw_only=True)
class VentilationSensorEntityDescription(SensorEntityDescription):
    """Description for a Ventilation Assistant sensor."""

    value_key: str


SENSOR_DESCRIPTIONS = (
    VentilationSensorEntityDescription(
        key="indoor_temperature",
        translation_key="indoor_temperature",
        value_key="indoor_temp",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    VentilationSensorEntityDescription(
        key="indoor_humidity",
        translation_key="indoor_humidity",
        value_key="indoor_rh",
        native_unit_of_measurement=UnitOfRatio.PERCENTAGE,
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    VentilationSensorEntityDescription(
        key="indoor_carbon_dioxide",
        translation_key="indoor_carbon_dioxide",
        value_key="indoor_co2",
        native_unit_of_measurement=UnitOfRatio.PARTS_PER_MILLION,
        device_class=SensorDeviceClass.CO2,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    VentilationSensorEntityDescription(
        key="indoor_absolute_humidity",
        translation_key="indoor_absolute_humidity",
        value_key="indoor_absolute_humidity",
        native_unit_of_measurement=ABSOLUTE_HUMIDITY_UNIT,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    VentilationSensorEntityDescription(
        key="indoor_projected_absolute_humidity",
        translation_key="indoor_projected_absolute_humidity",
        value_key="indoor_projected_absolute_humidity",
        native_unit_of_measurement=ABSOLUTE_HUMIDITY_UNIT,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    VentilationSensorEntityDescription(
        key="indoor_projected_humidity",
        translation_key="indoor_projected_humidity",
        value_key="indoor_projected_rh",
        native_unit_of_measurement=UnitOfRatio.PERCENTAGE,
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    VentilationSensorEntityDescription(
        key="indoor_projected_humidity_difference",
        translation_key="indoor_projected_humidity_difference",
        value_key="indoor_projected_rh_difference",
        native_unit_of_measurement=UnitOfRatio.PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    VentilationSensorEntityDescription(
        key="indoor_outdoor_temperature_difference",
        translation_key="indoor_outdoor_temperature_difference",
        value_key="indoor_outdoor_temp_difference",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        # A difference of 5 degrees C is 9 degrees F, not 41 degrees F; the
        # delta class makes core scale it instead of offsetting it.
        device_class=SensorDeviceClass.TEMPERATURE_DELTA,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    VentilationSensorEntityDescription(
        key="projected_indoor_carbon_dioxide_difference",
        translation_key="projected_indoor_carbon_dioxide_difference",
        value_key="projected_indoor_co2_difference",
        native_unit_of_measurement=UnitOfRatio.PARTS_PER_MILLION,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    VentilationSensorEntityDescription(
        key="outdoor_temperature",
        translation_key="outdoor_temperature",
        value_key="outdoor_temp",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    VentilationSensorEntityDescription(
        key="outdoor_humidity",
        translation_key="outdoor_humidity",
        value_key="outdoor_rh",
        native_unit_of_measurement=UnitOfRatio.PERCENTAGE,
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    VentilationSensorEntityDescription(
        key="outdoor_carbon_dioxide",
        translation_key="outdoor_carbon_dioxide",
        value_key="outdoor_co2",
        native_unit_of_measurement=UnitOfRatio.PARTS_PER_MILLION,
        device_class=SensorDeviceClass.CO2,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    VentilationSensorEntityDescription(
        key="outdoor_absolute_humidity",
        translation_key="outdoor_absolute_humidity",
        value_key="outdoor_absolute_humidity",
        native_unit_of_measurement=ABSOLUTE_HUMIDITY_UNIT,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    VentilationSensorEntityDescription(
        key="indoor_dew_point",
        translation_key="indoor_dew_point",
        value_key="indoor_dew_point",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    VentilationSensorEntityDescription(
        key="outdoor_dew_point",
        translation_key="outdoor_dew_point",
        value_key="outdoor_dew_point",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    VentilationSensorEntityDescription(
        key="doors_windows_open_percentage",
        translation_key="doors_windows_open_percentage",
        value_key="open_percentage",
        native_unit_of_measurement=UnitOfRatio.PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    VentilationSensorEntityDescription(
        key="temperature_advice",
        translation_key="temperature_advice",
        value_key="temperature_advice",
        device_class=SensorDeviceClass.ENUM,
        options=[advice.value for advice in Advice],
    ),
    VentilationSensorEntityDescription(
        key="humidity_advice",
        translation_key="humidity_advice",
        value_key="humidity_advice",
        device_class=SensorDeviceClass.ENUM,
        options=[advice.value for advice in Advice],
    ),
    VentilationSensorEntityDescription(
        key="carbon_dioxide_advice",
        translation_key="carbon_dioxide_advice",
        value_key="carbon_dioxide_advice",
        device_class=SensorDeviceClass.ENUM,
        options=[advice.value for advice in Advice],
    ),
    VentilationSensorEntityDescription(
        key="advice",
        translation_key="advice",
        value_key="advice",
        device_class=SensorDeviceClass.ENUM,
        options=[advice.value for advice in Advice],
    ),
)

GLOBAL_OUTDOOR_SENSOR_DESCRIPTIONS = (
    VentilationSensorEntityDescription(
        key="global_outdoor_temperature",
        translation_key="global_outdoor_temperature",
        value_key="outdoor_temp",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    VentilationSensorEntityDescription(
        key="global_outdoor_humidity",
        translation_key="global_outdoor_humidity",
        value_key="outdoor_rh",
        native_unit_of_measurement=UnitOfRatio.PERCENTAGE,
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    VentilationSensorEntityDescription(
        key="global_outdoor_carbon_dioxide",
        translation_key="global_outdoor_carbon_dioxide",
        value_key="outdoor_co2",
        native_unit_of_measurement=UnitOfRatio.PARTS_PER_MILLION,
        device_class=SensorDeviceClass.CO2,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    VentilationSensorEntityDescription(
        key="global_absolute_outdoor_humidity",
        translation_key="global_absolute_outdoor_humidity",
        value_key="outdoor_absolute_humidity",
        native_unit_of_measurement=ABSOLUTE_HUMIDITY_UNIT,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    VentilationSensorEntityDescription(
        key="global_outdoor_dew_point",
        translation_key="global_outdoor_dew_point",
        value_key="outdoor_dew_point",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
)

# Suggested entity IDs for the global sensors on first registration only; see
# the comment on the constants in const.py.
GLOBAL_OUTDOOR_SUGGESTED_ENTITY_IDS = {
    "global_outdoor_temperature": GLOBAL_OUTDOOR_TEMP_ENTITY_ID,
    "global_outdoor_humidity": GLOBAL_OUTDOOR_HUMIDITY_ENTITY_ID,
    "global_outdoor_carbon_dioxide": GLOBAL_OUTDOOR_CO2_ENTITY_ID,
    "global_absolute_outdoor_humidity": GLOBAL_OUTDOOR_ABSOLUTE_HUMIDITY_ENTITY_ID,
    "global_outdoor_dew_point": GLOBAL_OUTDOOR_DEW_POINT_ENTITY_ID,
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Ventilation Assistant sensors."""

    for coordinator in coordinators_for_entry(hass, entry):
        descriptions = (
            GLOBAL_OUTDOOR_SENSOR_DESCRIPTIONS
            if isinstance(coordinator, GlobalOutdoorCoordinator)
            else SENSOR_DESCRIPTIONS
        )
        async_add_entities(
            (
                VentilationSensor(coordinator, description)
                for description in descriptions
            ),
            config_subentry_id=config_subentry_id_for(entry, coordinator),
        )


class VentilationSensor(VentilationEntity, SensorEntity):
    """A computed Ventilation Assistant sensor."""

    entity_description: VentilationSensorEntityDescription

    def __init__(
        self,
        coordinator: VentilationCoordinator,
        description: VentilationSensorEntityDescription,
    ) -> None:
        """Initialize the sensor."""

        is_global = isinstance(coordinator, GlobalOutdoorCoordinator)
        super().__init__(
            coordinator,
            description.key,
            device_translation_key=(
                GLOBAL_OUTDOOR_DEVICE_TRANSLATION_KEY if is_global else None
            ),
        )
        self.entity_description = description
        self._attr_translation_key = description.translation_key
        if is_global and (
            suggested := GLOBAL_OUTDOOR_SUGGESTED_ENTITY_IDS.get(description.key)
        ):
            self.entity_id = suggested

    @property
    def suggested_unit_of_measurement(self) -> str | None:
        """Show temperature differences in the unit system's temperature unit.

        Core converts absolute temperatures to the unit system automatically,
        but has no unit-system rule for temperature deltas, so without this a
        Fahrenheit installation would show the difference in Celsius.
        """

        if self.entity_description.device_class is SensorDeviceClass.TEMPERATURE_DELTA:
            return self.hass.config.units.temperature_unit
        return super().suggested_unit_of_measurement

    @property
    def available(self) -> bool:
        """Return whether the current calculated value is available."""

        return self._native_value() is not None

    @property
    def native_value(self) -> Any:
        """Return the current calculated value."""

        return self._native_value()

    def _native_value(self) -> Any:
        """Return the current calculated value."""

        return getattr(self.coordinator.snapshot(), self.entity_description.value_key)
