"""Import a locally preserved inventory without touching controls or Recorder."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import re
from typing import Any

from homeassistant.exceptions import HomeAssistantError

from .radiator_inventory import INVENTORY_OPTION, validate_inventory

_LOGGER = logging.getLogger(__name__)
MIGRATION_FILE = "tado_radiator_inventory.json"
MAX_SNAPSHOT_BYTES = 1_048_576


def read_private_snapshot(path: Path, entry_id: str) -> dict[str, Any] | None:
    """Read only the matching entry's bounded, local migration data."""
    with path.open("rb") as stream:
        raw = stream.read(MAX_SNAPSHOT_BYTES + 1)
    if len(raw) > MAX_SNAPSHOT_BYTES:
        raise HomeAssistantError("Private radiator snapshot is too large")
    data = json.loads(raw)
    if (not isinstance(data, dict) or type(data.get("schema_version")) is not int
            or data["schema_version"] != 1):
        raise HomeAssistantError("Unsupported private radiator snapshot")
    entries = data.get("entries")
    if not isinstance(entries, dict):
        raise HomeAssistantError("Invalid private radiator entry mapping")
    saved = entries.get(entry_id)
    if saved is None:
        return None
    if not isinstance(saved, dict):
        raise HomeAssistantError("Invalid private radiator entry")
    inventory = validate_inventory(saved.get("inventory"))
    source = data.get("source", {})
    if not isinstance(source, dict):
        raise HomeAssistantError("Invalid private radiator source")
    version = source.get("integration_version")
    digest = source.get("radiator_module_sha256")
    saved_at = data.get("saved_at")
    if (not isinstance(version, str) or not version or len(version) > 100
            or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)
            or not isinstance(saved_at, str) or len(saved_at) > 100):
        raise HomeAssistantError("Invalid private radiator provenance")
    saved_time = datetime.fromisoformat(saved_at)
    if saved_time.utcoffset() is None:
        raise HomeAssistantError("Private radiator timestamp requires a UTC offset")
    inventory["provenance"] = {
        "kind": "local_legacy_snapshot",
        "saved_at": saved_at,
        "imported_at": datetime.now(timezone.utc).isoformat(),
        "source_version": version,
        "source_sha256": digest,
    }
    return validate_inventory(inventory)


async def async_import_private_inventory(hass, entry) -> dict[str, Any]:
    """Copy a validated snapshot once, preserving all latest entry options."""
    if INVENTORY_OPTION in entry.options:
        try:
            validate_inventory(entry.options[INVENTORY_OPTION])
        except (HomeAssistantError, TypeError):
            return {"status": "invalid_private_inventory_needs_review"}
        return {"status": "already_private"}
    path = Path(hass.config.path(MIGRATION_FILE))
    try:
        inventory = await hass.async_add_executor_job(
            read_private_snapshot, path, entry.entry_id
        )
    except FileNotFoundError:
        return {"status": "no_private_snapshot"}
    except (OSError, ValueError, TypeError, HomeAssistantError):
        _LOGGER.warning(
            "Private radiator snapshot could not be imported; existing explicit "
            "capacities are retained. Preserve or restore the local snapshot "
            "before configuring optional heating allocation."
        )
        return {"status": "private_snapshot_needs_review"}
    if inventory is None:
        return {"status": "no_snapshot_for_this_entry"}
    # Another options edit may have completed during the filesystem read.
    if INVENTORY_OPTION in entry.options:
        try:
            validate_inventory(entry.options[INVENTORY_OPTION])
        except (HomeAssistantError, TypeError):
            return {"status": "invalid_private_inventory_needs_review"}
        return {"status": "already_private"}
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, INVENTORY_OPTION: inventory}
    )
    return {
        "status": "imported_privately",
        "physical_radiators": len(inventory["radiators"]),
        "radiator_rooms": len(inventory["room_groups"]),
        "existing_overrides_preserved": True,
        "controls_changed": False,
        "statistics_modified": False,
    }
