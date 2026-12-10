"""Use actual matched Core APIs and the candidate's real discovery modules."""

import importlib.util
from importlib import metadata
import os
from pathlib import Path
import sys
from types import ModuleType

import pytest


@pytest.fixture(autouse=True)
def matched_core():
    expected = os.environ.get("TEST_HA_VERSION", "2026.11.0")
    assert metadata.version("homeassistant") == expected
    assert metadata.version("pytest-homeassistant") == expected


@pytest.fixture
def hass_config_dir(hass_tmp_config_dir):
    return hass_tmp_config_dir


@pytest.fixture(scope="module")
def tado_area():
    source = Path(__file__).resolve().parents[2] / "custom_components/tado/area_reference.py"
    name = "_real_core_tado_contract"
    package = ModuleType(name)
    package.__path__ = [str(source.parent)]
    # Isolate real sibling imports from the unrelated cloud entry point.
    # Core, registries and state APIs are not stubbed or replaced.
    assert name not in sys.modules
    sys.modules[name] = package
    try:
        spec = importlib.util.spec_from_file_location(name + ".area_reference", source)
        result = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = result
        spec.loader.exec_module(result)
        yield result
    finally:
        for key in list(sys.modules):
            if key == name or key.startswith(name + "."):
                del sys.modules[key]


def pytest_sessionfinish(session, exitstatus):
    reporter = session.config.pluginmanager.get_plugin("terminalreporter")
    rejected = any(reporter.stats.get(key) for key in ("skipped", "xfailed", "xpassed"))
    if not session.testscollected or rejected:
        session.exitstatus = 1
