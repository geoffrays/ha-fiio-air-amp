"""The entities behind the accessories that Apple Home receives."""

from unittest.mock import MagicMock

from homeassistant.components.homekit.type_media_players import ReceiverMediaPlayer
from homeassistant.core import Context, HomeAssistant
from pyhap.loader import Loader
import pytest

from .test_integration import PLAYER, call, setup


def accessory(hass: HomeAssistant, kind, entity_id: str):
    """Build the real accessory without a network server."""
    driver = MagicMock()
    driver.loader = Loader()
    numbers = iter(range(1, 1000))
    driver.iid_storage.get_or_allocate_iid = lambda *args, **kwargs: next(numbers)
    item = kind(hass, driver, "FiiO", entity_id, 2, {})
    item.run()
    return item


@pytest.mark.parametrize(("start", "rise"), [(0, 20), (30, 20), (70, 20), (90, 0)])
async def test_one_percent_means_one_level(
    hass: HomeAssistant, simulator, start, rise
) -> None:
    """Inspect every write, including any transient jump before settling."""
    simulator.volume = start
    await setup(hass, max_rise=rise)
    receiver = accessory(hass, ReceiverMediaPlayer, PLAYER)
    receiver.char_volume.client_update_value(1)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert simulator.writes == [("0502", 1)]
    assert hass.states.get(PLAYER).attributes["volume_raw"] == 1


async def test_bridge_and_native_units_are_independent(hass, simulator) -> None:
    await setup(hass, max_rise=0, max_level=55)
    receiver = accessory(hass, ReceiverMediaPlayer, PLAYER)
    receiver.char_volume.client_update_value(0)
    await hass.async_block_till_done(wait_background_tasks=True)
    receiver.char_volume.client_update_value(1)
    await hass.async_block_till_done(wait_background_tasks=True)
    await call(hass, "media_player", "volume_set", PLAYER, volume_level=1.0)
    assert simulator.writes == [("0502", 0), ("0502", 1), ("0502", 55)]


async def test_rejected_bridge_percent_never_reaches_amp(hass, simulator) -> None:
    """A raw HAP percentage above 1 is rejected by HA before the entity."""
    await setup(hass)
    receiver = accessory(hass, ReceiverMediaPlayer, PLAYER)
    receiver.char_volume.client_update_value(25)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert simulator.writes == []
    receiver.char_volume.client_update_value(1)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert simulator.writes == [("0502", 1)]


@pytest.mark.parametrize(
    ("target", "service"), [(PLAYER, "volume_up"), ("media_player.other", "volume_set")]
)
async def test_other_homekit_events_do_not_change_units(
    hass, simulator, target, service
) -> None:
    await setup(hass)
    context = Context()
    hass.bus.async_fire(
        "homekit_state_change",
        {"entity_id": target, "service": service},
        context=context,
    )
    await hass.services.async_call(
        "media_player",
        "volume_set",
        {"entity_id": PLAYER, "volume_level": 1.0},
        context=context,
        blocking=True,
    )
    assert simulator.writes == [("0502", 50)]


async def test_bridge_source_change_stays_quiet(hass, simulator) -> None:
    simulator.volume = 70
    await setup(hass)
    receiver = accessory(hass, ReceiverMediaPlayer, PLAYER)
    receiver.char_input_source.client_update_value(receiver.sources.index("Optical"))
    await hass.async_block_till_done(wait_background_tasks=True)
    assert simulator.writes == [("0502", 1), ("0657", 2)]


async def test_remote_volume_keys(hass: HomeAssistant, simulator) -> None:
    await setup(hass)
    receiver = accessory(hass, ReceiverMediaPlayer, PLAYER)
    receiver.char_volume_selector.client_update_value(0)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert simulator.volume == 31
    receiver.char_volume_selector.client_update_value(1)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert simulator.volume == 30
