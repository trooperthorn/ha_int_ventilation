"""Config flow for Ventilation Assistant."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import probatio as vol
from homeassistant import config_entries
from homeassistant.const import CONF_NAME, UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector
from homeassistant.util.unit_conversion import TemperatureConverter

if TYPE_CHECKING:
    from collections.abc import Mapping

from .const import (
    CONF_COMFORT_CO2_MAX,
    CONF_COMFORT_CO2_MIN,
    CONF_COMFORT_RH_MAX,
    CONF_COMFORT_RH_MIN,
    CONF_COMFORT_TEMP_MAX,
    CONF_COMFORT_TEMP_MIN,
    CONF_DEVICE,
    CONF_DOOR_WINDOW_ENTITIES,
    CONF_GLOBAL,
    CONF_INDOOR_CO2_ENTITIES,
    CONF_INDOOR_HUMIDITY_ENTITIES,
    CONF_INDOOR_TEMP_ENTITIES,
    CONF_KIND,
    CONF_OUTDOOR_CO2_ENTITIES,
    CONF_OUTDOOR_HUMIDITY_ENTITIES,
    CONF_OUTDOOR_TEMP_ENTITIES,
    CONF_PRIORITY,
    DEFAULT_COMFORT_CO2_MAX,
    DEFAULT_COMFORT_CO2_MIN,
    DEFAULT_COMFORT_RH_MAX,
    DEFAULT_COMFORT_RH_MIN,
    DEFAULT_COMFORT_TEMP_MAX,
    DEFAULT_COMFORT_TEMP_MIN,
    DOMAIN,
    Priority,
)


class VentilationAssistantConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Ventilation Assistant."""

    VERSION = 1
    MINOR_VERSION = 2

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Set up global defaults."""

        if self._async_current_entries():
            return self.async_abort(reason="already_configured")

        return await self.async_step_global(user_input)

    async def async_step_global(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Create the singleton global defaults entry."""

        await self.async_set_unique_id(CONF_GLOBAL)
        self._abort_if_unique_id_configured()

        if user_input is not None:
            if not _co2_bounds_valid(user_input):
                return self.async_show_form(
                    step_id="global",
                    data_schema=_global_schema(
                        _stored_temperatures(user_input, _temperature_unit(self.hass)),
                        _temperature_unit(self.hass),
                    ),
                    errors={"base": "invalid_co2_range"},
                )
            return self.async_create_entry(
                title="Ventilation Assistant",
                data={CONF_KIND: CONF_GLOBAL},
                options=_global_options(user_input, _temperature_unit(self.hass)),
            )

        return self.async_show_form(
            step_id="global",
            data_schema=_global_schema(None, _temperature_unit(self.hass)),
        )

    @staticmethod
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> config_entries.OptionsFlow:
        """Return the options flow."""

        return VentilationAssistantOptionsFlow()

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: config_entries.ConfigEntry
    ) -> dict[str, type[config_entries.ConfigSubentryFlow]]:
        """Return subentry flows supported by this config entry."""

        if config_entry.data[CONF_KIND] != CONF_GLOBAL:
            return {}
        return {CONF_DEVICE: VentilationDeviceSubentryFlow}


class VentilationAssistantOptionsFlow(config_entries.OptionsFlow):
    """Handle options for Ventilation Assistant entries."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Edit global defaults or one virtual device."""

        entry = self.config_entry
        kind = entry.data[CONF_KIND]
        unit = _temperature_unit(self.hass)
        if user_input is not None:
            fallback = entry.options if kind == CONF_GLOBAL else _default_co2_bounds()
            if not _co2_bounds_valid(user_input, fallback):
                stored = _stored_temperatures(user_input, unit)
                schema = (
                    _global_schema(stored, unit)
                    if kind == CONF_GLOBAL
                    else _device_schema(stored, unit)
                )
                return self.async_show_form(
                    step_id="init",
                    data_schema=schema,
                    errors={"base": "invalid_co2_range"},
                )
            options = (
                _global_options(user_input, unit)
                if kind == CONF_GLOBAL
                else _device_options(user_input, unit)
            )
            return self.async_create_entry(title="", data=options)

        if kind == CONF_GLOBAL:
            return self.async_show_form(
                step_id="init",
                data_schema=_global_schema(entry.options, unit),
            )

        return self.async_show_form(
            step_id="init",
            data_schema=_device_schema(
                {
                    **entry.options,
                    CONF_NAME: entry.data[CONF_NAME],
                },
                unit,
            ),
        )


class VentilationDeviceSubentryFlow(config_entries.ConfigSubentryFlow):
    """Handle virtual ventilation device subentries."""

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.SubentryFlowResult:
        """Create one virtual ventilation device."""

        unit = _temperature_unit(self.hass)
        if user_input is not None:
            name = user_input[CONF_NAME]
            if self._name_exists(name):
                return self.async_abort(reason="already_configured")

            if not _co2_bounds_valid(user_input, self._get_entry().options):
                return self.async_show_form(
                    step_id="user",
                    data_schema=_device_schema(
                        _stored_temperatures(user_input, unit), unit
                    ),
                    errors={"base": "invalid_co2_range"},
                )

            return self.async_create_entry(
                title=name,
                data=_device_options(user_input, unit),
            )

        return self.async_show_form(
            step_id="user",
            data_schema=_device_schema(None, unit),
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.SubentryFlowResult:
        """Reconfigure one virtual ventilation device."""

        subentry = self._get_reconfigure_subentry()
        unit = _temperature_unit(self.hass)
        if user_input is not None:
            if not _co2_bounds_valid(user_input, self._get_entry().options):
                return self.async_show_form(
                    step_id="reconfigure",
                    data_schema=_device_schema(
                        _stored_temperatures(user_input, unit), unit
                    ),
                    errors={"base": "invalid_co2_range"},
                )
            return self.async_update_and_abort(
                self._get_entry(),
                subentry,
                data=_device_options(user_input, unit),
                title=subentry.title,
            )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_device_schema(
                {
                    **subentry.data,
                    CONF_NAME: subentry.title,
                },
                unit,
            ),
        )

    def _name_exists(self, name: str) -> bool:
        """Return whether another device subentry already uses this name."""

        return any(
            subentry.title.casefold() == name.casefold()
            for subentry in self._get_entry().get_subentries_of_type(CONF_DEVICE)
        )


def _global_schema(
    defaults: Mapping[str, Any] | None = None,
    unit: str = UnitOfTemperature.CELSIUS,
) -> vol.Schema:
    """Return the global form; defaults are stored values, in Celsius."""

    defaults = defaults or {}
    return vol.Schema(
        {
            vol.Optional(
                CONF_OUTDOOR_TEMP_ENTITIES,
                default=defaults.get(CONF_OUTDOOR_TEMP_ENTITIES, []),
            ): _entity_selector("sensor", "temperature"),
            vol.Optional(
                CONF_OUTDOOR_HUMIDITY_ENTITIES,
                default=defaults.get(CONF_OUTDOOR_HUMIDITY_ENTITIES, []),
            ): _entity_selector("sensor", "humidity"),
            vol.Optional(
                CONF_OUTDOOR_CO2_ENTITIES,
                default=defaults.get(CONF_OUTDOOR_CO2_ENTITIES, []),
            ): _entity_selector("sensor", "carbon_dioxide"),
            vol.Required(
                CONF_COMFORT_TEMP_MIN,
                default=_celsius_to_display(
                    defaults.get(CONF_COMFORT_TEMP_MIN, DEFAULT_COMFORT_TEMP_MIN), unit
                ),
            ): _temperature_number_selector(unit),
            vol.Required(
                CONF_COMFORT_TEMP_MAX,
                default=_celsius_to_display(
                    defaults.get(CONF_COMFORT_TEMP_MAX, DEFAULT_COMFORT_TEMP_MAX), unit
                ),
            ): _temperature_number_selector(unit),
            vol.Required(
                CONF_COMFORT_RH_MIN,
                default=defaults.get(CONF_COMFORT_RH_MIN, DEFAULT_COMFORT_RH_MIN),
            ): _humidity_number_selector(),
            vol.Required(
                CONF_COMFORT_RH_MAX,
                default=defaults.get(CONF_COMFORT_RH_MAX, DEFAULT_COMFORT_RH_MAX),
            ): _humidity_number_selector(),
            vol.Required(
                CONF_COMFORT_CO2_MIN,
                default=defaults.get(CONF_COMFORT_CO2_MIN, DEFAULT_COMFORT_CO2_MIN),
            ): _co2_number_selector(),
            vol.Required(
                CONF_COMFORT_CO2_MAX,
                default=defaults.get(CONF_COMFORT_CO2_MAX, DEFAULT_COMFORT_CO2_MAX),
            ): _co2_number_selector(),
            vol.Required(
                CONF_PRIORITY,
                default=defaults.get(CONF_PRIORITY, Priority.TEMPERATURE.value),
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[priority.value for priority in Priority],
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
        }
    )


def _device_schema(
    defaults: Mapping[str, Any] | None = None,
    unit: str = UnitOfTemperature.CELSIUS,
) -> vol.Schema:
    """Return the area form; defaults are stored values, in Celsius."""

    defaults = _displayed_temperatures(defaults or {}, unit)
    schema: dict[Any, Any] = {}
    if CONF_NAME not in defaults:
        schema[vol.Required(CONF_NAME)] = str

    schema.update(
        {
            vol.Optional(
                CONF_INDOOR_TEMP_ENTITIES,
                default=defaults.get(CONF_INDOOR_TEMP_ENTITIES, []),
            ): _entity_selector("sensor", "temperature"),
            vol.Optional(
                CONF_INDOOR_HUMIDITY_ENTITIES,
                default=defaults.get(CONF_INDOOR_HUMIDITY_ENTITIES, []),
            ): _entity_selector("sensor", "humidity"),
            vol.Optional(
                CONF_INDOOR_CO2_ENTITIES,
                default=defaults.get(CONF_INDOOR_CO2_ENTITIES, []),
            ): _entity_selector("sensor", "carbon_dioxide"),
            vol.Optional(
                CONF_OUTDOOR_TEMP_ENTITIES,
                default=defaults.get(CONF_OUTDOOR_TEMP_ENTITIES, []),
            ): _entity_selector("sensor", "temperature"),
            vol.Optional(
                CONF_OUTDOOR_HUMIDITY_ENTITIES,
                default=defaults.get(CONF_OUTDOOR_HUMIDITY_ENTITIES, []),
            ): _entity_selector("sensor", "humidity"),
            vol.Optional(
                CONF_OUTDOOR_CO2_ENTITIES,
                default=defaults.get(CONF_OUTDOOR_CO2_ENTITIES, []),
            ): _entity_selector("sensor", "carbon_dioxide"),
            vol.Optional(
                CONF_DOOR_WINDOW_ENTITIES,
                default=defaults.get(CONF_DOOR_WINDOW_ENTITIES, []),
            ): _entity_selector("binary_sensor", ["door", "opening", "window"]),
            _optional_number(CONF_COMFORT_TEMP_MIN, defaults): (
                _temperature_number_selector(unit)
            ),
            _optional_number(CONF_COMFORT_TEMP_MAX, defaults): (
                _temperature_number_selector(unit)
            ),
            _optional_number(CONF_COMFORT_RH_MIN, defaults): (
                _humidity_number_selector()
            ),
            _optional_number(CONF_COMFORT_RH_MAX, defaults): (
                _humidity_number_selector()
            ),
            _optional_number(CONF_COMFORT_CO2_MIN, defaults): _co2_number_selector(),
            _optional_number(CONF_COMFORT_CO2_MAX, defaults): _co2_number_selector(),
            vol.Optional(
                CONF_PRIORITY, default=defaults.get(CONF_PRIORITY, "")
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[
                        selector.SelectOptionDict(value="", label="Use global default"),
                        *[
                            selector.SelectOptionDict(
                                value=priority.value, label=priority.value
                            )
                            for priority in Priority
                        ],
                    ],
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
        }
    )
    return vol.Schema(schema)


def _optional_number(key: str, defaults: Mapping[str, Any]) -> vol.Optional:
    """Return an optional number marker, prefilled only when configured."""

    if key in defaults:
        return vol.Optional(key, default=defaults[key])
    return vol.Optional(key)


def _entity_selector(
    domain: str, device_class: str | list[str]
) -> selector.EntitySelector:
    return selector.EntitySelector(
        selector.EntitySelectorConfig(
            domain=domain,
            device_class=device_class,
            multiple=True,
        )
    )


def _temperature_unit(hass: HomeAssistant) -> str:
    """Return the temperature unit the user sees: the unit system's."""

    return hass.config.units.temperature_unit


def _celsius_to_display(value: Any, unit: str) -> float:
    """Convert a stored Celsius value to the unit the form shows."""

    return round(
        TemperatureConverter.convert(float(value), UnitOfTemperature.CELSIUS, unit), 1
    )


def _display_to_celsius(value: Any, unit: str) -> float:
    """Convert a value typed in the form's unit to Celsius for storage.

    Two decimals keep a Fahrenheit round trip stable: 68 F stores as 20.0 C
    and shows as 68.0 F again.
    """

    return round(
        TemperatureConverter.convert(float(value), unit, UnitOfTemperature.CELSIUS), 2
    )


def _displayed_temperatures(values: Mapping[str, Any], unit: str) -> dict[str, Any]:
    """Return stored values with the comfort temperatures in the form's unit."""

    shown = dict(values)
    for key in (CONF_COMFORT_TEMP_MIN, CONF_COMFORT_TEMP_MAX):
        if shown.get(key) is not None:
            shown[key] = _celsius_to_display(shown[key], unit)
    return shown


def _stored_temperatures(values: Mapping[str, Any], unit: str) -> dict[str, Any]:
    """Return form input with the comfort temperatures converted to Celsius.

    Used to redisplay a rejected form: the schema builders take stored
    values, so typed input goes back through Celsius before being shown.
    """

    stored = dict(values)
    for key in (CONF_COMFORT_TEMP_MIN, CONF_COMFORT_TEMP_MAX):
        if stored.get(key) not in (None, ""):
            stored[key] = _display_to_celsius(stored[key], unit)
    return stored


def _temperature_number_selector(unit: str) -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=_celsius_to_display(-30, unit),
            max=_celsius_to_display(50, unit),
            step=0.5 if unit == UnitOfTemperature.CELSIUS else 0.1,
            mode=selector.NumberSelectorMode.BOX,
            unit_of_measurement=unit,
        )
    )


def _humidity_number_selector() -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=0,
            max=100,
            step=1,
            mode=selector.NumberSelectorMode.BOX,
            unit_of_measurement="%",
        )
    )


def _co2_number_selector() -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=1,
            max=10000,
            step=1,
            mode=selector.NumberSelectorMode.BOX,
            unit_of_measurement="ppm",
        )
    )


def _global_options(
    user_input: Mapping[str, Any], unit: str = UnitOfTemperature.CELSIUS
) -> dict[str, Any]:
    return {
        CONF_OUTDOOR_TEMP_ENTITIES: _entity_ids(
            user_input.get(CONF_OUTDOOR_TEMP_ENTITIES)
        ),
        CONF_OUTDOOR_HUMIDITY_ENTITIES: _entity_ids(
            user_input.get(CONF_OUTDOOR_HUMIDITY_ENTITIES)
        ),
        CONF_OUTDOOR_CO2_ENTITIES: _entity_ids(
            user_input.get(CONF_OUTDOOR_CO2_ENTITIES)
        ),
        CONF_COMFORT_TEMP_MIN: _display_to_celsius(
            user_input[CONF_COMFORT_TEMP_MIN], unit
        ),
        CONF_COMFORT_TEMP_MAX: _display_to_celsius(
            user_input[CONF_COMFORT_TEMP_MAX], unit
        ),
        CONF_COMFORT_RH_MIN: user_input[CONF_COMFORT_RH_MIN],
        CONF_COMFORT_RH_MAX: user_input[CONF_COMFORT_RH_MAX],
        CONF_COMFORT_CO2_MIN: user_input[CONF_COMFORT_CO2_MIN],
        CONF_COMFORT_CO2_MAX: user_input[CONF_COMFORT_CO2_MAX],
        CONF_PRIORITY: user_input[CONF_PRIORITY],
    }


def _device_options(
    user_input: Mapping[str, Any], unit: str = UnitOfTemperature.CELSIUS
) -> dict[str, Any]:
    options: dict[str, Any] = {
        CONF_INDOOR_TEMP_ENTITIES: _entity_ids(
            user_input.get(CONF_INDOOR_TEMP_ENTITIES)
        ),
        CONF_INDOOR_HUMIDITY_ENTITIES: _entity_ids(
            user_input.get(CONF_INDOOR_HUMIDITY_ENTITIES)
        ),
        CONF_INDOOR_CO2_ENTITIES: _entity_ids(user_input.get(CONF_INDOOR_CO2_ENTITIES)),
        CONF_OUTDOOR_TEMP_ENTITIES: _entity_ids(
            user_input.get(CONF_OUTDOOR_TEMP_ENTITIES)
        ),
        CONF_OUTDOOR_HUMIDITY_ENTITIES: _entity_ids(
            user_input.get(CONF_OUTDOOR_HUMIDITY_ENTITIES)
        ),
        CONF_OUTDOOR_CO2_ENTITIES: _entity_ids(
            user_input.get(CONF_OUTDOOR_CO2_ENTITIES)
        ),
        CONF_DOOR_WINDOW_ENTITIES: _entity_ids(
            user_input.get(CONF_DOOR_WINDOW_ENTITIES)
        ),
    }

    for key in (
        CONF_COMFORT_TEMP_MIN,
        CONF_COMFORT_TEMP_MAX,
        CONF_COMFORT_RH_MIN,
        CONF_COMFORT_RH_MAX,
        CONF_COMFORT_CO2_MIN,
        CONF_COMFORT_CO2_MAX,
        CONF_PRIORITY,
    ):
        value = user_input.get(key)
        if value in (None, ""):
            continue
        if key in (CONF_COMFORT_TEMP_MIN, CONF_COMFORT_TEMP_MAX):
            value = _display_to_celsius(value, unit)
        options[key] = value

    return options


def _entity_ids(value: Any) -> list[str]:
    """Return selector entity ids as a list."""

    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value else []
    return list(value)


def _default_co2_bounds() -> dict[str, float]:
    return {
        CONF_COMFORT_CO2_MIN: DEFAULT_COMFORT_CO2_MIN,
        CONF_COMFORT_CO2_MAX: DEFAULT_COMFORT_CO2_MAX,
    }


def _co2_bounds_valid(
    values: Mapping[str, Any], fallback: Mapping[str, Any] | None = None
) -> bool:
    """Return whether the effective CO2 comfort minimum is below the maximum."""

    fallback = fallback or _default_co2_bounds()
    minimum = values.get(
        CONF_COMFORT_CO2_MIN,
        fallback.get(CONF_COMFORT_CO2_MIN, DEFAULT_COMFORT_CO2_MIN),
    )
    maximum = values.get(
        CONF_COMFORT_CO2_MAX,
        fallback.get(CONF_COMFORT_CO2_MAX, DEFAULT_COMFORT_CO2_MAX),
    )
    return float(minimum) < float(maximum)
