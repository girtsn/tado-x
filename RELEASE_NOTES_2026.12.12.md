# Tado X 2026.12.12

The managed Heating dashboard remembers the shared date selection per browser,
Home Assistant account and Tado entry. Presets such as This month and Last 7 days
roll forward when the dashboard reopens. Custom and arrow-shifted calendar
ranges retain their dates in the active Home Assistant profile time zone.
A shifted Last 24 hours selection retains its exact start and end times.
If browser storage is unavailable or the saved selection is invalid, the
panel opens on This week.

Update through HACS and restart Home Assistant. The panel loads the new assets
through their manifest-versioned URLs.
