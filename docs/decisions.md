# Design decisions

Each entry records what was chosen, what was rejected, and why, so a later change can tell whether the reason still holds. Identifiers were checked against the Home Assistant core source at tag 2026.12.0.

## Source entities stay stored as entity IDs, and renames are copied in

Two ways make a stored source survive a rename: store the entity registry's own ID (the UUID in `RegistryEntry.id`, which never changes), or keep storing entity IDs and rewrite them when the registry reports a rename.

The fork keeps entity IDs. The entity selector in the options form returns entity IDs and expects entity IDs as defaults, so registry IDs would need conversion on the way in and out of every form, a config entry migration, and would make the stored options unreadable when inspected. They would also break the drop-in promise: an install could not go back to upstream without losing its sources. Rewriting on rename keeps the stored format identical to upstream.

The cost is that a rename made while the integration is not loaded is lost, because the registry keeps no record of old IDs. The repair issue described below covers that case.

## Core's `async_handle_source_entity_changes` is not used

Core 2026.12 ships `homeassistant.helpers.helper_integration.async_handle_source_entity_changes`, which does follow entity ID changes. It is built for helpers with exactly one source entity whose helper entities attach to the source's device: on a device change it moves the helper's entities to the source's device and reloads, and when the source is removed without a callback it detaches the helper's entities from any device. This integration has many sources per entry and per area, and its entities belong to their own virtual devices, so both device behaviors would be wrong here. The fork uses the primitive that helper is built on, the `entity_registry_updated` event, and handles only the `entity_id` change.

## One rename listener for the integration, not one per entry

Rewriting an entry's options fires its update listener, which reloads the entry (upstream behavior, kept). A listener created in `async_setup_entry` is torn down during that reload and recreated afterwards. During a bulk rename, the second rename can arrive inside that gap and be lost; the test `test_back_to_back_renames_are_all_migrated` reproduces the sequence. The fork registers one listener in `async_setup`, which lives for the whole run, and filters the bus event to renames only so other registry updates cost one dictionary lookup.

## The missing-source check waits for Home Assistant to start

A source counts as missing when neither the entity registry nor the state machine knows it. Sources without a unique ID, such as YAML template sensors, are not in the registry and only appear in the state machine after their own integration has set up, which can be after this one. Checking at `async_at_started` avoids reporting them as missing during startup.

## The temperature difference is a delta with a suggested unit

`SensorDeviceClass.TEMPERATURE_DELTA` makes core scale the value (1.8 per degree) rather than offset it. Core's unit systems have a conversion rule for absolute temperatures but none for deltas (`homeassistant/util/unit_system.py`), so a delta sensor in °C would stay in °C on a Fahrenheit install. The sensor therefore suggests the unit system's temperature unit. An entity that upstream already registered as a plain temperature on a Fahrenheit install keeps °F: core stored °F as that entity's suggested unit in its registry options at first registration, and keeps reading it after the device class changes. The test `test_upgraded_difference_sensor_keeps_fahrenheit` covers that upgrade path, including the value becoming a correctly scaled 9 °F.

## Comfort temperature numbers use core's conversion

Upstream's unmerged pull request #18 converts the comfort temperature numbers by hand. Core already converts number entities whose device class is `NumberDeviceClass.TEMPERATURE` for display and for `number.set_value` (`NumberEntity.unit_of_measurement`, `convert_to_native_value`), so the fork sets the device class and lets core do it. The config and options forms have no such conversion, so they convert there, and store Celsius rounded to two decimals so a Fahrenheit value survives the round trip.

## Upstream's stubbed tests were ported, not kept

Upstream's tests replace `homeassistant` and its submodules in `sys.modules` with hand-written stubs. That cannot share a pytest session with `pytest-homeassistant`, which loads the real package before collection, and every new import in the integration would need a new stub. The global outdoor tests already passed a fake `hass` object with only `states` and `data`, so they run unchanged against the real modules once the stubs are gone. The config flow tests inspected stub internals, so they were rewritten against the real flow manager, keeping their scenarios.
