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
from modules.rdp.dpms import display_refresh as display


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

    def test_patch_requires_matching_base(self):
        cfg = self.home / ".config/niri/config.kdl"
        rdp.write(cfg, "")
        with patch.object(rdp, "ctl", return_value="path=niri ;"), patch.object(
            subprocess, "check_output", return_value="niri 27.01"
        ), self.assertRaisesRegex(ValueError, "26.12"):
            rdp.stage_dpms(self.home / "temp", cfg, "", [])

    def test_patch_install_and_restore(self):
        cfg = self.home / ".config/niri/config.kdl"
        rdp.write(cfg, rdp.HOOK)
        rdp.write(self.home / rdp.OVERRIDE, rdp.BIRI)
        self.args.backend = "dpms"

        def fake_build(stage, lib):
            for target in rdp.DPMS_BINARY:
                rdp.write(stage / target, "test")

        def fetch(name, dest, local):
            dest.write_text(f"%h/{rdp.LIB}/privacy.py worker")

        with patch.object(rdp, "ctl", return_value=""), patch.object(
            rdp.build, "compile_binary", side_effect=fake_build
        ), patch.object(resources, "fetch", side_effect=fetch), patch.object(
            subprocess, "check_output", return_value=rdp.build.VERSION
        ), patch.object(subprocess, "run"), patch.object(rdp, "idle"):
            rdp.install(self.args)
            self.assertTrue((self.home / rdp.DPMS).exists())
            self.assertFalse((self.home / rdp.OVERRIDE).exists())
            self.assertEqual((self.home / rdp.REFRESH_LINK).resolve(), self.home / rdp.REFRESH_UNIT)
            rdp.rollback()
            self.assertFalse((self.home / rdp.DPMS).exists())
            self.assertFalse((self.home / rdp.REFRESH_LINK).is_symlink())
            self.assertEqual((self.home / rdp.OVERRIDE).read_text(), rdp.BIRI)

    def test_refresh_needs_removed_source_and_new_connector(self):
        log = "DMS capture: tracking connector, node_id: 42, name: eDP-1, generation: 1"
        self.assertFalse(display.stale(log, "HDMI-A-2"))
        log += "\nDMS capture: output removed, blocking stale frames and input, node: 42, global: 8"
        self.assertTrue(display.stale(log, "HDMI-A-2"))
        self.assertFalse(display.stale(log, "eDP-1"))
        with patch.object(display, "service", return_value=(1, "abc")), patch.object(
            display, "outputs", return_value={"HDMI-A-2", "eDP-1"}
        ):
            self.assertIsNone(display.candidate())

    def test_refresh_rechecks_busy_and_deduplicates(self):
        job = display.Refresh()
        who = (1, "abc")
        with patch.object(display, "candidate", return_value=(who, "HDMI-A-2")), patch.object(
            display, "idle", side_effect=[True, False, True, True]
        ), patch.object(display, "service", return_value=who), patch.object(
            display.time, "sleep"
        ), patch.object(display, "restart") as restart:
            self.assertEqual(job.check(), 2)
            restart.assert_not_called()
            job.check()
            job.check()
            restart.assert_called_once()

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
