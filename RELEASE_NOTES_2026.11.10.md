# tado X v2026.11.10 — conservative radiator-room aliases

This historical release added exact room-name aliases to the radiator capacity
report. It preserved physical radiator grouping, real Tado room IDs and saved
manual capacity overrides. Multiple radiators in one room contribute their
combined nominal EN442 output; physical identifiers never imply a Tado room ID.

Installation-specific names, IDs and outputs are no longer reproduced in this
document. Since v2026.12.9 the current source reads the model from private
configuration, and public tests use synthetic examples. Older published tags
and release assets remain unchanged. Follow [the migration guide](docs/radiator_migration.md)
**before upgrading** if you depend on the embedded inventory.

Use the read-only `tado.x_radiator_capacity_report` action to inspect the actual
mapping and effective capacities. `tado.x_apply_radiator_capacities` defaults to
preview mode and preserves manual overrides unless explicitly instructed to
replace them. No capacity write is needed for the privacy migration.

Room allocation models proportional shares of measured gas input, not physical
heat delivered. This alias update changed no Tado cloud controls, boiler
settings or Vaillant source measurements.
