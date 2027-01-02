"""No connection to the live desktop or X server."""
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core import backup
from modules.appearance import config, sync, x11


class Appearance(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.settings = {"cursorSettings": {"theme": "Example", "size": 32}}

    def test_mode_and_portable_theme(self):
        for adw, light, dark in ((True, "adw-gtk3", "adw-gtk3-dark"), (False, "Adwaita", "NiriFlow-dark")):
            for mode, theme in (({}, dark), ({"isLightMode": True}, light)):
                values = sync.preferences(self.settings, mode, adw)
                self.assertEqual(values["gtk-theme"], theme)
                self.assertEqual(values["color-scheme"], "default" if mode else "prefer-dark")
                self.assertEqual(values["cursor-size"], 32)
                self.assertEqual(values["cursor-theme"], "Example")

    def test_reject_bad_settings(self):
        for name in ("", "../bad", "bad\nXft.dpi: 10", ".", "a,b", None):
            self.settings["cursorSettings"]["theme"] = name
            with self.assertRaises(ValueError):
                sync.preferences(self.settings, {}, True)

    def test_cursor_ownership(self):
        links = sync.CursorLinks(self.home)
        for name in ("one", "two"):
            source = self.home / ".icons" / name / "cursors"
            source.mkdir(parents=True)
            (source / "left_ptr").touch()
            links.select(name)
            self.assertEqual((self.home / ".local/share/icons" / name).resolve(), source.parent)
            self.assertIn("Inherits=" + name, (self.home / ".icons/default/index.theme").read_text())
        self.assertFalse((self.home / ".local/share/icons/one").is_symlink())
        owned = self.home / ".icons/default/index.theme"
        owned.write_text("user edit")
        links.clear()
        links.select("one")
        self.assertEqual(owned.read_text(), "user edit")
        self.assertFalse((self.home / ".local/share/icons/default").exists())

    def test_scale_only(self):
        scale = {"Xft/DPI": 147456, "Gdk/WindowScalingFactor": 2, "Gdk/UnscaledDPI": 73728}
        packet = x11.pack(scale, 7)
        self.assertEqual(x11.scale_settings(packet), scale)
        for malformed in (packet[:10], packet[:-1], packet + b"x", x11.pack(
                scale | {"Net/ThemeName": "other"}, 1), x11.pack({"Xft/DPI": 98304}, 2)):
            self.assertIsNone(x11.scale_settings(malformed))
        data = x11.pack({"Gtk/CursorThemeName": "测试"}, 11)
        self.assertEqual(struct.unpack_from("<III", data), (0, 11, 1))
        self.assertEqual(len(data) % 4, 0)

    def test_resources(self):
        plain = b"Xft.dpi:\t144\n!Xcursor.theme: spare\nMyApp.color: red\n"
        old = plain + b" Xcursor.theme: old\nXcursor.size: 16\n"
        new = b"Xcursor.theme: new\nXcursor.size: 24\n"
        self.assertEqual(x11.merge_resources(old, new), plain + new)
        self.assertEqual(x11.merge_resources(plain + new, b""), plain)

    def test_deploy_and_restore(self):
        stage = self.home / "stage"
        targets = config.stage_files(ROOT, stage)
        self.assertTrue((stage / targets[-1]).is_file())
        with patch.object(backup, "HOME", self.home), patch.object(backup, "BACKUPS", self.home / "backups"):
            backup.deploy(stage, targets)
            original = next(backup.BACKUPS.iterdir())
            self.assertEqual(backup.backup_targets(original), targets)
            backup.deploy(original, targets)
            self.assertFalse(any(backup.exists(self.home / path) for path in targets))
        group = backup.PRE_STYLE_TARGETS + next(backup.terminals.variants()) + backup.XWAYLAND
        for names in (group, group + targets):
            backup.write(self.home / "manifest.json", dict.fromkeys(names, False))
            self.assertEqual(set(backup.backup_targets(self.home)), set(names))
        backup.write(self.home / "manifest.json", dict.fromkeys(group + targets[:-1], False))
        with self.assertRaises(ValueError):
            backup.backup_targets(self.home)


if __name__ == "__main__":
    unittest.main()
