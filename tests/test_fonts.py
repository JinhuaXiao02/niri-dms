"""Profile selection, real installer backups and glyph coverage in a private HOME."""
import json
import os
from pathlib import Path
import pty
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core import backup
from modules.fonts import config as fonts


class Fonts(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / "test fonts"
        tools = self.home / "bin"
        tools.mkdir(parents=True)
        self.env = dict(PATH=f"{tools}:/usr/bin:/bin", HOME=str(self.home),
                        NIRIFLOW_DOWNLOADS_OFFLINE="1", ID="fedora")
        for exe in ("kitty", "ghostty", "curl", "sudo"):
            (tools / exe).symlink_to("/bin/true")
        fc = tools / "fc-list"
        fc.write_text("#!/bin/sh\ncat <<'EOF'\n" + "\n".join(sorted(
            {f for pair in fonts.PROFILES.values() for f in pair} |
            {fonts.MONO_CJK, fonts.SYMBOLS, fonts.EMOJI})) + "\nEOF\n")
        fc.chmod(0o700)

    def install(self, *args, ok=True):
        p = subprocess.run(["./niriflow", "fonts", *args], cwd=ROOT, env=self.env,
                           text=True, input="", capture_output=True, timeout=10)
        self.assertEqual(p.returncode == 0, ok, p.stderr + p.stdout)

    def test_profiles_and_ownership(self):
        self.install("--font-profile", "keep")
        self.assertFalse((self.home / ".config").exists())
        for profile, (ui, mono) in fonts.PROFILES.items():
            self.install("--font-profile", profile)
            cfg = json.loads((self.home / fonts.DMS).read_text())
            self.assertEqual((cfg["fontFamily"], cfg["monoFontFamily"]), (ui, mono))
            self.assertIn(f"gtk-font-name={ui} 10", (self.home / fonts.GTK[0]).read_text())
            self.assertIn("fixed=" + mono, (self.home / fonts.KDE).read_text())
            root = ET.parse(self.home / fonts.FC)
            self.assertIn(fonts.EMOJI, [n.text for n in root.iter("family")])
            for name, hook in fonts.HOOKS.items():
                path = backup.KITTY_CONFIG if name == "kitty" else backup.terminals.MAINS[0]
                self.assertEqual((self.home / path).read_text().count(hook), 1)
                content = (self.home / fonts.STATE / (name + ".conf")).read_text()
                self.assertIn(mono, content)
                self.assertIn("U+4E00-U+9FFF", content)
                self.assertIn(fonts.SYMBOLS, content)
        for snap in (self.home / ".local/state/niriflow/backups").iterdir():
            self.assertIn(fonts.FC, backup.backup_targets(snap))

    def test_default_and_restore(self):
        fonts.store(self.home, fonts.DMS, '{"wallpaper":"personal","fontFamily":"Custom"}')
        old = "# test\n[Settings]\ngtk-theme-name = keep\ngtk-font-name=Custom 11\n[Other]\nKey=1\n"
        fonts.store(self.home, fonts.GTK[1], old)
        self.install()
        self.assertEqual((self.home / fonts.STATE / "selection").read_text(), "modern off\n")
        self.assertIn("disable_ligatures always", (self.home / fonts.STATE / "kitty.conf").read_text())
        self.assertEqual((self.home / fonts.GTK[1]).read_text().split("[Other]")[1], "\nKey=1\n")
        self.assertIn("gtk-theme-name = keep", (self.home / fonts.GTK[1]).read_text())
        self.assertEqual(json.loads((self.home / fonts.DMS).read_text())["wallpaper"], "personal")
        snap, = (self.home / ".local/state/niriflow/backups").iterdir()
        subprocess.run([sys.executable, "-IB", "core/installer.py", "--restore", snap],
                       cwd=ROOT, env=self.env, capture_output=True, check=True)
        self.assertEqual((self.home / fonts.GTK[1]).read_text(), old)
        self.assertFalse((self.home / fonts.STATE).exists())
        self.assertFalse((self.home / fonts.FC).exists())

    def test_icons(self):
        for cfg in fonts.terminal_configs("JetBrains Mono", fonts.MONO_CJK, fonts.SYMBOLS, False):
            for cp in ("EFC5", "F487", "F489", "F4BC", "F08AE", "F418", "E73C"):
                self.assertIn("U+" + cp, cfg)
            self.assertNotIn("U+E0B", cfg)
        self.assertNotIn("-calt", fonts.terminal_configs("JetBrains Mono", fonts.MONO_CJK, "", True)[1])

    def test_kitty_fetch_assets(self):
        from modules.fonts import fetch_icons
        stage = self.home / "stage"
        dest = fonts.FILES + "/kitty-fetch"
        src = self.home / "source.ttf"
        src.touch()
        with patch.object(subprocess, "check_output", return_value=fonts.SYMBOLS), \
                patch.object(fetch_icons, "build", side_effect=ImportError("no fontTools")):
            self.assertEqual(fetch_icons.prepare(ROOT, stage, src, dest), "")
            self.assertFalse((stage / dest / ".managed").exists())
        private = self.home / dest
        private.mkdir(parents=True)
        (private / "other").write_text("personal")
        self.install("--font-profile", "modern", "--terminal", "kitty", ok=False)
        self.assertEqual((private / "other").read_text(), "personal")

    def test_fonttools_package(self):
        script = """
            source modules/fonts/select.sh
            python3() { [[ $* != *fontTools* ]]; }
            install_selected() { echo "$@"; }
            install_fonts
        """
        for distro, package in [("cachyos", "python-fonttools"), ("fedora", "python3-fonttools"),
                                ("debian", "python3-fonttools")]:
            for apps in ("kitty", "both", "ghostty"):
                env = dict(self.env, ID=distro, NIRIFLOW_FONTS="modern", NIRI_DMS_TERMINALS=apps)
                out = subprocess.check_output(["bash", "-ec", script], cwd=ROOT, env=env, text=True)
                self.assertEqual(package in out.split(), apps != "ghostty")

    def test_invalid_or_link(self):
        self.install("--font-profile", "../escape", ok=False)
        self.install("--font-profile", "keep", "--ligatures", "on", ok=False)
        self.install("--ligatures", "yes", ok=False)
        dst = self.home / fonts.FC
        dst.parent.mkdir(parents=True)
        dst.symlink_to(self.home / "private")
        self.install("--font-profile", "modern", ok=False)
        self.assertFalse((self.home / "private").exists())

    def test_interactive_and_packages(self):
        master, slave = pty.openpty()
        try:
            os.write(master, b"bad\n1\non\n")
            p = subprocess.run(["bash", "-ec", 'source modules/fonts/select.sh; select_fonts "" "" ""; '
                                'echo "$NIRIFLOW_FONTS $NIRIFLOW_LIGATURES"'], cwd=ROOT, env=self.env,
                               stdin=slave, text=True, capture_output=True, timeout=4, check=True)
            self.assertIn("modern on", p.stdout)
        finally:
            os.close(master)
            os.close(slave)
        script = 'source modules/fonts/select.sh; install_selected(){ echo "$@"; }; ' \
                 'select_fonts --fonts-only modern ""; install_fonts'
        (self.home / "bin/fc-list").write_text("#!/bin/sh\nexit 0\n")
        for distro, names in (("fedora", ("rsms-inter-fonts", "jetbrains-mono-fonts")),
                              ("cachyos", ("inter-font", "ttf-jetbrains-mono")),
                              ("ubuntu", ("fonts-inter", "fonts-jetbrains-mono"))):
            result = subprocess.check_output(["bash", "-ec", script], cwd=ROOT,
                                             env=dict(self.env, ID=distro), text=True)
            for name in names:
                self.assertIn(name, result.split())

    def test_preserve_newer_cachyos_niri(self):
        script = """
            set -eu
            source distros/packages.sh
            pacman() {
                if [[ $1 == -Q ]]; then echo "niri 26.12-1"
                else echo "niri 26.04-2.1"; fi
            }
            vercmp() { echo "$COMPARE"; }
            install_selected() { echo "$@"; }
            install_arch
        """
        for cmp_value, wanted in (("1", False), ("0", True), ("-1", True)):
            env = dict(self.env, ID="cachyos", COMPARE=cmp_value)
            result = subprocess.check_output(["bash", "-ec", script], cwd=ROOT, env=env, text=True)
            packages = result.splitlines()[-1].split()
            self.assertEqual("niri" in packages, wanted)
            self.assertIn("dux-shell", packages)

    def test_no_foreign_bus_writes(self):
        with patch.dict(os.environ, DBUS_SESSION_BUS_ADDRESS="unix:path=/tmp/not-used"):
            self.assertIsNone(fonts.desktop_values(self.home))


if __name__ == "__main__":
    unittest.main()
