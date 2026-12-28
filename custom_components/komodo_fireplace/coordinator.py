"""Coordinator that polls the fireplace and receives the result of every command."""

from __future__ import annotations

import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform, UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util.unit_conversion import TemperatureConverter

from .api import FireplaceError, FireplaceState, KomodoFireplace
from .const import CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL, DEFAULT_TARGET_TEMP, DOMAIN

_LOGGER = logging.getLogger(__name__)

type KomodoConfigEntry = ConfigEntry[KomodoCoordinator]


class KomodoCoordinator(DataUpdateCoordinator[FireplaceState]):
    """Keeps the latest fireplace state."""

    config_entry: KomodoConfigEntry

    def __init__(self, hass: HomeAssistant, entry: KomodoConfigEntry, client: KomodoFireplace) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=entry.options.get(CONF_POLL_INTERVAL, DEFAULT_POLL_INTERVAL)),
        )
        self.client = client
        self.platforms: list[Platform] = []
        # The fireplace forgets the thermostat setpoint when the heater is switched
        # off, so remember it to restore when the heater comes back on.
        self.last_target: int | None = None
        entry.async_on_unload(client.register_callback(self._async_on_command_result))

    async def _async_update_data(self) -> FireplaceState:
        try:
            state = await self.client.update()
        except FireplaceError as err:
            raise UpdateFailed(str(err)) from err
        self._remember_target(state)
        return state

    @callback
    def _async_on_command_result(self, state: FireplaceState) -> None:
        self._remember_target(state)
        self.async_set_updated_data(state)

    def _remember_target(self, state: FireplaceState) -> None:
        if state.target_temp is not None:
            self.last_target = state.target_temp
        elif self.last_target is not None and self.data and self.data.is_celsius != state.is_celsius:
            # Otherwise 72 °F would be restored as 72 °C, which is sent as the maximum setpoint.
            units = (UnitOfTemperature.FAHRENHEIT, UnitOfTemperature.CELSIUS)
            self.last_target = round(
                TemperatureConverter.convert(self.last_target, units[self.data.is_celsius], units[state.is_celsius])
            )

    def restore_target(self, is_celsius: bool) -> int:
        return self.last_target or DEFAULT_TARGET_TEMP[is_celsius]
