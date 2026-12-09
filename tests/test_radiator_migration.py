"""Synthetic preservation/import tests: no cloud, equipment or Recorder calls."""

import asyncio
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest

from radiator_fixtures import definition, legacy_source

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "_private_radiator_regressions"
pkg = ModuleType(PACKAGE)
pkg.__path__ = [str(ROOT / "custom_components/tado")]
sys.modules[PACKAGE] = pkg
errors = sys.modules.setdefault("homeassistant.exceptions", ModuleType("homeassistant.exceptions"))
if not hasattr(errors, "HomeAssistantError"):
    errors.HomeAssistantError = type("HomeAssistantError", (Exception,), {})


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


model = load(PACKAGE + ".radiator_inventory", ROOT / "custom_components/tado/radiator_inventory.py")
migration = load(PACKAGE + ".radiator_migration", ROOT / "custom_components/tado/radiator_migration.py")
preserver = load("_radiator_preserver_test", ROOT / "tools/preserve_radiator_inventory.py")


class Entries:
    def __init__(self):
        self.updates = []

    def async_update_entry(self, entry, *, options):
        self.updates.append(deepcopy(options))
        entry.options = options


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.entry = SimpleNamespace(
            entry_id="synthetic-entry-alpha",
            options={"x_capacity_kw": {"1001": 2.75},
                     "x_radiator_room_mapping": {"1001": "sample_alpha"},
                     "other_option": "keep"},
        )
        self.updates = Entries()

        async def executor(fn, *args):
            return fn(*args)

        self.hass = SimpleNamespace(
            config=SimpleNamespace(path=lambda name: str(self.root / name)),
            config_entries=self.updates, async_add_executor_job=executor,
        )

    def save(self, data=None):
        data = data if data is not None else {
            "schema_version": 1, "saved_at": "2026-01-02T03:04:05+00:00",
            "source": {"integration_version": "2026.1.1",
                       "radiator_module_sha256": "a" * 64},
            "entries": {self.entry.entry_id: {
                "inventory": definition(),
                "capacity_overrides_backup": {"1001": 1.0},
                "room_assignments_backup": {},
            }},
        }
        path = self.root / migration.MIGRATION_FILE
        path.write_text(json.dumps(data))
        return path

    def test_import_keeps_latest_overrides_assignments_and_other_options(self):
        self.save()
        before = deepcopy(self.entry.options)
        result = asyncio.run(migration.async_import_private_inventory(self.hass, self.entry))
        self.assertEqual(result["status"], "imported_privately")
        for key, value in before.items():
            self.assertEqual(self.entry.options[key], value)
        private = self.entry.options[model.INVENTORY_OPTION]
        self.assertEqual(private["radiators"], definition()["radiators"])
        self.assertEqual(private["room_groups"], definition()["room_groups"])
        self.assertEqual(private["provenance"]["kind"], "local_legacy_snapshot")
        self.assertNotIn("effective_from", private)
        self.assertFalse(result["controls_changed"])
        self.assertFalse(result["statistics_modified"])

    def test_restart_is_idempotent_even_if_snapshot_is_unavailable(self):
        path = self.save()
        asyncio.run(migration.async_import_private_inventory(self.hass, self.entry))
        before = deepcopy(self.entry.options)
        path.unlink()

        async def forbidden(*args):
            raise AssertionError("Private options should avoid snapshot IO on restart")

        self.hass.async_add_executor_job = forbidden
        result = asyncio.run(migration.async_import_private_inventory(self.hass, self.entry))
        self.assertEqual(result["status"], "already_private")
        self.assertEqual(self.entry.options, before)
        self.assertEqual(len(self.updates.updates), 1)

    def test_no_snapshot_preserves_options(self):
        before = deepcopy(self.entry.options)
        result = asyncio.run(migration.async_import_private_inventory(self.hass, self.entry))
        self.assertEqual(result["status"], "no_private_snapshot")
        self.assertEqual(self.entry.options, before)
        self.assertEqual(self.updates.updates, [])

    def test_different_entry_cannot_import_another_inventory(self):
        self.save()
        self.entry.entry_id = "synthetic-entry-beta"
        result = asyncio.run(migration.async_import_private_inventory(self.hass, self.entry))
        self.assertEqual(result["status"], "no_snapshot_for_this_entry")
        self.assertNotIn(model.INVENTORY_OPTION, self.entry.options)

    def test_malformed_snapshot_does_not_break_normal_setup_or_change_options(self):
        for contents in ("not json", "[]", '{"schema_version":true,"entries":{}}'):
            with self.subTest(contents=contents):
                (self.root / migration.MIGRATION_FILE).write_text(contents)
                before = deepcopy(self.entry.options)
                result = asyncio.run(migration.async_import_private_inventory(self.hass, self.entry))
                self.assertEqual(result["status"], "private_snapshot_needs_review")
                self.assertEqual(self.entry.options, before)
        self.assertEqual(self.updates.updates, [])

    def test_invalid_existing_private_data_is_not_overwritten(self):
        self.save()
        self.entry.options[model.INVENTORY_OPTION] = {"schema_version": 999}
        result = asyncio.run(migration.async_import_private_inventory(self.hass, self.entry))
        self.assertEqual(result["status"], "invalid_private_inventory_needs_review")
        self.assertEqual(self.updates.updates, [])

    def test_options_changed_during_io_are_retained(self):
        self.save()

        async def executor(fn, *args):
            result = fn(*args)
            self.entry.options = {**self.entry.options, "other_option": "new",
                                  "x_capacity_kw": {"1001": 3.125}}
            return result

        self.hass.async_add_executor_job = executor
        asyncio.run(migration.async_import_private_inventory(self.hass, self.entry))
        self.assertEqual(self.entry.options["x_capacity_kw"], {"1001": 3.125})
        self.assertEqual(self.entry.options["other_option"], "new")

    def test_existing_private_data_wins_concurrent_import(self):
        self.save()
        private = definition()
        private["radiators"][0]["rated_output_w"] = 975

        async def executor(fn, *args):
            result = fn(*args)
            self.entry.options = {**self.entry.options, model.INVENTORY_OPTION: private}
            return result

        self.hass.async_add_executor_job = executor
        result = asyncio.run(migration.async_import_private_inventory(self.hass, self.entry))
        self.assertEqual(result["status"], "already_private")
        self.assertEqual(self.entry.options[model.INVENTORY_OPTION], private)
        self.assertEqual(self.updates.updates, [])


class PreservationTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        (self.root / ".storage").mkdir()
        component = self.root / "custom_components/tado"
        component.mkdir(parents=True)
        self.legacy = component / "radiator_inventory.py"
        self.legacy.write_text(legacy_source())
        (component / "manifest.json").write_text(json.dumps(
            {"domain": "tado", "version": "2026.1.1"}))
        self.entries = self.root / ".storage/core.config_entries"
        self.entries.write_text(json.dumps({"data": {"entries": [
            {"domain": "tado", "entry_id": "synthetic-entry-alpha",
             "data": {"refresh_token": "SYNTHETIC_DO_NOT_EXPORT"},
             "options": {"x_capacity_kw": {"1001": 2.75},
                         "x_radiator_room_mapping": {"1001": "sample_alpha"},
                         "unrelated_private_option": "SYNTHETIC_DO_NOT_EXPORT"}},
            {"domain": "other", "entry_id": "unrelated",
             "data": {"password": "SYNTHETIC_DO_NOT_EXPORT"}},
        ]}}))
        self.output = self.root / preserver.FILENAME

    def test_preserve_is_private_scoped_and_leaves_existing_configuration_untouched(self):
        original_entries = self.entries.read_bytes()
        original_legacy = self.legacy.read_bytes()
        result = preserver.preserve(self.root)
        self.assertEqual(result["status"], "saved_privately")
        self.assertEqual(self.output.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.entries.read_bytes(), original_entries)
        self.assertEqual(self.legacy.read_bytes(), original_legacy)
        saved = self.output.read_text()
        self.assertNotIn("SYNTHETIC_DO_NOT_EXPORT", saved)
        data = json.loads(saved)
        self.assertEqual(set(data["entries"]), {"synthetic-entry-alpha"})
        stored = data["entries"]["synthetic-entry-alpha"]
        self.assertEqual(stored["inventory"], definition())
        self.assertEqual(stored["capacity_overrides_backup"], {"1001": 2.75})
        self.assertEqual(stored["room_assignments_backup"], {"1001": "sample_alpha"})
        self.assertEqual(model.validate_inventory(stored["inventory"]), definition())
        self.assertNotIn("sample_alpha", json.dumps(result))
        self.assertNotIn("synthetic-entry-alpha", json.dumps(result))

    def test_preview_writes_nothing(self):
        result = preserver.preserve(self.root, dry_run=True)
        self.assertEqual(result["status"], "preview_only")
        self.assertFalse(self.output.exists())

    def test_repeat_never_overwrites_snapshot(self):
        preserver.preserve(self.root)
        original = self.output.read_bytes()
        result = preserver.preserve(self.root)
        self.assertEqual(result["status"], "already_saved")
        self.assertEqual(self.output.read_bytes(), original)

    def test_saved_copy_can_be_verified_after_legacy_source_is_replaced(self):
        preserver.preserve(self.root)
        original = self.output.read_bytes()
        self.legacy.write_text('"""New generic module, no household constants."""\n')
        self.assertEqual(preserver.preserve(self.root)["status"], "already_saved")
        self.assertEqual(self.output.read_bytes(), original)

    def test_corrupt_existing_snapshot_is_not_overwritten(self):
        self.output.write_text('{"schema_version":1,"entries":{},"source":{}}')
        self.output.chmod(0o600)
        before = self.output.read_bytes()
        with self.assertRaises(preserver.PreservationError):
            preserver.preserve(self.root)
        self.assertEqual(self.output.read_bytes(), before)

    def test_existing_invalid_radiator_values_are_rejected(self):
        preserver.preserve(self.root)
        data = json.loads(self.output.read_text())
        data["entries"]["synthetic-entry-alpha"]["inventory"]["radiators"][0]["rated_output_w"] = -1
        self.output.write_text(json.dumps(data))
        with self.assertRaises(preserver.PreservationError):
            preserver.preserve(self.root)

    def test_world_readable_existing_snapshot_is_not_reported_ready(self):
        preserver.preserve(self.root)
        self.output.chmod(0o644)
        with self.assertRaises(preserver.PreservationError):
            preserver.preserve(self.root)

    def test_existing_invalid_provenance_cannot_be_reported_ready(self):
        preserver.preserve(self.root)
        original = json.loads(self.output.read_text())
        for key, value in (("saved_at", "not-a-date"),
                           ("saved_at", "2026-01-02T03:04:05"),
                           ("source", {})):
            data = deepcopy(original)
            data[key] = value
            self.output.write_text(json.dumps(data))
            with self.subTest(key=key, value=value):
                with self.assertRaises(preserver.PreservationError):
                    preserver.preserve(self.root)
                with self.assertRaises((ValueError, model.HomeAssistantError)):
                    migration.read_private_snapshot(self.output, "synthetic-entry-alpha")

    def test_invalid_entry_options_fail_without_creating_snapshot(self):
        data = json.loads(self.entries.read_text())
        data["data"]["entries"][0]["options"] = None
        self.entries.write_text(json.dumps(data))
        with self.assertRaises(preserver.PreservationError):
            preserver.preserve(self.root)
        self.assertFalse(self.output.exists())

    def test_symlink_output_is_refused(self):
        target = self.root / "target"
        target.write_text("unchanged")
        self.output.symlink_to(target)
        with self.assertRaises(preserver.PreservationError):
            preserver.preserve(self.root)
        self.assertEqual(target.read_text(), "unchanged")

    def test_legacy_source_is_data_not_executed(self):
        self.legacy.write_text("raise RuntimeError('MUST_NOT_EXECUTE')\n" + legacy_source())
        result = preserver.preserve(self.root)
        self.assertEqual(result["status"], "saved_privately")

    def test_nonliteral_expression_cannot_execute(self):
        source = legacy_source().replace("'sample-a'", "__import__('os').getcwd()", 1)
        self.legacy.write_text(source)
        with self.assertRaises((ValueError, preserver.PreservationError)):
            preserver.preserve(self.root)
        self.assertFalse(self.output.exists())

    def test_missing_legacy_after_upgrade_requires_saved_copy(self):
        self.legacy.write_text('"""No legacy inventory."""\n')
        with self.assertRaises(preserver.PreservationError):
            preserver.preserve(self.root)
        self.assertFalse(self.output.exists())

    def test_snapshot_import_round_trip_retains_overrides(self):
        preserver.preserve(self.root)
        entries = Entries()
        entry = SimpleNamespace(entry_id="synthetic-entry-alpha",
                                options={"x_capacity_kw": {"1001": 3.0}})

        async def executor(fn, *args):
            return fn(*args)

        hass = SimpleNamespace(
            config=SimpleNamespace(path=lambda name: str(self.root / name)),
            config_entries=entries, async_add_executor_job=executor,
        )
        result = asyncio.run(migration.async_import_private_inventory(hass, entry))
        self.assertEqual(result["status"], "imported_privately")
        self.assertEqual(entry.options["x_capacity_kw"], {"1001": 3.0})
        self.assertEqual(entry.options[model.INVENTORY_OPTION]["radiators"],
                         definition()["radiators"])


if __name__ == "__main__":
    unittest.main()
