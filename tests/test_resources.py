"""Offline checks for the shared resource store and upstream version policy."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core import compatibility, resources


class Downloads(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        env = patch.dict(os.environ, XDG_CACHE_HOME=str(self.home), NIRIFLOW_DOWNLOADS_OFFLINE="0")
        env.start()
        self.addCleanup(env.stop)
        self.key = "test-tool"
        self.asset = resources.Asset("test", "https://example.invalid/safe",
                                     hashlib.sha256(b"verified").hexdigest())
        inputs = patch.object(resources, "catalog", return_value={self.key: self.asset})
        inputs.start()
        self.addCleanup(inputs.stop)
        transfer = patch.object(resources, "transfer",
                                side_effect=lambda url, path: path.write_bytes(b"verified"))
        self.transfer = transfer.start()
        self.addCleanup(transfer.stop)

    def test_concurrent_installations(self):
        paths = [self.home / str(i) for i in range(5)]
        with ThreadPoolExecutor(max_workers=5) as pool:
            stores = list(pool.map(lambda p: resources.fetch(self.key, p), paths))
        self.transfer.assert_called_once()
        self.assertEqual(len(set(stores)), 1)
        paths[0].write_bytes(b"modified")
        self.assertEqual(stores[0].read_bytes(), b"verified")
        self.assertEqual(paths[1].read_bytes(), b"verified")

    def test_offline_and_repair(self):
        cached = resources.fetch(self.key)
        os.environ["NIRIFLOW_DOWNLOADS_OFFLINE"] = "1"
        self.assertEqual(resources.fetch(self.key), cached)
        cached.write_bytes(b"bad")
        with self.assertRaisesRegex(ValueError, "缓存|cache"):
            resources.fetch(self.key)
        self.transfer.assert_called_once()
        os.environ["NIRIFLOW_DOWNLOADS_OFFLINE"] = "0"
        self.assertEqual(resources.fetch(self.key).read_bytes(), b"verified")
        self.assertEqual(self.transfer.call_count, 2)

    def test_invalid_transfer_keeps_destination(self):
        path = self.home / "existing"
        path.write_bytes(b"original")
        self.transfer.side_effect = lambda url, part: part.write_bytes(b"incomplete")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            resources.fetch(self.key, path)
        self.assertEqual(path.read_bytes(), b"original")
        self.assertFalse((resources.cache_root() / self.asset.sha256).exists())
        self.assertFalse(list(resources.cache_root().glob(".partial-*")))

    def test_verified_local_tool(self):
        local = self.home / "tool"
        local.write_bytes(b"verified")
        cached = resources.fetch(self.key, local=local)
        self.transfer.assert_not_called()
        cached.unlink()
        local.write_bytes(b"modified")
        resources.fetch(self.key, local=local)
        self.transfer.assert_called_once()

    def test_unknown_artifact(self):
        with self.assertRaises(ValueError):
            resources.fetch("lamco-fc99.x86_64")
        self.transfer.assert_not_called()


class Policy(unittest.TestCase):
    def test_catalog(self):
        catalog = resources.catalog()
        self.assertTrue(catalog)
        for asset in catalog.values():
            self.assertNotIn("{", asset.url)
            self.assertTrue(asset.url.startswith("https://"))
            self.assertRegex(asset.sha256, "^[a-f0-9]{64}$")
        for name in ("bibata", "kitty", "lamco-rdp-server", "vmware-toolbox-cmd", "rustup", "starship", "meslo", "symbols", "sarasa"):
            version = compatibility.baselines()[name]
            urls = [a.url for a in catalog.values() if a.group == name]
            self.assertTrue(urls and all(version in url for url in urls))
        lock = json.loads((ROOT / ".config/dms/plugins.lock.json").read_text())
        commit = lock["plugins"]["remoteDesktop"]["commit"]
        self.assertIn(commit, catalog["tools/capture_gate.rs"].url)

    @patch("urllib.request.urlopen")
    def test_stable_tag_redirect(self, request):
        response = request.return_value.__enter__.return_value
        response.geturl.return_value = "https://github.com/a/b/releases/tag/stable-1.2.3"
        self.assertEqual(compatibility.release_version("a/b"), "1.2.3")
        response.geturl.return_value = "https://example.org/v1.0.0"
        with self.assertRaises(ValueError):
            compatibility.release_version("a/b")

    @patch("subprocess.check_output")
    def test_only_stable_ghostty_tags(self, cmd):
        cmd.return_value = "0\trefs/tags/vt-9.0.0\n1\trefs/tags/v1.5.0-rc1\n2\trefs/tags/v1.4.0\n"
        self.assertEqual(compatibility.release_version("ghostty-org/ghostty"), "1.4.0")

    def test_archive_rejects_escape_links_and_special_files(self):
        with tempfile.TemporaryDirectory() as td:
            work = Path(td)
            for i, (name, kind) in enumerate((("../outside", tarfile.REGTYPE),
                                              ("cursors/default", tarfile.SYMTYPE),
                                              ("cursors/arrow", tarfile.FIFOTYPE))):
                arc = work / "test.tar.xz"
                with tarfile.open(arc, "w:xz") as out:
                    info = tarfile.TarInfo(resources.THEME + "/" + name)
                    info.type = kind
                    if kind == tarfile.SYMTYPE:
                        info.linkname = "../../outside"
                    out.addfile(info)
                with self.assertRaises(ValueError):
                    resources.unpack_cursor(arc, work / str(i))
            self.assertFalse((work / "outside").exists())

    def test_detached_build_directory(self):
        with tempfile.TemporaryDirectory() as td:
            script = '. ./core/resources.sh; cd "$1"; resource_version kitty'
            version = subprocess.check_output(["bash", "-ec", script, "test", td],
                                              text=True, cwd=ROOT).strip()
            self.assertEqual(version, compatibility.baselines()["kitty"])


if __name__ == "__main__":
    unittest.main()
