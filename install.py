"""Install the portable subset of the snapshot. Invoked by install.sh."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import plugin_sources
from modules.terminals import config as terminals

HOME = Path.home().resolve()
BACKUPS = HOME / ".local/state/niri-dms-backups"
SESSION = terminals.SESSION
EXTRAS = {
    ".local/bin/niri-dms-start": "portable/niri-dms-start",
    ".config/systemd/user/dms.service.d/90-niri-only.conf": "portable/90-niri-only.conf",
}
LEGACY_TARGETS = (
    *EXTRAS,
    ".config/niri/config.kdl", ".config/niri/dms",
    ".config/dms/settings.json", ".config/dms/plugin_settings.json",
    ".config/dms/plugins.lock.json", ".config/dms/plugins/displayOutput",
    ".config/dms/.firstlaunch", ".config/dms/.changelog-2.2",
    ".local/bin/dms-open-cheatsheet", ".local/bin/niri-workspace-tab",
    ".icons/Bibata-Modern-Ice", ".local/state/dms/dms-colors.json", SESSION,
)
PRE_KITTY_TARGETS = LEGACY_TARGETS + (".config/dms/plugins/remoteDesktop",)
TERMINALS = terminals.LIST
PRE_SPLIT_TARGETS = PRE_KITTY_TARGETS + (TERMINALS,)
CONFIG_FILES = tuple(name for name in PRE_KITTY_TARGETS if name not in plugin_sources.TARGETS)
PRE_STYLE_TARGETS = CONFIG_FILES + (TERMINALS,) + plugin_sources.TARGETS
KITTY_THEME, KITTY_CONFIG = terminals.KITTY
PRE_CHOICE_TARGETS = PRE_STYLE_TARGETS + terminals.KITTY
TARGETS = PRE_CHOICE_TARGETS + (terminals.SELECTION, terminals.BAR) + terminals.GHOSTTY + terminals.MAINS
UPDATE_EXTRAS = (
    ".config/dms/monitors.json",
    ".local/bin/niri-select-gpu",
    ".config/systemd/user/niri.service.d/30-render-device.conf",
)
UPDATE_TARGETS = TARGETS + UPDATE_EXTRAS


def exists(p):
    return p.is_symlink() or p.exists()


def copy(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_symlink():
        dst.symlink_to(os.readlink(src))
    elif src.is_dir():
        shutil.copytree(src, dst, symlinks=True)
    else:
        shutil.copy2(src, dst)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    path.chmod(0o600)


def current(name):
    path = HOME / name
    data = read(path) if path.is_file() else {}
    if not isinstance(data, dict):
        raise ValueError(f"已有文件格式异常，未覆盖 {path}")
    return data


def prepare(stage, default):
    plugin_sources.stage_plugins(ROOT, HOME, stage)
    for name in CONFIG_FILES:
        copy(ROOT / EXTRAS.get(name, name), stage / name)
    config = stage / ".config/niri/config.kdl"
    text = config.read_text().replace(
        'spawn-at-startup "/home/geshaw/.local/bin/dms-open-cheatsheet"',
        'spawn-sh-at-startup "exec ~/.local/bin/dms-open-cheatsheet"')
    text = text.replace('spawn-at-startup "dms" "run"',
                        'spawn-sh-at-startup "exec ~/.local/bin/niri-dms-start"')
    text = re.sub(r'(?m)^ *render-drm-device .*\n', '', text)
    if not (shutil.which("cliphist") and shutil.which("wl-paste")):
        text = text.replace('spawn-sh-at-startup "wl-paste --watch cliphist store"', '')
    if '/home/geshaw' in text or 'render-drm-device' in text:
        raise ValueError("发现未处理的主机路径")
    config.write_text(terminals.configure_niri(text, default))
    # DMS may later regenerate this include. Keep the new machine's own layout.
    layout = ".config/niri/dms/outputs.kdl"
    if (HOME / layout).is_file():
        (stage / layout).write_bytes((HOME / layout).read_bytes())
    else:
        (stage / layout).write_text("// Use niri output discovery until DMS saves a layout.\n")
    name = ".config/dms/plugin_settings.json"
    path = stage / name
    data = read(path)
    old = current(name)
    plugin = data["displayOutput"]
    for key in ("workspaceHome", "layoutHome"):
        plugin.pop(key, None)
    # Keep unrelated plugin settings and respect an explicit opt-out.
    data["remoteDesktop"].update(old.get("remoteDesktop", {}))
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
    prefs["screenshotDir"] = current(".config/dms/settings.json").get("screenshotDir", "~/Pictures/Screenshots")
    write(settings, prefs)
    for path in (stage / ".local/bin").iterdir():
        path.chmod(0o755)
    for p in stage.rglob("*.json"):
        read(p)
    for p in (stage / ".icons/Bibata-Modern-Ice/cursors").iterdir():
        if p.resolve(strict=True).parent != p.parent or p.read_bytes()[:4] != b"Xcur":
            raise ValueError(f"光标文件或链接损坏，请使用 git clone 获取仓库: {p.name}")
    result = subprocess.check_output(["dms", "version"], text=True, stderr=subprocess.STDOUT)
    version = re.search(r"\b(\d+)\.(\d+)\.", result.lstrip().replace("v", " "))
    if not version or tuple(map(int, version.groups())) < (2, 2):
        raise ValueError("请先安装 DMS 2.2 或更新版本")
    subprocess.run(["niri", "validate", "-c", str(config)], check=True)
    print("配置检查通过。", result.strip())


def inventory(directory):
    # Check the complete tree, including links, before replacing any live files.
    entries = {}
    for path in directory.rglob("*"):
        key = str(path.relative_to(directory))
        if key == "manifest.json":
            continue
        if path.is_symlink():
            entries[key] = ["link", os.readlink(path)]
        elif path.is_dir():
            entries[key] = ["directory"]
        elif path.is_file():
            entries[key] = ["file", hashlib.sha256(path.read_bytes()).hexdigest()]
        else:
            raise ValueError(f"不支持的备份文件 {key}")
    return entries


def snapshot(targets, kind="部署前", versions=None):
    BACKUPS.mkdir(mode=0o700, parents=True, exist_ok=True)
    backup = Path(tempfile.mkdtemp(prefix=datetime.now().strftime("%Y%m%d-%H%M%S-"), dir=BACKUPS))
    print(f"本次操作的备份目录: {backup}", flush=True)
    for name in targets:
        dst = HOME / name
        if not dst.parent.resolve().is_relative_to(HOME) or ROOT.is_relative_to(dst.resolve()):
            raise ValueError(f"目标目录不安全: {dst}")
        if exists(dst):
            copy(dst, backup / name)
    write(backup / "info.json", {"kind": kind, "versions": versions or []})
    manifest = {"format": 2, "targets": {name: exists(backup / name) for name in targets},
                "entries": inventory(backup)}
    write(backup / "manifest.json", manifest)
    return backup


def backup_targets(backup):
    manifest = read(backup / "manifest.json")
    if manifest.get("format") == 2:
        if manifest["entries"] != inventory(backup):
            raise ValueError("备份文件有缺失或改动，已停止恢复")
        manifest = manifest["targets"]
    selected = [base + variant for base in (PRE_STYLE_TARGETS, terminals.ONLY)
                for variant in terminals.variants()]
    for targets in (*selected, PRE_CHOICE_TARGETS, PRE_CHOICE_TARGETS + UPDATE_EXTRAS, LEGACY_TARGETS, PRE_KITTY_TARGETS, PRE_KITTY_TARGETS + UPDATE_EXTRAS,
                    PRE_SPLIT_TARGETS, PRE_SPLIT_TARGETS + UPDATE_EXTRAS,
                    PRE_STYLE_TARGETS, PRE_STYLE_TARGETS + UPDATE_EXTRAS,
                    plugin_sources.TARGETS, TARGETS, UPDATE_TARGETS):
        if set(manifest) == set(targets) and all(
                exists(backup / name) is manifest[name] for name in targets):
            return targets
    raise ValueError("备份清单不完整")


def deploy(stage, targets, kind="部署前"):
    backup = snapshot(targets, kind)
    changed = []
    try:
        for name in targets:
            dst = HOME / name
            dst.parent.mkdir(parents=True, exist_ok=True)
            # Prepare a complete replacement on the destination filesystem.
            with tempfile.TemporaryDirectory(dir=dst.parent) as tmp:
                new, old = Path(tmp) / "new", Path(tmp) / "old"
                if exists(stage / name):
                    copy(stage / name, new)
                if exists(dst):
                    dst.rename(old)
                changed.append(name)
                if exists(new):
                    new.rename(dst)
    except BaseException:
        print("写入失败，正在恢复备份。", file=sys.stderr)
        for name in reversed(changed):
            dst = HOME / name
            if exists(dst):
                if dst.is_symlink() or not dst.is_dir():
                    dst.unlink()
                else:
                    shutil.rmtree(dst)
            if exists(backup / name):
                copy(backup / name, dst)
        raise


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
        if backup.parent != BACKUPS.resolve():
            raise ValueError(f"请指定 {BACKUPS} 下的备份目录")
        deploy(backup, backup_targets(backup), "恢复前")
        reload_units()
        print("已恢复备份。")
        return
    if args == ["--plugins-only"]:
        with tempfile.TemporaryDirectory() as tmp:
            stage = Path(tmp).resolve()
            plugin_sources.stage_plugins(ROOT, HOME, stage)
            deploy(stage, plugin_sources.TARGETS, "插件迁移前")
        print("两个插件已部署，保留桌面和插件设置。请在 DMS 中重新检查更新。")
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
        if args == ["--terminal-only"]:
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
        prepare(stage, default)
        if args != ["--check"]:
            deploy(stage, PRE_STYLE_TARGETS + selected)
            reload_units()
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
