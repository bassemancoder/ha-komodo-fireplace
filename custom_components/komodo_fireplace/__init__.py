"""The Komodo / Source Pro Fireplace integration."""

from __future__ import annotations

from homeassistant.components import bluetooth
from homeassistant.const import CONF_ADDRESS, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import issue_registry as ir

from .api import KomodoFireplace
from .const import CONF_KEEP_CONNECTED, DEFAULT_KEEP_CONNECTED, DOMAIN, READ_ONLY_URL
from .coordinator import KomodoConfigEntry, KomodoCoordinator

PLATFORMS = [
    Platform.CLIMATE,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]
READ_ONLY_PLATFORMS = [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: KomodoConfigEntry) -> bool:
    address: str = entry.data[CONF_ADDRESS].upper()
    ble_device = bluetooth.async_ble_device_from_address(hass, address, connectable=True)
    if ble_device is None:
        raise ConfigEntryNotReady(f"Fireplace {address} is not in range of a Bluetooth adapter or proxy")

    client = KomodoFireplace(
        ble_device,
        keep_connected=entry.options.get(CONF_KEEP_CONNECTED, DEFAULT_KEEP_CONNECTED),
    )

    @callback
    def _async_update_ble(
        service_info: bluetooth.BluetoothServiceInfoBleak,
        change: bluetooth.BluetoothChange,
    ) -> None:
        client.set_ble_device(service_info.device)

    entry.async_on_unload(
        bluetooth.async_register_callback(
            hass,
            _async_update_ble,
            bluetooth.BluetoothCallbackMatcher(address=address, connectable=True),
            bluetooth.BluetoothScanningMode.PASSIVE,
        )
    )

    coordinator = KomodoCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    if coordinator.data.read_only:
        coordinator.platforms = READ_ONLY_PLATFORMS
        _async_create_read_only_issue(hass, entry, coordinator.data.model)
    else:
        coordinator.platforms = PLATFORMS
    await hass.config_entries.async_forward_entry_setups(entry, coordinator.platforms)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: KomodoConfigEntry) -> bool:
    if unloaded := await hass.config_entries.async_unload_platforms(entry, entry.runtime_data.platforms):
        await entry.runtime_data.client.disconnect()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: KomodoConfigEntry) -> None:
    ir.async_delete_issue(hass, DOMAIN, _read_only_issue_id(entry))


def _read_only_issue_id(entry: KomodoConfigEntry) -> str:
    return f"read_only_{entry.entry_id}"


@callback
def _async_create_read_only_issue(hass: HomeAssistant, entry: KomodoConfigEntry, model: str | None) -> None:
    ir.async_create_issue(
        hass,
        DOMAIN,
        _read_only_issue_id(entry),
        is_fixable=False,
        learn_more_url=READ_ONLY_URL,
        severity=ir.IssueSeverity.WARNING,
        translation_key="read_only_model",
        translation_placeholders={"name": entry.title, "model": str(model)},
    )


async def _async_options_updated(hass: HomeAssistant, entry: KomodoConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
