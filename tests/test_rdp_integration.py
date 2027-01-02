"""Offline RDP integration tests. No session, package manager, or user files."""

import argparse
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core import backup, plugins, resources
from modules.rdp import integration as rdp


class Module(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.backups = self.home / "backups"
        self.state = self.home / "state"
        self.state.mkdir()
        for obj, name, value in (
            (rdp, "HOME", self.home),
            (backup, "HOME", self.home),
            (rdp, "BACKUPS", self.backups),
            (backup, "BACKUPS", self.backups),
            (rdp, "STATE", self.state),
        ):
            mock = patch.object(obj, name, value)
            mock.start()
            self.addCleanup(mock.stop)
        self.args = argparse.Namespace(backend="keep", distro="fedora", explicit=True)

    def test_menu_and_tty_default(self):
        cmd = 'source core/console.sh; source modules/rdp/select.sh; select_rdp_backend; echo "$rdp_backend"'
        self.assertEqual(
            subprocess.check_output(
                ["bash", "-c", cmd], cwd=ROOT, stdin=subprocess.DEVNULL, text=True
            ).strip(),
            "keep",
        )
        for args in (
            ["--rdp-backend", "bad"],
            ["--check", "--rdp-backend", "biri"],
            ["--lamco-only", "--rdp-backend", "niri", "--rdp-backend", "keep"],
        ):
            self.assertEqual(
                subprocess.run(["./install.sh", *args], cwd=ROOT, capture_output=True).returncode, 2
            )

    def test_pins(self):
        cat = resources.catalog()
        pin = plugins.revision(backup.read(ROOT / plugins.LOCK))
        for name in (*rdp.HELPERS, rdp.GUARD):
            self.assertTrue(cat["rdp/" + name].url.endswith(f"{pin}/remoteDesktop/{name}"))
        for name in ("cursor", "desktop"):
            self.assertIn(pin, cat[f"tools/lamco-{name}.py"].url)
        self.assertEqual(len([a for a in cat.values() if a.group == "biri"]), 3)

    def test_cache_never_hides_source_edits(self):
        for row, dirty in [
            ("?? remoteDesktop/__pycache__/privacy.cpython-314.pyc", False),
            (" M remoteDesktop/privacy.py", True),
            ("?? remoteDesktop/__pycache__/source.py", True),
        ]:
            with patch.object(plugins, "git", return_value=row):
                self.assertEqual(plugins.dirty(self.home), dirty)

    def test_refuse_custom_override(self):
        rdp.write(self.home / rdp.OVERRIDE, "local customization")
        with self.assertRaises(ValueError):
            rdp.check_ownership()

    def test_refuse_foreign_link(self):
        unit = self.home / rdp.WANTS
        unit.parent.mkdir(parents=True)
        unit.symlink_to("/dev/null")
        with self.assertRaises(ValueError):
            rdp.check_ownership()

    def test_busy_refuses_rollback(self):
        with patch.object(rdp, "ctl", return_value="active"), patch.object(
            subprocess, "check_output", return_value="u 1"
        ):
            with self.assertRaises(ValueError):
                rdp.idle()

    def test_restore_and_repeat(self):
        def stage(folder, *_):
            rdp.write(folder / rdp.UNIT, "guard")
            return [rdp.UNIT] if not (self.home / rdp.UNIT).exists() else []

        with patch.object(rdp, "stage_files", side_effect=stage), patch.object(rdp, "idle"), patch.object(
            rdp, "refresh"
        ), patch.object(subprocess, "run"):
            rdp.install(self.args)
            last = (self.state / "last").read_text()
            rdp.install(self.args)
            self.assertEqual(last, (self.state / "last").read_text())
            f = self.home / rdp.UNIT
            f.write_text("custom")
            with self.assertRaises(ValueError):
                rdp.rollback()
            self.assertEqual(f.read_text(), "custom")
            f.write_text("guard")
            rdp.rollback()
            self.assertFalse(f.exists())
            self.assertFalse((self.state / "last").exists())

    def test_failed_build_restores_binary(self):
        binary = self.home / rdp.BASE / "lamco-rdp-server"
        rdp.write(binary, "old")

        def failure(*args, **kwargs):
            binary.write_text("new")
            raise subprocess.CalledProcessError(1, "build")

        with patch.object(rdp, "stage_files", return_value=[]), patch.object(rdp, "idle"), patch.object(
            rdp, "refresh"
        ), patch.object(subprocess, "run", side_effect=failure):
            with self.assertRaises(subprocess.CalledProcessError):
                rdp.install(self.args)
            self.assertEqual(binary.read_text(), "old")


if __name__ == "__main__":
    unittest.main()
