"""Tests for the fireplace protocol client, using captures from a real SP2618."""

import asyncio
import json
from types import SimpleNamespace

import pytest

ON_STATE = {"po": 1, "fl": 3, "fs": 3, "ll": 3, "ts": 0, "tr": 0, "tc": 1, "tp": 24, "tt": 24}


class FakeLink:
    """Answers commands the way the fireplace does, through the client's notify handler."""

    def __init__(self, fireplace, state: dict):
        self.fireplace = fireplace
        self.state = dict(state)
        self.sent: list[dict] = []
        self.is_connected = True

    async def write_gatt_char(self, _uuid, data: bytes, response: bool) -> None:
        command = json.loads(data)
        self.sent.append(command)
        reply = self._handle(command)
        if reply is not None:
            text = json.dumps(reply, separators=(",", ":")) + "\r\n"
            for i in range(0, len(text), 16):  # replies arrive in small notification chunks
                asyncio.get_running_loop().call_soon(
                    self.fireplace._on_notify, None, bytearray(text[i : i + 16].encode())
                )

    def _handle(self, command: dict) -> dict | None:
        code, value = command["C"], command.get("v1")
        if code == "Gin":
            return self.state
        if code == "Stc":
            new = {"tc": int(value), "tp": 75, "tt": 76}  # the fireplace converts both temperatures
        elif code == "Spo":
            new = {"po": int(value)}
            if value == "0":  # the fireplace drops the flame fields while off
                self.state = {k: v for k, v in self.state.items() if k not in ("fl", "fs", "ll")}
            else:
                new.update(fl=3, fs=3, ll=3)
        else:
            key = {"Sfl": "fl", "Sfs": "fs", "Sll": "ll", "Stt": "tt", "Sts": "ts"}[code]
            new = {key: int(value)}
        if all(self.state.get(k) == v for k, v in new.items()):
            return None  # nothing changed: the fireplace stays silent
        self.state.update(new)
        return self.state


@pytest.fixture
def fireplace(api, monkeypatch):
    return _connected_fireplace(api, monkeypatch, ON_STATE)


def _connected_fireplace(api, monkeypatch, state):
    monkeypatch.setattr(api, "COMMAND_SPACING", 0)
    monkeypatch.setattr(api, "SETTER_REPLY_TIMEOUT", 0.05)
    client = api.KomodoFireplace(SimpleNamespace(address="AA:BB:CC:DD:EE:FF"))
    link = FakeLink(client, state)

    async def connected():
        return link

    monkeypatch.setattr(client, "_ensure_connected", connected)
    client.link = link
    return client


@pytest.mark.parametrize(
    ("raw", "on", "always", "target"),
    [
        ({"tc": 1, "tt": 24}, True, False, 24),
        ({"tc": 1, "tt": 31}, True, True, None),
        ({"tc": 1, "tt": 32}, False, False, None),
        ({"tc": 0, "tt": 76}, True, False, 76),
        ({"tc": 0, "tt": 87}, True, True, None),
        ({"tc": 0, "tt": 88}, False, False, None),
    ],
)
def test_heater_setting_decoding(api, raw, on, always, target):
    state = api.FireplaceState.from_json(raw)
    assert (state.heater_on, state.heater_always_on, state.target_temp) == (on, always, target)


def test_timer_fields(api):
    state = api.FireplaceState.from_json({"ts": 7123, "tr": 1})
    assert state.timer_remaining == 7123
    assert state.timer_active


async def test_status_reassembled_from_chunks(fireplace):
    state = await fireplace.update()
    assert not state.read_only
    assert state.power and state.flame_level == 3 and state.current_temp == 24


async def test_unchanged_setter_falls_back_to_status(fireplace):
    await fireplace.update()
    state = await fireplace.set_flame_level(3)
    assert [c["C"] for c in fireplace.link.sent] == ["Gin", "Sfl", "Gin"]
    assert state.flame_level == 3


async def test_flame_fields_kept_while_off(fireplace):
    await fireplace.update()
    state = await fireplace.set_power(False)
    assert not state.power
    assert (state.flame_level, state.flame_color, state.log_light) == (3, 3, 3)


async def test_heater_commands_use_fireplace_unit(fireplace):
    await fireplace.set_target_temperature(40)
    assert fireplace.link.sent[-1] == {"C": "Stt", "v1": "30"}  # clamped to the Celsius range
    await fireplace.set_heater_off()
    assert fireplace.link.sent[-1] == {"C": "Stt", "v1": "32"}


async def test_heater_values_follow_the_display_unit(fireplace):
    state = await fireplace.set_celsius(False)
    assert fireplace.link.sent[-1] == {"C": "Stc", "v1": "0"}
    assert (state.is_celsius, state.current_temp, state.target_temp) == (False, 75, 76)
    await fireplace.set_heater_off()
    assert fireplace.link.sent[-1] == {"C": "Stt", "v1": "88"}


async def test_commands_notify_callbacks_but_polls_do_not(fireplace):
    seen = []
    fireplace.register_callback(seen.append)
    await fireplace.update()
    await fireplace.set_flame_level(1)
    assert [s.flame_level for s in seen] == [1]


STATE_42 = {"Nem": "42INCHBT", "iv": "A1b2C3d4E5f6G7h8", "po": 1, "tc": 1, "tp": 21, "tt": 24, "Sls": 2, "Mbl": 1}


@pytest.mark.parametrize("model", ["42INCHBT", "SOMETHING_NEW", ""])
@pytest.mark.parametrize(
    ("method", "args"),
    [
        ("set_power", (True,)),
        ("set_flame_level", (3,)),
        ("set_log_light", (3,)),
        ("set_flame_color", (2,)),
        ("set_celsius", (False,)),
        ("set_timer", (600,)),
        ("set_target_temperature", (21,)),
        ("set_heater_always_on", ()),
        ("set_heater_off", ()),
    ],
)
async def test_unverified_models_never_receive_commands(api, monkeypatch, model, method, args):
    fireplace = _connected_fireplace(api, monkeypatch, {**STATE_42, "Nem": model})
    with pytest.raises(api.ReadOnlyError):
        await getattr(fireplace, method)(*args)  # as the first call, before the model is known
    with pytest.raises(api.ReadOnlyError):
        await getattr(fireplace, method)(*args)
    assert fireplace.link.sent == [{"C": "Gin"}]


async def test_unverified_model_state_is_readable(api, monkeypatch):
    state = await _connected_fireplace(api, monkeypatch, STATE_42).update()
    assert state.read_only
    assert (state.model, state.power, state.is_celsius, state.current_temp) == ("42INCHBT", True, True, 21)
