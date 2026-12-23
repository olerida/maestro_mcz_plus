"""Exercise the feed screw controls without sending real appliance commands."""

import asyncio
import logging
from time import time
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.maestro_mcz_plus.auger import PRELOAD_COMMAND, can_start_preload
from custom_components.maestro_mcz_plus.button import AugerPreload
from custom_components.maestro_mcz_plus.const import CONF_AUGER_PRELOAD, DOMAIN, SOURCE_DOMAIN


def make_stove():
    stamp = int(time() * 1000)
    sensor = SimpleNamespace(sensor_id=PRELOAD_COMMAND.sensor_id, enabled=True, type="boolean")
    group = SimpleNamespace(configuration_id=PRELOAD_COMMAND.config_id, configurations=[sensor])
    return SimpleNamespace(
        UniqueCode="test-stove",
        Name="Test stove",
        Model=SimpleNamespace(model_configurations=[group]),
        Status=SimpleNamespace(
            status_timestamp=stamp, is_connected=True, is_in_error=False,
            stato_stufa=0, fase_op=None, com_es_car_coclea=False, t_car_pel_man=120,
        ),
        State=SimpleNamespace(
            status_timestamp=stamp, is_connected=True, is_in_error=False,
            state="off", vel_real_ventola_fumi=0, vel_real_coclea=0,
        ),
        is_connected=True,
        get_device_info=lambda: {
            "identifiers": {(SOURCE_DOMAIN, "test-stove")}, "name": "Test stove",
        },
        activateProgram=AsyncMock(),
        refresh=AsyncMock(),
    )


@pytest.mark.parametrize("reading,key,value", [
    ("State", "state", "cooling-down"),
    ("State", "state", "standby"),
    ("State", "state", "turning-on"),
    ("State", "state", "feed-screw-loading"),
    ("State", "vel_real_ventola_fumi", 600),
    ("State", "vel_real_coclea", None),
    ("State", "is_connected", False),
    ("Status", "stato_stufa", False),
    ("Status", "fase_op", "turning-off"),
    ("Status", "is_in_error", True),
    ("Status", "status_timestamp", 0),
    ("Status", "t_car_pel_man", None),
    ("Status", "com_es_car_coclea", True),
])
def test_invalid_or_ineligible_reading_blocks_preload(reading, key, value):
    stove = make_stove()
    assert can_start_preload(stove)
    setattr(getattr(stove, reading), key, value)
    assert not can_start_preload(stove)


@pytest.mark.parametrize(("generation", "status_phase", "state_phase", "allowed"), [
    ("M2_PLUS", "off", "off", True),
    ("M2_PLUS", "off", "cooling-down", False),
    ("M2_PLUS", "turning-off", "off", False),
    ("M2_PLUS", None, "off", False),
    ("M1", "off", "off", False),
    (None, "off", "off", False),
])
def test_power_code_one_requires_confirmed_m2_plus_off_state(
    generation, status_phase, state_phase, allowed
):
    stove = make_stove()
    stove.model_generation = SimpleNamespace(name=generation)
    stove.Status.stato_stufa = 1
    stove.Status.fase_op = status_phase
    stove.State.state = state_phase
    assert can_start_preload(stove) is allowed


async def test_start_rechecks_target_stove_before_sending():
    stove = make_stove()
    stove.model_generation = SimpleNamespace(name="M2_PLUS")
    stove.Status.stato_stufa = 1
    stove.Status.fase_op = "off"
    control = AugerPreload(stove, PRELOAD_COMMAND)
    assert control.can_press(True)

    def refresh():
        stove.Status.fase_op = "turning-off"

    stove.refresh.side_effect = refresh
    with pytest.raises(ServiceValidationError, match="auger_start_blocked"):
        await control.press(True)
    stove.activateProgram.assert_not_awaited()


async def test_stop_can_interrupt_confirming_start():
    stove = make_stove()
    control = AugerPreload(stove, PRELOAD_COMMAND)
    start_sent = asyncio.Event()

    async def send(sensor, config, start):
        assert sensor == PRELOAD_COMMAND.sensor_id
        assert config == PRELOAD_COMMAND.config_id
        if start:
            start_sent.set()
        else:
            # Report a completed stop after the next device refresh.
            stamp = stove.Status.status_timestamp + 1
            stove.refresh.side_effect = lambda: report_off(stamp)

    def report_off(stamp):
        stove.Status.status_timestamp = stove.State.status_timestamp = stamp
        stove.Status.com_es_car_coclea = False
        stove.State.state = "off"
        stove.State.vel_real_coclea = 0

    stove.activateProgram.side_effect = send
    start_task = asyncio.create_task(control.press(True))
    async with asyncio.timeout(4):
        await start_sent.wait()
        assert control.can_press(False)
        assert not control.can_press(True)
        await control.press(False)
        await start_task
    assert [call.args[2] for call in stove.activateProgram.await_args_list] == [True, False]
    assert control.can_press(True)
    assert not control.can_press(False)


async def test_uncertain_start_can_still_be_stopped():
    stove = make_stove()
    control = AugerPreload(stove, PRELOAD_COMMAND)
    stove.activateProgram.side_effect = TimeoutError
    with pytest.raises(HomeAssistantError, match="auger_unconfirmed"):
        await control.press(True)
    assert control.can_press(False)
    assert not control.can_press(True)


async def test_start_requires_device_readback():
    stove = make_stove()
    control = AugerPreload(stove, PRELOAD_COMMAND)
    reads = 0

    def refresh():
        nonlocal reads
        reads += 1
        if reads == 2:
            stove.State.state = "feed-screw-loading"  # Phase alone on stale data is insufficient.
        elif reads == 3:
            stove.Status.status_timestamp += 1
            stove.State.status_timestamp = stove.Status.status_timestamp

    stove.refresh.side_effect = refresh
    await control.press(True)
    assert reads == 3
    stove.activateProgram.assert_awaited_once_with(
        PRELOAD_COMMAND.sensor_id, PRELOAD_COMMAND.config_id, True
    )
    assert control.can_press(False)


async def test_controls_require_stove_opt_in_and_follow_loading_state(hass):
    source = MockConfigEntry(domain=SOURCE_DOMAIN, entry_id="auger-source")
    source.add_to_hass(hass)
    stove = make_stove()
    coordinator = DataUpdateCoordinator(hass, logging.getLogger(__name__), name="auger", config_entry=source)
    coordinator.stove = stove
    hass.data[SOURCE_DOMAIN] = {source.entry_id: [coordinator]}
    entry = MockConfigEntry(domain=DOMAIN, data={"source_entry_id": source.entry_id})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert not hass.states.async_entity_ids("button")

    flow = await hass.config_entries.options.async_init(entry.entry_id)
    stove.model_generation = SimpleNamespace(name="M2_PLUS")
    stove.Status.stato_stufa = 1
    stove.Status.fase_op = "off"
    await hass.config_entries.options.async_configure(
        flow["flow_id"], {"advanced": False, CONF_AUGER_PRELOAD: [stove.UniqueCode]}
    )
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    start = registry.async_get_entity_id("button", DOMAIN, f"{stove.UniqueCode}-auger_start")
    stop = registry.async_get_entity_id("button", DOMAIN, f"{stove.UniqueCode}-auger_stop")
    assert hass.states.get(start).state != STATE_UNAVAILABLE
    assert hass.states.get(stop).state == STATE_UNAVAILABLE

    stove.State.state = "feed-screw-loading"
    coordinator.async_set_updated_data({})
    await hass.async_block_till_done()
    assert hass.states.get(start).state == STATE_UNAVAILABLE
    assert hass.states.get(stop).state != STATE_UNAVAILABLE
    stove.activateProgram.assert_not_awaited()
