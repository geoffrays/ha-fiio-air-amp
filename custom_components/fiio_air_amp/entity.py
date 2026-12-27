"""Common entity of the FiiO AIR AMP."""

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, NAME
from .coordinator import AirAmpCoordinator


class AirAmpEntity(CoordinatorEntity[AirAmpCoordinator]):
    """Attach an entity to the amplifier."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: AirAmpCoordinator, key: str | None = None) -> None:
        """Build a stable identifier from the configuration entry."""
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{key}" if key else entry_id
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name=NAME,
            manufacturer="FiiO",
            model="AIR AMP",
            sw_version=coordinator.data.firmware if coordinator.data else None,
        )
