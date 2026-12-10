#!/usr/bin/env python3
"""Interface grafica do openk2 (Tkinter puro, tema escuro, previa animada da iluminacao, multi-idioma)."""

import colorsys
import copy
import json
import math
import os
import random
import sys
import threading
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

import openk2
import openk2_i18n
from openk2_i18n import tr

GUI_PREFS_PATH = os.path.join(os.path.dirname(openk2.CONFIG_PATH), "gui.json")

BG = "#121318"
PANEL = "#1b1d24"
PANEL_2 = "#242731"
BORDER = "#2e323e"
TEXT = "#e8e9ee"
MUTED = "#8b90a0"
ACCENT = "#7c5cff"
ACCENT_HOVER = "#9278ff"
OK = "#3ddc84"
WARN = "#ffb347"
ERR = "#ff5c7a"

# ordem dos botoes na tela (diferente da ordem do firmware em openk2.LIGHT_MODES)
# os 6 que o app oficial mostra; os outros 6 ele esconde (talvez o K2 nao tenha)
MODES = ["off", "static", "breathing", "cycle_breathing", "neon", "wave"]
EXTRA_MODES = list(openk2.EXTRA_LIGHT_MODES)
SINGLE_COLOR_MODES = {"static", "breathing"}
BRIGHTNESS_MODES = set(openk2.FIRMWARE_BRIGHTNESS_MODES)  # brilho e velocidade 1..10 vao no firmware

QUICK_KEYS = ["z", "x", "c", "v", "a", "s", "d", "f", "k", "l", "space", "enter",
              "mouse_left", "mouse_right", "disabled"]


def label_for(action):
    if isinstance(action, dict) and str(action.get("name") or "").strip():
        return str(action["name"]).strip()
    spec = openk2.macro_spec(action)
    if spec is not None:
        return macro_label(spec[0])
    if openk2_i18n.has("act_" + action):
        return tr("act_" + action)
    return action.upper() if len(action) <= 2 else action.replace("_", " ").title()


def macro_label(text, limit=22):
    """'ctrl+shift+esc' -> 'Ctrl+Shift+Esc'; macros longas sao cortadas com reticencias."""
    if not isinstance(text, str):
        text = " ".join(map(str, text))
    words = [w if w[:1] in "+-" and len(w) > 1 else
             "+".join(p.upper() if len(p) <= 2 else p.capitalize() for p in w.split("+"))
             for w in text.split()]
    out = " ".join(words)
    return out if len(out) <= limit else out[:limit - 1] + "…"


ALL_CHOICES = ([k for k in "abcdefghijklmnopqrstuvwxyz1234567890"] +
               sorted(k for k in openk2.HID_KEYS if len(k) > 1 and (k.isalnum() or "_" in k)) +
               sorted(openk2.SPECIAL_ACTIONS))


# Gravacao de macros: tecla fisica -> nome do openk2.
# No X11 o keycode e o codigo evdev + 8, que e a posicao fisica (igual ao que o keypad envia),
# entao funciona em qualquer layout (ABNT2: "ç" e a tecla do ";"). No Windows usa o keysym.
EVDEV_NAMES = {
    1: "esc", 12: "minus", 13: "equal", 14: "backspace", 15: "tab", 26: "leftbrace", 27: "rightbrace",
    28: "enter", 29: "lctrl", 39: "semicolon", 40: "apostrophe", 41: "grave", 42: "lshift",
    43: "backslash", 51: "comma", 52: "dot", 53: "slash", 54: "rshift", 55: "kp_asterisk", 56: "lalt",
    57: "space", 58: "capslock", 69: "numlock", 70: "scrolllock", 71: "kp_7", 72: "kp_8", 73: "kp_9",
    74: "kp_minus", 75: "kp_4", 76: "kp_5", 77: "kp_6", 78: "kp_plus", 79: "kp_1", 80: "kp_2",
    81: "kp_3", 82: "kp_0", 83: "kp_dot", 86: "iso_backslash", 87: "f11", 88: "f12", 89: "intl1",
    96: "kp_enter", 97: "rctrl", 98: "kp_slash", 99: "printscreen", 100: "ralt", 102: "home", 103: "up",
    104: "pageup", 105: "left", 106: "right", 107: "end", 108: "down", 109: "pagedown", 110: "insert",
    111: "delete", 119: "pause", 121: "kp_comma", 125: "lmeta", 126: "rmeta", 127: "menu",
}
for _row, _start in (("1234567890", 2), ("qwertyuiop", 16), ("asdfghjkl", 30), ("zxcvbnm", 44)):
    for _i, _c in enumerate(_row):
        EVDEV_NAMES[_start + _i] = _c
for _i in range(10):
    EVDEV_NAMES[59 + _i] = "f%d" % (_i + 1)

KEYSYM_NAMES = {
    "return": "enter", "escape": "esc", "backspace": "backspace", "tab": "tab", "space": "space",
    "minus": "minus", "equal": "equal", "bracketleft": "leftbrace", "bracketright": "rightbrace",
    "backslash": "backslash", "semicolon": "semicolon", "apostrophe": "apostrophe", "grave": "grave",
    "comma": "comma", "period": "dot", "slash": "slash", "caps_lock": "capslock", "print": "printscreen",
    "scroll_lock": "scrolllock", "pause": "pause", "insert": "insert", "home": "home", "prior": "pageup",
    "delete": "delete", "end": "end", "next": "pagedown", "right": "right", "left": "left", "down": "down",
    "up": "up", "num_lock": "numlock", "kp_divide": "kp_slash", "kp_multiply": "kp_asterisk",
    "kp_subtract": "kp_minus", "kp_add": "kp_plus", "kp_enter": "kp_enter", "kp_decimal": "kp_dot",
    "kp_end": "kp_1", "kp_down": "kp_2", "kp_next": "kp_3", "kp_left": "kp_4", "kp_begin": "kp_5",
    "kp_right": "kp_6", "kp_home": "kp_7", "kp_up": "kp_8", "kp_prior": "kp_9", "kp_insert": "kp_0",
    "kp_delete": "kp_dot", "control_l": "lctrl", "control_r": "rctrl", "shift_l": "lshift",
    "shift_r": "rshift", "alt_l": "lalt", "alt_r": "ralt", "iso_level3_shift": "ralt", "super_l": "lmeta",
    "super_r": "rmeta", "win_l": "lmeta", "win_r": "rmeta", "app": "menu", "menu": "menu",
    "ccedilla": "semicolon", "exclam": "1", "at": "2", "numbersign": "3", "dollar": "4", "percent": "5",
    "asciicircum": "6", "ampersand": "7", "asterisk": "8", "parenleft": "9", "parenright": "0",
    "underscore": "minus", "plus": "equal", "braceleft": "leftbrace", "braceright": "rightbrace",
    "bar": "backslash", "colon": "semicolon", "quotedbl": "apostrophe", "asciitilde": "grave",
    "less": "comma", "greater": "dot", "question": "slash",
}


def event_key_name(widget, e):
    """Nome openk2 da tecla de um evento Tk, ou None se nao der para mapear."""
    if widget.tk.call("tk", "windowingsystem") == "x11" and (e.keycode - 8) in EVDEV_NAMES:
        return EVDEV_NAMES[e.keycode - 8]
    sym = (e.keysym or "").lower()
    if len(sym) == 1 and sym in openk2.HID_KEYS:
        return sym
    if sym in KEYSYM_NAMES:
        return KEYSYM_NAMES[sym]
    if sym in openk2.HID_KEYS:  # f1..f12, kp_0..kp_9
        return sym
    return None


MACRO_KEY_CHOICES = ([k for k in "abcdefghijklmnopqrstuvwxyz1234567890"] +
                     sorted(k for k in openk2.HID_KEYS if len(k) > 1 and (k.isalnum() or "_" in k)) +
                     list(openk2.MACRO_MOUSE))


def dark_spinbox(parent, var, lo, hi, width=6):
    return tk.Spinbox(parent, from_=lo, to=hi, textvariable=var, width=width, bg=PANEL_2, fg=TEXT,
                      buttonbackground=PANEL_2, relief="flat", insertbackground=TEXT,
                      disabledbackground=PANEL, highlightthickness=1, highlightbackground=BORDER)


def load_gui_prefs():
    try:
        with open(GUI_PREFS_PATH, encoding="utf-8") as f:
            prefs = json.load(f)
        return prefs if isinstance(prefs, dict) else {}
    except (OSError, ValueError):
        return {}


def save_gui_prefs(prefs):
    try:
        os.makedirs(os.path.dirname(GUI_PREFS_PATH), exist_ok=True)
        with open(GUI_PREFS_PATH, "w", encoding="utf-8") as f:
            json.dump(prefs, f, indent=2)
    except OSError:
        pass  # preferencia de idioma nao e critica


def hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def rgb_to_hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(v))) for v in rgb)


def scale(rgb, f):
    return tuple(v * f for v in rgb)


def mix(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def rounded_rect(cv, x1, y1, x2, y2, r, **kw):
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
           x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return cv.create_polygon(pts, smooth=True, **kw)


class FlatButton(tk.Label):
    """Botao plano com hover; `selected` deixa com a cor de destaque."""

    def __init__(self, master, text, command=None, accent=False, width=None, **kw):
        self.accent = accent
        self.selected = False
        self.command = command
        super().__init__(master, text=text, cursor="hand2", padx=14, pady=8,
                         font=kw.pop("font", None), width=width or 0)
        self._paint(False)
        self.bind("<Enter>", lambda e: self._paint(True))
        self.bind("<Leave>", lambda e: self._paint(False))
        self.bind("<Button-1>", lambda e: self.command and self.command())

    def set_selected(self, v):
        self.selected = v
        self._paint(False)

    def _paint(self, hover):
        if self.accent or self.selected:
            bg = ACCENT_HOVER if hover else ACCENT
            fg = "#ffffff"
        else:
            bg = BORDER if hover else PANEL_2
            fg = TEXT
        self.configure(bg=bg, fg=fg)


class PermissionDialog(tk.Toplevel):
    """Explica por que precisa de root, mostra os comandos exatos e instala a regra udev via pkexec."""

    def __init__(self, app):
        super().__init__(app, bg=PANEL)
        self.app = app
        self.title(tr("perm_title"))
        self.resizable(False, False)
        self.transient(app)

        tk.Label(self, text=tr("perm_title"), bg=PANEL, fg=TEXT, font=app.f_h).pack(anchor="w", padx=20, pady=(18, 6))
        tk.Label(self, text=tr("perm_body"), bg=PANEL, fg=MUTED, wraplength=860, justify="left").pack(
            anchor="w", padx=20)
        self.commands = openk2.udev_install_commands()
        txt = tk.Text(self, height=self.commands.count("\n"), width=120, bg=BG, fg=TEXT, relief="flat",
                      font=("DejaVu Sans Mono", 9), padx=10, pady=8, highlightthickness=1,
                      highlightbackground=BORDER, wrap="none")
        txt.insert("1.0", self.commands)
        txt.configure(state="disabled")
        txt.pack(fill="x", padx=20, pady=12)

        self.status = tk.Label(self, text="", bg=PANEL, fg=MUTED, wraplength=860, justify="left")
        self.status.pack(anchor="w", padx=20)
        btns = tk.Frame(self, bg=PANEL)
        btns.pack(fill="x", padx=20, pady=(8, 18))
        self.install_btn = FlatButton(btns, tr("perm_install"), command=self.install, accent=True, font=app.f_h)
        self.install_btn.pack(side="right")
        FlatButton(btns, tr("perm_copy"), command=self.copy).pack(side="right", padx=8)
        FlatButton(btns, tr("perm_later"), command=self.destroy).pack(side="left")

        self.result = None
        self.busy = False
        self.update_idletasks()
        self.geometry("+%d+%d" % (app.winfo_rootx() + (app.winfo_width() - self.winfo_width()) // 2,
                                  app.winfo_rooty() + 60))
        self.grab_set()

    def copy(self):
        self.clipboard_clear()
        self.clipboard_append(self.commands)
        self.status.configure(text=tr("perm_copied"), fg=MUTED)

    def install(self):
        if self.busy:
            return
        self.busy = True
        self.status.configure(text=tr("perm_waiting"), fg=MUTED)
        # pkexec bloqueia enquanto a janela de senha esta aberta; roda fora da thread do Tk
        threading.Thread(target=lambda: setattr(self, "result", openk2.install_udev_rule()), daemon=True).start()
        self.after(150, self._poll)

    def _poll(self):
        if self.result is None:
            self.after(150, self._poll)
            return
        ok, err = self.result
        self.result, self.busy = None, False
        if ok:
            self.status.configure(text=tr("perm_ok"), fg=OK)
            self.app.refresh_status(reschedule=False)
            self.after(2500, self.destroy)
        elif err == "cancelled":
            self.status.configure(text=tr("perm_cancelled"), fg=WARN)
        elif err == "no_pkexec":
            self.status.configure(text=tr("perm_no_pkexec"), fg=WARN)
        else:
            self.status.configure(text=tr("perm_failed", err=err), fg=ERR)


class MacroEditor(tk.Toplevel):
    """Editor de macro no estilo do app oficial: grava teclas, lista de eventos, esperas e repeticao."""

    def __init__(self, app, key_index):
        super().__init__(app, bg=BG)
        self.app, self.k = app, key_index
        self.title(tr("me_title", n=key_index + 1))
        self.transient(app)
        self.minsize(860, 580)

        entry = app.cfg["keys"][key_index]
        spec = openk2.macro_spec(entry)
        self.events, repeat, loops, name = [], "count", 1, ""
        if spec:
            try:
                self.events = openk2.parse_macro(spec[0])
            except openk2.K2Error:
                self.events = []
            repeat = spec[1] if spec[1] in openk2.MACRO_REPEAT_MODES else "count"
            loops = spec[2] if isinstance(spec[2], int) and 1 <= spec[2] <= 255 else 1
            if isinstance(entry, dict):
                name = str(entry.get("name") or "")

        self.recording = False
        self.held = []           # teclas apertadas durante a gravacao, em ordem
        self.pending = None      # (codigo, tempo, job) de um "soltar" ainda nao confirmado (autorepeat do X11)
        self.last_time = None
        self.choice_by_label = {label_for(c): c for c in MACRO_KEY_CHOICES}

        self._build(name, repeat, loops)
        self.bind("<KeyPress>", self.on_press)
        self.bind("<KeyRelease>", self.on_release)
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.refresh()
        self.update_idletasks()
        self.geometry("+%d+%d" % (app.winfo_rootx() + max(0, (app.winfo_width() - self.winfo_width()) // 2),
                                  app.winfo_rooty() + 30))
        self.grab_set()

    # ------------------------------------------------------------------ layout
    def _section(self, parent, title):
        f = tk.Frame(parent, bg=PANEL, highlightthickness=1, highlightbackground=BORDER)
        f.pack(fill="x", pady=(0, 10))
        tk.Label(f, text=title, bg=PANEL, fg=TEXT, font=self.app.f_h).pack(anchor="w", padx=12, pady=(10, 4))
        return f

    def _radio(self, parent, text, value):
        return tk.Radiobutton(parent, text=text, variable=self.delay_mode, value=value, bg=PANEL, fg=TEXT,
                              selectcolor=PANEL_2, activebackground=PANEL, activeforeground=TEXT,
                              highlightthickness=0, anchor="w")

    def _build(self, name, repeat, loops):
        f = self.app
        top = tk.Frame(self, bg=BG)
        top.pack(fill="x", padx=18, pady=(16, 4))
        tk.Label(top, text=tr("me_name"), bg=BG, fg=MUTED).pack(side="left")
        self.name_var = tk.StringVar(value=name)
        tk.Entry(top, textvariable=self.name_var, width=24, bg=PANEL_2, fg=TEXT, insertbackground=TEXT,
                 relief="flat", highlightthickness=1, highlightbackground=BORDER,
                 highlightcolor=ACCENT).pack(side="left", padx=(8, 0), ipady=4)
        self.rec_btn = FlatButton(top, tr("me_record"), command=self.toggle_record, accent=True, font=f.f_h)
        self.rec_btn.pack(side="right")
        self.status = tk.Label(self, text="", bg=BG, fg=MUTED, anchor="w", justify="left", wraplength=820)
        self.status.pack(fill="x", padx=18, pady=(4, 6))

        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=18)

        # ---- lista de eventos
        left = tk.Frame(body, bg=PANEL, highlightthickness=1, highlightbackground=BORDER)
        left.pack(side="left", fill="both", expand=True)
        tf = tk.Frame(left, bg=PANEL)
        tf.pack(fill="both", expand=True, padx=8, pady=8)
        cols = ("n", "key", "action", "delay")
        self.tree = ttk.Treeview(tf, columns=cols, show="headings", style="K2.Treeview", selectmode="extended")
        for c, text, w, anchor in (("n", "#", 40, "center"), ("key", tr("me_col_key"), 170, "w"),
                                   ("action", tr("me_col_action"), 120, "w"),
                                   ("delay", tr("me_col_delay"), 90, "e")):
            self.tree.heading(c, text=text)
            self.tree.column(c, width=w, anchor=anchor, stretch=c == "key")
        sb = ttk.Scrollbar(tf, orient="vertical", command=self.tree.yview, style="K2.Vertical.TScrollbar")
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.on_select())
        self.tree.bind("<Delete>", lambda e: self.delete())
        btns = tk.Frame(left, bg=PANEL)
        btns.pack(fill="x", padx=8, pady=(0, 8))
        FlatButton(btns, "▲", command=lambda: self.move(-1)).pack(side="left")
        FlatButton(btns, "▼", command=lambda: self.move(1)).pack(side="left", padx=6)
        FlatButton(btns, tr("me_delete"), command=self.delete).pack(side="left")
        FlatButton(btns, tr("me_clear"), command=self.clear).pack(side="left", padx=6)
        self.size_label = tk.Label(btns, text="", bg=PANEL, fg=MUTED, font=f.f_small)
        self.size_label.pack(side="right")

        # ---- coluna da direita
        right = tk.Frame(body, bg=BG, width=300)
        right.pack(side="right", fill="y", padx=(14, 0))
        right.pack_propagate(False)

        sec = self._section(right, tr("me_delay_mode"))
        self.delay_mode = tk.StringVar(value="record")
        self._radio(sec, tr("me_delay_record"), "record").pack(fill="x", padx=12)
        row = tk.Frame(sec, bg=PANEL)
        row.pack(fill="x", padx=12)
        self._radio(row, tr("me_delay_fixed"), "fixed").pack(side="left")
        self.fixed_var = tk.StringVar(value=str(openk2.MACRO_DEFAULT_DELAY))
        dark_spinbox(row, self.fixed_var, 0, openk2.MACRO_MAX_DELAY).pack(side="left", padx=6)
        self._radio(sec, tr("me_delay_min"), "min").pack(fill="x", padx=12, pady=(0, 10))

        sec = self._section(right, tr("me_selected_delay"))
        row = tk.Frame(sec, bg=PANEL)
        row.pack(fill="x", padx=12, pady=(0, 10))
        self.delay_var = tk.StringVar(value="")
        sp = dark_spinbox(row, self.delay_var, 0, openk2.MACRO_MAX_DELAY, width=8)
        sp.pack(side="left")
        sp.bind("<Return>", lambda e: self.apply_delay())
        FlatButton(row, tr("me_apply"), command=self.apply_delay, font=f.f_small).pack(side="right")

        sec = self._section(right, tr("me_add"))
        self.add_key = tk.StringVar(value=label_for("a"))
        ttk.Combobox(sec, textvariable=self.add_key, values=list(self.choice_by_label), state="readonly",
                     style="K2.TCombobox", height=16).pack(fill="x", padx=12)
        self.actions = {tr("me_tap"): "tap", tr("me_press"): "press", tr("me_release"): "release"}
        row = tk.Frame(sec, bg=PANEL)
        row.pack(fill="x", padx=12, pady=(6, 10))
        self.add_action = tk.StringVar(value=tr("me_tap"))
        ttk.Combobox(row, textvariable=self.add_action, values=list(self.actions), state="readonly",
                     style="K2.TCombobox", width=20).pack(side="left")
        FlatButton(row, tr("me_insert"), command=self.insert, font=f.f_small).pack(side="right")

        sec = self._section(right, tr("me_repeat"))
        self.repeat_by_label = {tr("repeat_" + m): m for m in openk2.MACRO_REPEAT_MODES}
        self.repeat_var = tk.StringVar(value=tr("repeat_" + repeat))
        rc = ttk.Combobox(sec, textvariable=self.repeat_var, values=list(self.repeat_by_label),
                          state="readonly", style="K2.TCombobox")
        rc.pack(fill="x", padx=12)
        rc.bind("<<ComboboxSelected>>", lambda e: self._loops_state())
        row = tk.Frame(sec, bg=PANEL)
        row.pack(fill="x", padx=12, pady=(6, 10))
        self.loops_label = tk.Label(row, text=tr("loops"), bg=PANEL, fg=TEXT)
        self.loops_label.pack(side="left")
        self.loops_var = tk.StringVar(value=str(loops))
        self.loops_box = dark_spinbox(row, self.loops_var, 1, 255)
        self.loops_box.pack(side="left", padx=8)
        self._loops_state()

        foot = tk.Frame(self, bg=BG)
        foot.pack(fill="x", padx=18, pady=14)
        FlatButton(foot, tr("me_save", n=self.k + 1), command=self.save, accent=True, font=f.f_h).pack(side="right")
        FlatButton(foot, tr("me_cancel"), command=self.destroy).pack(side="right", padx=8)

    def _loops_state(self):
        count = self.repeat_by_label.get(self.repeat_var.get()) == "count"
        self.loops_box.configure(state="normal" if count else "disabled")
        self.loops_label.configure(fg=TEXT if count else BORDER)

    def say(self, text, color=MUTED):
        self.status.configure(text=text, fg=color)

    # ------------------------------------------------------------------ lista
    def refresh(self, select=()):
        self.tree.delete(*self.tree.get_children())
        for i, (kind, code, delay) in enumerate(self.events):
            name = openk2.MACRO_CODE_NAMES.get(code)
            self.tree.insert("", "end", iid=str(i), values=(
                i + 1, label_for(name) if name else "0x%02X" % code,
                tr("me_press") if kind == openk2.MACRO_PRESS else tr("me_release"), delay))
        sel = [str(i) for i in select if 0 <= i < len(self.events)]
        if sel:
            self.tree.selection_set(sel)
            self.tree.see(sel[-1])
        used = 2 + sum(openk2.macro_event_size(e) for e in self.events)
        self.size_label.configure(text=tr("me_size", used=used, max=openk2.MACRO_MAX_BYTES),
                                  fg=ERR if used > openk2.MACRO_MAX_BYTES else MUTED)
        if not self.recording:
            self.say(tr("me_idle"))

    def selected(self):
        return sorted(int(i) for i in self.tree.selection())

    def on_select(self):
        sel = self.selected()
        if sel:
            self.delay_var.set(str(self.events[sel[0]][2]))

    def move(self, d):
        sel = self.selected()
        if not sel or (d < 0 and sel[0] == 0) or (d > 0 and sel[-1] == len(self.events) - 1):
            return
        for i in (sel if d < 0 else reversed(sel)):
            self.events[i], self.events[i + d] = self.events[i + d], self.events[i]
        self.refresh([i + d for i in sel])

    def delete(self):
        sel = self.selected()
        for i in reversed(sel):
            del self.events[i]
        self.refresh([min(sel[0], len(self.events) - 1)] if sel and self.events else ())

    def clear(self):
        self.events = []
        self.refresh()

    def _int(self, var, lo, hi):
        try:
            v = int(str(var.get()).strip())
        except ValueError:
            return None
        return v if lo <= v <= hi else None

    def apply_delay(self):
        v = self._int(self.delay_var, 0, openk2.MACRO_MAX_DELAY)
        if v is None:
            self.say(tr("me_bad_delay", max=openk2.MACRO_MAX_DELAY), ERR)
            return
        sel = self.selected()
        for i in sel:
            self.events[i][2] = v
        self.refresh(sel)

    def fixed_delay(self):
        v = self._int(self.fixed_var, 0, openk2.MACRO_MAX_DELAY)
        return openk2.MACRO_DEFAULT_DELAY if v is None else v

    def insert(self):
        name = self.choice_by_label.get(self.add_key.get())
        if not name:
            return
        code = openk2.macro_key_code(name)
        action = self.actions.get(self.add_action.get(), "tap")
        d = self.fixed_delay()
        new = {"tap": [[openk2.MACRO_PRESS, code, d], [openk2.MACRO_RELEASE, code, d]],
               "press": [[openk2.MACRO_PRESS, code, d]], "release": [[openk2.MACRO_RELEASE, code, d]]}[action]
        sel = self.selected()
        at = sel[-1] + 1 if sel else len(self.events)
        self.events[at:at] = new
        self.refresh(range(at, at + len(new)))

    # ------------------------------------------------------------------ gravacao
    def toggle_record(self):
        if self.recording:
            self.stop_record()
            return
        self.recording = True
        self.held, self.pending, self.last_time = [], None, None
        self.rec_btn.configure(text=tr("me_stop"))
        self.say(tr("me_recording"), WARN)
        self.focus_force()

    def stop_record(self):
        self._flush_pending()
        for code in reversed(self.held):  # nada fica preso
            self._record(openk2.MACRO_RELEASE, code, None)
        self.held = []
        self.recording = False
        self.rec_btn.configure(text=tr("me_record"))
        self.refresh([len(self.events) - 1])

    def _delay_until(self, t):
        mode = self.delay_mode.get()
        if mode == "min":
            return 2
        if mode == "fixed" or t is None or self.last_time is None:
            return self.fixed_delay()
        return max(0, min(openk2.MACRO_MAX_DELAY, t - self.last_time))

    def _record(self, kind, code, t):
        if self.events and self.last_time is not None:
            self.events[-1][2] = self._delay_until(t)
        last = 2 if self.delay_mode.get() == "min" else self.fixed_delay()
        self.events.append([kind, code, last])
        if t is not None:
            self.last_time = t
        self.refresh([len(self.events) - 1])
        self.say(tr("me_recording"), WARN)

    def _flush_pending(self):
        if self.pending:
            code, t, job = self.pending
            self.pending = None
            self.after_cancel(job)
            if code in self.held:
                self.held.remove(code)
                self._record(openk2.MACRO_RELEASE, code, t)

    def _code(self, e):
        name = event_key_name(self, e)
        if name is None:
            self.say(tr("me_unknown_key", key=e.keysym), WARN)
            return None
        return openk2.macro_key_code(name)

    def on_press(self, e):
        if not self.recording:
            return None
        code = self._code(e)
        if code is None:
            return "break"
        if self.pending and self.pending[0] == code and self.pending[1] == e.time:
            self.after_cancel(self.pending[2])  # autorepeat do X11: solta+aperta no mesmo instante
            self.pending = None
            return "break"
        self._flush_pending()
        if code not in self.held:  # ignora repeticao de tecla segurada
            self.held.append(code)
            self._record(openk2.MACRO_PRESS, code, e.time)
        return "break"

    def on_release(self, e):
        if not self.recording:
            return None
        code = self._code(e)
        if code is None:
            return "break"
        self._flush_pending()
        if code in self.held:
            self.pending = (code, e.time, self.after(30, self._flush_pending))
        return "break"

    # ------------------------------------------------------------------ salvar
    def save(self):
        if self.recording:
            self.stop_record()
        if not self.events:
            self.say(tr("me_empty"), ERR)
            return
        repeat = self.repeat_by_label.get(self.repeat_var.get(), "count")
        loops = self._int(self.loops_var, 1, 255) if repeat == "count" else 1
        entry = {"macro": openk2.format_macro(self.events), "repeat": repeat, "loops": loops or 0}
        name = self.name_var.get().strip()
        if name:
            entry["name"] = name
        try:
            openk2.key_macro(entry)
        except openk2.K2Error as e:
            self.say("✗ %s" % e, ERR)
            return
        self.app.cfg["keys"][self.k] = entry
        self.app.select_key(self.k)
        self.app.notify(tr("me_saved", n=self.k + 1), OK)
        self.destroy()


class App(tk.Tk):
    W, H = 980, 720

    def __init__(self):
        super().__init__()
        self.title("OpenK2")
        self.configure(bg=BG)
        self.geometry("%dx%d" % (self.W, self.H))
        self.minsize(self.W, self.H)

        fam = next((f for f in ("Inter", "Segoe UI", "Ubuntu", "Noto Sans", "Cantarell", "DejaVu Sans")
                    if f in tkfont.families()), "TkDefaultFont")
        self.f_title = (fam, 18, "bold")
        self.f_h = (fam, 11, "bold")
        self.f = (fam, 10)
        self.f_small = (fam, 9)
        self.f_key = (fam, 20, "bold")
        self.option_add("*Font", self.f)
        self._style()

        self.prefs = load_gui_prefs()
        openk2_i18n.set_language(self.prefs.get("language"))
        self.selected_key = 0
        self.current_tab = "light"
        self.t = 0.0
        self.stars = []
        self.leds = []
        self.status = "missing"  # "ok", "noperm" ou "missing"
        self.perm_asked = False  # abre o dialogo de permissao sozinho so uma vez por sessao
        try:
            self.cfg = openk2.load_config()
            startup_error = None
        except openk2.K2Error as e:
            self.cfg = copy.deepcopy(openk2.DEFAULT_CONFIG)
            startup_error = str(e)

        self.build_ui()
        if startup_error:
            self.notify("✗ %s" % startup_error, ERR)
        self.refresh_status()
        self.animate()

    def build_ui(self):
        """(Re)constroi todos os widgets no idioma atual, mantendo a configuracao em edicao."""
        for w in self.winfo_children():
            w.destroy()
        self.leds = []
        self.choice_by_label = {label_for(c): c for c in ALL_CHOICES}

        self._build_header()
        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=20, pady=(0, 10))
        self._build_preview(body)
        self._build_panel(body)
        self._build_footer()

        self.load_into_widgets(self.cfg)
        self.draw_pill()

    def set_language(self, code):
        if code == openk2_i18n.get_language():
            return
        openk2_i18n.set_language(code)
        self.prefs["language"] = code
        save_gui_prefs(self.prefs)
        self.build_ui()

    # ------------------------------------------------------------------ estilo
    def _style(self):
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure("K2.Horizontal.TScale", background=PANEL, troughcolor=PANEL_2,
                    bordercolor=PANEL, lightcolor=ACCENT, darkcolor=ACCENT, sliderthickness=16)
        s.map("K2.Horizontal.TScale", background=[("disabled", PANEL)])
        s.configure("K2.TCombobox", fieldbackground=PANEL_2, background=PANEL_2, foreground=TEXT,
                    arrowcolor=TEXT, bordercolor=BORDER, lightcolor=PANEL_2, darkcolor=PANEL_2,
                    selectbackground=PANEL_2, selectforeground=TEXT)
        s.map("K2.TCombobox", fieldbackground=[("readonly", PANEL_2)], foreground=[("readonly", TEXT)])
        s.configure("K2.Treeview", background=PANEL_2, fieldbackground=PANEL_2, foreground=TEXT,
                    bordercolor=BORDER, lightcolor=PANEL_2, darkcolor=PANEL_2, rowheight=26)
        s.map("K2.Treeview", background=[("selected", ACCENT)], foreground=[("selected", "#ffffff")])
        s.configure("K2.Treeview.Heading", background=PANEL, foreground=MUTED, bordercolor=BORDER,
                    lightcolor=PANEL, darkcolor=PANEL, relief="flat")
        s.map("K2.Treeview.Heading", background=[("active", PANEL_2)])
        s.configure("K2.Vertical.TScrollbar", background=BORDER, troughcolor=PANEL_2, bordercolor=PANEL_2,
                    arrowcolor=MUTED, lightcolor=BORDER, darkcolor=BORDER, gripcount=0)
        s.map("K2.Vertical.TScrollbar", background=[("active", ACCENT), ("disabled", PANEL_2)],
              arrowcolor=[("disabled", BORDER)])
        self.option_add("*TCombobox*Listbox.background", PANEL_2)
        self.option_add("*TCombobox*Listbox.foreground", TEXT)
        self.option_add("*TCombobox*Listbox.selectBackground", ACCENT)

    def card(self, parent, title=None):
        f = tk.Frame(parent, bg=PANEL, highlightthickness=1, highlightbackground=BORDER)
        if title:
            tk.Label(f, text=title, bg=PANEL, fg=TEXT, font=self.f_h).pack(anchor="w", padx=16, pady=(14, 6))
        return f

    # ------------------------------------------------------------------ cabecalho
    def _build_header(self):
        h = tk.Frame(self, bg=BG)
        h.pack(fill="x", padx=20, pady=(16, 12))
        tk.Label(h, text="OpenK2", bg=BG, fg=TEXT, font=self.f_title).pack(side="left")
        tk.Label(h, text="  " + tr("app_subtitle"), bg=BG, fg=MUTED, font=self.f).pack(side="left", pady=(6, 0))
        self.pill = tk.Canvas(h, width=190, height=30, bg=BG, highlightthickness=0)
        self.pill.pack(side="right")
        self.pill.bind("<Button-1>", lambda e: self.status == "noperm" and self.ask_permission())

        names = list(openk2_i18n.LANGUAGES.values())
        self.lang_var = tk.StringVar(value=openk2_i18n.LANGUAGES[openk2_i18n.get_language()])
        lang = ttk.Combobox(h, textvariable=self.lang_var, values=names, state="readonly",
                            style="K2.TCombobox", width=10)
        lang.pack(side="right", padx=(0, 12))
        by_name = {v: k for k, v in openk2_i18n.LANGUAGES.items()}
        lang.bind("<<ComboboxSelected>>", lambda e: self.set_language(by_name[self.lang_var.get()]))
        tk.Label(h, text="🌐", bg=BG, fg=MUTED, font=self.f).pack(side="right", padx=(0, 4))

    def draw_pill(self):
        color, key = {"ok": (OK, "connected"), "noperm": (WARN, "no_permission"),
                      "missing": (ERR, "not_connected")}[self.status]
        c = self.pill
        c.delete("all")
        rounded_rect(c, 2, 2, 188, 28, 13, fill=PANEL, outline=WARN if self.status == "noperm" else BORDER)
        c.create_oval(14, 10, 24, 20, fill=color, outline="")
        c.create_text(34, 15, anchor="w", fill=TEXT, font=self.f_small, text=tr(key))
        c.configure(cursor="hand2" if self.status == "noperm" else "")

    # ------------------------------------------------------------------ previa
    def _build_preview(self, parent):
        card = self.card(parent)
        card.pack(side="left", fill="both", expand=True, padx=(0, 14))
        self.cv = tk.Canvas(card, bg=PANEL, highlightthickness=0, width=420, height=440)
        self.cv.pack(fill="both", expand=True, padx=10, pady=10)
        self.cv.bind("<Configure>", lambda e: self.draw_static())
        self.cv.tag_bind("key0", "<Button-1>", lambda e: self.click_key(0))
        self.cv.tag_bind("key1", "<Button-1>", lambda e: self.click_key(1))
        self.cv.tag_bind("key0", "<Enter>", lambda e: self.cv.configure(cursor="hand2"))
        self.cv.tag_bind("key1", "<Enter>", lambda e: self.cv.configure(cursor="hand2"))
        self.cv.tag_bind("key0", "<Leave>", lambda e: self.cv.configure(cursor=""))
        self.cv.tag_bind("key1", "<Leave>", lambda e: self.cv.configure(cursor=""))

    def draw_static(self):
        """Desenha o keypad: corpo com chanfro, teclas com relevo, RGB sob as teclas e barra de luz."""
        cv = self.cv
        cv.delete("all")
        w, h = max(cv.winfo_width(), 320), max(cv.winfo_height(), 320)
        cx, cy = w / 2, h / 2 + 16
        bw, bh = min(340, w - 60), 236
        x1, y1, x2, y2 = cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2
        panel = hex_to_rgb(PANEL)
        well = hex_to_rgb("#0b0c10")
        self.leds, self.glows = [], []  # glows: (item, base, intensidade, grupo: "all" | 0 | 1)

        def glow(item, base, strength, group="all"):
            self.glows.append((item, base, strength, group))

        # luz refletida na mesa
        for i in range(7):
            glow(cv.create_oval(x1 - 70 + i * 13, y2 - 34 + i * 3, x2 + 70 - i * 13, y2 + 56 - i * 6,
                                fill=PANEL, outline=""), panel, 0.035 + 0.035 * i)
        # cabo
        cv.create_line(cx, y1 + 8, cx, y1 - 34, cx + 26, y1 - 62, cx + 26, -20, smooth=True, width=11,
                       fill="#0c0d11", capstyle="round")
        cv.create_line(cx, y1 + 8, cx, y1 - 34, cx + 26, y1 - 62, cx + 26, -20, smooth=True, width=6,
                       fill="#2a2d36", capstyle="round")
        rounded_rect(cv, cx - 16, y1 - 12, cx + 16, y1 + 6, 5, fill="#15171c", outline="#2c2f39")
        # sombra, lateral e tampa do corpo
        rounded_rect(cv, x1 + 8, y1 + 18, x2 + 8, y2 + 20, 34, fill="#0f1014", outline="")
        rounded_rect(cv, x1, y1 + 12, x2, y2 + 12, 32, fill="#08090c", outline="#121318")
        rounded_rect(cv, x1, y1, x2, y2, 32, fill="#1c1e25", outline="#343845")
        rounded_rect(cv, x1 + 4, y1 + 4, x2 - 4, y2 - 4, 28, fill="#191b21", outline="#24272f")
        cv.create_line(x1 + 34, y1 + 2, x2 - 34, y1 + 2, fill="#3d414e")  # brilho na quina de cima

        # baia das teclas com o RGB por baixo
        wx1, wy1, wx2, wy2 = x1 + 20, y1 + 20, x2 - 20, y2 - 60
        rounded_rect(cv, wx1, wy1, wx2, wy2, 22, fill="#0b0c10", outline="#050608")
        glow(rounded_rect(cv, wx1 + 3, wy1 + 3, wx2 - 3, wy2 - 3, 20, fill="#0b0c10", outline=""), well, 0.12)
        ky = (wy1 + wy2) / 2
        ks = min(124, (wx2 - wx1 - 44) / 2)
        self.key_items = []
        for k in range(2):
            kx = cx + (k - 0.5) * (ks + 20)
            tag = "key%d" % k
            sel = k == self.selected_key
            hs = ks / 2
            # keycap: saia escura e face concava (degrade vertical feito com camadas)
            rounded_rect(cv, kx - hs, ky - hs, kx + hs, ky + hs, 16, fill="#1f2229", outline="#121318", tags=tag)
            fx1, fy1, fx2, fy2 = kx - hs + 9, ky - hs + 5, kx + hs - 9, ky + hs - 15
            dark, light = hex_to_rgb("#2b2e37"), hex_to_rgb("#40444f")
            steps = 9
            for i in range(steps):
                rounded_rect(cv, fx1, fy1, fx2, fy2 - i * (fy2 - fy1) / (steps + 2), 12,
                             fill=rgb_to_hex(mix(dark, light, i / (steps - 1))), outline="", tags=tag)
            cv.create_line(fx1 + 12, fy1 + 1, fx2 - 12, fy1 + 1, fill="#565b68", tags=tag)  # reflexo
            if sel:
                rounded_rect(cv, kx - hs - 5, ky - hs - 5, kx + hs + 5, ky + hs + 5, 20, fill="", outline=ACCENT,
                             width=2, tags=tag)
            entry = self.cfg["keys"][k]
            is_macro = openk2.macro_spec(entry) is not None
            txt = cv.create_text(kx, (fy1 + fy2) / 2, text=label_for(entry), fill=TEXT,
                                 font=self.f_h if is_macro else self.f_key, tags=tag, width=ks - 22,
                                 justify="center")
            cv.create_text(kx, y1 - 22, text=tr("key_n", n=k + 1), fill=ACCENT if sel else MUTED,
                           font=self.f_small, tags=tag)
            self.key_items.append(txt)

        # barra de luz frontal (difusor)
        lx1, lx2, ly = x1 + 46, x2 - 46, y2 - 30
        for pad, strength in ((20, 0.07), (14, 0.15), (9, 0.28)):  # halo da barra
            glow(rounded_rect(cv, lx1 - pad, ly - pad, lx2 + pad, ly + pad, pad, fill="#191b21", outline=""),
                 hex_to_rgb("#191b21"), strength)
        rounded_rect(cv, lx1 - 6, ly - 9, lx2 + 6, ly + 9, 9, fill="#060709", outline="#2b2e38")
        n = 28
        seg = (lx2 - lx1) / n
        for i in range(n):
            self.leds.append(cv.create_rectangle(lx1 + i * seg, ly - 4, lx1 + (i + 1) * seg + 0.5, ly + 4,
                                                 fill="#000", outline=""))
        cv.create_line(lx1, ly - 4, lx2, ly - 4, fill="#ffffff", stipple="gray25")  # reflexo do difusor
        cv.create_text(x1 + 26, y1 + 11, text="K2", fill="#3c404c", font=self.f_small, anchor="w")
        cv.create_text(cx, h - 18, text=tr("preview_hint"), fill=MUTED, font=self.f_small)

    def led_colors(self, n):
        """Cores da previa; fora de neon/wave o brilho escurece as cores, como no pacote enviado."""
        l = self.cfg["light"]
        cols = self._led_colors(n)
        if l["mode"] not in BRIGHTNESS_MODES:
            cols = [scale(c, l["brightness"] / 255) for c in cols]
        return cols

    def _led_colors(self, n):
        l = self.cfg["light"]
        mode, t = l["mode"], self.t
        colors = [hex_to_rgb(c) for c in l["colors"]]
        speed = 0.4 + 0.35 * l["speed"]
        fw_speed = 0.3 + 0.17 * l["length"]  # neon/wave: 1..10
        bri = l["brightness"] / 255
        black = (0, 0, 0)
        if mode == "off":
            return [black] * n
        if mode == "static":
            return [colors[0]] * n
        if mode == "breathing":
            return [scale(colors[0], 0.5 - 0.5 * math.cos(t * speed * 2))] * n
        if mode == "cycle_breathing":
            phase = t * speed * 2
            c = colors[int(phase / (2 * math.pi)) % 8]
            return [scale(c, 0.5 - 0.5 * math.cos(phase))] * n
        if mode == "neon":
            r, g, b = colorsys.hsv_to_rgb((t * 0.08 * fw_speed) % 1, 1, 1)
            return [scale((r * 255, g * 255, b * 255), bri)] * n
        if mode == "wave":
            out = []
            for i in range(n):
                r, g, b = colorsys.hsv_to_rgb((i / n - t * 0.12 * fw_speed) % 1, 1, 1)
                out.append(scale((r * 255, g * 255, b * 255), bri))
            return out
        if mode in ("trail", "trail_bounce", "pinball"):
            p = (t * speed * 6) % (2 * n if mode != "trail" else n)
            if mode != "trail" and p >= n:
                p = 2 * n - p - 1
            c = colors[int(t * speed / 2) % 8]
            tail = 1.5 if mode == "pinball" else 7
            return [scale(c, max(0, 1 - abs(i - p) / tail)) for i in range(n)]
        if mode in ("slide", "yoyo"):
            p = (t * speed * 5) % (2 * n)
            fill = p if p < n else (2 * n - p if mode == "yoyo" else p - n)
            c = colors[int(t * speed * 5 / (2 * n)) % 8]
            if mode == "slide" and p >= n:
                return [black if i < fill else c for i in range(n)]
            return [c if i < fill else black for i in range(n)]
        if mode == "shooting_star":
            if random.random() < 0.12 * speed:
                self.stars.append([random.randrange(n), 1.0, random.choice(colors)])
            out = [black] * n
            for s in self.stars:
                out[s[0]] = mix(out[s[0]], s[2], s[1])
                s[1] -= 0.06
            self.stars = [s for s in self.stars if s[1] > 0]
            return out
        return [colors[0]] * n

    def animate(self):
        self.t += 0.05
        if self.leds:
            cols = self.led_colors(len(self.leds))
            for item, c in zip(self.leds, cols):
                self.cv.itemconfigure(item, fill=rgb_to_hex(c))
            n = len(cols)
            avg = lambda cs: tuple(sum(c[i] for c in cs) / len(cs) for i in range(3))
            groups = {"all": avg(cols), 0: avg(cols[:n // 2]), 1: avg(cols[n // 2:])}
            for item, base, strength, group in self.glows:
                self.cv.itemconfigure(item, fill=rgb_to_hex(mix(base, groups[group], strength)))
        self.after(40, self.animate)

    def _build_panel(self, parent):
        right = tk.Frame(parent, bg=BG, width=470)
        right.pack(side="right", fill="both")
        right.pack_propagate(False)

        tabs = tk.Frame(right, bg=BG)
        tabs.pack(fill="x", pady=(0, 10))
        self.tab_btns = {}
        for name in ("keys", "light"):
            b = FlatButton(tabs, tr("tab_" + name), command=lambda n=name: self.show_tab(n))
            b.pack(side="left", padx=(0, 6))
            self.tab_btns[name] = b

        self.tabs = {"keys": self._build_keys_tab(right), "light": self._build_light_tab(right)}
        self.show_tab(self.current_tab)

    def show_tab(self, name):
        self.current_tab = name
        for n, f in self.tabs.items():
            f.pack_forget()
            self.tab_btns[n].set_selected(n == name)
        self.tabs[name].pack(fill="both", expand=True)

    def _build_keys_tab(self, parent):
        card = self.card(parent, tr("remap_title"))
        self.key_hint = tk.Label(card, bg=PANEL, fg=MUTED, font=self.f_small)
        self.key_hint.pack(anchor="w", padx=16)
        grid = tk.Frame(card, bg=PANEL)
        grid.pack(fill="x", padx=12, pady=10)
        self.quick_btns = {}
        for i, k in enumerate(QUICK_KEYS):
            b = FlatButton(grid, label_for(k), command=lambda k=k: self.set_key(k))
            b.grid(row=i // 3, column=i % 3, padx=4, pady=4, sticky="ew")
            self.quick_btns[k] = b
        for c in range(3):
            grid.columnconfigure(c, weight=1)

        tk.Label(card, text=tr("other_key"), bg=PANEL, fg=MUTED, font=self.f_small).pack(
            anchor="w", padx=16, pady=(8, 2))
        self.other_var = tk.StringVar()
        cb = ttk.Combobox(card, textvariable=self.other_var, values=list(self.choice_by_label),
                          state="readonly", style="K2.TCombobox", height=16)
        cb.pack(fill="x", padx=16)
        cb.bind("<<ComboboxSelected>>", lambda e: self.set_key(self.choice_by_label[self.other_var.get()]))

        # combinacao (Ctrl/Shift/Alt + tecla) ou macro: o firmware guarda ate 2
        tk.Label(card, text=tr("macro_title"), bg=PANEL, fg=TEXT, font=self.f_h).pack(
            anchor="w", padx=16, pady=(16, 2))
        tk.Label(card, text=tr("macro_hint"), bg=PANEL, fg=MUTED, font=self.f_small, wraplength=430,
                 justify="left").pack(anchor="w", padx=16)
        self.macro_var = tk.StringVar()
        ent = tk.Entry(card, textvariable=self.macro_var, bg=PANEL_2, fg=TEXT, insertbackground=TEXT,
                       relief="flat", highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACCENT)
        ent.pack(fill="x", padx=16, pady=(6, 0), ipady=5)
        ent.bind("<Return>", lambda e: self.set_macro())
        row = tk.Frame(card, bg=PANEL)
        row.pack(fill="x", padx=16, pady=(8, 0))
        FlatButton(row, tr("macro_editor_btn"), command=self.open_macro_editor, accent=True,
                   font=self.f_small).pack(side="left")
        FlatButton(row, tr("macro_quick"), command=self.set_macro, font=self.f_small).pack(side="right")

        tk.Label(card, text=tr("osu_tip"), bg=PANEL, fg=MUTED,
                 font=self.f_small).pack(anchor="w", padx=16, pady=(14, 0))
        return card

    def open_macro_editor(self):
        if getattr(self, "macro_editor", None) and self.macro_editor.winfo_exists():
            self.macro_editor.lift()
            return
        self.macro_editor = MacroEditor(self, self.selected_key)

    def set_macro(self):
        text = " ".join(self.macro_var.get().split())
        if not text:
            return
        old = self.cfg["keys"][self.selected_key]
        if isinstance(old, dict):  # mantem nome/repeticao de uma macro feita no editor
            entry = dict(old, macro=text)
        elif openk2.is_combo(text) and " " not in text:
            entry = text  # combinacao simples fica legivel no config: "ctrl+c"
        else:
            entry = {"macro": text, "repeat": "count", "loops": 1}
        try:
            openk2.key_macro(entry)
        except openk2.K2Error as e:
            self.notify("✗ %s" % e, ERR)
            return
        self.set_key(entry)

    def _build_light_tab(self, parent):
        card = self.card(parent, tr("effect"))
        grid = tk.Frame(card, bg=PANEL)
        grid.pack(fill="x", padx=12)
        self.mode_btns = {}
        for i, m in enumerate(MODES):
            b = FlatButton(grid, tr("mode_" + m), command=lambda m=m: self.set_mode(m), font=self.f_small)
            b.grid(row=i // 3, column=i % 3, padx=3, pady=3, sticky="ew")
            self.mode_btns[m] = b
        tk.Label(grid, text=tr("modes_extra"), bg=PANEL, fg=MUTED, font=self.f_small, anchor="w",
                 wraplength=420, justify="left").grid(row=2, column=0, columnspan=3, sticky="w", pady=(8, 2))
        for i, m in enumerate(EXTRA_MODES):
            b = FlatButton(grid, tr("mode_" + m), command=lambda m=m: self.set_mode(m), font=self.f_small)
            b.configure(pady=4)
            b.grid(row=3 + i // 3, column=i % 3, padx=3, pady=2, sticky="ew")
            self.mode_btns[m] = b
        for c in range(3):
            grid.columnconfigure(c, weight=1)

        # um slider de velocidade (campo "speed" 1..5 ou "length" 1..10, conforme o modo) e um de brilho
        self.sliders = {}
        sf = tk.Frame(card, bg=PANEL)
        sf.pack(fill="x", padx=16, pady=(12, 0))
        self._slider_loading = False
        for row, name in enumerate(("speed", "brightness")):
            lab = tk.Label(sf, text=tr(name), bg=PANEL, fg=TEXT, width=12, anchor="w")
            var = tk.IntVar()
            val = tk.Label(sf, textvariable=var, bg=PANEL, fg=MUTED, width=4, anchor="e")
            sc = ttk.Scale(sf, from_=0, to=255, orient="horizontal", style="K2.Horizontal.TScale",
                           command=lambda v, n=name, var=var: self.set_slider(n, var, v))
            lab.grid(row=row, column=0, sticky="w", pady=5)
            sc.grid(row=row, column=1, sticky="ew", padx=8)
            val.grid(row=row, column=2)
            self.sliders[name] = (sc, var, (lab, sc, val))
        sf.columnconfigure(1, weight=1)
        self.light_note = tk.Label(card, bg=PANEL, fg=MUTED, font=self.f_small, wraplength=430, justify="left")
        self.light_note.pack(anchor="w", padx=16, pady=(2, 0))

        # cores no estilo do app oficial: 8 caixas, cor atual + R/G/B, paleta embutida e barra de brilho
        head = tk.Frame(card, bg=PANEL)
        head.pack(fill="x", padx=16, pady=(8, 4))
        tk.Label(head, text=tr("colors"), bg=PANEL, fg=TEXT, font=self.f_h).pack(side="left")
        self.color_hint = tk.Label(head, bg=PANEL, fg=MUTED, font=self.f_small)
        self.color_hint.pack(side="left", padx=(10, 0), pady=(2, 0))
        sw = tk.Frame(card, bg=PANEL)
        sw.pack(anchor="w", padx=13)
        self.swatches = []
        self.sel_color = 0
        for i in range(8):
            c = tk.Canvas(sw, width=44, height=40, bg=PANEL, highlightthickness=0, cursor="hand2")
            c.grid(row=0, column=i, padx=2)
            c.bind("<Button-1>", lambda e, i=i: self.select_color(i))
            self.swatches.append(c)
        self._build_color_editor(card)
        return card

    # ------------------------------------------------------------------ editor de cor embutido
    PAL_W, PAL_H, BAR_H = 420, 84, 14

    def _build_color_editor(self, card):
        self.hsv = [0.0, 1.0, 1.0]
        self._color_sync = False
        row = tk.Frame(card, bg=PANEL)
        row.pack(fill="x", padx=16, pady=(8, 6))
        tk.Label(row, text=tr("current_color"), bg=PANEL, fg=MUTED, font=self.f_small).pack(side="left")
        self.cur_swatch = tk.Canvas(row, width=26, height=22, bg=PANEL, highlightthickness=0)
        self.cur_swatch.pack(side="left", padx=(6, 10))
        self.rgb_vars = []
        for ch in "RGB":
            tk.Label(row, text=ch + ":", bg=PANEL, fg=TEXT, font=self.f_small).pack(side="left")
            var = tk.StringVar()
            sp = dark_spinbox(row, var, 0, 255, width=3)
            sp.configure(command=self.on_rgb_typed)
            sp.pack(side="left", padx=(2, 6))
            sp.bind("<Return>", lambda e: self.on_rgb_typed())
            sp.bind("<FocusOut>", lambda e: self.on_rgb_typed())
            self.rgb_vars.append(var)
        self.hex_var = tk.StringVar()
        he = tk.Entry(row, textvariable=self.hex_var, width=8, bg=PANEL_2, fg=TEXT, insertbackground=TEXT,
                      relief="flat", highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACCENT)
        he.pack(side="right", ipady=2)
        he.bind("<Return>", lambda e: self.on_hex_typed())
        he.bind("<FocusOut>", lambda e: self.on_hex_typed())
        tk.Label(row, text="#", bg=PANEL, fg=TEXT, font=self.f_small).pack(side="right", padx=(0, 2))

        W, H, B = self.PAL_W, self.PAL_H, self.BAR_H
        self.pal = tk.Canvas(card, width=W, height=H, bg=PANEL, highlightthickness=0, cursor="crosshair")
        self.pal.pack(anchor="w", padx=16)
        self.bar = tk.Canvas(card, width=W, height=B, bg=PANEL, highlightthickness=0, cursor="sb_h_double_arrow")
        self.bar.pack(anchor="w", padx=16, pady=(6, 12))
        self.pal_img = tk.PhotoImage(width=W, height=H)
        rows = []
        for y in range(H):  # matiz na horizontal, saturacao na vertical (como o ColorPalette do app oficial)
            sat = 1 - y / (H - 1)
            rows.append("{" + " ".join(rgb_to_hex(tuple(v * 255 for v in colorsys.hsv_to_rgb(x / W, sat, 1)))
                                       for x in range(W)) + "}")
        self.pal_img.put(" ".join(rows))
        self.pal.create_image(0, 0, image=self.pal_img, anchor="nw")
        self.pal_cursor = (self.pal.create_oval(0, 0, 0, 0, outline="#000000", width=3),
                           self.pal.create_oval(0, 0, 0, 0, outline="#ffffff", width=1.5))
        self.bar_img = tk.PhotoImage(width=W, height=B)
        self.bar.create_image(0, 0, image=self.bar_img, anchor="nw")
        self.bar_cursor = (self.bar.create_rectangle(0, 0, 0, 0, outline="#000000", width=3),
                           self.bar.create_rectangle(0, 0, 0, 0, outline="#ffffff", width=1))
        for ev in ("<Button-1>", "<B1-Motion>"):
            self.pal.bind(ev, self.on_palette)
            self.bar.bind(ev, self.on_bar)

    def color_editable(self, i=None):
        mode = self.cfg["light"]["mode"]
        i = self.sel_color if i is None else i
        return mode != "off" and (i == 0 or mode not in SINGLE_COLOR_MODES)

    def select_color(self, i):
        if not self.color_editable(i):
            return
        self.sel_color = i
        self.load_color_editor()
        self.paint_swatches()

    def load_color_editor(self):
        """Mostra a cor da caixa selecionada nos campos, na paleta e na barra."""
        rgb = hex_to_rgb(self.cfg["light"]["colors"][self.sel_color])
        h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in rgb))
        if s == 0 or v == 0:  # cinza/preto nao tem matiz: mantem a do cursor
            h = self.hsv[0]
        if v == 0:
            s = self.hsv[1]
        self.hsv = [h, s, v]
        self._show_color(rgb)

    def _show_color(self, rgb):
        W, H, B = self.PAL_W, self.PAL_H, self.BAR_H
        h, s, v = self.hsv
        x, y = h * (W - 1), (1 - s) * (H - 1)
        for item in self.pal_cursor:
            self.pal.coords(item, x - 6, y - 6, x + 6, y + 6)
        full = colorsys.hsv_to_rgb(h, s, 1)
        row = "{" + " ".join(rgb_to_hex(tuple(c * 255 * i / (W - 1) for c in full)) for i in range(W)) + "}"
        self.bar_img.put(row, to=(0, 0, W, B))
        bx = v * (W - 1)
        for item in self.bar_cursor:
            self.bar.coords(item, bx - 3, 1, bx + 3, B - 1)
        self.cur_swatch.delete("all")
        rounded_rect(self.cur_swatch, 1, 1, 25, 21, 6, fill=rgb_to_hex(rgb), outline=BORDER)
        self._color_sync = True
        for var, c in zip(self.rgb_vars, rgb):
            var.set(str(int(c)))
        self.hex_var.set("%02x%02x%02x" % tuple(int(c) for c in rgb))
        self._color_sync = False

    def _set_color(self, rgb):
        if not self.color_editable():
            return
        rgb = tuple(max(0, min(255, int(round(c)))) for c in rgb)
        self.cfg["light"]["colors"][self.sel_color] = "%02x%02x%02x" % rgb
        self._show_color(rgb)
        self.paint_swatches()

    def on_palette(self, e):
        self.hsv[0] = max(0.0, min(1.0, e.x / (self.PAL_W - 1)))
        self.hsv[1] = max(0.0, min(1.0, 1 - e.y / (self.PAL_H - 1)))
        if self.hsv[2] < 0.05:  # mexer na paleta com brilho zerado nao mostraria nada
            self.hsv[2] = 1.0
        self._set_color(c * 255 for c in colorsys.hsv_to_rgb(*self.hsv))

    def on_bar(self, e):
        self.hsv[2] = max(0.0, min(1.0, e.x / (self.PAL_W - 1)))
        self._set_color(c * 255 for c in colorsys.hsv_to_rgb(*self.hsv))

    def on_rgb_typed(self):
        if self._color_sync:
            return
        try:
            rgb = tuple(max(0, min(255, int(v.get()))) for v in self.rgb_vars)
        except ValueError:
            self.load_color_editor()
            return
        self._apply_typed(rgb)

    def on_hex_typed(self):
        if self._color_sync:
            return
        text = self.hex_var.get().strip().lstrip("#")
        if len(text) == 3:
            text = "".join(c * 2 for c in text)
        try:
            rgb = hex_to_rgb(text) if len(text) == 6 else None
        except ValueError:
            rgb = None
        if rgb is None:
            self.load_color_editor()
            return
        self._apply_typed(rgb)

    def _apply_typed(self, rgb):
        if not self.color_editable():
            self.load_color_editor()
            return
        self.cfg["light"]["colors"][self.sel_color] = "%02x%02x%02x" % rgb
        self.load_color_editor()
        self.paint_swatches()

    def speed_field(self, mode=None):
        """Neon/wave guardam a velocidade (1..10) em "length"; os outros modos em "speed" (1..5)."""
        mode = mode or self.cfg["light"]["mode"]
        return ("length", 1, 10) if mode in BRIGHTNESS_MODES else ("speed", 1, 5)

    def _build_footer(self):
        f = tk.Frame(self, bg=BG)
        f.pack(fill="x", padx=20, pady=(0, 16))
        self.toast = tk.Label(f, text="", bg=BG, fg=MUTED)
        self.toast.pack(side="left")
        FlatButton(f, tr("apply"), command=self.apply, accent=True, font=self.f_h).pack(side="right")
        FlatButton(f, tr("reset"), command=self.reset).pack(side="right", padx=8)

    # ------------------------------------------------------------------ estado
    def load_into_widgets(self, cfg):
        self.cfg = copy.deepcopy(cfg)
        self.sel_color = 0
        self.load_color_editor()
        self.set_mode(self.cfg["light"]["mode"])
        self.paint_swatches()
        self.select_key(self.selected_key)

    def select_key(self, k):
        self.selected_key = k
        entry = self.cfg["keys"][k]
        self.key_hint.configure(text=tr("editing_key", n=k + 1, label=label_for(entry)))
        for name, b in self.quick_btns.items():
            b.set_selected(name == entry)
        spec = openk2.macro_spec(entry)
        text = spec[0] if spec else ""
        self.macro_var.set(text if isinstance(text, str) else " ".join(map(str, text)))
        self.draw_static()

    def click_key(self, k):
        self.select_key(k)
        self.show_tab("keys")

    def set_key(self, action):
        self.cfg["keys"][self.selected_key] = action
        self.select_key(self.selected_key)

    def set_mode(self, mode):
        l = self.cfg["light"]
        l["mode"] = mode
        for m, b in self.mode_btns.items():
            b.set_selected(m == mode)
        field, lo, hi = self.speed_field(mode)
        show = {"speed": mode not in ("off", "static"), "brightness": mode != "off"}
        self._slider_loading = True  # mudar o intervalo dispara o callback; nao grava nada nessa hora
        try:
            for name, (sc, var, widgets) in self.sliders.items():
                if name == "speed":
                    sc.configure(from_=lo, to=hi)
                    value = max(lo, min(hi, int(l.get(field, 3))))
                else:
                    value = max(0, min(255, int(l.get("brightness", 255))))
                sc.set(value)
                var.set(value)
                for w in widgets:
                    w.grid() if show[name] else w.grid_remove()
        finally:
            self._slider_loading = False
        if mode == "off":
            note = tr("light_nothing")
        elif mode not in BRIGHTNESS_MODES:
            note = tr("light_soft_bri")
        else:
            note = ""
        self.light_note.configure(text=note)
        self.paint_swatches()

    def set_slider(self, name, var, v):
        if self._slider_loading:
            return
        v = int(round(float(v)))
        var.set(v)
        field = self.speed_field()[0] if name == "speed" else "brightness"
        self.cfg["light"][field] = v

    def paint_swatches(self):
        mode = self.cfg["light"]["mode"]
        if not self.color_editable():  # caixa selecionada nao vale neste modo: volta para a cor 1
            self.sel_color = 0
            self.load_color_editor()
        for i, c in enumerate(self.swatches):
            c.delete("all")
            if self.color_editable(i):
                if i == self.sel_color:
                    rounded_rect(c, 1, 1, 43, 39, 12, fill="", outline=ACCENT, width=2)
                rounded_rect(c, 5, 5, 39, 35, 9, fill="#" + self.cfg["light"]["colors"][i],
                             outline="#ffffff" if i == self.sel_color else BORDER)
                c.configure(cursor="hand2")
            else:
                rounded_rect(c, 5, 5, 39, 35, 9, fill=PANEL_2, outline=BORDER)
                c.configure(cursor="")
        hint = "hint_off" if mode == "off" else "hint_single" if mode in SINGLE_COLOR_MODES else "hint_pick"
        self.color_hint.configure(text=tr(hint))

    def refresh_status(self, reschedule=True):
        nodes = openk2.find_devices()
        if "cmd" not in nodes or "data" not in nodes:
            self.status = "missing"
        else:
            self.status = "ok" if openk2.has_permission(nodes) else "noperm"
        self.draw_pill()
        if self.status == "noperm" and not self.perm_asked:
            self.ask_permission()
        if reschedule:
            self.after(2000, self.refresh_status)

    def ask_permission(self):
        self.perm_asked = True
        if not (getattr(self, "perm_dialog", None) and self.perm_dialog.winfo_exists()):
            self.perm_dialog = PermissionDialog(self)
        self.perm_dialog.lift()

    def notify(self, text, color=MUTED):
        self.toast.configure(text=text, fg=color)
        if getattr(self, "_toast_job", None):
            self.after_cancel(self._toast_job)
        self._toast_job = self.after(5000, lambda: self.toast.configure(text=""))

    def reset(self):
        self.load_into_widgets(openk2.DEFAULT_CONFIG)
        self.notify(tr("reset_done"))

    def apply(self):
        try:
            openk2.apply_config(self.cfg)
            openk2.save_config(self.cfg)
            self.notify(tr("applied_ok"), OK)
        except (openk2.K2Error, OSError) as e:
            self.notify("✗ %s" % e, ERR)
            self.refresh_status(reschedule=False)
            if self.status == "noperm":
                self.ask_permission()


def main():
    try:
        app = App()
    except tk.TclError as e:
        print("openk2_gui: %s" % e, file=sys.stderr)
        return 1
    app.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
