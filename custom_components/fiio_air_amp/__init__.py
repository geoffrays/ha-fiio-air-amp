"""Local FiiO AIR AMP support for Home Assistant."""

from datetime import timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .protocol import AirAmp, ProtocolError, Status

DOMAIN = "fiio_air_amp"
NAME = "FiiO AIR AMP"
PLATFORMS = [Platform.MEDIA_PLAYER]
COMMUNICATION_ERRORS = (OSError, EOFError, ProtocolError)


class AmpCoordinator(DataUpdateCoordinator[Status]):
    """Share one client and publish only verified device state."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry):
        super().__init__(
            hass, logging.getLogger(__name__), name=NAME, config_entry=entry,
            update_interval=timedelta(seconds=15), always_update=False,
        )
        self.amp = AirAmp(entry.data[CONF_HOST])

    async def _async_update_data(self) -> Status:
        try:
            return await self.amp.read()
        except COMMUNICATION_ERRORS as exc:
            raise UpdateFailed(f"Cannot read AIR AMP status ({type(exc).__name__})") from exc

    async def command(self, operation, value) -> None:
        """Publish the confirmed state, even after a partially completed switch."""
        try:
            state = await operation(value)
        except COMMUNICATION_ERRORS as exc:
            try:
                self.async_set_updated_data(await self.amp.read())
            except COMMUNICATION_ERRORS as refresh_error:
                self.async_set_update_error(refresh_error)
            raise HomeAssistantError(
                f"AIR AMP {operation.__name__} could not be verified. Check the amplifier."
            ) from exc
        self.async_set_updated_data(state)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry[AmpCoordinator]) -> bool:
    coordinator = AmpCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry[AmpCoordinator]) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
