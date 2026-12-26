"""The entities behind the accessories that Apple Home receives."""

from unittest.mock import MagicMock

from homeassistant.components.homekit.type_media_players import ReceiverMediaPlayer
from homeassistant.core import HomeAssistant
from pyhap.loader import Loader

from .test_integration import PLAYER, setup


def accessory(hass: HomeAssistant, kind, entity_id: str):
    """Build the real accessory without a network server."""
    driver = MagicMock()
    driver.loader = Loader()
    numbers = iter(range(1, 1000))
    driver.iid_storage.get_or_allocate_iid = lambda *args, **kwargs: next(numbers)
    item = kind(hass, driver, "FiiO", entity_id, 2, {})
    item.run()
    return item


async def test_one_percent_never_becomes_full_volume(
    hass: HomeAssistant, simulator
) -> None:
    """The bridge sends 1 for one percent, and Home Assistant reads 100 %."""
    await setup(hass)
    receiver = accessory(hass, ReceiverMediaPlayer, PLAYER)
    receiver.char_volume.client_update_value(1)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert simulator.volume <= 50


async def test_remote_volume_keys(hass: HomeAssistant, simulator) -> None:
    await setup(hass)
    receiver = accessory(hass, ReceiverMediaPlayer, PLAYER)
    receiver.char_volume_selector.client_update_value(0)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert simulator.volume == 31
    receiver.char_volume_selector.client_update_value(1)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert simulator.volume == 30
