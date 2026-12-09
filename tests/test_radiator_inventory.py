"""Public synthetic checks of private physical inventory and stable room weights."""

import importlib.util
from pathlib import Path
import sys
from types import ModuleType
import unittest

from radiator_fixtures import definition, zone, zones

errors = sys.modules.setdefault("homeassistant.exceptions", ModuleType("homeassistant.exceptions"))
if not hasattr(errors, "HomeAssistantError"):
    errors.HomeAssistantError = type("HomeAssistantError", (Exception,), {})

SOURCE = Path(__file__).resolve().parents[1] / "custom_components/tado/radiator_inventory.py"
spec = importlib.util.spec_from_file_location("radiator_inventory_test", SOURCE)
inventory = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = inventory
spec.loader.exec_module(inventory)


class RadiatorInventoryTests(unittest.TestCase):
    def report(self, rooms=None, overrides=None, assignments=None, data=None):
        return inventory.radiator_capacity_report(
            zones() if rooms is None else rooms, overrides, assignments,
            inventory=definition() if data is None else data,
        )

    def test_generic_module_contains_no_household_default(self):
        report = inventory.radiator_capacity_report(zones())
        self.assertEqual(report["inventory_status"], "not_configured")
        self.assertEqual(report["physical_radiators"], 0)
        self.assertEqual([row["capacity_kw"] for row in report["rooms"]], [None, None])
        self.assertFalse(hasattr(inventory, "RADIATORS"))
        with self.assertRaisesRegex(Exception, "needs review"):
            inventory.require_valid_capacities(zones())

    def test_private_inventory_preserves_physical_group_totals(self):
        report = self.report()
        self.assertEqual(report["physical_radiators"], 3)
        self.assertEqual(report["radiator_rooms"], 2)
        self.assertEqual(report["total_inventory_w"], 3500)
        self.assertEqual(report["matched_rated_w"], 3500)
        self.assertEqual([row["capacity_kw"] for row in report["rooms"]], [2.0, 1.5])
        self.assertEqual(report["rooms"][0]["radiator_ids"], ["sample-a", "sample-b"])
        self.assertEqual(report["rooms"][0]["room_id"], 1001)
        self.assertEqual(report["rooms"][0]["tado_radiator_valves"], 2)
        self.assertEqual(
            inventory.require_valid_capacities(zones(), inventory=definition()),
            {"1001": 2.0, "1002": 1.5},
        )

    def test_manual_capacity_preserves_precedence_and_physical_metadata(self):
        report = self.report(overrides={"1001": 2.75})
        self.assertEqual(report["rooms"][0]["capacity_kw"], 2.75)
        self.assertEqual(report["rooms"][0]["rated_w"], 2000)
        self.assertEqual(report["rooms"][0]["source"], "manual_override")

    def test_complete_existing_overrides_work_without_inventory(self):
        capacities = inventory.require_valid_capacities(
            zones(), {"1001": 2.75, "1002": 1.25}
        )
        self.assertEqual(capacities, {"1001": 2.75, "1002": 1.25})

    def test_manual_assignment_uses_real_zone_id(self):
        report = self.report(
            rooms=[zone(4001, "Unrecognized", 2), zone(4002, "Elsewhere")],
            assignments={"4001": "sample_alpha", "4002": "sample_beta"},
        )
        self.assertEqual([row["capacity_kw"] for row in report["rooms"]], [2.0, 1.5])
        self.assertEqual(report["rooms"][0]["room_mapping"], "manual_room_assignment")

    def test_duplicate_room_claim_never_double_allocates_inventory(self):
        report = self.report(rooms=[zone(1001, "Example Beta"), zone(1002, "Example Beta")])
        self.assertEqual([row["status"] for row in report["rooms"]],
                         ["ambiguous_multiple_tado_zones"] * 2)
        self.assertEqual([row["capacity_kw"] for row in report["rooms"]], [None, None])

    def test_ambiguous_alias_is_not_guessed(self):
        data = definition()
        for group in data["room_groups"].values():
            group["aliases"].append("Shared")
        report = self.report(rooms=[zone(1001, "Shared")], data=data)
        self.assertIsNone(report["rooms"][0]["capacity_kw"])

    def test_valve_count_mismatch_requires_review(self):
        report = self.report(rooms=[zone(1001, "Example Alpha", 1)])
        self.assertEqual(report["rooms"][0]["status"], "valve_count_mismatch_review")
        self.assertIsNone(report["rooms"][0]["capacity_kw"])
        manual = self.report(rooms=[zone(1001, "Example Alpha", 1)],
                             overrides={"1001": 2.5})
        self.assertEqual(manual["rooms"][0]["capacity_kw"], 2.5)

    def test_unknown_room_never_receives_one_kw(self):
        report = self.report(rooms=[zone(1001, "Unknown")])
        self.assertIsNone(report["rooms"][0]["capacity_kw"])
        with self.assertRaisesRegex(Exception, "needs review"):
            inventory.require_valid_capacities(
                [zone(1001, "Unknown")], inventory=definition()
            )

    def test_invalid_manual_values_do_not_override_inventory(self):
        for value in (True, False, float("nan"), float("inf"), -1, 0, "2"):
            with self.subTest(value=value):
                self.assertEqual(self.report(overrides={"1001": value})["rooms"][0]["capacity_kw"], 2.0)

    def test_validation_copies_input(self):
        data = definition()
        normalized = inventory.validate_inventory(data)
        normalized["room_groups"]["sample_alpha"]["radiator_ids"].clear()
        self.assertEqual(len(data["room_groups"]["sample_alpha"]["radiator_ids"]), 2)

    def test_invalid_private_definitions_fail_closed(self):
        cases = []
        data = definition(); data["schema_version"] = True; cases.append(data)
        data = definition(); data["radiators"][0]["rated_output_w"] = True; cases.append(data)
        data = definition(); data["radiators"][0]["rated_output_w"] = -1; cases.append(data)
        data = definition(); data["radiators"].append(data["radiators"][0]); cases.append(data)
        data = definition(); data["room_groups"]["sample_beta"]["radiator_ids"] = ["missing"]; cases.append(data)
        data = definition(); data["room_groups"]["sample_beta"]["radiator_ids"] = ["sample-a"]; cases.append(data)
        data = definition(); data["room_groups"]["sample_beta"]["radiator_ids"] = [{}]; cases.append(data)
        for data in cases:
            with self.subTest(data=data):
                with self.assertRaises(inventory.HomeAssistantError):
                    inventory.validate_inventory(data)
                report = self.report(data=data)
                self.assertEqual(report["inventory_status"], "invalid_needs_review")
                self.assertEqual([row["capacity_kw"] for row in report["rooms"]], [None, None])


if __name__ == "__main__":
    unittest.main()
