"""The heater as a climate entity: Heat/Off, a thermostat setpoint and an "Always on" preset."""

from __future__ import annotations

from typing import Any

from homeassistant.components.climate import (
    ATTR_HVAC_MODE,
    ClimateEntity,
    ClimateEntityFeature,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import KomodoConfigEntry, KomodoCoordinator
from .entity import KomodoEntity

PRESET_THERMOSTAT = "thermostat"
PRESET_ALWAYS_ON = "always_on"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: KomodoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([KomodoHeater(entry.runtime_data)])


class KomodoHeater(KomodoEntity, ClimateEntity):
    _attr_translation_key = "heater"
    _attr_hvac_modes = [HVACMode.HEAT, HVACMode.OFF]
    _attr_preset_modes = [PRESET_THERMOSTAT, PRESET_ALWAYS_ON]
    _attr_target_temperature_step = 1
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.PRESET_MODE
        | ClimateEntityFeature.TURN_ON
        | ClimateEntityFeature.TURN_OFF
    )

    def __init__(self, coordinator: KomodoCoordinator) -> None:
        super().__init__(coordinator, "heater")

    @property
    def native_temperature_unit(self) -> str:
        return UnitOfTemperature.CELSIUS if self.state_data.is_celsius else UnitOfTemperature.FAHRENHEIT

    @property
    def min_temp(self) -> float:
        return self.state_data.heater.setpoints[0]

    @property
    def max_temp(self) -> float:
        return self.state_data.heater.setpoints[-1]

    @property
    def native_current_temperature(self) -> float | None:
        return self.state_data.current_temp

    @property
    def native_target_temperature(self) -> float | None:
        state = self.state_data
        return state.target_temp or self.coordinator.restore_target(state.is_celsius)

    @property
    def hvac_mode(self) -> HVACMode:
        state = self.state_data
        return HVACMode.HEAT if state.power and state.heater_on else HVACMode.OFF

    @property
    def preset_mode(self) -> str:
        return PRESET_ALWAYS_ON if self.state_data.heater_always_on else PRESET_THERMOSTAT

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        if hvac_mode == HVACMode.OFF:
            await self._run(self.client.set_heater_off())
        else:
            await self._start_thermostat()

    async def async_set_temperature(self, **kwargs: Any) -> None:
        if (temp := kwargs.get(ATTR_TEMPERATURE)) is not None:
            self.coordinator.last_target = round(temp)
        hvac_mode = kwargs.get(ATTR_HVAC_MODE)
        if hvac_mode == HVACMode.OFF:
            await self._run(self.client.set_heater_off())
        elif hvac_mode == HVACMode.HEAT or self.hvac_mode == HVACMode.HEAT:
            await self._start_thermostat()
        else:
            # Heater is off: keep the new setpoint for when it is turned on.
            self.async_write_ha_state()

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        if preset_mode == PRESET_ALWAYS_ON:
            await self._ensure_power()
            await self._run(self.client.set_heater_always_on())
        else:
            await self._start_thermostat()

    async def async_turn_on(self) -> None:
        await self._start_thermostat()

    async def async_turn_off(self) -> None:
        await self._run(self.client.set_heater_off())

    async def _start_thermostat(self) -> None:
        await self._ensure_power()
        target = self.coordinator.restore_target(self.state_data.is_celsius)
        await self._run(self.client.set_target_temperature(target))

    async def _ensure_power(self) -> None:
        if not self.state_data.power:
            await self._run(self.client.set_power(True))
