"""Diagnostics without network identifiers."""

from dataclasses import asdict
from typing import Any

from homeassistant.core import HomeAssistant

from .coordinator import AirAmpConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: AirAmpConfigEntry
) -> dict[str, Any]:
    """Return the state, the options and the names of the reported fields."""
    coordinator = entry.runtime_data
    if coordinator.data is not None:
        status = asdict(coordinator.data)
        status["track"] = coordinator.data.track is not None
    else:
        status = {"standby": coordinator.last_update_success}
    moode, tile = coordinator.moode, coordinator.tile
    return {
        "options": {
            key: value
            for key, value in entry.options.items()
            if key not in ("linked_players", "moode_host") and not key.startswith("ir_")
        },
        "infrared": coordinator.ir is not None,
        "linked_inputs": sorted(entry.options.get("linked_players", {})),
        "last_update_success": coordinator.last_update_success,
        "moode": {
            "configured": moode.client is not None,
            "answers": moode.last_update_success,
        },
        "tile": {"published": tile is not None, "paired": bool(tile and tile.paired)},
        "connections": coordinator.amp.connections,
        "status": status,
        "configuration_fields": coordinator.amp.config_keys,
    }
