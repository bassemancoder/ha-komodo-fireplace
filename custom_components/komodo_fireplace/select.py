"""Flame color select."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import KomodoConfigEntry, KomodoCoordinator
from .entity import KomodoEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: KomodoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([KomodoFlameColor(entry.runtime_data)])


class KomodoFlameColor(KomodoEntity, SelectEntity):
    _attr_translation_key = "flame_color"

    def __init__(self, coordinator: KomodoCoordinator) -> None:
        super().__init__(coordinator, "flame_color")

    @property
    def _colors(self) -> dict[int, str]:
        return self.state_data.profile.flame_colors

    @property
    def options(self) -> list[str]:
        return list(self._colors.values())

    @property
    def current_option(self) -> str | None:
        return self._colors.get(self.state_data.flame_color)

    async def async_select_option(self, option: str) -> None:
        code = next(code for code, name in self._colors.items() if name == option)
        await self._run(self.client.set_flame_color(code))
