"""Exercise the config flow with synthetic auth values and isolated API stubs.

No Home Assistant installation, cloud request or real credential is used.
The production flow runs unchanged; framework boundaries are small test doubles.
"""

import asyncio
from enum import Enum
import importlib.util
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import parse_qsl, urlsplit


SOURCE = Path(__file__).resolve().parents[1] / "custom_components/tado/config_flow.py"
PACKAGE = "_auth_log_privacy_test"
USER_CODE = "SYNTHETIC-CODE-7319"
VERIFICATION_URL = "https://activation.example.invalid/activate?user_code=" + USER_CODE
REFRESH_TOKEN = "synthetic-refresh-token-never-log"


class ActivationStatus(Enum):
    PENDING = 1
    COMPLETED = 2


class FlowBoundary:
    """Record the HA flow responses and identity checks used by this test."""

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__()

    def async_show_progress(self, **kwargs):
        return {"type": "progress", **kwargs}

    def async_show_progress_done(self, **kwargs):
        return {"type": "progress_done", **kwargs}

    def async_show_form(self, **kwargs):
        return {"type": "form", **kwargs}

    def async_create_entry(self, **kwargs):
        return {"type": "create_entry", **kwargs}

    async def async_set_unique_id(self, unique_id):
        self.unique_id = unique_id

    def _abort_if_unique_id_configured(self):
        self.checked_existing_id = True

    def _abort_if_unique_id_mismatch(self, **kwargs):
        self.checked_reauth_id = kwargs

    def _get_reauth_entry(self):
        return self.reauth_entry

    def async_update_reload_and_abort(self, entry, **kwargs):
        return {"type": "update_reload_abort", "entry": entry, **kwargs}


def load_flow(client):
    """Import only config_flow, restoring all fake global imports afterwards."""
    modules = {}

    def module(name, **members):
        result = ModuleType(name)
        result.__dict__.update(members)
        modules[name] = result
        return result

    module(PACKAGE).__path__ = []
    module(PACKAGE + ".const", CONF_FALLBACK="fallback",
           CONF_REFRESH_TOKEN="refresh_token", CONF_X_HOME_ENERGY="x_household_energy",
           CONF_X_LEGACY_ENERGY_PROBE="x_legacy_energy_probe",
           CONST_OVERLAY_TADO_DEFAULT="TADO_DEFAULT", CONST_OVERLAY_TADO_OPTIONS=[],
           DOMAIN="tado")
    module("PyTado").__path__ = []
    module("PyTado.exceptions", TadoException=type("TadoException", (Exception,), {}))
    module("PyTado.http", DeviceActivationStatus=ActivationStatus)
    module("PyTado.interface", Tado=lambda: client)
    module("voluptuous")
    # URL parsing is a library boundary, not the subject of these regressions.
    module("yarl", URL=lambda url: SimpleNamespace(query=dict(parse_qsl(urlsplit(url).query))))
    module("homeassistant").__path__ = []
    module("homeassistant.config_entries", SOURCE_REAUTH="reauth", ConfigEntry=object,
           ConfigFlow=FlowBoundary, ConfigFlowResult=dict, OptionsFlow=object)
    module("homeassistant.core", callback=lambda function: function)
    module("homeassistant.exceptions", HomeAssistantError=type("HomeAssistantError", (Exception,), {}))
    module("homeassistant.helpers").__path__ = []
    module("homeassistant.helpers.service_info").__path__ = []
    module("homeassistant.helpers.service_info.zeroconf", ATTR_PROPERTIES_ID="id",
           ZeroconfServiceInfo=object)
    spec = importlib.util.spec_from_file_location(PACKAGE + ".config_flow", SOURCE)
    result = importlib.util.module_from_spec(spec)
    modules[spec.name] = result
    with patch.dict(sys.modules, modules):
        spec.loader.exec_module(result)
    return result


class SyntheticTado:
    def __init__(self):
        self.status = ActivationStatus.PENDING
        self.fail_activation = False
        self.activation_calls = 0

    def device_verification_url(self):
        return VERIFICATION_URL

    def device_activation(self):
        self.activation_calls += 1
        if self.fail_activation:
            raise RuntimeError("synthetic activation failure")
        self.status = ActivationStatus.COMPLETED

    def device_activation_status(self):
        return self.status

    def get_refresh_token(self):
        return REFRESH_TOKEN

    def get_me(self):
        return {"homes": [{"id": 7319, "name": "Synthetic home"}]}


class AuthLogPrivacyTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client = SyntheticTado()
        self.module = load_flow(self.client)
        self.flow = self.module.TadoConfigFlow()
        self.flow.source = "user"
        self.activation_ready = asyncio.Event()
        self.tasks = []

        async def executor(function, *args):
            if function == self.client.device_activation:
                await self.activation_ready.wait()
            return function(*args)

        def create_task(coroutine):
            task = asyncio.create_task(coroutine)
            self.tasks.append(task)
            return task

        self.flow.hass = SimpleNamespace(async_add_executor_job=executor,
                                         async_create_task=create_task)

    async def asyncTearDown(self):
        for task in self.tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)

    def assert_private_values_absent(self, captured):
        rendered = "\n".join(captured.output)
        for private in (VERIFICATION_URL, USER_CODE, REFRESH_TOKEN):
            self.assertNotIn(private, rendered)

    async def start_and_check_ui(self):
        first = await self.flow.async_step_user()
        second = await self.flow.async_step_user()
        for response in (first, second):
            self.assertEqual(response["type"], "progress")
            self.assertEqual(response["progress_action"], "wait_for_device")
            self.assertEqual(response["description_placeholders"],
                             {"url": VERIFICATION_URL, "code": USER_CODE})
        self.assertIs(first["progress_task"], second["progress_task"])
        self.assertEqual(len(self.tasks), 1)

    async def finish_activation(self, expected_activation_calls=1):
        self.activation_ready.set()
        await self.flow.login_task
        self.assertEqual(await self.flow.async_step_user(),
                         {"type": "progress_done", "next_step_id": "finish_login"})
        self.assertEqual(self.client.activation_calls, expected_activation_calls)
        self.assertEqual(self.flow.refresh_token, REFRESH_TOKEN)
        return await self.flow.async_step_finish_login()

    async def test_initial_sign_in_keeps_ui_and_token_but_not_debug_secrets(self):
        with self.assertLogs(self.module._LOGGER, level="DEBUG") as captured:
            await self.start_and_check_ui()
            result = await self.finish_activation()
        self.assertEqual(result, {"type": "create_entry", "title": "Synthetic home",
                                  "data": {"refresh_token": REFRESH_TOKEN}})
        self.assertEqual(self.flow.unique_id, "7319")
        self.assertTrue(self.flow.checked_existing_id)
        self.assert_private_values_absent(captured)

    async def test_reauth_keeps_confirmation_ui_and_entry_update_private(self):
        self.flow.source = "reauth"
        self.flow.reauth_entry = object()
        with self.assertLogs(self.module._LOGGER, level="DEBUG") as captured:
            self.assertEqual(await self.flow.async_step_reauth({}),
                             {"type": "form", "step_id": "reauth_confirm"})
            response = await self.flow.async_step_reauth_confirm({})
            self.assertEqual(response["description_placeholders"],
                             {"url": VERIFICATION_URL, "code": USER_CODE})
            result = await self.finish_activation()
        self.assertEqual(result, {"type": "update_reload_abort",
                                  "entry": self.flow.reauth_entry,
                                  "data": {"refresh_token": REFRESH_TOKEN}})
        self.assertEqual(self.flow.checked_reauth_id, {"reason": "reauth_account_mismatch"})
        self.assert_private_values_absent(captured)

    async def test_activation_failure_and_retry_keep_timeout_and_ui_private(self):
        self.client.fail_activation = True
        with self.assertLogs(self.module._LOGGER, level="DEBUG") as captured:
            await self.start_and_check_ui()
            self.activation_ready.set()
            with self.assertRaises(self.module.CannotConnect):
                await self.flow.login_task
            self.assertEqual(await self.flow.async_step_user(),
                             {"type": "progress_done", "next_step_id": "timeout"})
            self.assertEqual(await self.flow.async_step_timeout(),
                             {"type": "form", "step_id": "timeout"})
            self.assertIsNone(self.flow.refresh_token)
            failed_task = self.flow.login_task
            self.client.fail_activation = False
            self.activation_ready.clear()
            retry = await self.flow.async_step_timeout({})
            self.assertIsNot(retry["progress_task"], failed_task)
            self.assertEqual(retry["description_placeholders"],
                             {"url": VERIFICATION_URL, "code": USER_CODE})
            result = await self.finish_activation(expected_activation_calls=2)
            self.assertEqual(result["data"], {"refresh_token": REFRESH_TOKEN})
            self.assertEqual(len(self.tasks), 2)
        self.assert_private_values_absent(captured)


if __name__ == "__main__":
    unittest.main()
