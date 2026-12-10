"""Local HA area discovery for the opt-in household heating diagnostics."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
import re
from statistics import median

from .optimisation_helpers import REFERENCE_OPTION, reference_temperature


# Ambient classification rules reused from House Climate Monitor discovery.py.
NON_AMBIENT = (
    "outdoor", "outside", "yard motion", "garden", "outside yard", "sauna",
    "setpoint", "set_point", "target", "threshold", "effective", "dhw",
    "heating element", "towel dryer", "flow temperature", "flow_temp",
    "water heater", "boiler flow", "return temperature", "return_temp",
    "battery", "inverter", "cpu", "gpu", "drive ", "disk", "nas ",
    "syno_", "syno-", "unifi", "switch", "rackmount", "power supply",
    "server", "processor", "charging", "temp a", "temp b", "heatsink",
    "state of charge", "calibration", "history", "forecast", "limit",
    "heat pump compressor", "hot water", "pcb", "interface temperature",
    "24h", "24 hour", "average", "moving average", "statistics", "rolling",
)
# Some integrations (notably Renson Waves) publish configuration bounds as
# sensor.* entities with a humidity device class and '%' unit. These are NOT
# measurements and must never participate in monitoring, even if an old
# selection override explicitly included them.
CONFIGURATION_WORDS = {"minimum", "maximum", "min", "max", "threshold", "setpoint", "limit"}
CONFIGURATION_REASON = "configuration limit / min-max setting, not a live measurement"


def is_configuration_value(entity_id: str, name: str) -> bool:
    """Identify numeric configuration limits independent of device class/unit."""
    words = set(re.findall(r"[a-z0-9]+", f"{entity_id} {name}".lower()))
    return bool(CONFIGURATION_WORDS & words or {"set", "point"} <= words or {"upper", "bound"} <= words or {"lower", "bound"} <= words)




def normalized_area_name(name):
    """Only match full area names, not substrings or sensor entity names."""
    return re.sub(r"[^\w]+", " ", str(name or "").casefold()).strip()


def effective_area(entry, get_device):
    """Entity assignment takes precedence over the parent device assignment."""
    if entry is None:
        return None
    if getattr(entry, "area_id", None):
        return entry.area_id
    device_id = getattr(entry, "device_id", None)
    device = get_device(device_id) if device_id else None
    return getattr(device, "area_id", None)


def resolve_room_area(room_name, climate, room_device, physical_devices, areas):
    """Prefer explicit HA registry assignments; conservative name fallback."""
    if getattr(climate, "area_id", None):
        return climate.area_id, "climate_entity_area"
    if getattr(room_device, "area_id", None):
        return room_device.area_id, "tado_room_device_area"
    physical_areas = {d.area_id for d in physical_devices
                      if d is not None and getattr(d, "area_id", None)}
    if len(physical_areas) == 1:
        return next(iter(physical_areas)), "physical_device_area"
    if len(physical_areas) > 1:
        return None, "conflicting_device_areas"
    name = normalized_area_name(room_name)
    matches = [area_id for area_id, area_name in areas.items()
               if name and normalized_area_name(area_name) == name]
    if len(matches) == 1:
        return matches[0], "exact_area_name"
    return None, "ambiguous_area_name" if matches else "no_area"


def nonphysical_measurement(entity_id, name, attrs):
    """Reject derived or configuration values even if manually selected."""
    if (attrs.get("measurement_role") in ("derived", "conditional", "configuration", "aggregate")
            or attrs.get("is_physical_measurement") is False
            or attrs.get("feature") in ("tado_x_household_optimisation", "tado_x_device_offset_history", "tado_x_room_temperature_method")):
        return True
    label = re.sub(r"[^a-z0-9]+", " ", f"{entity_id} {name}".casefold())
    return any(part in label for part in (
        "independent reference temperature", "temperature sensor spread", "temperature spread",
        "temperature discrepancy", "temperature deficit", "temperature difference",
        "temperature offset", "offset history", "heating target temperature history",
    ))


def independent_candidate(entry, state):
    """Exclude Tado, disabled and device diagnostic entities from auto discovery."""
    if not entry.entity_id.startswith("sensor.") or getattr(entry, "disabled_by", None) is not None:
        return False
    if getattr(entry, "platform", None) == "tado" or getattr(entry, "entity_category", None) in {"diagnostic", "config"}:
        return False
    attrs = getattr(state, "attributes", {}) or {}
    if attrs.get("tado_home_id") is not None or nonphysical_measurement(entry.entity_id, attrs.get("friendly_name", ""), attrs):
        return False
    device_class = attrs.get("device_class") or getattr(entry, "device_class", None) or getattr(entry, "original_device_class", None)
    return device_class == "temperature"


def appliance_temperature(entry, state, get_device):
    """Conservative metadata filter: appliance temperatures are not ambient references.

    Not a platform-wide Tuya exclusion. Explicit manual selection remains possible.
    """
    device_id = getattr(entry, "device_id", None)
    device = get_device(device_id) if device_id else None
    attrs = getattr(state, "attributes", {}) or {}
    fields = [entry.entity_id, attrs.get("friendly_name"),
              getattr(entry, "name", None), getattr(entry, "original_name", None),
              getattr(device, "name", None), getattr(device, "name_by_user", None),
              getattr(device, "manufacturer", None), getattr(device, "model", None)]
    name = str(attrs.get("friendly_name") or getattr(entry, "name", None) or entry.entity_id)
    source_label = (entry.entity_id + " " + name).lower().replace("_", " ")
    if is_configuration_value(entry.entity_id, name) or any(word in source_label for word in NON_AMBIENT):
        return True
    label = normalized_area_name(" ".join(str(v) for v in fields if v)).replace("_", " ")
    return bool(re.search(r"\b(towel (dryer|warmer|radiator|rail)|towel(dryer|warmer)|vipera|handdoek(droger|radiator)|seche serviettes|sèche serviettes|internal temperature|device temperature|cpu temperature|chip temperature|surface temperature|water temperature|flow temperature|return temperature|target temperature|setpoint)\b", label))


def automatic_candidates(entries, get_device, states, *, rejected=None):
    """Index registered independent temperature entities by their effective Area."""
    by_area = defaultdict(list)
    for entry in entries:
        if independent_candidate(entry, states.get(entry.entity_id)):
            area = effective_area(entry, get_device)
            if area:
                if appliance_temperature(entry, states.get(entry.entity_id), get_device):
                    if rejected is not None:
                        rejected.setdefault(area, []).append(entry.entity_id)
                    continue
                by_area[area].append(entry.entity_id)
    return {area: sorted(set(ids)) for area, ids in by_area.items()}


def reference_report(mapping, candidates, states, now=None):
    """Use median of fresh auto sources; a manual primary is never silently replaced."""
    now = now or datetime.now(timezone.utc)
    primary = mapping.get("primary") or None
    additional = list(dict.fromkeys(mapping.get("additional") or []))
    mode = "manual" if primary else "automatic"
    excluded = list(dict.fromkeys(mapping.get("excluded") or []))
    ids = list(dict.fromkeys(([primary] + additional) if primary else [i for i in candidates if i not in excluded]))
    readings = {}
    for entity_id in ids:
        state = states.get(entity_id)
        attrs = getattr(state, "attributes", {}) or {}
        readings[entity_id] = (None if nonphysical_measurement(entity_id, attrs.get("friendly_name", ""), attrs)
                               or attrs.get("tado_home_id") is not None
                               else reference_temperature(state, now))
    valid = [v for v in readings.values() if v is not None]
    reference = readings.get(primary) if primary else (median(valid) if valid else None)
    return {
        "mode": mode,
        "primary": primary,
        "additional": [i for i in ids if i != primary],
        "sources": ids,
        "automatic_candidates": list(candidates),
        "excluded": excluded,
        "readings_celsius": readings,
        "reference": reference,
        "spread": round(max(valid) - min(valid), 3) if len(valid) >= 2 else None,
        "valid_count": len(valid),
        "changed_at": mapping.get("changed_at"),
    }


class AreaReferenceDiscovery:
    """One registry snapshot per normal Tado update, shared across all metrics.

    Constructed only when the household option is enabled. No registry writes,
    subscriptions, extra timers, cloud calls or independent integration changes.
    """

    def __init__(self, hass, main):
        self.hass = hass
        self.main = main
        self._key = None
        self._rooms = {}

    def room(self, zone_id):
        # Normal polling refreshes the timestamp; local mapping changes also
        # invalidate the cache when the service notifies coordinator listeners.
        mapping = self.main.config_entry.options.get(REFERENCE_OPTION, {})
        key = (self.main.last_successful_update, repr(mapping))
        if key != self._key:
            self._rooms = self._discover(mapping)
            self._key = key
        return self._rooms.get(str(zone_id), {})

    def _discover(self, mapping):
        from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er

        area_registry = ar.async_get(self.hass)
        device_registry = dr.async_get(self.hass)
        entity_registry = er.async_get(self.hass)
        areas = {a.id: a.name for a in area_registry.areas.values()}
        config_entry_id = self.main.config_entry.entry_id
        states = self.hass.states
        rejected = {}
        candidates_by_area = automatic_candidates(
            entity_registry.entities.values(), device_registry.async_get, states, rejected=rejected
        )
        room_areas = {}
        climate_ids = {}
        for zone in self.main.zones:
            rid = str(zone["id"])
            uid = f"{zone['type']} {zone['id']} {self.main.home_id}"
            climate_id = entity_registry.async_get_entity_id("climate", "tado", uid)
            climate_ids[rid] = climate_id
            climate = entity_registry.async_get(climate_id) if climate_id else None
            room_device = device_registry.async_get_device_by_identifier(
                ("tado", f"{self.main.home_id}_{rid}"), config_entry_id
            )
            physical = []
            for member in zone.get("devices") or []:
                serial = member.get("serialNumber") if isinstance(member, dict) else None
                if serial:
                    physical.append(
                        device_registry.async_get_device_by_identifier(("tado", serial), config_entry_id)
                    )
            area_id, reason = resolve_room_area(zone.get("name"), climate, room_device, physical, areas)
            if area_id is not None and area_id not in areas:
                area_id, reason = None, "area_missing"
            room_areas[rid] = (area_id, reason)
        counts = Counter(area for area, _ in room_areas.values() if area)
        now = datetime.now(timezone.utc)
        result = {}
        for rid, (area_id, reason) in room_areas.items():
            # Sharing one area across several Tado rooms is ambiguous; never
            # silently use the same sensor pool for both.
            shared = bool(area_id and counts[area_id] > 1)
            candidates = candidates_by_area.get(area_id, []) if not shared else []
            manual = mapping.get(rid, {})
            report = reference_report(manual if isinstance(manual, dict) else {}, candidates, states, now)
            report.update({
                "filtered_appliance_sources": sorted(rejected.get(area_id, [])),
                "area_id": area_id,
                "area_name": areas.get(area_id),
                "area_resolution": "shared_area" if shared else reason,
                "climate_entity_id": climate_ids.get(rid),
            })
            result[rid] = report
        return result
