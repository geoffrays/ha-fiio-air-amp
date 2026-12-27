"""Volume buttons for dashboards, automations and remotes."""

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import AirAmpConfigEntry, AirAmpCoordinator
from .entity import AirAmpEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AirAmpConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create both buttons."""
    async_add_entities(
        VolumeButton(entry.runtime_data, key, direction)
        for key, direction in (("volume_up", 1), ("volume_down", -1))
    )


class VolumeButton(AirAmpEntity, ButtonEntity):
    """Move the volume by the configured step."""

    def __init__(
        self, coordinator: AirAmpCoordinator, key: str, direction: int
    ) -> None:
        """Keep the direction of the button."""
        super().__init__(coordinator, key)
        self._direction = direction

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data is not None

    async def async_press(self) -> None:
        """Send one step."""
        coordinator = self.coordinator
        await coordinator.async_command(
            coordinator.amp.step(self._direction * coordinator.volume_step)
        )
