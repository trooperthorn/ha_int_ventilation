# Backlog

Known work that this fork has not done yet, with the reason it matters.

- **Release automation.** HACS installs from GitHub Releases, and the tag must equal the manifest version. The other trooperthorn integrations use merge-to-main releases with `.release.json` and the shared scripts; this repository has none yet, so a release would have to be cut by hand.
- **Per-entry state in `entry.runtime_data`.** Coordinators still live in `hass.data[DOMAIN]`, keyed by entry ID, as upstream wrote them. Area coordinators find the global coordinator by scanning that dictionary, so the move needs care.
- **Reloads on every option write.** The update listener reloads the global entry, and every legacy area entry, whenever options or a subentry change, including changes from the number and select entities and from rename migration. It is correct but heavier than needed. Moving to `OptionsFlowWithReload` would need another way to refresh legacy area entries after a global change.
- **Repair flow.** The missing-source issue is informational. A fixable issue with a flow that offers to pick the replacement entity would save a trip to the options form.
- **Dew point in the advice.** Upstream issue #9 suggests keeping windows closed when the indoor dew point approaches the outdoor temperature. The dew point sensors exist; the advice logic does not use them.
