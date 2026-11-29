"""Pure helpers for explicit Tado X device offset selection."""
import asyncio
import logging
from math import isfinite

_LOGGER = logging.getLogger(__name__)


def reported_offset(device):
    """Do not interpret an absent API field as a real zero offset."""
    if not isinstance(device, dict) or not device.get("temperatureOffsetReported", False):
        return None
    value = device.get("temperatureOffset")
    if type(value) not in (int, float) or not isfinite(value):
        return None
    return float(value)


def room_offset_devices(zones, devices):
    """Yield unique, offset-capable physical devices, not the first room device."""
    seen = set()
    for zone in zones:
        for member in zone.get("devices") or []:
            if not isinstance(member, dict):
                continue
            serial = member.get("serialNumber")
            if not isinstance(serial, str) or serial in seen:
                continue
            if reported_offset(devices.get(serial)) is None:
                continue
            seen.add(serial)
            yield zone, serial


def validate_offset(value):
    """Accept finite Celsius offsets within the conservative X API range."""
    if type(value) not in (int, float) or not isfinite(value) or not -9.9 <= value <= 9.9:
        raise ValueError("Temperature offset must be between -9.9 and 9.9 °C")
    if abs(value * 10 - round(value * 10)) > 1e-7:
        raise ValueError("Temperature offset must use 0.1 °C increments")
    return round(value, 1)


def finite_number(value):
    return float(value) if type(value) in (int, float) and isfinite(value) else None


def room_measurement(zone, devices):
    """Infer measuring roles from known X device families, never API array order.

    Tado documents a wall temperature sensor / wired thermostat as the
    reference when present, otherwise an average of radiator thermostats.
    The device type is an inference, not an authoritative API selection.
    Unknown or conflicting measuring devices deliberately remain ambiguous.
    """
    inventory = []
    seen = set()
    for member in zone.get("devices") or []:
        if not isinstance(member, dict):
            continue
        serial = member.get("serialNumber")
        if not isinstance(serial, str) or serial in seen:
            continue
        seen.add(serial)
        device = devices.get(serial) or {}
        model = str(device.get("type") or member.get("type") or "")
        family = model[:2] if model else serial[:2]
        role = {"VA": "radiator", "SU": "wireless_temperature_sensor",
                "RU": "wired_thermostat"}.get(family, "unknown")
        inventory.append({
            "serial": serial, "model": model or None, "role": role,
            "offset_celsius": reported_offset(device),
            "api_temperature_as_measured": finite_number(device.get("temperatureAsMeasured")),
        })
    wall = [d for d in inventory if d["role"] in
            ("wireless_temperature_sensor", "wired_thermostat")]
    valves = [d for d in inventory if d["role"] == "radiator"]
    unknown = [d for d in inventory if d["role"] == "unknown"]
    selected = []
    method = "unknown"
    if not unknown and len(wall) == 1:
        selected, method = wall, "inferred_wall_sensor"
    elif not unknown and not wall and valves:
        selected = valves
        method = "inferred_single_radiator" if len(valves) == 1 else "inferred_radiator_average"
    offsets = [d["offset_celsius"] for d in selected]
    offset = (sum(offsets) / len(offsets)
              if offsets and all(v is not None for v in offsets) else None)
    return {
        "method": method, "reference_serials": [d["serial"] for d in selected],
        "inferred_effective_offset_celsius": offset, "devices": inventory,
        "reference_is_inferred": True,
        "room_api_offset_inclusion_verified": False,
    }


async def set_and_confirm_offset(coordinator, serial, value):
    """Send an explicit serial-specific write and verify its returned value."""
    value = validate_offset(value)
    await coordinator.set_temperature_offset(serial, value)
    actual = None
    for delay in (0, 2, 5):
        if delay:
            await asyncio.sleep(delay)
        try:
            actual = await coordinator.async_readback_temperature_offset(serial, expected=value)
        except Exception as err:
            # A completed write must not be repeated due to a readback error.
            _LOGGER.debug("Tado offset readback unavailable: %s", type(err).__name__)
            continue
        _LOGGER.debug("Tado offset requested %.1f; readback %s", value, actual)
        if finite_number(actual) is not None and abs(actual - value) <= 0.05:
            return actual
    _LOGGER.warning("Tado accepted an offset write (%.1f), but readback is not yet confirmed; the next normal poll will reconcile it", value)
    return None


def offset_consistency(report, room_temperature):
    """Compare API measurements, not an independently verified raw sensor."""
    selected = [d for d in report["devices"] if d["serial"] in report["reference_serials"]]
    room = finite_number(room_temperature)
    raw = [d["api_temperature_as_measured"] for d in selected]
    corrections = [d["offset_celsius"] for d in selected]
    if room is None or not raw or any(v is None for v in raw + corrections):
        return {"expected_corrected_celsius": None, "api_measured_mean_celsius": None,
                "offset_consistency": "unavailable"}
    measured = sum(raw) / len(raw)
    corrected = sum(v + o for v, o in zip(raw, corrections)) / len(raw)
    matches = abs(room - corrected) <= 0.25
    raw_matches = abs(room - measured) <= 0.25
    status = ("consistent_but_indistinguishable" if matches and raw_matches else
              "matches_offset_adjusted" if matches else
              "matches_unadjusted" if raw_matches else "different_snapshot_or_method")
    return {"expected_corrected_celsius": round(corrected, 2),
            "api_measured_mean_celsius": round(measured, 2),
            "offset_consistency": status}
