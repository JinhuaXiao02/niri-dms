"""File safety and compensation tests. No live service or personal configuration."""
from pathlib import Path
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import backup, manager, ownership, removal, update_center
from modules.rdp import integration as rdp


class Removal(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.home = Path(t.name)
        for mod in (backup, manager, rdp):
            self.enterContext(patch.object(mod, "HOME", self.home))
        self.enterContext(patch.object(backup, "BACKUPS", self.home / "backups"))
        self.enterContext(patch.object(backup, "BACKUP_ROOTS", (self.home / "backups",)))
        self.enterContext(patch.object(update_center, "STATE", self.home / "update"))
        self.enterContext(patch.object(removal, "require_idle"))
        self.enterContext(patch.object(removal, "reload_units"))
        self.enterContext(patch.object(removal, "validate_layout"))
        self.enterContext(patch.object(removal, "safe_service"))
        self.enterContext(patch.dict(os.environ, {}, clear=True))

    def deploy(self, name, data):
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp)
            rdp.write(stage / name, data)
            backup.deploy(stage, (name,), managed=True)

    def test_unmanaged_user(self):
        rdp.write(self.home / backup.terminals.NIRI, "manual")
        rdp.write(self.home / backup.fonts.DMS, "{}")
        self.assertEqual(removal.run(yes=True), 0)
        self.assertFalse(removal.pointer().exists())
        self.assertEqual((self.home / backup.terminals.NIRI).read_text(), "manual")

    def test_error_after_deployment_rolls_back(self):
        name = backup.DMS_UNIT
        self.deploy(name, "[Unit]")
        removal.reload_units.side_effect = [OSError("test failure"), None]
        with self.assertRaises(OSError):
            removal.run(yes=True)
        self.assertTrue((self.home / name).exists())
        self.assertTrue(ownership.load())
        self.assertFalse(removal.pointer().exists())

    def test_symlink_parent_is_rejected(self):
        name = backup.DMS_UNIT
        self.deploy(name, "unit")
        dest = self.home / name
        original = self.home / "other"
        dest.parent.rename(original)
        dest.parent.symlink_to(original)
        with self.assertRaises(ValueError):
            removal.run(yes=True)
        self.assertEqual(dest.read_text(), "unit")

    def test_missing_original_is_rejected(self):
        name = backup.DMS_UNIT
        rdp.write(self.home / name, "original")
        self.deploy(name, "installed")
        (backup.BACKUPS / ownership.load()[name]["snapshot"] / name).unlink()
        with self.assertRaises(ValueError):
            removal.run(yes=True)
        self.assertEqual((self.home / name).read_text(), "installed")

    def test_original_restored_and_undo_repeat(self):
        name = backup.DMS_UNIT
        rdp.write(self.home / name, "original")
        self.deploy(name, "first")
        self.deploy(name, "second")
        removal.run(yes=True)
        self.assertEqual((self.home / name).read_text(), "original")
        removal.run(yes=True, undo=True)
        self.assertEqual((self.home / name).read_text(), "second")
        removal.run(yes=True)
        self.assertEqual((self.home / name).read_text(), "original")

    def test_legacy_remote_and_vmware(self):
        files = {
            rdp.LIB + "/.managed": "",
            rdp.LIB + "/dpms-session": "launcher",
            rdp.DPMS: rdp.DPMS_UNIT,
            rdp.UNIT: f"%h/{rdp.LIB}/privacy.py worker",
            ownership.VM_UNIT: "# Managed by niri-dms/vmware",
            ownership.VM_DIR + "/start.sh": "start",
        }
        for name, content in files.items():
            rdp.write(self.home / name, content)
        private = self.home / ".config/lamco-rdp-server/config.toml"
        rdp.write(private, "test data")
        removal.run(yes=True)
        self.assertTrue(private.exists())
        self.assertTrue(all(not (self.home / name).exists() for name in files))
        removal.run(yes=True, undo=True)
        self.assertTrue(all((self.home / name).exists() for name in files))

    def test_desktop_recommendations(self):
        with patch.object(manager, "manager", return_value=""), patch.object(manager, "output", return_value=""):
            self.assertIn(manager.tr("Install the desktop and check graphical login"), manager.info()["advice"])
            for desktop in ("KDE", "GNOME"):
                with patch.dict(os.environ, {"XDG_CURRENT_DESKTOP":desktop}):
                    self.assertEqual(manager.info()["advice"], manager.tr("Install alongside the existing desktop"))
            rdp.write(self.home / backup.terminals.NIRI, "custom")
            self.assertEqual(manager.info()["state"], manager.tr("Existing desktop settings"))


if __name__ == "__main__":
    unittest.main()
