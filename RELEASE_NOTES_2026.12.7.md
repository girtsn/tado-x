# 2026.12.7 — Energy IQ history response compatibility

Accepts the live-observed `readings` response envelope in addition to the prior format; preserves optional provider record IDs, validates dates and numeric values, retains diagnostics and rejects ambiguous/error envelopes. Unknown extra fields are ignored. Missing unit is not inferred. No write changes, no automatic submissions or new login. Live full parsing and unit verification still pending.
