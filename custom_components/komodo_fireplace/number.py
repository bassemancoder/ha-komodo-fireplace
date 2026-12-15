"""Flame brightness, log light and sleep timer."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from homeassistant.components.number import NumberEntity, NumberEntityDescription, NumberMode
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import TIMER_MAX_SECONDS, FireplaceState, KomodoFireplace
from .coordinator import KomodoConfigEntry, KomodoCoordinator
from .entity import KomodoEntity


@dataclass(frozen=True, kw_only=True)
class KomodoNumberDescription(NumberEntityDescription):
    value_fn: Callable[[FireplaceState], float]
    set_fn: Callable[[KomodoFireplace, float], Awaitable[FireplaceState]]
    # Models differ in range, so the maximum can come from the state.
    max_fn: Callable[[FireplaceState], float] | None = None


NUMBERS: tuple[KomodoNumberDescription, ...] = (
    KomodoNumberDescription(
        key="flame_level",
        translation_key="flame_level",
        native_min_value=0,
        native_step=1,
        mode=NumberMode.SLIDER,
        value_fn=lambda state: state.flame_level,
        set_fn=lambda client, value: client.set_flame_level(int(value)),
        max_fn=lambda state: state.profile.level_max,
    ),
    KomodoNumberDescription(
        key="log_light",
        translation_key="log_light",
        native_min_value=0,
        native_step=1,
        mode=NumberMode.SLIDER,
        value_fn=lambda state: state.log_light,
        set_fn=lambda client, value: client.set_log_light(int(value)),
        max_fn=lambda state: state.profile.level_max,
    ),
    KomodoNumberDescription(
        # Shows the minutes left; setting it starts a new countdown, 0 cancels.
        key="sleep_timer",
        translation_key="sleep_timer",
        native_min_value=0,
        native_max_value=TIMER_MAX_SECONDS // 60,
        native_step=1,
        mode=NumberMode.BOX,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        value_fn=lambda state: round(state.timer_remaining / 60) if state.timer_active else 0,
        set_fn=lambda client, value: client.set_timer(int(value) * 60),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: KomodoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities(KomodoNumber(entry.runtime_data, description) for description in NUMBERS)


class KomodoNumber(KomodoEntity, NumberEntity):
    entity_description: KomodoNumberDescription

    def __init__(self, coordinator: KomodoCoordinator, description: KomodoNumberDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_max_value(self) -> float:
        if self.entity_description.max_fn:
            return self.entity_description.max_fn(self.state_data)
        return super().native_max_value

    @property
    def native_value(self) -> float:
        return self.entity_description.value_fn(self.state_data)

    async def async_set_native_value(self, value: float) -> None:
        await self._run(self.entity_description.set_fn(self.client, value))
