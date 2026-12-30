"""The Apple Home tile, with the real accessory library and no network."""

import os
from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant.loader import async_get_integration
import pytest

from custom_components.fiio_air_amp import tile as tile_module
from custom_components.fiio_air_amp.const import DOMAIN
from custom_components.fiio_air_amp.tile import clean_name

from .test_integration import setup

LINKED = "media_player.moode"


@pytest.fixture(autouse=True)
def _no_network(monkeypatch, tmp_path):
    """Keep the accessory server and its files inside the test."""
    monkeypatch.setattr(
        tile_module, "persist_path", lambda hass, entry_id: str(tmp_path / entry_id)
    )
    monkeypatch.setattr(tile_module, "SONG_DELAY", 0)
    with (
        patch.object(
            tile_module.zeroconf,
            "async_get_async_instance",
            AsyncMock(
                return_value=MagicMock(
                    async_register_service=AsyncMock(),
                    async_update_service=AsyncMock(),
                    async_unregister_service=AsyncMock(),
                    async_close=AsyncMock(),
                )
            ),
        ),
        patch.object(
            tile_module.network,
            "async_get_source_ip",
            AsyncMock(return_value="127.0.0.1"),
        ),
    ):
        yield


@pytest.fixture
async def published(hass, simulator):
    """Publish the tile with a player linked to USB."""
    hass.states.async_set(LINKED, "idle")
    entry = await setup(hass, tile=True, linked_players={"1": LINKED})
    yield entry, entry.runtime_data.tile
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def settle(hass) -> None:
    """Wait for the commands and the delayed title."""
    for _ in range(3):
        await hass.async_block_till_done(wait_background_tasks=True)
        async_fire(hass)


def async_fire(hass) -> None:
    """Move the clock past the short delay."""
    from datetime import timedelta

    from homeassistant.util import dt as dt_util
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=1))


def test_names() -> None:
    assert clean_name("Aja 🎷 (Live), Steely Dan") == "Aja (Live), Steely Dan"
    assert clean_name("AC/DC") == "AC DC"
    assert clean_name("...") == ""
    assert len(clean_name("mot " * 40)) <= 60


async def test_initial_state(published) -> None:
    accessory = published[1].accessory
    assert accessory.active.value == 1
    assert (accessory.input.value, accessory.volume.value) == (1, 33)
    assert [char.value for char in accessory.names.values()] == [
        "USB",
        "Optical",
        "Coaxial",
        "Line In",
        "Bluetooth",
        "Streaming",
        "Local playback",
    ]


async def test_song_replaces_the_input_name(hass, published, simulator) -> None:
    entry, tile = published
    names, state = tile.accessory.names, tile.driver.state
    version = state.config_version
    hass.states.async_set(
        LINKED, "playing", {"media_title": "Aja", "media_artist": "Steely Dan"}
    )
    await settle(hass)
    assert names[1].value == "Aja, Steely Dan"
    assert names[1].to_HAP()["description"] == "Aja, Steely Dan"
    assert state.config_version == version + 1
    hass.states.async_set(
        LINKED, "paused", {"media_title": "Aja", "media_artist": "Steely Dan"}
    )
    await settle(hass)
    assert state.config_version == version + 1
    simulator.input = 2
    await entry.runtime_data.async_refresh()
    await settle(hass)
    assert (names[1].value, names[2].value) == ("USB", "Optical")


async def test_volume_is_converted(hass, published, simulator) -> None:
    accessory = published[1].accessory
    accessory.volume.client_update_value(1)
    await settle(hass)
    assert simulator.volume == 1
    accessory.volume.client_update_value(20)
    await settle(hass)
    assert simulator.volume == 18


async def test_keys_mute_and_input(hass, published, simulator) -> None:
    tile = published[1]
    services = tile.accessory.services
    selector = next(
        c
        for s in services
        for c in s.characteristics
        if c.display_name == "VolumeSelector"
    )
    selector.client_update_value(0)
    await settle(hass)
    assert simulator.volume == 31
    selector.client_update_value(1)
    await settle(hass)
    assert simulator.volume == 30
    tile.accessory.mute.client_update_value(True)
    await settle(hass)
    assert (simulator.mute, tile.accessory.active.value) == (1, 1)
    tile.accessory.mute.client_update_value(False)
    await settle(hass)
    tile.accessory.input.client_update_value(7)
    await settle(hass)
    assert (simulator.input, simulator.volume) == (7, 1)


async def test_power_is_mute(hass, published, simulator) -> None:
    accessory = published[1].accessory
    accessory.active.client_update_value(0)
    await settle(hass)
    assert (simulator.mute, accessory.active.value) == (1, 0)
    accessory.active.client_update_value(1)
    await settle(hass)
    assert (simulator.mute, accessory.active.value) == (0, 1)


async def test_failed_command_restores_the_tile(hass, published, simulator) -> None:
    accessory = published[1].accessory
    simulator.faults["0716"] = "ignore"
    accessory.active.client_update_value(0)
    await settle(hass)
    assert (simulator.mute, accessory.active.value) == (0, 1)


async def test_remote_keys(hass, published, simulator) -> None:
    tile = published[1]
    tile.press_key(7)
    tile.press_key(7)
    await settle(hass)
    assert simulator.input == 2
    tile.press_key(6)
    await settle(hass)
    assert simulator.input == 1
    calls = []
    hass.services.async_register("media_player", "media_next_track", calls.append)
    tile.press_key(4)
    tile.press_key(15)
    await settle(hass)
    assert len(calls) == 1


async def test_tile_requirements(hass) -> None:
    """Declare the tile and QR libraries before the config entry starts."""
    integration = await async_get_integration(hass, DOMAIN)
    assert {"HAP-python>=5.0.0", "PyQRCode>=1.2.1", "base36>=0.1.1"} <= set(
        integration.requirements
    )
    assert "homekit" not in integration.dependencies


async def test_pairing(hass, published) -> None:
    """Pair the standalone tile without setting up HomeKit Bridge."""
    entry, tile = published
    assert "homekit" not in hass.config.components
    assert not tile.paired
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["menu_options"][0] == "pairing"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "pairing"}
    )
    assert result["description_placeholders"]["code"] == tile.code
    assert tile.uri.startswith("X-HM://")
    await hass.config_entries.options.async_configure(result["flow_id"], {})
    tile.driver.pair(b"5A7B2C3D-0000-4000-8000-000000000001", b"k" * 32, b"\x01")
    assert tile.paired
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert "pairing" not in result["menu_options"]


async def test_identity_survives_a_reload(hass, published) -> None:
    entry, tile = published
    before = (tile.driver.state.mac, entry.data["tile_port"])
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    tile = entry.runtime_data.tile
    assert (tile.driver.state.mac, entry.data["tile_port"]) == before


async def test_turn_on_from_the_options(hass, simulator) -> None:
    entry = await setup(hass)
    assert entry.runtime_data.tile is None
    flow = hass.config_entries.options
    result = await flow.async_init(entry.entry_id)
    result = await flow.async_configure(
        result["flow_id"], {"next_step_id": "apple_home"}
    )
    await flow.async_configure(result["flow_id"], {"tile": True})
    await hass.async_block_till_done()
    assert entry.runtime_data.tile.accessory
    await hass.config_entries.async_unload(entry.entry_id)


async def test_tile_failure_keeps_the_amplifier(hass, simulator) -> None:
    with patch.object(tile_module, "_free_port", side_effect=OSError):
        entry = await setup(hass, tile=True)
    assert entry.runtime_data.tile is None
    assert hass.states.get("media_player.fiio_air_amp").state == "on"


async def test_removal_forgets_the_pairing(hass, simulator) -> None:
    entry = await setup(hass)
    path = hass.config.path(".storage", f"fiio_air_amp.{entry.entry_id}.homekit")
    await hass.async_add_executor_job(os.makedirs, os.path.dirname(path), 0o700, True)
    await hass.async_add_executor_job(lambda: open(path, "w").close())
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert not os.path.exists(path)
