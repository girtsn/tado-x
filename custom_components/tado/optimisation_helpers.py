"""Pure, testable local heating comparison calculations."""
from datetime import datetime, timezone
from math import isfinite

REFERENCE_OPTION = "x_temperature_reference_mapping"
STALE_SECONDS = 90 * 60


def number(value):
    try:
        if isinstance(value, bool):
            return None
        numeric = float(value)
        return numeric if isfinite(numeric) else None
    except (TypeError, ValueError, OverflowError):
        return None


def temperature_celsius(value, unit):
    v = number(value)
    if v is None:
        return None
    if unit == "°C":
        return v
    if unit == "°F":
        return (v - 32) * 5 / 9
    if unit == "K":
        return v - 273.15
    return None


def reference_temperature(state, now=None):
    """Use HA's last-reported timestamp, not merely the last changed value."""
    if state is None or state.state in ("unknown", "unavailable"):
        return None
    timestamp = getattr(state, "last_reported", None) or getattr(state, "last_updated", None)
    if not isinstance(timestamp, datetime) or timestamp.tzinfo is None:
        return None
    now = now or datetime.now(timezone.utc)
    age = (now - timestamp).total_seconds()
    if not 0 <= age <= STALE_SECONDS:
        return None
    return temperature_celsius(state.state, state.attributes.get("unit_of_measurement"))


def diagnostic_metrics(room_temperature, target, demand, reference):
    """Return valid paired observations; missing values never become zero."""
    room, target, demand, ref = map(number, (room_temperature, target, demand, reference))
    if demand is not None and not 0 <= demand <= 100:
        demand = None
    if target is not None and not 5 <= target <= 35:
        target = None
    delta = round(room - ref, 3) if room is not None and ref is not None else None
    return {
        "reference_temperature": ref,
        "target_temperature": target,
        "temperature_discrepancy": delta,
        "discrepancy_idle": delta if demand == 0 else None,
        "discrepancy_active": delta if demand is not None and demand >= 50 else None,
        "temperature_deficit": round(max(0.0, target - ref), 3) if target is not None and ref is not None else None,
        "high_demand": (100 if demand >= 80 else 0) if demand is not None else None,
        "heating_above_target": (100 if demand >= 10 and ref > target + 0.3 else 0)
        if demand is not None and ref is not None and target is not None else None,
    }
