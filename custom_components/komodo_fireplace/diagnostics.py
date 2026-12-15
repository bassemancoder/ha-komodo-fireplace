"""Diagnostics: the raw state helps decode fields of other fireplace models."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import HomeAssistant

from .coordinator import KomodoConfigEntry


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: KomodoConfigEntry) -> dict[str, Any]:
    coordinator = entry.runtime_data
    return {
        "entry": {
            "data": async_redact_data(dict(entry.data), {CONF_ADDRESS}),
            "options": dict(entry.options),
        },
        "last_update_success": coordinator.last_update_success,
        "raw_state": coordinator.data.raw if coordinator.data else None,
    }
