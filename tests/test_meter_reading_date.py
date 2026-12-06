"""Offline regression tests; no Tado account or HA installation needed."""
import importlib.util
from datetime import date
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location(
    "meter_reading_date", Path(__file__).resolve().parents[1] / "custom_components/tado/meter_reading_date.py"
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
resolve = module.resolve_meter_reading_date


class ReadingDateTests(unittest.TestCase):
    def test_default_and_past(self):
        today = date(2026, 12, 6)
        self.assertEqual(resolve(None, today), "2026-12-06")
        self.assertEqual(resolve("2026-12-01", today), "2026-12-01")
        self.assertEqual(resolve("2026-12-06", today), "2026-12-06")

    def test_invalid_or_future(self):
        today = date(2026, 12, 6)
        for value in ("2026-12-07", "2026-02-29", "", "20261201", "2026-W49-2", "2026-12-01T00:00:00", "2026-12-01 ", 123):
            with self.subTest(value=value), self.assertRaises(ValueError):
                resolve(value, today)


if __name__ == "__main__":
    unittest.main()
