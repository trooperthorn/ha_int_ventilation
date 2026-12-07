"""Constants for Ventilation Assistant."""

from __future__ import annotations

from enum import StrEnum

DOMAIN = "ventilation_assistant"

PLATFORMS = ["sensor", "binary_sensor", "number", "select"]

DATA_GLOBAL_OPTIONS = "global_options"

CONF_KIND = "kind"
CONF_GLOBAL = "global"
CONF_DEVICE = "device"

GLOBAL_OUTDOOR_DEVICE_ID = "ventilation_assistant_global"
GLOBAL_OUTDOOR_DEVICE_TRANSLATION_KEY = "outdoor"

# Entity IDs suggested for the global outdoor sensors the first time they are
# registered. Home Assistant keeps whatever entity ID the registry holds after
# that, so a user rename wins and these constants go stale. Nothing may look a
# sensor up by these values: per-area devices read the global coordinator
# object directly, and anything that needs the current entity ID must resolve
# it from the unique ID through the entity registry.
GLOBAL_OUTDOOR_TEMP_ENTITY_ID = (
    "sensor.ventilation_assistant_global_outdoor_temperature"
)
GLOBAL_OUTDOOR_HUMIDITY_ENTITY_ID = (
    "sensor.ventilation_assistant_global_outdoor_humidity"
)
GLOBAL_OUTDOOR_ABSOLUTE_HUMIDITY_ENTITY_ID = (
    "sensor.ventilation_assistant_global_absolute_outdoor_humidity"
)
GLOBAL_OUTDOOR_CO2_ENTITY_ID = (
    "sensor.ventilation_assistant_global_outdoor_carbon_dioxide"
)
GLOBAL_OUTDOOR_DEW_POINT_ENTITY_ID = (
    "sensor.ventilation_assistant_global_outdoor_dew_point"
)

CONF_INDOOR_TEMP_ENTITIES = "indoor_temp_entities"
CONF_INDOOR_HUMIDITY_ENTITIES = "indoor_humidity_entities"
CONF_INDOOR_CO2_ENTITIES = "indoor_co2_entities"
CONF_OUTDOOR_TEMP_ENTITIES = "outdoor_temp_entities"
CONF_OUTDOOR_HUMIDITY_ENTITIES = "outdoor_humidity_entities"
CONF_OUTDOOR_CO2_ENTITIES = "outdoor_co2_entities"
CONF_DOOR_WINDOW_ENTITIES = "door_window_entities"

# Every option that stores a list of source entity IDs. Renames are followed
# for exactly these keys, and the missing-source repair checks exactly these.
SOURCE_ENTITY_KEYS = (
    CONF_INDOOR_TEMP_ENTITIES,
    CONF_INDOOR_HUMIDITY_ENTITIES,
    CONF_INDOOR_CO2_ENTITIES,
    CONF_OUTDOOR_TEMP_ENTITIES,
    CONF_OUTDOOR_HUMIDITY_ENTITIES,
    CONF_OUTDOOR_CO2_ENTITIES,
    CONF_DOOR_WINDOW_ENTITIES,
)

ISSUE_MISSING_SOURCES = "missing_source_entities"

CONF_COMFORT_TEMP_MIN = "comfort_temp_min"
CONF_COMFORT_TEMP_MAX = "comfort_temp_max"
CONF_COMFORT_RH_MIN = "comfort_rh_min"
CONF_COMFORT_RH_MAX = "comfort_rh_max"
CONF_COMFORT_CO2_MIN = "comfort_co2_min"
CONF_COMFORT_CO2_MAX = "comfort_co2_max"
CONF_PRIORITY = "priority"

DEFAULT_COMFORT_TEMP_MIN = 19.0
DEFAULT_COMFORT_TEMP_MAX = 24.0
DEFAULT_COMFORT_RH_MIN = 40.0
DEFAULT_COMFORT_RH_MAX = 60.0
DEFAULT_COMFORT_CO2_MIN = 400.0
DEFAULT_COMFORT_CO2_MAX = 2000.0
DEFAULT_OUTDOOR_CO2 = 400


class Priority(StrEnum):
    """Ventilation advice priority."""

    TEMPERATURE = "temperature"
    HUMIDITY = "humidity"
    CO2 = "carbon_dioxide"


class Advice(StrEnum):
    """Ventilation advice."""

    KEEP_CLOSED = "keep_closed"
    OPEN = "open"
    KEEP_OPEN = "keep_open"
    CLOSE = "close"
