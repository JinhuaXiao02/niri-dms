"""Install the portable subset of the snapshot. Invoked by install.sh."""
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import plugins as plugin_sources, compatibility, resources, first_login
from core.backup import (ROOT, HOME, BACKUP_ROOTS, SESSION, CONFIG_FILES, EXTRAS, CURSOR,
                         PRE_STYLE_TARGETS, copy, read, write, current, backup_targets, deploy)
from modules.terminals import config as terminals
from modules.shell import config as shell
from modules.fastfetch import config as fetch
from modules.fonts import config as fonts
from modules.fcitx5 import config as fcitx
from modules.appearance import config as appearance


def stage_search_binding(stage):
    # Upgrade only the known DMS or NiriFlow launcher line. Keep custom keys.
    name = plugin_sources.SEARCH_BIND
    live = HOME / name
    if not live.is_file() or live.is_symlink() or not live.resolve().is_relative_to(HOME):
        return ()
    text = live.read_text()
    lines = text.splitlines(keepends=True)
    rules = (ROOT / name).read_text().splitlines()
    search, = [line.strip() for line in rules if 'flowSearch/launcher.py"' in line]
    emoji, = [line.strip() for line in rules if "flowSearch/launcher.py emoji" in line]
    suffix = search.split(" ", 1)[1]
    managed = [i for i, line in enumerate(lines)
               if line.strip() == plugin_sources.OLD_BIND or
               re.fullmatch(r"[\w+]+ " + re.escape(suffix), line.strip())]
    if len(managed) != 1:
        print("保留自定义快捷键。可用 niriflow search open 或 niriflow emoji 打开。")
        return ()
    i = managed[0]
    lines[i] = lines[i].replace(plugin_sources.OLD_BIND, search)
    main = HOME / ".config/niri/config.kdl"
    files = [*live.parent.glob("*.kdl"), main]
    bound = re.compile(r"(?im)^\s*(?:ctrl|control)\+(?:period|\.)[ \t{]")
    if not any(f.is_file() and bound.search(f.read_text()) for f in files):
        indent = lines[i][:len(lines[i]) - len(lines[i].lstrip())]
        lines.insert(i + 1, indent + emoji + "\n")
    elif emoji not in text:
        print("Ctrl+. 已有绑定，保留原配置。可运行 niriflow emoji。")
    result = "".join(lines)
    if result == text:
        return ()
    target = stage / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(result)
    subprocess.run(["niri", "validate", "-c", str(target)], check=True)
    if main.is_file():
        # Validate includes and duplicate bindings across fragments as well.
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            for item in main.parent.iterdir():
                if item.name not in ("dms", "config.kdl"):
                    (tree / item.name).symlink_to(item)
            (tree / "dms").mkdir()
            for item in live.parent.iterdir():
                (tree / "dms" / item.name).symlink_to(target if item == live else item)
            candidate = tree / "config.kdl"
            candidate.write_text(main.read_text())
            subprocess.run(["niri", "validate", "-c", str(candidate)], check=True)
    if text != live.read_text():
        raise ValueError("快捷键已变化，请重新运行")
    return (name,)


def prepare(stage, default):
    retire = plugin_sources.stage_plugins(ROOT, HOME, stage)
    for name in CONFIG_FILES:
        if name == CURSOR:
            resources.stage_cursor(stage / name)
        else:
            copy(ROOT / EXTRAS.get(name, name), stage / name)
    config = stage / ".config/niri/config.kdl"
    xwayland = os.getenv("NIRIFLOW_XWAYLAND")
    if xwayland:
        from modules.xwayland.manage import stage_files
        from core.backup import XWAYLAND
        stage_files(stage, None if xwayland == "cached" else Path(xwayland))
        retire = XWAYLAND + retire
    text = config.read_text()
    if not shutil.which("playerctl"):
        print("未检测到 playerctl。保留媒体键绑定，安装后才能使用播放/暂停、停止、上一首和下一首。")
    if not (shutil.which("cliphist") and shutil.which("wl-paste")):
        text = text.replace('spawn-sh-at-startup "wl-paste --watch cliphist store"', '')
    if '/home/' in text or 'render-drm-device' in text:
        raise ValueError("发现未处理的主机路径")
    config.write_text(terminals.configure_niri(text, default))
    # DMS may later regenerate this include. Keep the new machine's own layout.
    layout = ".config/niri/dms/outputs.kdl"
    if (HOME / layout).is_file():
        (stage / layout).write_bytes((HOME / layout).read_bytes())
    name = ".config/dms/plugin_settings.json"
    path = stage / name
    data = read(path)
    old = current(name)
    plugin = data["displayOutput"]
    for key in ("workspaceHome", "layoutHome"):
        plugin.pop(key, None)
    # Keep unrelated plugin settings and respect an explicit opt-out.
    for key in ("remoteDesktop", "flowSearch", "flowUpdate"):
        data[key].update(old.get(key, {}))
    data = {**old, **data, "displayOutput": {**old.get("displayOutput", {}), **plugin}}
    write(path, data)

    # Don't replace personal data, wallpaper or monitor IDs on the destination.
    data = current(SESSION)
    source = read(stage / SESSION)
    for key in ("desktopWidgetInstancePositions", "themeModeAutoMode", "dockPins"):
        data[key] = source[key]
    data["terminalOverride"] = default
    data.setdefault("configVersion", source["configVersion"])
    settings = stage / ".config/dms/settings.json"
    prefs = read(settings)
    # Nautilus is optional on Fedora and Debian-based systems.
    if not shutil.which("nautilus"):
        pins = data["dockPins"]["dock"]
        data["dockPins"]["dock"] = [app for app in pins if app != "org.gnome.Nautilus"]
        for dock in prefs.get("dockConfigs", []):
            if "order" in dock:
                dock["order"] = [item for item in dock["order"] if item != "pin:org.gnome.Nautilus"]
    write(stage / SESSION, data)
    previous = current(".config/dms/settings.json")
    prefs["screenshotDir"] = previous.get("screenshotDir", "~/Pictures/Screenshots")
    # Keep explicit opt-outs and real custom themes. Older templates selected
    # "custom" without any theme file, which left Matugen without a color source.
    for key in ("matugenTemplateFcitx5", "runDmsMatugenTemplates", "generateThemeAtStartup"):
        if key in previous:
            prefs[key] = previous[key]
    if previous.get("currentThemeName") and (previous["currentThemeName"] != "custom"
                                             or previous.get("customThemeFile")):
        for key in ("currentThemeCategory", "currentThemeName", "customThemeFile", "registryThemeVariants"):
            if key in previous:
                prefs[key] = previous[key]
    write(settings, prefs)
    for path in (stage / ".local/bin").iterdir():
        path.chmod(0o755)
    for p in stage.rglob("*.json"):
        read(p)
    result = subprocess.check_output(["dms", "version"], text=True, stderr=subprocess.STDOUT)
    niri = subprocess.check_output(["niri", "--version"], text=True)
    # Older Niri versions support redaction, but not kind="hide" (since 26.12).
    if tuple(map(int, compatibility.number(niri).split(".")[:2])) < (26, 12):
        rules = stage / ".config/niri/dms/layout.kdl"
        rules.write_text(rules.read_text().replace('block-out-from "screencast" kind="hide"',
                                                    'block-out-from "screencast"'))
    subprocess.run(["niri", "validate", "-c", str(config)], check=True)
    compatibility.assess([niri, result], "stable", enforce=False)
    print("配置检查通过。", result.strip())
    return retire + appearance.stage_files(ROOT, stage) + first_login.stage_defaults(ROOT, HOME, stage)


def reload_units():
    if shutil.which("systemctl") and os.environ.get("XDG_RUNTIME_DIR"):
        result = subprocess.run(["systemctl", "--user", "daemon-reload"], check=False)
        if result.returncode:
            print("用户服务将在下次登录时重新载入。")


def check_home():
    os.umask(0o077)
    if os.geteuid() == 0:
        raise ValueError("请勿使用 root 运行")
    for var, sub in (("XDG_CONFIG_HOME", ".config"), ("XDG_STATE_HOME", ".local/state")):
        if os.getenv(var) and Path(os.environ[var]).resolve() != (HOME / sub).resolve():
            raise ValueError(f"当前仅支持默认的 {var} 路径")


def main(args):
    check_home()
    if args[:1] == ["--restore"] and len(args) == 2:
        backup = Path(args[1]).expanduser().resolve()
        if backup.parent not in [folder.resolve() for folder in BACKUP_ROOTS]:
            raise ValueError(f"请指定 {BACKUP_ROOTS[0]} 下的备份目录")
        targets = backup_targets(backup)
        deploy(backup, targets, "恢复前")
        if shell.LIB in targets or targets == shell.STYLE_FILES:
            # Restored templates retain their old mtime, but prompt hooks only
            # regenerate the cache when the template is newer.
            template = HOME / shell.LIB / "starship.toml"
            if template.is_file() and not template.is_symlink() and not template.parent.is_symlink():
                template.touch()
        if targets != shell.STYLE_FILES and not (fetch.LIB in targets and SESSION not in targets):
            reload_units()
        if appearance.LIB in targets:
            appearance.activate(HOME)
        print("已恢复备份。")
        return
    if args == ["--appearance-only"]:
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp).resolve()
            deploy(stage, appearance.stage_files(ROOT, stage), "外观同步部署前")
            reload_units()
            appearance.activate(HOME)
            print("已部署外观同步模块。")
        return
    if args == ["--fcitx5-only"]:
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp).resolve()
            targets = fcitx.stage_defaults(HOME, stage)
            if fcitx.FALLBACK in targets:
                targets += fcitx.upgrade_startup(ROOT, HOME, stage)
            if targets:
                deploy(stage, targets, "输入法配置前")
                fcitx.message("输入法配置已保存，下次登录时生效。", "Fcitx5 configured. Log in again to apply.")
            else:
                fcitx.message("没有需要新增的输入法配置。", "No Fcitx5 defaults to add.")
        return
    if args == ["--fonts-only"]:
        apps, _ = terminals.selection()
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp).resolve()
            selected = fonts.stage_profile(ROOT, HOME, stage)
            if selected:
                targets = selected + fonts.apply_desktop(HOME, stage, apps, standalone=True)
                deploy(stage, targets, "字体切换前")
                print("字体已配置，重新登录后生效。")
            else:
                print("保留现有字体。")
        return
    if args == ["--style-only"]:
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp).resolve()
            shell.stage_style(ROOT, HOME, stage, installed=True)
            deploy(stage, shell.STYLE_FILES, "提示符样式切换前")
        print("已更新 Starship 样式。下次显示提示符时生效。")
        return
    if args == ["--shell-only"]:
        apps, _ = terminals.selection()
        if os.getenv("NIRIFLOW_SHELL") != "rollback":
            for app in apps:
                if not shutil.which(app):
                    raise ValueError(f"未安装 {app}，请先安装终端")
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp).resolve()
            targets = shell.prepare(ROOT, HOME, stage, apps, standalone=True)
            if targets:
                deploy(stage, targets, "Fastfetch 配置前" if fetch.LIB in targets else "终端 Shell 配置前")
                print("已更新终端启动设置，新开终端生效。登录 Shell 不变。")
            else:
                print("保留现有 Shell 和提示符。")
        return
    if args in (["--plugins-only"], ["--search-only"]):
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp).resolve()
            retire = plugin_sources.stage_plugins(ROOT, HOME, stage)
            targets = plugin_sources.TARGETS
            if args == ["--search-only"]:
                prefs = current(plugin_sources.SETTINGS)
                prefs.setdefault("flowSearch", {})["enabled"] = True
                write(stage / plugin_sources.SETTINGS, prefs)
                targets += (plugin_sources.SETTINGS,) + stage_search_binding(stage)
            targets += first_login.stage_defaults(ROOT, HOME, stage, command_only=True)
            deploy(stage, targets + retire, "插件同步前")
        print("插件已部署，保留已有桌面设置。")
        return
    if args not in ([], ["--config-only"], ["--check"], ["--terminal-only"]):
        raise ValueError("请运行 ./install.sh --help")
    apps, default = terminals.selection()
    for cmd in ("dms", "niri", *apps):
        if not shutil.which(cmd):
            raise ValueError(f"缺少 {cmd}，请先安装依赖")
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp).resolve()
        selected = terminals.prepare(ROOT, HOME, stage, apps, default)
        selected += fonts.stage_profile(ROOT, HOME, stage)
        selected += shell.prepare(ROOT, HOME, stage, apps)
        if args == ["--terminal-only"]:
            fonts.reuse_terminal(HOME, stage, apps)
            config = stage / terminals.NIRI
            config.parent.mkdir(parents=True, exist_ok=True)
            text = terminals.configure_niri((HOME / terminals.NIRI).read_text(), default)
            rule = r'match app-id=r#"^com\.mitchellh\.ghostty$"#'
            if rule not in text:
                text += '\nwindow-rule {\n    ' + rule + '\n    opacity 1.0\n    background-effect { blur true; }\n}\n'
            config.write_text(text)
            (config.parent / "dms").symlink_to(HOME / ".config/niri/dms", target_is_directory=True)
            subprocess.run(["niri", "validate", "-c", str(config)], check=True)
            data = current(SESSION)
            data["terminalOverride"] = default
            (stage / SESSION).parent.mkdir(parents=True, exist_ok=True)
            write(stage / SESSION, data)
            deploy(stage, terminals.ONLY + selected, "切换终端前")
            print("终端已配置，默认使用", default)
            return
        retire = prepare(stage, default)
        fonts.apply_desktop(HOME, stage, apps)
        if args != ["--check"]:
            deploy(stage, PRE_STYLE_TARGETS + selected + retire)
            reload_units()
            appearance.activate(HOME)
            if not args:
                print("桌面配置部署完成。")
            elif (shutil.which("kmscon-launch-gui") and shutil.which("niri-session")
                    and not Path("/etc/systemd/system/display-manager.service").exists()):
                print("安装完成。在本地 kmscon 终端运行 kmscon-launch-gui niri-session 启动桌面。")
            else:
                print("安装完成。请在登录界面选择 Niri。")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        sys.exit(f"未完成: {error}")
