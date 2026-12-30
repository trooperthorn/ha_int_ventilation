# Operations

## Test gate

The suite runs on `pytest-homeassistant`, which core publishes from `packages/pytest-homeassistant` with core's own version number; each release pins `homeassistant` to that same version. `requirements_test.txt` pins the harness, so it alone decides which core the suite runs against.

Home Assistant imports `fcntl`, so pytest cannot run on native Windows. Use WSL or Linux with Python 3.14.2 or later:

```sh
python3.14 -m venv ~/venvs/ha_int_ventilation
~/venvs/ha_int_ventilation/bin/pip install -r requirements_test.txt
~/venvs/ha_int_ventilation/bin/pytest
```

`pyproject.toml` carries `addopts = "-p no:respx"`, because Home Assistant must install its httpx alias before respx is imported. Do not install the community `pytest-homeassistant-custom-component` next to the harness: it is frozen at a 2026.10 core and supplies the same fixtures.

## Moving to a new Home Assistant release

Change these together, in one commit:

1. `pytest-homeassistant==` in `requirements_test.txt`.
2. The version literal in the "Verify installed support matrix" step of `.github/workflows/test.yml`. It is a literal on purpose; a computed value would follow whatever pip installed.
3. `homeassistant` in `hacs.json`, if the code starts using an API the old floor lacks.

## Validation

`.github/workflows/validate.yml` runs hassfest and the HACS action on every pull request, on every push to `main`, and weekly. Both pull floating container images, so the SHA pins only freeze the action wrappers. On branches other than `main`, the HACS license check is skipped because HACS reads license metadata from the default branch. Topics are skipped everywhere because they are a repository setting.

## Versions

The manifest version is a calendar version, `YYYY.MM.DD.N`, with N restarting at 1 each day. HACS installs from GitHub Releases, so a release tag must equal the manifest version exactly. There is no release automation in this repository yet; see `docs/backlog.md`.
