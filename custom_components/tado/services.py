"""Services for the Tado integration."""

import logging
import asyncio
from datetime import datetime, timezone

import voluptuous as vol

from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import selector, entity_registry as er
from homeassistant.helpers.service import async_register_admin_service
from .eiq_meter import request_history, comparison, HistoryError
from .eiq_submission import prepare_provider, submit as submit_eiq
from homeassistant.helpers.storage import Store
from .meter_reading_date import resolve_meter_reading_date
from homeassistant.util import dt as dt_util

from .tadox_ext import DAYS, TadoXClient, canonical_day, schedule_signature
from .heat_allocation import (
    allocate_recent, allocation_history, diagnose_unallocated,
    reconciliation_report, detect_vaillant_hourly_start,
    configure_heating_allocation_cutoff,
)
from .radiator_inventory import INVENTORY_OPTION, inventory_group_ids, radiator_capacity_report
from .room_override import room_override_report, observed_home_mode
from .x_features import energy_enabled
from .optimisation_helpers import REFERENCE_OPTION

from .const import (
    ATTR_MESSAGE,
    CONF_CONFIG_ENTRY,
    CONF_READING,
    DOMAIN,
    SERVICE_ADD_METER_READING,
)

_LOGGER = logging.getLogger(__name__)
SCHEMA_ADD_METER_READING = vol.Schema(
    {
        vol.Required(CONF_CONFIG_ENTRY): selector.ConfigEntrySelector(
            {
                "integration": DOMAIN,
            }
        ),
        vol.Required(CONF_READING): vol.All(vol.Coerce(int), vol.Range(min=0)),
        vol.Optional("reading_date"): str,
    }
)


@callback
def setup_services(
    hass: HomeAssistant, *, extras: bool = False, household: bool = False
) -> None:
    """Register universal X and separate optional household energy actions."""

    async def add_meter_reading(call: ServiceCall) -> None:
        """Send meter reading to Tado."""
        entry_id: str = call.data[CONF_CONFIG_ENTRY]
        reading: int = call.data[CONF_READING]

        entry = hass.config_entries.async_get_entry(entry_id)
        if entry is None or entry.domain != DOMAIN:
            raise ServiceValidationError("Tado config entry not found")

        coordinator = entry.runtime_data.coordinator
        response: dict = await coordinator.set_meter_reading(
            reading, reading_date=call.data.get("reading_date")
        )

        if ATTR_MESSAGE in response:
            raise HomeAssistantError(response[ATTR_MESSAGE])

    if not hass.services.has_service(DOMAIN, SERVICE_ADD_METER_READING):
        hass.services.async_register(
            DOMAIN, SERVICE_ADD_METER_READING, add_meter_reading, SCHEMA_ADD_METER_READING
        )

    async def eiq_meter_history(call: ServiceCall) -> dict:
        entry = hass.config_entries.async_get_entry(call.data[CONF_CONFIG_ENTRY])
        coordinator = getattr(getattr(entry, "runtime_data", None), "coordinator", None)
        if entry is None or entry.domain != DOMAIN or entry.state.value != "loaded" or coordinator is None:
            raise ServiceValidationError("Select a loaded Tado home")
        try:
            rows = await coordinator._async_tado_call(request_history, coordinator._tado, coordinator.home_id)
        except HistoryError as err:
            raise HomeAssistantError(str(err)) from None
        except Exception:
            raise HomeAssistantError("Energy IQ history failed in coordinator or client setup") from None
        result = {"source":"tado_energy_iq","records":rows,"observed_at":datetime.now(timezone.utc).isoformat(),
                  "unit_confirmed_by_provider":bool(rows) and all(r["unit"] is not None for r in rows)}
        if "reading_date" in call.data:
            try:
                day = resolve_meter_reading_date(call.data["reading_date"],dt_util.now().date())
                result["comparison"]=comparison(rows,day,call.data["reading"])
            except (ValueError, KeyError):
                raise ServiceValidationError("Specify a valid date and whole cumulative reading") from None
        return result

    if not hass.services.has_service(DOMAIN,"eiq_meter_history"):
        async_register_admin_service(hass,DOMAIN,"eiq_meter_history",eiq_meter_history,
            schema=vol.Schema({vol.Required(CONF_CONFIG_ENTRY):str,
                vol.Optional("reading_date"):str,vol.Optional("reading"):vol.All(int,vol.Range(min=0))}),
            supports_response=SupportsResponse.ONLY)

    # These actions never change the Energy IQ meter/bill mode or unit.
    eiq_locks = {}

    def eiq_target(call):
        entry = hass.config_entries.async_get_entry(call.data[CONF_CONFIG_ENTRY])
        coordinator = getattr(getattr(entry, "runtime_data", None), "coordinator", None)
        if entry is None or entry.domain != DOMAIN or entry.state.value != "loaded" or coordinator is None:
            raise ServiceValidationError("Select a loaded Tado home")
        home_id = str(coordinator.home_id)
        if not home_id.isascii() or not home_id.isdecimal() or not 1 <= len(home_id) <= 18:
            raise ServiceValidationError("Invalid Tado home")
        day = resolve_meter_reading_date(call.data["reading_date"], dt_util.now().date())
        value = call.data["reading"]
        if type(value) is not int or not 0 <= value <= 10**12:
            raise ServiceValidationError("Expected whole cumulative meter reading")
        store = Store(hass, 1, f"tado.eiq_submissions.{int(home_id)}")
        return coordinator, day, value, store, eiq_locks.setdefault(int(home_id), asyncio.Lock())

    async def eiq_prepare(call):
        try:
            coordinator, day, value, store, lock = eiq_target(call)
            if lock.locked():
                raise ValueError("Submission or preparation in progress")
            async with lock:
                return await prepare_provider(coordinator, day, value, store)
        except HistoryError as err:
            raise HomeAssistantError(str(err)) from None
        except Exception:
            raise HomeAssistantError("Energy IQ preparation blocked; check home, date and history") from None

    async def eiq_submit(call):
        try:
            if call.data["confirm"] is not True or call.data["checked_meter_mode_m3"] is not True:
                raise ValueError("Explicit confirmation required")
            coordinator, day, value, store, lock = eiq_target(call)
            if lock.locked():
                raise ValueError("Submission in progress")
            async with lock:
                return await submit_eiq(coordinator, day, value, call.data["signature"], store)
        except Exception:
            raise HomeAssistantError("Energy IQ submission blocked or uncertain; check actual history before further action") from None

    eiq_schema = {vol.Required(CONF_CONFIG_ENTRY):str, vol.Required("reading_date"):str,
                  vol.Required("reading"):vol.All(int,vol.Range(min=0,max=10**12))}
    if not hass.services.has_service(DOMAIN,"eiq_prepare_submission"):
        async_register_admin_service(hass,DOMAIN,"eiq_prepare_submission",eiq_prepare,
            schema=vol.Schema(eiq_schema),supports_response=SupportsResponse.ONLY)
    if not hass.services.has_service(DOMAIN,"eiq_submit_recording"):
        async_register_admin_service(hass,DOMAIN,"eiq_submit_recording",eiq_submit,
            schema=vol.Schema({**eiq_schema,vol.Required("signature"):str,
                vol.Required("confirm"):bool,vol.Required("checked_meter_mode_m3"):bool}),
            supports_response=SupportsResponse.ONLY)

    # New X users always get X controls; household-only actions remain
    # unregistered until a matching home has the explicit energy option.
    if not extras and not household:
        return
    core_registered = hass.services.has_service(DOMAIN, "x_list_rooms")
    energy_registered = hass.services.has_service(
        DOMAIN, "x_compute_heating_allocation"
    )
    if (not extras or core_registered) and (not household or energy_registered):
        return

    # tado X services live in the existing 'tado' domain so there is no second
    # integration, login, or separate set of device entities.
    def get_x_coordinator(call: ServiceCall, *, energy: bool = False):
        selected = call.data.get("config_entry")
        entries = [e for e in hass.config_entries.async_entries(DOMAIN)
                   if getattr(getattr(e, "runtime_data", None), "coordinator", None)
                   and e.runtime_data.coordinator.is_x]
        if selected:
            entries = [e for e in entries if e.entry_id == selected]
        if energy:
            entries = [e for e in entries if energy_enabled(e)]
        if len(entries) != 1:
            raise ServiceValidationError(
                "Select exactly one loaded tado X home"
                + (" with household Vaillant energy estimation enabled "
                   "under Settings → Devices & services → tado → Configure"
                   if energy else "")
            )
        return entries[0].runtime_data.coordinator

    home = {vol.Optional("config_entry"): str}

    if extras and not core_registered:
        async def list_x_rooms(call: ServiceCall) -> dict:
            coord = get_x_coordinator(call)
            return {
                "home": coord.home_name,
                "config_entry": coord.config_entry.entry_id,
                "rooms": [{"room_id": int(z["id"]), "name": z["name"]}
                          for z in coord.zones if "id" in z and "name" in z],
            }

        async def get_x_schedule(call: ServiceCall) -> dict:
            coord = get_x_coordinator(call)
            room_id = call.data["room_id"]
            api = TadoXClient(coord)
            raw = await api.get_schedule(room_id)
            if raw is None:
                raise HomeAssistantError("Room schedule unavailable (HTTP 404)")
            days = {}
            for day in DAYS:
                blocks = canonical_day(raw, day)
                days[day] = {"blocks": [
                    {"start": f'{b["start"]//60:02}:{b["start"]%60:02}',
                     "end": "24:00" if b["end"] == 1440
                            else f'{b["end"]//60:02}:{b["end"]%60:02}',
                     "power": b["power"], "temperature": b["temperature"]}
                    for b in blocks
                ], "signature": schedule_signature(blocks)}
            return {"room_id": room_id, "days": days}

        async def save_x_day(call: ServiceCall) -> dict:
            coord = get_x_coordinator(call)
            api = TadoXClient(coord)
            result = await api.save_day(
                call.data["room_id"], call.data["day"],
                call.data["blocks"], call.data["expected_signature"],
            )
            coord.schedule_post_action_room_refresh()
            return result

        async def x_get_settings(call: ServiceCall) -> dict:
            coord = get_x_coordinator(call)
            settings = getattr(coord, "x_settings", None)
            if settings is None:
                raise HomeAssistantError("tado X settings coordinator not loaded")
            # Force refresh only when user explicitly requests this response.
            await settings.async_request_refresh()
            state = settings.data or {}
            return {"dhw": state.get("dhw"), "flow": state.get("flow")}

        async def x_set_dhw(call: ServiceCall) -> dict:
            coord = get_x_coordinator(call)
            result = await TadoXClient(coord).set_dhw(float(call.data["temperature"]))
            if coord.x_settings:
                await coord.x_settings.async_request_refresh()
            return {"state": result}

        async def x_boost_dhw(call: ServiceCall) -> dict:
            coord = get_x_coordinator(call)
            result = await TadoXClient(coord).dhw_boost(call.data["boost"])
            if coord.x_settings:
                await coord.x_settings.async_request_refresh()
            return {"state": result}

        async def x_resume_dhw(call: ServiceCall) -> dict:
            coord = get_x_coordinator(call)
            result = await TadoXClient(coord).dhw_resume()
            if coord.x_settings:
                await coord.x_settings.async_request_refresh()
            return {"state": result}

        async def x_set_flow(call: ServiceCall) -> dict:
            coord = get_x_coordinator(call)
            if "max_temperature" not in call.data and "auto_adaptation" not in call.data:
                raise ServiceValidationError("Specify max_temperature and/or auto_adaptation")
            result = await TadoXClient(coord).set_flow(
                max_temp=call.data.get("max_temperature"),
                enabled=call.data.get("auto_adaptation"),
            )
            if coord.x_settings:
                await coord.x_settings.async_request_refresh()
            return {"settings": result}

        room = {**home, vol.Required("room_id"): vol.All(vol.Coerce(int), vol.Range(min=1))}
        hass.services.async_register(
            DOMAIN, "x_list_rooms", list_x_rooms,
            schema=vol.Schema(home), supports_response=SupportsResponse.ONLY,
        )
        hass.services.async_register(
            DOMAIN, "x_get_schedule", get_x_schedule,
            schema=vol.Schema(room), supports_response=SupportsResponse.ONLY,
        )
        hass.services.async_register(
            DOMAIN, "x_save_day", save_x_day,
            schema=vol.Schema({**room,
                vol.Required("day"): vol.In(DAYS),
                vol.Required("blocks"): [dict],
                vol.Required("expected_signature"): vol.Match(r"^[0-9a-f]{64}$"),
            }), supports_response=SupportsResponse.OPTIONAL,
        )
        hass.services.async_register(
            DOMAIN, "x_get_settings", x_get_settings,
            schema=vol.Schema(home), supports_response=SupportsResponse.ONLY,
        )
        hass.services.async_register(
            DOMAIN, "x_set_dhw_temperature", x_set_dhw,
            schema=vol.Schema({**home, vol.Required("temperature"):
                               vol.All(vol.Coerce(float), vol.Range(min=35, max=70))}),
            supports_response=SupportsResponse.OPTIONAL,
        )
        hass.services.async_register(
            DOMAIN, "x_boost_dhw", x_boost_dhw,
            schema=vol.Schema({**home, vol.Required("boost"): vol.In(("ON", "OFF"))}),
            supports_response=SupportsResponse.OPTIONAL,
        )
        hass.services.async_register(
            DOMAIN, "x_resume_dhw", x_resume_dhw,
            schema=vol.Schema(home), supports_response=SupportsResponse.OPTIONAL,
        )
        hass.services.async_register(
            DOMAIN, "x_set_flow", x_set_flow,
            schema=vol.Schema({**home,
                vol.Optional("max_temperature"): vol.All(vol.Coerce(int),
                                                         vol.Range(min=20, max=75)),
                vol.Optional("auto_adaptation"): bool,
            }), supports_response=SupportsResponse.OPTIONAL,
        )

        async def x_heating_home_action(call: ServiceCall) -> dict:
            """On-demand heating modes, including crash-safe 30-minute Top Boost."""
            main = get_x_coordinator(call)
            manager = getattr(main, "x_heating_modes", None)
            if manager is None:
                raise ServiceValidationError("tado X heating mode manager unavailable")
            return await manager.async_action(call.data["action"])

        async def x_heating_mode_status(call: ServiceCall) -> dict:
            """Local status only; no HOPS requests or configuration changes."""
            main = get_x_coordinator(call)
            manager = getattr(main, "x_heating_modes", None)
            if manager is None:
                raise ServiceValidationError("tado X heating mode manager unavailable")
            return manager.status()

        hass.services.async_register(
            DOMAIN, "x_heating_quick_action", x_heating_home_action,
            schema=vol.Schema({
                **home,
                vol.Required("action"): vol.In((
                    "off", "resume", "boost", "eco_boost", "top_boost"
                )),
            }), supports_response=SupportsResponse.OPTIONAL,
        )
        hass.services.async_register(
            DOMAIN, "x_heating_mode_status", x_heating_mode_status,
            schema=vol.Schema(home), supports_response=SupportsResponse.ONLY,
        )

        async def x_room_schedule_status(call: ServiceCall) -> dict:
            """Live-cache view of room-level manual overrides versus schedules."""
            main = get_x_coordinator(call)
            report = room_override_report(main)
            manager = getattr(main, "x_heating_modes", None)
            report["home_mode"] = observed_home_mode(
                report, manager.status() if manager else None
            )
            report["read_only"] = True
            report["no_additional_cloud_requests"] = True
            return report

        hass.services.async_register(
            DOMAIN, "x_room_schedule_status", x_room_schedule_status,
            schema=vol.Schema(home), supports_response=SupportsResponse.ONLY,
        )


    if household and not energy_registered:

        async def x_configure_temperature_reference(call: ServiceCall) -> dict:
            """Override the automatic Area reference locally; omit primary to restore discovery."""
            main = get_x_coordinator(call, energy=True)
            room_id = str(call.data["room_id"])
            if room_id not in {str(z["id"]) for z in main.zones}:
                raise ServiceValidationError("Unknown Tado room ID")
            primary = call.data.get("primary_sensor") or None
            additional = list(dict.fromkeys(call.data.get("additional_sensors", [])))
            additional = [s for s in additional if s != primary]
            if not primary and additional:
                raise ServiceValidationError("Select a primary independent sensor first")
            if len(additional) > 5:
                raise ServiceValidationError("At most five additional sensors")
            from .area_reference import nonphysical_measurement
            registry = er.async_get(hass)
            for entity_id in ([primary] if primary else []) + additional:
                state = hass.states.get(entity_id)
                registered = registry.async_get(entity_id)
                if (not state or not entity_id.startswith("sensor.")
                    or state.attributes.get("device_class") != "temperature"
                    or state.attributes.get("unit_of_measurement") not in ("°C", "°F", "K")
                    or (registered and registered.platform == DOMAIN)
                    or state.attributes.get("tado_home_id") is not None
                    or nonphysical_measurement(entity_id, state.name, state.attributes)):
                    raise ServiceValidationError(f"Not an independent HA temperature sensor: {entity_id}")
            entry = main.config_entry
            mapping = dict(entry.options.get(REFERENCE_OPTION, {}))
            previous = mapping.get(room_id, {})
            excluded = list(dict.fromkeys(call.data.get("excluded_sensors", previous.get("excluded", []))))
            if len(excluded) > 100 or any(not eid.startswith("sensor.") for eid in excluded):
                raise ServiceValidationError("Invalid excluded sensor list")
            new = {"primary": primary, "additional": additional, "excluded": excluded}
            if primary or excluded:
                if any(previous.get(k, [] if k != "primary" else None) != v for k, v in new.items()):
                    mapping[room_id] = {**new, "changed_at": datetime.now(timezone.utc).isoformat()}
            else:
                mapping.pop(room_id, None)
            hass.config_entries.async_update_entry(
                entry, options={**entry.options, REFERENCE_OPTION: mapping})
            main.async_update_listeners()
            return {"room_id": int(room_id), "mapping": mapping.get(room_id),
                    "tado_settings_changed": False}

        hass.services.async_register(
            DOMAIN, "x_configure_temperature_reference", x_configure_temperature_reference,
            schema=vol.Schema({**home,
                vol.Required("room_id"): vol.All(vol.Coerce(int), vol.Range(min=1)),
                vol.Optional("primary_sensor", default=""): str,
                vol.Optional("additional_sensors", default=[]): [str],
                vol.Optional("excluded_sensors"): [str],
            }), supports_response=SupportsResponse.OPTIONAL,
        )

        async def x_compute_estimates(call: ServiceCall) -> dict:
            main = get_x_coordinator(call, energy=True)
            async with main.x_allocation_lock:
                return await allocate_recent(
                    hass, main, days=call.data.get("days", 3),
                    dry_run=call.data.get("dry_run", False),
                )

        async def x_estimate_history(call: ServiceCall) -> dict:
            main = get_x_coordinator(call, energy=True)
            return await allocation_history(
                hass, main, period=call.data.get("period", "month"),
                start_time=call.data.get("start_time"),
                end_time=call.data.get("end_time"),
                time_zone=call.data.get("time_zone"),
            )

        hass.services.async_register(
            DOMAIN, "x_compute_heating_allocation", x_compute_estimates,
            schema=vol.Schema({**home,
                vol.Optional("days", default=3): vol.All(vol.Coerce(int), vol.Range(min=1, max=35)),
                vol.Optional("dry_run", default=False): bool,
            }), supports_response=SupportsResponse.OPTIONAL,
        )
        hass.services.async_register(
            DOMAIN, "x_heating_allocation_history", x_estimate_history,
            schema=vol.Schema({
                **home,
                vol.Optional("period", default="month"):
                    vol.In(["day", "week", "month", "year", "3years"]),
                vol.Optional("start_time"): str,
                vol.Optional("end_time"): str,
                vol.Optional("time_zone"): str,
            }),
            supports_response=SupportsResponse.ONLY,
        )

        async def x_reconcile_heating_allocation(call: ServiceCall) -> dict:
            """Compare the current Vaillant input with archived v2 allocations."""
            main = get_x_coordinator(call, energy=True)
            return await reconciliation_report(
                hass, main, date=call.data.get("date")
            )

        hass.services.async_register(
            DOMAIN, "x_reconcile_heating_allocation",
            x_reconcile_heating_allocation,
            schema=vol.Schema({
                **home,
                vol.Optional("date"): str,
            }),
            supports_response=SupportsResponse.ONLY,
        )

        async def x_apply_heating_allocation_cutoff(call: ServiceCall) -> dict:
            """Preview or perform ONLY the household's derived-v2 cleanup."""
            main = get_x_coordinator(call, energy=True)
            async with main.x_allocation_lock:
                return await configure_heating_allocation_cutoff(
                    hass, main,
                    date=call.data["date"],
                    dry_run=call.data.get("dry_run", True),
                    confirm_delete_pre_cutoff=call.data.get(
                        "confirm_delete_pre_cutoff", False
                    ),
                )

        hass.services.async_register(
            DOMAIN, "x_apply_heating_allocation_cutoff",
            x_apply_heating_allocation_cutoff,
            schema=vol.Schema({
                **home,
                vol.Required("date"): str,
                vol.Optional("dry_run", default=True): bool,
                vol.Optional("confirm_delete_pre_cutoff", default=False): bool,
            }),
            supports_response=SupportsResponse.ONLY,
        )

        async def x_scan_vaillant_hourly_quality(call: ServiceCall) -> dict:
            """Identify suspect uniformly distributed older Vaillant gas days."""
            get_x_coordinator(call, energy=True)
            return await detect_vaillant_hourly_start(
                hass,
                days=call.data.get("days", 120),
                tolerance_wh=call.data.get("tolerance_wh", 1.0),
                confirmation_days=call.data.get("confirmation_days", 3),
            )

        hass.services.async_register(
            DOMAIN, "x_scan_vaillant_hourly_quality",
            x_scan_vaillant_hourly_quality,
            schema=vol.Schema({
                **home,
                vol.Optional("days", default=120): vol.All(
                    vol.Coerce(int), vol.Range(min=3, max=365)
                ),
                vol.Optional("tolerance_wh", default=1.0): vol.All(
                    vol.Coerce(float), vol.Range(min=0, max=50)
                ),
                vol.Optional("confirmation_days", default=3): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=7)
                ),
            }),
            supports_response=SupportsResponse.OPTIONAL,
        )

        async def x_diagnose_unallocated(call: ServiceCall) -> dict:
            """Read-only local Recorder diagnostic, never changing estimates."""
            main = get_x_coordinator(call, energy=True)
            return await diagnose_unallocated(
                hass, main, days=call.data.get("days", 35),
                limit=call.data.get("limit", 30),
            )

        hass.services.async_register(
            DOMAIN, "x_diagnose_unallocated_heating", x_diagnose_unallocated,
            schema=vol.Schema({
                **home,
                vol.Optional("days", default=35): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=35)
                ),
                vol.Optional("limit", default=30): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=100)
                ),
            }), supports_response=SupportsResponse.ONLY,
        )

        async def x_radiator_capacities(call: ServiceCall) -> dict:
            """Show current tado room-to-physical-radiator mapping and rated W."""
            main = get_x_coordinator(call, energy=True)
            report = radiator_capacity_report(
                main.zones, main.config_entry.options.get("x_capacity_kw", {}),
                main.config_entry.options.get("x_radiator_room_mapping", {}),
                inventory=main.config_entry.options.get(INVENTORY_OPTION),
            )
            report["migration"] = getattr(main, "x_radiator_migration", {})
            return report

        async def x_apply_radiator_capacities(call: ServiceCall) -> dict:
            """Persist only safely matched nominal capacities; never write tado."""
            main = get_x_coordinator(call, energy=True)
            report = radiator_capacity_report(
                main.zones, main.config_entry.options.get("x_capacity_kw", {}),
                main.config_entry.options.get("x_radiator_room_mapping", {}),
                inventory=main.config_entry.options.get(INVENTORY_OPTION),
            )
            entry = main.config_entry
            values = dict(entry.options.get("x_capacity_kw", {}))
            overwrite = call.data.get("overwrite_existing", False)
            dry_run = call.data.get("dry_run", True)
            updates = []
            skipped = []
            for room in report["rooms"]:
                if room["status"] != "matched":
                    skipped.append({"room": room["room"], "reason": room["status"]})
                    continue
                rid = str(room["room_id"])
                if not overwrite and rid in values:
                    skipped.append({"room": room["room"], "reason": "existing_manual_override_preserved"})
                    continue
                value = round(float(room["rated_w"]) / 1000, 3)
                values[rid] = value
                updates.append({"room": room["room"], "room_id": room["room_id"], "kw": value})
            if not dry_run and updates:
                main.hass.config_entries.async_update_entry(
                    entry, options={**entry.options, "x_capacity_kw": values}
                )
                main.async_update_listeners()
            return {
                "status": "preview_only" if dry_run else "applied_locally",
                "updated_rooms": updates,
                "skipped_rooms": skipped,
                "radiator_heating_settings_changed": False,
                "boiler_settings_changed": False,
                "source_statistics_modified": False,
            }

        hass.services.async_register(
            DOMAIN, "x_radiator_capacity_report", x_radiator_capacities,
            schema=vol.Schema(home), supports_response=SupportsResponse.ONLY,
        )
        hass.services.async_register(
            DOMAIN, "x_apply_radiator_capacities", x_apply_radiator_capacities,
            schema=vol.Schema({
                **home,
                vol.Optional("dry_run", default=True): bool,
                vol.Optional("overwrite_existing", default=False): bool,
            }), supports_response=SupportsResponse.OPTIONAL,
        )

        async def x_assign_radiator_room(call: ServiceCall) -> dict:
            """Bind a named physical-room inventory group to one real tado room ID.

            This changes only Home Assistant's local estimate metadata; it does NOT
            change tado cloud schedules, devices, radiator valves or boiler flow.
            """
            main = get_x_coordinator(call, energy=True)
            room_id = str(call.data["room_id"])
            if room_id not in {str(z["id"]) for z in main.zones}:
                raise ServiceValidationError("Unknown tado room_id; call tado.x_list_rooms")
            requested = call.data["physical_room"]
            if requested != "auto" and requested not in inventory_group_ids(
                main.config_entry.options.get(INVENTORY_OPTION)
            ):
                raise ServiceValidationError("Unknown physical radiator room")
            current = dict(main.config_entry.options.get("x_radiator_room_mapping", {}))
            if requested == "auto":
                current.pop(room_id, None)
            else:
                if any(other_id != room_id and group == requested
                       for other_id, group in current.items()):
                    raise ServiceValidationError("That radiator room is assigned to another tado room")
                current[room_id] = requested
            main.hass.config_entries.async_update_entry(
                main.config_entry,
                options={**main.config_entry.options,
                         "x_radiator_room_mapping": current},
            )
            main.async_update_listeners()
            return {
                "status": "mapped_locally",
                "tado_room_id": int(room_id),
                "physical_room": requested,
                "radiator_ids": [] if requested == "auto" else list(
                    main.config_entry.options[INVENTORY_OPTION]["room_groups"][requested]["radiator_ids"]
                ),
                "boiler_settings_changed": False,
                "tado_settings_changed": False,
            }

        hass.services.async_register(
            DOMAIN, "x_assign_radiator_room", x_assign_radiator_room,
            schema=vol.Schema({
                **home,
                vol.Required("room_id"): vol.All(vol.Coerce(int), vol.Range(min=1)),
                vol.Required("physical_room"): str,
            }), supports_response=SupportsResponse.OPTIONAL,
        )
