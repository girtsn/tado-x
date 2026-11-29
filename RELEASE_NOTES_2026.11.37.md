# v2026.11.37 — Measurement semantics

All optimisation sensors and setting-history values are tagged as diagnostic/nonphysical, with explicit measurement-role attributes. Existing IDs, units, Recorder state classes, optional feature gates and heating settings are unchanged. Independent sensor discovery and manual reference selection reject analytical values. No extra cloud calls. Offline regression tests added; live HA registry behavior still requires verification.
