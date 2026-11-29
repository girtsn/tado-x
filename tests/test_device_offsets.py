"""Offline regression for explicit offset selection and validation."""
import importlib.util
from pathlib import Path
import unittest

path = Path(__file__).resolve().parents[1] / "custom_components/tado/offset_helpers.py"
spec = importlib.util.spec_from_file_location("offset_helpers", path)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class DeviceOffsetTests(unittest.TestCase):
    def test_two_devices_and_missing_offset(self):
        zones = [{"id": 1, "devices": [{"serialNumber": "VA1"}, {"serialNumber": "SU1"}, {"serialNumber": "BR1"}]}]
        devices = {
            "VA1": {"temperatureOffsetReported": True, "temperatureOffset": -1},
            "SU1": {"temperatureOffsetReported": True, "temperatureOffset": 0},
            "BR1": {"temperatureOffsetReported": False, "temperatureOffset": 0},
        }
        self.assertEqual([s for _, s in mod.room_offset_devices(zones, devices)], ["VA1", "SU1"])
        self.assertIsNone(mod.reported_offset(devices["BR1"]))

    def test_bad_values(self):
        for value in (None, True, float("nan"), float("inf"), 10, -10, 0.11):
            with self.assertRaises(ValueError):
                mod.validate_offset(value)
        self.assertEqual(mod.validate_offset(-1.1), -1.1)

    def test_unknown_not_zero(self):
        self.assertIsNone(mod.reported_offset({}))
        self.assertIsNone(mod.reported_offset({"temperatureOffsetReported": True, "temperatureOffset": None}))


if __name__ == "__main__":
    unittest.main()
