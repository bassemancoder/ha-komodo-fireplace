# Source Pro / Komodo Bluetooth fireplace protocol

Reverse-engineered from the discontinued Android app "Fireplace Remote Source Pro"
(`com.bullb.fireplace`, later `com.keny.fireplacebluetooth`) and verified on a
Komodo SP2618-HE-FGPBBT (Source Pro Industries, FCC ID 2AFOO-SP2618FPBT).

The fireplace advertises as `FirePlace` with manufacturer ID `0x0233`. The service UUID below is in
the main advertisement; the name is only in the scan response, so passive scanners don't see it.
The vendor app accepted any device whose name contains `FirePlace` and, when adding one, required a
signal of at least −60 dBm (about 1 m). It needs no pairing, PIN or encryption, so anyone in
Bluetooth range can control it.

## GATT

| UUID | Use |
|---|---|
| `18704c6e-19b9-4cbb-8100-42a459142300` | Service |
| `18704c6e-19b9-4cbb-8100-42a459142302` | Commands (write with response) |
| `18704c6e-19b9-4cbb-8100-42a459142301` | Replies (notify) |
| `0000ffe1-0000-1000-8000-00805f9b34fb` (service `ffe0`) | Mirrors the replies; not needed |

## Framing

- A command is compact JSON followed by `\n`, for example `{"C":"Spo","v1":"1"}\n`.
- A reply is JSON terminated by `\r\n`, split over several notifications. Buffer until `\r`.
- Every command that changes something is answered with the full state. A command
  that changes nothing gets no reply, so send `Gin` to read the state.
- Leave at least 500 ms between commands.

## Commands

| `C` | `v1` | Meaning |
|---|---|---|
| `Gin` | — | Get the full state |
| `Spo` | `"0"` / `"1"` | Power |
| `Sfl` | `"0"` – `"5"` | Flame brightness |
| `Sfs` | `"1"` – `"4"` | Flame color: 1 yellow, 2 blue, 3 yellow + blue, 4 color cycle |
| `Sll` | `0` – `5` (a number, not a string) | Log/ember light |
| `Stt` | number as string | Heater: thermostat setpoint, always on, or off (see below) |
| `Stc` | `"0"` / `"1"` | Temperature unit, 1 = Celsius. Converts `tp` and `tt`. |
| `Sts` | seconds as string | Sleep timer, 0 cancels, at most 32400 (9 h) |

Heater values for `Stt`:

| Unit | Thermostat | Always on | Off |
|---|---|---|---|
| Celsius | 15 – 30 | 31 | 32 |
| Fahrenheit | 59 – 86 | 87 | 88 |

Seen in the newer app but not decoded: see [Other models](#other-models).

## State

```json
{"po":1,"fl":3,"fs":3,"ll":3,"ts":0,"tr":0,"tc":1,"tp":24,"tt":24,"ch":0,"cm":0,"cs":50,"12":"1"}
```

| Key | Meaning |
|---|---|
| `po` | Power |
| `fl` | Flame brightness |
| `fs` | Flame color |
| `ll` | Log light |
| `ts` | Sleep timer seconds remaining |
| `tr` | 1 while the sleep timer runs |
| `tc` | 1 = Celsius |
| `tp` | Room temperature, in the fireplace's unit |
| `tt` | Heater setting (see `Stt`) |
| `ch`, `cm`, `cs` | Hours, minutes and seconds of a running counter; resets when the fireplace is switched off |
| `12` | Unknown, always `"1"` |
| `Nem` | Model identifier. Absent on the SP2618; the integration is read-only when it is present |
| `ERR` | Error code. Above 0, the vendor app shows "Unknown Error: please restart your fireplace" |
| `iv` | Encryption IV, `42INCHBT` models only |

When the fireplace is off, `fl`, `fs` and `ll` are left out of the state. The reply can also be just `{"po":0}`.

## Other models

### `42INCHBT` models (not verified)

Taken from the vendor app's code (version 1.5.9) and **not tested on hardware**. The integration does
not implement these commands: it only reads the state of these models. Please open an issue with your
diagnostics if you own one.

The state includes `"Nem":"42INCHBT"` and an `iv` string. The state request (`Gin`) and all
replies stay in plain JSON; every other command is encrypted:

1. Build the command as usual, including the trailing `\n`: `{"C":"Spo","v1":"1"}\n`.
2. Zero-pad it to a multiple of 16 bytes.
3. Encrypt with AES-128-CBC (no padding scheme):
   - key `11f13121978e32b1261c9b64762072dd` (hex), the same for every fireplace;
   - IV = the 16 ASCII characters of `iv`, used as raw bytes.
4. Base64-encode (no line wrapping) and append `\n`.
5. The app then writes the literal `null` (no newline).

If `iv` is not 16 characters, the app sends the command unencrypted.

Example with `iv` = `A1b2C3d4E5f6G7h8`: `{"C":"Spo","v1":"1"}\n` becomes
`OSmOJUdNSyYhTJK7vEwJi/sDVaBgKO9Id2J3B8D7qPs=\n`.

These models use different controls, mirrored by state keys of the same name:

| `C` | `v1` | Meaning |
|---|---|---|
| `Mbl` | `0` – `4` (a number) | Flame brightness |
| `Sls` | `"0"` – `"4"` | Log light |
| `Mfs` | `"1"` – `"5"` | Flame color style (animated; the app shows them as C1–C5) |

`Spo`, `Stt`, `Stc` and `Sts` work as on the standard model, except for the heater values:

| Unit | Thermostat | Always on | Off |
|---|---|---|---|
| Celsius | 18, 21, 24, 27, 29, 32 | 40 | 0 |
| Fahrenheit | 65, 70, 75, 80, 85, 90 | 104 | 0 |

When the unit changes, the app also sends `Stt` again with the step at the same position
in the other unit's list.

### Commands only in vendor app 1.7.2

The Flutter rewrite of the app also contains `Gnn`, `Str`, `Sse`, `Sia`, `Saq`, `Swq`, `Syr`,
`Mgm` and `Mme`. Their arguments are not known. The SP2618 does not answer `Gnn`, so they are
probably for other models. The app's screens add a "Display setting" with "Classic" and "Dual"
options, which may be related; everything else in the app maps to the commands above.
