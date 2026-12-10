"""Testes dos pacotes gerados (rodar: python3 -m unittest test_openk2)."""

import copy
import io
import json
import os
import re
import tempfile
import unittest
from unittest import mock
from contextlib import redirect_stderr, redirect_stdout

import openk2
import openk2_i18n


def cfg(**light):
    c = copy.deepcopy(openk2.DEFAULT_CONFIG)
    c["light"].update(light)
    return c


class Packets(unittest.TestCase):
    def test_sizes_and_order(self):
        pk = openk2.build_all(cfg())
        self.assertEqual([p[:2] for p in pk],
                         [b"\x02\x04", b"\x02\x30", b"\x05" + pk[2][1:2], b"\x02\x31", b"\x05" + pk[4][1:2]])
        self.assertEqual([len(p) for p in pk], [8, 8, 65, 8, 65])

    def test_light_speed_modes(self):
        # modos que nao sao neon/onda: P1 = 6 - velocidade, P2 = 0xFF
        self.assertEqual(openk2.light_packet(cfg(mode="static", speed=5)), bytes([2, 4, 4, 1, 5, 1, 0xFF, 0]))
        self.assertEqual(openk2.light_packet(cfg(mode="breathing", speed=1)), bytes([2, 4, 4, 1, 1, 5, 0xFF, 0]))

    def test_light_neon_wave(self):
        self.assertEqual(openk2.light_packet(cfg(mode="wave", length=7, brightness=100)),
                         bytes([2, 4, 4, 1, 4, 7, 100, 0]))

    def test_keymap(self):
        c = cfg()
        c["keys"] = ["z", "volume_up"]
        data = openk2.keymap_packets(c)[1]
        self.assertEqual(data[1:5], bytes([0x1D, 0x00, 0x05, 0x02]))
        self.assertEqual(data[33:37], bytes([0xB5, 0x00, 0xB6, 0x00]))  # tabela consumer
        self.assertEqual(data[63:65], bytes([0x2A, 0x02]))

    def test_colors(self):
        data = openk2.colors_packets(cfg(colors=["112233"] * 8))[1]
        self.assertEqual(data[1:9], openk2.ATTRIBUTE_BASE[:8])
        self.assertEqual(data[17:20], bytes([0x11, 0x22, 0x33]))
        self.assertEqual(data[38:41], bytes([0x11, 0x22, 0x33]))
        self.assertEqual(data[41:44], bytes([0xFF, 0x00, 0x00]))  # 1a cor de DPI

    def test_software_brightness(self):
        # fora de neon/wave o brilho escurece as cores; em neon/wave vai no pacote 0x04 e as cores ficam iguais
        data = openk2.colors_packets(cfg(mode="static", brightness=128, colors=["ff8000"] * 8))[1]
        self.assertEqual(data[17:20], bytes([0x80, 0x40, 0x00]))
        data = openk2.colors_packets(cfg(mode="wave", brightness=128, colors=["ff8000"] * 8))[1]
        self.assertEqual(data[17:20], bytes([0xFF, 0x80, 0x00]))

    def test_dpi_codes(self):
        self.assertEqual(openk2.dpi_code_3050([1, 6, 8, 9, 10, 12, 13, 2]), [1, 6, 8, 0x45, 0x46, 0x48, 6, 2])

    def test_usage_pages(self):
        desc = bytes.fromhex("0601ff0901a101850209017508950781029102c0" "0600ff0901a1018505")
        self.assertEqual(openk2._usage_pages(desc), {0xFF01, 0xFF00})

    def test_bad_key(self):
        c = cfg()
        c["keys"] = ["z", "nada"]
        with self.assertRaises(openk2.K2Error):
            openk2.validate(c)

    def test_bad_color(self):
        with self.assertRaises(openk2.K2Error):
            openk2.parse_color("zzzzzz")
        with self.assertRaises(openk2.K2Error):
            openk2.action_bytes("0xzz")


class Macros(unittest.TestCase):
    """Bytes esperados derivados da funcao 0x418280 do MouseDriver.exe (ver PROTOCOL.md)."""

    def test_combo_payload(self):
        events = openk2.parse_macro("ctrl+c")
        self.assertEqual(events, [[1, 0xE0, 10], [1, 0x06, 10], [2, 0x06, 10], [2, 0xE0, 10]])
        payload = openk2.encode_macro(events, loops=1)
        self.assertEqual(len(payload), 64)
        self.assertEqual(payload[:10], bytes.fromhex("0001 05e0 0506 8506 85e0"))
        self.assertEqual(payload[10:], bytes(54))

    def test_short_delay_encoding(self):
        # atraso <= 254: (atraso >> 1) | 0x01 ao apertar, | 0x81 ao soltar
        self.assertEqual(openk2.encode_macro_event(1, 0x04, 0), bytes([0x01, 0x04]))
        self.assertEqual(openk2.encode_macro_event(1, 0x04, 100), bytes([0x33, 0x04]))
        self.assertEqual(openk2.encode_macro_event(2, 0x04, 254), bytes([0xFF, 0x04]))

    def test_long_delay_encoding(self):
        # atraso > 254: [(atraso - metade + 5) // 10, codigo, 00, 01, metade (big-endian)]
        self.assertEqual(openk2.encode_macro_event(1, 0x04, 1000), bytes.fromhex("3204 0001 01f4"))
        self.assertEqual(openk2.encode_macro_event(2, 0x04, 300), bytes.fromhex("8f04 0001 0096"))

    def test_steps(self):
        ev = openk2.parse_macro("+shift a 100ms -shift mouse_left wait:300")
        self.assertEqual(ev, [[1, 0xE1, 10], [1, 0x04, 10], [2, 0x04, 100], [2, 0xE1, 10],
                              [1, 0xF0, 10], [2, 0xF0, 300]])
        self.assertEqual(openk2.parse_macro(["alt+f4"]), openk2.parse_macro("lalt+f4"))

    def test_loops_header(self):
        self.assertEqual(openk2.encode_macro(openk2.parse_macro("a"), loops=200)[:2], bytes([0, 200]))

    def test_keymap_and_packet_order(self):
        c = cfg()
        c["keys"] = ["ctrl+c", {"macro": "a b", "repeat": "hold"}]
        pk = openk2.build_all(c)
        self.assertEqual([p[:2] for p in pk if p[0] == 2],
                         [b"\x02\x04", b"\x02\x30", b"\x02\x32", b"\x02\x33", b"\x02\x31"])
        keys = pk[2]
        self.assertEqual(keys[1:5], bytes([0x00, 0x04, 0x02, 0x14]))  # [repeticao, 04] / [repeticao, 14]
        self.assertEqual(pk[4][1:3], bytes([0, 1]))
        self.assertEqual(pk[6][3:5], bytes([0x05, 0x04]))

    def test_no_macro_packets_for_plain_keys(self):
        c = cfg()
        c["keys"] = ["ctrl", "kp_plus"]
        self.assertEqual(openk2.macro_packets(c), [])
        self.assertEqual(openk2.keymap_packets(c)[1][1:5], bytes([0xE0, 0x00, 0x57, 0x00]))

    def test_errors(self):
        bad = ["", "100ms a", "+shift a", "a 9999ms", "ctrl+", "ctrl+nada", " ".join(["a"] * 16)]
        for steps in bad:
            with self.assertRaises(openk2.K2Error, msg=steps):
                openk2.key_macro({"macro": steps})
        for entry in ({"macro": "a", "repeat": "sempre"}, {"macro": "a", "loops": 0},
                      {"macro": "a", "loops": 256}):
            with self.assertRaises(openk2.K2Error, msg=entry):
                openk2.key_macro(entry)
        with self.assertRaises(openk2.K2Error):
            openk2.keymap_packets({"keys": ["ctrl+a", "ctrl+b", "ctrl+c"]})

    def test_format_roundtrip(self):
        for text in ["ctrl+c 50ms ctrl+v", "+shift a 100ms -shift mouse_left wait:300",
                     "minus kp_plus 0ms", "+a 300ms -a", "+iso_backslash -iso_backslash 2ms"]:
            events = openk2.parse_macro(text)
            self.assertEqual(openk2.parse_macro(openk2.format_macro(events)), events, text)
        self.assertEqual(openk2.format_macro(openk2.parse_macro("a b 20ms")), "a b 20ms")

    def test_named_macro(self):
        entry = {"macro": "ctrl+c", "repeat": "toggle", "loops": 1, "name": "Copiar"}
        self.assertEqual(openk2.key_macro(entry)[1], 1)

    def test_cli_macro(self):
        with tempfile.TemporaryDirectory() as d:
            out = io.StringIO()
            with redirect_stdout(out):
                rc = openk2.main(["--config", os.path.join(d, "c.json"), "--lang", "en", "-n",
                                  "macro", "2", "ctrl+c 50ms ctrl+v", "--repeat", "toggle"])
        self.assertEqual(rc, 0)
        lines = out.getvalue().splitlines()
        self.assertEqual(len(lines), 7)
        self.assertTrue(lines[3].startswith("CMD  02 32"))


class Config(unittest.TestCase):
    def test_corrupt_config(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "config.json")
            with open(path, "w") as f:
                f.write("{nao e json")
            with self.assertRaises(openk2.K2Error):
                openk2.load_config(path)

    def test_short_colors_are_padded(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "config.json")
            with open(path, "w") as f:
                json.dump({"light": {"colors": ["123456"]}}, f)
            colors = openk2.load_config(path)["light"]["colors"]
        self.assertEqual(len(colors), 8)
        self.assertEqual(colors[0], "123456")

    def test_cli_dry_run(self):
        with tempfile.TemporaryDirectory() as d:
            out = io.StringIO()
            with redirect_stdout(out):
                rc = openk2.main(["--config", os.path.join(d, "c.json"), "--lang", "en", "-n", "keys", "a", "b"])
        self.assertEqual(rc, 0)
        self.assertEqual(out.getvalue().count("\n"), 5)

    def test_cli_error_is_translated(self):
        err = io.StringIO()
        with tempfile.TemporaryDirectory() as d, redirect_stderr(err):
            rc = openk2.main(["--config", os.path.join(d, "c.json"), "--lang", "pt", "-n", "keys", "a", "nada"])
        self.assertEqual(rc, 2)
        self.assertIn("desconhecida", err.getvalue())


class Recording(unittest.TestCase):
    """Mapeamento de teclas gravadas no editor (sem abrir janela)."""

    def test_maps_cover_valid_names(self):
        try:
            import openk2_gui
        except ImportError:  # sem Tkinter
            self.skipTest("tkinter not available")
        for name in list(openk2_gui.EVDEV_NAMES.values()) + list(openk2_gui.KEYSYM_NAMES.values()):
            openk2.macro_key_code(name)  # levanta K2Error se o nome nao existir

    def test_event_key_name(self):
        try:
            import openk2_gui
        except ImportError:
            self.skipTest("tkinter not available")
        x11 = mock.Mock()
        x11.tk.call.return_value = "x11"
        win = mock.Mock()
        win.tk.call.return_value = "win32"
        ev = lambda keycode, keysym: mock.Mock(keycode=keycode, keysym=keysym)
        self.assertEqual(openk2_gui.event_key_name(x11, ev(47, "ccedilla")), "semicolon")  # ABNT2
        self.assertEqual(openk2_gui.event_key_name(x11, ev(37, "Control_L")), "lctrl")
        self.assertEqual(openk2_gui.event_key_name(win, ev(65, "A")), "a")
        self.assertEqual(openk2_gui.event_key_name(win, ev(0xA2, "Control_L")), "lctrl")
        self.assertEqual(openk2_gui.event_key_name(win, ev(0x31, "exclam")), "1")
        self.assertIsNone(openk2_gui.event_key_name(win, ev(0, "dead_acute")))


class Udev(unittest.TestCase):
    def test_embedded_rule_matches_repo_file(self):
        here = os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(here, "70-motospeed-k2.rules"), encoding="utf-8") as f:
            self.assertEqual(f.read(), openk2.UDEV_RULE)

    def test_rule_sorts_before_seat_late(self):
        # uaccess so vira ACL se a regra rodar antes de 73-seat-late.rules
        self.assertLess(os.path.basename(openk2.UDEV_RULE_PATH), "73-seat-late.rules")

    def test_shown_commands_install_the_same_rule(self):
        cmds = openk2.udev_install_commands()
        self.assertIn(openk2.UDEV_RULE, cmds)
        self.assertIn("sudo udevadm control --reload-rules", cmds)

    def test_no_pkexec(self):
        with mock.patch("os.geteuid", return_value=1000), mock.patch("shutil.which", return_value=None):
            self.assertEqual(openk2.install_udev_rule(), (False, "no_pkexec"))

    def test_pkexec_cancelled(self):
        done = mock.Mock(returncode=126, stdout="", stderr="")
        with mock.patch("os.geteuid", return_value=1000), mock.patch("shutil.which", return_value="/usr/bin/pkexec"), \
                mock.patch("subprocess.run", return_value=done) as run:
            self.assertEqual(openk2.install_udev_rule(), (False, "cancelled"))
        cmd = run.call_args[0][0]
        self.assertEqual(cmd[:3], ["pkexec", "sh", "-c"])
        self.assertEqual(run.call_args[1]["input"], openk2.UDEV_RULE)


class I18n(unittest.TestCase):
    def tearDown(self):
        openk2_i18n.set_language("en")

    def test_same_keys_and_placeholders(self):
        base = openk2_i18n.STRINGS["en"]
        for lang, table in openk2_i18n.STRINGS.items():
            self.assertEqual(set(table), set(base), lang)
            for k, v in table.items():
                self.assertEqual(sorted(re.findall(r"{(\w+)", v)), sorted(re.findall(r"{(\w+)", base[k])),
                                 "%s/%s" % (lang, k))

    def test_every_action_and_mode_has_label(self):
        for a in openk2.SPECIAL_ACTIONS:
            self.assertTrue(openk2_i18n.has("act_" + a), a)
        for m in openk2.LIGHT_MODES:
            self.assertTrue(openk2_i18n.has("mode_" + m), m)

    def test_detect(self):
        old = dict(os.environ)
        try:
            for v in ("OPENK2_LANG", "LANGUAGE", "LC_ALL", "LC_MESSAGES"):
                os.environ.pop(v, None)
            os.environ["LANG"] = "pt_BR.UTF-8"
            self.assertEqual(openk2_i18n.detect_language(), "pt")
            os.environ["LANG"] = "de_DE.UTF-8"
            self.assertEqual(openk2_i18n.detect_language(), "en")
        finally:
            os.environ.clear()
            os.environ.update(old)


if __name__ == "__main__":
    unittest.main()
