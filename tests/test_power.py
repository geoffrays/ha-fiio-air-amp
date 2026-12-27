"""Infrared operation, including the actual HA HomeKit Bridge callbacks."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant.components.homekit.type_media_players import ReceiverMediaPlayer
from homeassistant.components.media_player import MediaPlayerEntityFeature
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
import pytest

from custom_components.fiio_air_amp.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.fiio_air_amp.power import Infrared, ir_address
from custom_components.fiio_air_amp.protocol import AirAmp, Status

from .test_homekit import accessory
from .test_integration import PLAYER, call, setup

HOST = "192.168.10.8"
STATUS = Status(20, 90, 1, False, "124")


@pytest.fixture
def infrared(monkeypatch):
    state = {"usb": True, "network": True, "calls": []}

    async def remote(self, mode):
        if mode != "status":
            state["calls"].append(mode)
            state["usb"] = state["network"] = mode == "on"
        if state["usb"] is None:
            raise HomeAssistantError("missing")
        return state["usb"]

    async def read(self):
        if not state["network"]:
            raise OSError("offline")
        return STATUS

    monkeypatch.setattr(Infrared, "_remote", remote)
    monkeypatch.setattr(AirAmp, "read", read)
    return state


async def test_bridge_cycle(hass, infrared):
    entry = await setup(hass, ir_host=HOST)
    receiver = accessory(hass, ReceiverMediaPlayer, PLAYER)
    entity = er.async_get(hass).async_get(PLAYER)
    receiver.char_active.client_update_value(0)
    await hass.async_block_till_done(wait_background_tasks=True)
    state = hass.states.get(PLAYER)
    assert state.state == "off"
    assert len(state.attributes["source_list"]) == 7
    assert "volume_raw" not in state.attributes
    assert receiver.char_active.value == 0
    await call(hass, "media_player", "turn_off", PLAYER)
    with pytest.raises(HomeAssistantError):
        await call(hass, "media_player", "turn_on", PLAYER)
    entry.runtime_data._next_power = 0
    receiver.char_active.client_update_value(1)
    await hass.async_block_till_done(wait_background_tasks=True)
    await call(hass, "media_player", "turn_on", PLAYER)
    assert infrared["calls"] == ["off", "on"]
    assert receiver.char_active.value == 1
    assert hass.states.get(PLAYER).attributes["volume_raw"] == 20
    assert er.async_get(hass).async_get(PLAYER).unique_id == entity.unique_id


async def test_start_in_standby(hass, infrared):
    infrared.update(network=False, usb=False)
    entry = await setup(hass, ir_host=HOST)
    assert hass.states.get(PLAYER).state == "off"
    assert hass.states.get("button.fiio_air_amp_volume_up").state == "unavailable"
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert diag["status"]["standby"] and HOST not in str(diag)
    await call(hass, "media_player", "turn_on", PLAYER)
    assert infrared["calls"] == ["on"]
    assert hass.states.get(PLAYER).state == "on"


async def test_missing_usb_never_toggles_live_amp(hass, infrared):
    infrared["usb"] = False
    await setup(hass, ir_host=HOST)
    with pytest.raises(HomeAssistantError):
        await call(hass, "media_player", "turn_off", PLAYER)
    assert not infrared["calls"]


@pytest.mark.parametrize("usb", [True, None])
async def test_network_loss_is_not_standby(hass, infrared, usb):
    entry = await setup(hass, ir_host=HOST)
    infrared.update(network=False, usb=usb)
    await entry.runtime_data.async_refresh()
    assert hass.states.get(PLAYER).state == "unavailable"
    assert not infrared["calls"]
    infrared["network"] = True
    await entry.runtime_data.async_refresh()
    assert hass.states.get(PLAYER).state == "on"


async def test_no_retry_after_lost_reply(hass, infrared):
    entry = await setup(hass, ir_host=HOST)
    send = AsyncMock(side_effect=TimeoutError)
    entry.runtime_data.ir.send = send
    for _ in range(2):
        with pytest.raises(HomeAssistantError):
            await call(hass, "media_player", "turn_off", PLAYER)
    send.assert_awaited_once()


async def test_concurrent_commands(hass, infrared):
    entry = await setup(hass, ir_host=HOST)
    coord = entry.runtime_data
    start, finish = asyncio.Event(), asyncio.Event()
    real_send = coord.ir.send

    async def send(*args):
        start.set()
        await finish.wait()
        await real_send(*args)

    coord.ir.send = send
    op = asyncio.create_task(coord.async_power(False))
    await asyncio.wait_for(start.wait(), 2)
    with pytest.raises(HomeAssistantError):
        await coord.async_power(False)
    finish.set()
    await op
    assert infrared["calls"] == ["off"]


async def test_config_preserves_entity_and_defaults(hass, infrared):
    entry = await setup(hass, max_level=35)

    def supports_power():
        return (
            hass.states.get(PLAYER).attributes["supported_features"]
            & MediaPlayerEntityFeature.TURN_ON
        )

    assert not supports_power()
    flow = hass.config_entries.options

    async def options():
        r = await flow.async_init(entry.entry_id)
        return (await flow.async_configure(r["flow_id"], {"next_step_id": "infrared"}))[
            "flow_id"
        ]

    f = await options()
    r = await flow.async_configure(f, {"ir_host": "127.0.0.1"})
    assert r["errors"]["ir_host"] == "invalid_host"
    r = await flow.async_configure(f, {"ir_host": HOST})
    await hass.async_block_till_done()
    assert supports_power() and not infrared["calls"]
    assert (
        len(
            [
                e
                for e in hass.states.async_entity_ids("media_player")
                if e.startswith(PLAYER)
            ]
        )
        == 1
    )
    await flow.async_configure(await options(), {})
    await hass.async_block_till_done()
    assert entry.options == {"max_level": 35} and not supports_power()


async def test_independent_button(hass, simulator):
    sensor = "binary_sensor.power"
    hass.states.async_set(sensor, "on")
    hass.states.async_set("button.ir", "unknown")
    sent = []

    async def send(service):
        sent.append(service.data["entity_id"])
        hass.states.async_set(sensor, "off")

    hass.services.async_register("button", "press", send)
    ir = Infrared(hass, {"ir_sensor": sensor, "ir_button": "button.ir"})
    await ir.send(False, None)
    await ir.send(False, None)
    assert sent == ["button.ir"]
    hass.states.async_set(sensor, "unavailable")
    with pytest.raises(HomeAssistantError):
        await ir.send(True, None)
    assert sent == ["button.ir"]


@pytest.mark.parametrize(
    "host", ["8.8.8.8", "127.0.0.1", "169.254.1.1", "-F", "::1", "10.0.1.2 -h"]
)
def test_flirc_address(host):
    with pytest.raises(ValueError):
        ir_address(host)


async def test_ssh_output_must_be_explicit(hass):
    ir = Infrared(hass, {"ir_host": HOST})
    proc = MagicMock(returncode=0)
    proc.communicate = AsyncMock(return_value=(b"unexpected", None))
    with patch("asyncio.create_subprocess_exec", return_value=proc) as ssh:
        with pytest.raises(HomeAssistantError):
            await ir.powered()
        assert "StrictHostKeyChecking=yes" in ssh.call_args.args
        assert ssh.call_args.args[-1] == "status"
        proc.communicate.return_value = (b"off", None)
        assert not await ir.powered()
        proc.returncode = 1
        with pytest.raises(HomeAssistantError):
            await ir.powered()
