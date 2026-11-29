"""Explicit physical-device offset control for Tado X."""
from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import EntityCategory, UnitOfTemperature
from homeassistant.exceptions import HomeAssistantError

from .entity import TadoZoneEntity
from .offset_helpers import reported_offset, validate_offset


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
            "feature": "tado_x_device_temperature_offset",
        }

    async def async_set_native_value(self, value):
        if not self.available:
            raise HomeAssistantError("Temperature offset unavailable for this device")
        try:
            offset = validate_offset(value)
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err
        await self.coordinator.set_temperature_offset(self._serial, offset)
        await self.coordinator.async_refresh()
        if not self.available or abs(self.native_value - offset) > 0.05:
            raise HomeAssistantError(
                "Tado did not confirm the new offset on readback; check the app"
            )
