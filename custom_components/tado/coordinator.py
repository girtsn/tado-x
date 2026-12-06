"""Coordinator for the Tado integration."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import logging
from typing import TYPE_CHECKING, Any

from PyTado.interface import Tado
from requests import RequestException

from homeassistant.components.climate import PRESET_AWAY, PRESET_HOME
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.util import dt as dt_util
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

if TYPE_CHECKING:
    from . import TadoConfigEntry

from .const import (
    CONF_FALLBACK,
    CONF_REFRESH_TOKEN,
    CONST_OVERLAY_TADO_DEFAULT,
    DOMAIN,
    INSIDE_TEMPERATURE_MEASUREMENT,
    PRESET_AUTO,
    TEMP_OFFSET,
    TYPE_HEATING,
)

from .meter_reading_date import resolve_meter_reading_date

_LOGGER = logging.getLogger(__name__)

MIN_TIME_BETWEEN_UPDATES = timedelta(minutes=4)
SCAN_INTERVAL = timedelta(minutes=5)
SCAN_MOBILE_DEVICE_INTERVAL = timedelta(seconds=30)


class TadoDataUpdateCoordinator(DataUpdateCoordinator[dict[str, dict]]):
    """Class to manage API calls from and to Tado via PyTado."""

    tado: Tado
    home_id: int
    home_name: str
    config_entry: TadoConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: TadoConfigEntry,
        tado: Tado,
        debug: bool = False,
    ) -> None:
        """Initialize the Tado data update coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=DOMAIN,
            update_interval=SCAN_INTERVAL,
        )
        self._tado = tado
        self._refresh_token = config_entry.data[CONF_REFRESH_TOKEN]
        self._api_lock = asyncio.Lock()
        self._fallback = config_entry.options.get(
            CONF_FALLBACK, CONST_OVERLAY_TADO_DEFAULT
        )
        self._debug = debug
        self.last_successful_update = None
        self.last_failure_reason = None

        self.home_id: int
        self.home_name: str
        self.zones: list[dict[Any, Any]] = []
        self.devices: list[dict[Any, Any]] = []
        self.data: dict[str, dict] = {
            "device": {},
            "weather": {},
            "geofence": {},
            "zone": {},
        }
        self.is_x = False
        self._post_action_refresh_task: asyncio.Task | None = None
        self._post_action_refresh_lock = asyncio.Lock()

    @property
    def fallback(self) -> str:
        """Return fallback flag to Smart Schedule."""
        return self._fallback

    async def _async_save_refresh_token(self) -> None:
        """Persist the current rotated token while holding the API lock."""
        refresh_token = await self.hass.async_add_executor_job(
            self._tado.get_refresh_token
        )
        if refresh_token and refresh_token != self.config_entry.data.get(CONF_REFRESH_TOKEN):
            self._refresh_token = refresh_token
            self.hass.config_entries.async_update_entry(
                self.config_entry,
                data={**self.config_entry.data, CONF_REFRESH_TOKEN: refresh_token},
            )
            _LOGGER.debug("Saved rotated Tado refresh token")

    async def _async_tado_call(self, method, *args):
        """Serialize shared PyTado calls and persist rotated tokens per request."""
        async with self._api_lock:
            try:
                return await self.hass.async_add_executor_job(method, *args)
            finally:
                # A call may rotate the token even if a later step fails.
                # Do not obscure the original exception if token inspection fails.
                try:
                    await self._async_save_refresh_token()
                except Exception:
                    _LOGGER.exception("Unable to persist refreshed Tado authentication")

    async def _async_update_data(self) -> dict[str, dict]:
        """Track API poll success separately from individual device state."""
        try:
            return await self._async_fetch_snapshot()
        except Exception as err:
            self.last_failure_reason = f"{type(err).__name__}: {str(err)[:180]}"
            raise

    async def _async_fetch_snapshot(self) -> dict[str, dict]:
        """Fetch the (initial) latest data from Tado."""

        try:
            _LOGGER.debug("Preloading home data")
            tado_home_call = await self._async_tado_call(self._tado.get_me)
            _LOGGER.debug("Preloading zones and devices")
            self.zones = await self._async_tado_call(self._tado.get_zones)
            self.devices = await self._async_tado_call(
                self._tado.get_devices
            )
            self.devices = self._normalize_devices(self.devices)
        except RequestException as err:
            raise UpdateFailed(f"Error during Tado setup: {err}") from err

        tado_home = tado_home_call["homes"][0]
        self.home_id = tado_home["id"]
        self.home_name = tado_home["name"]
        self.is_x = self._tado._http.is_x_line  # very bad™️
        [
            device.update(is_x=self.is_x)
            for device in self.devices
            if isinstance(device, dict)
        ]
        if self.is_x:
            for z in self.zones:
                z["type"] = TYPE_HEATING
                z["name"] = z["roomName"]
                z["id"] = z["roomId"]

        devices = await self._async_update_devices()
        zones = await self._async_update_zones()
        home = await self._async_update_home()

        self.data["device"] = devices
        self.data["zone"] = zones
        self.data["weather"] = home["weather"]
        self.data["geofence"] = home["geofence"]
        self.last_successful_update = datetime.now(timezone.utc)
        self.last_failure_reason = None
        return self.data

    async def _async_update_devices(self) -> dict[str, dict]:
        """Update the device data from Tado."""

        try:
            devices = await self._async_tado_call(self._tado.get_devices)
        except RequestException as err:
            _LOGGER.error("Error updating Tado devices: %s", err)
            raise UpdateFailed(f"Error updating Tado devices: {err}") from err

        if not devices:
            _LOGGER.error("No linked devices found for home ID %s", self.home_id)
            raise UpdateFailed(f"No linked devices found for home ID {self.home_id}")

        return await self._async_tado_call(self._update_device_info, devices)

    @staticmethod
    def _normalize_devices(devices: list[Any]) -> list[dict[str, Any]]:
        """Flatten device groups returned by PyTado, retaining every device."""
        normalized: list[dict[str, Any]] = []
        for item in devices:
            if isinstance(item, dict):
                normalized.append(item)
            elif isinstance(item, list):
                for device in item:
                    if isinstance(device, dict):
                        normalized.append(device)
                    else:
                        _LOGGER.warning("Unexpected Tado device entry: %s", type(device).__name__)
            else:
                _LOGGER.warning("Unexpected Tado device entry: %s", type(item).__name__)
        return normalized

    def _update_device_info(self, devices: list[Any]) -> dict[str, dict]:
        """Update the device data from Tado."""
        mapped_devices: dict[str, dict] = {}
        for device in self._normalize_devices(devices):
            if self.is_x:
                device_short_serial_no = device["serialNumber"]
            else:
                device_short_serial_no = device["shortSerialNo"]
            _LOGGER.debug("Updating device %s", device_short_serial_no)

            if self.is_x:
                device["temperatureOffsetReported"] = "temperatureOffset" in device
                device[TEMP_OFFSET] = device.get("temperatureOffset", 0)
            else:
                try:
                    if (
                        INSIDE_TEMPERATURE_MEASUREMENT
                        in device["characteristics"]["capabilities"]
                    ):
                        _LOGGER.debug(
                            "Updating temperature offset for device %s",
                            device_short_serial_no,
                        )
                        device[TEMP_OFFSET] = self._tado.get_device_info(
                            device_short_serial_no, TEMP_OFFSET
                        )
                except RequestException as err:  # TODO: need to remove?
                    _LOGGER.error(
                        "Error updating device %s: %s", device_short_serial_no, err
                    )

            _LOGGER.debug(
                "Device %s updated, with data: %s", device_short_serial_no, device
            )
            mapped_devices[device_short_serial_no] = device

        return mapped_devices

    def schedule_post_action_room_refresh(self, *, delay: float = 3.0) -> None:
        """Coalesce quick-action readbacks; no extra baseline polling.

        Allow tado HOPS a few seconds to apply the command, then read actual
        room overlays through the same PyTado API and shared OAuth lock.
        Refresh *only room states*, not all devices, weather or presence.
        """
        if not self.is_x:
            return
        previous = self._post_action_refresh_task
        if previous is not None and not previous.done():
            previous.cancel()
        self._post_action_refresh_task = self.hass.async_create_task(
            self._async_post_action_room_refresh(delay)
        )

    async def _async_post_action_room_refresh(self, delay: float) -> None:
        try:
            await asyncio.sleep(delay)
            async with self._post_action_refresh_lock:
                rooms = await self._async_update_zones()
                self.async_set_updated_data({**self.data, "zone": rooms})
                _LOGGER.debug("tado X room controls confirmed by post-action poll")
        except asyncio.CancelledError:
            raise
        except Exception:
            # A failed readback is never proof that a write failed. The
            # normal 5-minute poll remains the fallback.
            _LOGGER.warning(
                "Post-action tado X room readback failed; next normal poll "
                "will retry", exc_info=True,
            )

    def cancel_post_action_room_refresh(self) -> None:
        task = self._post_action_refresh_task
        if task is not None and not task.done():
            task.cancel()
        self._post_action_refresh_task = None

    async def _async_update_zones(self) -> dict[int, dict]:
        """Update the zone data from Tado."""
        try:
            zone_states_call = await self._async_tado_call(
                self._tado.get_zone_states
            )
            if not self.is_x:
                zone_states = zone_states_call["zoneStates"]
            else:
                zone_states = zone_states_call
        except RequestException as err:
            _LOGGER.error("Error updating Tado zones: %s", err)
            raise UpdateFailed(f"Error updating Tado zones: {err}") from err

        mapped_zones: dict[int, dict] = {}
        for zone in zone_states:
            mapped_zones[
                int(zone if not self.is_x else zone["id"])
            ] = await self._update_zone(int(zone if not self.is_x else zone["id"]))

        return mapped_zones

    async def _update_zone(self, zone_id: int) -> dict[str, str]:
        """Update the internal data of a zone."""

        _LOGGER.debug("Updating zone %s", zone_id)
        try:
            data = await self._async_tado_call(
                self._tado.get_zone_state, zone_id
            )
        except RequestException as err:
            _LOGGER.error("Error updating Tado zone %s: %s", zone_id, err)
            raise UpdateFailed(f"Error updating Tado zone {zone_id}: {err}") from err

        _LOGGER.debug("Zone %s updated, with data: %s", zone_id, data)
        return data

    async def _async_update_home(self) -> dict[str, dict]:
        """Update the home data from Tado."""

        try:
            weather = await self._async_tado_call(self._tado.get_weather)
            geofence = await self._async_tado_call(self._tado.get_home_state)
        except RequestException as err:
            _LOGGER.error("Error updating Tado home: %s", err)
            raise UpdateFailed(f"Error updating Tado home: {err}") from err

        _LOGGER.debug(
            "Home data updated, with weather and geofence data: %s, %s",
            weather,
            geofence,
        )

        return {"weather": weather, "geofence": geofence}

    async def get_capabilities(self, zone_id: int | str) -> dict:
        """Fetch the capabilities from Tado."""

        if self.is_x:
            return {"type": TYPE_HEATING}

        try:
            return await self._async_tado_call(
                self._tado.get_capabilities, zone_id
            )
        except RequestException as err:
            raise UpdateFailed(f"Error updating Tado data: {err}") from err

    async def get_auto_geofencing_supported(self) -> bool:
        """Fetch the auto geofencing supported from Tado."""

        try:
            return await self._async_tado_call(
                self._tado.get_auto_geofencing_supported
            )
        except RequestException as err:
            raise UpdateFailed(f"Error updating Tado data: {err}") from err

    async def reset_zone_overlay(self, zone_id):
        """Reset the zone back to the default operation."""

        try:
            await self._async_tado_call(
                self._tado.reset_zone_overlay, zone_id
            )
            await self._update_zone(zone_id)
        except RequestException as err:
            raise UpdateFailed(f"Error resetting Tado data: {err}") from err

    async def set_presence(
        self,
        presence=PRESET_HOME,
    ):
        """Set the presence to home, away or auto."""

        if presence == PRESET_AWAY:
            await self._async_tado_call(self._tado.set_away)
        elif presence == PRESET_HOME:
            await self._async_tado_call(self._tado.set_home)
        elif presence == PRESET_AUTO:
            await self._async_tado_call(self._tado.set_auto)

    async def set_zone_overlay(
        self,
        zone_id=None,
        overlay_mode=None,
        temperature=None,
        duration=None,
        device_type="HEATING",
        mode=None,
        fan_speed=None,
        swing=None,
        fan_level=None,
        vertical_swing=None,
        horizontal_swing=None,
    ) -> None:
        """Set a zone overlay."""

        _LOGGER.debug(
            "Set overlay for zone %s: overlay_mode=%s, temp=%s, duration=%s, type=%s, mode=%s, fan_speed=%s, swing=%s, fan_level=%s, vertical_swing=%s, horizontal_swing=%s",
            zone_id,
            overlay_mode,
            temperature,
            int(duration) if duration else None,
            device_type,
            mode,
            fan_speed,
            swing,
            fan_level,
            vertical_swing,
            horizontal_swing,
        )

        try:
            await self._async_tado_call(
                self._tado.set_zone_overlay,
                zone_id,
                overlay_mode,
                temperature,
                int(duration) if duration else None,
                device_type,
                "ON",
                mode,
                fan_speed,
                swing,
                fan_level,
                vertical_swing,
                horizontal_swing,
            )

        except RequestException as err:
            raise UpdateFailed(f"Error setting Tado overlay: {err}") from err

        await self._update_zone(zone_id)

    async def set_zone_off(self, zone_id, overlay_mode, device_type="HEATING"):
        """Set a zone to off."""
        try:
            await self._async_tado_call(
                self._tado.set_zone_overlay,
                zone_id,
                overlay_mode,
                None,
                None,
                device_type,
                "OFF",
            )
        except RequestException as err:
            raise UpdateFailed(f"Error setting Tado overlay: {err}") from err

        await self._update_zone(zone_id)

    async def set_temperature_offset(self, device_id, offset):
        """Set temperature offset of device."""
        try:
            await self._async_tado_call(
                self._tado.set_temp_offset, device_id, offset
            )
        except RequestException as err:
            raise UpdateFailed(f"Error setting Tado temperature offset: {err}") from err

    async def async_readback_temperature_offset(self, device_id: str, *, expected=None):
        """Read a single X device after an explicit offset write.

        Consult the room configuration if the direct endpoint is missing
        or does not match the requested offset. No full poll or change to poll frequency.
        Do not mark a stale room snapshot fresh merely because this succeeds.
        """
        from .offset_helpers import reported_offset

        if not self.is_x or device_id not in self.data.get("device", {}):
            raise HomeAssistantError("Unknown Tado X device for offset readback")
        try:
            device = await self._async_tado_call(self._tado.get_device_info, device_id)
            from .offset_helpers import finite_number
            device = device if isinstance(device, dict) else {}
            direct = finite_number(device.get("temperatureOffset"))
            if direct is None or (expected is not None and abs(direct - expected) > 0.05):
                rooms = await self._async_tado_call(self._tado.get_zones)
                member = next((
                    item for room in rooms for item in (room.get("devices") or [])
                    if isinstance(item, dict) and item.get("serialNumber") == device_id
                ), {})
                room_offset = finite_number(member.get("temperatureOffset"))
                if room_offset is not None and (direct is None or
                    (expected is not None and abs(room_offset - expected) <= 0.05)):
                    device = member
        except RequestException as err:
            raise HomeAssistantError(f"Offset readback failed: {err}") from err
        if finite_number(device.get("temperatureOffset")) is None:
            return None  # preserve the last known value until the normal poll
        snapshot = {
            **self.data["device"][device_id],
            "temperatureOffset": device.get("temperatureOffset"),
            "temperatureOffsetReported": "temperatureOffset" in device,
        }
        self.data = {**self.data, "device": {
            **self.data["device"], device_id: snapshot,
        }}
        self.async_update_listeners()
        return reported_offset(snapshot)

    async def set_meter_reading(
        self, reading: int, *, reading_date: str | None = None
    ) -> dict[str, Any]:
        """Send a meter reading for the selected local civil date."""
        try:
            dt = resolve_meter_reading_date(reading_date, dt_util.now().date())
        except ValueError as err:
            raise ServiceValidationError(str(err)) from err
        if self._tado is None:
            raise HomeAssistantError("Tado client is not initialized")

        try:
            return await self._async_tado_call(
                self._tado.set_eiq_meter_readings, dt, reading
            )
        except RequestException as err:
            raise UpdateFailed(f"Error setting Tado meter reading: {err}") from err

    async def set_child_lock(self, device_id: str, enabled: bool) -> None:
        """Set child lock of device."""
        try:
            await self._async_tado_call(
                self._tado.set_child_lock,
                device_id,
                enabled,
            )
        except RequestException as exc:
            raise HomeAssistantError(f"Error setting Tado child lock: {exc}") from exc


class TadoMobileDeviceUpdateCoordinator(DataUpdateCoordinator[dict[str, dict]]):
    """Class to manage the mobile devices from Tado via PyTado."""

    config_entry: TadoConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: TadoConfigEntry,
        tado: Tado,
        main_coordinator: TadoDataUpdateCoordinator,
    ) -> None:
        """Initialize the Tado data update coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=DOMAIN,
            update_interval=SCAN_MOBILE_DEVICE_INTERVAL,
        )
        self._tado = tado
        self._main_coordinator = main_coordinator
        self.data: dict[str, dict] = {}

    async def _async_update_data(self) -> dict[str, dict]:
        """Fetch the latest data from Tado."""

        try:
            mobile_devices = await self._main_coordinator._async_tado_call(
                self._tado.get_mobile_devices
            )
        except RequestException as err:
            _LOGGER.error("Error updating Tado mobile devices: %s", err)
            raise UpdateFailed(f"Error updating Tado mobile devices: {err}") from err

        mapped_mobile_devices: dict[str, dict] = {}
        for mobile_device in mobile_devices:
            mobile_device_id = mobile_device["id"]
            _LOGGER.debug("Updating mobile device %s", mobile_device_id)
            try:
                mapped_mobile_devices[mobile_device_id] = mobile_device
                _LOGGER.debug(
                    "Mobile device %s updated, with data: %s",
                    mobile_device_id,
                    mobile_device,
                )
            except RequestException:
                _LOGGER.error(
                    "Unable to connect to Tado while updating mobile device %s",
                    mobile_device_id,
                )

        self.data["mobile_device"] = mapped_mobile_devices
        return self.data
