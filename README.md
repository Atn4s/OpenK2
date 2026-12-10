# OpenK2 — MotoSpeed K2 on Linux (and Windows)

**English** · [Português](README.pt-BR.md)

An unofficial configurator for the **MotoSpeed Gaming Keyboard K2**, the 2-key RGB osu! keypad
(USB `04d9:a2d0`). MotoSpeed only ships a Windows app, so there was no way to remap the keys or change
the lighting on Linux. This project fixes that, and it runs on Windows too.

![openk2-gui screenshot](docs/screenshot.png)

- **GUI** (`openk2-gui`) with an animated lighting preview, available in English, Portuguese and Spanish
- **Macros and Ctrl/Shift/Alt combos**, with a macro editor that records what you type
- **CLI** (`openk2`) for scripts and dotfiles
- **No dependencies**: pure Python 3 standard library (Tkinter for the GUI). It talks to the device
  through `hidraw` on Linux and `hid.dll` on Windows
- **No daemon**: settings are stored on the keypad itself, so you can close the app after applying

> [!NOTE]
> ### 🤖 Built by reverse engineering, done by an AI
> The USB protocol was **reverse-engineered by [Claude](https://claude.com/claude-code)** (an AI model by
> Anthropic, working through Claude Code) from a **static analysis** of the official Windows app
> (`MotoSpeed Gaming Keyboard K2.exe`, 2021: `MouseDriver.exe` + `hiddll.dll`). Claude disassembled the
> functions that build each USB packet (lighting, keys, macros, colors), worked out the byte layout and
> wrote this code. The project owner just wanted to use their keyboard on Linux, and nothing else existed.
>
> Every packet matches, byte for byte, what the official app would send (see [PROTOCOL.md](PROTOCOL.md)
> and the tests). The only deliberate difference is optional: brightness below 255 in modes where the
> firmware has no brightness setting (see [Lighting](#lighting)). No code or binaries from MotoSpeed are
> included in this repository.

> [!WARNING]
> **Hardware testing is still limited.** The packets were checked against the disassembled app,
> not a USB capture. If something does not work on your unit, please
> [open an issue](#reporting-problems) with the diagnostic output.

## Features

| Feature | Official app | OpenK2 |
|---|---|---|
| Remap both keys (keyboard, mouse buttons, media keys) | ✅ | ✅ |
| Lighting: 6 modes, speed, 8 colors | ✅ | ✅ |
| 6 extra lighting modes the firmware protocol has | hidden | ✅ (experimental) |
| Brightness in static / breathing modes | slider shown, **never sent** | ✅ (dims the colors) |
| Color picker with palette and R/G/B | ✅ | ✅ (+ hex input) |
| Macros (up to 2, stored on the keypad), recorded from the keyboard | ✅ | ✅ |
| Ctrl/Shift/Alt combined with a key | shown in the UI but **never sent** to the keypad | ✅ (sent as a macro) |
| Runs on | Windows | Linux, Windows (experimental) |

## Installation

### 1. Get it

```bash
git clone https://github.com/Atn4s/OpenK2.git
cd openk2
python3 openk2_gui.py      # GUI
python3 openk2.py info     # CLI: check that the keypad is detected
```

Or install the `openk2` and `openk2-gui` commands with [pipx](https://pipx.pypa.io/):

```bash
pipx install .
```

Tkinter is part of Python, but some distros package it separately:
`sudo apt install python3-tk` (Debian/Ubuntu), `sudo dnf install python3-tkinter` (Fedora),
`sudo pacman -S tk` (Arch).

### 2. Allow access without sudo (Linux, once)

By default Linux only lets root talk to the keypad. A udev rule gives your user access, and you only
have to install it once:

- **GUI:** if the keypad is plugged in but not accessible, OpenK2 opens a dialog that **shows the
  exact commands** it will run and asks for your administrator password (via `pkexec`). You can also
  copy the commands and run them yourself.
- **CLI:** `openk2 install-udev` shows the same commands and asks before running them.
- **Manually:**

  ```bash
  sudo cp 70-motospeed-k2.rules /etc/udev/rules.d/
  sudo udevadm control --reload-rules && sudo udevadm trigger
  ```

If it still says "no permission" afterwards, unplug and replug the K2.

### Windows (experimental)

Install [Python 3](https://www.python.org/downloads/) (it includes Tkinter), download the project, and
run `py openk2_gui.py` (or `pipx install .` to get the `openk2` / `openk2-gui` commands). No driver
and no udev step are needed: OpenK2 talks to the keypad through `hid.dll`, the same way the official
app does. Close the official MotoSpeed app first so the two don't overwrite each other.
The Windows backend (`openk2_win.py`) has not been tested on real hardware yet, so reports are welcome.

## Usage

### GUI

- **Keys tab:** click one of the two keys in the preview, then pick a key, mouse button or media
  function. Type a combo such as `ctrl+c` and click **Use on this key**, or open the
  **Macro editor** (see [Combos and macros](#combos-and-macros)).
- **Lighting tab:** pick an effect and set the speed and brightness. Only the controls that apply to
  the chosen mode are shown. To change a color, click one of the 8 color slots, then pick the color
  on the palette (hue × saturation, with a brightness bar below) or type R/G/B or a hex code.
- Press **Apply to keyboard** to send everything. The language selector is at the top (🌐).

Settings are saved in `~/.config/openk2/` (`%APPDATA%\openk2\` on Windows): `config.json` for the
keypad and `gui.json` for the language.

### CLI

```bash
openk2 keys z x                          # key 1 = Z, key 2 = X
openk2 keys mouse_left mouse_right
openk2 keys ctrl+c ctrl+v                # combos with Ctrl/Shift/Alt/Win
openk2 macro 1 "ctrl+c 50ms ctrl+v"      # key 1 = a macro
openk2 macro 2 "+shift a b -shift" --repeat hold
openk2 light --mode static --color 00aaff --brightness 128
openk2 light --mode wave --brightness 200 --length 8
openk2 light --mode cycle_breathing --speed 4 --colors ff0000 00ff00 0000ff
openk2 list-keys                         # all accepted names
openk2 show                              # saved configuration
openk2 apply                             # resend the saved configuration
openk2 reset                             # back to defaults (Z/X, static)
openk2 -n light --mode neon              # -n = dry run, only print the packets
openk2 --lang pt info                    # messages in pt / en / es (default: from $LANG)
```

(Use `python3 openk2.py …` if you did not install it.) Like the official app, every command sends the
**full** configuration (lighting + keys + macros + colors).

### Combos and macros

The keypad has no field for modifiers in its key table, so a combo like `ctrl+c` is stored as a small
**macro**: press Ctrl, press C, release C, release Ctrl. The firmware keeps at most **2** macros,
which is enough for both keys.

**Macro editor.** It works like the official app's:

![macro editor](docs/macro-editor.png)

- Click **● Record**, type on your keyboard, and click **■ Stop**. Holding a key down is recorded as
  one press and one release, and anything still held when you stop is released automatically.
- The delay used while recording can be **as typed**, **fixed**, or **minimum (2 ms)**.
- In the event list you can reorder (▲ ▼), delete, change the delay of the selected events, or insert
  keys and mouse buttons by hand (tap, press only, release only).
- Give the macro a name (shown on the key in the preview) and pick the repeat mode.
- Keys are recorded by physical position, so layouts like ABNT2 (`ç`) work.

**Text syntax** (CLI, the GUI quick field, and `config.json`): steps separated by spaces.

| Step | Meaning |
|---|---|
| `a`, `f5`, `mouse_left` | tap a key (press + release) |
| `ctrl+c`, `ctrl+shift+esc`, `win+d` | tap a combo (press in order, release in reverse) |
| `+shift` / `-shift` | only press / only release |
| `50ms` | wait after the previous step (default 10 ms, max 2540 ms) |

Modifier names: `ctrl`, `shift`, `alt`, `win` (or `lctrl`, `rshift`, `ralt`, `altgr`, `rmeta`…).
Mouse buttons work too: `mouse_left/right/middle/back/forward`, `scroll_up/down`.
A macro holds up to 62 bytes (about 15 key taps). Every pressed key must be released.

**Repeat mode** (`--repeat`): `count` plays the macro `--loops` times (1..255, default 1),
`toggle` starts/stops on each press, `hold` repeats while the key is held.

In `config.json` a key can be a name (`"z"`), a combo (`"ctrl+c"`) or a macro:
`{"macro": "ctrl+c 50ms ctrl+v", "repeat": "count", "loops": 1, "name": "Copy & paste"}`.

> [!NOTE]
> The macro byte format was taken from the official app, but it has not been tested on the
> keypad yet. In particular, delays above 254 ms use an odd encoding in the official app, so long
> waits may not be exact. Please report how it behaves on your unit.

### Lighting

**Modes:** `off, static, breathing, cycle_breathing, neon, wave`, plus the extras
`trail, trail_bounce, slide, yoyo, pinball, shooting_star`.

The official app only shows the first six. The extras exist in the firmware protocol but are hidden
in the official app, so they may not work on the K2; the GUI lists them separately.

How the settings reach the keypad:
- **speed**: 1..5 for breathing and the extra modes; 1..10 for `neon` and `wave`, stored as `--length`
  (the official app labels that slider "Frequency");
- **brightness**: the firmware only takes it in `neon` and `wave`. In the other modes OpenK2 dims the
  colors it sends instead (at 255 the bytes are identical to the official app);
- `static` and `breathing` use **color 1** only; the cycling modes use all 8.

## Reporting problems

Please include the output of:

```bash
python3 openk2.py info
for d in /sys/class/hidraw/hidraw*; do echo $d; grep HID_ID $d/device/uevent; xxd $d/device/report_descriptor | head; done
```

On Windows, `py openk2.py info` is enough.

Things that still need confirmation on more units:
- that the two physical keys are firmware slots 0 and 1;
- that colors come out right (no red/blue swap);
- macros and combos, especially delays above 254 ms;
- brightness in static / breathing (color dimming);
- whether the extra lighting modes do anything;
- the Windows backend.

## Development

```bash
python3 -m unittest -v test_openk2
```

| File | Contents |
|---|---|
| `openk2.py` | protocol, packet builder, macros, hidraw access, CLI |
| `openk2_win.py` | Windows backend (`hid.dll` through ctypes) |
| `openk2_gui.py` | Tkinter GUI: preview, color palette, macro editor |
| `openk2_i18n.py` | translations (pt, en, es) — new languages are welcome, just add a block to `STRINGS` |
| `test_openk2.py` | byte-level packet and macro tests, key mapping and i18n consistency tests |
| `PROTOCOL.md` / `PROTOCOLO.md` | the reverse-engineered USB protocol (English / Portuguese) |
| `70-motospeed-k2.rules` | udev rule |

Contributions are welcome, especially hardware reports for macros, Windows, and other K2
revisions.

## Disclaimer

This is an independent project, not affiliated with or endorsed by MotoSpeed. "MotoSpeed" and "K2"
are used only to identify the compatible hardware. The protocol was reverse-engineered for
interoperability. Use at your own risk.

## License

[MIT](LICENSE)
