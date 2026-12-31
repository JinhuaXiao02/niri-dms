"""Update installed packages in place, check the live desktop or recover a snapshot."""
import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import backup as install
from core.installer import check_home
from core import compatibility, release

PLUGINS = install.plugin_sources.IDS


def package_commands(distro, atomic=False):
    if distro in ("arch", "cachyos", "endeavouros"):
        # Arch does not support partial upgrades.
        return [["pacman", "-Syu"]]
    if distro == "fedora" and not atomic:
        return [["dnf", "upgrade", "--refresh", "niri", "dms"]]
    if distro in ("ubuntu", "debian"):
        return [["apt-get", "update"], ["apt-get", "--no-remove", "install",
                                        "--only-upgrade", "niri", "dms"]]
    raise ValueError(f"{distro} 不支持自动更新，请使用系统更新工具。")


def versions():
    out = []
    for cmd in (["niri", "--version"], ["dms", "version"]):
        line = subprocess.check_output(cmd, text=True, stderr=subprocess.STDOUT).strip()
        print(line)
        out.append(line)
    return out


def check_desktop(home, required=False):
    current = versions()
    subprocess.run(["niri", "validate", "-c", str(home / ".config/niri/config.kdl")], check=True)
    version = tuple(map(int, compatibility.validate_dms(current[1]).split(".")))
    dms = home / ".config/dms"
    for name in ("settings.json", "plugin_settings.json", "plugins.lock.json"):
        path = dms / name
        if path.exists() or required or name == "settings.json":
            if not isinstance(install.read(path), dict):
                raise ValueError(f"{path} 应是 JSON 对象")
    print("插件来源与锁定版本一致", install.plugin_sources.verify(home)[:12])
    formatter = shutil.which("qmlformat")
    if not formatter:
        formatter = next((s for s in ("/usr/lib/qt6/bin/qmlformat", "/usr/lib64/qt6/bin/qmlformat")
                          if os.access(s, os.X_OK)), None)
    if not formatter:
        if required:
            raise ValueError("缺少 Qt 6 qmlformat")
        print("未安装 Qt 6 qmlformat，跳过 QML 语法检查。")
    for plugin in PLUGINS:
        directory = dms / "plugins" / plugin
        meta = install.read(directory / "plugin.json")
        if meta["id"] != plugin:
            raise ValueError(f"{plugin} 插件标识不匹配")
        constraint = re.fullmatch(r">=\s*(\d+)\.(\d+)\.(\d+)", meta["requires_dms"])
        if not constraint or version < tuple(map(int, constraint.groups())):
            raise ValueError(f"{plugin} 要求 DMS {meta['requires_dms']}")
        for key in ("component", "settings", "startupCheck"):
            if key == "startupCheck" and key not in meta:
                continue
            entry = (directory / meta[key]).resolve()
            if not entry.is_relative_to(directory.resolve()) or not entry.is_file():
                raise ValueError(f"{plugin} 缺少有效入口 {key}")
        if formatter:
            for path in sorted(directory.rglob("*.qml")):
                subprocess.run([formatter, str(path)], check=True, stdout=subprocess.DEVNULL)
    helper = dms / "plugins/remoteDesktop/rdp.py"
    compile(helper.read_bytes(), str(helper), "exec")
    print("niri 配置与 DMS 插件静态检查通过。")
    return current


def update(args):
    if args.project:
        if args.check or args.backup_only or args.candidates:
            raise ValueError("--project 仅与 --dry-run 和 --channel 搭配")
        release.upgrade(args.channel, args.dry_run, versions())
        return
    if args.check:
        current = check_desktop(install.HOME, args.require_qml)
        compatibility.probe_components()
        compatibility.assess(current, args.channel)
        return
    if args.backup_only:
        install.snapshot(install.UPDATE_TARGETS, "手动备份")
        return
    distro = next(line[3:].strip().strip('"') for line in Path("/etc/os-release").read_text().splitlines()
                  if line.startswith("ID="))
    commands = package_commands(distro, Path("/run/ostree-booted").exists())
    if args.candidates:
        print("检查候选版本（APT 使用本地索引）")
        compatibility.assess(compatibility.candidates(distro, versions()), args.channel)
        return
    for cmd in commands:
        print("计划运行 sudo", *cmd, flush=True)
    if args.dry_run:
        return
    before = check_desktop(install.HOME)
    backup = install.snapshot(install.UPDATE_TARGETS, "更新前", before)
    try:
        if distro in ("ubuntu", "debian"):
            subprocess.run(["sudo", *commands.pop(0)], check=True)
        print("升级前检查候选组合")
        compatibility.assess(compatibility.candidates(distro, before), args.channel)
        for cmd in commands:
            # DNF5 rewrites shared system state during upgrades (see system_dnf).
            subprocess.run(["sudo", *cmd], check=True, umask=0o022 if cmd[0] == "dnf" else -1)
        compatibility.assess(check_desktop(install.HOME), args.channel)
    except (Exception, KeyboardInterrupt):
        print(f"更新未通过。未执行软件包回滚。配置备份 {backup}", file=sys.stderr)
        raise
    print("更新检查完成。请保存工作后重新登录，再检查控制中心。")


def restore(args):
    backups = sorted((p for parent in install.BACKUP_ROOTS for p in parent.glob("*") if not p.is_symlink()
                      and (p / "manifest.json").is_file()), key=lambda p: p.stat().st_mtime_ns,
                     reverse=True)
    if not backups:
        raise ValueError("暂无备份")
    if not args.latest and not args.directory:
        for path in backups:
            try:
                info = install.read(path / "info.json") if (path / "info.json").exists() else {}
                print(path.name, info.get("kind", "旧版备份"), *info.get("versions", []))
            except (OSError, ValueError):
                print(path.name, "元数据不可读")
        return
    path = backups[0] if args.latest else Path(args.directory).expanduser()
    if not path.is_absolute() and len(path.parts) == 1:
        matches = [p for p in backups if p.name == path.name]
        if len(matches) != 1:
            raise ValueError("备份名不存在或重名，请提供完整路径")
        path = matches[0]
    if path.resolve() not in [p.resolve() for p in backups]:
        raise ValueError("请选择 ./restore.sh --list 中的备份")
    print(f"将先备份当前配置，再恢复 {path}", flush=True)
    subprocess.run([str(install.ROOT / "install.sh"), "--restore", str(path)], check=True)


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(required=True)
    upd = commands.add_parser("update", prog="./update.sh")
    upd.set_defaults(func=update)
    upd.add_argument("--channel", choices=compatibility.CHANNELS, default="stable", help="默认 stable，experimental 允许未验证组合")
    upd.add_argument("--project", action="store_true", help="只快进项目仓库，稳定标签或 main")
    commands.add_parser("migrate-origin").set_defaults(func=lambda _: release.migrate_origin())
    options = upd.add_mutually_exclusive_group()
    options.add_argument("--candidates", action="store_true", help="检查候选版本，不安装")
    options.add_argument("--check", action="store_true", help="仅检查本机配置")
    options.add_argument("--dry-run", action="store_true", help="仅显示包管理器命令")
    options.add_argument("--backup-only", action="store_true", help="只做本地备份")
    upd.add_argument("--require-qml", action="store_true", help="检查时必须有 qmlformat")
    res = commands.add_parser("restore", prog="./restore.sh")
    res.set_defaults(func=restore)
    options = res.add_mutually_exclusive_group()
    options.add_argument("--list", action="store_true", help="列出备份（默认）")
    options.add_argument("--latest", action="store_true", help="恢复最近的备份")
    options.add_argument("directory", nargs="?", help="备份名称或完整目录")
    args = parser.parse_args()
    check_home()
    args.func(args)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as error:
        sys.exit(f"未完成，{error}")
