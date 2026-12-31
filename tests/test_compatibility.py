"""No host upgrades, network, or live application configuration."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import compatibility as policy, release


class Policy(unittest.TestCase):
    def test_versions(self):
        self.assertTrue(policy.assess(["niri 26.12 (916ab0a)", "dms v2.2.2"], "stable"))
        for bad in ["2.2.1~rc1", "2.2.1-rc.1", "garbage", "2.2.1.2"]:
            with self.assertRaises(ValueError):
                policy.number(bad)
        for channel in policy.CHANNELS:
            with self.assertRaises(ValueError):
                policy.assess(["26.12", "2.0.1"], channel)
        with self.assertRaises(ValueError):
            policy.assess(["27.01", "2.2.2"], "stable")
        self.assertFalse(policy.assess(["27.01", "2.2.2"], "experimental"))

    @patch("core.compatibility.query")
    def test_candidates(self, query):
        versions = ["niri 26.12", "dms v2.2.1"]
        query.return_value = "niri 26.12\ndms 2.2.2\n"
        self.assertEqual(policy.candidates("fedora", versions), ["26.12", "2.2.2"])
        query.return_value = "niri 26.12\n"
        with self.assertRaises(ValueError):
            policy.candidates("fedora", versions)
        query.return_value = "niri 26.12-1 -> 27.01-1\nother 1 -> 2\n"
        with patch("shutil.which", return_value="/usr/bin/checkupdates"):
            self.assertEqual(policy.candidates("cachyos", versions), ["27.01", "2.2.1"])
        query.side_effect = [" Candidate: 1:26.12-2", " Candidate: 2.2.2-1"]
        self.assertEqual(policy.candidates("ubuntu", versions), ["26.12", "2.2.2"])

    def test_stable_ref(self):
        refs = "abc refs/tags/v1.9.2\nabc refs/tags/v1.10.0\nabc refs/tags/v2.0.0-rc1"
        self.assertEqual(release.stable_ref(refs), "refs/tags/v1.10.0")
        with self.assertRaises(ValueError):
            release.stable_ref("abc refs/tags/preview")

    def test_release_and_main(self):
        with tempfile.TemporaryDirectory() as path:
            remote = Path(path) / 'upstream'
            clone = Path(path) / 'local'
            def git(cwd, *args):
                return subprocess.check_output(["git", "-C", cwd, *args], text=True).strip()
            remote.mkdir()
            git(remote, "init", "-qb", "main")
            git(remote, "config", "user.name", "fixture")
            git(remote, "config", "user.email", "test@example.invalid")
            (remote / "compatibility").mkdir()
            (remote / "compatibility/versions.json").write_text(policy.MATRIX.read_text())
            git(remote, "add", ".")
            git(remote, "commit", "-qm", "baseline")
            git(remote, "clone", "-q", str(remote), str(clone))
            git(remote, "commit", "-qm", "release", "--allow-empty")
            tag = "v" + policy.matrix()["version"]
            git(remote, "tag", tag)
            git(remote, "commit", "-qm", "experiment", "--allow-empty")
            with patch.object(release, "ROOT", clone), patch.object(release, "source", return_value=str(remote)):
                with self.assertRaises(ValueError):
                    release.upgrade("stable", False, ["99.99", "2.2.2"])
                self.assertEqual(git(clone, "log", "-1", "--format=%s"), "baseline")
                release.upgrade("stable", False, ["26.12", "2.2.2"])
                self.assertEqual(git(clone, "log", "-1", "--format=%s"), "release")
                release.upgrade("experimental", False, ["26.12", "2.2.2"])
                self.assertEqual(git(clone, "log", "-1", "--format=%s"), "experiment")
                (clone/"private.txt").write_text("keep")
                with self.assertRaises(ValueError):
                    release.upgrade("experimental", False, ["26.12", "2.2.2"])


if __name__ == "__main__":
    unittest.main()
