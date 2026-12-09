"""Preserve an installed legacy radiator model locally BEFORE a HACS upgrade.

Uses only the Python standard library. Reads the old source as literal AST data,
not executable Python, and only tado entry identifiers / capacity-option backups
from core.config_entries. Writes one private, non-overwriting snapshot. No HTTP,
Home Assistant service, equipment or Recorder calls; never prints household data.
"""

from __future__ import annotations

import argparse
import ast
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile

FILENAME = "tado_radiator_inventory.json"
FIELDS = ("physical_id", "floor", "room", "series", "radiator_type",
          "height_mm", "length_mm", "rated_output_w")
LIMIT = 1_048_576


class PreservationError(Exception):
    """A safe, non-sensitive preservation failure."""


def _validate_definition(data):
    """Check the portable schema without depending on Home Assistant imports."""
    if (not isinstance(data, dict) or type(data.get("schema_version")) is not int
            or data["schema_version"] != 1):
        raise PreservationError("Unsupported private inventory schema")
    rows = data.get("radiators")
    groups = data.get("room_groups")
    if (not isinstance(rows, list) or not 1 <= len(rows) <= 200
            or not isinstance(groups, dict) or not 1 <= len(groups) <= 100):
        raise PreservationError("Invalid private inventory shape")
    identities = set()
    for row in rows:
        if not isinstance(row, dict):
            raise PreservationError("Invalid private radiator row")
        for key in FIELDS[:5]:
            value = row.get(key, "")
            if not isinstance(value, str) or len(value) > 500:
                raise PreservationError("Invalid private radiator text")
        identity = row.get("physical_id")
        if not identity or identity in identities:
            raise PreservationError("Duplicate or missing radiator identifier")
        identities.add(identity)
        if any(type(row.get(key)) is not int or not 0 < row[key] <= 1_000_000
               for key in FIELDS[5:]):
            raise PreservationError("Invalid private radiator dimensions or output")
    claimed = set()
    for key, group in groups.items():
        if not isinstance(key, str) or not key or len(key) > 500 or not isinstance(group, dict):
            raise PreservationError("Invalid private group")
        ids = group.get("radiator_ids")
        names = group.get("aliases", [])
        if (not isinstance(ids, list) or not ids
                or any(not isinstance(pid, str) or pid not in identities for pid in ids)
                or len(ids) != len(set(ids)) or claimed.intersection(ids)
                or not isinstance(names, list) or len(names) > 100
                or any(not isinstance(n, str) or not n or len(n) > 500 for n in names)):
            raise PreservationError("Invalid private group references or aliases")
        claimed.update(ids)
    rating = data.get("rating")
    sources = data.get("sources", [])
    if (not isinstance(rating, str) or not rating or len(rating) > 500
            or not isinstance(sources, list) or len(sources) > 20
            or any(not isinstance(s, str) or not s or len(s) > 500 for s in sources)):
        raise PreservationError("Invalid private inventory references")
    provenance = data.get("provenance")
    if provenance is not None:
        if not isinstance(provenance, dict):
            raise PreservationError("Invalid private inventory provenance")
        for key in ("kind", "saved_at", "imported_at", "source_version", "source_sha256"):
            if key in provenance and (not isinstance(provenance[key], str)
                                      or not provenance[key] or len(provenance[key]) > 500):
                raise PreservationError("Invalid private inventory provenance")


def _read_json(path: Path):
    with path.open("rb") as stream:
        raw = stream.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise PreservationError("Input file exceeds the supported size")
    return json.loads(raw)


def extract_legacy_inventory(source: str) -> dict:
    """Extract the old literal definition without importing or executing it."""
    tree = ast.parse(source)
    assignments = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    assignments[target.id] = node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            assignments[node.target.id] = node.value
    radiators_node = assignments.get("RADIATORS")
    if not isinstance(radiators_node, (ast.List, ast.Tuple)) or not radiators_node.elts:
        raise PreservationError(
            "No legacy inventory remains in the installed source; "
            "use the saved snapshot or restore the pre-upgrade backup"
        )
    rows = []
    identities = set()
    for node in radiators_node.elts:
        if (not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name)
                or node.func.id != "Radiator" or node.keywords
                or len(node.args) != len(FIELDS)):
            raise PreservationError("Legacy radiator definition is not literal data")
        values = [ast.literal_eval(arg) for arg in node.args]
        row = dict(zip(FIELDS, values, strict=True))
        if (any(not isinstance(row[key], str) for key in FIELDS[:5])
                or any(type(row[key]) is not int or row[key] <= 0 for key in FIELDS[5:])
                or not row["physical_id"] or row["physical_id"] in identities):
            raise PreservationError("Invalid legacy physical radiator data")
        identities.add(row["physical_id"])
        rows.append(row)
    if len(rows) > 200:
        raise PreservationError("Legacy inventory exceeds supported size")
    groups = ast.literal_eval(assignments["GROUP_PHYSICAL_IDS"])
    aliases = ast.literal_eval(assignments["ALIASES"])
    if not isinstance(groups, dict) or not groups or not isinstance(aliases, dict):
        raise PreservationError("Invalid legacy room-group data")
    normalized_groups = {}
    claimed = set()
    for key, ids in groups.items():
        names = aliases.get(key, [])
        if (not isinstance(key, str) or not key or not isinstance(ids, (list, tuple))
                or not ids or any(not isinstance(pid, str) or pid not in identities for pid in ids)
                or len(ids) != len(set(ids)) or claimed.intersection(ids)
                or not isinstance(names, (list, tuple))
                or any(not isinstance(name, str) or not name for name in names)):
            raise PreservationError("Invalid legacy group references or aliases")
        claimed.update(ids)
        normalized_groups[key] = {"radiator_ids": list(ids), "aliases": list(names)}
    rating = ast.literal_eval(assignments["RATING"])
    sources = []
    for key in ("DESCO_SOURCE", "BRUGMAN_SOURCE"):
        if key in assignments:
            value = ast.literal_eval(assignments[key])
            if not isinstance(value, str):
                raise PreservationError("Invalid legacy source reference")
            sources.append(value)
    result = {"schema_version": 1, "rating": rating, "radiators": rows,
              "room_groups": normalized_groups, "sources": sources}
    _validate_definition(result)
    return result


def _verify_saved(data: dict, entry_ids: list[str]) -> dict:
    if (not isinstance(data, dict) or type(data.get("schema_version")) is not int
            or data["schema_version"] != 1
            or not isinstance(data.get("entries"), dict)
            or not isinstance(data.get("source"), dict)):
        raise PreservationError("Existing snapshot is invalid; it was not overwritten")
    source = data["source"]
    version = source.get("integration_version")
    digest = source.get("radiator_module_sha256")
    saved_at = data.get("saved_at")
    if (not isinstance(version, str) or not version or len(version) > 100
            or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)
            or not isinstance(saved_at, str) or len(saved_at) > 100):
        raise PreservationError("Existing snapshot provenance is invalid")
    try:
        saved_time = datetime.fromisoformat(saved_at)
    except ValueError as err:
        raise PreservationError("Existing snapshot timestamp is invalid") from err
    if saved_time.utcoffset() is None:
        raise PreservationError("Existing snapshot timestamp requires a UTC offset")
    if any(entry_id not in data["entries"] for entry_id in entry_ids):
        raise PreservationError(
            "Existing snapshot does not cover all current tado entries; "
            "back it up and review before replacing it"
        )
    counts = []
    for entry_id in entry_ids:
        saved = data["entries"][entry_id]
        inventory = saved.get("inventory") if isinstance(saved, dict) else None
        _validate_definition(inventory)
        counts.append((len(inventory["radiators"]), len(inventory["room_groups"])))
    return {"status": "already_saved", "entries": len(entry_ids),
            "physical_radiators_per_entry": [c[0] for c in counts],
            "room_groups_per_entry": [c[1] for c in counts]}


def preserve(config_dir: Path, *, dry_run: bool = False) -> dict:
    config_dir = Path(config_dir)
    entries_path = config_dir / ".storage" / "core.config_entries"
    entries_data = _read_json(entries_path)
    if not isinstance(entries_data, dict) or not isinstance(entries_data.get("data"), dict):
        raise PreservationError("Invalid config-entry storage")
    entries = entries_data.get("data", {}).get("entries", [])
    if not isinstance(entries, list):
        raise PreservationError("Invalid config-entry list")
    tado = [entry for entry in entries if isinstance(entry, dict)
            and entry.get("domain") == "tado"]
    if (not tado or any(not isinstance(entry.get("entry_id"), str)
                        or not entry["entry_id"] for entry in tado)):
        raise PreservationError("No valid installed tado config entries found")
    entry_ids = [entry["entry_id"] for entry in tado]
    if len(set(entry_ids)) != len(entry_ids):
        raise PreservationError("Duplicate tado config entries")
    if any(not isinstance(entry.get("options", {}), dict) for entry in tado):
        raise PreservationError("Invalid tado entry options; no snapshot was written")
    output = config_dir / FILENAME
    if output.is_symlink():
        raise PreservationError("Snapshot path is a symlink; it was not changed")
    if output.exists():
        if not output.is_file() or output.stat().st_mode & 0o077:
            raise PreservationError("Existing snapshot is not a private regular file")
        result = _verify_saved(_read_json(output), entry_ids)
        result["snapshot_sha256"] = hashlib.sha256(output.read_bytes()).hexdigest()
        result["private_file_mode"] = oct(output.stat().st_mode & 0o777)
        return result
    component = config_dir / "custom_components" / "tado"
    source = (component / "radiator_inventory.py").read_bytes()
    if len(source) > LIMIT:
        raise PreservationError("Installed radiator source exceeds supported size")
    inventory = extract_legacy_inventory(source.decode("utf-8"))
    manifest = _read_json(component / "manifest.json")
    if (not isinstance(manifest, dict) or manifest.get("domain") != "tado"
            or not isinstance(manifest.get("version"), str)):
        raise PreservationError("Invalid installed tado manifest")
    data = {
        "schema_version": 1, "saved_at": datetime.now(timezone.utc).isoformat(),
        "source": {"integration_version": manifest["version"],
                   "radiator_module_sha256": hashlib.sha256(source).hexdigest()},
        "entries": {
            entry["entry_id"]: {
                "inventory": inventory,
                # Backups only: runtime import retains the latest HA options.
                "capacity_overrides_backup": entry.get("options", {}).get("x_capacity_kw", {}),
                "room_assignments_backup": entry.get("options", {}).get("x_radiator_room_mapping", {}),
            }
            for entry in tado
        },
    }
    payload = (json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()
    if len(payload) > LIMIT:
        raise PreservationError("Generated snapshot exceeds supported size")
    result = {
        "status": "preview_only" if dry_run else "saved_privately",
        "entries": len(tado), "physical_radiators_per_entry": [len(inventory["radiators"])] * len(tado),
        "room_groups_per_entry": [len(inventory["room_groups"])] * len(tado),
        "source_version": manifest["version"],
        "snapshot_sha256": hashlib.sha256(payload).hexdigest(),
        "private_file_mode": "0o600",
        "config_entries_modified": False, "statistics_modified": False,
        "equipment_settings_changed": False,
    }
    if dry_run:
        return result
    descriptor, temporary = tempfile.mkstemp(prefix=".tado-radiators-", dir=config_dir)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            os.fchmod(stream.fileno(), 0o600)
            if hasattr(os, "geteuid") and os.geteuid() == 0:
                owner = entries_path.stat()
                os.fchown(stream.fileno(), owner.st_uid, owner.st_gid)
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        # Atomic publication without replacing any existing snapshot, even on a race.
        os.link(temporary, output)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config-dir", type=Path, default=Path("/config"))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    try:
        result = preserve(args.config_dir, dry_run=args.dry_run)
    except (OSError, ValueError, TypeError, KeyError, SyntaxError, PreservationError):
        # Do not echo exception source lines, config-entry data or filesystem contents.
        print(json.dumps({"status": "preservation_failed",
                          "message": "No existing snapshot, HA configuration, or history was overwritten. "
                                     "Check the installed legacy files and private snapshot before upgrading."}))
        raise SystemExit(1) from None
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
