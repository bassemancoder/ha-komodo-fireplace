# Komodo / Source Pro Fireplace for Home Assistant

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/docs/faq/custom_repositories)
[![Validate](https://github.com/bassemancoder/ha-komodo-fireplace/actions/workflows/validate.yml/badge.svg)](https://github.com/bassemancoder/ha-komodo-fireplace/actions/workflows/validate.yml)

Local Bluetooth control of Source Pro Industries electric fireplaces, sold under brands such as **Komodo**,
that used the discontinued **Fireplace Remote Source Pro** app. No cloud, no app, no extra hardware if
your Home Assistant host has Bluetooth.

## Supported fireplaces

Any fireplace that shows up over Bluetooth as **`FirePlace`** can be added.

| Model | Status |
|---|---|
| Komodo SP2618-HE-FGPBBT (FCC ID 2AFOO-SP2618FPBT) | Tested |
| Other Source Pro Bluetooth models that don't report a model name (FCC grantee `2AFOO`) | Probably work, not tested; please report |
| 42-inch models (`42INCHBT`) and any other fireplace that reports a model name | [Read-only](#read-only-models) |

The model is detected automatically.

### Read-only models

Commands are only verified on the SP2618, which doesn't report a model name. Other models can use different
commands and heater values, so when a fireplace reports a model name, the integration only reads its state: you get
the room temperature sensor and the diagnostics, but no controls, and every command is blocked.

**Do you own one of these?** Please [open a model report](https://github.com/bassemancoder/ha-komodo-fireplace/issues/new?template=model_report.yml)
with your diagnostics. Controls for a model are only added once an owner has checked each command on the real
fireplace. The results will be listed here with the model, firmware and observed effect.

## Features

Read-only models only have the room temperature sensor.

| Entity | Description |
|---|---|
| Heater (climate) | Heat / Off, thermostat setpoint (15–30 °C or 59–86 °F), "Always on" preset, room temperature |
| Power (switch) | Turns the fireplace on or off |
| Flame brightness (number) | 0–5 |
| Flame color (select) | Yellow, Blue, Yellow + blue, Color cycle |
| Log light (number) | 0–5 |
| Sleep timer (number) | Minutes left until the fireplace turns off; set a value to start, 0 to cancel (max 9 h) |
| Room temperature (sensor) | Temperature measured by the fireplace |
| Display unit (select) | °C or °F on the fireplace's own display. Unknown after a restart until the fireplace is turned on |

Home Assistant converts temperatures to your unit system automatically, whatever unit the fireplace's own display uses.

## Requirements

- Home Assistant 2026.11 or newer
- A Bluetooth adapter or an [ESPHome Bluetooth proxy](https://esphome.io/components/bluetooth_proxy.html)
  in range of the fireplace. A weak signal (around −90 dBm) works, but commands take a few seconds.

## Installation

### HACS

[![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=bassemancoder&repository=ha-komodo-fireplace&category=integration)

Or add it manually:

1. In HACS, open the menu (⋮) and choose **Custom repositories**.
2. Add `https://github.com/bassemancoder/ha-komodo-fireplace` with type **Integration**.
3. Download **Komodo / Source Pro Fireplace** and restart Home Assistant.

### Manual

Copy `custom_components/komodo_fireplace` into the `custom_components` folder of your Home Assistant configuration and restart.

## Setup

There is nothing to look up: the fireplace is recognized by its Bluetooth service or by its name starting with
`FirePlace`, no MAC address needed. Unlike the vendor app, you don't need to stand next to it.

- **Automatic**: after installing, Home Assistant shows **Discovered: Fireplace** under
  **Settings > Devices & services**. Select **Add**, give it a name, and pick an area.
- **Manual**: **Settings > Devices & services > Add integration > Komodo / Source Pro Fireplace**, then pick the
  fireplace from the list. Each entry shows its signal strength; with several fireplaces, the strongest signal is
  usually the closest one.

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=komodo_fireplace)

The fireplace is only found when it's plugged in, in range of a Bluetooth adapter or proxy, and not connected to
a phone at that moment.

### Options

Open the integration and select **Configure**:

| Option | Default | Description |
|---|---|---|
| Keep the Bluetooth connection open | Off | Commands respond in 1–2 s instead of 5–7 s, and nothing else can connect to the fireplace while Home Assistant holds the connection. Uses one Bluetooth connection slot permanently. |
| Status refresh interval | 60 s | How often the state is read. Changes made with the physical remote show up after this delay. |

## Security

The fireplace has **no pairing, PIN or encryption**: anyone within Bluetooth range can control it, including the
heater. This is a limitation of the fireplace, not of this integration. Turning on **Keep the Bluetooth
connection open** blocks other connections while Home Assistant is connected. The fireplace's own overheat
protection still applies.

## Troubleshooting

- **No fireplace found**: make sure it is plugged in and that the vendor app or another phone is not connected to it.
- **Entities unavailable**: the signal is too weak. Move a Bluetooth proxy closer to the fireplace.
- **"Reports error" in the log**: the fireplace sent an error code. The vendor app's advice was to restart the fireplace.
- **Diagnostics**: download them from the device page to share the raw state when reporting an issue.
- Debug logging:

  ```yaml
  logger:
    logs:
      custom_components.komodo_fireplace: debug
  ```

## Command-line tool

`scripts/fireplace_cli.py` controls the fireplace from a computer with the same client. On read-only models, only
`status` works:

```bash
pip install bleak bleak-retry-connector
python scripts/fireplace_cli.py status
python scripts/fireplace_cli.py color blue
```

## Protocol

The Bluetooth protocol is documented in [docs/PROTOCOL.md](docs/PROTOCOL.md).

## Development

```bash
pip install -r requirements_dev.txt
ruff check . && ruff format --check . && pytest
```

## Disclaimer

This project is not affiliated with or endorsed by Source Pro Industries or Komodo. Use it at your own risk; an
electric heater controlled remotely should never be left unattended.

## License

[MIT](LICENSE)
