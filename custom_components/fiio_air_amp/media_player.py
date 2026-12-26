"""AIR AMP receiver with native volume, mute and input selection."""

from homeassistant.components.media_player import (
    MediaPlayerDeviceClass, MediaPlayerEntity, MediaPlayerEntityFeature, MediaPlayerState,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import AmpCoordinator, DOMAIN, NAME
from .protocol import SOURCES


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry[AmpCoordinator],
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([Receiver(entry)])


class Receiver(CoordinatorEntity[AmpCoordinator], MediaPlayerEntity):
    """Report connectivity as availability, without guessing playback state."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_device_class = MediaPlayerDeviceClass.RECEIVER
    _attr_state = MediaPlayerState.ON

    def __init__(self, entry: ConfigEntry[AmpCoordinator]):
        super().__init__(entry.runtime_data)
        self._attr_unique_id = entry.entry_id
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=NAME, manufacturer="FiiO", model="AIR AMP",
        )

    @property
    def volume_level(self) -> float:
        current = self.coordinator.data
        return current.volume / current.maximum

    @property
    def volume_step(self) -> float:
        return 1 / self.coordinator.data.maximum

    @property
    def supported_features(self) -> MediaPlayerEntityFeature:
        features = MediaPlayerEntityFeature.VOLUME_SET | MediaPlayerEntityFeature.VOLUME_STEP
        if self.coordinator.data.muted is not None:
            features |= MediaPlayerEntityFeature.VOLUME_MUTE | MediaPlayerEntityFeature.SELECT_SOURCE
        return features

    @property
    def is_volume_muted(self) -> bool | None:
        return self.coordinator.data.muted

    @property
    def source_list(self) -> list[str]:
        return list(SOURCES.values())

    @property
    def source(self) -> str:
        return self.coordinator.data.source

    @property
    def extra_state_attributes(self):
        state = self.coordinator.data
        return {"volume_raw": state.volume, "volume_max": state.maximum,
                "input_id": state.input_id, "input_label": state.source}

    async def async_set_volume_level(self, volume: float) -> None:
        await self.coordinator.command(self.coordinator.amp.set_fraction, volume)

    async def async_volume_up(self) -> None:
        await self.coordinator.command(self.coordinator.amp.step, 1)

    async def async_volume_down(self) -> None:
        await self.coordinator.command(self.coordinator.amp.step, -1)

    async def async_mute_volume(self, mute: bool) -> None:
        await self.coordinator.command(self.coordinator.amp.set_muted, mute)

    async def async_select_source(self, source: str) -> None:
        for input_id, label in SOURCES.items():
            if source == label:
                await self.coordinator.command(self.coordinator.amp.select_input, input_id)
                return
        raise ServiceValidationError("Unsupported AIR AMP source")
