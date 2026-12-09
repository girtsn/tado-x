# Private radiator inventory migration — v2026.12.9

## Required order for existing radiator-weighted gas allocation

**Preserve before upgrading HACS.** Versions through v2026.12.8 can obtain
radiator defaults from the installed Python file. HACS replaces that file;
the Tado cloud cannot reconstruct the physical dimensions, catalogue ratings
or private room aliases afterwards. Ordinary Tado controls and installations
without the optional allocation feature do not require a snapshot.

1. Take a normal Home Assistant backup and retain the currently installed
   integration version. Keep config entries, entities and Recorder data.
2. Obtain the standalone standard-library utility
   [`tools/preserve_radiator_inventory.py`](../tools/preserve_radiator_inventory.py)
   from this repository's v2026.12.9 source **without installing the new integration**.
   Run it using the Home Assistant container's Python, with the actual HA
   configuration directory (normally `/config`):

   ```sh
   python preserve_radiator_inventory.py --config-dir /config
   ```

   `--dry-run` previews without writing. A successful real run reports
   `saved_privately` or `already_saved`, counts, a checksum and mode `0o600`.
   Stop if it reports failure; do not upgrade until the private copy is safe.
   The snapshot is `/config/tado_radiator_inventory.json`; keep it locally.
3. Update through HACS to v2026.12.9 and restart Home Assistant. During setup,
   the integration validates and imports only the matching config entry's
   inventory into `x_radiator_inventory` options. Future starts reuse those
   options; the snapshot remains as a local rollback copy.
4. Run `tado.x_radiator_capacity_report`. Check `inventory_status: configured`,
   the expected physical/group totals, unchanged per-room effective capacities
   and preserved manual assignments/overrides. A correct explicit override can
   remain effective even when a room name is unmatched. No apply action is needed.
5. Confirm the managed Heating dashboard and normal controls still load, and
   inspect subsequent optional allocation status. Record installation, loaded
   version and functional evidence separately from release publication.

The preservation utility reads only literal AST data from the old module;
it never executes that module. It reads Tado entry identifiers and the two
capacity/assignment option backups, excludes tokens and other config data,
never writes `core.config_entries`, and publishes a new mode-0600 snapshot
atomically without replacing an existing file. Printed results exclude room
names, entry identifiers and radiator details. Run it as the HA container
user or root; root preserves the config-entry storage file's owner.

Do not post the snapshot, config-entry storage or full room report publicly.
The utility can be rerun safely, including after upgrade, to validate an
already-saved snapshot. It refuses corrupt, incomplete, symlinked or
world-readable existing files instead of replacing them.

## Compatibility and failure behavior

Private inventory retains radiator IDs, groups, aliases, manufacturer metadata
and reference outputs. The latest `x_capacity_kw` manual overrides and
`x_radiator_room_mapping` assignments retain priority; the snapshot's option
backups do not overwrite newer edits. Unrelated options and authentication
remain intact. Copying an unchanged definition is not a new effective date or
a change in allocation policy; provenance records save/import time separately.

Entity IDs, unique IDs, statistic IDs, units, state classes, v2 allocation
semantics and the existing reconciliation schedule are unchanged. Import does
not call Recorder or alter its measurements/estimates. Normal subsequent
allocation keeps its existing behavior. No cloud requests or equipment,
setpoint, offset, schedule or battery writes are added.

If the snapshot is missing/invalid, normal Tado setup continues. Existing
positive manual capacity values still work. Any room without a valid explicit
capacity or unambiguous private mapping pauses optional allocation with
`radiator_capacity_mapping_needs_review`; it never falls back to a guessed
1 kW. Existing historical statistics remain readable and are not deleted.
The report exposes `inventory_status: not_configured` or `invalid_needs_review`.

New installations have no household defaults. They can set actual room
capacities using the existing number entities without enabling cloud or
boiler configuration changes. Do not copy another household's inventory.

## Recovery and rollback

If HACS replaced the old file before preservation, stop optional allocation
and recover the original `radiator_inventory.py` from a pre-upgrade backup,
or reinstall the exact prior integration version through HACS, then preserve
before upgrading again. Never reconstruct capacities by guessing. Retain the
private snapshot and normal HA backup until live verification is complete.
Do not hand-edit `.storage/core.config_entries` or delete/recreate entries.

Rolling back the integration through HACS to the exact previous version restores
its prior behavior. The new private option is ignored by that old version;
existing override/assignment keys and the retained snapshot remain. Restore a
full HA backup only when necessary, accounting for newer unrelated changes.
No database rollback, statistic deletion or tag retargeting is part of this migration.

## Privacy boundary and validation

Current code, UI wording, documentation and tests no longer embed this
installation's radiator inventory. Public fixtures are synthetic. Old commits,
published tags, release assets and copies already distributed remain available;
this change does not erase historical publication. Rewriting history or
removing old releases is a separate decision and is not required for migration.

Offline tests cover schema validation, scoped import, current-option priority,
restart idempotence, concurrent option edits, safe preservation, corruption,
non-execution of legacy source and allocation refusal before Recorder access.
These checks do not establish installation or live HA acceptance.
