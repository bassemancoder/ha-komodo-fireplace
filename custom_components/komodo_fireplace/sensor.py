"""Room temperature sensor."""

from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import KomodoConfigEntry, KomodoCoordinator
from .entity import KomodoEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: KomodoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([KomodoRoomTemperature(entry.runtime_data)])


class KomodoRoomTemperature(KomodoEntity, SensorEntity):
    _attr_translation_key = "room_temperature"
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: KomodoCoordinator) -> None:
        super().__init__(coordinator, "room_temperature")

    @property
    def native_unit_of_measurement(self) -> str:
        return UnitOfTemperature.CELSIUS if self.state_data.is_celsius else UnitOfTemperature.FAHRENHEIT

    @property
    def native_value(self) -> int | None:
        return self.state_data.current_temp
