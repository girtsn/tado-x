"""Check optional dashboard routing and local-only analysis contract."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1] / "custom_components/tado"


class OptimisationIsolationTests(unittest.TestCase):
    def test_optional_sensor_setup_is_gated(self):
        text = (ROOT / "sensor.py").read_text()
        self.assertIn("if energy_enabled(entry):\n            from .x_optimisation", text)
        self.assertIn("TadoXDeviceOffsetHistory", text)
        self.assertIn("TadoXRoomMeasurementSensor", text)

    def test_optional_service_is_gated(self):
        text = (ROOT / "services.py").read_text()
        self.assertIn("if household and not energy_registered:\n\n        async def x_configure_temperature_reference", text)
        self.assertIn("get_x_coordinator(call, energy=True)", text)

    def test_panel_gate_and_date_picker(self):
        panel = (ROOT / "www/tado-x-managed-panel.js").read_text()
        card = (ROOT / "www/tado-x-room-diagnostics-card.js").read_text()
        self.assertIn('if(enabled)links.push(["Consumption","consumption"],["Optimisation","optimisation"])', panel)
        self.assertIn('!enabled && ["consumption","optimisation"].includes(this._tab)', panel)
        self.assertIn('!this._enabled()', card)
        self.assertIn("recorder/statistics_during_period", card)
        self.assertIn("x_configure_temperature_reference", card)
        self.assertNotIn("set_climate_temperature_offset", card)


if __name__ == "__main__":
    unittest.main()
