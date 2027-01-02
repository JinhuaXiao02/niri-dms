"""Use disposable homes and no real desktop, network or package transaction."""
import json
import os
from pathlib import Path
import pty
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core import backup
from modules.fastfetch import config, show
from modules.shell import colors


class Fastfetch(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / "sample home"
        self.bin = self.home / "bin"
        self.bin.mkdir(parents=True)
        self.env = dict(HOME=str(self.home), PATH=f"{self.bin}:/usr/bin:/bin",
                        NIRIFLOW_DOWNLOADS_OFFLINE="1")
        for name in ("kitty", "ghostty", "fish", "zsh", "starship", "fastfetch", "dms"):
            exe = self.bin / name
            exe.write_text("#!/bin/sh\nexit 0\n")
            exe.chmod(0o755)
        self.runtime = self.home / config.LIB
        self.kitty = self.home / backup.KITTY_CONFIG

    def cli(self, *args, ok=True):
        proc = subprocess.run(["./niriflow", *args], cwd=ROOT, env=self.env, input="",
                              capture_output=True, text=True, timeout=8)
        self.assertEqual(proc.returncode == 0, ok, proc.stderr + proc.stdout)
        return proc.stdout

    def test_chinese_install_summary(self):
        self.env["NIRIFLOW_INSTALL_LANG"] = "zh"
        out = self.cli("shell", "--shell", "fish", "--prompt", "starship",
                       "--prompt-style", "capsule", "--prompt-effects", "auto")
        self.assertIn("Starship 圆角胶囊", out)
        self.assertIn("Starship 动效 仅 Kitty 动效", out)
        for mode, label in (("always", "每个终端"), ("once", "每次登录首次"), ("manual", "只手动")):
            out = self.cli("fastfetch", "install", "--fastfetch", mode)
            self.assertIn(f"Fastfetch {label}", out)
            self.assertEqual(json.loads((self.runtime / "settings.json").read_text())["mode"], mode)

    def test_layout_privacy_and_colors(self):
        for width, expected in ((55, "none"), (82, "small"), (120, "auto")):
            cfg = show.configuration(colors.prompt_colors(colors.DEFAULTS), width, 30,
                                     "nerd", False, layout="brief", mode="dark", distro="fedora")
            self.assertEqual(cfg["logo"]["type"], expected)
            self.assertNotIn("localip", json.dumps(cfg))
            self.assertIn("", json.dumps(cfg, ensure_ascii=False))
            self.assertEqual(str(cfg).count("●"), 8)
        changed = colors.prompt_colors(dict(colors.DEFAULTS, primary="#ffaabb"))
        cfg = show.configuration(changed, 128, 32, False, True)
        self.assertEqual(cfg["logo"]["color"]["1"], "#ffaabb")
        items = {m["type"]: m for m in cfg["modules"] if isinstance(m, dict)}
        self.assertEqual(items["os"]["key"], "OS")
        self.assertEqual(items["os"]["keyColor"], "#ffaabb")
        self.assertEqual(items["localip"]["format"], "{ipv4}")
        self.assertEqual(items["disk"]["folders"], "/")

    def test_detail_retains_fields_on_small_displays(self):
        palette = colors.prompt_colors(colors.DEFAULTS)
        for width, logo in ((130, "auto"), (100, "small"), (65, "none")):
            cfg = show.configuration(palette, width, 30, "nerd", False, "full", "dark", "cachyos")
            self.assertEqual(cfg["logo"]["type"], logo)
            fields = {m["type"] for m in cfg["modules"] if isinstance(m, dict)}
            self.assertTrue({"display", "swap", "cursor", "terminalfont", "battery",
                             "poweradapter", "sound", "board", "bios"} <= fields)
            self.assertNotIn("localip", fields)
            self.assertNotIn("publicip", fields)
            self.assertNotIn("serial", json.dumps(cfg))

    def test_activation_and_settings(self):
        user = self.home / ".config/fastfetch/config.jsonc"
        user.parent.mkdir(parents=True)
        user.write_text("personal")
        self.cli("shell", "--terminal", "both", "--shell", "fish", "--prompt", "starship")
        for mode in ("once", "always", "manual"):
            self.cli("fastfetch", "install", "--fastfetch", mode)
            self.assertEqual(json.loads((self.runtime / "settings.json").read_text())["mode"], mode)
            for path in (self.kitty, self.home / backup.terminals.MAINS[0]):
                self.assertEqual(path.read_text().count("fastfetch/init.fish"), 1)
                self.assertEqual(path.read_text().count("shell/init.fish"), 1)
        self.assertNotIn("localip", self.cli("fastfetch", "--config"))
        self.assertIn("terminalfont", self.cli("fastfetch", "--config"))
        self.assertNotIn("terminalfont", self.cli("fastfetch", "--layout", "brief", "--config"))
        self.assertIn("localip", self.cli("fastfetch", "--show-ip", "--config"))
        self.assertNotIn("localip", self.cli("fastfetch", "--config"))
        self.cli("fastfetch", "install", "--fastfetch", "once", "--fastfetch-ip", "show")
        self.assertIn("localip", self.cli("fastfetch", "--config"))
        self.cli("shell", "--terminal", "both", "--shell", "bash", "--prompt", "keep")
        self.assertIn("fastfetch/bashrc", self.kitty.read_text())
        self.assertEqual(user.read_text(), "personal")
        for folder in (self.home / ".local/state/niriflow/backups").iterdir():
            backup.backup_targets(folder)

    def test_kitty_only_uses_matching_config(self):
        mapping, token = show.kitty_icon_map()
        self.assertEqual(len(mapping), len(set(mapping.values())))
        self.assertTrue(all(0x100000 <= cp <= 0x10fffd for cp in mapping.values()))
        palette = colors.prompt_colors(colors.DEFAULTS)
        for term, window, installed in [("xterm-ghostty", "4", token), ("xterm-kitty", "", token),
                                         ("xterm-kitty", "4", "old"), ("xterm-kitty", "4", token)]:
            cfg = show.configuration(palette, 126, 32, "nerd", True, distro="cachyos")
            before = json.loads(json.dumps(cfg))
            with patch.dict(os.environ, TERM=term, KITTY_WINDOW_ID=window, NIRIFLOW_KITTY_FETCH=installed):
                show.apply_kitty_icons(cfg)
            if term == "xterm-kitty" and window and installed == token:
                for item in before["modules"]:
                    if isinstance(item, dict) and "key" in item:
                        key = item["key"]
                        item["key"] = chr(mapping[ord(key[0])]) + key[1:]
            self.assertEqual(cfg, before)

    def test_once_is_per_session(self):
        with patch.dict(os.environ, XDG_RUNTIME_DIR=str(self.home), XDG_SESSION_ID="one"):
            self.assertTrue(show.claim_session())
            self.assertFalse(show.claim_session())
            os.environ["XDG_SESSION_ID"] = "two"
            self.assertTrue(show.claim_session())

    def test_menu_and_skip(self):
        self.cli("fastfetch", "install", "--fastfetch", "keep")
        self.assertFalse(self.runtime.exists())
        self.cli("fastfetch", "install", "--fastfetch", "invalid", ok=False)
        self.cli("fastfetch", "install", "--fastfetch", "always", "--fastfetch-ip", "invalid", ok=False)
        for value, want in (("", "always"), ("2", "once"), ("3", "manual"), ("4", "keep")):
            master, slave = pty.openpty()
            try:
                os.write(master, (value + "\n").encode())
                p = subprocess.run(["bash", "-ec", 'source modules/fastfetch/select.sh; '
                                    'select_fastfetch "" "" ""; echo "$NIRIFLOW_FASTFETCH"'],
                                   cwd=ROOT, env=self.env, stdin=slave, capture_output=True,
                                   text=True, check=True, timeout=3)
                self.assertEqual(p.stdout.strip(), want)
            finally:
                os.close(master)
                os.close(slave)

    def test_packages_and_safety(self):
        script = ('source modules/fastfetch/select.sh; install_selected() { echo "$@"; }; '
                  'PATH=$HOME/bin; select_fastfetch --fastfetch-only manual ""; install_fastfetch')
        for expected in ("", "fastfetch"):
            self.assertEqual(subprocess.check_output(["bash", "-ec", script], cwd=ROOT,
                                                     env=self.env, text=True).strip(), expected)
            (self.bin / "fastfetch").unlink(missing_ok=True)
        self.runtime.parent.mkdir(parents=True)
        self.runtime.symlink_to(self.home)
        with self.assertRaises(ValueError):
            config.prepare(ROOT, self.home, self.home / "tmp", "always", "hide")
        self.assertFalse((self.home / "settings.json").exists())


if __name__ == "__main__":
    unittest.main()
