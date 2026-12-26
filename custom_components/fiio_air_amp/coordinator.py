"""Shared state of one amplifier."""

from collections.abc import Awaitable
import logging
from typing import TYPE_CHECKING

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_KEEP_CONNECTED,
    CONF_MAX_LEVEL,
    CONF_MAX_RISE,
    CONF_MOODE_HOST,
    CONF_MOODE_INPUT,
    CONF_RESTORE_LEVEL,
    CONF_STEP,
    DEFAULT_KEEP_CONNECTED,
    DEFAULT_MAX_LEVEL,
    DEFAULT_MAX_RISE,
    DEFAULT_RESTORE_LEVEL,
    DEFAULT_STEP,
    DOMAIN,
    NAME,
    POLL_INTERVAL,
    POLL_INTERVAL_CONNECTED,
    POLL_INTERVAL_MOODE,
)
from .moode import Moode, MoodeError
from .protocol import COMMUNICATION_ERRORS, AirAmp, Status, Track

if TYPE_CHECKING:
    from .tile import Tile

_LOGGER = logging.getLogger(__name__)

type AirAmpConfigEntry = ConfigEntry[AirAmpCoordinator]


class AirAmpCoordinator(DataUpdateCoordinator[Status]):
    """Share one client and publish only the state read from the amplifier."""

    config_entry: AirAmpConfigEntry

    def __init__(self, hass: HomeAssistant, entry: AirAmpConfigEntry) -> None:
        """Apply the options to the client."""
        options = entry.options
        connected = options.get(CONF_KEEP_CONNECTED, DEFAULT_KEEP_CONNECTED)
        super().__init__(
            hass,
            _LOGGER,
            name=NAME,
            config_entry=entry,
            update_interval=POLL_INTERVAL_CONNECTED if connected else POLL_INTERVAL,
            always_update=False,
        )
        self.volume_step = int(options.get(CONF_STEP, DEFAULT_STEP))
        self.amp = AirAmp(entry.data[CONF_HOST])
        self.amp.keep_connected = connected
        self.amp.max_level = int(options.get(CONF_MAX_LEVEL, DEFAULT_MAX_LEVEL))
        self.amp.max_rise = int(options.get(CONF_MAX_RISE, DEFAULT_MAX_RISE))
        self.amp.restore_level = options.get(CONF_RESTORE_LEVEL, DEFAULT_RESTORE_LEVEL)
        self.amp.listener = self.async_set_updated_data
        self.moode = MoodeCoordinator(hass, entry, self)
        self.tile: Tile | None = None

    async def _async_update_data(self) -> Status:
        try:
            return await self.amp.read()
        except COMMUNICATION_ERRORS as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="cannot_read",
                translation_placeholders={"error": type(err).__name__},
            ) from err

    async def async_command(self, operation: Awaitable[Status | None]) -> None:
        """Run a command and publish the state that the amplifier confirmed."""
        try:
            state = await operation
        except COMMUNICATION_ERRORS as err:
            _LOGGER.debug("Command failed: %r", err)
            await self.async_refresh()
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="not_confirmed"
            ) from err
        if state is not None:
            self.async_set_updated_data(state)


class MoodeCoordinator(DataUpdateCoordinator[Track | None]):
    """Follow moOde while the amplifier listens to it."""

    def __init__(
        self, hass: HomeAssistant, entry: AirAmpConfigEntry, amp: AirAmpCoordinator
    ) -> None:
        """Stay idle when no moOde is configured."""
        host = entry.options.get(CONF_MOODE_HOST)
        super().__init__(
            hass,
            _LOGGER,
            name="moOde",
            config_entry=entry,
            update_interval=POLL_INTERVAL_MOODE if host else None,
            always_update=False,
        )
        self._amp = amp
        self._input = int(entry.options.get(CONF_MOODE_INPUT, 1))
        self.client = Moode(async_get_clientsession(hass), host) if host else None

    @property
    def selected(self) -> bool:
        """Return True while the amplifier plays the input of moOde."""
        return self.client is not None and self._amp.data.input_id == self._input

    async def _async_update_data(self) -> Track | None:
        if not self.client or not self.selected:
            return None
        try:
            return await self.client.read()
        except MoodeError as err:
            raise UpdateFailed(str(err)) from err
