"""Validate Energy IQ's local civil date independently of Home Assistant."""

from datetime import date


def resolve_meter_reading_date(value: str | None, today: date) -> str:
    """Preserve a supplied ISO date; omitted date uses the local day."""
    if value is None:
        return today.isoformat()
    if not isinstance(value, str):
        raise ValueError("Reading date must be YYYY-MM-DD")
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        raise ValueError("Reading date must be YYYY-MM-DD") from None
    if parsed.isoformat() != value:
        raise ValueError("Reading date must be YYYY-MM-DD")
    if parsed > today:
        raise ValueError("Reading date cannot be in the future")
    return value
