"""Fireplace power switch."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import KomodoConfigEntry, KomodoCoordinator
from .entity import KomodoEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: KomodoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([KomodoPower(entry.runtime_data)])


class KomodoPower(KomodoEntity, SwitchEntity):
    _attr_translation_key = "power"

    def __init__(self, coordinator: KomodoCoordinator) -> None:
        super().__init__(coordinator, "power")

    @property
    def is_on(self) -> bool:
        return self.state_data.power

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._run(self.client.set_power(True))

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._run(self.client.set_power(False))
