"""Shared state of one amplifier."""

import asyncio
from collections.abc import Coroutine
import logging
import time
from typing import TYPE_CHECKING

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_IR_BUTTON,
    CONF_IR_HOST,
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
from .power import Infrared, power_error
from .protocol import COMMUNICATION_ERRORS, LINK_ERRORS, AirAmp, Status, Track

if TYPE_CHECKING:
    from .tile import Tile

_LOGGER = logging.getLogger(__name__)

type AirAmpConfigEntry = ConfigEntry[AirAmpCoordinator]


class AirAmpCoordinator(DataUpdateCoordinator[Status | None]):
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
        self.ir = (
            Infrared(hass, options)
            if options.get(CONF_IR_HOST) or options.get(CONF_IR_BUTTON)
            else None
        )
        self._io = asyncio.Lock()
        self._switching = False
        self._next_power = 0.0
        self.volume_step = int(options.get(CONF_STEP, DEFAULT_STEP))
        self.amp = AirAmp(entry.data[CONF_HOST])
        self.amp.keep_connected = connected
        self.amp.max_level = int(options.get(CONF_MAX_LEVEL, DEFAULT_MAX_LEVEL))
        self.amp.max_rise = int(options.get(CONF_MAX_RISE, DEFAULT_MAX_RISE))
        self.amp.restore_level = options.get(CONF_RESTORE_LEVEL, DEFAULT_RESTORE_LEVEL)
        self.amp.listener = self.async_set_updated_data
        self.moode = MoodeCoordinator(hass, entry, self)
        self.tile: Tile | None = None

    async def _live(self, timeout: float) -> Status:
        """Bound a fresh read without leaving a pending response on the link."""
        try:
            async with asyncio.timeout(timeout):
                return await self.amp.read()
        except TimeoutError:
            self.amp.close()
            raise

    async def _read(self) -> Status | None:
        """None represents standby only when the independent sensor agrees."""
        if not self.ir:
            return await self.amp.read()
        try:
            return await self._live(5.5 if self.data is not None else 3.5)
        except LINK_ERRORS:
            if await self.ir.powered():
                raise
            self.amp.close()
            self.amp.state = None
            return None

    async def _async_update_data(self) -> Status | None:
        try:
            async with self._io:
                return await self._read()
        except (*COMMUNICATION_ERRORS, HomeAssistantError) as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="cannot_read",
                translation_placeholders={"error": type(err).__name__},
            ) from err

    async def async_power(self, on: bool, context: Context | None = None) -> None:
        """Never retry a toggle. Repeated commands for the same state are harmless."""
        if not self.ir:
            raise power_error("ir_unavailable")
        if self._switching:
            raise power_error("ir_busy")
        self._switching = True
        try:
            async with self._io:
                if not self.last_update_success:
                    raise power_error("ir_unavailable")
                if time.monotonic() < self._next_power:
                    if (self.data is not None) == on:
                        return
                    raise power_error("ir_busy")
                # A remote or a physical control may have changed the state
                # between polls. Reconcile both observations before the one pulse.
                current = await self._read()
                if (current is not None) == on:
                    self.async_set_updated_data(current)
                    return
                # A failed read has already required independent confirmation
                # of standby. A live amp still needs confirmation before standby.
                if current is not None and not await self.ir.powered():
                    raise power_error("ir_conflict")
                self._next_power = time.monotonic() + 12
                await self.ir.send(on, context)
                if on:
                    # USB usually returns several seconds before FiiO Link.
                    confirmed = await self._live(16)
                else:
                    self.amp.close()
                    self.amp.state = None
                    confirmed = None
                self.async_set_updated_data(confirmed)
        except COMMUNICATION_ERRORS as err:
            raise power_error() from err
        finally:
            self._switching = False

    async def async_command(
        self, operation: Coroutine[None, None, Status | None]
    ) -> None:
        """Run a command and publish the state that the amplifier confirmed."""
        if self._switching or self.data is None:
            operation.close()
            raise power_error("ir_busy" if self._switching else "ir_asleep")
        try:
            async with self._io:
                if self._switching or self.data is None:
                    raise power_error("ir_busy" if self._switching else "ir_asleep")
                state = await operation
        except COMMUNICATION_ERRORS as err:
            _LOGGER.debug("Command failed: %r", err)
            await self.async_refresh()
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="not_confirmed"
            ) from err
        finally:
            operation.close()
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
        return (
            self.client is not None
            and self._amp.data is not None
            and self._amp.data.input_id == self._input
        )

    async def _async_update_data(self) -> Track | None:
        if not self.client or not self.selected:
            return None
        try:
            return await self.client.read()
        except MoodeError as err:
            raise UpdateFailed(str(err)) from err
