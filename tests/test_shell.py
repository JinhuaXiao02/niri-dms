"""Exercise real installer selection and backups in a disposable home."""
import json
import os
from pathlib import Path
import pty
import subprocess
import sys
import tempfile
import tarfile
import tomllib
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from modules.shell import colors, config, effects, styles
from core import backup


class Shell(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / "private home"
        self.home.mkdir()
        tools = self.home / "bin"
        tools.mkdir()
        self.env = dict(PATH=f"{tools}:/usr/bin:/bin", HOME=str(self.home),
                        NIRIFLOW_DOWNLOADS_OFFLINE="1")
        for name in ("kitty", "ghostty", "fish", "zsh", "starship"):
            tool = tools / name
            tool.write_text("#!/bin/sh\nexit 0\n")
            tool.chmod(0o755)
        self.kitty = self.home / backup.KITTY_CONFIG
        self.ghostty = self.home / backup.terminals.MAINS[0]

    def install(self, *args, ok=True):
        proc = subprocess.run(["./niriflow", "shell", *args], cwd=ROOT, env=self.env,
                              input="", text=True, capture_output=True)
        self.assertEqual(proc.returncode == 0, ok, proc.stdout + proc.stderr)

    def test_defaults(self):
        self.install()
        self.assertFalse(self.kitty.exists())
        master, slave = pty.openpty()
        try:
            for answer, expected in [(b"\n\n\n\n", "fish starship capsule auto"),
                                     (b"\n\n", "keep keep capsule auto"),
                                     (b"2\n2\nB\n2\n", "fish starship powerline full"),
                                     (b"3\n2\nfoo\nc\n3\n", "bash starship line off")]:
                os.write(master, answer)
                p = subprocess.run(["bash", "-c", 'source modules/shell/select.sh; '
                                    'select_shell "" "" ""; echo "$NIRIFLOW_SHELL $NIRIFLOW_PROMPT $NIRIFLOW_PROMPT_STYLE $NIRIFLOW_PROMPT_EFFECTS"'],
                                   stdin=slave, cwd=ROOT, env=self.env, check=True, text=True,
                                   capture_output=True, timeout=4)
                self.assertEqual(p.stdout.splitlines()[-1], expected)
                self.kitty.parent.mkdir(parents=True, exist_ok=True)
                self.kitty.touch()
        finally:
            os.close(master)
            os.close(slave)

    def test_style_switch_is_scoped_and_remembered(self):
        self.install("--shell", "fish", "--prompt", "starship")
        runtime = self.home / config.LIB
        template = runtime / "starship.toml"
        self.assertTrue(template.read_text().startswith("# NiriFlow style capsule\n"))
        previous = self.kitty.read_bytes(), self.ghostty.read_bytes()
        self.install("--prompt-style", "powerline")
        self.assertEqual(previous, (self.kitty.read_bytes(), self.ghostty.read_bytes()))
        self.assertTrue(template.read_text().startswith("# NiriFlow style powerline\n"))
        backups = self.home / ".local/state/niriflow/backups"
        self.assertIn(config.STYLE_FILES, [backup.backup_targets(p) for p in backups.iterdir()])
        self.install("--shell", "bash", "--prompt", "starship")
        self.assertTrue(template.read_text().startswith("# NiriFlow style powerline\n"))
        self.install("--prompt-style", "line")
        self.assertTrue(template.read_text().startswith("# NiriFlow style line\n"))
        for flags in [("--prompt-style", "bad"), ("--prompt", "keep"), ("--rollback",)]:
            self.install("--prompt-style", "capsule", *flags, ok=False)
        self.assertTrue(template.read_text().startswith("# NiriFlow style line\n"))
        cached = self.home / "cache-timestamp"
        cached.touch()
        # Exercise restore without contacting an existing desktop on the host.
        subprocess.run([sys.executable, "-IB", "core/installer.py", "--restore",
                        max(backups.iterdir(), key=lambda p: p.stat().st_mtime_ns)],
                       cwd=ROOT, env=self.env, capture_output=True, check=True)
        self.assertTrue(template.read_text().startswith("# NiriFlow style powerline\n"))
        self.assertGreaterEqual(template.stat().st_mtime_ns, cached.stat().st_mtime_ns)

    def test_styles_and_dynamic_palette(self):
        src = ROOT / "modules/shell"
        for style in ("capsule", "powerline", "line"):
            for icons in (True, False):
                text = styles.build((src / "starship.toml").read_text(), style, icons)
                self.assertNotIn("@", text)
                conf = tomllib.loads(text)
                self.assertEqual("$time" in conf["format"], style != "line")
                self.assertIn("$git_status", conf["format"])
                self.assertEqual("" in text, icons)
                if not icons:
                    self.assertNotRegex(text, r"[\ue000-\uf8ff\U000f0000-\U000ffffd]")
        a = colors.prompt_colors(colors.DEFAULTS)
        b = colors.prompt_colors(dict(colors.DEFAULTS, primary="#fff9cc"))
        for key in ("accent", "mid", "pathbg", "line"):
            self.assertNotEqual(a[key], b[key])

    def test_effects_and_rollback(self):
        fx = self.home / config.LIB / "effects"
        self.install("--shell", "fish", "--prompt", "starship")
        self.assertEqual((fx / "mode").read_text().strip(), "auto")
        self.assertIn("geninclude nf-prompt.py", (fx / "kitty.conf").read_text())
        self.assertNotIn("nf-effects.conf", (fx / "ghostty.conf").read_text())
        self.install("--prompt-effects", "full")
        self.install("--prompt-style", "powerline")
        self.assertIn("nf-effects.conf", (fx / "ghostty.conf").read_text())
        self.install("--shell", "fish", "--prompt", "starship")
        self.assertEqual((fx / "mode").read_text().strip(), "full")
        self.install("--prompt-effects", "off")
        self.assertNotIn("cursor_trail", (fx / "kitty.conf").read_text())
        self.assertNotIn("nf-effects.conf", (fx / "ghostty.conf").read_text())
        for path, app in [(self.kitty, "kitty"), (self.ghostty, "ghostty")]:
            self.assertEqual(path.read_text().count(effects.HOOKS[app]), 1)
        self.install("--prompt-effects", "always", ok=False)
        self.install("--prompt-effects", "full", "--prompt", "keep", ok=False)
        self.install("--rollback")
        self.assertNotIn("effects/", self.kitty.read_text() + self.ghostty.read_text())

    def test_icon_map_preserves_text_and_powerline(self):
        source = ROOT / "modules/shell"
        template = (source / "starship.toml").read_text()
        for style in ("capsule", "powerline", "line"):
            target = self.home / style
            target.mkdir()
            text = styles.build(template, style, True)
            self.assertIn("  $branch", text)
            self.assertIn("  ($version)", text)
            (target / "starship.toml").write_text(text)
            effects.stage_profiles(source, target, True, "auto")
            for file in ("kitty.conf", "ghostty.conf"):
                cfg = (target / "effects" / file).read_text()
                self.assertIn("U+F418", cfg)
                self.assertIn("MesloLGS Nerd Font", cfg)
                self.assertNotIn("U+E0B", cfg)
                self.assertNotRegex(cfg, r"font[_-](family|size)")

    def test_arch_compiler_is_optional(self):
        script = """
            set -eu
            source modules/shell/select.sh
            install_selected() { echo "$@"; }
            pacman() { return 0; }
            ID=cachyos
            PATH=$HOME/bin
            select_shell --shell-only fish starship capsule "$1"
            install_shell_packages
        """
        def deps(app, mode):
            return subprocess.check_output(["bash", "-c", script, "test", mode], cwd=ROOT,
                    env=dict(self.env, NIRI_DMS_TERMINALS=app), text=True)
        self.assertEqual(deps("kitty", "auto"), "shader-slang\n")
        self.assertEqual(deps("ghostty", "full"), "")
        self.assertEqual(deps("kitty", "off"), "")
        (self.home / "bin/slangc").touch(mode=0o700)
        self.assertEqual(deps("both", "full"), "")

    def test_font_install_and_restore_allowlist(self):
        stage = self.home / "stage"
        archive = self.home / "font.tar.xz"
        with tarfile.open(archive, "w:xz") as tar:
            for name in (effects.FONT, "LICENSE.txt", "other.ttf"):
                src = self.home / name
                src.write_text(name)
                tar.add(src, arcname=name)
        with patch.object(effects, "has_family", return_value=False), \
             patch.object(effects.resources, "fetch", return_value=archive), \
             patch.dict(os.environ, NIRIFLOW_DOWNLOADS_OFFLINE="0"):
            font, = effects.stage_font(self.home, stage)
        self.assertEqual({p.name for p in (stage / font).iterdir()},
                         {effects.FONT, "LICENSE.txt", ".managed"})
        targets = (font, config.LIB, backup.KITTY_CONFIG)
        snap = self.home / "snapshot"
        snap.mkdir()
        backup.write(snap / "manifest.json", dict.fromkeys(targets, False))
        self.assertEqual(set(backup.backup_targets(snap)), set(targets))
        with patch.object(effects, "has_family", return_value=True):
            self.assertEqual(effects.stage_font(self.home, stage / "existing"), ())

    def test_missing_dependencies_only(self):
        script = """
            set -eu
            source modules/shell/select.sh
            install_selected() { echo "$@"; }
            PATH=$HOME/bin
            select_shell --shell-only fish starship
            install_shell_packages
        """
        def missing():
            env = dict(self.env, NIRIFLOW_DOWNLOADS_OFFLINE="0")
            return subprocess.check_output(["bash", "-c", script], cwd=ROOT, env=env, text=True)
        (self.home / "bin/curl").touch(mode=0o700)
        self.assertEqual(missing(), "")
        (self.home / "bin/fish").unlink()
        self.assertEqual(missing(), "fish\n")
        (self.home / "bin/curl").unlink()
        (self.home / "bin/starship").unlink()
        self.assertEqual(missing(), "fish curl\n")

    def test_preserve_and_rollback(self):
        self.kitty.parent.mkdir(parents=True)
        self.kitty.write_text("font_size 13\n")
        for name in (".bashrc", ".zshrc", ".config/fish/config.fish", ".config/starship.toml"):
            p = self.home / name
            p.parent.mkdir(exist_ok=True, parents=True)
            p.write_text("private\n")
        for shell in ("fish", "bash", "zsh", "fish"):
            self.install("--shell", shell, "--prompt", "starship")
            for path in (self.kitty, self.ghostty):
                self.assertEqual(path.read_text().count(config.BEGIN), 1)
                self.assertIn(shell, path.read_text().split(config.BEGIN)[1])
        for folder in (self.home / ".local/state/niriflow/backups").iterdir():
            self.assertEqual(set(backup.backup_targets(folder)),
                             {backup.KITTY_CONFIG, backup.terminals.MAINS[0], config.LIB})
        self.install("--rollback", "--terminal", "kitty")
        self.assertEqual(self.kitty.read_text(), "font_size 13\n")
        self.assertIn(config.BEGIN, self.ghostty.read_text())
        self.install("--rollback")
        self.assertEqual(self.ghostty.read_text(), "")
        for name in (".bashrc", ".zshrc", ".config/fish/config.fish", ".config/starship.toml"):
            self.assertEqual((self.home / name).read_text(), "private\n")

    def test_selective_and_invalid(self):
        self.install("--terminal", "kitty", "--shell", "fish", "--prompt", "keep")
        self.assertNotIn("init.fish", self.kitty.read_text())
        self.assertFalse(self.ghostty.exists())
        self.assertFalse((self.home / config.LIB).exists())
        self.install("--shell", "bad", ok=False)
        self.install("--shell", "fish", "--rollback", ok=False)
        self.kitty.write_text("shell /usr/bin/special --mode\n")
        self.install("--prompt", "starship", ok=False)
        self.assertEqual(self.kitty.read_text(), "shell /usr/bin/special --mode\n")
        self.kitty.unlink()
        self.kitty.symlink_to(self.home / "elsewhere")
        self.install("--shell", "fish", ok=False)
        self.assertFalse((self.home / "elsewhere").exists())

    @patch("modules.shell.colors.subprocess.run", side_effect=FileNotFoundError)
    def test_fallback_and_colors(self, _):
        self.assertEqual(colors.palette(self.home), colors.DEFAULTS)
        state = self.home / ".local/state/dms"
        state.mkdir(parents=True)
        (state / "dms-colors.json").write_text(json.dumps({"mode": "dark", "colors": {
            "dark": {"primary": "#99ccff", "secondary": '";bad'}, "light": {"primary": "#001133"}}}))
        self.assertEqual(colors.palette(self.home)["primary"], "#99ccff")
        self.assertEqual(colors.palette(self.home)["secondary"], colors.DEFAULTS["secondary"])
        (state / "session.json").write_text('{"isLightMode":true}')
        self.assertNotIn(colors.palette(self.home)["primary"], ("#99ccff", "#001133"))
        with patch.object(colors, "current_theme", return_value={"primary": "#ffeebb"}):
            colors.render(self.home)
        data = (self.home / ".cache/niriflow/shell/starship.toml").read_text()
        self.assertIn('accent = "#ffeebb"', data)
        self.assertNotIn(";bad", data)


if __name__ == "__main__":
    unittest.main()
