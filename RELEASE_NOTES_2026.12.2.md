# tado X v2026.12.2 — single heating-analysis export

- Replace CSV/JSON buttons with one **Download heating analysis (JSON)** button; remove CSV code. Existing summary, stats, paired, gas, capacity, rooms and units fields remain, with additive diagnostics and schema version 2.
- Include per-physical-device temperature offset Recorder statistics, historical state transitions and coverage, plus separately labelled current offset. Offsets are temperature differences, not ambient temperatures. No offset writes.
- Include selected and effective Tado presence and HA household presence transitions and known hours; unknown/unavailable and missing history are not inferred.
- Include the uniquely discovered myPyllant historical energy quality sensor: latest reconciliation status, dates, reported per-day quality within selected period and retained categorical history. This does not trigger a new Vaillant reconciliation or claim that unchecked dates are verified.
- Dashboard shows quality and effective presence summary and room offset metadata. Gas/HDD remains a coverage-qualified estimate, not proof of source accuracy.
- Raw diagnostic state history is limited to up to 31 days; offset long-term statistics retain the selected resolution. Existing optional feature gating, data privacy, settings and Recorder statistics unchanged. No added cloud API calls; local HA history query only.
- Regression tests cover state normalization, missing intervals, scoped source discovery, quality date filtering, and historical/current offset distinction. Live HA verification is still required.
