"""Exercise the real installer up to package selection in an isolated PTY."""
import os
from pathlib import Path
import pty
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ANSWERS = "3\n1\noff\n2\n2\nA\n1\n1\nn\n"
EXPECTED = "both kitty modern off fish starship capsule auto always skip"


class Menus(unittest.TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        self.base = Path(sandbox.name)
        self.bin = self.base / "bin"
        self.bin.mkdir()
        # No actual package manager, sudo, systemctl or desktop is reachable.
        for tool in ("bash", "cat", "dirname", "python3", "tty"):
            (self.bin / tool).symlink_to(shutil.which(tool))
        self.stub("pgrep", "exit 1")
        self.stub("systemd-detect-virt", "echo none")
        self.stub("lamco-rdp-server", "exit 1")
        self.stub("ufw", "exit 1")
        self.stub("sudo", '''echo "$*" >> "$HOME/calls"
case "$*" in
    "ufw status") echo 'Status: active' ;;
    *) exit 81 ;;
esac''')
        for item in ("install.sh", "modules", "core"):
            (self.base / item).symlink_to(ROOT / item)
        (self.base / "distros").mkdir()
        for source in (ROOT / "distros").glob("*.sh"):
            shutil.copy(source, self.base / "distros")
        with (self.base / "distros/packages.sh").open("a") as f:
            f.write('''
install_packages() {
    select_playerctl "$1"
    echo "$NIRI_DMS_TERMINALS $NIRI_DMS_DEFAULT $NIRIFLOW_FONTS $NIRIFLOW_LIGATURES" \\
        "$NIRIFLOW_SHELL $NIRIFLOW_PROMPT $NIRIFLOW_PROMPT_STYLE $NIRIFLOW_PROMPT_EFFECTS" \\
        "$NIRIFLOW_FASTFETCH ${media_packages[*]:-skip}"
    exit 0
}
''')

    def stub(self, name, body):
        path = self.bin / name
        path.unlink(missing_ok=True)
        path.write_text("#!/bin/sh\n" + body + "\n")
        path.chmod(0o700)

    def invoke(self, *args, direct=True, term="linux", lang="auto", answers=ANSWERS, rc=0, **extra):
        env = dict(PATH=str(self.bin), HOME=str(self.base), TERM=term,
                   NIRIFLOW_INSTALL_LANG=lang, LANG=extra.pop("LANG", "zh_CN.UTF-8"), **extra)
        master, slave = pty.openpty()
        try:
            if answers is not None:
                os.write(master, answers.encode())
            r = subprocess.run(["./install.sh", *(args or (("--full",) if direct else ()))], cwd=self.base, env=env,
                               stdin=slave if answers is not None else subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=6)
        finally:
            os.close(master)
            os.close(slave)
        self.assertEqual(r.returncode, rc, r.stdout)
        return r.stdout.decode()

    def test_bare_menu_and_coexistence(self):
        out = self.invoke(direct=False, answers="9\n0\n", XDG_CURRENT_DESKTOP="KDE")
        self.assertIn("Installation and maintenance", out)
        self.assertIn("KDE", out)
        self.assertIn("alongside", out)
        self.assertIn("listed numbers", out)
        self.assertNotIn("Choose a terminal", out)
        self.assertFalse((self.base / "calls").exists())
        out = self.invoke(direct=False, answers="2\n0\n0\n", term="xterm")
        self.assertIn("安装与维护", out)
        self.assertIn("完整安装", out)
        self.assertEqual(out.count("安装与维护"), 2)

    def test_same_selections(self):
        for term, lang, english in [("linux", "auto", True), ("xterm-kitty", "auto", False),
                                    ("linux", "zh", False), ("xterm-256color", "en", True)]:
            with self.subTest(term=term, lang=lang):
                out = self.invoke(term=term, lang=lang)
                self.assertEqual(out.isascii(), english, out)
                self.assertIn("Choose a terminal" if english else "选择终端", out)
                self.assertIn(EXPECTED, out)

    def test_locale_and_explicit_override(self):
        for locale in ("en_US.UTF-8", "fr_FR.UTF-8", "C.UTF-8"):
            self.assertIn("Choose a terminal", self.invoke(term="xterm", LANG=locale))
        self.assertIn("选择终端", self.invoke(term="xterm", LANG="en_US.UTF-8", LC_MESSAGES="zh_CN"))
        self.assertIn("Usage:", self.invoke("--lang", "en", "--help", answers=None))
        self.assertIn("用法", self.invoke("--lang", "zh", "--help", answers=None, LANG="en_US"))

    def test_device_and_retries(self):
        self.stub("tty", "echo /dev/tty3")
        out = self.invoke(term="xterm", answers="bad\n" + ANSWERS[:-2] + "?\nn\n")
        self.assertTrue(out.isascii(), out)
        self.assertIn("Enter 1, 2, 3 or 4", out)
        self.assertIn("Enter y or n", out)
        self.assertIn(EXPECTED, out)
        self.assertIn("Log out", self.invoke(NIRI_SOCKET="busy", rc=1))

    def test_defaults_and_noninteractive(self):
        out = self.invoke(answers="\n" * 9)
        self.assertIn("kitty kitty modern off fish starship capsule auto always playerctl", out)
        self.assertTrue(self.invoke("--help").isascii())
        self.assertIn("用法", self.invoke("--help", answers=None))
        self.assertIn("auto, en or zh", self.invoke(lang="typo", rc=2))

    def test_localized_enter_labels(self):
        args = dict(answers="\n" * 9)
        zh = self.invoke("--lang", "zh", "--full", **args)
        en = self.invoke(**args)
        for label in ("1 Kitty", "1 现代开发", "2 关闭", "2 Fish", "2 Starship",
                      "A 圆角胶囊", "1 仅 Kitty 动效", "1 每个终端"):
            self.assertIn(f"[默认 {label}]", zh)
        for label in ("1 Modern", "2 Off", "A Capsule", "1 Kitty only", "1 Every terminal"):
            self.assertIn(f"[Default: {label}]", en)
        for out in (zh, en):
            self.assertIn("kitty kitty modern off fish starship capsule auto always playerctl", out)
        out = self.invoke(lang="zh", answers="\n\n1\n" + "\n" * 6)
        self.assertIn("modern on fish", out)

    def test_saved_enter_labels(self):
        shell = self.base / ".local/lib/niriflow/shell"
        for name, value in ((".local/state/niri-dms/terminal-selection", "both:ghostty"),
                            (".config/niriflow/fonts/selection", "cjk on"),
                            (".config/niri/config.kdl", "")):
            path = self.base / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(value + "\n")
        (shell / "effects").mkdir(parents=True)
        for style, effect, display, motion in (
                ("powerline", "full", "B 渐变色带", "2 两者都开"),
                ("line", "off", "C 极简双行", "3 只放大图标")):
            (shell / "starship.toml").write_text(f"# NiriFlow style {style}\n")
            (shell / "effects/mode").write_text(effect + "\n")
            out = self.invoke(lang="zh", answers="\n" * 4 + "2\n" + "\n" * 4)
            for label in ("4 两者都装，默认 Ghostty", "4 中文", "1 开启",
                          "1 保留", display, motion, "4 保持现状"):
                self.assertIn(f"[默认 {label}]", out)
            self.assertNotIn("both:ghostty", out)
            self.assertIn(f"both ghostty cjk on keep starship {style} {effect} keep playerctl", out)

    def test_vmware_confirmation(self):
        self.stub("systemd-detect-virt", "echo vmware")
        self.stub("python3", 'test "$2" = modules/vmware/graphics.py || exit 80; exit 1')
        self.assertIn("Continue anyway? [y/N]", self.invoke(answers="\n", rc=1))
        self.assertIn(EXPECTED, self.invoke(answers="y\n" + ANSWERS))

    def test_firewall(self):
        out = self.invoke("--rdp-firewall", answers="2\n0.0.0.0/0\n9\n\n")
        self.assertTrue(out.isascii(), out)
        self.assertIn("Keep current rules", out)
        self.assertIn("Trusted source", out)
        self.assertIn("Invalid choice", out)
        self.assertIn("保留现有规则", self.invoke("--rdp-firewall", term="xterm", answers="1\n"))
        self.assertEqual((self.base / "calls").read_text().splitlines(), ["ufw status"] * 4)


if __name__ == "__main__":
    unittest.main()
