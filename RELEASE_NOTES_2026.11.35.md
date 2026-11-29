# Tado X v2026.11.35 — automatic room temperature discovery

With the existing optional household-energy feature enabled, temperature comparisons no longer require duplicate manual room mappings.

- Resolve the Tado room's HA Area using the climate entity's explicit Area, the room device Area, a unique Area of its physical devices, or an exact normalized match to a unique HA Area name, in that order.
- Discover enabled independent temperature entities assigned directly to that Area or inheriting it from their HA device. Entity Area takes precedence over device Area. Tado entities and diagnostic-category entities are excluded automatically. The manual selector remains available for exceptions.
- Use the median of all fresh available automatic sources; show individual Celsius readings, valid source count, current and historical temperature spread. A discrepancy of at least 1°C between sources is highlighted. Never treat stale or unavailable sensors as zero.
- Existing explicit primary mappings remain unchanged; additional manual sensors remain display-only. Select Automatic to remove the override. No silent fallback from an unavailable manual primary.
- Flag ambiguous or shared Areas instead of assigning the same automatic pool to multiple rooms in one Tado home.
- Registry changes are discovered on the next normal Tado poll, including new sensors and Area moves. No extra timers, periodic cloud calls, registry changes or hardcoded household IDs.
- Automatic comparisons begin at upgrade; no historical backfill. Changing source membership or reference preference may change the meaning of historical comparisons. Existing gas statistics and sensor IDs are preserved.
- Standard users with the household option disabled get no discovery, diagnostic sensors or extra background queries.

After HACS update and HA restart, open Heating → Optimisation. Expand rooms to inspect Area resolution, automatic sources and manual overrides. If an Area is missing or ambiguous, verify the actual HA room/device Area assignment. No heating settings are changed automatically.

Offline tests cover entity/device Area precedence, exact-name fallback, ambiguous and shared Areas, source filtering, median and stale samples, and preservation of manual mapping. Live Home Assistant registry and dashboard behavior still require verification.
