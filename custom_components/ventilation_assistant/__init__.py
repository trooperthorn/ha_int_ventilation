"""Ventilation Assistant integration."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    CONF_NAME,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    UnitOfRatio,
    UnitOfTemperature,
)
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.start import async_at_started
from homeassistant.util.unit_conversion import TemperatureConverter

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from homeassistant import config_entries
    from homeassistant.helpers.typing import ConfigType, StateType

from .calculations import (
    ComfortSettings,
    absolute_humidity,
    average,
    dew_point,
    difference,
    open_ratio,
    relative_humidity,
    ventilation_advices,
)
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
    DATA_GLOBAL_OPTIONS,
    DEFAULT_COMFORT_CO2_MAX,
    DEFAULT_COMFORT_CO2_MIN,
    DEFAULT_COMFORT_RH_MAX,
    DEFAULT_COMFORT_RH_MIN,
    DEFAULT_COMFORT_TEMP_MAX,
    DEFAULT_COMFORT_TEMP_MIN,
    DEFAULT_OUTDOOR_CO2,
    DOMAIN,
    GLOBAL_OUTDOOR_DEVICE_ID,
    ISSUE_MISSING_SOURCES,
    PLATFORMS,
    SOURCE_ENTITY_KEYS,
    Priority,
)

VentilationConfigEntry = ConfigEntry

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Follow source entity renames for every Ventilation Assistant entry.

    The listener lives for the whole run instead of per entry, because
    rewriting an entry's options reloads it: a per-entry listener would be
    gone for the length of that reload, and a bulk rename would lose every
    rename that landed inside the gap.
    """

    @callback
    def _is_rename(event_data: er.EventEntityRegistryUpdatedData) -> bool:
        return event_data["action"] == "update" and "old_entity_id" in event_data

    @callback
    def _async_entity_renamed(event: Event[er.EventEntityRegistryUpdatedData]) -> None:
        data = event.data
        if data["action"] != "update" or "old_entity_id" not in data:
            return
        async_migrate_source_entity_id(hass, data["old_entity_id"], data["entity_id"])

    hass.bus.async_listen(
        er.EVENT_ENTITY_REGISTRY_UPDATED,
        _async_entity_renamed,
        event_filter=_is_rename,
    )
    return True


@callback
def async_migrate_source_entity_id(
    hass: HomeAssistant, old_entity_id: str, new_entity_id: str
) -> None:
    """Rewrite one renamed source entity ID in every stored entry and subentry.

    Entries keep source entities as entity IDs, the same form the entity
    selector returns and that the options form shows, so the stored options
    stay readable and stay compatible with upstream. The cost of that choice
    is this function: a rename in the entity registry has to be copied into
    the stored options, or the source silently stops resolving.
    """

    for entry in hass.config_entries.async_entries(DOMAIN):
        if (
            options := _renamed_sources(entry.options, old_entity_id, new_entity_id)
        ) is not None:
            hass.config_entries.async_update_entry(entry, options=options)
        for subentry in list(entry.subentries.values()):
            if (
                data := _renamed_sources(subentry.data, old_entity_id, new_entity_id)
            ) is not None:
                hass.config_entries.async_update_subentry(entry, subentry, data=data)


def _renamed_sources(
    stored: Mapping[str, Any], old_entity_id: str, new_entity_id: str
) -> dict[str, Any] | None:
    """Return stored options with the entity ID replaced, or None if unused."""

    changed = False
    updated = dict(stored)
    for key in SOURCE_ENTITY_KEYS:
        entity_ids = _entity_ids(stored.get(key))
        if old_entity_id not in entity_ids:
            continue
        renamed: list[str] = []
        for entity_id in entity_ids:
            replacement = new_entity_id if entity_id == old_entity_id else entity_id
            if replacement not in renamed:
                renamed.append(replacement)
        updated[key] = renamed
        changed = True
    return updated if changed else None


def configured_source_entity_ids(entry: VentilationConfigEntry) -> set[str]:
    """Return every source entity ID an entry and its subentries reference."""

    sources = {
        entity_id
        for key in SOURCE_ENTITY_KEYS
        for entity_id in _entity_ids(entry.options.get(key))
    }
    for subentry in entry.subentries.values():
        sources.update(
            entity_id
            for key in SOURCE_ENTITY_KEYS
            for entity_id in _entity_ids(subentry.data.get(key))
        )
    return sources


@callback
def async_check_missing_sources(
    hass: HomeAssistant, entry: VentilationConfigEntry
) -> None:
    """Raise or clear the repair issue for configured sources that do not exist.

    A source counts as missing when neither the entity registry nor the state
    machine knows its entity ID. That is what a rename made while this
    integration was not loaded leaves behind: the sensors that read it go
    unavailable, and without this issue nothing says why.
    """

    ent_reg = er.async_get(hass)
    missing = sorted(
        entity_id
        for entity_id in configured_source_entity_ids(entry)
        if ent_reg.async_get(entity_id) is None and hass.states.get(entity_id) is None
    )
    issue_id = f"{ISSUE_MISSING_SOURCES}_{entry.entry_id}"
    if not missing:
        ir.async_delete_issue(hass, DOMAIN, issue_id)
        return
    ir.async_create_issue(
        hass,
        DOMAIN,
        issue_id,
        config_entry_id=entry.entry_id,
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key=ISSUE_MISSING_SOURCES,
        translation_placeholders={
            "entry_title": entry.title,
            "entities": ", ".join(missing),
        },
    )


@callback
def _async_schedule_missing_source_check(
    hass: HomeAssistant, entry: VentilationConfigEntry
) -> None:
    """Check for missing sources once Home Assistant has finished starting.

    Waiting for the started event matters for sources without a unique ID,
    such as YAML template sensors: they exist only in the state machine, and
    only after their own integration has set up.
    """

    @callback
    def _check(hass: HomeAssistant) -> None:
        async_check_missing_sources(hass, entry)

    entry.async_on_unload(async_at_started(hass, _check))


async def async_migrate_entry(
    hass: HomeAssistant, entry: VentilationConfigEntry
) -> bool:
    """Migrate config entry to the current version."""

    if entry.version == 1 and entry.minor_version < 2:
        if entry.data[CONF_KIND] == CONF_GLOBAL:
            new_options = dict(entry.options)
            if CONF_PRIORITY in new_options:
                new_options[CONF_PRIORITY] = new_options[CONF_PRIORITY].lower()
            hass.config_entries.async_update_entry(
                entry, minor_version=2, options=new_options
            )
            for subentry in entry.subentries.values():
                new_data = dict(subentry.data)
                if CONF_PRIORITY in new_data:
                    new_data[CONF_PRIORITY] = new_data[CONF_PRIORITY].lower()
                    hass.config_entries.async_update_subentry(
                        entry, subentry, data=new_data
                    )
        else:
            new_options = dict(entry.options)
            if CONF_PRIORITY in new_options:
                new_options[CONF_PRIORITY] = new_options[CONF_PRIORITY].lower()
            hass.config_entries.async_update_entry(
                entry, minor_version=2, options=new_options
            )

    return True


async def async_setup_entry(hass: HomeAssistant, entry: VentilationConfigEntry) -> bool:
    """Set up Ventilation Assistant from a config entry."""

    hass.data.setdefault(DOMAIN, {})

    if entry.data[CONF_KIND] == CONF_GLOBAL:
        global_options = _global_options_from_entry(entry)
        hass.data[DOMAIN][DATA_GLOBAL_OPTIONS] = global_options
        global_coordinator = GlobalOutdoorCoordinator(
            hass,
            VentilationDeviceConfig(
                id=GLOBAL_OUTDOOR_DEVICE_ID,
                name="Outdoor",
                options=global_options,
            ),
        )
        coordinators = [
            global_coordinator,
            *[
                VentilationCoordinator(
                    hass,
                    VentilationDeviceConfig.from_subentry(subentry),
                    global_coordinator=global_coordinator,
                )
                for subentry in entry.get_subentries_of_type(CONF_DEVICE)
            ],
        ]
        hass.data[DOMAIN][entry.entry_id] = coordinators
        for coordinator in coordinators:
            await coordinator.async_setup()
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        entry.async_on_unload(entry.add_update_listener(_async_update_listener))
        _async_schedule_missing_source_check(hass, entry)
        return True

    coordinator = VentilationCoordinator.from_entry(hass, entry)
    hass.data[DOMAIN][entry.entry_id] = coordinator
    await coordinator.async_setup()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    _async_schedule_missing_source_check(hass, entry)
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: VentilationConfigEntry
) -> bool:
    """Unload a config entry."""

    if entry.data[CONF_KIND] == CONF_GLOBAL:
        unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
        if unload_ok:
            coordinators: list[VentilationCoordinator] = hass.data[DOMAIN].pop(
                entry.entry_id, []
            )
            for coordinator in coordinators:
                coordinator.async_unload()
            hass.data[DOMAIN].pop(DATA_GLOBAL_OPTIONS, None)
        return unload_ok

    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        area_coordinator: VentilationCoordinator = hass.data[DOMAIN].pop(entry.entry_id)
        area_coordinator.async_unload()
    return unload_ok


async def async_remove_entry(
    hass: HomeAssistant, entry: VentilationConfigEntry
) -> None:
    """Drop the missing-source repair issue of a removed entry."""

    ir.async_delete_issue(hass, DOMAIN, f"{ISSUE_MISSING_SOURCES}_{entry.entry_id}")


async def _async_update_listener(
    hass: HomeAssistant, entry: VentilationConfigEntry
) -> None:
    """Reload entries when options change."""

    await hass.config_entries.async_reload(entry.entry_id)
    if entry.data[CONF_KIND] == CONF_GLOBAL:
        for other_entry in hass.config_entries.async_entries(DOMAIN):
            if other_entry.data[CONF_KIND] == CONF_DEVICE:
                await hass.config_entries.async_reload(other_entry.entry_id)


def coordinators_for_entry(
    hass: HomeAssistant, entry: VentilationConfigEntry
) -> list[VentilationCoordinator]:
    """Return all coordinators owned by a config entry."""

    coordinators = hass.data[DOMAIN][entry.entry_id]
    if isinstance(coordinators, list):
        return coordinators
    return [coordinators]


def config_subentry_id_for(
    entry: VentilationConfigEntry, coordinator: VentilationCoordinator
) -> str | None:
    """Return the subentry an area's entities belong to, None for the rest.

    Areas created under the global entry are subentries whose ID is the
    coordinator's device ID; the global outdoor device and legacy area entries
    belong to the entry itself.
    """

    if entry.data[CONF_KIND] == CONF_GLOBAL and not isinstance(
        coordinator, GlobalOutdoorCoordinator
    ):
        return coordinator.device_id
    return None


def device_coordinators_for_entry(
    hass: HomeAssistant, entry: VentilationConfigEntry
) -> list[VentilationCoordinator]:
    """Return ventilation-area coordinators owned by a config entry."""

    return [
        coordinator
        for coordinator in coordinators_for_entry(hass, entry)
        if not isinstance(coordinator, GlobalOutdoorCoordinator)
    ]


@callback
def async_update_device_options(
    hass: HomeAssistant,
    entry: VentilationConfigEntry,
    coordinator: VentilationCoordinator,
    options: dict[str, Any],
) -> None:
    """Persist device options for global-owned and legacy device entries."""

    if entry.data[CONF_KIND] == CONF_GLOBAL:
        for subentry in entry.subentries.values():
            if subentry.subentry_id == coordinator.device_id:
                hass.config_entries.async_update_subentry(entry, subentry, data=options)
                break
    else:
        hass.config_entries.async_update_entry(entry, options=options)

    coordinator.async_update_options(options)


@dataclass(frozen=True)
class VentilationDeviceConfig:
    """Configuration for one virtual ventilation device."""

    id: str
    name: str
    options: dict[str, Any]

    @classmethod
    def from_entry(cls, entry: VentilationConfigEntry) -> VentilationDeviceConfig:
        """Create a device config from a legacy config entry."""

        return cls(
            id=entry.entry_id,
            name=entry.data[CONF_NAME],
            options=dict(entry.options),
        )

    @classmethod
    def from_subentry(
        cls, subentry: config_entries.ConfigSubentry
    ) -> VentilationDeviceConfig:
        """Create a device config from a config subentry."""

        return cls(
            id=subentry.subentry_id,
            name=subentry.title,
            options=dict(subentry.data),
        )


@dataclass
class VentilationSnapshot:
    """Computed state for one virtual device."""

    indoor_temp: float | None
    indoor_rh: float | None
    indoor_co2: int | None
    indoor_absolute_humidity: float | None
    indoor_projected_absolute_humidity: float | None
    indoor_projected_rh: float | None
    indoor_projected_rh_difference: float | None
    indoor_outdoor_temp_difference: float | None
    projected_indoor_co2_difference: int | None
    outdoor_temp: float | None
    outdoor_rh: float | None
    outdoor_co2: int | None
    outdoor_absolute_humidity: float | None
    indoor_dew_point: float | None
    outdoor_dew_point: float | None
    any_open: bool | None
    open_percentage: float | None
    temperature_advice: str | None
    humidity_advice: str | None
    carbon_dioxide_advice: str | None
    advice: str | None


class VentilationCoordinator:
    """Small coordinator for state-derived virtual entities."""

    def __init__(
        self,
        hass: HomeAssistant,
        config: VentilationDeviceConfig,
        *,
        global_coordinator: GlobalOutdoorCoordinator | None = None,
    ) -> None:
        """Initialize the coordinator."""

        self.hass = hass
        self.config = config
        self.device_name = config.name
        self._global_coordinator = global_coordinator
        self._listeners: list[Callable[[], None]] = []
        self._remove_state_listener: Callable[[], None] | None = None
        self._remove_global_listener: Callable[[], None] | None = None

    @classmethod
    def from_entry(
        cls, hass: HomeAssistant, entry: VentilationConfigEntry
    ) -> VentilationCoordinator:
        """Create a coordinator from a legacy config entry."""

        return cls(hass, VentilationDeviceConfig.from_entry(entry))

    @property
    def device_id(self) -> str:
        """Return a stable identifier for the virtual device."""

        return self.config.id

    async def async_setup(self) -> None:
        """Start tracking referenced input entities."""

        self._async_track_inputs()

    @callback
    def _async_track_inputs(self) -> None:
        """Track the current set of referenced input entities."""

        if self._remove_state_listener is not None:
            self._remove_state_listener()
            self._remove_state_listener = None

        entity_ids = sorted(self.input_entity_ids)
        if entity_ids:
            self._remove_state_listener = async_track_state_change_event(
                self.hass, entity_ids, self._async_input_changed
            )
        self._async_track_global_fallback()

    @callback
    def _async_track_global_fallback(self) -> None:
        """Track global outdoor coordinator updates when using fallback values."""

        if self._remove_global_listener is not None:
            self._remove_global_listener()
            self._remove_global_listener = None

        global_coordinator = self._global_outdoor_coordinator()
        if global_coordinator is not None and self._uses_global_outdoor():
            self._remove_global_listener = global_coordinator.async_add_listener(
                self._async_notify_listeners
            )

    def async_unload(self) -> None:
        """Stop tracking input entities."""

        if self._remove_state_listener is not None:
            self._remove_state_listener()
            self._remove_state_listener = None
        if self._remove_global_listener is not None:
            self._remove_global_listener()
            self._remove_global_listener = None

    @property
    def input_entity_ids(self) -> set[str]:
        """Return all referenced input entity ids."""

        options = self.config.options
        return {
            entity_id
            for key in (
                CONF_INDOOR_TEMP_ENTITIES,
                CONF_INDOOR_HUMIDITY_ENTITIES,
                CONF_INDOOR_CO2_ENTITIES,
                CONF_DOOR_WINDOW_ENTITIES,
            )
            for entity_id in _entity_ids(options.get(key))
        } | self._outdoor_input_entity_ids()

    def _outdoor_input_entity_ids(self) -> set[str]:
        """Return outdoor inputs, including global fallback entities."""

        options = self.config.options
        outdoor_temp_entities = _entity_ids(options.get(CONF_OUTDOOR_TEMP_ENTITIES))
        outdoor_rh_entities = _entity_ids(options.get(CONF_OUTDOOR_HUMIDITY_ENTITIES))
        outdoor_co2_entities = _entity_ids(options.get(CONF_OUTDOOR_CO2_ENTITIES))
        return (
            set(outdoor_temp_entities)
            | set(outdoor_rh_entities)
            | set(outdoor_co2_entities)
        )

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Register an entity update listener."""

        self._listeners.append(listener)

        @callback
        def remove_listener() -> None:
            self._listeners.remove(listener)

        return remove_listener

    @callback
    def _async_input_changed(self, event: Any) -> None:
        """Notify entities that one of the inputs changed."""

        self._async_notify_listeners()

    @callback
    def async_update_options(self, options: dict[str, Any]) -> None:
        """Update in-memory options and notify entities."""

        self.config.options.clear()
        self.config.options.update(options)
        self._async_track_inputs()
        self._async_notify_listeners()

    @callback
    def _async_notify_listeners(self) -> None:
        """Notify entities that derived state changed."""

        for listener in self._listeners:
            listener()

    def snapshot(self) -> VentilationSnapshot:
        """Compute the latest virtual device snapshot."""

        indoor_temp = average(
            self._numeric_states(CONF_INDOOR_TEMP_ENTITIES, "temperature")
        )
        indoor_rh = average(
            self._numeric_states(CONF_INDOOR_HUMIDITY_ENTITIES, UnitOfRatio.PERCENTAGE)
        )
        indoor_co2 = _co2_average(self._numeric_states(CONF_INDOOR_CO2_ENTITIES, "ppm"))
        outdoor_temp = self._outdoor_temp()
        outdoor_rh = self._outdoor_rh()
        outdoor_co2 = self._outdoor_co2()

        indoor_ah = absolute_humidity(indoor_temp, indoor_rh)
        outdoor_ah = self._outdoor_absolute_humidity(outdoor_temp, outdoor_rh)
        projected_ah = (
            outdoor_ah if indoor_temp is not None and outdoor_ah is not None else None
        )
        projected_rh = relative_humidity(indoor_temp, projected_ah)
        any_open, open_count, total_count = self._open_counts()

        settings = self.comfort_settings
        advices = ventilation_advices(
            settings=settings,
            any_open=any_open,
            indoor_temp=indoor_temp,
            outdoor_temp=outdoor_temp,
            indoor_rh=indoor_rh,
            projected_rh=projected_rh,
            indoor_co2=indoor_co2,
            outdoor_co2=outdoor_co2,
        )

        return VentilationSnapshot(
            indoor_temp=indoor_temp,
            indoor_rh=indoor_rh,
            indoor_co2=indoor_co2,
            indoor_absolute_humidity=indoor_ah,
            indoor_projected_absolute_humidity=projected_ah,
            indoor_projected_rh=projected_rh,
            indoor_projected_rh_difference=difference(projected_rh, indoor_rh),
            indoor_outdoor_temp_difference=difference(outdoor_temp, indoor_temp),
            projected_indoor_co2_difference=_integer_difference(
                outdoor_co2, indoor_co2
            ),
            outdoor_temp=outdoor_temp,
            outdoor_rh=outdoor_rh,
            outdoor_co2=outdoor_co2,
            outdoor_absolute_humidity=outdoor_ah,
            indoor_dew_point=dew_point(indoor_temp, indoor_rh),
            outdoor_dew_point=self._outdoor_dew_point(outdoor_temp, outdoor_rh),
            any_open=any_open,
            open_percentage=open_ratio(open_count, total_count),
            temperature_advice=(
                advices.temperature.value if advices.temperature is not None else None
            ),
            humidity_advice=(
                advices.humidity.value if advices.humidity is not None else None
            ),
            carbon_dioxide_advice=(
                advices.carbon_dioxide.value
                if advices.carbon_dioxide is not None
                else None
            ),
            advice=advices.overall.value if advices.overall is not None else None,
        )

    @property
    def comfort_settings(self) -> ComfortSettings:
        """Return device settings with global fallbacks applied."""

        options = self.config.options
        global_options = self._global_options()
        return ComfortSettings(
            temp_min=float(
                options.get(
                    CONF_COMFORT_TEMP_MIN,
                    global_options.get(CONF_COMFORT_TEMP_MIN, DEFAULT_COMFORT_TEMP_MIN),
                )
            ),
            temp_max=float(
                options.get(
                    CONF_COMFORT_TEMP_MAX,
                    global_options.get(CONF_COMFORT_TEMP_MAX, DEFAULT_COMFORT_TEMP_MAX),
                )
            ),
            rh_min=float(
                options.get(
                    CONF_COMFORT_RH_MIN,
                    global_options.get(CONF_COMFORT_RH_MIN, DEFAULT_COMFORT_RH_MIN),
                )
            ),
            rh_max=float(
                options.get(
                    CONF_COMFORT_RH_MAX,
                    global_options.get(CONF_COMFORT_RH_MAX, DEFAULT_COMFORT_RH_MAX),
                )
            ),
            priority=Priority(
                options.get(
                    CONF_PRIORITY,
                    global_options.get(CONF_PRIORITY, Priority.TEMPERATURE),
                )
            ),
            co2_min=float(
                options.get(
                    CONF_COMFORT_CO2_MIN,
                    global_options.get(CONF_COMFORT_CO2_MIN, DEFAULT_COMFORT_CO2_MIN),
                )
            ),
            co2_max=float(
                options.get(
                    CONF_COMFORT_CO2_MAX,
                    global_options.get(CONF_COMFORT_CO2_MAX, DEFAULT_COMFORT_CO2_MAX),
                )
            ),
        )

    def _global_options(self) -> dict[str, Any]:
        return dict(
            self.hass.data.get(DOMAIN, {}).get(
                DATA_GLOBAL_OPTIONS, default_global_options()
            )
        )

    def _numeric_states(self, key: str, expected_unit: str) -> list[float]:
        values: list[float] = []
        for entity_id in _entity_ids(self.config.options.get(key)):
            value = self._numeric_state(entity_id, expected_unit)
            if value is None:
                continue
            values.append(value)
        return values

    def _numeric_state(self, entity_id: str, expected_unit: str) -> float | None:
        state = self.hass.states.get(entity_id)
        if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
            return None
        value = _state_float(state.state)
        if value is None:
            return None
        if expected_unit == "temperature":
            return _temperature_to_celsius(
                value, state.attributes.get("unit_of_measurement")
            )
        return value

    def _outdoor_temp(self) -> float | None:
        if _entity_ids(self.config.options.get(CONF_OUTDOOR_TEMP_ENTITIES)):
            return average(
                self._numeric_states(CONF_OUTDOOR_TEMP_ENTITIES, "temperature")
            )
        global_snapshot = self._global_outdoor_snapshot()
        return global_snapshot.outdoor_temp if global_snapshot is not None else None

    def _outdoor_rh(self) -> float | None:
        if _entity_ids(self.config.options.get(CONF_OUTDOOR_HUMIDITY_ENTITIES)):
            return average(
                self._numeric_states(
                    CONF_OUTDOOR_HUMIDITY_ENTITIES, UnitOfRatio.PERCENTAGE
                )
            )
        global_snapshot = self._global_outdoor_snapshot()
        return global_snapshot.outdoor_rh if global_snapshot is not None else None

    def _outdoor_co2(self) -> int | None:
        if _entity_ids(self.config.options.get(CONF_OUTDOOR_CO2_ENTITIES)):
            return _co2_average(self._numeric_states(CONF_OUTDOOR_CO2_ENTITIES, "ppm"))
        global_snapshot = self._global_outdoor_snapshot()
        return global_snapshot.outdoor_co2 if global_snapshot is not None else None

    def _outdoor_absolute_humidity(
        self, outdoor_temp: float | None, outdoor_rh: float | None
    ) -> float | None:
        if not _entity_ids(
            self.config.options.get(CONF_OUTDOOR_TEMP_ENTITIES)
        ) and not _entity_ids(self.config.options.get(CONF_OUTDOOR_HUMIDITY_ENTITIES)):
            global_snapshot = self._global_outdoor_snapshot()
            return (
                global_snapshot.outdoor_absolute_humidity
                if global_snapshot is not None
                else None
            )
        return absolute_humidity(outdoor_temp, outdoor_rh)

    def _outdoor_dew_point(
        self, outdoor_temp: float | None, outdoor_rh: float | None
    ) -> float | None:
        if not _entity_ids(
            self.config.options.get(CONF_OUTDOOR_TEMP_ENTITIES)
        ) and not _entity_ids(self.config.options.get(CONF_OUTDOOR_HUMIDITY_ENTITIES)):
            global_snapshot = self._global_outdoor_snapshot()
            return (
                global_snapshot.outdoor_dew_point
                if global_snapshot is not None
                else None
            )
        return dew_point(outdoor_temp, outdoor_rh)

    def _uses_global_outdoor(self) -> bool:
        return (
            not _entity_ids(self.config.options.get(CONF_OUTDOOR_TEMP_ENTITIES))
            or not _entity_ids(self.config.options.get(CONF_OUTDOOR_HUMIDITY_ENTITIES))
            or not _entity_ids(self.config.options.get(CONF_OUTDOOR_CO2_ENTITIES))
        )

    def _global_outdoor_snapshot(self) -> VentilationSnapshot | None:
        global_coordinator = self._global_outdoor_coordinator()
        return global_coordinator.snapshot() if global_coordinator is not None else None

    def _global_outdoor_coordinator(self) -> GlobalOutdoorCoordinator | None:
        if self._global_coordinator is not None:
            return self._global_coordinator

        domain_data = self.hass.data.get(DOMAIN, {})
        for coordinators in domain_data.values():
            if not isinstance(coordinators, list):
                continue
            for coordinator in coordinators:
                if isinstance(coordinator, GlobalOutdoorCoordinator):
                    return coordinator
        return None

    def _open_counts(self) -> tuple[bool | None, int | None, int | None]:
        entity_ids = _entity_ids(self.config.options.get(CONF_DOOR_WINDOW_ENTITIES))
        if not entity_ids:
            return None, None, None

        open_count = 0
        total_count = 0
        for entity_id in entity_ids:
            state = self.hass.states.get(entity_id)
            if state is None or state.state in (STATE_UNKNOWN, STATE_UNAVAILABLE):
                continue
            total_count += 1
            if state.state == "on":
                open_count += 1

        if total_count == 0:
            return None, None, None
        return open_count > 0, open_count, total_count


class GlobalOutdoorCoordinator(VentilationCoordinator):
    """Coordinator for global outdoor weather sensors."""

    def _uses_global_outdoor(self) -> bool:
        """The global coordinator is the fallback source, never its own consumer."""

        return False

    @property
    def input_entity_ids(self) -> set[str]:
        """Return configured global outdoor source entity ids."""

        options = self.config.options
        return {
            entity_id
            for key in (
                CONF_OUTDOOR_TEMP_ENTITIES,
                CONF_OUTDOOR_HUMIDITY_ENTITIES,
                CONF_OUTDOOR_CO2_ENTITIES,
            )
            for entity_id in _entity_ids(options.get(key))
        }

    def snapshot(self) -> VentilationSnapshot:
        """Compute the latest global outdoor snapshot."""

        outdoor_temp = average(
            self._numeric_states(CONF_OUTDOOR_TEMP_ENTITIES, "temperature")
        )
        outdoor_rh = average(
            self._numeric_states(CONF_OUTDOOR_HUMIDITY_ENTITIES, UnitOfRatio.PERCENTAGE)
        )
        configured_co2 = _entity_ids(self.config.options.get(CONF_OUTDOOR_CO2_ENTITIES))
        outdoor_co2 = (
            _co2_average(self._numeric_states(CONF_OUTDOOR_CO2_ENTITIES, "ppm"))
            if configured_co2
            else DEFAULT_OUTDOOR_CO2
        )

        return VentilationSnapshot(
            indoor_temp=None,
            indoor_rh=None,
            indoor_co2=None,
            indoor_absolute_humidity=None,
            indoor_projected_absolute_humidity=None,
            indoor_projected_rh=None,
            indoor_projected_rh_difference=None,
            indoor_outdoor_temp_difference=None,
            projected_indoor_co2_difference=None,
            outdoor_temp=outdoor_temp,
            outdoor_rh=outdoor_rh,
            outdoor_co2=outdoor_co2,
            outdoor_absolute_humidity=absolute_humidity(outdoor_temp, outdoor_rh),
            indoor_dew_point=None,
            outdoor_dew_point=dew_point(outdoor_temp, outdoor_rh),
            any_open=None,
            open_percentage=None,
            temperature_advice=None,
            humidity_advice=None,
            carbon_dioxide_advice=None,
            advice=None,
        )


def _state_float(value: StateType) -> float | None:
    if value is None:
        return None

    try:
        return float(value)
    except TypeError, ValueError:
        return None


def _co2_average(values: list[float]) -> int | None:
    """Return a whole-ppm arithmetic mean."""

    result = average(values)
    return round(result) if result is not None else None


def _integer_difference(left: int | None, right: int | None) -> int | None:
    """Return a whole-number difference, preserving unavailable inputs."""

    return left - right if left is not None and right is not None else None


def _temperature_to_celsius(value: float, unit: str | None) -> float | None:
    """Return a source temperature in Celsius, the unit all math runs in.

    A source without a unit is taken as Celsius, as upstream always did. A
    source whose unit is not a temperature unit is dropped rather than guessed
    at, so a misconfigured source makes the result unavailable instead of
    wrong.
    """

    if unit is None or unit == UnitOfTemperature.CELSIUS:
        return value
    if unit not in TemperatureConverter.VALID_UNITS:
        return None
    return round(
        TemperatureConverter.convert(value, unit, UnitOfTemperature.CELSIUS), 2
    )


def _entity_ids(value: Any) -> list[str]:
    """Return selector entity ids as a list."""

    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value else []
    return list(value)


def default_global_options() -> dict[str, Any]:
    """Return built-in global defaults."""

    return {
        CONF_OUTDOOR_TEMP_ENTITIES: [],
        CONF_OUTDOOR_HUMIDITY_ENTITIES: [],
        CONF_OUTDOOR_CO2_ENTITIES: [],
        CONF_COMFORT_TEMP_MIN: DEFAULT_COMFORT_TEMP_MIN,
        CONF_COMFORT_TEMP_MAX: DEFAULT_COMFORT_TEMP_MAX,
        CONF_COMFORT_RH_MIN: DEFAULT_COMFORT_RH_MIN,
        CONF_COMFORT_RH_MAX: DEFAULT_COMFORT_RH_MAX,
        CONF_COMFORT_CO2_MIN: DEFAULT_COMFORT_CO2_MIN,
        CONF_COMFORT_CO2_MAX: DEFAULT_COMFORT_CO2_MAX,
        CONF_PRIORITY: Priority.TEMPERATURE.value,
    }


def _global_options_from_entry(entry: VentilationConfigEntry) -> dict[str, Any]:
    """Return only the options that act as global defaults."""

    options = default_global_options()
    for key in options:
        if key in entry.options:
            options[key] = entry.options[key]
    return options
