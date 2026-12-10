#!/usr/bin/env python3
"""openk2 - configurador Linux para o teclado MotoSpeed Gaming Keyboard K2 (keypad OSU de 2 teclas).

Protocolo obtido por engenharia reversa (analise estatica, feita pelo Claude, da Anthropic)
do app oficial para Windows (MouseDriver.exe + hiddll.dll, versao de 2021). Detalhes em PROTOCOLO.md.

Resumo:
  * USB 04D9:A2D0 (Holtek). Dois "canais" HID vendor-defined, ambos via Feature Reports:
      - comando: usage page 0xFF01, report ID 0x02, 8 bytes
      - dados:   usage page 0xFF00, report ID 0x05, 65 bytes
  * O app oficial sempre envia a configuracao inteira: luz (0x04), teclas (0x30), macros (0x32/0x33),
    cores (0x31).
  * Funciona no Linux (hidraw) e no Windows (hid.dll, ver openk2_win.py).
"""

import argparse
import copy
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time

IS_WINDOWS = sys.platform == "win32"
if IS_WINDOWS:
    import openk2_win
else:
    import fcntl

from openk2_i18n import LANGUAGES, set_language, tr

__version__ = "0.1.0"

VID, PID = 0x04D9, 0xA2D0
CMD_REPORT_ID, DATA_REPORT_ID = 0x02, 0x05
CMD_LEN, DATA_LEN = 8, 65
CMD_PAGE, DATA_PAGE = 0xFF01, 0xFF00
SEND_DELAY = 0.02  # o app oficial faz Sleep(20) apos cada SetFeature bem sucedido

if IS_WINDOWS:
    _CONFIG_HOME = os.environ.get("APPDATA") or os.path.expanduser("~")
else:
    _CONFIG_HOME = os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config"))
CONFIG_PATH = os.path.join(_CONFIG_HOME, "openk2", "config.json")
LEGACY_CONFIG_PATH = os.path.join(_CONFIG_HOME, "k2ctl", "config.json")  # nome antigo do projeto

# --------------------------------------------------------------------------- luz

LIGHT_MODES = [
    "off",            # 0 Desligado
    "breathing",      # 1 Respiracao cor unica (usa cor 1)
    "cycle_breathing",# 2 Respiracao ciclica (8 cores)
    "neon",           # 3 Neon
    "wave",           # 4 Onda
    "static",         # 5 Estatico (usa cor 1)
    "trail",          # 6 拖尾 (rastro)
    "trail_bounce",   # 7 来回拖尾 (rastro vai-e-volta)
    "slide",          # 8 滑动 (deslizar)
    "yoyo",           # 9 YO-YO
    "pinball",        # 10 弹珠 (bolinha)
    "shooting_star",  # 11 飞星 (estrela cadente)
]

# --------------------------------------------------------------------------- teclas
# Cada slot de tecla vira 2 bytes no pacote 0x30: [codigo, tipo]
#   tipo 0x00: codigo < 0xE8 = HID usage de teclado; 0xF0..0xF4 = botoes de mouse; 0xE8..0xEB = scroll
#   tipo 0x02: codigo = indice na tabela de teclas multimidia (consumer) enviada no proprio pacote
#   tipo 0x03: funcoes especiais (troca de modo de luz, etc.)

HID_KEYS = {}
for _i, _c in enumerate("abcdefghijklmnopqrstuvwxyz"):
    HID_KEYS[_c] = 0x04 + _i
for _i, _c in enumerate("1234567890"):
    HID_KEYS[_c] = 0x1E + _i
HID_KEYS.update({
    "enter": 0x28, "esc": 0x29, "backspace": 0x2A, "tab": 0x2B, "space": 0x2C,
    "minus": 0x2D, "equal": 0x2E, "leftbrace": 0x2F, "rightbrace": 0x30, "backslash": 0x31,
    "semicolon": 0x33, "apostrophe": 0x34, "grave": 0x35, "comma": 0x36, "dot": 0x37,
    "slash": 0x38, "capslock": 0x39,
    "printscreen": 0x46, "scrolllock": 0x47, "pause": 0x48, "insert": 0x49, "home": 0x4A,
    "pageup": 0x4B, "delete": 0x4C, "end": 0x4D, "pagedown": 0x4E,
    "right": 0x4F, "left": 0x50, "down": 0x51, "up": 0x52, "numlock": 0x53,
    "kp_slash": 0x54, "kp_asterisk": 0x55, "kp_minus": 0x56, "kp_plus": 0x57, "kp_enter": 0x58,
    "kp_1": 0x59, "kp_2": 0x5A, "kp_3": 0x5B, "kp_4": 0x5C, "kp_5": 0x5D, "kp_6": 0x5E,
    "kp_7": 0x5F, "kp_8": 0x60, "kp_9": 0x61, "kp_0": 0x62, "kp_dot": 0x63,
    "lctrl": 0xE0, "lshift": 0xE1, "lalt": 0xE2, "lmeta": 0xE3,
    "rctrl": 0xE4, "rshift": 0xE5, "ralt": 0xE6, "rmeta": 0xE7,
})
for _i in range(12):
    HID_KEYS["f%d" % (_i + 1)] = 0x3A + _i
# teclas extras de layouts ISO/ABNT2: "\\ |" ao lado do Shift esquerdo, "/ ?" ao lado do Shift direito
HID_KEYS.update({"iso_backslash": 0x64, "menu": 0x65, "kp_comma": 0x85, "intl1": 0x87})
HID_KEYS.update({"-": 0x2D, "=": 0x2E, "[": 0x2F, "]": 0x30, "\\": 0x31, ";": 0x33,
                 "'": 0x34, "`": 0x35, ",": 0x36, ".": 0x37, "/": 0x38})

# Nomes alternativos aceitos (nao aparecem nas listas para nao duplicar)
KEY_ALIASES = {
    "ctrl": "lctrl", "control": "lctrl", "shift": "lshift", "alt": "lalt", "altgr": "ralt",
    "win": "lmeta", "super": "lmeta", "meta": "lmeta", "gui": "lmeta", "cmd": "lmeta",
    "lwin": "lmeta", "rwin": "rmeta", "return": "enter", "escape": "esc", "del": "delete",
    "ins": "insert", "pgup": "pageup", "pgdn": "pagedown", "caps": "capslock",
}

# Tabela "consumer" fixa que o app envia nos bytes 32..63 do pacote de teclas
CONSUMER_TABLE = [0x00B5, 0x00B6, 0x00B7, 0x00CD, 0x00E2, 0x00E9, 0x00EA, 0x0183,
                  0x018A, 0x0192, 0x0194, 0x0221, 0x0223, 0x0224, 0x0227, 0x022A]

SPECIAL_ACTIONS = {
    "disabled":       (0x00, 0x00),
    "mouse_left":     (0xF0, 0x00),
    "mouse_right":    (0xF1, 0x00),
    "mouse_middle":   (0xF2, 0x00),
    "mouse_back":     (0xF3, 0x00),
    "mouse_forward":  (0xF4, 0x00),
    "scroll_up":      (0xE8, 0x00),
    "scroll_down":    (0xE9, 0x00),
    "tilt_left":      (0xEA, 0x00),
    "tilt_right":     (0xEB, 0x00),
    "next_track":     (0x00, 0x02),
    "prev_track":     (0x01, 0x02),
    "stop":           (0x02, 0x02),
    "play_pause":     (0x03, 0x02),
    "mute":           (0x04, 0x02),
    "volume_up":      (0x05, 0x02),
    "volume_down":    (0x06, 0x02),
    "media_player":   (0x07, 0x02),
    "email":          (0x08, 0x02),
    "calculator":     (0x09, 0x02),
    "my_computer":    (0x0A, 0x02),
    "browser_search": (0x0B, 0x02),
    "browser_home":   (0x0C, 0x02),
    "browser_back":   (0x0D, 0x02),
    "browser_refresh":(0x0E, 0x02),
    "browser_favorites": (0x0F, 0x02),
    "light_mode_switch": (0x0A, 0x03),
}

# O firmware tem 16 slots (o app e um driver de mouse generico reaproveitado).
# O K2 so tem 2 teclas fisicas; assume-se que sao os slots 0 e 1.
# Os slots 2..15 recebem exatamente o que o app oficial envia numa instalacao nova
# (Data/profile.bin): meio, voltar, avancar, DPI+, DPI-, ?, 6x vazio, scroll cima/baixo.
DEFAULT_HIDDEN_SLOTS = [
    (0xF2, 0x00), (0xF4, 0x00), (0xF3, 0x00), (0x03, 0x03), (0x04, 0x03), (0x09, 0x03),
    (0x00, 0x00), (0x00, 0x00), (0x00, 0x00), (0x00, 0x00), (0x00, 0x00), (0x00, 0x00),
    (0xE8, 0x00), (0xE9, 0x00),
]

# --------------------------------------------------------------------------- pacote 0x31
# Base de 64 bytes = secao [ATTRIBUTE] do Data.ini do app oficial.
ATTRIBUTE_BASE = bytes.fromhex(
    "0a0a191919190f020409131d27315d71"
    "ff000000ff000000ffffff0000ffffff"
    "00ffffffffff5500ff000000ff000000"
    "ffffff0000ffffff00ffffffffff5500")
assert len(ATTRIBUTE_BASE) == 64

# Valores que o app oficial envia por padrao (sensor "3050" no Data.ini, profile.bin de fabrica)
DEFAULT_DPI_LEVELS = [2, 8, 12, 16, 24, 32, 48, 80]
DEFAULT_DPI_COLORS = ["ff0000", "00ff00", "0000ff", "ffff00", "00ffff", "a851ff", "ffffff", "ffffff"]

# O firmware so recebe brilho (e a velocidade 1..10 no campo "length") nos modos neon e wave.
# Nos outros modos o OpenK2 aplica o brilho escurecendo as cores do pacote 0x31.
FIRMWARE_BRIGHTNESS_MODES = ("neon", "wave")
# Modos que o app oficial esconde (visible="false" no skin): talvez o K2 nao tenha.
EXTRA_LIGHT_MODES = ("trail", "trail_bounce", "slide", "yoyo", "pinball", "shooting_star")

DEFAULT_CONFIG = {
    "keys": ["z", "x"],
    "light": {
        "mode": "static",
        "brightness": 255,   # 0..255 (neon/wave: firmware; outros modos: escurece as cores)
        "speed": 3,          # 1..5 (lento..rapido)
        "length": 3,         # 1..10: velocidade dos modos neon/wave ("Frequencia" no app oficial)
        "colors": ["ff0000", "00ff00", "0000ff", "ffff00", "ff00ff", "00ffff", "ff8000", "ffffff"],
    },
    # Avancado: campos herdados do driver de mouse. Mantidos iguais ao app oficial.
    "advanced": {
        "polling_byte": 4,   # byte 2 do comando 0x04 (app envia 4 - indice da taxa)
        "dpi_index": 0,
    },
}


class K2Error(Exception):
    pass


# --------------------------------------------------------------------------- codificacao

def parse_color(c):
    if isinstance(c, (list, tuple)):
        r, g, b = c
    else:
        s = str(c).strip().lstrip("#")
        try:
            if len(s) != 6:
                raise ValueError
            r, g, b = int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
        except ValueError:
            raise K2Error(tr("err_bad_color", value=c)) from None
    return bytes((r & 0xFF, g & 0xFF, b & 0xFF))


def _raw_hid(a, original):
    """'0x1d' / 'hid:0x1d' -> 0x1d; None se nao for um codigo cru."""
    if not (a.startswith("0x") or a.startswith("hid:")):
        return None
    try:
        code = int(a.split(":")[-1], 0)
    except ValueError:
        code = -1
    if not 0 <= code <= 0xE7:
        raise K2Error(tr("err_hid_range", value=original))
    return code


def action_bytes(action):
    """Converte o nome de uma acao em [codigo, tipo]."""
    if not isinstance(action, str):
        raise K2Error(tr("err_unknown_key", value=action))
    a = action.strip().lower()
    a = KEY_ALIASES.get(a, a)
    if a in SPECIAL_ACTIONS:
        return SPECIAL_ACTIONS[a]
    if a in HID_KEYS:
        return (HID_KEYS[a], 0x00)
    code = _raw_hid(a, action)
    if code is not None:
        return (code, 0x00)
    raise K2Error(tr("err_unknown_key", value=action))


# --------------------------------------------------------------------------- macros
# Formato tirado do app oficial (funcao em 0x418280). Cada macro vai num pacote 02 32 (1a) ou 02 33 (2a)
# + 64 bytes: [loops (uint16 big-endian)] seguido dos eventos. Evento de tecla:
#   atraso <= 254 ms: [b0, codigo]          b0 = (atraso >> 1) | 0x01 (apertar) ou | 0x81 (soltar)
#   atraso  > 254 ms: [b0, codigo, 00, 01, metade_hi, metade_lo]
#                     metade = atraso >> 1; b0 = (atraso - metade + 5) // 10, | 0x80 ao soltar
# codigo = HID usage do teclado (0x04..0xE7) ou botao de mouse (0xF0..0xF4) / scroll (0xF8, 0xF9).
# Na tabela de teclas o slot vira [modo_repeticao, 0x04] (1a macro) ou [modo_repeticao, 0x14] (2a).
# O firmware so guarda 2 macros, o que basta: o K2 tem 2 teclas.
#
# Ctrl/Shift/Alt + tecla: o app oficial tem a opcao, mas manda o slot como 00 00 (desativado).
# O slot de tecla so tem [codigo, tipo], sem campo de modificador, entao combinacoes viram macros:
# "ctrl+c" = apertar Ctrl, apertar C, soltar C, soltar Ctrl.

MACRO_REPEAT_MODES = ["count", "toggle", "hold"]  # 0: N vezes, 1: aperta liga/desliga, 2: enquanto segura
MACRO_SLOT_TYPES = (0x04, 0x14)
MACRO_DEFAULT_DELAY = 10    # ms depois de cada evento
MACRO_MAX_DELAY = 2540      # acima disso o byte de atraso do formato longo estoura
MACRO_MAX_BYTES = DATA_LEN - 1
MACRO_PRESS, MACRO_RELEASE = 1, 2
MACRO_MOUSE = {"mouse_left": 0xF0, "mouse_right": 0xF1, "mouse_middle": 0xF2, "mouse_back": 0xF3,
               "mouse_forward": 0xF4, "scroll_up": 0xF8, "scroll_down": 0xF9}
_WAIT_RE = re.compile(r"^(?:(?:wait|delay):)?(\d+)ms$|^(?:wait|delay):(\d+)$")


def macro_key_code(name):
    """Codigo de uma tecla dentro de macro (teclado, modificadores ou botoes de mouse)."""
    a = str(name).strip().lower()
    a = KEY_ALIASES.get(a, a)
    if a in MACRO_MOUSE:
        return MACRO_MOUSE[a]
    if a in HID_KEYS:
        return HID_KEYS[a]
    code = _raw_hid(a, name)
    if code is not None:
        return code
    raise K2Error(tr("err_unknown_key", value=name))


def _code_names():
    names = {}
    for n, c in HID_KEYS.items():  # prefere nomes legiveis ("minus") aos simbolos ("-")
        if (n.isalnum() or "_" in n) and c not in names:
            names[c] = n
    for n, c in HID_KEYS.items():
        names.setdefault(c, n)
    for n, c in MACRO_MOUSE.items():
        names[c] = n
    return names


MACRO_CODE_NAMES = _code_names()


def macro_event_size(event):
    return len(encode_macro_event(*event))


def format_macro(events):
    """Inverso de parse_macro: eventos -> texto ('ctrl+c' vira '+lctrl c -lctrl')."""
    out, i = [], 0
    while i < len(events):
        kind, code, delay = events[i]
        name = MACRO_CODE_NAMES.get(code, "0x%02x" % code)
        nxt = events[i + 1] if i + 1 < len(events) else None
        if (kind == MACRO_PRESS and delay == MACRO_DEFAULT_DELAY and nxt and nxt[0] == MACRO_RELEASE
                and nxt[1] == code):
            out.append(name)  # aperta + solta em seguida = toque
            delay = nxt[2]
            i += 2
        else:
            out.append(("+" if kind == MACRO_PRESS else "-") + name)
            i += 1
        if delay != MACRO_DEFAULT_DELAY:
            out.append("%dms" % delay)
    return " ".join(out)


def is_combo(text):
    """True se o texto e uma combinacao/macro ('ctrl+c', 'a 50ms b') e nao o nome de uma tecla."""
    t = str(text).strip()
    if not t or t.lower() in HID_KEYS or t.lower() in SPECIAL_ACTIONS or t.lower() in KEY_ALIASES:
        return False
    return "+" in t[1:] or len(t.split()) > 1


def parse_macro(steps):
    """Texto ('ctrl+c 50ms ctrl+v', '+shift a -shift') -> lista de [tipo, codigo, atraso_ms].

    Passos separados por espaco:
      a / ctrl+c     toque (aperta na ordem, solta na ordem inversa)
      +shift         so aperta      -shift   so solta
      100ms          espera depois do evento anterior (padrao: 10 ms)
    """
    if isinstance(steps, str):
        tokens = steps.split()
    elif isinstance(steps, (list, tuple)):
        tokens = [t for s in steps for t in str(s).split()]
    else:
        raise K2Error(tr("err_macro_syntax", value=steps))
    events = []
    for tok in tokens:
        m = _WAIT_RE.match(tok.lower())
        if m:
            if not events:
                raise K2Error(tr("err_macro_wait_first"))
            delay = int(m.group(1) or m.group(2))
            if delay > MACRO_MAX_DELAY:
                raise K2Error(tr("err_macro_delay", value=tok, max=MACRO_MAX_DELAY))
            events[-1][2] = delay
            continue
        if len(tok) > 1 and tok[0] in "+-":
            if "+" in tok[2:]:
                raise K2Error(tr("err_macro_syntax", value=tok))
            kind = MACRO_PRESS if tok[0] == "+" else MACRO_RELEASE
            events.append([kind, macro_key_code(tok[1:]), MACRO_DEFAULT_DELAY])
            continue
        parts = tok.split("+") if "+" in tok[1:] else [tok]
        if any(not p for p in parts):
            raise K2Error(tr("err_macro_syntax", value=tok))
        codes = [macro_key_code(p) for p in parts]
        events += [[MACRO_PRESS, c, MACRO_DEFAULT_DELAY] for c in codes]
        events += [[MACRO_RELEASE, c, MACRO_DEFAULT_DELAY] for c in reversed(codes)]
    if not events:
        raise K2Error(tr("err_macro_empty"))
    held = set()
    for kind, code, _ in events:
        if kind == MACRO_PRESS:
            held.add(code)
        else:
            held.discard(code)
    if held:  # tecla presa (ex.: Shift) ficaria apertada no sistema
        names = {v: k for k, v in list(HID_KEYS.items()) + list(MACRO_MOUSE.items())}
        raise K2Error(tr("err_macro_stuck", keys=", ".join(names.get(c, hex(c)) for c in sorted(held))))
    return events


def encode_macro_event(kind, code, delay):
    """Bytes de um evento, exatamente como o app oficial monta (ver comentario acima)."""
    release = kind == MACRO_RELEASE
    if delay > 0xFE:
        half = delay >> 1
        b0 = ((delay - half + 5) // 10) & 0xFF
        if release:
            b0 |= 0x80
        return bytes((b0, code, 0x00, 0x01, (half >> 8) & 0xFF, half & 0xFF))
    b0 = (delay >> 1) | (0x81 if release else 0x01)
    return bytes((b0 & 0xFF, code))


def encode_macro(events, loops=1):
    """Payload de 64 bytes do pacote 02 32 / 02 33."""
    buf = bytearray(int(loops).to_bytes(2, "big"))
    for kind, code, delay in events:
        buf += encode_macro_event(kind, code, delay)
    if len(buf) > MACRO_MAX_BYTES:
        raise K2Error(tr("err_macro_too_long", size=len(buf) - 2, max=MACRO_MAX_BYTES - 2))
    return bytes(buf.ljust(MACRO_MAX_BYTES, b"\0"))


def macro_spec(entry):
    """(texto, repeticao, loops) se a tecla e uma macro/combinacao; None se e uma tecla normal."""
    if isinstance(entry, dict):
        return entry.get("macro", ""), entry.get("repeat", "count"), entry.get("loops", 1)
    if isinstance(entry, str) and is_combo(entry):
        return entry, "count", 1
    return None


def key_macro(entry):
    """None para tecla normal; senao (eventos, indice_do_modo_de_repeticao, loops), ja validado."""
    spec = macro_spec(entry)
    if spec is None:
        return None
    steps, repeat, loops = spec
    if repeat not in MACRO_REPEAT_MODES:
        raise K2Error(tr("err_macro_repeat", value=repeat, modes=", ".join(MACRO_REPEAT_MODES)))
    if isinstance(loops, bool) or not isinstance(loops, int) or not 1 <= loops <= 255:
        raise K2Error(tr("err_macro_loops", value=loops))
    events = parse_macro(steps)
    encode_macro(events, loops)  # checa o tamanho
    return events, MACRO_REPEAT_MODES.index(repeat), loops


def _cmd(cmd, payload=b""):
    pkt = bytes([CMD_REPORT_ID, cmd]) + bytes(payload)
    return pkt.ljust(CMD_LEN, b"\0")


def _data(payload):
    payload = bytes(payload)
    assert len(payload) == DATA_LEN - 1
    return bytes([DATA_REPORT_ID]) + payload


def light_packet(cfg):
    """Comando 0x04: [02 04 polling dpi modo P1 P2 00]."""
    light = cfg["light"]
    adv = cfg.get("advanced", {})
    mode = light["mode"]
    mode_idx = LIGHT_MODES.index(mode) if isinstance(mode, str) else int(mode)
    if mode_idx in (3, 4):
        p1 = _clamp(light.get("length", 3), 1, 10)
        p2 = _clamp(light.get("brightness", 255), 0, 255)
    else:
        p1 = 6 - _clamp(light.get("speed", 3), 1, 5)
        p2 = 0xFF
    return _cmd(0x04, [adv.get("polling_byte", 4) & 0xFF, (adv.get("dpi_index", 0) + 1) & 0xFF,
                       mode_idx, p1, p2])


def keymap_packets(cfg):
    """Comando 0x30 + dados: 16 slots x 2 bytes, seguido da tabela consumer."""
    keys = list(cfg["keys"])
    if len(keys) > 16:
        raise K2Error(tr("err_max_slots"))
    slots, n_macros = [], 0
    for k in keys:
        m = key_macro(k)
        if m is None:
            slots.append(action_bytes(k))
            continue
        if n_macros >= len(MACRO_SLOT_TYPES):
            raise K2Error(tr("err_max_macros"))
        slots.append((m[1], MACRO_SLOT_TYPES[n_macros]))
        n_macros += 1
    slots += DEFAULT_HIDDEN_SLOTS[len(slots) - 2:] if len(slots) >= 2 else []
    while len(slots) < 16:
        slots.append((0, 0))
    buf = bytearray()
    for code, typ in slots[:16]:
        buf += bytes((code, typ))
    for u in CONSUMER_TABLE:
        buf += u.to_bytes(2, "little")
    return [_cmd(0x30), _data(buf)]


def macro_packets(cfg):
    """02 32 + dados (1a macro), 02 33 + dados (2a), na ordem das teclas. Vazio se nao ha macros."""
    out = []
    for i, m in enumerate(m for m in map(key_macro, cfg["keys"]) if m is not None):
        out += [_cmd(0x32 + i), _data(encode_macro(m[0], m[2]))]
    return out


def dpi_code_3050(levels, enabled=None):
    """Replica a codificacao de DPI do app para o sensor '3050' (irrelevante no K2, mas enviada)."""
    out, prev = [], 0
    table = {1: 1, 2: 2, 3: 3, 4: 4, 5: 5, 6: 6, 7: 7, 8: 8, 9: 0x45, 10: 0x46, 11: 0x47, 12: 0x48}
    for i, v in enumerate(levels):
        if enabled is not None and not enabled[i]:
            val = (prev | 0x80) & 0xFF
        else:
            val = table.get(v, 6)
            prev = val
        out.append(val)
    return out


def colors_packets(cfg):
    """Comando 0x31 + dados: base [ATTRIBUTE], DPIs nos bytes 8..15, 8 cores de luz (16..39), 8 cores DPI (40..63)."""
    buf = bytearray(ATTRIBUTE_BASE)
    buf[8:16] = bytes(dpi_code_3050(cfg.get("advanced", {}).get("dpi_levels", DEFAULT_DPI_LEVELS)))
    light = cfg["light"]
    colors = list(light["colors"])[:8]
    while len(colors) < 8:
        colors.append("000000")
    dim = 255
    if light.get("mode") not in FIRMWARE_BRIGHTNESS_MODES:
        dim = _clamp(light.get("brightness", 255), 0, 255)
    for i, c in enumerate(colors):
        rgb = parse_color(c)
        if dim < 255:
            rgb = bytes(round(v * dim / 255) for v in rgb)
        buf[16 + 3 * i:19 + 3 * i] = rgb
    dcolors = cfg.get("advanced", {}).get("dpi_colors", DEFAULT_DPI_COLORS)
    for i, c in enumerate(dcolors[:8]):
        buf[40 + 3 * i:43 + 3 * i] = parse_color(c)
    return [_cmd(0x31), _data(buf)]


def build_all(cfg):
    """Mesma ordem do app oficial ao conectar / clicar em Aplicar: luz, teclas, macros, cores."""
    return [light_packet(cfg)] + keymap_packets(cfg) + macro_packets(cfg) + colors_packets(cfg)


def _clamp(v, lo, hi):
    return max(lo, min(hi, int(v)))


# --------------------------------------------------------------------------- hidraw

def _ioc(direction, typ, nr, size):
    return (direction << 30) | (size << 16) | (ord(typ) << 8) | nr


def HIDIOCSFEATURE(length):
    return _ioc(3, "H", 0x06, length)


def _usage_pages(desc):
    """Lista as usage pages declaradas num report descriptor HID."""
    pages, i = set(), 0
    while i < len(desc):
        b = desc[i]
        if b == 0xFE:  # item longo
            i += 3 + desc[i + 1]
            continue
        size = (0, 1, 2, 4)[b & 3]
        if (b & 0xFC) == 0x04:  # Usage Page (global)
            pages.add(int.from_bytes(desc[i + 1:i + 1 + size], "little"))
        i += 1 + size
    return pages


def find_devices():
    """Retorna {'cmd': /dev/hidrawX, 'data': /dev/hidrawY} do K2 conectado (no Windows, device paths)."""
    if IS_WINDOWS:
        try:
            return openk2_win.find_devices(VID, PID, {"cmd": CMD_PAGE, "data": DATA_PAGE})
        except OSError:
            return {}
    found = {}
    for sysdir in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        try:
            with open(os.path.join(sysdir, "device", "uevent")) as f:
                uevent = f.read()
        except OSError:
            continue
        hid_id = next((l.split("=", 1)[1] for l in uevent.splitlines() if l.startswith("HID_ID=")), "")
        parts = hid_id.split(":")
        if len(parts) != 3 or int(parts[1], 16) != VID or int(parts[2], 16) != PID:
            continue
        try:
            with open(os.path.join(sysdir, "device", "report_descriptor"), "rb") as f:
                pages = _usage_pages(f.read())
        except OSError:
            pages = set()
        node = "/dev/" + os.path.basename(sysdir)
        if CMD_PAGE in pages:
            found.setdefault("cmd", node)
        if DATA_PAGE in pages:
            found.setdefault("data", node)
    return found


class K2Device:
    def __init__(self, nodes=None):
        nodes = nodes or find_devices()
        if "cmd" not in nodes or "data" not in nodes:
            raise K2Error(tr("err_not_found", nodes=nodes))
        self.nodes = nodes
        self.fds = {}
        opened = {}
        try:
            for k, path in nodes.items():
                if path not in opened:
                    opened[path] = openk2_win.open_device(path) if IS_WINDOWS else os.open(path, os.O_RDWR)
                self.fds[k] = opened[path]
        except PermissionError:
            self.close()
            if IS_WINDOWS:
                raise K2Error(tr("err_permission_win"))
            raise K2Error(tr("err_permission", nodes=", ".join(sorted(set(nodes.values())))))
        except OSError as e:
            self.close()
            raise K2Error(tr("err_io", err=e)) from None

    def close(self):
        for fd in set(self.fds.values()):
            try:
                openk2_win.close(fd) if IS_WINDOWS else os.close(fd)
            except OSError:
                pass
        self.fds = {}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()

    def send(self, pkt):
        fd = self.fds["cmd"] if pkt[0] == CMD_REPORT_ID else self.fds["data"]
        if IS_WINDOWS:
            openk2_win.set_feature(fd, pkt)
        else:
            buf = bytearray(pkt)
            fcntl.ioctl(fd, HIDIOCSFEATURE(len(buf)), buf)
        time.sleep(SEND_DELAY)

    def send_all(self, packets):
        for p in packets:
            self.send(p)


def has_permission(nodes):
    if IS_WINDOWS:  # nao ha regra udev; colecoes vendor-defined ficam abertas para o usuario
        return bool(nodes)
    return bool(nodes) and all(os.access(p, os.R_OK | os.W_OK) for p in set(nodes.values()))


# --------------------------------------------------------------------------- regra udev
# Mesmo conteudo de 70-motospeed-k2.rules (o teste garante). Fica embutido para funcionar
# tambem quando instalado via pipx, sem o arquivo do repositorio.
# O nome precisa vir antes de 73-seat-late.rules, que transforma a tag uaccess em ACL.
UDEV_RULE_PATH = "/etc/udev/rules.d/70-motospeed-k2.rules"
LEGACY_UDEV_RULE_PATH = "/etc/udev/rules.d/99-motospeed-k2.rules"  # nome antigo, rodava tarde demais
UDEV_RULE = """\
# MotoSpeed K2 (04d9:a2d0): lets the logged-in user use OpenK2 without sudo.
# Must sort before 73-seat-late.rules, which turns the uaccess tag into an ACL.
KERNEL=="hidraw*", SUBSYSTEM=="hidraw", ATTRS{idVendor}=="04d9", ATTRS{idProduct}=="a2d0", MODE="0660", TAG+="uaccess"
"""
_UDEV_STEPS = [
    "rm -f " + LEGACY_UDEV_RULE_PATH,
    "udevadm control --reload-rules",
    "udevadm trigger --subsystem-match=hidraw",
    "udevadm settle",
]


def udev_install_commands():
    """Os comandos que a instalacao executa, prontos para colar num terminal (mostrados ao usuario)."""
    lines = ["sudo tee %s > /dev/null <<'EOF'" % UDEV_RULE_PATH, UDEV_RULE.rstrip("\n"), "EOF"]
    return "\n".join(lines + ["sudo " + c for c in _UDEV_STEPS]) + "\n"


def install_udev_rule():
    """Instala a regra como root (via pkexec, que pede a senha). Retorna (ok, mensagem_de_erro).

    Erro "cancelled" = usuario negou/fechou a janela de senha; "no_pkexec" = pkexec ausente.
    """
    if IS_WINDOWS:
        return True, ""
    script = "set -e\ncat > %s\nchmod 644 %s\n%s\n" % (UDEV_RULE_PATH, UDEV_RULE_PATH, "\n".join(_UDEV_STEPS))
    if os.geteuid() == 0:
        cmd = ["sh", "-c", script]
    elif shutil.which("pkexec"):
        cmd = ["pkexec", "sh", "-c", script]
    else:
        return False, "no_pkexec"
    try:
        r = subprocess.run(cmd, input=UDEV_RULE, capture_output=True, text=True)
    except OSError as e:
        return False, str(e)
    if r.returncode == 0:
        return True, ""
    if cmd[0] == "pkexec" and r.returncode in (126, 127):
        return False, "cancelled"
    return False, (r.stderr or r.stdout).strip() or "exit %d" % r.returncode


# --------------------------------------------------------------------------- config

def load_config(path=CONFIG_PATH):
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    if path == CONFIG_PATH and not os.path.exists(path) and os.path.exists(LEGACY_CONFIG_PATH):
        path = LEGACY_CONFIG_PATH
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                user = json.load(f)
            if not isinstance(user, dict):
                raise ValueError("not a JSON object")
        except (OSError, ValueError) as e:
            raise K2Error(tr("err_config", path=path, err=e)) from None
        for k, v in user.items():
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
    # sempre 8 cores, para a GUI e o pacote 0x31
    colors = list(cfg["light"].get("colors") or [])[:8]
    cfg["light"]["colors"] = colors + DEFAULT_CONFIG["light"]["colors"][len(colors):]
    return cfg


def save_config(cfg, path=CONFIG_PATH):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)


def validate(cfg):
    if cfg["light"]["mode"] not in LIGHT_MODES:
        raise K2Error(tr("err_unknown_mode", value=cfg["light"]["mode"]))
    if len(cfg["keys"]) != 2:
        raise K2Error(tr("err_two_keys"))
    build_all(cfg)  # levanta K2Error se algo estiver invalido


def apply_config(cfg, dry_run=False, out=None):
    validate(cfg)
    packets = build_all(cfg)
    if dry_run:
        out = out or sys.stdout
        for p in packets:
            out.write(("CMD  " if p[0] == CMD_REPORT_ID else "DATA ") + p.hex(" ") + "\n")
        return packets
    with K2Device() as dev:
        try:
            dev.send_all(packets)
        except OSError as e:
            raise K2Error(tr("err_io", err=e)) from None
    return packets


# --------------------------------------------------------------------------- CLI

def _pick_language(argv):
    """Le --lang antes de montar o parser, para os textos de ajuda ja sairem no idioma certo."""
    pre = argparse.ArgumentParser(add_help=False)
    pre.add_argument("--lang", choices=sorted(LANGUAGES))
    known, _ = pre.parse_known_args(argv)
    set_language(known.lang)


def main(argv=None):
    _pick_language(argv)
    ap = argparse.ArgumentParser(prog="openk2", description=tr("cli_description"))
    ap.add_argument("--version", action="version", version="%(prog)s " + __version__)
    ap.add_argument("--config", default=CONFIG_PATH, help=tr("help_config"))
    ap.add_argument("--lang", choices=sorted(LANGUAGES), help=tr("help_lang"))
    ap.add_argument("-n", "--dry-run", action="store_true", help=tr("help_dry_run"))
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("info", help=tr("help_info"))
    sub.add_parser("show", help=tr("help_show"))
    sub.add_parser("apply", help=tr("help_apply"))
    sub.add_parser("list-keys", help=tr("help_list_keys"))
    sub.add_parser("reset", help=tr("help_reset"))
    sub.add_parser("install-udev", help=tr("help_install_udev"))

    pk = sub.add_parser("keys", help=tr("help_keys"))
    pk.add_argument("key1")
    pk.add_argument("key2")

    pm = sub.add_parser("macro", help=tr("help_macro"))
    pm.add_argument("key", type=int, choices=[1, 2], help=tr("help_macro_key"))
    pm.add_argument("steps", nargs="+", help=tr("help_macro_steps"))
    pm.add_argument("--repeat", choices=MACRO_REPEAT_MODES, default="count", help=tr("help_macro_repeat"))
    pm.add_argument("--loops", type=int, default=1, help=tr("help_macro_loops"))

    pl = sub.add_parser("light", help=tr("help_light"))
    pl.add_argument("--mode", choices=LIGHT_MODES)
    pl.add_argument("--brightness", type=int, help=tr("help_brightness"))
    pl.add_argument("--speed", type=int, help=tr("help_speed"))
    pl.add_argument("--length", type=int, help=tr("help_length"))
    pl.add_argument("--color", help=tr("help_color"))
    pl.add_argument("--colors", nargs="+", metavar="RRGGBB", help=tr("help_colors"))

    args = ap.parse_args(argv)
    try:
        if args.cmd == "info":
            nodes = find_devices()
            if not nodes:
                print(tr("info_not_found"))
                return 1
            for k, v in nodes.items():
                ok = has_permission({k: v})
                print("%-4s -> %s %s" % (k, v, "" if ok else tr("info_no_perm")))
            return 0
        if args.cmd == "install-udev":
            if IS_WINDOWS:
                print(tr("udev_not_needed"))
                return 0
            print(tr("udev_will_run") + "\n")
            print(udev_install_commands())
            try:
                answer = input(tr("udev_confirm"))
            except EOFError:
                answer = ""
            if answer.strip().lower()[:1] not in ("y", "s"):
                return 1
            ok, err = install_udev_rule()
            if not ok:
                raise K2Error({"cancelled": tr("perm_cancelled"), "no_pkexec": tr("perm_no_pkexec")}.get(err, err))
            print(tr("perm_ok"))
            return 0
        if args.cmd == "list-keys":
            print(tr("list_keys"), " ".join(sorted(k for k in HID_KEYS if k.isalnum() or "_" in k)))
            print(tr("list_actions"), " ".join(sorted(SPECIAL_ACTIONS)))
            print(tr("list_raw"))
            print(tr("list_macro"))
            return 0

        cfg = load_config(args.config)
        if args.cmd == "show":
            print(json.dumps(cfg, indent=2))
            return 0
        if args.cmd == "reset":
            cfg = copy.deepcopy(DEFAULT_CONFIG)
        elif args.cmd == "keys":
            cfg["keys"] = [args.key1, args.key2]
        elif args.cmd == "macro":
            cfg["keys"][args.key - 1] = {"macro": " ".join(args.steps), "repeat": args.repeat,
                                         "loops": args.loops}
        elif args.cmd == "light":
            l = cfg["light"]
            for name in ("mode", "brightness", "speed", "length"):
                v = getattr(args, name)
                if v is not None:
                    l[name] = v
            if args.colors:
                l["colors"] = (list(args.colors) + l["colors"])[:8]
            if args.color:
                l["colors"][0] = args.color

        apply_config(cfg, dry_run=args.dry_run)
        if not args.dry_run:
            save_config(cfg, args.config)
            print(tr("applied_saved", path=args.config))
        return 0
    except K2Error as e:
        print(tr("error_prefix"), e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
