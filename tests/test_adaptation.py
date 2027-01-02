"""Offline cases for upstream probe provenance, output classification and conflicts."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from core import adaptation as a, update_health
import probe_niri as probe


class Upstream(unittest.TestCase):
    def setUp(self):
        self.sha = "a" * 40
        self.run_info = dict(id=72, head_branch="main", head_sha=self.sha, event="schedule",
                             status="completed", conclusion="success", path=a.FLOW,
                             run_attempt=2, updated_at="2027-01-01T12:05:00Z")
        self.job = dict(head_sha=self.sha, name="Niri v27.01 @ " + "b"*40, conclusion="success",
                        steps=[dict(name=k, conclusion="success") for k in a.STEPS])

    def fetch(self):
        with patch.object(a, "request", side_effect=[
                {"workflow_runs": [self.run_info]}, {"jobs": [self.job]}]) as req:
            result = a.fetch(self.sha)
            if req.call_count == 2:
                self.assertEqual(req.call_args.args[0], "runs/72/attempts/2/jobs")
            return result

    def test_candidates_never_approve_an_upgrade(self):
        result = self.fetch()
        self.assertEqual(result["revision"], "bbbbbbb")
        latest = dict(niri="27.01", adaptation=result)
        self.assertEqual(a.status(latest)["state"], "candidate")
        info = dict(niri="26.12", dms="2.2.2", lamco="1.4.6", dpms="active")
        self.assertFalse(update_health.rows(info, latest)[0]["ok"])
        self.assertEqual(a.status(dict(latest, niri="27.02"))["state"], "outdated")
        self.assertEqual(a.status(dict(latest, niri=""))["state"], "unconfirmed")
        self.job["name"] = "Niri v26.12 @ " + "c"*40
        self.assertEqual(a.status(dict(niri="26.12", adaptation=self.fetch()))["state"], "baseline")

    def test_skipped_or_early_job_is_not_success(self):
        self.job["steps"].pop()
        self.assertEqual(self.fetch()["state"], "incomplete")
        self.run_info["status"] = "in_progress"
        self.assertEqual(self.fetch()["state"], "running")
        self.job["name"] = "release"
        self.assertEqual(self.fetch()["state"], "running")
        self.run_info.update(status="completed", conclusion="failure")
        self.job["conclusion"] = "failure"
        self.assertEqual(self.fetch()["step"], "source")

    def test_reject_wrong_commit_branch_and_other_workflows(self):
        for key, value in [("head_sha", "f"*40), ("head_branch", "feature"),
                           ("event", "pull_request"), ("path", ".github/workflows/patches.yml")]:
            with self.subTest(key=key), patch.dict(self.run_info, {key: value}):
                self.assertEqual(self.fetch(), {})
        with patch.object(a, "request", return_value={"workflow_runs": []}):
            self.assertEqual(a.fetch(self.sha)["state"], "missing")
        self.assertEqual(a.status({})["state"], "unavailable")

    def test_reports_failed_step(self):
        self.run_info["conclusion"] = self.job["conclusion"] = "failure"
        for step in self.job["steps"]:
            with self.subTest(step=step), patch.dict(step, conclusion="failure"):
                result = self.fetch()
                self.assertEqual(result["state"], "failed")
                self.assertEqual(result["step"], a.STEPS[step["name"]])

    def test_untrusted_version_or_digest(self):
        data = dict(id=1, draft=False, prerelease=False, tag_name="v27.01", assets=[])
        for patch_data in ({"draft": True}, {"prerelease": True}, {"tag_name": "v1.0-rc1"},
                           {"tag_name": "v1.0\ninvalid"}):
            with self.assertRaises(ValueError):
                probe.metadata(dict(data, **patch_data), self.sha)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "vendor.tar.xz").write_bytes(b"wrong")
            with self.assertRaises(ValueError):
                probe.dependencies(folder, {"digest": "sha256:"+"a"*64})
            self.assertFalse((folder / "deps").exists())

    def test_patch_order_and_conflicts(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "report").mkdir()
            tree = base / "tree"
            tree.mkdir()
            probe.git(tree, "init", "-q")
            for name, old, new in (("one", "first", "second"), ("two", "second", "third")):
                (base/name).write_text("diff --git a/sample b/sample\n--- a/sample\n+++ b/sample\n"
                                       f"@@ -1 +1 @@\n-{old}\n+{new}\n")
            with patch.object(probe.build, "PATCHES", ("one", "two")), patch.object(probe.build, "HERE", base):
                for i in (0, 1):
                    (tree / "sample").write_text("first\n")
                    probe.git(tree, "add", "sample")
                    if i:
                        probe.apply_patch(base, 0)
                    (tree / "sample").write_text("diverged\n")
                    probe.git(tree, "add", "sample")
                    with self.assertRaises(SystemExit), patch.object(sys, "stderr"):
                        probe.apply_patch(base, i)
                    report = (base / "report/conflict.txt").read_text()
                    self.assertIn(("one", "two")[i], report)
                    self.assertIn("sample", report)
                (tree / "sample").write_text("first\n")
                probe.git(tree, "add", "sample")
                probe.apply_patch(base, 0)
                probe.apply_patch(base, 1)
                self.assertEqual((tree / "sample").read_text(), "third\n")


if __name__ == "__main__":
    unittest.main()
