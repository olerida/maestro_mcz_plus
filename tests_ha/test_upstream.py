"""Verify compatibility against published Maestro MCZ code with simulated replies."""

import json
import os
from datetime import UTC, datetime
from importlib import import_module
from pathlib import Path
from time import time
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant import loader
from homeassistant.components.button import DOMAIN as BUTTON
from homeassistant.components.number import DOMAIN as NUMBER
from homeassistant.components.switch import DOMAIN as SWITCH
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry

from custom_components.maestro_mcz_plus.auger import PRELOAD_COMMAND
from custom_components.maestro_mcz_plus.const import CONF_AUGER_PRELOAD, DOMAIN, SOURCE_DOMAIN
from custom_components.maestro_mcz_plus.recipes import FAMILY_IDS, IDS

CODE = "simulated-stove"


@pytest.fixture
def upstream(monkeypatch):
    """Use the unmodified integration from a Maestro MCZ release ZIP."""
    location = os.environ.get("MAESTRO_MCZ_TEST_SOURCE")
    if not location:
        pytest.skip("Set MAESTRO_MCZ_TEST_SOURCE to the extracted maestro_mcz component")

    import custom_components

    component = Path(location)
    version = json.loads((component / "manifest.json").read_text())["version"]
    monkeypatch.setattr(
        custom_components, "__path__", [*custom_components.__path__, str(component.parent)]
    )
    return version


def module(path):
    return import_module(f"custom_components.maestro_mcz.{path}")


@pytest.fixture
async def cloud_account(hass, upstream):
    """Set up real model parsing, Cloud commands and response handling offline."""
    modern = upstream.startswith("2.0.")
    integration = await loader.async_get_integration(hass, SOURCE_DOMAIN)
    integration.manifest["version"] = upstream
    maestro = module("maestro")
    response_path = "maestro.cloud.responses" if modern else "maestro.controller.responses"
    Model = module(f"{response_path}.model").Model
    StoveInfo = module(f"{response_path}.stove_info").StoveInfo
    Status = module(f"{response_path}.status").Status
    State = module(f"{response_path}.state").State
    coordinator_module = module("coordinator")
    config_id, family = next(iter(FAMILY_IDS.items()))
    ids = {key: (choices & family).pop() for key, choices in IDS.items()}
    recipe_model = [
        {"sensor_id": sensor_id, "sensor_name": key, "enabled": True,
         "type": "int" if key in ("pellet", "active_value") else "boolean", "min": -3, "max": 3}
        for key, sensor_id in ids.items()
    ]
    controller = MagicMock()
    if modern:
        lifecycle = module("maestro.cloud.controller.lifecycle").CloudDeviceLifecycle()
        controller.lifecycle_for.return_value = lifecycle
    controller.do_ping_for_stove = AsyncMock()
    controller.get_stove_model_for_stove = AsyncMock(return_value=Model({
        "model_name": "Test stove",
        "model_configurations": [
            {"configuration_id": config_id, "configuration_name": "Recipes", "configurations": recipe_model},
            {"configuration_id": PRELOAD_COMMAND.config_id, "configuration_name": "Preload",
             "configurations": [
                 {"sensor_id": PRELOAD_COMMAND.sensor_id, "sensor_name": "preload",
                  "enabled": True, "type": "boolean"},
             ]},
        ],
    }, True))
    stamp = int(time() * 1000)
    controller.get_stove_status_for_stove = AsyncMock(return_value=Status({
        "is_connected": True, "is_in_error": False, "status_timestamp": stamp,
        "stato_stufa": 0, "com_es_car_coclea": False, "t_car_pel_man": 120,
        "pos_ric_flu": 1, "act": False, "mod_ada_on": False,
    }, True))
    controller.get_stove_state_for_stove = AsyncMock(return_value=State({
        "is_connected": True, "is_in_error": False, "status_timestamp": stamp,
        "state": "off", "pos_ric_pel": 0, "potenza_att": 0, "temp_fumi": 35,
        "vel_real_ventola_fumi": 0, "vel_real_coclea": 0,
    }, True))

    async def write(device, model, group, sensor_set, commands, done):
        state = vars(controller.get_stove_state_for_stove.return_value).copy()
        status = vars(controller.get_stove_status_for_stove.return_value).copy()
        if group == config_id:
            updates = {item.SensorId: item.Value for item in commands}
            if ids["pellet"] in updates:
                state["pos_ric_pel"] = updates[ids["pellet"]]
            if ids["active_value"] in updates:
                assert list(updates) == [ids["active_value"], ids["active_enabled"]]
                status["pos_ric_flu"] = updates[ids["active_value"]]
                status["act"] = updates[ids["active_enabled"]]
            if ids["adaptive"] in updates:
                status["mod_ada_on"] = updates[ids["adaptive"]]
        else:
            assert group == PRELOAD_COMMAND.config_id
            command, = commands
            assert command.SensorId == PRELOAD_COMMAND.sensor_id
            state["state"] = "feed-screw-loading" if command.Value else "off"
            status["com_es_car_coclea"] = command.Value
        state["status_timestamp"] = status["status_timestamp"] = state["status_timestamp"] + 1
        controller.get_stove_state_for_stove.return_value = State(state, True)
        controller.get_stove_status_for_stove.return_value = Status(status, True)
        if done:
            done()

    controller.activate_program_with_commands_for_stove = AsyncMock(side_effect=write)
    stove = maestro.MaestroStove(controller, StoveInfo({"Node": {
        "Id": "test-id", "Name": "Test stove", "UniqueCode": CODE,
        "ModelId": "test-model", "SensorSetTypeId": "test-sensors",
    }}))
    await stove.async_init()
    await stove.refresh()
    account_module = module("maestro.cloud.account" if modern else "maestro.account")
    account = account_module.MaestroAccount(controller, [stove])
    entry = MockConfigEntry(domain=SOURCE_DOMAIN, state=ConfigEntryState.LOADED)
    entry.add_to_hass(hass)
    coordinator = coordinator_module.MczAccountCoordinator(hass, entry, "test", account)
    async def publish_cloud():
        await stove.refresh()
        coordinator.async_set_updated_data(None)

    coordinator.update_data_after_set = AsyncMock(side_effect=publish_cloud)
    coordinator.async_refresh = AsyncMock(side_effect=publish_cloud)
    entry.runtime_data = coordinator_module.MczRuntimeData(account, coordinator)
    yield entry, coordinator, stove, controller
    await coordinator.async_shutdown()


async def setup_plus(hass, source_entry):
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"source_entry_id": source_entry.entry_id, "advanced": True},
        options={CONF_AUGER_PRELOAD: [CODE]},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def entity(hass, domain, suffix):
    return er.async_get(hass).async_get_entity_id(domain, DOMAIN, f"{CODE}-{suffix}")


async def test_cloud_recipe_and_preload_use_real_upstream_commands(hass, cloud_account):
    source_entry, _, _, controller = cloud_account
    await setup_plus(hass, source_entry)
    pellet = entity(hass, NUMBER, "recipe-pellet")
    active = entity(hass, NUMBER, "recipe-active_value")
    active_enabled = entity(hass, SWITCH, "recipe-active_enabled")
    adaptive = entity(hass, SWITCH, "recipe-adaptive")
    start = entity(hass, BUTTON, "auger_start")
    stop = entity(hass, BUTTON, "auger_stop")
    assert hass.states.get(pellet).state == "0"
    await hass.services.async_call(NUMBER, "set_value", {"entity_id": pellet, "value": 2}, blocking=True)
    assert hass.states.get(pellet).state == "2"
    await hass.services.async_call(SWITCH, "turn_on", {"entity_id": active_enabled}, blocking=True)
    assert hass.states.get(active).state == "1"
    assert hass.states.get(active_enabled).state == "on"
    await hass.services.async_call(NUMBER, "set_value", {"entity_id": active, "value": -2}, blocking=True)
    assert hass.states.get(active).state == "-2"
    assert hass.states.get(active_enabled).state == "on"
    await hass.services.async_call(SWITCH, "turn_on", {"entity_id": adaptive}, blocking=True)
    assert hass.states.get(adaptive).state == "on"
    for button in (start, stop):
        await hass.services.async_call(BUTTON, "press", {"entity_id": button}, blocking=True)
    assert controller.activate_program_with_commands_for_stove.await_count == 6


async def test_existing_plus_entities_follow_ble_and_resume_cloud(hass, cloud_account, upstream):
    if upstream.startswith("1.9."):
        pytest.skip("Bluetooth is available from Maestro MCZ 2.0")

    source_entry, coordinator, stove, controller = cloud_account
    plus_entry = MockConfigEntry(
        domain=DOMAIN, data={"source_entry_id": source_entry.entry_id, "advanced": True},
        options={CONF_AUGER_PRELOAD: [CODE]},
    )
    plus_entry.add_to_hass(hass)
    registry = er.async_get(hass)
    exhaust = registry.async_get_or_create(
        "sensor", DOMAIN, f"{CODE}-temp_fumi", config_entry=plus_entry,
        suggested_object_id="keep_my_exhaust",
    ).entity_id
    registry.async_get_or_create("sensor", SOURCE_DOMAIN, f"{CODE}-temp_fumi", config_entry=source_entry)
    assert await hass.config_entries.async_setup(plus_entry.entry_id)
    await hass.async_block_till_done()
    pellet = entity(hass, NUMBER, "recipe-pellet")
    start = entity(hass, BUTTON, "auger_start")
    power = entity(hass, "sensor", "potenza_att")
    assert float(hass.states.get(exhaust).state) == 35

    stove.set_cloud_enabled(False)
    ble_connected = True
    physical = coordinator._stoves[CODE] = module("coordinator")._create_stove(
        stove, lambda: True, lambda: ble_connected, lambda: None
    )
    capture = module("maestro.ble.controller.controller_interface").BleRegisterValues(
        709, (425,), datetime.now(UTC), "live"
    )
    data = module("maestro.ble.data").BleData((capture,))
    operations = module("maestro.ble.features").BleOperations()
    cloud_features = physical.features
    physical.features = operations.prepare(
        cloud_features, connected=lambda: ble_connected, data=data, write=AsyncMock(),
    )
    operations.publish_measurements(data)
    coordinator.async_set_updated_data(None)
    await hass.async_block_till_done()
    assert float(hass.states.get(exhaust).state) == 42.5
    assert entity(hass, "sensor", "temp_fumi") == exhaust
    for item in (power, pellet, start):
        assert hass.states.get(item).state == STATE_UNAVAILABLE
    components = hass.data["entity_components"]
    with pytest.raises(HomeAssistantError):
        await components[NUMBER].get_entity(pellet).async_set_native_value(2)
    with pytest.raises(HomeAssistantError):
        await components[BUTTON].get_entity(start).async_press()
    controller.activate_program_with_commands_for_stove.assert_not_called()

    operations.invalidate_measurements()
    coordinator.async_set_updated_data(None)
    assert hass.states.get(exhaust).state == STATE_UNAVAILABLE
    operations.publish_measurements(data)

    # A BLE-only startup can retain the physical stove without a Cloud account.
    coordinator._account = None
    assert await hass.config_entries.async_reload(plus_entry.entry_id)
    await hass.async_block_till_done()
    assert float(hass.states.get(exhaust).state) == 42.5
    assert hass.states.get(pellet).state == STATE_UNAVAILABLE

    ble_connected = False
    coordinator._account = source_entry.runtime_data.account
    stove.set_cloud_enabled(True, observations_only=True)
    await stove.refresh()
    coordinator.async_set_updated_data(None)
    assert hass.states.get(exhaust).state == STATE_UNAVAILABLE
    assert hass.states.get(pellet).state == STATE_UNAVAILABLE

    stove.set_cloud_enabled(True)
    physical.features = cloud_features
    await stove.refresh()
    coordinator.async_set_updated_data(None)
    await hass.async_block_till_done()
    assert float(hass.states.get(exhaust).state) == 35
    assert hass.states.get(pellet).state == "0"
