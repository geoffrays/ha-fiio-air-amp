"""A receiver tile for Apple Home, published by this integration.

The HomeKit Bridge of Home Assistant cannot show what is playing on a receiver.
Apple Home writes the name of the selected input under the name of the tile, so
this accessory gives that input the title of the current song.
"""

from collections.abc import Awaitable, Callable
from contextlib import suppress
import logging
import os
import re
import socket
from typing import Any

from homeassistant.components import network, persistent_notification, zeroconf
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import instance_id
from homeassistant.helpers.event import async_call_later, async_track_state_change_event
from homeassistant.helpers.storage import STORAGE_DIR
from pyhap.accessory import Accessory
from pyhap.accessory_driver import AccessoryDriver
from pyhap.util import callback as pyhap_callback, generate_mac

from .const import CONF_TILE_PORT, DOMAIN, NAME
from .coordinator import AirAmpConfigEntry
from .protocol import source_names

_LOGGER = logging.getLogger(__name__)

CATEGORY_RECEIVER = 34
FIRST_PORT = 21100
SONG_DELAY = 1.5
KEY_UP, KEY_DOWN, KEY_LEFT, KEY_RIGHT, KEY_SELECT, KEY_PLAY_PAUSE = 4, 5, 6, 7, 8, 11
SONG_STATES = {"playing", "paused", "buffering"}


def persist_path(hass: HomeAssistant, entry_id: str) -> str:
    """Return the file that holds the pairing."""
    return hass.config.path(STORAGE_DIR, f"{DOMAIN}.{entry_id}.homekit")


def clean_name(value: str) -> str:
    """Keep what Apple Home accepts in a name."""
    value = re.sub(r"[^\w\s'’.,&()-]|_", " ", value)
    value = re.sub(r"\s+", " ", value).strip(" '’.,&(-")
    if len(value) > 60:
        value = value[:60].rsplit(" ", 1)[0].rstrip(" '’.,&(-")
    return value


def _free_port() -> int:
    for port in range(FIRST_PORT, FIRST_PORT + 100):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as candidate:
            candidate.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            with suppress(OSError):
                candidate.bind(("", port))
                return port
    raise OSError("No free port for the Apple Home tile")


class _Driver(AccessoryDriver):
    """Tell the tile when a pairing starts or ends."""

    on_pairing: Callable[[], None]

    @pyhap_callback
    def pair(self, *args: Any) -> bool:
        success = super().pair(*args)
        self.on_pairing()
        return success

    @pyhap_callback
    def unpair(self, client_uuid: Any) -> None:
        super().unpair(client_uuid)
        self.on_pairing()


class Receiver(Accessory):
    """Inputs, volume keys, mute and the current song."""

    category = CATEGORY_RECEIVER

    def __init__(self, driver: AccessoryDriver, tile: Tile) -> None:
        """Declare the services in a fixed order, which HomeKit relies on."""
        super().__init__(driver, NAME, aid=1)
        firmware = tile.coordinator.data.firmware if tile.coordinator.data else None
        self.set_info_service(
            manufacturer="FiiO",
            model="AIR AMP",
            serial_number=driver.state.mac,
            firmware_revision=firmware if firmware and firmware.isdigit() else "1",
        )
        television = self.add_preload_service("Television", ["RemoteKey"])
        self.set_primary_service(television)
        television.configure_char("ConfiguredName", value=NAME)
        television.configure_char("SleepDiscoveryMode", value=1)
        television.configure_char("RemoteKey", setter_callback=tile.press_key)
        self.active = television.configure_char(
            "Active", value=1, setter_callback=tile.set_active
        )
        self.input = television.configure_char(
            "ActiveIdentifier",
            value=tile.coordinator.data.input_id if tile.coordinator.data else 1,
            setter_callback=tile.set_input,
        )
        speaker = self.add_preload_service(
            "TelevisionSpeaker",
            ["Name", "Active", "VolumeControlType", "VolumeSelector", "Volume"],
        )
        television.add_linked_service(speaker)
        speaker.configure_char("Name", value=f"{NAME} Volume")
        speaker.configure_char("Active", value=1)
        speaker.configure_char("VolumeControlType", value=1)
        speaker.configure_char("VolumeSelector", setter_callback=tile.step)
        self.volume = speaker.configure_char("Volume", setter_callback=tile.set_volume)
        self.mute = speaker.configure_char("Mute", setter_callback=tile.set_mute)
        self.names = {}
        for code, name in tile.sources.items():
            service = self.add_preload_service(
                "InputSource", ["Identifier", "Name"], unique_id=code
            )
            television.add_linked_service(service)
            service.configure_char("Identifier", value=code)
            service.configure_char("Name", value=name)
            service.configure_char("IsConfigured", value=1)
            service.configure_char("InputSourceType", value=0)
            service.configure_char("CurrentVisibilityState", value=0)
            self.names[code] = service.configure_char("ConfiguredName", value=name)

    def setup_message(self) -> None:
        """Do not print the pairing code. The options and a notification show it."""


class Tile:
    """Connect the accessory to the amplifier."""

    def __init__(self, hass: HomeAssistant, entry: AirAmpConfigEntry, player: str):
        """Keep the entity whose title is shown."""
        self.hass = hass
        self.entry = entry
        self.coordinator = entry.runtime_data
        self.sources = source_names(hass.config.language)
        self.driver: _Driver | None = None
        self.accessory: Receiver | None = None
        self._player = player
        self._off = False
        self._switching = False
        self._song: str | None = None
        self._cancel_song: Callable[[], None] | None = None
        self._remove: list[Callable[[], None]] = []

    # Life cycle

    def _create(self, address: str, port: int, zeroconf_instance: Any, uuid: str):
        path = persist_path(self.hass, self.entry.entry_id)
        driver = _Driver(
            loop=self.hass.loop,
            address=address,
            port=port,
            persist_file=path,
            mac=generate_mac(),
            async_zeroconf_instance=zeroconf_instance,
            zeroconf_server=f"{uuid}-fiio-hap.local.",
        )
        driver.on_pairing = self._pairing_changed
        if os.path.exists(path):
            driver.load()
        return driver

    async def async_start(self) -> None:
        """Publish the tile."""
        hass = self.hass
        if (port := self.entry.data.get(CONF_TILE_PORT)) is None:
            port = await hass.async_add_executor_job(_free_port)
            hass.config_entries.async_update_entry(
                self.entry, data={**self.entry.data, CONF_TILE_PORT: port}
            )
        self.driver = await hass.async_add_executor_job(
            self._create,
            await network.async_get_source_ip(hass),
            port,
            await zeroconf.async_get_async_instance(hass),
            await instance_id.async_get(hass),
        )
        self.accessory = Receiver(self.driver, self)
        self.driver.add_accessory(self.accessory)
        self._update()
        await self.driver.async_start()
        await hass.async_add_executor_job(self.driver.persist)
        self._remove = [
            self.coordinator.async_add_listener(self._update),
            async_track_state_change_event(hass, self._player, self._player_changed),
        ]
        self._schedule_song()
        self._pairing_changed()

    async def async_stop(self) -> None:
        """Withdraw the tile and keep its pairing."""
        for remove in self._remove:
            remove()
        if self._cancel_song:
            self._cancel_song()
        persistent_notification.async_dismiss(self.hass, self._notification)
        if self.driver:
            await self.driver.async_stop()

    # Pairing

    @property
    def _notification(self) -> str:
        return f"{DOMAIN}_{self.entry.entry_id}"

    @property
    def paired(self) -> bool:
        """Return True when an Apple Home controls the tile."""
        return bool(self.driver and self.driver.state.paired)

    @property
    def code(self) -> str:
        """Return the pairing code."""
        assert self.driver
        return self.driver.state.pincode.decode()

    @property
    def uri(self) -> str:
        """Return the content of the QR code."""
        assert self.accessory
        return self.accessory.xhm_uri()

    @callback
    def _pairing_changed(self) -> None:
        if self.paired:
            persistent_notification.async_dismiss(self.hass, self._notification)
            return
        french = self.hass.config.language.startswith("fr")
        message = (
            f"Code de jumelage : **{self.code}**\n\nLe QR code se trouve dans les "
            "options de l’intégration FiiO AIR AMP."
            if french
            else f"Pairing code: **{self.code}**\n\nThe QR code is in the options "
            "of the FiiO AIR AMP integration."
        )
        persistent_notification.async_create(
            self.hass, message, f"{NAME} · Apple Home", self._notification
        )

    # From the amplifier to Apple Home

    @callback
    def _update(self) -> None:
        if not self.accessory or not self.coordinator.last_update_success:
            return
        data = self.coordinator.data
        if self.coordinator.ir:
            self.accessory.active.set_value(int(data is not None))
        if data is None:
            return
        if not data.muted:
            self._off = False
        if not self.coordinator.ir:
            self.accessory.active.set_value(0 if self._off else 1)
        self.accessory.mute.set_value(bool(data.muted))
        self.accessory.volume.set_value(round(data.volume * 100 / data.maximum))
        if data.input_id in self.sources:
            self.accessory.input.set_value(data.input_id)

    @callback
    def _player_changed(self, event: Event[EventStateChangedData]) -> None:
        self._schedule_song()

    @callback
    def _schedule_song(self) -> None:
        # Title and artist can arrive one after the other.
        if self._cancel_song:
            self._cancel_song()
        self._cancel_song = async_call_later(self.hass, SONG_DELAY, self._publish_song)

    def _song_name(self) -> str | None:
        state = self.hass.states.get(self._player)
        if state is None or state.state not in SONG_STATES:
            return None
        parts = (state.attributes.get(key) for key in ("media_title", "media_artist"))
        return clean_name(", ".join(part for part in parts if part)) or None

    @callback
    def _publish_song(self, _now: Any) -> None:
        self._cancel_song = None
        assert self.accessory and self.driver
        current = self.coordinator.data.input_id if self.coordinator.data else None
        song = self._song_name()
        changed = False
        for code, char in self.accessory.names.items():
            name = song if song and code == current else self.sources[code]
            if char.value != name:
                char.set_value(name)
                # A new description makes the home hub read the names again.
                char.display_name = name
                changed = True
        if changed:
            _LOGGER.debug("Input %s is now shown as %s", current, song)
            self.driver.state.increment_config_version()
            self.driver.async_persist()
            self.driver.async_update_advertisement()

    # From Apple Home to the amplifier

    @callback
    def _run(self, operation: Awaitable[Any]) -> None:
        async def run() -> None:
            try:
                await operation
            except HomeAssistantError as err:
                _LOGGER.warning("Apple Home command failed: %s", err)
            finally:
                self._update()

        self.hass.async_create_task(run(), "fiio_air_amp tile command")

    @callback
    def set_active(self, value: int) -> None:
        """Retain the original mute behaviour unless IR is enabled."""
        if self.coordinator.ir:
            self._run(self.coordinator.async_power(bool(value)))
        elif not value:
            self._run(self._turn_off())
        elif self._off:
            self.set_mute(False)

    async def _turn_off(self) -> None:
        await self.coordinator.async_command(self.coordinator.amp.set_muted(True))
        self._off = True

    @callback
    def set_mute(self, value: bool) -> None:
        """Use the native mute."""
        amp = self.coordinator.amp
        self._run(self.coordinator.async_command(amp.set_muted(bool(value))))

    @callback
    def set_volume(self, value: int) -> None:
        """Convert the percentage, which Home Assistant's own bridge does not do."""
        amp = self.coordinator.amp
        self._run(self.coordinator.async_command(amp.set_fraction(value / 100)))

    @callback
    def step(self, value: int) -> None:
        """Follow the volume keys of the iPhone. Zero means up."""
        step = self.coordinator.volume_step * (-1 if value else 1)
        self._run(self.coordinator.async_command(self.coordinator.amp.step(step)))

    @callback
    def set_input(self, value: int) -> None:
        """Change the input."""
        if value in self.sources and not self._switching:
            self._run(self._select(value))

    async def _select(self, code: int) -> None:
        self._switching = True
        try:
            amp = self.coordinator.amp
            await self.coordinator.async_command(amp.select_input(code))
        finally:
            self._switching = False

    @callback
    def press_key(self, value: int) -> None:
        """Left and right change the input, up and down change the song."""
        codes = list(self.sources)
        current = self.coordinator.data.input_id if self.coordinator.data else None
        if value in (KEY_LEFT, KEY_RIGHT) and current in codes:
            move = 1 if value == KEY_RIGHT else -1
            self.set_input(codes[(codes.index(current) + move) % len(codes)])
            return
        service = {
            KEY_UP: "media_next_track",
            KEY_DOWN: "media_previous_track",
            KEY_SELECT: "media_play_pause",
            KEY_PLAY_PAUSE: "media_play_pause",
        }.get(value)
        if service:
            self._run(
                self.hass.services.async_call(
                    "media_player", service, {"entity_id": self._player}, blocking=True
                )
            )
