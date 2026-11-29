"""Pure helpers for explicit Tado X device offset selection."""
from math import isfinite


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
