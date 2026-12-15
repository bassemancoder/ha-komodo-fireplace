"""Bluetooth client for Source Pro / Komodo electric fireplaces.

The fireplace advertises as ``FirePlace`` and speaks newline-terminated JSON:
commands are written to ``WRITE_UUID`` and the fireplace answers with its full
state on ``NOTIFY_UUID``, terminated by CR LF. Models that report
``"Nem":"42INCHBT"`` use different controls and encrypted commands.
See ``docs/PROTOCOL.md``.

This module has no Home Assistant imports so it can be used and tested standalone.
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from bleak.backends.device import BLEDevice
from bleak.exc import BleakError
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

_LOGGER = logging.getLogger(__name__)

SERVICE_UUID = "18704c6e-19b9-4cbb-8100-42a459142300"
NOTIFY_UUID = "18704c6e-19b9-4cbb-8100-42a459142301"
WRITE_UUID = "18704c6e-19b9-4cbb-8100-42a459142302"
LOCAL_NAME = "FirePlace"

STATUS_REPLY_TIMEOUT = 5.0
# Setters that do not change anything get no reply, so don't wait long for one.
SETTER_REPLY_TIMEOUT = 1.5
# The vendor app never sends commands closer together than 500 ms.
COMMAND_SPACING = 0.6

CMD_STATUS = "Gin"
TIMER_MAX_SECONDS = 9 * 3600

MODEL_42INCH = "42INCHBT"
# Fixed AES-128 key of the vendor app, used by 42INCHBT models. See docs/PROTOCOL.md.
ENCRYPTION_KEY = bytes.fromhex("11f13121978e32b1261c9b64762072dd")


@dataclass(frozen=True)
class Control:
    """How one control is set and reported on a given model."""

    command: str
    state_key: str
    quoted: bool  # whether the vendor app sends the value as a JSON string


@dataclass(frozen=True)
class HeaterSpec:
    """Heater encoding: thermostat setpoints plus the values meaning "always on" and "off"."""

    setpoints: tuple[int, ...]
    always_on: int
    off: int


@dataclass(frozen=True)
class ModelProfile:
    encrypted: bool
    flame_level: Control
    log_light: Control
    flame_color: Control
    level_max: int
    flame_colors: dict[int, str]
    heater: dict[bool, HeaterSpec]  # keyed by "fireplace is in Celsius"


STANDARD = ModelProfile(
    encrypted=False,
    flame_level=Control("Sfl", "fl", quoted=True),
    log_light=Control("Sll", "ll", quoted=False),
    flame_color=Control("Sfs", "fs", quoted=True),
    level_max=5,
    flame_colors={1: "yellow", 2: "blue", 3: "yellow_blue", 4: "cycle"},
    heater={
        True: HeaterSpec(tuple(range(15, 31)), always_on=31, off=32),
        False: HeaterSpec(tuple(range(59, 87)), always_on=87, off=88),
    },
)

# Untested: reconstructed from the vendor app, no hardware available.
INCH42 = ModelProfile(
    encrypted=True,
    flame_level=Control("Mbl", "Mbl", quoted=False),
    log_light=Control("Sls", "Sls", quoted=True),
    flame_color=Control("Mfs", "Mfs", quoted=True),
    level_max=4,
    flame_colors={i: f"style_{i}" for i in range(1, 6)},
    heater={
        True: HeaterSpec((18, 21, 24, 27, 29, 32), always_on=40, off=0),
        False: HeaterSpec((65, 70, 75, 80, 85, 90), always_on=104, off=0),
    },
)


class FireplaceError(Exception):
    """Communication with the fireplace failed."""


@dataclass(frozen=True)
class FireplaceState:
    """Decoded fireplace state."""

    profile: ModelProfile
    power: bool
    flame_level: int
    flame_color: int
    log_light: int
    is_celsius: bool
    current_temp: int | None
    heater_setting: int | None
    timer_remaining: int
    timer_active: bool
    error: int
    raw: dict[str, Any] = field(repr=False)

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> FireplaceState:
        def num(key: str, default: int = 0) -> int:
            try:
                return int(data.get(key, default))
            except (TypeError, ValueError):
                return default

        profile = INCH42 if data.get("Nem") == MODEL_42INCH else STANDARD
        return cls(
            profile=profile,
            power=num("po") == 1,
            flame_level=num(profile.flame_level.state_key),
            flame_color=num(profile.flame_color.state_key, 1),
            log_light=num(profile.log_light.state_key),
            is_celsius=num("tc") == 1,
            current_temp=num("tp") if "tp" in data else None,
            heater_setting=num("tt") if "tt" in data else None,
            timer_remaining=num("ts"),
            timer_active=num("tr") == 1,
            error=num("ERR"),
            raw=data,
        )

    @property
    def model(self) -> str | None:
        return self.raw.get("Nem")

    @property
    def heater(self) -> HeaterSpec:
        return self.profile.heater[self.is_celsius]

    @property
    def heater_on(self) -> bool:
        return self.heater_setting is not None and self.heater_setting != self.heater.off

    @property
    def heater_always_on(self) -> bool:
        return self.heater_setting == self.heater.always_on

    @property
    def target_temp(self) -> int | None:
        """Thermostat setpoint, or None when the heater is off or always on."""
        if self.heater_setting in self.heater.setpoints:
            return self.heater_setting
        return None


def encrypt_command(plaintext: bytes, iv: str) -> bytes:
    """Encrypt a command the way the vendor app does for 42INCHBT models."""
    padded = plaintext + b"\0" * (-len(plaintext) % 16)
    encryptor = Cipher(algorithms.AES(ENCRYPTION_KEY), modes.CBC(iv.encode("ascii"))).encryptor()
    return base64.b64encode(encryptor.update(padded) + encryptor.finalize()) + b"\n"


class KomodoFireplace:
    """Sends commands to one fireplace, connecting on demand or staying connected."""

    def __init__(self, ble_device: BLEDevice, keep_connected: bool = False) -> None:
        self._ble_device = ble_device
        self._keep_connected = keep_connected
        self._client: BleakClientWithServiceCache | None = None
        self._connect_lock = asyncio.Lock()
        self._command_lock = asyncio.Lock()
        self._buffer = ""
        self._reply: asyncio.Future[dict[str, Any]] | None = None
        self._last_command = 0.0
        self._callbacks: list[Callable[[FireplaceState], None]] = []
        self.state: FireplaceState | None = None

    @property
    def address(self) -> str:
        return self._ble_device.address

    def set_ble_device(self, ble_device: BLEDevice) -> None:
        """Update the device handle, e.g. when another Bluetooth proxy hears it better."""
        self._ble_device = ble_device

    def register_callback(self, callback: Callable[[FireplaceState], None]) -> Callable[[], None]:
        """Call ``callback`` with the new state after every command. Returns an unsubscribe."""
        self._callbacks.append(callback)
        return lambda: self._callbacks.remove(callback)

    async def update(self) -> FireplaceState:
        return await self._send({"C": CMD_STATUS})

    async def set_power(self, on: bool) -> FireplaceState:
        return await self._send({"C": "Spo", "v1": "1" if on else "0"})

    async def set_flame_level(self, level: int) -> FireplaceState:
        profile = (await self._state()).profile
        return await self._set_control(profile.flame_level, _clamp(level, 0, profile.level_max))

    async def set_log_light(self, level: int) -> FireplaceState:
        profile = (await self._state()).profile
        return await self._set_control(profile.log_light, _clamp(level, 0, profile.level_max))

    async def set_flame_color(self, color: int) -> FireplaceState:
        profile = (await self._state()).profile
        if color not in profile.flame_colors:
            raise ValueError(f"Invalid flame color {color}")
        return await self._set_control(profile.flame_color, color)

    async def set_celsius(self, celsius: bool) -> FireplaceState:
        return await self._send({"C": "Stc", "v1": "1" if celsius else "0"})

    async def set_timer(self, seconds: int) -> FireplaceState:
        return await self._send({"C": "Sts", "v1": str(_clamp(seconds, 0, TIMER_MAX_SECONDS))})

    async def set_target_temperature(self, temp: float) -> FireplaceState:
        """Run the heater as a thermostat at the nearest supported setpoint (in the fireplace's unit)."""
        setpoints = (await self._state()).heater.setpoints
        return await self._set_heater(min(setpoints, key=lambda s: abs(s - temp)))

    async def set_heater_always_on(self) -> FireplaceState:
        return await self._set_heater((await self._state()).heater.always_on)

    async def set_heater_off(self) -> FireplaceState:
        return await self._set_heater((await self._state()).heater.off)

    async def disconnect(self) -> None:
        async with self._connect_lock:
            client, self._client = self._client, None
            if client and client.is_connected:
                with contextlib.suppress(BleakError):
                    await client.disconnect()

    async def _state(self) -> FireplaceState:
        return self.state or await self.update()

    async def _set_control(self, control: Control, value: int) -> FireplaceState:
        return await self._send({"C": control.command, "v1": str(value) if control.quoted else value})

    async def _set_heater(self, value: int) -> FireplaceState:
        return await self._send({"C": "Stt", "v1": str(value)})

    async def _send(self, payload: dict[str, Any]) -> FireplaceState:
        async with self._command_lock:
            try:
                try:
                    return await self._send_locked(payload)
                except (BleakError, TimeoutError, FireplaceError) as err:
                    # Reconnect once: idle links are often dropped without notice.
                    _LOGGER.debug("%s: %s failed (%s), retrying", self.address, payload, err)
                    await self.disconnect()
                    try:
                        return await self._send_locked(payload)
                    except (BleakError, TimeoutError, FireplaceError) as err2:
                        raise FireplaceError(f"Command {payload['C']} failed: {err2}") from err2
            finally:
                if not self._keep_connected:
                    await self.disconnect()

    async def _send_locked(self, payload: dict[str, Any]) -> FireplaceState:
        is_status = payload["C"] == CMD_STATUS
        reply = await self._exchange(payload, wait_for=STATUS_REPLY_TIMEOUT if is_status else SETTER_REPLY_TIMEOUT)
        if reply is None and not is_status:
            reply = await self._exchange({"C": CMD_STATUS}, wait_for=STATUS_REPLY_TIMEOUT)
        if reply is None:
            raise FireplaceError("No reply to status request")
        self._apply(reply)
        assert self.state is not None
        if not is_status:
            for callback in list(self._callbacks):
                callback(self.state)
        return self.state

    def _apply(self, reply: dict[str, Any]) -> None:
        # When switched off the fireplace omits the flame fields; keep the last known values.
        previous = self.state.raw if self.state else {}
        self.state = FireplaceState.from_json({**previous, **reply})
        if self.state.error:
            _LOGGER.warning("%s reports error %s; restarting the fireplace may help", self.address, self.state.error)

    def _encode(self, payload: dict[str, Any]) -> tuple[bytes, bool]:
        """Return the bytes to write and whether they are encrypted."""
        data = (json.dumps(payload, separators=(",", ":")) + "\n").encode()
        if payload["C"] == CMD_STATUS or not self.state or not self.state.profile.encrypted:
            return data, False
        iv = str(self.state.raw.get("iv", ""))
        if len(iv.encode("ascii", "replace")) != 16:
            # The vendor app also falls back to plain text when it has no valid IV.
            _LOGGER.warning("%s: invalid encryption IV %r, sending unencrypted", self.address, iv)
            return data, False
        return encrypt_command(data, iv), True

    async def _exchange(self, payload: dict[str, Any], wait_for: float) -> dict[str, Any] | None:
        """Send one command and return its reply, or None if none arrives within ``wait_for`` seconds."""
        client = await self._ensure_connected()
        wait = COMMAND_SPACING - (time.monotonic() - self._last_command)
        if wait > 0:
            await asyncio.sleep(wait)
        self._buffer = ""
        self._reply = asyncio.get_running_loop().create_future()
        data, encrypted = self._encode(payload)
        _LOGGER.debug("%s -> %s %s", self.address, payload, data)
        try:
            await client.write_gatt_char(WRITE_UUID, data, response=True)
            if encrypted:
                # The vendor app follows every encrypted command with this literal.
                await client.write_gatt_char(WRITE_UUID, b"null", response=True)
            self._last_command = time.monotonic()
            return await asyncio.wait_for(self._reply, wait_for)
        except TimeoutError:
            return None
        finally:
            self._reply = None

    async def _ensure_connected(self) -> BleakClientWithServiceCache:
        async with self._connect_lock:
            if self._client and self._client.is_connected:
                return self._client
            _LOGGER.debug("%s: connecting", self.address)
            client = await establish_connection(
                BleakClientWithServiceCache,
                self._ble_device,
                LOCAL_NAME,
                disconnected_callback=self._on_disconnect,
                ble_device_callback=lambda: self._ble_device,
            )
            try:
                await client.start_notify(NOTIFY_UUID, self._on_notify)
            except BleakError:
                await client.disconnect()
                raise
            self._client = client
            return client

    def _on_disconnect(self, _client: Any) -> None:
        _LOGGER.debug("%s: disconnected", self.address)
        self._client = None
        if self._reply and not self._reply.done():
            self._reply.set_exception(FireplaceError("Disconnected"))

    def _on_notify(self, _char: Any, data: bytearray) -> None:
        self._buffer += data.decode("ascii", "replace")
        while "\r" in self._buffer:
            line, self._buffer = self._buffer.split("\r", 1)
            self._buffer = self._buffer.lstrip("\n")
            line = line.strip()
            if not line:
                continue
            try:
                parsed = json.loads(line)
            except json.JSONDecodeError:
                _LOGGER.debug("%s: ignoring unparsable reply %r", self.address, line)
                continue
            if self._reply and not self._reply.done():
                self._reply.set_result(parsed)


def _clamp(value: float, low: int, high: int) -> int:
    return max(low, min(high, int(value)))
