"""Private, installation-specific EN442 radiator inventory and room matching.

Inventory definitions belong to config-entry options, never to distributed code.
Physical radiator identifiers are independent of tado room identifiers. Existing
manual capacity overrides retain precedence; an unknown room has no default.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass
import math
import re
import unicodedata
from typing import Any

from homeassistant.exceptions import HomeAssistantError

INVENTORY_OPTION = "x_radiator_inventory"
INVENTORY_SCHEMA_VERSION = 1
RATING = "EN442 75/65/20 °C (Delta-T50)"
MAX_RADIATORS = 200
MAX_GROUPS = 100


@dataclass(frozen=True)
class Radiator:
    physical_id: str
    floor: str
    room: str
    series: str
    radiator_type: str
    height_mm: int
    length_mm: int
    rated_output_w: int


def _text(value: Any, label: str, *, empty: bool = False) -> str:
    if not isinstance(value, str) or len(value) > 500 or (not value and not empty):
        raise HomeAssistantError(f"Invalid private radiator {label}")
    return value


def validate_inventory(value: Any) -> dict[str, Any]:
    """Validate and copy a private definition without guessing any capacities."""
    if not isinstance(value, dict) or type(value.get("schema_version")) is not int:
        raise HomeAssistantError("Private radiator inventory requires schema_version")
    if value["schema_version"] != INVENTORY_SCHEMA_VERSION:
        raise HomeAssistantError("Unsupported private radiator inventory schema")
    rows = value.get("radiators")
    groups = value.get("room_groups")
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_RADIATORS:
        raise HomeAssistantError("Private radiator inventory requires physical radiators")
    if not isinstance(groups, dict) or not 1 <= len(groups) <= MAX_GROUPS:
        raise HomeAssistantError("Private radiator inventory requires room groups")
    radiators = []
    identifiers = set()
    for row in rows:
        if not isinstance(row, dict):
            raise HomeAssistantError("Invalid private radiator row")
        identity = _text(row.get("physical_id"), "identifier")
        if identity in identifiers:
            raise HomeAssistantError("Duplicate private physical radiator identifier")
        identifiers.add(identity)
        fields = {"physical_id": identity}
        for key in ("floor", "room", "series", "radiator_type"):
            fields[key] = _text(row.get(key, ""), key, empty=True)
        for key in ("height_mm", "length_mm", "rated_output_w"):
            number = row.get(key)
            if type(number) is not int or not 0 < number <= 1_000_000:
                raise HomeAssistantError(f"Invalid private radiator {key}")
            fields[key] = number
        radiators.append(asdict(Radiator(**fields)))
    normalized_groups = {}
    claimed = set()
    for key, group in groups.items():
        _text(key, "group identifier")
        if not isinstance(group, dict):
            raise HomeAssistantError("Invalid private radiator group")
        ids = group.get("radiator_ids")
        aliases = group.get("aliases", [])
        if (not isinstance(ids, list) or not ids
                or any(not isinstance(pid, str) or pid not in identifiers for pid in ids)
                or len(ids) != len(set(ids))):
            raise HomeAssistantError("Invalid physical radiator references in group")
        if claimed.intersection(ids):
            raise HomeAssistantError("A physical radiator belongs to multiple room groups")
        claimed.update(ids)
        if not isinstance(aliases, list) or len(aliases) > 100:
            raise HomeAssistantError("Invalid private radiator aliases")
        normalized_groups[key] = {
            "radiator_ids": list(ids),
            "aliases": [_text(alias, "alias") for alias in aliases],
        }
    sources = value.get("sources", [])
    if not isinstance(sources, list) or len(sources) > 20:
        raise HomeAssistantError("Invalid private radiator sources")
    result = {
        "schema_version": INVENTORY_SCHEMA_VERSION,
        "rating": _text(value.get("rating", RATING), "rating"),
        "radiators": radiators,
        "room_groups": normalized_groups,
        "sources": [_text(source, "source") for source in sources],
    }
    # Preserve migration provenance as data; it is not an effective-date change.
    provenance = value.get("provenance")
    if provenance is not None:
        if not isinstance(provenance, dict):
            raise HomeAssistantError("Invalid private radiator provenance")
        allowed = ("kind", "saved_at", "imported_at", "source_version", "source_sha256")
        result["provenance"] = {
            key: _text(provenance[key], "provenance")
            for key in allowed if key in provenance
        }
    return result


def inventory_group_ids(value: Any) -> set[str]:
    """Return only groups defined by this installation's valid private model."""
    try:
        return set(validate_inventory(value)["room_groups"])
    except (HomeAssistantError, TypeError):
        return set()


def normalize_name(name: str) -> str:
    """Make case, unicode and punctuation irrelevant, not room floors."""
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return " ".join(re.findall(r"[a-z0-9]+", ascii_name.casefold()))


def _room_valve_count(zone: dict[str, Any]) -> int | None:
    devices = zone.get("devices")
    if not isinstance(devices, list) or not devices:
        return None
    known = [d for d in devices if isinstance(d, dict)
             and isinstance(d.get("type", d.get("deviceType")), str)]
    if len(known) != len(devices):
        return None
    return sum(str(d.get("type", d.get("deviceType", ""))).startswith("VA")
               for d in known)


def radiator_capacity_report(
    zones: list[dict[str, Any]],
    overrides: dict[str, Any] | None = None,
    assignments: dict[str, str] | None = None,
    *,
    inventory: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Resolve private inventory conservatively, preserving manual precedence."""
    overrides = overrides if isinstance(overrides, dict) else {}
    assignments = assignments if isinstance(assignments, dict) else {}
    inventory_status = "not_configured"
    definition = {"radiators": [], "room_groups": {}, "rating": RATING}
    if inventory is not None:
        try:
            definition = validate_inventory(inventory)
            inventory_status = "configured"
        except (HomeAssistantError, TypeError):
            inventory_status = "invalid_needs_review"
    radiators = {row["physical_id"]: Radiator(**row)
                 for row in definition["radiators"]}
    groups = definition["room_groups"]
    alias_groups: dict[str, set[str]] = {}
    for key, group in groups.items():
        for alias in group["aliases"]:
            alias_groups.setdefault(normalize_name(alias), set()).add(key)

    def room_group(name: str) -> str | None:
        candidates = alias_groups.get(normalize_name(name), set())
        return next(iter(candidates)) if len(candidates) == 1 else None

    matched = [
        assignments.get(str(z["id"])) if str(z["id"]) in assignments
        else room_group(str(z.get("name", "")))
        for z in zones
    ]
    matched = [group if isinstance(group, str) and group in groups else None
               for group in matched]
    counts = Counter(group for group in matched if group is not None)
    output: list[dict[str, Any]] = []
    mapped_rated_w = 0
    for zone, group in zip(zones, matched, strict=True):
        name = str(zone.get("name", ""))
        zid = str(zone["id"])
        physical = [radiators[pid] for pid in groups[group]["radiator_ids"]] if group else []
        ambiguous = group is not None and counts[group] != 1
        if ambiguous:
            physical = []
        rated_w = sum(row.rated_output_w for row in physical)
        valve_count = _room_valve_count(zone)
        expected = len(physical) if physical else None
        status = (
            "ambiguous_multiple_tado_zones" if ambiguous
            else "unmatched_needs_room_mapping" if not physical
            else "valve_count_mismatch_review" if valve_count is not None and valve_count != expected
            else "matched"
        )
        overridden = overrides.get(zid)
        try:
            manual_kw = (
                float(overridden) if type(overridden) in (int, float)
                and math.isfinite(overridden) and overridden > 0 else None
            )
        except (OverflowError, ValueError):
            manual_kw = None
        default_kw = round(rated_w / 1000, 3) if status == "matched" else None
        effective_kw = manual_kw if manual_kw is not None else default_kw
        output.append({
            "room_id": int(zone["id"]), "room": name,
            "status": status, "source": "manual_override" if manual_kw is not None else (
                "installed_radiator_inventory" if default_kw is not None else "unset"),
            "room_group": group,
            "room_mapping": "manual_room_assignment" if zid in assignments
                            else "name_match" if group else "unmatched",
            "radiator_ids": [row.physical_id for row in physical],
            "radiators": [{"id": row.physical_id,
                           "series": row.series, "type": row.radiator_type,
                           "height_mm": row.height_mm, "length_mm": row.length_mm,
                           "rated_w": row.rated_output_w}
                          for row in physical],
            "rated_w": rated_w if physical else None,
            "capacity_kw": effective_kw,
            "manual_override_kw": manual_kw,
            "expected_radiators": expected,
            "tado_radiator_valves": valve_count,
        })
        if default_kw is not None:
            mapped_rated_w += rated_w
    return {
        "rating": definition["rating"],
        "total_inventory_w": sum(row.rated_output_w for row in radiators.values()),
        "physical_radiators": len(radiators),
        "radiator_rooms": len(groups),
        "matched_rated_w": mapped_rated_w,
        "matched_rooms": sum(row["capacity_kw"] is not None for row in output),
        "inventory_status": inventory_status,
        "available_room_groups": list(groups),
        "rooms": output,
        "note": "Physical radiator identifiers are not tado room identifiers. "
                "Nominal EN442 outputs are relative allocation weights, not measured heat. "
                "Unknown rooms require private inventory or explicit capacity settings.",
    }


def require_valid_capacities(
    zones: list[dict[str, Any]],
    overrides: dict[str, Any] | None = None,
    assignments: dict[str, str] | None = None,
    *,
    inventory: dict[str, Any] | None = None,
) -> dict[str, float]:
    """Never replace an unknown radiator with a fabricated weight."""
    report = radiator_capacity_report(zones, overrides, assignments, inventory=inventory)
    missing = [row["room"] for row in report["rooms"] if row["capacity_kw"] is None]
    if missing:
        raise HomeAssistantError(
            "Radiator rated output needs review for: " + ", ".join(missing)
            + ". Restore the private inventory snapshot or set the per-room number entities."
        )
    return {str(row["room_id"]): row["capacity_kw"] for row in report["rooms"]}
