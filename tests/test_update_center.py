"""Local-only tests for the DMS update center. No real sudo or remote connection."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core import update_center as center, backup, plugins, compatibility
from modules.rdp import integration as rdp


class UpdateCenter(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        for mod, name, value in [
            (center, "HOME", self.home),
            (rdp, "HOME", self.home),
            (center, "STATE", self.home / "state"),
        ]:
            mock = patch.object(mod, name, value)
            mock.start()
            self.addCleanup(mock.stop)
        self.info = dict(
            project="a" * 40,
            plugins="b" * 40,
            guard=False,
            biri="",
            niri="26.12",
            dms="2.2.1",
            distro="cachyos",
        )
        self.policy = compatibility.matrix()
        self.catalog = backup.read(ROOT / "compatibility/downloads.json")

    def test_no_opt_in(self):
        self.assertEqual(center.remote_plan(self.info, self.policy, self.catalog), (False, False))
        self.info["guard"] = True
        self.assertEqual(center.remote_plan(self.info, self.policy, self.catalog), (True, False))

    def test_arch_scope_and_incompatible_candidate(self):
        with patch.object(compatibility, "candidates", return_value=["26.12", "2.2.2"]):
            plan = center.system_plan(self.info)
            self.assertTrue(plan["whole"])
            self.assertEqual(plan["commands"], ["pacman -Syu"])
        with patch.object(compatibility, "candidates", return_value=["27.03", "2.2.1"]):
            with self.assertRaises(ValueError):
                center.system_plan(self.info)

    def test_unverified_lamco_candidate_stops_full_system_update(self):
        self.enterContext(patch.object(shutil, "which", return_value="checkupdates"))
        self.info["guard"] = True
        with patch.object(compatibility, "query", return_value="lamco-rdp-server 1.4.6-1 -> 1.5.0-1"):
            with self.assertRaisesRegex(ValueError, "Lamco"):
                center.system_plan(self.info)

    def test_arch_no_updates_and_changed_transaction(self):
        with patch.object(compatibility, "query", return_value="") as query, patch.object(
            shutil, "which", return_value="checkupdates"
        ):
            self.assertFalse(center.system_plan(self.info)["actions"])
            query.return_value = "linux 1 -> 2"
            plan = center.system_plan(self.info)
            self.assertEqual(plan["count"], 1)
            self.assertTrue(plan["whole"] and plan["actions"])
            query.return_value = "linux 1 -> 3"
            self.assertNotEqual(plan["packageSet"], center.system_plan(self.info)["packageSet"])

    def test_system_is_separate(self):
        self.info["distro"] = "fedora"
        with patch.object(compatibility, "candidates", return_value=["26.12", "2.2.2"]):
            plan = center.system_plan(self.info)
        with patch.object(center, "notify"), patch.object(subprocess, "run") as run:
            center.apply(dict(kind="system", current=self.info, plan=plan), None)
            run.assert_called_once()
            self.assertEqual(run.call_args.args[0], [ROOT / "update.sh", "--channel", "stable"])

    def test_no_system_or_unselected_component(self):
        plan = dict(
            actions=["DMS 插件"],
            target=self.info["project"],
            plugins=self.info["plugins"],
            sync=True,
            guard=False,
            biri=False,
        )
        with patch.object(center, "notify"), patch.object(center, "git", return_value=""), patch.object(
            center, "checkout", return_value=plan["target"]
        ), patch.object(plugins, "verify", return_value=plan["plugins"]), patch.object(
            subprocess, "run"
        ) as run:
            center.apply(dict(kind="project", current=self.info, plan=plan), None)
            run.assert_called_once()
            self.assertEqual(run.call_args.args[0], [ROOT / "install.sh", "--plugins-only"])
            self.assertEqual(run.call_args.kwargs["env"]["NIRIFLOW_UI_UPDATE"], "1")

    def test_busy_before_fast_forward(self):
        self.info["guard"] = True
        with patch.object(rdp, "idle", side_effect=ValueError("busy")), patch.object(center, "git") as git:
            with self.assertRaises(ValueError):
                center.apply(dict(kind="project", current=self.info, plan=dict(actions=["project"])), None)
            git.assert_not_called()

    def test_changed_token(self):
        with patch.object(center, "review", return_value={"token": "b" * 64}), patch.object(
            center, "apply"
        ) as apply:
            with self.assertRaises(ValueError):
                center.execute("project", "a" * 64)
            apply.assert_not_called()
            self.assertRegex(center.saved()["error"], "变化|changed")

    def test_double_click_and_aborted_launch(self):
        with patch.object(subprocess, "Popen") as launch:
            center.start("project", "a" * 64)
            with self.assertRaises(ValueError):
                center.start("project", "a" * 64)
            launch.assert_called_once()
            self.assertFalse(launch.call_args.kwargs.get("shell", False))
        center.save(busy=True, message="interrupted")
        self.assertFalse(center.progress()["busy"])
        with center.exclusive():
            self.assertTrue(center.progress()["busy"])
            with self.assertRaises(ValueError):
                center.start("system", "a" * 64)

    def test_disallow_arbitrary_action(self):
        with patch.object(subprocess, "Popen") as launch:
            for kind, token in [("command", "a" * 64), ("project", "run"), ("system", "")]:
                with self.assertRaises(ValueError):
                    center.start(kind, token)
            launch.assert_not_called()

    def test_biri_update_goes_into_other_slot(self):
        lib = self.home / rdp.LIB
        lib.mkdir(parents=True)
        (lib / "niri").write_text("old")
        stage = self.home / "stage"
        (stage / rdp.LIB).mkdir(parents=True)

        def extract(_, target, *args):
            (target / "niri").write_text("new")

        with patch.object(rdp, "extract_biri", side_effect=extract), patch.object(
            rdp.resources, "valid", side_effect=lambda f, h: f.read_text() == "new"
        ), patch.object(subprocess, "check_output", return_value="niri 26.12 (5812d9e)"):
            binary, changes = rdp.select_binary(stage, "fedora", True)
            self.assertEqual(binary.name, "niri.alt")
            self.assertEqual((lib / "niri").read_text(), "old")
            self.assertEqual(rdp.selection(stage), "niri.alt")
            self.assertNotIn(rdp.LIB + "/niri", changes)
            (lib / "niri.alt").write_text("old2")
            (lib / ".alternate").touch()
            shutil.rmtree(stage / rdp.LIB)
            (stage / rdp.LIB).mkdir()
            binary, changes = rdp.select_binary(stage, "fedora", True)
            self.assertEqual(binary.name, "niri")
            self.assertEqual((lib / "niri.alt").read_text(), "old2")
            self.assertEqual(rdp.selection(stage), "niri")

    def test_backup_before_updater(self):
        data = self.home / "legacy"
        data.mkdir()
        for group in (plugins.TARGETS, backup.UPDATE_TARGETS):
            old = tuple(x for x in group if x not in plugins.CENTER_TARGETS)
            backup.write(data / "manifest.json", dict.fromkeys(old, False))
            self.assertEqual(backup.backup_targets(data), old)


if __name__ == "__main__":
    unittest.main()
