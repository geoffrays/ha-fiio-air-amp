"""Local control of the FiiO AIR AMP."""

import logging
import os

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.importlib import async_import_module
from homeassistant.requirements import async_get_integration_with_requirements

from .const import CONF_TILE, DOMAIN
from .coordinator import AirAmpConfigEntry, AirAmpCoordinator

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.BUTTON, Platform.MEDIA_PLAYER, Platform.SELECT]


async def async_setup_entry(hass: HomeAssistant, entry: AirAmpConfigEntry) -> bool:
    """Read the amplifier, then create its entities."""
    coordinator = AirAmpCoordinator(hass, entry)
    entry.async_on_unload(coordinator.amp.close)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    if coordinator.moode.client:
        await coordinator.moode.async_refresh()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    if entry.options.get(CONF_TILE):
        await _async_start_tile(hass, entry)
    return True


async def _async_start_tile(hass: HomeAssistant, entry: AirAmpConfigEntry) -> None:
    """Publish the Apple Home tile. A failure must not stop the integration."""
    player = er.async_get(hass).async_get_entity_id(
        Platform.MEDIA_PLAYER, DOMAIN, entry.entry_id
    )
    assert player
    try:
        # Use the HomeKit library in the version that Home Assistant ships.
        await async_get_integration_with_requirements(hass, "homekit")
        module = await async_import_module(hass, f"{__name__}.tile")
        tile = module.Tile(hass, entry, player)
        await tile.async_start()
    except Exception:
        _LOGGER.exception("The Apple Home tile could not start")
        return
    entry.runtime_data.tile = tile


async def async_unload_entry(hass: HomeAssistant, entry: AirAmpConfigEntry) -> bool:
    """Remove the entities. The connection closes with the entry."""
    if tile := entry.runtime_data.tile:
        entry.runtime_data.tile = None
        await tile.async_stop()
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_migrate_entry(hass: HomeAssistant, entry: AirAmpConfigEntry) -> bool:
    """Stop using the IP address as an identifier (versions before 0.4.0)."""
    if entry.version > 1:
        return False
    if entry.minor_version < 2:
        hass.config_entries.async_update_entry(entry, unique_id=None, minor_version=2)
    return True


async def async_remove_entry(hass: HomeAssistant, entry: AirAmpConfigEntry) -> None:
    """Forget the pairing with Apple Home."""
    path = hass.config.path(".storage", f"{DOMAIN}.{entry.entry_id}.homekit")

    def remove() -> None:
        if os.path.exists(path):
            os.remove(path)

    await hass.async_add_executor_job(remove)
