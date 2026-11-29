# Tado X v2026.11.34 — device offsets and optional heating optimisation

## Standard Tado X functionality (all X homes)

- Heating → Overview includes **Temperature measurement and device offsets**.
  Expand a room to inspect physical devices, their serials, configured offsets
  and inferred reference measurement method. Use the offset button to open
  the native HA number control for that exact device.
- Editable number entities target a physical serial number; the existing
  room-level climate service keeps its previous semantics and exposes the
  serial associated with its legacy offset attribute.
- Explicit writes validate finite offsets in the supported ±9.9°C range,
  0.1°C steps, and perform a targeted device readback. If the response is not
  confirmed, an error is reported. Room temperature updates on the normal
  poll. No automatic offset changes or additional periodic cloud requests.
- Individual offset history sensors support HA Recorder long-term statistics.
  Missing offsets are not represented as zero by the new entities.
- Device type identifies the probable wall reference or radiator average.
  Unknown or conflicting types remain unknown. The reported room temperature
  is unchanged. The displayed subtraction of an inferred offset is a
  hypothesis, not a verified raw reading; the API field temperatureAsMeasured
  is exposed separately when supplied. The inclusion of an offset in the
  cloud room temperature still needs a live comparison.

## Optional household features (existing opt-in, default off)

The existing Vaillant/myPyllant household option now also enables independent
room-temperature comparison and a separate **Optimisation** tab. Consumption
has its own tab. Standard users retain Overview and Schedules; they receive
the generic offset controls but no household diagnostic sensors, history
queries, configuration requirements or dependencies.

In Heating → Optimisation, expand a room, select a primary independent
HA temperature sensor and optionally additional sensors for display, and
save the local mapping. Mappings are stored in config-entry options; no
household sensor entity IDs are shipped in HACS. Additional sensors are
not silently averaged into the primary measurement.

The dashboard uses the shared date picker. It shows room demand, temperature
discrepancy, deficit, high-demand samples, heating requested above the
independent temperature target, paired idle/active discrepancies, gas input
estimates and gas per nominal radiator kW. New numerical diagnostics are
sampled with the normal coordinator; no extra periodic cloud calls.
Stale (90 minutes without a report) and unavailable references are skipped.
Recorder means and bucket counts are approximate observations, not actual
valve travel, burner runtime, metered room gas or guaranteed energy waste.

Comparison history and per-device offset history start with installation/
mapping and are not backfilled. Previously recorded Tado demand/temperature
and v2 gas allocations remain available. Changing reference sensor mappings
can change the meaning of a historical series; the mapping change date is
shown. Indicative offset adjustments are read-only, never automatically
applied. Other integrations, existing entity IDs, schedules and gas allocation
statistics remain unchanged.

## Validation and live verification

Offline tests cover device selection, explicit offset writes and readback
mismatch, known and ambiguous measuring roles, temperature units, missing/
stale samples, conditional diagnostics and opt-in gating. The pinned
python-tado 0.18.15 dependency is unchanged. The live Tado cloud write and
HA UI should be checked with a small reversible offset adjustment after
upgrading; tests do not connect to a real heating system.
