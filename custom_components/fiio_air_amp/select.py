"""Experimental equalizer preset."""

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import AirAmpConfigEntry
from .entity import AirAmpEntity
from .protocol import EQUALIZERS

PARALLEL_UPDATES = 0
CODES = {name: code for code, name in EQUALIZERS.items()}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AirAmpConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the equalizer."""
    async_add_entities([Equalizer(entry.runtime_data, "equalizer")])


class Equalizer(AirAmpEntity, SelectEntity):
    """Codes come from the K17 and are not confirmed on the AIR AMP."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_entity_registry_enabled_default = False
    _attr_options = list(CODES)

    @property
    def available(self) -> bool:
        """Stay unavailable until the amplifier reports a known preset."""
        return super().available and self.current_option is not None

    @property
    def current_option(self) -> str | None:
        """Return the preset reported by the amplifier."""
        code = self.coordinator.data.equalizer if self.coordinator.data else None
        return EQUALIZERS.get(code) if code is not None else None

    async def async_added_to_hass(self) -> None:
        """Ask for the preset only while this entity is in use."""
        await super().async_added_to_hass()
        self.coordinator.amp.read_equalizer = True
        await self.coordinator.async_request_refresh()

    async def async_will_remove_from_hass(self) -> None:
        """Stop asking for the preset."""
        self.coordinator.amp.read_equalizer = False
        await super().async_will_remove_from_hass()

    async def async_select_option(self, option: str) -> None:
        """Select a preset."""
        await self.coordinator.async_command(
            self.coordinator.amp.set_equalizer(CODES[option])
        )
