"""Temporary homes, fake package manager and a local bare Git remote only."""
import hashlib
import json
import tarfile
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core import backup as install, first_login, maintenance, plugins, sync


class Lifecycle(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.temp = Path(td.name)
        self.home = self.temp / "sample home"
        self.home.mkdir()
        self.repo = self.temp / "desktop"
        shutil.copytree(ROOT, self.repo, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        self.backups = self.home / ".local/state/niriflow/backups"
        tools = self.temp / "bin"
        tools.mkdir()
        self.env = dict(LANG="zh_CN.UTF-8", PATH=f"{tools}:/usr/bin:/bin", HOME=str(self.home),
                        GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0",
                        GIT_AUTHOR_NAME="Test", GIT_AUTHOR_EMAIL="test@example.invalid",
                        GIT_COMMITTER_NAME="Test", GIT_COMMITTER_EMAIL="test@example.invalid")
        for name, body in {
            "niri": 'if [ "$1" = --version ]; then echo "niri 26.12"; else test -s "$3"; fi',
            "dms": 'echo "dms v2.2.1"',
            "kitty": "exit 0",
            "ghostty": 'test "$1" = +validate-config',
            "nautilus": "exit 0",
            "pgrep": "exit 1",
            "sudo": 'if [ "$1" = dnf ]; then test "$(umask)" = 0022 || exit 1; fi; '
                    'test -f "$HOME/update-ok" || exit 32; echo "$@" >> "$HOME/transactions"',
            "qmlformat": "exit 0",
            "apt-cache": 'if [ "$2" = niri ]; then echo "Candidate: 26.12-1"; else echo "Candidate: 2.2.1-1"; fi',
            "dnf": 'printf "niri 26.12\\ndms 2.2.1\\n"',
            "checkupdates": "exit 2",
        }.items():
            path = tools / name
            path.write_text("#!/bin/sh\n" + body + "\n")
            path.chmod(0o755)
        self.prepare_plugin_repo()
        self.prepare_cursor()
        self.cmd("./install.sh", "--config-only")

    def prepare_cursor(self):
        # Synthetic fixture: exercise the real archive/backup path without networking.
        theme = self.temp / "Bibata-Modern-Ice"
        (theme / "cursors").mkdir(parents=True)
        (theme / "cursors/left_ptr").write_bytes(b"Xcur-test")
        (theme / "cursors/default").symlink_to("left_ptr")
        (theme / "index.theme").write_text("[Icon Theme]\n")
        cache = self.home / ".cache/niriflow/downloads"
        cache.mkdir(parents=True)
        archive = cache / "test.tar.xz"
        with tarfile.open(archive, "w:xz") as tar:
            tar.add(theme, arcname=theme.name)
        sha = hashlib.sha256(archive.read_bytes()).hexdigest()
        archive.rename(cache / sha)
        manifest = self.repo / "compatibility/downloads.json"
        data = install.read(manifest)
        data["bibata"]["files"]["bibata"]["sha256"] = sha
        install.write(manifest, data)
        self.env["NIRIFLOW_DOWNLOADS_OFFLINE"] = "1"

    def prepare_plugin_repo(self):
        # Use a real Git checkout with a local URL rewrite, never fetch from GitHub.
        repo = self.temp / "plugins"
        self.cmd("git", "init", "-b", "main", str(repo))
        for name in plugins.IDS:
            folder = repo / name
            folder.mkdir()
            install.write(folder / "plugin.json", {"id": name, "requires_dms": ">=2.1.0",
                                                   "component": "./X.qml", "settings": "./X.qml"})
            (folder / "X.qml").write_text("import QtQuick\nItem {}\n")
        for filename in ("search.py", "quick.py", "documents.py", "palette.py", "launcher.py", "rates.py", "binding.py", "emojis.py", "emoji_picker.py"):
            (repo / "flowSearch" / filename).write_text("# mock\n")
        (repo / "remoteDesktop/rdp.py").write_text("# mock\n")
        self.cmd("git", "-C", str(repo), "add", ".")
        self.cmd("git", "-C", str(repo), "commit", "-m", "test plugins")
        self.revision = self.cmd("git", "-C", str(repo), "rev-parse", "HEAD").strip()
        lock = install.read(self.repo / plugins.LOCK)
        plugins.revision(lock)
        for pin in lock["plugins"].values():
            pin["commit"] = self.revision
        install.write(self.repo / plugins.LOCK, lock)
        self.env.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0=f"url.{repo.as_uri()}.insteadOf",
                        GIT_CONFIG_VALUE_0=plugins.URL, GIT_ALLOW_PROTOCOL="file")

    def cmd(self, *args, ok=True, answer=""):
        result = subprocess.run(args, text=True, cwd=self.repo, env=self.env, input=answer,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.assertEqual(result.returncode == 0, ok, result.stdout)
        return result.stdout

    def test_remove_and_recover_changed_plugin_preferences(self):
        self.cmd("./install.sh", "--config-only")
        other = self.home / ".config/dms/plugins/other/mine.txt"
        other.parent.mkdir()
        other.write_text("personal")
        pins = self.home / plugins.LOCK
        data = install.read(pins)
        data["plugins"]["other"] = {"repo": "example", "commit": "keep"}
        install.write(pins, data)
        kitty = self.home / ".config/kitty/kitty.conf"
        kitty.write_text(kitty.read_text() + "font_size 16\n")
        before = kitty.read_bytes()
        niri = self.home / sync.NIRI
        self.assertIn("仅预览", self.cmd("./niriflow", "uninstall", "--dry-run"))
        self.cmd("./install.sh", "--uninstall", answer="n\n")
        self.assertTrue(niri.is_file())
        self.cmd("./install.sh", "--uninstall", "--yes")
        self.assertFalse(niri.exists())
        self.assertFalse((self.home / plugins.CHECKOUT).exists())
        self.assertFalse((self.home / first_login.COMMAND).is_symlink())
        self.assertEqual(kitty.read_text(), "font_size 16\n")
        self.assertEqual(other.read_text(), "personal")
        self.assertEqual(install.read(pins)["plugins"], {"other": data["plugins"]["other"]})
        self.cmd("./install.sh", "--undo-uninstall", "--yes")
        self.assertEqual(kitty.read_bytes(), before)
        self.assertEqual(plugins.verify(self.home), self.revision)
        self.assertTrue(niri.exists())

    def test_uninstall_refuses_modified_files_on_undo(self):
        self.cmd("./install.sh", "--uninstall", "--yes")
        path = self.home / sync.NIRI
        path.write_text("new config")
        self.cmd("./install.sh", "--undo-uninstall", "--yes", ok=False)
        self.assertEqual(path.read_text(), "new config")
        self.assertFalse((self.home / plugins.CHECKOUT).exists())

    def test_uninstall_receipt_and_backup_integrity(self):
        path = self.home / ".local/state/niriflow/managed.json"
        original = install.read(path)
        install.write(path, {"../outside": {}})
        self.cmd("./install.sh", "--uninstall", "--yes", ok=False)
        install.write(path, original)
        self.cmd("./install.sh", "--uninstall", "--yes")
        entry = install.read(self.home / ".local/state/niriflow/uninstall.json")
        (self.backups / entry["snapshot"] / sync.NIRI).write_text("tamper")
        self.cmd("./install.sh", "--undo-uninstall", "--yes", ok=False)
        self.assertFalse((self.home / sync.NIRI).exists())

    def test_repair_only_missing_and_undo(self):
        settings = self.home / install.fonts.DMS
        settings.write_text('{"favorite": true}')
        personal = self.home / ".config/niri/dms/outputs.kdl"
        personal.write_text("// local monitor")
        target = self.home / ".config/niri/dms/input.kdl"
        original = target.read_bytes()
        target.unlink()
        link = self.home / first_login.COMMAND
        link.unlink()
        report = self.cmd("./install.sh", "--lang", "en", "--integrity")
        self.assertIn("Installation integrity", report)
        self.assertIn(".config/niri/dms", report)
        self.cmd("./install.sh", "--repair", answer="n\n")
        self.assertFalse(target.exists())
        self.cmd("./install.sh", "--repair", answer="y\n")
        self.assertEqual(target.read_bytes(), original)
        self.assertEqual(personal.read_text(), "// local monitor")
        self.assertEqual(settings.read_text(), '{"favorite": true}')
        self.assertTrue(link.is_symlink())
        self.assertIn("未发现缺失", self.cmd("./install.sh", "--integrity"))
        self.cmd("./install.sh", "--undo-repair", answer="y\n")
        self.assertFalse(link.exists())
        self.assertFalse(target.exists())
        self.assertEqual(personal.read_text(), "// local monitor")

    def test_repair_cursor_from_cache_and_failed_retry(self):
        target = self.home / install.CURSOR / "cursors/left_ptr"
        target.write_bytes(b"broken")
        archive = next(p for p in (self.home / ".cache/niriflow/downloads").iterdir()
                       if len(p.name) == 64)
        archive.rename(self.temp / "saved")
        self.cmd("./install.sh", "--repair", ok=False, answer="y\n")
        self.assertEqual(target.read_bytes(), b"broken")
        (self.temp / "saved").rename(archive)
        self.cmd("./install.sh", "--repair", answer="y\n")
        self.assertEqual(target.read_bytes(), b"Xcur-test")
        target.write_bytes(b"user")
        self.cmd("./install.sh", "--undo-repair", answer="y\n", ok=False)
        self.assertEqual(target.read_bytes(), b"user")

    def test_repair_plugin_link_offline(self):
        link = self.home / plugins.DIRECTORY / "flowSearch"
        link.unlink()
        self.env["GIT_CONFIG_COUNT"] = "0"
        self.cmd("./install.sh", "--repair", answer="y\n")
        self.assertEqual(plugins.verify(self.home), self.revision)
        self.cmd("./install.sh", "--undo-repair", answer="y\n")
        self.assertFalse(link.is_symlink())

    def test_repair_tampered_image(self):
        dest = self.home / install.KITTY_CONFIG
        entry = install.read(self.home / ".local/state/niriflow/managed.json")[install.KITTY_CONFIG]
        image = self.home / ".local/state/niriflow/repair-files" / entry["image"]
        image.write_text("do not trust")
        dest.unlink()
        self.cmd("./install.sh", "--repair", answer="y\n", ok=False)
        self.assertFalse(dest.exists())

    def test_dynamic_maintenance_and_uninstall(self):
        out = self.cmd("./install.sh", "--lang", "en", answer="2\n0\n0\n")
        self.assertIn("Check updates and repair", out)
        self.assertIn("Advanced maintenance", out)
        self.assertNotIn("Recommended installation", out)
        self.cmd("./install.sh", "--uninstall", "--yes")
        out = self.cmd("./install.sh", "--lang", "en", answer="0\n")
        self.assertIn("Undo uninstall", out)
        self.assertNotIn("Continue installation", out)

    def test_full_resume_does_not_repeat_deployment(self):
        # Only intercept privileged actions, builds and user services. Real CLI,
        # Git checkout, resource validation, file deployment and journal.
        def write(name, data):
            path = self.repo / name
            path.write_text("#!/usr/bin/env bash\n" + data + "\n")
            path.chmod(0o755)

        write("modules/terminals/kitty.sh", "prepare_kitty_backend() { :; }")
        write("modules/rdp/package.sh", "install_lamco() { echo lamco >>\"$HOME/steps\"; }")
        write("modules/vmware/install.sh", "echo vmware >>\"$HOME/steps\"")
        write("modules/xwayland/install.sh", "echo x11 >>\"$HOME/steps\"")
        write("modules/greeter/install.sh", 'install_greeter() { echo login >>\"$HOME/steps\"; test -f "$HOME/online"; }')
        with (self.repo / "modules/rdp/select.sh").open("a") as f:
            f.write('\ninstall_rdp_stack() { echo "$rdp_backend" >>\"$HOME/steps\"; }\n')
        with (self.repo / "distros/packages.sh").open("a") as f:
            f.write('\ninstall_arch() { echo packages >>\"$HOME/steps\"; }\n'
                    'install_fedora() { install_arch; }\ninstall_apt() { install_arch; }\n')
        self.env["NIRIFLOW_KEEP_FIREWALL"] = "1"
        flags = ["--full", "--font-profile", "keep", "--terminal", "both", "--default-terminal",
                 "ghostty", "--playerctl", "skip", "--shell", "keep", "--fastfetch", "keep",
                 "--prompt", "keep", "--rdp-backend", "dpms"]
        result = self.cmd("./install.sh", *flags, ok=False)
        state = self.home / ".local/state/niriflow/install.json"
        self.assertTrue(state.exists(), result)
        self.assertEqual(install.read(state)["step"], 6)
        self.assertEqual(install.read(state)["options"]["playerctl"], "skip")
        config = self.home / sync.NIRI
        config.write_text("// my changes")
        (self.home / "online").touch()
        self.assertIn("继续安装", self.cmd("./install.sh", answer="0\n"))
        self.cmd("./install.sh", "--repair", answer="y\n")
        self.assertEqual(install.read(state)["step"], 8)
        self.assertEqual(config.read_text(), "// my changes")
        self.assertEqual((self.home / "steps").read_text().splitlines(),
                         ["packages", "lamco", "vmware", "x11", "login", "login", "dpms"])

    def test_approved_packages_only_and_consistent_status(self):
        from core.progress import OPTIONS
        record = self.home / ".local/state/niriflow/install.json"
        chosen = {k: values.split()[0] for k, (_, values) in OPTIONS.items()}
        chosen.update({"font-profile": "keep", "playerctl": "skip"})
        install.write(record, dict(step=8, options=chosen, packages=["kitty", "fastfetch"]))
        for exe in ("rpm", "pacman", "dpkg-query"):
            self.tool(exe, 'if test -e "$HOME/transactions"; then echo fastfetch; fi; echo kitty; exit 1')
        (self.home / "update-ok").touch()
        self.env["NIRIFLOW_INSTALL_LANG"] = "en"
        report = self.cmd("./install.sh", "--integrity")
        self.assertIn("+ fastfetch", report)
        self.assertNotIn("playerctl", report)
        self.assertNotIn("+ kitty", report)
        self.assertFalse((self.home / "transactions").exists())
        data = json.loads(self.cmd("./niriflow", "update-center", "status"))
        self.assertEqual(data["integrity"]["packages"], ["fastfetch"])
        self.cmd("./install.sh", "--repair", answer="y\n")
        transaction = (self.home / "transactions").read_text()
        self.assertIn("fastfetch", transaction)
        self.assertNotIn("kitty", transaction)
        self.assertNotIn("playerctl", transaction)

    def tool(self, name, content):
        path = self.temp / "bin" / name
        path.write_text("#!/bin/sh\n" + content + "\n")
        path.chmod(0o755)

    def test_protect_foreign_plugins_and_corrupt_progress(self):
        link = self.home / plugins.DIRECTORY / "flowSearch"
        link.unlink()
        link.mkdir()
        (link / "mine").write_text("mine")
        report = self.cmd("./install.sh", "--lang", "en", "--repair", answer="y\n")
        self.assertIn("Review manually", report)
        self.assertEqual((link / "mine").read_text(), "mine")
        state = self.home / ".local/state/niriflow/install.json"
        install.write(state, dict(step=3, options={"shell": "--uninstall"}, packages=[]))
        self.cmd("./install.sh", "--repair", answer="y\n", ok=False)
        self.assertFalse((self.home / "transactions").exists())

    def test_vmware_feature_visibility(self):
        for kind in ("vmware", "kvm", "none"):
            self.tool("systemd-detect-virt", f"echo {kind}")
            out = self.cmd("./install.sh", "--lang", "en", answer="2\n0\n0\n")
            self.assertEqual("VMware guest integration" in out, kind == "vmware")

    def test_repair_and_remove_protect_running_session(self):
        path = self.home / ".local/bin/niriflow-session"
        path.unlink()
        self.assertIn("安装不完整", self.cmd("./install.sh", "--status"))
        self.env["NIRI_SOCKET"] = "/tmp/busy"
        self.cmd("./install.sh", "--repair", answer="y\n", ok=False)
        self.cmd("./install.sh", "--uninstall", "--yes", ok=False)
        self.assertTrue((self.home / sync.NIRI).exists())
        self.env.pop("NIRI_SOCKET")
        self.cmd("./install.sh", "--repair", answer="y\n")
        self.assertTrue(path.is_file())
        self.assertTrue(path.stat().st_mode & 0o100)

    def test_plugin_only_and_preserve_foreign_config(self):
        self.cmd("./install.sh", "--uninstall", "--yes")
        niri = self.home / sync.NIRI
        niri.write_text("// my own niri")
        self.cmd("./install.sh", "--plugins-only")
        self.cmd("./install.sh", "--uninstall", "--yes")
        self.assertEqual(niri.read_text(), "// my own niri")
        self.assertFalse((self.home / plugins.CHECKOUT).exists())

    def test_uninstall_uses_first_backup_across_redeployment(self):
        self.cmd("./install.sh", "--uninstall", "--yes")
        niri = self.home / sync.NIRI
        niri.write_text("// my previous configuration")
        prefs = self.home / install.fonts.DMS
        install.write(prefs, {"original": True})
        self.cmd("./install.sh", "--config-only")
        self.cmd("./install.sh", "--config-only")
        data = install.read(prefs)
        data["personal"] = 99
        install.write(prefs, data)
        self.cmd("./install.sh", "--uninstall", "--yes")
        self.assertEqual(niri.read_text(), "// my previous configuration")
        self.assertEqual(install.read(prefs), {"personal": 99, "original": True})

    def test_uninstall_preserves_dirty_plugins_and_replaced_links(self):
        path = self.home / plugins.CHECKOUT / "remoteDesktop/rdp.py"
        path.write_text("user edit")
        self.cmd("./install.sh", "--uninstall", "--yes", ok=False)
        self.assertEqual(path.read_text(), "user edit")
        self.cmd("git", "-C", str(self.home / plugins.CHECKOUT), "restore", "remoteDesktop/rdp.py")
        foreign = self.temp / "other"
        foreign.write_text("keep")
        link = self.home / ".local/bin/niriflow"
        link.unlink()
        link.symlink_to(foreign)
        self.cmd("./install.sh", "--uninstall", "--yes")
        self.assertTrue(link.is_symlink())
        self.assertEqual(foreign.read_text(), "keep")

    def test_shell_with_full_config_and_restore(self):
        for tool in ("fish", "starship"):
            executable = self.temp / "bin" / tool
            executable.write_text("#!/bin/sh\nexit 0\n")
            executable.chmod(0o755)
        self.cmd("./install.sh", "--config-only", "--terminal", "both",
                 "--shell", "fish", "--prompt", "starship")
        self.assertIn("init.fish", (self.home / install.KITTY_CONFIG).read_text())
        self.assertTrue((self.home / install.shell.LIB / "starship.toml").exists())
        self.cmd("./restore.sh", "--latest")
        self.assertNotIn("init.fish", (self.home / install.KITTY_CONFIG).read_text())
        self.assertFalse((self.home / install.shell.LIB).exists())

    def test_fastfetch_with_full_config_and_restore(self):
        for tool in ("fish", "starship", "fastfetch"):
            executable = self.temp / "bin" / tool
            executable.write_text("#!/bin/sh\nexit 0\n")
            executable.chmod(0o755)
        for prompt in ("keep", "starship"):
            self.cmd("./install.sh", "--config-only", "--terminal", "both",
                     "--shell", "fish", "--prompt", prompt, "--fastfetch", "once")
            self.assertIn("fastfetch/init.fish", (self.home / install.KITTY_CONFIG).read_text())
            self.assertTrue((self.home / install.fetch.LIB / "show.py").exists())
            self.cmd("./restore.sh", "--latest")
            self.assertNotIn("fastfetch/init.fish", (self.home / install.KITTY_CONFIG).read_text())
            self.assertFalse((self.home / install.fetch.LIB).exists())

    def test_dms_fcitx_template_defaults_and_opt_out(self):
        path = self.home / sync.DMS
        prefs = json.loads(path.read_text())
        self.assertTrue(prefs["matugenTemplateFcitx5"])
        self.assertEqual(prefs["currentThemeName"], "dynamic")
        prefs.update(currentThemeName="custom", currentThemeCategory="custom",
                     customThemeFile="/private/choice.json", matugenTemplateFcitx5=False,
                     runDmsMatugenTemplates=False, generateThemeAtStartup=False)
        path.write_text(json.dumps(prefs))
        self.cmd("./install.sh", "--config-only")
        after = json.loads(path.read_text())
        for key in ("currentThemeName", "currentThemeCategory", "customThemeFile",
                    "matugenTemplateFcitx5", "runDmsMatugenTemplates", "generateThemeAtStartup"):
            self.assertEqual(after[key], prefs[key])

    def test_command_link_and_restore(self):
        link = self.home / first_login.COMMAND
        self.assertTrue(link.is_symlink())
        self.assertEqual(link.resolve(), self.repo / "niriflow")
        self.assertIn("NiriFlow", self.cmd(str(link), "version"))
        self.cmd("./restore.sh", "--latest")
        self.assertFalse(link.is_symlink())
        link.write_text("unrelated")
        self.cmd("./install.sh", "--config-only")
        self.assertEqual(link.read_text(), "unrelated")

    def test_distros(self):
        for distro in ("cachyos", "arch", "endeavouros"):
            self.assertEqual(maintenance.package_commands(distro), [["pacman", "-Syu"]])
        self.assertIn("upgrade", maintenance.package_commands("fedora")[0])
        for distro in ("ubuntu", "debian"):
            self.assertIn("--only-upgrade", maintenance.package_commands(distro)[1])
        with self.assertRaises(ValueError):
            maintenance.package_commands("fedora", atomic=True)

    def test_niri_fragments_and_old_template(self):
        config = self.home / sync.NIRI
        template = config.read_text()
        self.assertNotIn("emulate-zero-presentation-time", template)
        old_timing = template.replace("debug {\n", "debug {\n    emulate-zero-presentation-time\n")
        self.assertNotEqual(old_timing, template)
        self.assertEqual(sync.portable_niri(old_timing), sync.shortcuts.localize(template, "en"))
        fragments = {p.stem for p in (config.parent / "dms").glob("*.kdl")}
        self.assertEqual(fragments, {*sync.FRAGMENTS, "outputs"})
        for fragment in fragments:
            self.assertEqual(template.count(f'"dms/{fragment}.kdl"'), 1)
        legacy = ('// This config is in the KDL format\n'
                  '// https://example.org/default-example\n'
                  '/-output "example" {\n    scale 2\n}\n' + template)
        self.assertTrue(sync.matches_old_template(legacy, template))
        self.assertFalse(sync.matches_old_template(legacy.replace("gaps 16", "gaps 8"), template))
        config.write_text(legacy)
        self.assertNotIn(sync.NIRI, sync.changes(self.home, self.repo))

    def test_dms_screenshot_shortcuts(self):
        folder = self.home / ".config/niri"
        bindings = [line.strip() for path in folder.rglob("*.kdl")
                    for line in path.read_text().splitlines()
                    if line.strip().split(" ", 1)[0].endswith("Print")]
        self.assertEqual(len(bindings), 3)
        for key, command in (("Print", "--annotate"), ("Super+Print", "full"),
                             ("Super+Shift+Print", "window")):
            self.assertTrue(any(line.startswith(key + " ") and
                                f'spawn "dms" "screenshot" "{command}";' in line
                                for line in bindings), key)

    def test_kitty_and_default_pins(self):
        config = (self.home / sync.NIRI).read_text()
        self.assertIn('TERMINAL "kitty"', config)
        self.assertRegex(config, r'Ctrl\+Alt\+T .*spawn "kitty";')
        session = install.read(self.home / install.SESSION)
        self.assertEqual(session["terminalOverride"], "kitty")
        pins = ["dms_notepad", "dms_sysmon", "dms_colorpicker", "dms_qr_generator",
                "dms_settings", "org.gnome.Nautilus"]
        self.assertEqual(session["dockPins"]["dock"], pins)
        dock = install.read(self.home / sync.DMS)["dockConfigs"][0]
        self.assertEqual(dock["order"], ["dock_launcher", *["pin:" + x for x in pins],
                                         "dock_apps", "dock_trash"])
        prefs = self.home / install.TERMINALS
        self.assertEqual(prefs.read_text(), "kitty.desktop\n")
        previous = "# preferences\nother.desktop\nkitty.desktop\n"
        prefs.write_text(previous)
        self.cmd("./install.sh", "--config-only")
        self.assertEqual(prefs.read_text(), "kitty.desktop\n# preferences\nother.desktop\n")
        self.cmd("./restore.sh", "--latest")
        self.assertEqual(prefs.read_text(), previous)

    def test_ghostty_only_and_restore(self):
        kitty = self.home / install.KITTY_THEME
        kitty.write_text("# user preference\n")
        (self.temp / "bin/kitty").unlink()
        self.cmd("./install.sh", "--terminal", "ghostty", "--config-only")
        self.assertEqual(kitty.read_text(), "# user preference\n")
        config = (self.home / sync.NIRI).read_text()
        self.assertIn('TERMINAL "ghostty"', config)
        self.assertRegex(config, r'Ctrl\+Alt\+T .*spawn "ghostty";')
        self.assertEqual(install.read(self.home / install.SESSION)["terminalOverride"], "ghostty")
        self.assertEqual((self.home / install.TERMINALS).read_text().splitlines()[0],
                         "com.mitchellh.ghostty.desktop")
        self.assertNotIn(sync.NIRI, sync.changes(self.home, self.repo))
        ghost = self.home / ".config/ghostty"
        self.assertIn("config-file = niri-dms.conf", (ghost / "config.ghostty").read_text())
        self.assertIn("background-opacity = 0.85", (ghost / "niri-dms.conf").read_text())
        css = (ghost / "niri-dms.css").read_text()
        self.assertIn("alpha(@terminal_bar, 0.85)", css)
        self.assertRegex(css, r"(?s)\.top-bar,\s*\.window toolbarview > \.top-bar:backdrop\s*\{"
                              r"[^}]*backdrop-filter:\s*blur\([1-9]\d*px\)")
        self.assertIn("Ghostty", self.cmd("./install.sh", "--check"))
        self.cmd("./restore.sh", "--latest")
        self.assertFalse((ghost / "config.ghostty").exists())
        self.assertEqual(install.read(self.home / install.SESSION)["terminalOverride"], "kitty")
        self.assertEqual(kitty.read_text(), "# user preference\n")

    def test_both_reinstall_preserves_preferences(self):
        ghost = self.home / ".config/ghostty"
        ghost.mkdir()
        (ghost / "config").write_text("font-size = 14\n")
        (ghost / "gtk.css").write_text("/* personal */")
        self.cmd("./install.sh", "--config-only", "--terminal", "both", "--default-terminal", "ghostty")
        self.cmd("./install.sh", "--config-only")
        self.assertFalse((ghost / "config.ghostty").exists())
        self.assertEqual((ghost / "config").read_text(), "config-file = niri-dms.conf\nfont-size = 14\n"
                         "config-file = ../niriflow/fonts/ghostty.conf\n")
        self.assertEqual((ghost / "gtk.css").read_text(), "/* personal */")
        self.assertEqual((self.home / install.TERMINALS).read_text().splitlines()[:2],
                         ["com.mitchellh.ghostty.desktop", "kitty.desktop"])
        self.cmd("./install.sh", "--config-only", "--terminal", "both")
        self.assertEqual(install.read(self.home / install.SESSION)["terminalOverride"], "kitty")
        (ghost / "niri-dms.css").unlink()
        (ghost / "niri-dms.css").symlink_to(self.temp / "personal")
        self.cmd("./install.sh", "--config-only", "--terminal", "ghostty", ok=False)
        self.cmd("./install.sh", "--config-only", "--terminal", "kitty")
        self.assertTrue((ghost / "niri-dms.css").is_symlink())

    def test_terminal_arguments(self):
        for args in (("--terminal", "unknown"), ("--terminal", "kitty", "--default-terminal", "ghostty"),
                     ("--terminal",), ("--default-terminal", "ghostty"), ("--terminal", "both", "--lamco-only")):
            self.cmd("./install.sh", *args, ok=False)
        self.assertEqual(len(list(self.backups.iterdir())), 1)

    def test_xwayland_install_rollback_and_conflict(self):
        tool = "modules/xwayland/manage.py"
        exe = self.temp / "satellite"
        exe.write_text("#!/bin/sh\ntest \"$2\" = --test-listenfd-support\n")
        path = self.home / sync.NIRI
        before = path.read_text()
        self.cmd("python3", "-IB", tool, "enable", str(exe))
        self.cmd("python3", "-IB", tool, "cached")
        rule = self.home / install.XWAYLAND[1]
        self.assertIn("xwayland/launch", rule.read_text())
        count = len(list(self.backups.iterdir()))
        self.cmd("python3", "-IB", tool, "enable")
        self.assertEqual(len(list(self.backups.iterdir())), count)
        self.cmd("./niriflow", "xwayland", "--rollback")
        self.assertNotIn("xwayland/launch", rule.read_text())
        self.cmd("./restore.sh", "--latest")
        self.assertIn("xwayland/launch", rule.read_text())
        self.assertEqual(before, path.read_text())
        path.write_text(before + '\nxwayland-satellite { path "/personal"; }\n')
        self.cmd("python3", "-IB", tool, "enable", str(exe), ok=False)
        self.assertIn("/personal", path.read_text())

    def test_xwayland_full_backup(self):
        exe = self.temp / "satellite"
        exe.write_text("#!/bin/sh\nexit 0\n")
        self.env["NIRIFLOW_XWAYLAND"] = str(exe)
        self.cmd("python3", "-IB", "core/installer.py")
        self.assertTrue((self.home / install.XWAYLAND[1]).exists())
        self.cmd("./restore.sh", "--latest")
        for relative in install.XWAYLAND:
            self.assertFalse((self.home / relative).exists())

    def test_terminal_only(self):
        (self.home / "update-ok").touch()
        cfg = self.home / sync.NIRI
        cfg.write_text(cfg.read_text() + "\n// keep my layout\n")
        settings = self.home / sync.DMS
        settings.write_text("{}")
        self.cmd("./install.sh", "--terminal-only", "--terminal", "ghostty")
        self.assertEqual(settings.read_text(), "{}")
        self.assertIn("// keep my layout", cfg.read_text())
        self.assertIn('TERMINAL "ghostty"', cfg.read_text())
        self.assertIn("ghostty", (self.home / "transactions").read_text())
        self.assertNotIn("kitty", (self.home / "transactions").read_text())
        self.cmd("./restore.sh", "--latest")
        self.assertIn('TERMINAL "kitty"', cfg.read_text())

    def test_kitty_style_and_restore(self):
        main = self.home / install.KITTY_CONFIG
        theme = self.home / install.KITTY_THEME
        self.assertEqual(main.read_text(), "include niri-dms.conf\ninclude ../niriflow/fonts/kitty.conf\n")
        self.assertRegex(theme.read_text(), r"background_opacity\s+0\.85")
        self.assertIn('match app-id="^kitty$"', (self.home / sync.NIRI).read_text())
        main.write_text("font_size 14\n")
        theme.write_text("# old theme\n")
        self.cmd("./install.sh", "--config-only")
        self.assertEqual(main.read_text(), "include niri-dms.conf\nfont_size 14\ninclude ../niriflow/fonts/kitty.conf\n")
        self.cmd("./install.sh", "--config-only")
        self.assertEqual(main.read_text().count("include niri-dms.conf"), 1)
        first = next(p for p in self.backups.iterdir()
                     if (p / install.KITTY_THEME).is_file()
                     and (p / install.KITTY_THEME).read_text() == "# old theme\n")
        self.cmd("./restore.sh", first.name)
        self.assertEqual(main.read_text(), "font_size 14\n")
        self.assertEqual(theme.read_text(), "# old theme\n")

    def test_sync_keeps_personal_dock_pins_local(self):
        path = self.home / sync.DMS
        data = install.read(path)
        dock = data["dockConfigs"][0]
        dock["order"] = ["dock_launcher", "pin:private.app", "pin:folder:personal",
                         "dock_apps", "orphan", "dock_trash"]
        dock["iconSize"] = 52
        install.write(path, data)
        exported = json.loads(sync.changes(self.home, self.repo)[sync.DMS][1])
        public = exported["dockConfigs"][0]
        self.assertEqual(public["order"], install.read(self.repo / sync.DMS)["dockConfigs"][0]["order"])
        self.assertEqual(public["iconSize"], 52)
        self.assertEqual(install.read(path), data)

    def test_control_center_and_notification_privacy(self):
        widgets = install.read(self.home / sync.DMS)["controlCenterWidgets"]
        row = sorted((w["col"], w["w"], w["id"]) for w in widgets
                     if w["enabled"] and w["row"] == 7)
        self.assertEqual(row, [(0, 3.5, "plugin_remoteDesktop"), (3.5, 3.5, "screenshot")])
        rules = self.home / ".config/niri/dms/layout.kdl"
        self.assertIn('match namespace="^dms:notification-popup$"', rules.read_text())
        self.assertIn('block-out-from "screencast" kind="hide"', rules.read_text())
        niri = self.temp / "bin/niri"
        niri.write_text(niri.read_text().replace("26.12", "26.04"))
        self.cmd("./install.sh", "--config-only")
        self.assertIn('block-out-from "screencast"', rules.read_text())
        self.assertNotIn('kind="hide"', rules.read_text())

    def test_lock_screen_layout(self):
        prefs = install.read(self.home / sync.DMS)
        positions = install.read(self.home / install.SESSION)["desktopWidgetInstancePositions"]
        for key in ("lockScreenWidgetInstances", "greeterWidgetInstances"):
            widgets = {item["id"]: item for item in prefs[key]}
            self.assertIn("lock_auth", widgets)
            self.assertTrue(widgets["lock_clock"]["config"]["showDigitalSeconds"])
            self.assertTrue(widgets["lock_clock"]["config"]["showDate"])
            self.assertEqual(widgets["lock_power"]["config"]["shape"], "cookie9")
            self.assertLessEqual(positions.keys(), widgets.keys())
        template = install.read(self.repo / install.SESSION)
        self.assertEqual(set(template), {"desktopWidgetInstancePositions", "themeModeAutoMode",
                                        "terminalOverride", "dockPins", "configVersion"})

    def test_search_binding_upgrade(self):
        binds = self.home / plugins.SEARCH_BIND
        old = "binds {\n    " + plugins.OLD_BIND + '\n    Mod+I { spawn "kitty"; }\n}\n'
        binds.write_text(old)
        self.cmd("python3", "-IB", "core/installer.py", "--search-only")
        self.assertIn("flowSearch/launcher.py", binds.read_text())
        self.assertIn("Mod+I", binds.read_text())
        self.assertEqual(binds.read_text().count("Ctrl+period"), 1)
        self.assertIn("launcher.py emoji", binds.read_text())
        self.cmd("./restore.sh", "--latest")
        self.assertEqual(binds.read_text(), old)
        custom = old.replace("spotlight", "custom")
        binds.write_text(custom)
        self.cmd("python3", "-IB", "core/installer.py", "--search-only")
        self.assertEqual(binds.read_text(), custom)

    def test_emoji_binding_upgrade_keeps_custom_keys(self):
        path = self.home / plugins.SEARCH_BIND
        before = path.read_text()
        self.assertEqual(before.count("Ctrl+period"), 1)
        legacy = "".join(line for line in before.splitlines(True) if "launcher.py emoji" not in line)
        legacy = legacy.replace("Ctrl+space", "Alt+I")
        path.write_text(legacy)
        self.cmd("python3", "-IB", "core/installer.py", "--search-only")
        self.assertIn("Alt+I", path.read_text())
        self.assertEqual(path.read_text().count("Ctrl+period"), 1)
        self.cmd("python3", "-IB", "core/installer.py", "--search-only")
        self.assertEqual(path.read_text().count("Ctrl+period"), 1)
        custom = legacy.replace("binds {", 'binds {\n    Ctrl+period { spawn "other"; }')
        path.write_text(custom)
        self.cmd("python3", "-IB", "core/installer.py", "--search-only")
        self.assertEqual(path.read_text(), custom)
        path.write_text(legacy)
        main = self.home / sync.NIRI
        main.write_text(main.read_text() + '\nbinds {\n    Ctrl+period { spawn "other"; }\n}\n')
        self.cmd("python3", "-IB", "core/installer.py", "--search-only")
        self.assertEqual(path.read_text(), legacy)

    def test_search_sync_is_scoped_and_reversible(self):
        path = self.home / plugins.SETTINGS
        self.assertTrue(install.read(path)["flowSearch"]["enabled"])
        data = install.read(path)
        data["flowSearch"] = {"enabled":False,"trigger":"mine"}
        install.write(path, data)
        self.cmd("./install.sh","--config-only")
        self.assertEqual(install.read(path)["flowSearch"],data["flowSearch"])
        config = self.home / ".config/niriflow/search.json"
        config.parent.mkdir(parents=True, exist_ok=True)
        config.write_text('{"folders":{"/private":"names"}}')
        self.cmd("python3","-IB","core/installer.py","--search-only")
        self.assertEqual(install.read(path)["flowSearch"],{"enabled":True,"trigger":"mine"})
        self.cmd("./restore.sh","--latest")
        self.assertEqual(install.read(path)["flowSearch"],data["flowSearch"])
        self.assertIn("/private",config.read_text())
        self.assertNotIn("/private", self.cmd("./sync.sh"))

    def test_pre_search_backup_targets(self):
        folder = self.temp / "old-plugins"
        folder.mkdir()
        for layout in (plugins.TARGETS, install.UPDATE_TARGETS):
            old = tuple(p for p in layout if p not in plugins.SEARCH_TARGETS)
            install.write(folder / "manifest.json", dict.fromkeys(old,False))
            self.assertEqual(install.backup_targets(folder),old)

    def test_plugin_checks_cover_all_entry_points(self):
        folder = self.home / plugins.DIRECTORY / "flowSearch"
        path = folder / "plugin.json"
        manifest = install.read(path)
        manifest["components"] = {"launcher": "X.qml", "widget": "../displayOutput/X.qml"}
        install.write(path, manifest)
        with self.assertRaisesRegex(ValueError, "components.widget"):
            plugins.verify(self.home)
        self.assertIn("components.widget", self.cmd("./update.sh", "--check", ok=False))
        manifest["components"]["widget"] = "X.qml"
        manifest["requires_dms"] = ">=9.0.0"
        install.write(path, manifest)
        self.assertIn("要求 DMS", self.cmd("./update.sh", "--check", ok=False))

    def test_plugins_only_and_recovery(self):
        self.assertEqual(plugins.verify(self.home), self.revision)
        bars = install.read(self.home / sync.DMS)["barConfigs"]
        main = next(bar for bar in bars if bar["id"] == "default")
        self.assertEqual(main["leftWidgets"][:3],
                         ["launcherButton", "workspaceSwitcher", "remoteDesktop"])
        self.assertEqual(json.dumps(bars).count('"remoteDesktop"'), 1)
        widgets = install.read(self.home / sync.DMS)["controlCenterWidgets"]
        self.assertEqual([w["id"] for w in widgets].count("plugin_remoteDesktop"), 1)
        self.cmd("./restore.sh", "--latest")
        old = self.home / plugins.DIRECTORY / "displayOutput"
        old.mkdir(parents=True, exist_ok=True)
        (old / "old.qml").write_text("old")
        original = {"lockfileVersion": 1, "plugins": {"other": {"repo": "keep"},
                    "displayOutput": {"repo": "upstream"}}}
        install.write(self.home / plugins.LOCK, original)
        prefs = self.home / sync.PLUGINS
        prefs.write_text('{"displayOutput":{"enabled":false}}')
        self.cmd("./install.sh", "--plugins-only")
        self.assertEqual(plugins.verify(self.home), self.revision)
        self.assertEqual(install.read(self.home / plugins.LOCK)["plugins"]["other"], {"repo": "keep"})
        self.assertFalse(install.read(prefs)["displayOutput"]["enabled"])
        self.assertFalse((self.home / sync.NIRI).exists())
        self.cmd("./restore.sh", "--latest")
        self.assertTrue((old / "old.qml").is_file())
        self.assertEqual(install.read(self.home / plugins.LOCK), original)
        self.assertFalse((self.home / plugins.CHECKOUT).exists())
        self.cmd("./restore.sh", "--latest")
        self.assertEqual(plugins.verify(self.home), self.revision)

    def test_refuse_changed_checkout_and_bad_pin(self):
        local = self.home / plugins.CHECKOUT / "displayOutput/X.qml"
        local.write_text("local modification")
        self.cmd("./install.sh", "--plugins-only", ok=False)
        self.assertEqual(local.read_text(), "local modification")
        lock = install.read(self.repo / plugins.LOCK)
        lock["plugins"]["displayOutput"]["commit"] = "a" * 40
        install.write(self.repo / plugins.LOCK, lock)
        self.assertIn("锁定版本不一致", self.cmd("./install.sh", "--plugins-only", ok=False))
        self.assertEqual(plugins.verify(self.home), self.revision)

    def test_snapshot_integrity_and_recovery(self):
        cfg = self.home / sync.NIRI
        original = cfg.read_bytes()
        self.cmd("./update.sh", "--backup-only")
        newest = self.cmd("./restore.sh", "--list").split()[0]
        cfg.write_text("// local edit")
        self.cmd("./restore.sh", newest)
        self.assertEqual(cfg.read_bytes(), original)
        self.cmd("./restore.sh", "--latest")
        self.assertEqual(cfg.read_text(), "// local edit")
        (self.backups / newest / sync.NIRI).write_text("damaged")
        self.cmd("./restore.sh", newest, ok=False)
        self.assertEqual(cfg.read_text(), "// local edit")
        self.cmd("./restore.sh", "../escape", ok=False)

    def test_old_registry_migration_round_trip(self):
        root = self.home / plugins.DIRECTORY
        checkout = self.home / plugins.CHECKOUT
        old = self.home / plugins.OLD_CHECKOUT
        checkout.rename(old)
        self.cmd("git", "-C", str(old), "remote", "set-url", "origin", plugins.OLD_URL)
        lock = install.read(self.home / plugins.LOCK)
        for name in plugins.IDS:
            lock["plugins"][name]["repo"] = plugins.OLD_URL
            link = root / name
            link.unlink()
            link.symlink_to(Path(".repos") / plugins.OLD_ID / name)
            link.with_suffix(".meta").write_text(f"repo={plugins.OLD_URL}\npath={name}\nrepodir={plugins.OLD_ID}")
        install.write(self.home / plugins.LOCK, lock)
        (old / "unsaved").touch()
        self.cmd("./niriflow", "migrate", ok=False)
        self.assertTrue((old / "unsaved").exists())
        (old / "unsaved").unlink()
        self.cmd("./niriflow", "migrate")
        self.assertFalse(old.exists())
        self.assertEqual(plugins.verify(self.home), self.revision)
        self.cmd("./restore.sh", "--latest")
        self.assertTrue(old.is_dir())
        self.assertFalse(checkout.exists())
        self.assertEqual(install.read(self.home / plugins.LOCK), lock)
        self.assertTrue((root / "remoteDesktop/rdp.py").is_file())

    def test_legacy_backup_location(self):
        old = self.home / ".local/state/niri-dms-backups"
        self.backups.rename(old)
        name = next(old.iterdir()).name
        self.assertIn(name, self.cmd("./restore.sh", "--list"))
        self.cmd("./restore.sh", name)
        self.assertFalse((self.home / sync.NIRI).exists())
        self.assertTrue(self.backups.exists())

    def test_unverified_update_stops_before_upgrade(self):
        (self.home / "update-ok").touch()
        for name, body in {"dnf": 'echo "dms 3.0.0"; echo "niri 26.12"',
                           "apt-cache": 'echo "Candidate: 3.0.0"',
                           "checkupdates": 'echo "dux-shell 2.2.1 -> 3.0.0"'}.items():
            (self.temp / "bin" / name).write_text("#!/bin/sh\n"+body+"\n")
        self.assertIn("稳定通道", self.cmd("./update.sh", ok=False))
        log = self.home / "transactions"
        if log.exists():
            self.assertEqual(log.read_text().strip(), "apt-get update")
        self.cmd("./update.sh", "--channel", "experimental")
        self.assertTrue(log.exists())

    def test_legacy_backup(self):
        path = self.temp / "legacy"
        path.mkdir()
        for targets in (install.LEGACY_TARGETS, install.PRE_KITTY_TARGETS,
                        install.PRE_KITTY_TARGETS + install.UPDATE_EXTRAS,
                        install.PRE_SPLIT_TARGETS, install.PRE_SPLIT_TARGETS + install.UPDATE_EXTRAS,
                        install.PRE_STYLE_TARGETS, install.PRE_STYLE_TARGETS + install.UPDATE_EXTRAS,
                        install.PRE_CHOICE_TARGETS, install.PRE_CHOICE_TARGETS + install.UPDATE_EXTRAS):
            install.write(path / "manifest.json", dict.fromkeys(targets, False))
            self.assertEqual(install.backup_targets(path), targets)

    def test_update_never_redeploys(self):
        cfg = self.home / sync.NIRI
        cfg.write_text(cfg.read_text() + "\n// custom\n")
        self.cmd("./update.sh", "--check")
        self.cmd("./update.sh", "--dry-run")
        self.assertEqual(len(list(self.backups.iterdir())), 1)
        self.cmd("./update.sh", ok=False)
        self.assertEqual(len(list(self.backups.iterdir())), 2)
        (self.home / "update-ok").touch()
        self.cmd("./update.sh")
        self.assertTrue((self.home / "transactions").is_file())
        self.assertEqual(len(list(self.backups.iterdir())), 3)
        self.assertTrue(cfg.read_text().endswith("// custom\n"))
        (self.home / ".config/dms/plugins/remoteDesktop/plugin.json").write_text("{}")
        self.cmd("./update.sh", "--check", ok=False)

    def test_dashboard_and_palette_sync(self):
        path = self.home / sync.DMS
        prefs = install.read(path)
        prefs.update(dashCards=[{"id": "calendar", "w": 2}], reduceMotion=True,
                     dashOptions={"personal": "local only"}, audioVisualizerEnabled=False)
        install.write(path, prefs)
        colors = self.home / sync.PALETTE
        palette = install.read(colors)
        palette["colors"]["dark"]["primary"] = "#123abc"
        install.write(colors, palette)
        delta = sync.changes(self.home, self.repo)
        synced = json.loads(delta[sync.DMS][1])
        self.assertEqual(synced["dashCards"], prefs["dashCards"])
        self.assertTrue(synced["reduceMotion"])
        self.assertFalse(synced["audioVisualizerEnabled"])
        self.assertNotIn("local only", delta[sync.DMS][1])
        self.assertEqual(json.loads(delta[sync.PALETTE][1]), palette)
        prefs["dashCards"][0]["note"] = "private text"
        install.write(path, prefs)
        with self.assertRaises(ValueError):
            sync.changes(self.home, self.repo)
        del prefs["dashCards"][0]["note"]
        install.write(path, prefs)
        palette["colors"]["dark"]["primary"] = "arbitrary data"
        install.write(colors, palette)
        with self.assertRaises(ValueError):
            sync.changes(self.home, self.repo)

    def test_private_data_and_links(self):
        path = self.home / sync.DMS
        prefs = json.loads(path.read_text())
        prefs.update({"weatherLocation": "never publish this", "screenshotDir": "/home/test",
                      "clipboardHistory": ["new secret"], "fontFamily": "Demo Font"})
        path.write_text(json.dumps(prefs))
        (self.home / install.SESSION).write_text("unrelated")
        out = self.cmd("./sync.sh")
        self.assertIn("Demo Font", out)
        self.assertNotIn("never publish", out)
        self.assertNotIn("new secret", out)
        self.assertNotIn("/home/test", out)
        cfg = self.home / sync.NIRI
        cfg.write_text(cfg.read_text() + '\nspawn "demo" "--token" "do-not-print"\n')
        self.assertNotIn("do-not-print", self.cmd("./sync.sh", ok=False))
        cfg.unlink()
        cfg.symlink_to(self.temp / "other")
        self.cmd("./sync.sh", ok=False)

    def test_preview_and_push(self):
        self.repo = self.temp / "copy"
        self.repo.mkdir()
        for name in ("sync.sh",):
            shutil.copy2(ROOT / name, self.repo / name)
        shutil.copytree(ROOT / "core", self.repo / "core")
        shutil.copytree(ROOT / "compatibility", self.repo / "compatibility")
        shutil.copytree(ROOT / ".config", self.repo / ".config")
        shutil.copytree(ROOT / "modules", self.repo / "modules", ignore=shutil.ignore_patterns("__pycache__"))
        origin = str(self.temp / "bare.git")
        self.cmd("git", "init", "-b", "main")
        self.cmd("git", "add", ".")
        self.cmd("git", "commit", "-m", "test")
        self.cmd("git", "init", "--bare", "-b", "main", origin)
        self.cmd("git", "remote", "add", "origin", origin)
        self.cmd("git", "push", "origin", "main")
        start = self.cmd("git", "rev-parse", "HEAD")
        cfg = self.home / sync.NIRI
        cfg.write_text(cfg.read_text() + "\n// personal binding\n")
        self.assertIn("personal binding", self.cmd("./sync.sh"))
        self.cmd("./sync.sh", "--push", answer="no\n")
        self.assertEqual(self.cmd("git", "rev-parse", "HEAD"), start)
        self.assertFalse(self.cmd("git", "status", "--porcelain"))
        self.cmd("./sync.sh", "--push", answer="PUSH\n")
        self.assertIn("personal binding", self.cmd("git", "--git-dir", origin, "show", "main:" + sync.NIRI))
        self.assertFalse(self.cmd("git", "status", "--porcelain"))


if __name__ == "__main__":
    unittest.main()
