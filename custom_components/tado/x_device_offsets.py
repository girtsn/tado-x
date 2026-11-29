"""Explicit physical-device offset control for Tado X."""
from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.const import EntityCategory, UnitOfTemperature
from homeassistant.exceptions import HomeAssistantError

from .entity import TadoZoneEntity
from .offset_helpers import reported_offset, set_and_confirm_offset, room_measurement, finite_number, offset_consistency


class TadoXDeviceOffsetNumber(TadoZoneEntity, NumberEntity):
    """Edit one physical device without changing the legacy climate service."""

    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_min_value = -9.9
    _attr_native_max_value = 9.9
    _attr_native_step = 0.1
    _attr_mode = NumberMode.BOX
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:thermometer"

    def __init__(self, main, zone, serial):
        super().__init__(zone["name"], main.home_id, zone["id"], main)
        self._serial = serial
        self._attr_unique_id = f"{main.home_id}_x_device_{serial}_temperature_offset"
        self._attr_name = f"Temperature offset {serial}"

    @property
    def _device(self):
        return (self.coordinator.data or {}).get("device", {}).get(self._serial, {})

    @property
    def native_value(self):
        return reported_offset(self._device)

    @property
    def available(self):
        return super().available and self.native_value is not None

    @property
    def extra_state_attributes(self):
        return {
            "tado_home_id": str(self.coordinator.home_id),
            "tado_room_id": str(self.zone_id),
            "tado_device_serial": self._serial,
            "tado_device_type": self._device.get("type"),
            "room_name": self.zone_name,
            "feature": "tado_x_device_temperature_offset",
            "measurement_role": "configuration", "is_physical_measurement": False,
        }

    async def async_set_native_value(self, value):
        if not self.available:
            raise HomeAssistantError("Temperature offset unavailable for this device")
        try:
            await set_and_confirm_offset(self.coordinator, self._serial, value)
        except (ValueError, RuntimeError) as err:
            raise HomeAssistantError(str(err)) from err


class TadoXDeviceOffsetHistory(TadoZoneEntity, SensorEntity):
    """Per-device numerical offset history; Celsius difference, not an absolute temperature."""
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, main, zone, serial):
        super().__init__(zone["name"], main.home_id, zone["id"], main)
        self._serial = serial
        self._attr_unique_id = f"{main.home_id}_x_device_{serial}_offset_history"
        self._attr_name = f"Temperature offset history {serial}"

    @property
    def native_value(self):
        return reported_offset((self.coordinator.data or {}).get("device", {}).get(self._serial))

    @property
    def available(self):
        return super().available and self.native_value is not None

    @property
    def extra_state_attributes(self):
        return {"tado_home_id": str(self.coordinator.home_id),
                "tado_room_id": str(self.zone_id), "tado_device_serial": self._serial,
                "feature": "tado_x_device_offset_history",
                "measurement_role": "configuration", "is_physical_measurement": False}


class TadoXRoomMeasurementSensor(TadoZoneEntity, SensorEntity):
    """Expose inferred measurement method and actual per-device API inventory."""
    _attr_name = "Temperature measurement method"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, main, zone):
        super().__init__(zone["name"], main.home_id, zone["id"], main)
        self._attr_unique_id = f"{main.home_id}_x_room_{zone['id']}_temperature_method"

    @property
    def _report(self):
        zone = next((z for z in self.coordinator.zones if z["id"] == self.zone_id), {})
        return room_measurement(zone, (self.coordinator.data or {}).get("device", {}))

    @property
    def native_value(self):
        return self._report["method"]

    @property
    def extra_state_attributes(self):
        report = self._report
        data = (self.coordinator.data or {}).get("zone", {}).get(self.zone_id)
        temperature = finite_number(getattr(data, "current_temp", None))
        offset = report["inferred_effective_offset_celsius"]
        return {
            **report, **offset_consistency(report, temperature), "tado_home_id": str(self.coordinator.home_id),
            "tado_room_id": str(self.zone_id), "room_name": self.zone_name,
            "feature": "tado_x_room_temperature_method",
            "measurement_role": "derived", "is_physical_measurement": False,
            "reported_room_temperature_celsius": temperature,
            "reported_minus_inferred_offset_celsius": (
                round(temperature - offset, 2)
                if temperature is not None and offset is not None else None
            ),
        }
