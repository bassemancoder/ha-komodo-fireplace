"""Control the fireplace from a computer, without Home Assistant.

Uses the same client as the integration. Requires: pip install bleak bleak-retry-connector

Usage:
  python scripts/fireplace_cli.py [--address AA:BB:CC:DD:EE:FF] status
  python scripts/fireplace_cli.py power on|off
  python scripts/fireplace_cli.py flame 0-5
  python scripts/fireplace_cli.py color yellow|blue|yellow_blue|cycle
  python scripts/fireplace_cli.py logs 0-5
  python scripts/fireplace_cli.py heater off|always|<setpoint>
  python scripts/fireplace_cli.py unit c|f
  python scripts/fireplace_cli.py timer <minutes>

Fireplaces that report a model other than the verified SP2618 only support "status".
"""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import sys
from pathlib import Path

from bleak import BleakScanner

API_PATH = Path(__file__).resolve().parent.parent / "custom_components" / "komodo_fireplace" / "api.py"
_spec = importlib.util.spec_from_file_location("komodo_api", API_PATH)
api = importlib.util.module_from_spec(_spec)
sys.modules["komodo_api"] = api
_spec.loader.exec_module(api)


async def find_device(address: str | None):
    if address:
        return await BleakScanner.find_device_by_address(address, timeout=20)
    return await BleakScanner.find_device_by_filter(
        lambda device, adv: api.SERVICE_UUID in adv.service_uuids or adv.local_name == api.LOCAL_NAME,
        timeout=20,
    )


def describe(state) -> str:
    unit = "°C" if state.is_celsius else "°F"
    if state.read_only:
        return (
            f"model:       {state.model} (read-only)\n"
            f"power:       {'on' if state.power else 'off'}\n"
            f"room temp:   {state.current_temp}{unit}\n"
            f"raw:         {state.raw}"
        )
    if not state.heater_on:
        heater = "off"
    elif state.heater_always_on:
        heater = "always on"
    else:
        heater = f"thermostat {state.target_temp}{unit}"
    timer = f"{state.timer_remaining // 60} min left" if state.timer_active else "off"
    levels = state.profile.level_max
    return (
        f"model:       {state.model or 'standard'}\n"
        f"power:       {'on' if state.power else 'off'}\n"
        f"flame:       {state.flame_level}/{levels}, {state.profile.flame_colors.get(state.flame_color)}\n"
        f"log light:   {state.log_light}/{levels}\n"
        f"heater:      {heater}\n"
        f"room temp:   {state.current_temp}{unit}\n"
        f"sleep timer: {timer}\n"
        f"raw:         {state.raw}"
    )


async def run(args: argparse.Namespace) -> None:
    device = await find_device(args.address)
    if device is None:
        sys.exit("Fireplace not found")
    fireplace = api.KomodoFireplace(device)
    value = args.value

    async def color() -> api.FireplaceState:
        colors = (await fireplace.update()).profile.flame_colors
        codes = {name: code for code, name in colors.items()}
        if value not in codes:
            sys.exit(f"Unknown color {value!r}; choose from {', '.join(codes)}")
        return await fireplace.set_flame_color(codes[value])

    commands = {
        "status": lambda: fireplace.update(),
        "power": lambda: fireplace.set_power(value == "on"),
        "flame": lambda: fireplace.set_flame_level(int(value)),
        "color": color,
        "logs": lambda: fireplace.set_log_light(int(value)),
        "unit": lambda: fireplace.set_celsius(value.lower().startswith("c")),
        "timer": lambda: fireplace.set_timer(int(value) * 60),
        "heater": lambda: (
            fireplace.set_heater_off()
            if value == "off"
            else fireplace.set_heater_always_on()
            if value == "always"
            else fireplace.set_target_temperature(float(value))
        ),
    }
    try:
        print(describe(await commands[args.command]()))
    except api.FireplaceError as err:
        sys.exit(str(err))
    finally:
        await fireplace.disconnect()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--address", help="Bluetooth address; found automatically if omitted")
    parser.add_argument("command", choices=["status", "power", "flame", "color", "logs", "heater", "unit", "timer"])
    parser.add_argument("value", nargs="?")
    args = parser.parse_args()
    if args.command != "status" and args.value is None:
        parser.error(f"{args.command} needs a value")
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
