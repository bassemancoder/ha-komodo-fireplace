"""Base entity for the fireplace."""

from __future__ import annotations

from collections.abc import Awaitable

from homeassistant.const import CONF_ADDRESS
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import FireplaceError, FireplaceState, KomodoFireplace
from .coordinator import KomodoCoordinator


class KomodoEntity(CoordinatorEntity[KomodoCoordinator]):
    """Entity bound to one fireplace device."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: KomodoCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        address = entry.data[CONF_ADDRESS]
        model = coordinator.data.model if coordinator.data else None
        self._attr_unique_id = f"{address}_{key}"
        self._attr_device_info = DeviceInfo(
            connections={(CONNECTION_BLUETOOTH, address)},
            name=entry.title,
            manufacturer="Source Pro Industries",
            model=f"Bluetooth electric fireplace ({model}, experimental)" if model else "Bluetooth electric fireplace",
        )

    @property
    def client(self) -> KomodoFireplace:
        return self.coordinator.client

    @property
    def state_data(self) -> FireplaceState:
        return self.coordinator.data

    async def _run(self, command: Awaitable[FireplaceState]) -> None:
        try:
            await command
        except FireplaceError as err:
            raise HomeAssistantError(f"The fireplace did not respond: {err}") from err
