"""Offline tests of automatic HA Area association and temperature references."""
from datetime import datetime, timedelta, timezone
import importlib.util
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace as NS
import unittest

ROOT = Path(__file__).resolve().parents[1] / "custom_components/tado"
PACKAGE = "area_reference_test"
pkg = ModuleType(PACKAGE)
pkg.__path__ = [str(ROOT)]
sys.modules[PACKAGE] = pkg
spec = importlib.util.spec_from_file_location(PACKAGE + ".area_reference", ROOT / "area_reference.py")
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)

NOW = datetime.now(timezone.utc)


def state(value, minutes=0, unit="°C", **attrs):
    return NS(state=str(value), last_reported=NOW-timedelta(minutes=minutes),
              attributes={"device_class": "temperature", "unit_of_measurement": unit, **attrs})


def entry(entity_id, area=None, device=None, platform="mqtt", disabled=None, category=None):
    return NS(entity_id=entity_id, area_id=area, device_id=device, platform=platform,
              disabled_by=disabled, entity_category=category, original_device_class="temperature")


class AreaDiscoveryTests(unittest.TestCase):
    def test_explicit_assignment_and_exact_fallback(self):
        areas = {"a": "Sample meeting room", "b": "Kitchen"}
        self.assertEqual(mod.resolve_room_area("Kitchen", NS(area_id="a"), NS(area_id="b"), [], areas), ("a", "climate_entity_area"))
        self.assertEqual(mod.resolve_room_area("Kitchen", None, NS(area_id="a"), [], areas), ("a", "tado_room_device_area"))
        self.assertEqual(mod.resolve_room_area("Kitchen", None, None, [NS(area_id="a")], areas), ("a", "physical_device_area"))
        self.assertEqual(mod.resolve_room_area("SAMPLE meeting-room", None, None, [], areas), ("a", "exact_area_name"))
        self.assertEqual(mod.resolve_room_area("living room", None, None, [], areas), (None, "no_area"))
        self.assertEqual(mod.resolve_room_area("Kitchen", None, None, [NS(area_id="a"), NS(area_id="b")], areas), (None, "conflicting_device_areas"))
        self.assertEqual(mod.resolve_room_area("Kitchen", None, None, [], {"a":"Kitchen","b":"KITCHEN"}), (None, "ambiguous_area_name"))

    def test_entity_overrides_device_area_and_filters(self):
        devices = {"d": NS(area_id="a")}
        entities = [
            entry("sensor.inherited", device="d"),
            entry("sensor.override", area="b", device="d"),
            entry("sensor.tado", area="a", platform="tado"),
            entry("sensor.disabled", area="a", disabled="user"),
            entry("sensor.diagnostic", area="a", category="diagnostic"),
            entry("sensor.derived_tado", area="a"),
            entry("sensor.humidity", area="a"),
            entry("sensor.unavailable", area="a"),
        ]
        states = {e.entity_id: state(20) for e in entities}
        states["sensor.derived_tado"] = state(20,tado_home_id="123")
        states["sensor.humidity"] = NS(attributes={"device_class":"humidity"})
        states["sensor.unavailable"] = state("unavailable")
        self.assertEqual(mod.automatic_candidates(entities,devices.get,states),
                         {"a":["sensor.inherited","sensor.unavailable"],"b":["sensor.override"]})

    def test_median_spread_and_stale(self):
        states = {"sensor.a":state(20), "sensor.b":state(22), "sensor.c":state(24),
                  "sensor.stale":state(99,120),"sensor.bad":state("unavailable")}
        report = mod.reference_report({}, list(states), states, NOW)
        self.assertEqual(report["reference"],22)
        self.assertEqual(report["spread"],4)
        self.assertEqual(report["valid_count"],3)
        self.assertEqual(len(report["sources"]),5)
        self.assertIsNone(report["readings_celsius"]["sensor.stale"])
        self.assertEqual(mod.reference_report({},["sensor.a","sensor.b"],states,NOW)["reference"],21)
        self.assertIsNone(mod.reference_report({},["sensor.bad"],states,NOW)["reference"])

    def test_towel_dryer_and_manual_exclusion(self):
        devices = {"d": NS(area_id="a", name="Vipera towel dryer")}
        entities = [entry("sensor.ambient", area="a"), entry("sensor.heater", device="d"),
                    entry("sensor.internal_temperature", area="a"), entry("sensor.room_temperature_maximum", area="a")]
        states = {e.entity_id: state(20) for e in entities}
        rejected = {}
        self.assertEqual(mod.automatic_candidates(entities, devices.get, states, rejected=rejected),
                         {"a": ["sensor.ambient"]})
        self.assertEqual(set(rejected["a"]), {"sensor.heater", "sensor.internal_temperature", "sensor.room_temperature_maximum"})
        report = mod.reference_report({"excluded": ["sensor.ambient"]}, ["sensor.ambient"], states, NOW)
        self.assertEqual(report["sources"], [])
        self.assertIsNone(report["reference"])

    def test_nonphysical_reference_never_auto_selected(self):
        for name in ("sensor.temperature_deficit", "sensor.independent_reference_temperature", "sensor.temperature_discrepancy"):
            self.assertFalse(mod.independent_candidate(entry(name, area="a"), state(0)))
        self.assertFalse(mod.independent_candidate(entry("sensor.renamed", area="a"),
                         state(22, measurement_role="aggregate", is_physical_measurement=False)))
        self.assertTrue(mod.independent_candidate(entry("sensor.real_temperature", area="a"), state(22)))
        states = {"sensor.temperature_deficit": state(0)}
        self.assertIsNone(mod.reference_report({"primary":"sensor.temperature_deficit"}, [], states, NOW)["reference"])

    def test_manual_primary_no_fallback(self):
        states={"sensor.a":state(20),"sensor.b":state(22),"sensor.old":state(21,120)}
        report=mod.reference_report({"primary":"sensor.a","additional":["sensor.b"]},["sensor.b"],states,NOW)
        self.assertEqual(report["mode"],"manual")
        self.assertEqual(report["reference"],20)
        self.assertEqual(report["spread"],2)
        self.assertEqual(report["automatic_candidates"],["sensor.b"])
        report=mod.reference_report({"primary":"sensor.old","additional":["sensor.b"]},["sensor.b"],states,NOW)
        self.assertIsNone(report["reference"])

    def test_shared_area_and_next_poll_registry_changes(self):
        # Exercise real discovery with fake HA registries, not a live HA server.
        areas={"a":NS(id="a",name="Kitchen"),"b":NS(id="b",name="Living")}
        room_devices={"7_1":NS(area_id="a"),"7_2":NS(area_id="a")}
        def get_room_device(identifier, entry_id):
            self.assertEqual(entry_id, "tado-config-entry")
            self.assertEqual(identifier[0], "tado")
            return room_devices.get(identifier[1])

        device_registry = NS(
            async_get={"d": NS(area_id="a")}.get,
            async_get_device_by_identifier=get_room_device,
        )
        entries={"sensor.a":entry("sensor.a",device="d")}
        entity_registry=NS(entities=entries,async_get_entity_id=lambda *args:None,async_get=lambda *args:None)
        modules={}
        ha=ModuleType("homeassistant");ha.__path__=[]
        helpers=ModuleType("homeassistant.helpers");helpers.__path__=[]
        modules["homeassistant"]=ha;modules["homeassistant.helpers"]=helpers
        for name,registry in (("area_registry",NS(areas=areas)),("device_registry",device_registry),("entity_registry",entity_registry)):
            module=ModuleType("homeassistant.helpers."+name);module.async_get=lambda hass,r=registry:r
            setattr(helpers,name,module);modules[module.__name__]=module
        from unittest.mock import patch
        main=NS(home_id=7,zones=[{"id":1,"type":"HEATING","name":"Kitchen"},{"id":2,"type":"HEATING","name":"Living"}],
                config_entry=NS(entry_id="tado-config-entry", options={}),last_successful_update=1)
        hass=NS(states={"sensor.a":state(20),"sensor.b":state(24)})
        with patch.dict(sys.modules,modules):
            discovery=mod.AreaReferenceDiscovery(hass,main)
            self.assertEqual(discovery.room(1)["area_resolution"],"shared_area")
            self.assertIsNone(discovery.room(1)["reference"])
            room_devices["7_2"].area_id="b"
            main.last_successful_update=2
            self.assertEqual(discovery.room(1)["sources"],["sensor.a"])
            entries["sensor.b"]=entry("sensor.b",area="a")
            main.last_successful_update=3
            self.assertEqual(discovery.room(1)["sources"],["sensor.a","sensor.b"])
            self.assertEqual(discovery.room(1)["reference"],22)
            main.config_entry.options[mod.REFERENCE_OPTION]={"1":{"primary":"sensor.a"}}
            self.assertEqual(discovery.room(1)["reference"],20)


if __name__ == "__main__":
    unittest.main()
