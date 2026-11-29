"""Optional household-only heating comparison sensors, no cloud polling."""
from homeassistant.components.sensor import SensorEntity, SensorDeviceClass, SensorStateClass
from homeassistant.const import EntityCategory, UnitOfTemperature

from .entity import TadoZoneEntity
from .optimisation_helpers import STALE_SECONDS, diagnostic_metrics
from .area_reference import AreaReferenceDiscovery

# Percentage metrics are 0/100 observations. Recorder mean approximates the
# fraction of valid sampled time, not exact burner-running or wasted energy.
METRICS = {
    "reference_temperature": ("Independent reference temperature", "°C", True),
    "temperature_spread": ("Independent temperature sensor spread", "°C", False),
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
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, main, zone, metric, discovery: AreaReferenceDiscovery):
        super().__init__(zone["name"], main.home_id, zone["id"], main)
        self._metric = metric
        self._discovery = discovery
        self._attr_unique_id = f"{main.home_id}_x_room_{zone['id']}_optimisation_{metric}"
        name, unit, absolute = METRICS[metric]
        self._attr_name = name
        self._attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS if unit == "°C" else unit
        if absolute:
            self._attr_device_class = SensorDeviceClass.TEMPERATURE

    @property
    def _reference_report(self):
        return self._discovery.room(self.zone_id)

    @property
    def _metrics(self):
        data = (self.coordinator.data or {}).get("zone", {}).get(self.zone_id)
        mode = str(getattr(data, "current_hvac_mode", "")).lower()
        target = getattr(data, "target_temp", None) if mode not in ("off", "hvacmode.off") else None
        report = self._reference_report
        metrics = diagnostic_metrics(
            getattr(data, "current_temp", None), target,
            getattr(data, "heating_power_percentage", None), report.get("reference"),
        )
        metrics["temperature_spread"] = report.get("spread")
        return metrics

    @property
    def native_value(self):
        return self._metrics[self._metric]

    @property
    def available(self):
        return super().available and self.native_value is not None

    @property
    def extra_state_attributes(self):
        report = self._reference_report
        return {
            "feature": "tado_x_household_optimisation",
            "metric": self._metric,
            "measurement_role": ("aggregate" if self._metric == "reference_temperature" else
                                 "configuration" if self._metric == "target_temperature" else
                                 "conditional" if self._metric in ("discrepancy_idle", "discrepancy_active") else "derived"),
            "is_physical_measurement": False,
            "tado_home_id": str(self.coordinator.home_id),
            "tado_room_id": str(self.zone_id),
            "room_name": self.zone_name,
            "primary_reference": report.get("primary"),
            "additional_references": report.get("additional", []),
            "mapping_changed_at": report.get("changed_at"),
            "reference_mode": report.get("mode", "automatic"),
            "reference_sources": report.get("sources", []),
            "automatic_candidates": report.get("automatic_candidates", []),
            "excluded_references": report.get("excluded", []),
            "filtered_appliance_sources": report.get("filtered_appliance_sources", []),
            "climate_entity_id": report.get("climate_entity_id"),
            "reference_readings_celsius": report.get("readings_celsius", {}),
            "reference_valid_count": report.get("valid_count", 0),
            "reference_spread_celsius": report.get("spread"),
            "reference_area_id": report.get("area_id"),
            "reference_area_name": report.get("area_name"),
            "reference_area_resolution": report.get("area_resolution"),
            "reference_stale_after_minutes": STALE_SECONDS // 60,
        }
