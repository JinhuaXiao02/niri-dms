"""Check media-key installation decisions without invoking a package manager."""
import os
from pathlib import Path
import pty
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BASH = shutil.which("bash")
# Only awk and grep are available on the test PATH. Record both package
# selection and installation so an already usable playerctl stays out of both.
SCRIPT = r"""
set -euo pipefail
source ./distros/packages.sh
sudo() { echo "install $*" >> "$HOME/log"; }
pacman() { echo "query $*" >> "$HOME/log"; }
dpkg() { return 0; }
debian_repos() { :; }
dnf() {
    if [[ $1 == copr ]]; then return 0; fi
    echo "query $*" >> "$HOME/log"
    if [[ $AVAILABLE == yes ]]; then echo playerctl; fi
}
apt-cache() {
    echo "query $*" >> "$HOME/log"
    if [[ $AVAILABLE == yes ]]; then printf 'playerctl:\n  Candidate: 1\n'; fi
}
install_packages "$1"
"""


class Playerctl(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        for tool in ("awk", "grep"):
            (self.home / tool).symlink_to(shutil.which(tool))
        self.player = self.home / "playerctl"

    def run_install(self, distro, choice="", answer=None, available="yes"):
        env = dict(HOME=str(self.home), PATH=str(self.home), ID=distro, VERSION_ID="26.04",
                   VERSION_CODENAME="trixie", AVAILABLE=available)
        log = self.home / "log"
        log.write_text("")
        master, slave = pty.openpty()
        try:
            if answer is not None:
                os.write(master, answer.encode())
            result = subprocess.run([BASH, "-c", SCRIPT, "test", choice], env=env, cwd=ROOT,
                                    stdin=slave if answer is not None else subprocess.DEVNULL,
                                    text=True, capture_output=True, check=True, timeout=5)
        finally:
            os.close(master)
            os.close(slave)
        rows = log.read_text().splitlines()
        self.assertTrue(any("niri" in row.split() and row.startswith("install ") for row in rows))
        return [row.split()[0] for row in rows if "playerctl" in row.split()], result.stdout

    def test_packages(self):
        for distro in ("arch", "cachyos", "endeavouros", "fedora", "ubuntu", "debian"):
            with self.subTest(distro=distro):
                self.player.touch(mode=0o600)
                self.assertEqual(self.run_install(distro, "install")[0], ["query", "install"])
                self.assertEqual(self.run_install(distro, "skip")[0], [])
                self.player.chmod(0o700)
                for choice in ("", "install", "skip"):
                    rows, text = self.run_install(distro, choice, answer="")
                    self.assertEqual(rows, [])
                    self.assertIn("直接复用", text)
                self.player.unlink()

    def test_prompt_and_default(self):
        for answer, expected in [(None, True), ("\n", True), ("Y\n", True), ("n\n", False),
                                 ("invalid\nNo\n", False)]:
            with self.subTest(answer=answer):
                rows, text = self.run_install("fedora", answer=answer)
                self.assertEqual(rows, ["query", "install"] if expected else [])
                if not expected:
                    self.assertIn("不可用", text)
        for distro in ("fedora", "debian"):
            rows, text = self.run_install(distro, available="no")
            self.assertEqual(rows, ["query"])
            self.assertIn("跳过 playerctl", text)

    def test_invalid_modes(self):
        for args in ("--playerctl", "--playerctl invalid", "--playerctl skip --playerctl install",
                     "--playerctl install --check", "--config-only --playerctl skip"):
            r = subprocess.run(["./install.sh", *args.split()], cwd=ROOT, capture_output=True,
                               env=dict(HOME=str(self.home), PATH="/usr/bin:/bin"), timeout=5)
            self.assertEqual(r.returncode, 2, args)


if __name__ == "__main__":
    unittest.main()
