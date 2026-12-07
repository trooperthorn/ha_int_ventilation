"""Number platform for Ventilation Assistant."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.const import (
    EntityCategory,
    UnitOfRatio,
    UnitOfTemperature,
)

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
from .const import (
    CONF_COMFORT_CO2_MAX,
    CONF_COMFORT_CO2_MIN,
    CONF_COMFORT_RH_MAX,
    CONF_COMFORT_RH_MIN,
    CONF_COMFORT_TEMP_MAX,
    CONF_COMFORT_TEMP_MIN,
    CONF_GLOBAL,
    CONF_KIND,
)
from .entity import VentilationEntity


@dataclass(frozen=True, kw_only=True)
class VentilationNumberEntityDescription(NumberEntityDescription):
    """Description for a Ventilation Assistant number."""

    option_key: str


NUMBER_DESCRIPTIONS = (
    VentilationNumberEntityDescription(
        key="comfort_temp_min",
        translation_key="comfort_temp_min",
        option_key=CONF_COMFORT_TEMP_MIN,
        native_min_value=-30,
        native_max_value=50,
        native_step=0.5,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        # Stored in Celsius; the device class lets core show and accept the
        # value in the unit system's temperature unit.
        device_class=NumberDeviceClass.TEMPERATURE,
        mode=NumberMode.BOX,
    ),
    VentilationNumberEntityDescription(
        key="comfort_temp_max",
        translation_key="comfort_temp_max",
        option_key=CONF_COMFORT_TEMP_MAX,
        native_min_value=-30,
        native_max_value=50,
        native_step=0.5,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        # Stored in Celsius; the device class lets core show and accept the
        # value in the unit system's temperature unit.
        device_class=NumberDeviceClass.TEMPERATURE,
        mode=NumberMode.BOX,
    ),
    VentilationNumberEntityDescription(
        key="comfort_rh_min",
        translation_key="comfort_rh_min",
        option_key=CONF_COMFORT_RH_MIN,
        native_min_value=0,
        native_max_value=100,
        native_step=1,
        native_unit_of_measurement=UnitOfRatio.PERCENTAGE,
        mode=NumberMode.BOX,
    ),
    VentilationNumberEntityDescription(
        key="comfort_rh_max",
        translation_key="comfort_rh_max",
        option_key=CONF_COMFORT_RH_MAX,
        native_min_value=0,
        native_max_value=100,
        native_step=1,
        native_unit_of_measurement=UnitOfRatio.PERCENTAGE,
        mode=NumberMode.BOX,
    ),
    VentilationNumberEntityDescription(
        key="comfort_co2_min",
        translation_key="comfort_co2_min",
        option_key=CONF_COMFORT_CO2_MIN,
        native_min_value=1,
        native_max_value=10000,
        native_step=1,
        native_unit_of_measurement=UnitOfRatio.PARTS_PER_MILLION,
        mode=NumberMode.BOX,
    ),
    VentilationNumberEntityDescription(
        key="comfort_co2_max",
        translation_key="comfort_co2_max",
        option_key=CONF_COMFORT_CO2_MAX,
        native_min_value=1,
        native_max_value=10000,
        native_step=1,
        native_unit_of_measurement=UnitOfRatio.PARTS_PER_MILLION,
        mode=NumberMode.BOX,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Ventilation Assistant numbers."""

    for coordinator in device_coordinators_for_entry(hass, entry):
        async_add_entities(
            (
                VentilationNumber(entry, coordinator, description)
                for description in NUMBER_DESCRIPTIONS
            ),
            config_subentry_id=config_subentry_id_for(entry, coordinator),
        )


class VentilationNumber(VentilationEntity, NumberEntity):
    """A configurable Ventilation Assistant number."""

    entity_description: VentilationNumberEntityDescription
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self,
        entry: ConfigEntry,
        coordinator: VentilationCoordinator,
        description: VentilationNumberEntityDescription,
    ) -> None:
        """Initialize the number."""

        super().__init__(coordinator, description.key)
        self._entry = entry
        self.entity_description = description
        self._attr_translation_key = description.translation_key

    @property
    def native_value(self) -> float:
        """Return the current configured value."""

        settings = self.coordinator.comfort_settings
        values: dict[str, float] = {
            CONF_COMFORT_TEMP_MIN: settings.temp_min,
            CONF_COMFORT_TEMP_MAX: settings.temp_max,
            CONF_COMFORT_RH_MIN: settings.rh_min,
            CONF_COMFORT_RH_MAX: settings.rh_max,
            CONF_COMFORT_CO2_MIN: settings.co2_min,
            CONF_COMFORT_CO2_MAX: settings.co2_max,
        }
        return values[self.entity_description.option_key]

    async def async_set_native_value(self, value: float) -> None:
        """Update the configured value."""

        settings = self.coordinator.comfort_settings
        if (
            self.entity_description.option_key == CONF_COMFORT_CO2_MIN
            and value >= settings.co2_max
        ) or (
            self.entity_description.option_key == CONF_COMFORT_CO2_MAX
            and value <= settings.co2_min
        ):
            raise ValueError("CO2 comfort minimum must be less than maximum")

        options: dict[str, Any] = dict(self._entry.options)
        if self._entry.data.get(CONF_KIND) == CONF_GLOBAL:
            options = dict(self.coordinator.config.options)
        options[self.entity_description.option_key] = value
        async_update_device_options(self.hass, self._entry, self.coordinator, options)
