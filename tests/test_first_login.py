"""No live home, D-Bus or graphics devices are used by these tests."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core import backup, first_login as defaults
from modules.vmware import graphics
from modules.fcitx5 import config as fcitx


class FirstLogin(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.system = Path(temp.name)
        self.home = self.system / "home"
        self.home.mkdir()
        self.stage = self.system / "stage"
        for f in ("etc/fedora-release", "usr/share/fcitx5/inputmethod/rime.conf",
                  "usr/share/rime-data/luna_pinyin_simp.schema.yaml",
                  "usr/share/rime-data/luna_pinyin.schema.yaml"):
            dest = self.system / f
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.touch()
        (self.system / "etc/locale.conf").write_text('LANG="zh_CN.UTF-8"\n')

    def prepare(self):
        return defaults.stage_defaults(ROOT, self.home, self.stage, self.system)

    def test_zh_defaults(self):
        self.assertEqual(set(self.prepare()), set(defaults.TARGETS) - {
            fcitx.KEYPAD_FILES["rime_ice"], fcitx.CLASSIC, fcitx.FALLBACK})
        for schema in ("luna_pinyin_simp", "luna_pinyin"):
            text = (self.stage / fcitx.KEYPAD_FILES[schema]).read_text()
            self.assertEqual(text, 'patch:\n  "editor/bindings/KP_Enter": commit_raw_input\n')
        self.assertIn("LANG=zh_CN.UTF-8", (self.stage / defaults.LOCALE).read_text())
        self.assertIn("Name=rime", (self.stage / fcitx.PROFILE).read_text())
        self.assertIn("Control+Shift+space", (self.stage / fcitx.HOTKEYS).read_text())
        self.assertNotIn("Control+space", (self.stage / fcitx.HOTKEYS).read_text())
        self.assertIn("luna_pinyin_simp", (self.stage / fcitx.SCHEMA).read_text())

    def test_private_choices(self):
        profile = self.home / fcitx.PROFILE
        profile.parent.mkdir(parents=True)
        profile.write_text("user configuration")
        (self.home / ".i18n").write_text("LANG=fr_FR.UTF-8\n")
        self.assertEqual(self.prepare(), (defaults.COMMAND,))
        self.assertEqual(profile.read_text(), "user configuration")

    def test_no_rime_or_managed_command(self):
        (self.system / "usr/share/fcitx5/inputmethod/rime.conf").unlink()
        command = self.home / defaults.COMMAND
        command.parent.mkdir(parents=True)
        command.symlink_to("other")
        self.assertEqual(self.prepare(), (defaults.LOCALE,))

    def test_restore_variants(self):
        for group in (backup.PRE_STYLE_TARGETS + next(backup.terminals.variants()),
                      backup.PRE_STYLE_TARGETS + next(backup.terminals.variants()) + backup.XWAYLAND):
            targets = group + defaults.TARGETS
            backup.write(self.home / "manifest.json", dict.fromkeys(targets, False))
            self.assertEqual(set(backup.backup_targets(self.home)), set(targets))
            backup.write(self.home / "manifest.json", dict.fromkeys(targets + (".bashrc",), False))
            with self.assertRaises(ValueError):
                backup.backup_targets(self.home)

    def test_existing_rime_ice_and_repeat(self):
        profile = self.home / fcitx.PROFILE
        profile.parent.mkdir(parents=True)
        profile.write_text("[Groups/0/Items/1]\nName=rime\n")
        rime = self.home / fcitx.RIME_DIR
        rime.mkdir(parents=True)
        (rime / "rime_ice.schema.yaml").touch()
        custom = rime / "luna_pinyin_simp.custom.yaml"
        original = 'patch:\n  "editor/bindings/KP_Enter": confirm\n'
        custom.write_text(original)
        link = rime / "luna_pinyin.custom.yaml"
        link.symlink_to(self.home / "missing")
        ice = fcitx.KEYPAD_FILES["rime_ice"]
        created = self.prepare()
        self.assertEqual(created, (defaults.COMMAND, defaults.LOCALE, fcitx.SCHEMA, ice))
        self.assertEqual((self.stage / ice).read_text(), fcitx.KEYPAD_PATCH)
        self.assertEqual(custom.read_text(), original)
        self.assertTrue(link.is_symlink())
        for name in created:
            (self.home / name).parent.mkdir(parents=True, exist_ok=True)
            (self.stage / name).rename(self.home / name)
        self.assertEqual(self.prepare(), ())

    def test_group_name_is_not_an_engine(self):
        profile = self.home / fcitx.PROFILE
        profile.parent.mkdir(parents=True)
        profile.write_text("[Groups/0]\nName=rime\n[Groups/0/Items/0]\nName=keyboard-us\n")
        self.assertEqual(self.prepare(), (defaults.COMMAND, defaults.LOCALE))

    def test_command_only_and_external_rime(self):
        self.assertEqual(defaults.stage_defaults(ROOT, self.home, self.stage, self.system,
                                                 command_only=True), (defaults.COMMAND,))
        (self.stage / defaults.COMMAND).unlink()
        rime = self.home / fcitx.RIME_DIR
        rime.parent.mkdir(parents=True)
        rime.symlink_to(self.system / "usr/share/rime-data")
        self.assertEqual(self.prepare(), (defaults.COMMAND, defaults.LOCALE, fcitx.PROFILE, fcitx.HOTKEYS))
        self.assertFalse(list(rime.glob("*.custom.yaml")))

    def test_older_snapshot_without_keypad_files(self):
        group = backup.PRE_STYLE_TARGETS + next(backup.terminals.variants())
        targets = group + (defaults.COMMAND, fcitx.PROFILE, fcitx.HOTKEYS, fcitx.SCHEMA)
        backup.write(self.home / "manifest.json", dict.fromkeys(targets, False))
        self.assertEqual(set(backup.backup_targets(self.home)), set(targets))
        bad = targets + (fcitx.RIME_DIR + "/other.custom.yaml",)
        backup.write(self.home / "manifest.json", dict.fromkeys(bad, False))
        with self.assertRaises(ValueError):
            backup.backup_targets(self.home)

    def add_classic(self):
        for path in ("usr/share/fcitx5/addon/classicui.conf", "usr/share/fcitx5/themes/default/theme.conf"):
            f = self.system / path
            f.parent.mkdir(parents=True, exist_ok=True)
            f.touch()

    def test_dms_candidates_and_native_fallback(self):
        self.add_classic()
        targets = self.prepare()
        self.assertIn(fcitx.CLASSIC, targets)
        self.assertIn(fcitx.FALLBACK, targets)
        self.assertIn("menu/page_size: 7", (self.stage / fcitx.SCHEMA).read_text())
        options = (self.stage / fcitx.CLASSIC).read_text().splitlines()
        for line in ("Vertical Candidate List=False", "Font=Noto Sans CJK SC 11",
                     "MenuFont=Noto Sans CJK SC 10", "TrayFont=Noto Sans CJK SC 10",
                     "Theme=dms", "DarkTheme=dms", "UseDarkTheme=True", "UseAccentColor=False"):
            self.assertIn(line, options)
        self.assertEqual((self.stage / fcitx.FALLBACK).resolve(),
                         self.system / "usr/share/fcitx5/themes/default")
        self.assertFalse((self.stage / ".local/share/fcitx5/themes/dms").exists())
        self.assertIn("fcitx5-fallback", (ROOT / fcitx.NIRI).read_text())

    def test_keep_personal_panel_and_rime(self):
        self.add_classic()
        personal = {fcitx.CLASSIC: "Theme=custom\nVertical Candidate List=True\n",
                    fcitx.SCHEMA: "patch:\n  menu/page_size: 9\n"}
        for key, value in personal.items():
            path = self.home / key
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(value)
        targets = self.prepare()
        self.assertNotIn(fcitx.FALLBACK, targets)
        for key, value in personal.items():
            self.assertNotIn(key, targets)
            self.assertEqual((self.home / key).read_text(), value)

    def test_external_classic_ui_and_missing_rime(self):
        self.add_classic()
        (self.system / "usr/share/fcitx5/inputmethod/rime.conf").unlink()
        classic = self.home / fcitx.CLASSIC
        classic.parent.mkdir(parents=True)
        classic.symlink_to(self.system / "external")
        self.assertFalse(fcitx.stage_defaults(self.home, self.stage, self.system))
        self.assertFalse((self.system / "external").exists())
        classic.unlink()
        targets = fcitx.stage_defaults(self.home, self.stage, self.system)
        self.assertEqual(targets, (fcitx.CLASSIC, fcitx.FALLBACK))

    def test_legacy_startup_and_standalone_restore(self):
        self.add_classic()
        niri = self.home / fcitx.NIRI
        niri.parent.mkdir(parents=True)
        niri.write_text(fcitx.OLD_START)
        self.assertEqual(fcitx.upgrade_startup(ROOT, self.home, self.stage), ())
        niri.write_text('spawn-sh-at-startup "exec ~/.local/bin/niriflow-session"\n'
                        + fcitx.OLD_START + "\n// personal\n")
        targets = fcitx.stage_defaults(self.home, self.stage, self.system)
        with patch.object(fcitx.subprocess, "run") as validate:
            targets += fcitx.upgrade_startup(ROOT, self.home, self.stage)
        validate.assert_called_once()
        result = (self.stage / fcitx.NIRI).read_text()
        self.assertIn("// personal", result)
        self.assertIn("fcitx5-fallback", result)
        self.assertNotIn(fcitx.OLD_START, result)
        snap = self.system / "snapshot"
        snap.mkdir()
        backup.write(snap / "manifest.json", dict.fromkeys(targets, False))
        self.assertEqual(set(backup.backup_targets(snap)), set(targets))
        backup.write(snap / "manifest.json", {fcitx.CLASSIC: False, ".bashrc": False})
        with self.assertRaises(ValueError):
            backup.backup_targets(snap)

    def test_vmware_probe(self):
        node = self.system / "renderD128/device"
        node.mkdir(parents=True)
        (node / "driver").symlink_to("vmwgfx")
        for result, code in ((True, 0), (False, 1)):
            with patch.object(graphics, "has_3d", return_value=result):
                self.assertEqual(graphics.check(self.system), code)
        with patch.object(graphics, "has_3d", side_effect=PermissionError):
            self.assertEqual(graphics.check(self.system), 2)


if __name__ == "__main__":
    unittest.main()
