"""Receiver with volume, mute, inputs and what is playing."""

from datetime import datetime
from typing import Any

from homeassistant.components.media_player import (
    DOMAIN as MEDIA_PLAYER_DOMAIN,
    MediaPlayerDeviceClass,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
    MediaType,
)
from homeassistant.const import ATTR_ENTITY_ID, ATTR_ENTITY_PICTURE, ATTR_SERVICE
from homeassistant.core import (
    Event,
    EventStateChangedData,
    HomeAssistant,
    State,
    callback,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_state_change_event

from .const import CONF_LINKED_PLAYERS, DOMAIN
from .coordinator import AirAmpConfigEntry
from .entity import AirAmpEntity
from .moode import MoodeBusyError, MoodeError
from .protocol import METADATA_SOURCES, Track, source_names

PARALLEL_UPDATES = 0

# Do not import the optional HomeKit integration (and pyhap) to listen for this.
HOMEKIT_STATE_CHANGE = "homekit_state_change"

VOLUME_FEATURES = (
    MediaPlayerEntityFeature.VOLUME_SET
    | MediaPlayerEntityFeature.VOLUME_STEP
    | MediaPlayerEntityFeature.VOLUME_MUTE
    | MediaPlayerEntityFeature.SELECT_SOURCE
)
TRANSPORT_FEATURES = (
    MediaPlayerEntityFeature.PLAY
    | MediaPlayerEntityFeature.PAUSE
    | MediaPlayerEntityFeature.STOP
    | MediaPlayerEntityFeature.NEXT_TRACK
    | MediaPlayerEntityFeature.PREVIOUS_TRACK
)
LINKED_STATES = {
    "playing": MediaPlayerState.PLAYING,
    "paused": MediaPlayerState.PAUSED,
    "buffering": MediaPlayerState.BUFFERING,
    "idle": MediaPlayerState.IDLE,
}
ACTIVE_STATES = {"playing", "paused", "buffering"}


@callback
def _observe_homekit_change(_event: Event) -> None:
    """Make HA retain the origin event even when Recorder is disabled.

    The event bus only creates an Event if it has a listener. Construction
    sets context.origin_event before the bridge calls the service. No cache
    of recent requests or timing assumption is needed.
    """


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AirAmpConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the receiver."""
    async_add_entities([Receiver(entry)])


class Receiver(AirAmpEntity, MediaPlayerEntity):
    """Keep one receiver, including while its infrared power option is active."""

    _attr_name = None
    _attr_device_class = MediaPlayerDeviceClass.RECEIVER

    def __init__(self, entry: AirAmpConfigEntry) -> None:
        """Prepare the inputs and their linked players."""
        super().__init__(entry.runtime_data)
        self._sources = source_names(self.coordinator.hass.config.language)
        self._attr_source_list = list(self._sources.values())
        self._linked: dict[int, str] = {
            int(code): entity_id
            for code, entity_id in entry.options.get(CONF_LINKED_PLAYERS, {}).items()
        }
        # HomeKit rebuilds the accessory when the features change, so they do
        # not depend on the current input.
        self._attr_supported_features = VOLUME_FEATURES
        if self.coordinator.ir:
            self._attr_supported_features |= (
                MediaPlayerEntityFeature.TURN_ON | MediaPlayerEntityFeature.TURN_OFF
            )
        if self._linked or self.coordinator.moode.client:
            self._attr_supported_features |= TRANSPORT_FEATURES

    async def async_added_to_hass(self) -> None:
        """Follow moOde and the linked players."""
        await super().async_added_to_hass()
        self.async_on_remove(
            self.hass.bus.async_listen(HOMEKIT_STATE_CHANGE, _observe_homekit_change)
        )
        self.async_on_remove(
            self.coordinator.moode.async_add_listener(self.async_write_ha_state)
        )
        if self._linked:
            self.async_on_remove(
                async_track_state_change_event(
                    self.hass, set(self._linked.values()), self._linked_changed
                )
            )

    @callback
    def _linked_changed(self, event: Event[EventStateChangedData]) -> None:
        if event.data["entity_id"] == self._linked_id:
            self.async_write_ha_state()

    @property
    def _linked_id(self) -> str | None:
        return (
            self._linked.get(self.coordinator.data.input_id)
            if self.coordinator.data
            else None
        )

    @property
    def _linked_state(self) -> State | None:
        """Return the linked player while it has something to say."""
        if (entity_id := self._linked_id) is None:
            return None
        state = self.hass.states.get(entity_id)
        return state if state and state.state in LINKED_STATES else None

    @property
    def _track(self) -> Track | None:
        """Return the track from moOde, or from the amplifier itself."""
        coordinator = self.coordinator
        if coordinator.moode.selected:
            moode = coordinator.moode
            return moode.data if moode.last_update_success else None
        if (
            not coordinator.data
            or self._linked_state
            or coordinator.data.input_id not in METADATA_SOURCES
        ):
            return None
        return coordinator.data.track

    def _media(self, attribute: str, native: Any = None) -> Any:
        linked = None if self.coordinator.moode.selected else self._linked_state
        if linked is None:
            return native
        return (
            linked.attributes.get(attribute) if linked.state in ACTIVE_STATES else None
        )

    @property
    def state(self) -> MediaPlayerState:
        """Return playback when known, otherwise that the amplifier answers."""
        if self.coordinator.data is None:
            return MediaPlayerState.OFF
        track = self._track
        if track and track.playing:
            return MediaPlayerState.PLAYING
        if track and track.paused:
            return MediaPlayerState.PAUSED
        moode = self.coordinator.moode
        if moode.selected:
            return (
                MediaPlayerState.IDLE
                if moode.last_update_success
                else MediaPlayerState.ON
            )
        if linked := self._linked_state:
            return LINKED_STATES[linked.state]
        return MediaPlayerState.ON

    @property
    def volume_level(self) -> float | None:
        """Return the level on the scale of the amplifier."""
        data = self.coordinator.data
        return data.volume / data.maximum if data else None

    @property
    def volume_step(self) -> float | None:
        """Return the configured step."""
        return (
            self.coordinator.volume_step / self.coordinator.data.maximum
            if self.coordinator.data
            else None
        )

    @property
    def is_volume_muted(self) -> bool | None:
        """Return the native mute."""
        return self.coordinator.data.muted if self.coordinator.data else None

    @property
    def source(self) -> str | None:
        """Return the current input."""
        data = self.coordinator.data
        return self._sources.get(data.input_id, data.source) if data else None

    @property
    def media_content_type(self) -> MediaType | None:
        """Return music while a title is known."""
        return MediaType.MUSIC if self.media_title else None

    @property
    def media_title(self) -> str | None:
        """Return the title."""
        return self._media("media_title", self._track and self._track.title)

    @property
    def media_artist(self) -> str | None:
        """Return the artist."""
        return self._media("media_artist", self._track and self._track.artist)

    @property
    def media_album_name(self) -> str | None:
        """Return the album."""
        return self._media("media_album_name", self._track and self._track.album)

    @property
    def media_duration(self) -> int | None:
        """Return the duration in seconds."""
        return self._media("media_duration", self._track and self._track.duration)

    @property
    def media_position(self) -> int | None:
        """Return the position reported by the linked player."""
        return self._media("media_position")

    @property
    def media_position_updated_at(self) -> datetime | None:
        """Return when the position was valid."""
        return self._media("media_position_updated_at")

    @property
    def app_name(self) -> str | None:
        """Return the service that plays."""
        return self._media("app_name", self._track and self._track.service)

    @property
    def entity_picture(self) -> str | None:
        """Return the cover through Home Assistant, or the one already there."""
        return self._media(ATTR_ENTITY_PICTURE, super().entity_picture)

    @property
    def media_image_url(self) -> str | None:
        """Return the cover sent by moOde."""
        return self._track.cover if self._track else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the values shown on the display of the amplifier."""
        data = self.coordinator.data
        if data is None:
            return {}
        return {
            "volume_raw": data.volume,
            "volume_max": data.maximum,
            "input_id": data.input_id,
            "input_label": self.source,
        }

    async def async_turn_on(self) -> None:
        """Wake using the optional IR output."""
        await self.coordinator.async_power(True, self._context)

    async def async_turn_off(self) -> None:
        """Request standby, leaving mute independent."""
        await self.coordinator.async_power(False, self._context)

    async def async_set_volume_level(self, volume: float) -> None:
        """Disambiguate a raw 1% from HomeKit Bridge and a native HA 100%."""
        # HA 2026.10.4 and 2026.12.3 forward HAP percentages verbatim.
        # Values above 1 fail HA's service schema before this point.
        origin = self._context.origin_event if self._context else None
        if (
            volume == 1
            and origin is not None
            and origin.event_type == HOMEKIT_STATE_CHANGE
            and origin.data.get(ATTR_ENTITY_ID) == self.entity_id
            and origin.data.get(ATTR_SERVICE) == "volume_set"
        ):
            volume = 0.01
        await self.coordinator.async_command(self.coordinator.amp.set_fraction(volume))

    async def async_volume_up(self) -> None:
        """Raise the volume."""
        coordinator = self.coordinator
        await coordinator.async_command(coordinator.amp.step(coordinator.volume_step))

    async def async_volume_down(self) -> None:
        """Lower the volume."""
        coordinator = self.coordinator
        await coordinator.async_command(coordinator.amp.step(-coordinator.volume_step))

    async def async_mute_volume(self, mute: bool) -> None:
        """Use the native mute."""
        await self.coordinator.async_command(self.coordinator.amp.set_muted(mute))

    async def async_select_source(self, source: str) -> None:
        """Change the input."""
        if source == "IN 2":  # Name used by version 0.2.0.
            source = self._sources[2]
        for input_id, label in self._sources.items():
            if source == label:
                await self.coordinator.async_command(
                    self.coordinator.amp.select_input(input_id)
                )
                return
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="unknown_source",
            translation_placeholders={"source": source},
        )

    async def _transport(self, service: str) -> None:
        """Send a playback command to the player connected to the input."""
        moode = self.coordinator.moode
        if moode.client and moode.selected:
            try:
                await moode.client.command(service)
            except MoodeBusyError as err:
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="controlled_elsewhere",
                    translation_placeholders={"service": str(err)},
                ) from err
            except MoodeError as err:
                raise HomeAssistantError(str(err)) from err
            await moode.async_refresh()
            return
        if (entity_id := self._linked_id) is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="no_linked_player",
                translation_placeholders={"source": self.source},
            )
        await self.hass.services.async_call(
            MEDIA_PLAYER_DOMAIN,
            service,
            {ATTR_ENTITY_ID: entity_id},
            blocking=True,
            context=self._context,
        )

    async def async_media_play(self) -> None:
        """Play."""
        await self._transport("media_play")

    async def async_media_pause(self) -> None:
        """Pause."""
        await self._transport("media_pause")

    async def async_media_stop(self) -> None:
        """Stop."""
        await self._transport("media_stop")

    async def async_media_next_track(self) -> None:
        """Skip to the next track."""
        await self._transport("media_next_track")

    async def async_media_previous_track(self) -> None:
        """Return to the previous track."""
        await self._transport("media_previous_track")
