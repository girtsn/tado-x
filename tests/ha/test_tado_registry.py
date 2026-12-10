"""Exercise the published Tado discovery helper against real HA registries.

This is registry/API coverage; it does not set up Tado, authenticate or contact
any provider, and it does not claim complete integration/Recorder lifecycle.
"""

from types import SimpleNamespace

import pytest
from pytest_homeassistant.common import MockConfigEntry


@pytest.fixture
def setup(hass, area_registry, device_registry, entity_registry, tado_area):
    entry = MockConfigEntry(domain="tado", unique_id="synthetic-home-7319", data={})
    entry.add_to_hass(hass)
    ambient = MockConfigEntry(domain="renson_sense", unique_id="synthetic-ambient", data={})
    ambient.add_to_hass(hass)
    alpha = area_registry.async_create("Synthetic alpha area")
    beta = area_registry.async_create("Synthetic beta area")

    def device(identifier, *, owner=entry, area=alpha, name="Synthetic ambient device"):
        value = device_registry.async_get_or_create(
            config_entry_id=owner.entry_id, identifiers={identifier}, name=name,
        )
        return device_registry.async_update_device(value.id, area_id=area.id)

    def sensor(unique_id, *, parent=None, area=None, value="20", **attributes):
        item = entity_registry.async_get_or_create(
            "sensor", "renson_sense", unique_id, config_entry=ambient,
            device_id=parent.id if parent else None, suggested_object_id=unique_id,
            original_device_class="temperature", original_name="Synthetic temperature",
        )
        if area:
            item = entity_registry.async_update_entity(item.entity_id, area_id=area.id)
        hass.states.async_set(item.entity_id, value, {
            "device_class": "temperature", "unit_of_measurement": "°C", **attributes,
        })
        return item

    main = SimpleNamespace(
        home_id=7319, config_entry=entry, last_successful_update=1,
        zones=[{"id": 1, "type": "HEATING", "name": "Synthetic heating zone", "devices": []}],
    )
    return SimpleNamespace(
        entry=entry, ambient=ambient, alpha=alpha, beta=beta, device=device, sensor=sensor,
        main=main, discovery=tado_area.AreaReferenceDiscovery(hass, main),
    )


async def test_device_area_inheritance_and_entity_override_use_actual_getter(
    hass, device_registry, entity_registry, setup,
):
    s = setup
    s.device(("tado", "7319_1"))
    parent = s.device(("renson_sense", "synthetic-parent"), owner=s.ambient)
    overridden = s.sensor("synthetic_overridden", parent=parent, area=s.beta, value="20")
    independent = s.sensor("synthetic_independent", area=s.alpha, value="22")
    identity = {e.entity_id: e.unique_id for e in entity_registry.entities.values()}
    report = s.discovery.room(1)
    assert report["reference"] == 22
    assert report["sources"] == [independent.entity_id]

    entity_registry.async_update_entity(overridden.entity_id, area_id=None)
    assert s.discovery.room(1) is report, "Only the next normal poll invalidates discovery"
    s.main.last_successful_update += 1
    changed = s.discovery.room(1)
    assert changed["reference"] == 21
    assert changed["spread"] == 2
    assert set(changed["sources"]) == {overridden.entity_id, independent.entity_id}
    assert {e.entity_id: e.unique_id for e in entity_registry.entities.values()} == identity
    assert device_registry.async_get(parent.id).area_id == s.alpha.id


@pytest.mark.parametrize("physical_fallback", [False, True])
async def test_identifier_lookups_are_scoped_to_the_tado_config_entry(hass, device_registry, setup, physical_fallback):
    s = setup
    foreign = MockConfigEntry(domain="tado", unique_id="synthetic-other-home", data={})
    foreign.add_to_hass(hass)
    wrong_room = s.device(("tado", "7319_1"), owner=foreign, area=s.beta)
    sensor = s.sensor("synthetic_scoped_ambient", area=s.alpha)
    if physical_fallback:
        s.device(("tado", "synthetic-physical-a"))
        s.main.zones[0]["devices"] = [{"serialNumber": "synthetic-physical-a"}]
    report = s.discovery.room(1)
    if physical_fallback:
        assert report["area_resolution"] == "physical_device_area"
        assert report["reference"] == 20
        assert report["sources"] == [sensor.entity_id]
    else:
        assert report["area_resolution"] == "no_area"
        assert report["reference"] is None
        assert report["sources"] == []
    assert device_registry.async_get(wrong_room.id).config_entry_id == foreign.entry_id


async def test_device_removal_and_unavailable_state_do_not_become_zero(hass, device_registry, setup):
    s = setup
    s.device(("tado", "7319_1"))
    parent = s.device(("renson_sense", "synthetic-removable"), owner=s.ambient)
    item = s.sensor("synthetic_removable_temperature", parent=parent)
    assert s.discovery.room(1)["reference"] == 20
    hass.states.async_set(item.entity_id, "unavailable", {
        "device_class": "temperature", "unit_of_measurement": "°C",
    })
    s.main.last_successful_update += 1
    unavailable = s.discovery.room(1)
    assert unavailable["reference"] is None
    assert unavailable["valid_count"] == 0
    assert unavailable["readings_celsius"][item.entity_id] is None
    device_registry.async_remove_device(parent.id)
    await hass.async_block_till_done()
    s.main.last_successful_update += 1
    removed = s.discovery.room(1)
    assert removed["reference"] is None
    assert removed["sources"] == []


async def test_shared_area_is_ambiguous_with_real_registered_room_devices(setup):
    s = setup
    s.device(("tado", "7319_1"))
    s.device(("tado", "7319_2"))
    s.main.zones.append({"id": 2, "type": "HEATING", "name": "Synthetic second zone", "devices": []})
    s.sensor("synthetic_shared_area_temperature", area=s.alpha)
    for zone in (1, 2):
        report = s.discovery.room(zone)
        assert report["area_resolution"] == "shared_area"
        assert report["reference"] is None
        assert report["sources"] == []


async def test_appliance_and_nonphysical_values_are_rejected_after_registry_lookup(setup):
    s = setup
    s.device(("tado", "7319_1"))
    appliance = s.device(("renson_sense", "synthetic-appliance"), owner=s.ambient, name="Synthetic towel dryer")
    rejected = s.sensor("synthetic_appliance_temperature", parent=appliance, value="45")
    s.sensor("synthetic_derived_temperature", area=s.alpha, value="25",
             measurement_role="aggregate", is_physical_measurement=False)
    actual = s.sensor("synthetic_actual_ambient", area=s.alpha, value="21")
    report = s.discovery.room(1)
    assert report["reference"] == 21
    assert report["sources"] == [actual.entity_id]
    assert report["filtered_appliance_sources"] == [rejected.entity_id]
