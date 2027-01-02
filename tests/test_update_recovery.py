"""Disposable real Git repositories, temporary HOME, no active desktop or network."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core import backup, plugins, update_center as center, update_health as health, update_undo as undo
from modules.rdp import integration as rdp


class Recovery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.repo = self.home / "niriflow"
        self.repo.mkdir()
        self.state = self.home / "state"
        self.backups = self.home / "backups"
        for mod in (backup, rdp, center):
            self.enterContext(patch.object(mod, "HOME", self.home))
        self.enterContext(patch.object(center, "ROOT", self.repo))
        self.enterContext(patch.object(backup, "BACKUPS", self.backups))
        self.enterContext(patch.object(center, "STATE", self.state))
        self.git = center.git
        self.git("init", "-b", "main")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@localhost")
        self.mark = self.repo / "version"
        self.commit("one")
        self.plan = {"sync": True, "guard": True}
        self.pins = self.home / plugins.LOCK
        rdp.write(self.pins, "old")
        self.key = self.home / rdp.KEY
        self.refresh = self.enterContext(patch.object(rdp, "refresh"))

    def commit(self, value):
        self.mark.write_text(value)
        self.git("add", "version")
        self.git("commit", "-qm", value)

    def change(self):
        with undo.capture(self.state, self.git, self.plan):
            self.commit("two")
            self.pins.write_text("new")
            rdp.write(self.key, "// NiriFlow RDP\n")

    def test_undo_and_update_again(self):
        self.change()
        head = self.git("rev-parse", "HEAD")
        plan = undo.review(self.state, self.git)
        self.assertEqual(len(plan["actions"]), 3)
        personal = self.home / ".config/dms/settings.json"
        personal.write_text("personal")
        undo.restore(self.state, self.git, plan)
        self.assertEqual(self.mark.read_text(), "one")
        self.assertEqual(self.pins.read_text(), "old")
        self.assertFalse(self.key.exists())
        self.assertEqual(personal.read_text(), "personal")
        self.assertEqual(self.git("branch", "--show-current"), "main")
        self.git("merge", "--ff-only", head)
        self.assertEqual(self.mark.read_text(), "two")
        with self.assertRaises(ValueError):
            undo.review(self.state, self.git)

    def test_partial_success(self):
        with self.assertRaises(RuntimeError):
            with undo.capture(self.state, self.git, self.plan):
                self.pins.write_text("partial")
                raise RuntimeError()
        plan = undo.review(self.state, self.git)
        self.assertEqual(plan["actions"], [undo.tr("DMS plugins")])
        undo.restore(self.state, self.git, plan)
        self.assertEqual(self.pins.read_text(), "old")

    def test_refuse_later_changes(self):
        self.change()
        plan = undo.review(self.state, self.git)
        self.pins.write_text("user")
        with self.assertRaises(ValueError):
            undo.restore(self.state, self.git, plan)
        self.assertEqual(self.mark.read_text(), "two")
        self.assertEqual(self.pins.read_text(), "user")

    def test_tamper(self):
        self.change()
        folder = self.backups / backup.read(self.state / "undo.json")["snapshot"]
        (folder / plugins.LOCK).write_text("modified")
        with self.assertRaises(ValueError):
            undo.review(self.state, self.git)

    def test_failed_reload_restores_project_and_files(self):
        self.change()
        self.refresh.side_effect = [OSError("test"), None]
        with self.assertRaises(OSError):
            undo.restore(self.state, self.git, undo.review(self.state, self.git))
        self.assertEqual(self.mark.read_text(), "two")
        self.assertEqual(self.pins.read_text(), "new")
        self.assertTrue(self.key.is_file())
        undo.review(self.state, self.git)

    def test_stock_only_changes_managed_startup(self):
        rdp.write(self.home / rdp.DPMS, rdp.DPMS_UNIT)
        rdp.write(self.home / rdp.DROP, "existing listener")
        rdp.write(self.home / rdp.REFRESH_UNIT, "%h/" + rdp.LIB + "/display_refresh.py")
        link = self.home / rdp.REFRESH_LINK
        link.parent.mkdir()
        link.symlink_to("../" + rdp.REFRESH)
        with patch.object(undo, "validate_stock"):
            undo.stock(undo.stock_plan())
        self.assertFalse((self.home / rdp.DPMS).exists())
        self.assertFalse(link.is_symlink())
        self.assertEqual((self.home / rdp.DROP).read_text(), "existing listener")
        self.refresh.assert_called_once()

    def test_recheck_before_rollback(self):
        with patch.object(rdp, "idle", side_effect=ValueError("connected")), patch.object(undo, "restore") as restore:
            with self.assertRaises(ValueError):
                center.apply(dict(kind="rollback", current={"guard": True}, plan={"actions": ["update"]}), None)
            restore.assert_not_called()

    def test_compatibility_is_pair_specific(self):
        info = dict(niri="26.12", dms="2.2.1", lamco="1.4.6", dpms="active")
        rows = health.rows(info, dict(niri="27.01", dms="2.2.2"))
        self.assertEqual([x["ok"] for x in rows], [False, True, True])
        self.assertEqual(rows[2]["latest"], "—")
        info.update(dms="9.0.0", lamco="1.5.0")
        self.assertFalse(any(r["ok"] for r in health.rows(info, {})))

    def test_check_does_not_install(self):
        self.state.mkdir()
        with patch.object(health.shutil, "which", return_value="tool"), patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as invoke:
            health.test_builds(self.state, lambda _: None, health.patch_checks.fingerprint())
        self.assertEqual([c.args[0][-1] for c in invoke.call_args_list], ["niri", "lamco"])
        self.assertTrue(all(c.args[0][-2].endswith("patch_checks.py") for c in invoke.call_args_list))
        with patch.object(health.patch_checks, "fingerprint", return_value="changed"):
            info = dict(niri="26.12", dms="2.2.1", lamco="", project="abc")
            self.assertFalse(health.report(info, self.state)["builds"])

    def test_last_result_is_bound_to_commit(self):
        self.enterContext(patch.object(health.adaptation, "request", side_effect=OSError()))
        with patch.object(health, "urlopen", side_effect=OSError()), patch.object(
            health.compatibility, "release_version", side_effect=OSError()
        ):
            info = dict(niri="26.12", dms="2.2.1", lamco="", project="e"*40)
            result = health.report(info, self.state, True)
            self.assertFalse(result["ci"])
            self.assertEqual(result["rows"][0]["latest"], "—")
            self.assertFalse(health.report(dict(info, project="other"), self.state)["time"])


if __name__ == "__main__":
    unittest.main()
