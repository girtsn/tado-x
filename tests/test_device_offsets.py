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


class OffsetWriteTests(unittest.IsolatedAsyncioTestCase):
    async def test_explicit_device_and_confirmed_readback(self):
        from unittest.mock import AsyncMock
        from types import SimpleNamespace
        main = SimpleNamespace(set_temperature_offset=AsyncMock(),
                               async_readback_temperature_offset=AsyncMock(return_value=0))
        self.assertEqual(await mod.set_and_confirm_offset(main, "SU1", 0), 0)
        main.set_temperature_offset.assert_awaited_once_with("SU1", 0)
        main.async_readback_temperature_offset.assert_awaited_once_with("SU1", expected=0)

    async def test_mismatch_is_not_reported_as_success(self):
        from unittest.mock import AsyncMock
        from types import SimpleNamespace
        main = SimpleNamespace(set_temperature_offset=AsyncMock(),
                               async_readback_temperature_offset=AsyncMock(return_value=-1))
        from unittest.mock import patch
        with patch.object(mod.asyncio, "sleep", new=AsyncMock()):
            self.assertIsNone(await mod.set_and_confirm_offset(main, "VA2", 0))
        self.assertEqual(main.async_readback_temperature_offset.await_count, 3)
        main.set_temperature_offset.assert_awaited_once_with("VA2", 0)


    async def test_delayed_confirmation_only_one_write(self):
        from unittest.mock import AsyncMock, patch
        from types import SimpleNamespace
        main = SimpleNamespace(set_temperature_offset=AsyncMock(),
                               async_readback_temperature_offset=AsyncMock(side_effect=[-1, 0]))
        with patch.object(mod.asyncio, "sleep", new=AsyncMock()):
            self.assertEqual(await mod.set_and_confirm_offset(main, "SU1", 0), 0)
        main.set_temperature_offset.assert_awaited_once_with("SU1", 0)


if __name__ == "__main__":
    unittest.main()
