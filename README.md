# Ventilation Assistant

Ventilation Assistant is a Home Assistant custom integration for HACS. It creates virtual ventilation devices from existing indoor sensors, outdoor sensors, and door/window contacts.

## About this fork

This repository is a maintained fork of [derabbink/ha_hacs_ventilation_assistant](https://github.com/derabbink/ha_hacs_ventilation_assistant), taken from upstream v1.2.0 (the last upstream commit is from 2026-07-20). It keeps the domain `ventilation_assistant`, the config entry format, and every unique ID, so it installs over upstream as a drop-in: existing entries, entities, and history carry over. It targets Home Assistant 2026.12.0 and later, and uses calendar versions (`YYYY.MM.DD.N`).

### What changes versus upstream, and why

1. **Source entities follow renames.** Upstream stores each source sensor as an entity ID in the entry options and never updates it, so renaming a source in the entity registry leaves every sensor that read it unavailable, with no explanation. The fork listens for entity registry renames for as long as Home Assistant runs and rewrites the stored IDs in the global entry, in every area subentry, and in legacy area entries. The listener belongs to the integration rather than to one entry, because rewriting an entry's options reloads it, and a per-entry listener would miss any rename that lands during that reload, which is exactly what a bulk rename does.
2. **A repair issue names sources that no longer exist.** Renames made while the integration was not loaded cannot be followed after the fact, because the entity registry keeps no history of old IDs. Once Home Assistant has started, the fork checks every configured source against the entity registry and the state machine and raises a repair issue listing the missing ones. The issue clears itself when the entry is fixed.
3. **Fahrenheit (upstream issue #12).** All math still runs in Celsius. Source temperatures are converted with core's temperature converter, which adds Kelvin to the Fahrenheit handling upstream already had, and a source whose unit is not a temperature unit is ignored instead of being read as Celsius. What a Fahrenheit installation sees is what changed: the comfort temperature numbers on each area device, the comfort temperatures in the setup and options forms, and the projected temperature difference now show Fahrenheit. The difference sensor is a temperature *delta*, so 5 °C reads 9 °F; upstream labeled it a plain temperature, so Home Assistant converted it as one and showed 41 °F. Stored values stay Celsius, so an upstream configuration reads correctly without migration.
4. **Dew point sensors (upstream issue #9).** Each area gains indoor and outdoor dew point sensors, and the global outdoor device gains a dew point sensor. They use the same Magnus coefficients as the absolute humidity calculation, so the two agree. The comfort-band logic does not use the dew point; issue #9's idea of raising the minimum comfort temperature above the dew point is not implemented.
5. **Renaming this integration's own entities works in place.** The global outdoor sensors were registered with suggested IDs such as `sensor.ventilation_assistant_global_outdoor_temperature`. Area devices never looked those up by ID (they read the global coordinator directly), so renaming them never broke the areas; the fork adds a test that proves it. The fork also implements `async_entity_id_changed`, so core renames every entity of this integration in place instead of removing and re-adding it, the fallback core drops in 2027.11.
6. **Current Home Assistant APIs.** `DeviceInfo` is built as the dataclass core uses since 2026.11 (dict-style use warns from 2026.12), the options flow no longer stores the entry itself, schemas import `probatio` as core does, units use `UnitOfRatio`, entities no longer poll (they are pushed on every source change), and `iot_class` is `calculated`, which is what the integration does.
7. **Tests and CI.** The suite runs on `pytest-homeassistant` 2026.12.0, the harness core now publishes, with tests for the scenarios above. Upstream's stubbed tests replaced the `homeassistant` package in `sys.modules`, which cannot share a session with the real harness; their scenarios were ported to real Home Assistant objects. CI runs pytest, ruff, mypy, hassfest, and HACS validation.

### Verified and not verified

- Verified by the test suite against Home Assistant 2026.12.0: everything in the list above, including renames of global, area, and legacy-entry sources, back-to-back renames, renames of the global sensors themselves, Fahrenheit and Kelvin sources, the delta conversion, the Fahrenheit config numbers and forms, and the repair issue.
- Not verified on a running installation yet. Installing over upstream as a drop-in is what the unchanged domain, entry format, and unique IDs are meant to guarantee, but no install has exercised it.
- The German strings added for the dew point sensors and the repair issue were written without review by a native speaker.

<!-- ha-marketplace:exclude-start -->
### Installing the fork with HACS

In HACS, open the menu, choose **Custom repositories**, add `https://github.com/trooperthorn/ha_int_ventilation` with type **Integration**, and download it. If upstream is installed, remove upstream from HACS first (keep the integration's entries in Home Assistant), then download the fork and restart. Because the domain is the same, Home Assistant loads the fork against the existing configuration.

After the first start, check **Settings > Repairs**. If a source was renamed while upstream was installed, the issue lists it; choose the current entity in the integration's options, and the affected sensors return.
<!-- ha-marketplace:exclude-end -->

## Model

The integration is fully configurable from the Home Assistant UI. Configuration is stored by Home Assistant as config entries in `.storage/core.config_entries`; it does not create Home Assistant Helpers.

Use the config flow to create:

- one global defaults entry for the shared comfort temperature, relative-humidity, and carbon-dioxide bands, plus decision priority
- one or more ventilation device subentries under that entry

`priority` can be `temperature`, `humidity`, or `carbon_dioxide`. Each device can override any global default, or leave that field empty to inherit the global setting. Overall advice uses the selected component first, followed by the configured fallback order when that component is unavailable.

Each ventilation device creates a Home Assistant device containing:

- Temperature:
    - Indoor temperature average
    - Indoor projected temperature difference
    - Outdoor temperature average
- Humidity:
    - Indoor relative humidity average
    - Indoor absolute humidity
    - Indoor projected absolute humidity
    - Indoor projected relative humidity
    - Indoor projected relative-humidity difference
    - Outdoor relative humidity average
    - Outdoor absolute humidity
- Carbon Dioxide:
    - Indoor carbon dioxide average
    - Indoor projected carbon dioxide difference
    - Outdoor carbon dioxide average, using a per-device override when configured and otherwise the global Outdoor value
- Dew point:
    - Indoor dew point
    - Outdoor dew point, from the area's own outdoor sensors when configured and otherwise the global Outdoor value
- Doors/Windows:
    - Any doors/windows open
    - Door/window open percentage
- Advice:
    - Temperature advice: `KEEP_CLOSED`, `OPEN`, `KEEP_OPEN`, or `CLOSE`
    - Humidity advice: `KEEP_CLOSED`, `OPEN`, `KEEP_OPEN`, or `CLOSE`
    - Carbon dioxide advice: `KEEP_CLOSED`, `OPEN`, `KEEP_OPEN`, or `CLOSE`
    - Advice: `KEEP_CLOSED`, `OPEN`, `KEEP_OPEN`, or `CLOSE`

## Availability

Calculated entities return unavailable when their required inputs are missing or unavailable:

- General
    - Averages require at least one available source entity.
- Carbon Dioxide
    - Global outdoor carbon dioxide defaults to 400 ppm only when no global outdoor carbon-dioxide sensors are configured. A device with no outdoor CO₂ override inherits that global value. If a configured global or per-device sensor list has no usable values, its result is unavailable.
    - Carbon-dioxide averages ignore unknown, unavailable, and non-numeric source values and are rounded to whole ppm.
- Humidity
    - Absolute humidity requires temperature and relative humidity.
    - Indoor projected absolute humidity requires indoor temperature and outdoor absolute humidity.
    - Indoor projected relative humidity requires indoor temperature and projected absolute humidity.
- Doors/Windows:
    - Door/window sensors require at least one available contact sensor.
    - Advice requires either available indoor/outdoor temperature values or available indoor/projected relative-humidity values.
    - Without an available contact sensor, advice is limited to `OPEN` or `CLOSE`.

The global Outdoor device creates outdoor temperature, relative humidity, carbon dioxide, absolute humidity, and dew point sensors from the global outdoor sources.

## HACS installation during development

Copy or symlink this repository into Home Assistant, or add it as a HACS custom repository with category `Integration`. After installing, restart Home Assistant and add **Ventilation Assistant** from **Settings > Devices & services**.

Complete the global defaults form during first setup. After that, use **Add device** to add each ventilation device directly. Use the gear icon on the **Ventilation Assistant** integration entry to change the global defaults later. Use the configure action on a ventilation device subentry to change the input entities for that virtual device.

## Local testing and verification

The suite runs on `pytest-homeassistant`, the test harness released from Home Assistant core with core's own version number. It needs Python 3.14.2 or later on Linux or WSL: Home Assistant imports `fcntl`, which native Windows does not have.

```sh
python3.14 -m venv .venv
. .venv/bin/activate
pip install -r requirements_test.txt
ruff check .
ruff format --check .
mypy
pytest
```

Run the GitHub Action backed checks locally with Docker running:

```sh
sh scripts/hacs-validate
sh scripts/hassfest
```

Run the full local verification sequence with:

```sh
sh scripts/local-ci.sh
```

`docs/operations.md` covers the version pins and how to move them; `docs/decisions.md` records why the fork is built the way it is.
