# tado X v2026.12.1 — local heating analysis and exports

- Heating → Optimisation adds CSV and JSON downloads for the chosen calendar range, with an immediately preceding equal-duration comparison for ranges up to 31 days.
- Export includes original room/reference/setting Recorder means, reconstructed comparisons, local-time 24-hour profiles and coverage, capacity-weighted heating demand, room morning recovery, and Vaillant heating-gas source/reconciled allocations where available. JSON retains bucket metadata and summary; CSV is long format.
- HDD18 is calculated from complete hourly outside-temperature buckets. Gas per HDD is withheld unless the matching hourly Vaillant source and weather coverage are complete; the source itself can still have provisional hourly values. Missing data stays blank. Longer ranges retain aggregate statistics and export but not hourly comparisons.
- Reference membership and radiator capacities are current configuration, not reconstructed historical configurations. Morning recovery is the difference of 06:00 and 10:00 local hourly means on paired days. Previous range uses equal elapsed duration (DST may affect civil-day boundaries).
- Local browser download only, no upload, no new cloud calls, no heating-setting or Recorder writes. Existing optional household feature gate remains unchanged. Live HA testing remains necessary.
