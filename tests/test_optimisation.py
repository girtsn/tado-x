"""Offline tests for room measurement inference and paired temperature diagnostics."""
from datetime import datetime, timedelta, timezone
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest

root = Path(__file__).resolve().parents[1] / "custom_components/tado"
def load(name):
    spec = importlib.util.spec_from_file_location(name, root / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

offsets = load("offset_helpers")
opt = load("optimisation_helpers")


class HeatingDiagnosticsTests(unittest.TestCase):
    def test_measurement_order_independent(self):
        zone = {"devices": [{"serialNumber": "VA1", "type": "VA04"},
                            {"serialNumber": "SU1", "type": "SU04"}]}
        devices = {"VA1": {"temperatureOffsetReported": True, "temperatureOffset": -2},
                   "SU1": {"temperatureOffsetReported": True, "temperatureOffset": -1}}
        first = offsets.room_measurement(zone, devices)
        zone["devices"].reverse()
        second = offsets.room_measurement(zone, devices)
        for report in (first, second):
            self.assertEqual(report["reference_serials"], ["SU1"])
            self.assertEqual(report["inferred_effective_offset_celsius"], -1)
            self.assertFalse(report["room_api_offset_inclusion_verified"])

    def test_average_and_ambiguity(self):
        zone = {"devices": [{"serialNumber": "VA1"}, {"serialNumber": "VA2"}]}
        devices = {"VA1": {"temperatureOffsetReported": True, "temperatureOffset": -2},
                   "VA2": {"temperatureOffsetReported": True, "temperatureOffset": 0}}
        self.assertEqual(offsets.room_measurement(zone, devices)["inferred_effective_offset_celsius"], -1)
        devices["VA2"]["temperatureOffsetReported"] = False
        self.assertIsNone(offsets.room_measurement(zone, devices)["inferred_effective_offset_celsius"])
        zone["devices"].append({"serialNumber": "NEW"})
        self.assertEqual(offsets.room_measurement(zone, devices)["method"], "unknown")

    def test_temperature_conversion_and_staleness(self):
        now = datetime.now(timezone.utc)
        s = SimpleNamespace(state="68", attributes={"unit_of_measurement": "°F"},
                            last_reported=now-timedelta(minutes=10))
        self.assertEqual(opt.reference_temperature(s, now), 20)
        s.last_reported = now-timedelta(hours=2)
        self.assertIsNone(opt.reference_temperature(s, now))
        s.state = "unavailable"
        self.assertIsNone(opt.reference_temperature(s, now))

    def test_diagnostic_sample_and_missing_values(self):
        metrics = opt.diagnostic_metrics(19.4, 20, 80, 21)
        self.assertEqual(metrics["temperature_discrepancy"], -1.6)
        self.assertEqual(metrics["heating_above_target"], 100)
        self.assertEqual(metrics["discrepancy_active"], -1.6)
        self.assertIsNone(metrics["discrepancy_idle"])
        self.assertEqual(metrics["high_demand"], 100)
        self.assertEqual(metrics["temperature_deficit"], 0)
        metrics = opt.diagnostic_metrics(20, 21, 0, 19)
        self.assertEqual(metrics["temperature_deficit"], 2)
        self.assertEqual(metrics["discrepancy_idle"], 1)
        self.assertIsNone(metrics["discrepancy_active"])
        self.assertEqual(metrics["heating_above_target"], 0)
        metrics = opt.diagnostic_metrics(20, 21, None, None)
        self.assertIsNone(metrics["temperature_discrepancy"])
        self.assertIsNone(metrics["high_demand"])
        self.assertIsNone(metrics["heating_above_target"])


if __name__ == "__main__":
    unittest.main()
