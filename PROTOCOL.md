# MotoSpeed K2 USB protocol

[Português](PROTOCOLO.md)

Reverse-engineered by Claude (Anthropic) through static analysis of the official Windows app
(Inno Setup 5.5.7 installer, `MouseDriver.exe` + `hiddll.dll`). Function addresses below refer to
`MouseDriver.exe`.

The app is a **reused generic Chinese mouse driver** (strings such as "DPI", "Gun", "Sensor=3050"),
which is why the protocol carries mouse fields the K2 ignores.

## Device

- `Data.ini`: `VID=04D9`, `PID=A2D0` (Holtek), `Sensor=3050`.
- `hiddll.dll` opens **two** HID collections (`HidP_GetCaps`):
  - **command**: `UsagePage 0xFF01, Usage 0x01` → `SetHIDFeature`
  - **data**: `UsagePage 0xFF00, Usage 0x01` → `SetHIDFeature_1`
- Everything is sent with `HidD_SetFeature` (Feature Report). On Linux: `ioctl(HIDIOCSFEATURE)` on hidraw.
- After each successful send the app waits 20 ms. On plug-in it waits 500 ms before opening the device.

| Channel | Report ID | Size |
|---|---|---|
| command | `0x02` | 8 bytes |
| data | `0x05` | 65 bytes (1 + 64) |

## Sequence (on plug-in and on Apply)

1. Lighting: `0x04`
2. Keys: `0x30` + data (and macros `0x32`/`0x33` + data)
3. DPI/colors: `0x31` + data

## `02 04`: lighting (function at `0x418790`)

```
02 04 RR DD MM P1 P2 00
RR = 4 - polling_index (factory profile: 4)
DD = dpi_index + 1 (factory: 1)
MM = mode 0..11: off, breathing, cycle breathing, neon, wave, static,
     trail, bounce trail, slide, yo-yo, pinball, shooting star
if MM ∈ {3,4}: P1 = length (1..10), P2 = brightness (0..255)
else:          P1 = 6 - speed (speed 1..5), P2 = 0xFF
```

What the official app's light page shows (function at `0x40F390`): off: nothing; breathing / cycle
breathing: `frequency_slider` (1..5 → speed) + colors; neon / wave: `brightness_slider` +
`length_slider`, which is labeled **"Frequency" (slow…fast)**, so "length" is really the speed of
those two modes; static: `brightness_slider` + color, but static still sends `P2 = FF`, so that slider
has no effect. Modes 6..11 are `visible="false"` in the skin and probably unsupported on the K2.
OpenK2 applies brightness in non-neon/wave modes by scaling the RGB values in the `0x31` packet.

## `02 30` + data: keys (function at `0x418280`)

Data (64 bytes): 16 slots × `[code, type]`, followed by 16 × uint16 LE from the fixed consumer table
`B5 B6 B7 CD E2 E9 EA 183 18A 192 194 221 223 224 227 22A`.

| type | code |
|---|---|
| `00` | keyboard HID usage (`04`=A … `E7`=RGUI); `F0` left, `F1` right, `F2` middle, `F3` back, `F4` forward; `E8`/`E9` scroll ↑/↓, `EA`/`EB` tilt; `00` disabled |
| `02` | index into the consumer (media) table |
| `03` | special: `03` DPI+, `04` DPI-, `05`, `09`, `0A` switch light mode … |
| `04`/`14` | macro 1 / macro 2 (code = repeat mode: `00` N times, `01` toggle, `02` while held) |

Modifiers (Ctrl/Shift/Alt/Win): the app's "keyboard key" dialog has modifier checkboxes, and the
result is stored as internal type `0x79`. That type has no entry in the lookup table (`0x4211E0`,
20-byte entries `{app type, slot type, slot code, …}`), so the slot is sent as `00 00` (disabled).
A few built-in shortcuts in the table (Alt+Tab, Alt+F4, Win+D, Win+R, Win+L, Ctrl+N/O/P) carry the
modifier bitmask as the code and the key at +12, but only code and type are copied into the packet,
so those lose their key as well. The slot format simply has no room for modifiers. OpenK2 sends
combos as macros instead.

## `02 32` / `02 33` + data: macros (same function, `0x418280`)

The firmware stores at most 2 macros. The app counts them in slot order: the 1st macro slot becomes
`[repeat, 04]` and is sent with `02 32`, the 2nd becomes `[repeat, 14]` with `02 33`. Each is followed
by a data packet whose 64 bytes are:

```
LL LL  events…  00 padding
LL LL = loop count, uint16 big-endian (UI: 1..255; only used by repeat mode 00)
```

Key events (`press` = type 1, `release` = type 2 in the app; code = HID keyboard usage `04..E7`,
mouse `F0` left, `F1` right, `F2` middle, `F3` back, `F4` forward, `F8`/`F9` scroll up/down):

| delay after the event | bytes |
|---|---|
| ≤ 254 ms | `D0 CC` with `D0 = (delay >> 1) \| 01` (press) or `\| 81` (release) |
| > 254 ms | `D0 CC 00 01 HH LL` with `half = delay >> 1`, `HHLL = half` (big-endian), `D0 = (delay - half + 5) / 10`, `\| 80` on release |

So bit 7 of the first byte is the release flag and the low 7 bits are the delay in 2 ms units
(the app's "Min Delay (2MS)"). The long form is reproduced as the app builds it; what the
firmware does with it is unconfirmed. Mouse moves (`D0 FA X Y`, or `00 FA X Y 00 01 HH LL`) exist
too but are not used by OpenK2. The app builds up to 128 bytes but sends only the first 64, so
OpenK2 rejects macros longer than 62 bytes of events. The recorder stores delays in ms
(`QueryPerformanceCounter`) with a cap of 30 events per macro.

## `02 31` + data: DPI and colors (function at `0x418870`)

64-byte base = 4 lines of the `[ATTRIBUTE]` section of `Data.ini`, with overrides:

| data bytes | contents |
|---|---|
| 0..7 | untouched (`0a 0a 19 19 19 19 0f 02`) |
| 8..15 | 8 encoded DPI levels (sensor 3050: 1..8 as-is, 9..12 → `0x45..0x48`, disabled → `|0x80`) |
| 16..39 | 8 lighting colors, RGB |
| 40..63 | 8 DPI-level colors, RGB |

## Open questions (need hardware)

- Confirm that the physical keys are slots 0 and 1.
- Confirm the RGB byte order on the LEDs.
- Decode the firmware input reports (the app receives DPI/polling change messages from the device).
