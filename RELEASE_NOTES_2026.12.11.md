# tado X v2026.12.11 — device-activation log privacy

Device-code sign-in no longer writes its verification URL and user code to
the config flow's DEBUG log. The sign-in screen still receives both values.
Activation progress, refresh-token retrieval, reauthentication and timeout/retry
behavior are preserved. Generic state diagnostics remain available.

Synthetic execution and log-capture regressions cover initial sign-in,
repeated progress, reauthentication and a failed activation followed by retry.
These are offline tests with framework/API stubs; no real credentials or cloud
sign-in are used. This targeted fix is not a comprehensive audit of PyTado,
HTTP or exception logging, and does not remove previously written logs.

Update through HACS and restart Home Assistant. Keep the existing integration
entry, private radiator inventory and Recorder history. No settings or data
migration is introduced by this fix. The device-registry compatibility changes
from v2026.12.10 remain included.

When upgrading directly from v2026.12.8 or earlier with radiator-weighted gas
allocation, first follow the [private inventory preservation order](docs/radiator_migration.md)
before HACS replaces the old files. An inventory already migrated to private
configuration does not need to be preserved again.

Release validation is separate from installation, the loaded version and live
authentication verification.
