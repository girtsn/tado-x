# tado X v2026.11.9 — catalogue radiator ratings and per-room weights

This historical release replaced equal-capacity assumptions in room gas-input
allocation with catalogue EN442 rated outputs at 75/65/20°C (Delta-T50).
Physical radiator identifiers are independent of Tado room IDs; one room can
contain multiple physical radiators. Rated output is a reference weight,
not measured delivered heat, gas consumption or valve position.

The release added:

- Catalogue-derived defaults for existing capacity number entities, with saved
  manual values retaining precedence and 0.001 kW resolution.
- Read-only `tado.x_radiator_capacity_report`, explicit room assignment through
  `tado.x_assign_radiator_room`, and dry-run-first `tado.x_apply_radiator_capacities`.
- Conservative matching and valve-count checks, pausing allocation for unknown
  capacities rather than inventing 1 kW defaults.
- Separate `tado:x_radiator_weighted_gas_heating_v2_*` Recorder estimate IDs,
  preserving earlier estimate series and original Vaillant source measurements.

The household inventory previously reproduced here has been removed from the
current documentation. Since v2026.12.9 it belongs to private configuration.
See [the migration guide](docs/radiator_migration.md) **before upgrading** an
installation that relies on the earlier embedded model. Older published tags
and release assets remain unchanged.

The read-only first check remains:

```yaml
action: tado.x_radiator_capacity_report
response_variable: radiator_report
```

Review your own mapping, totals and saved overrides. Migration does not require
applying new capacities, changing equipment or rewriting historical data.
