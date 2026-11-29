"""Optional household-only heating comparison sensors, no cloud polling."""
from homeassistant.components.sensor import SensorEntity, SensorDeviceClass, SensorStateClass
from homeassistant.const import UnitOfTemperature

from .entity import TadoZoneEntity
from .optimisation_helpers import REFERENCE_OPTION, STALE_SECONDS, reference_temperature, diagnostic_metrics

# Percentage metrics are 0/100 observations. Recorder mean approximates the
# fraction of valid sampled time, not exact burner-running or wasted energy.
METRICS = {
    "reference_temperature": ("Independent reference temperature", "°C", True),
    "target_temperature": ("Heating target temperature history", "°C", True),
    "temperature_discrepancy": ("Temperature discrepancy Tado minus reference", "°C", False),
    "discrepancy_idle": ("Temperature discrepancy while idle", "°C", False),
    "discrepancy_active": ("Temperature discrepancy while demand at least 50 percent", "°C", False),
    "temperature_deficit": ("Temperature deficit", "°C", False),
    "high_demand": ("High heating demand percentage", "%", False),
    "heating_above_target": ("Heating demand above reference target percentage", "%", False),
}


class TadoXOptimisationSensor(TadoZoneEntity, SensorEntity):
    """Sample local independent temperature with the normal room coordinator."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, main, zone, metric):
        super().__init__(zone["name"], main.home_id, zone["id"], main)
        self._metric = metric
        self._attr_unique_id = f"{main.home_id}_x_room_{zone['id']}_optimisation_{metric}"
        name, unit, absolute = METRICS[metric]
        self._attr_name = name
        self._attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS if unit == "°C" else unit
        if absolute:
            self._attr_device_class = SensorDeviceClass.TEMPERATURE

    @property
    def _mapping(self):
        mapping = self.coordinator.config_entry.options.get(REFERENCE_OPTION, {})
        result = mapping.get(str(self.zone_id), {})
        return result if isinstance(result, dict) else {}

    @property
    def _reference(self):
        entity_id = self._mapping.get("primary")
        return reference_temperature(self.hass.states.get(entity_id)) if entity_id else None

    @property
    def _metrics(self):
        data = (self.coordinator.data or {}).get("zone", {}).get(self.zone_id)
        mode = str(getattr(data, "current_hvac_mode", "")).lower()
        target = getattr(data, "target_temp", None) if mode not in ("off", "hvacmode.off") else None
        return diagnostic_metrics(
            getattr(data, "current_temp", None), target,
            getattr(data, "heating_power_percentage", None), self._reference,
        )

    @property
    def native_value(self):
        return self._metrics[self._metric]

    @property
    def available(self):
        return super().available and self.native_value is not None

    @property
    def extra_state_attributes(self):
        mapping = self._mapping
        return {
            "feature": "tado_x_household_optimisation",
            "metric": self._metric,
            "tado_home_id": str(self.coordinator.home_id),
            "tado_room_id": str(self.zone_id),
            "room_name": self.zone_name,
            "primary_reference": mapping.get("primary"),
            "additional_references": mapping.get("additional", []),
            "mapping_changed_at": mapping.get("changed_at"),
            "reference_stale_after_minutes": STALE_SECONDS // 60,
        }
