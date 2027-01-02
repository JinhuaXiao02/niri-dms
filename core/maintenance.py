"""Update installed packages in place, check the live desktop or recover a snapshot."""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.i18n import tr
from core import backup as install
from core.installer import check_home
from core import compatibility, plugins, release


def package_commands(distro, atomic=False):
    if distro in compatibility.ARCH:
        # Arch does not support partial upgrades.
        return [["pacman", "-Syu"]]
    if distro == "fedora" and not atomic:
        return [["dnf", "upgrade", "--refresh", "niri", "dms"]]
    if distro in ("ubuntu", "debian"):
        return [["apt-get", "update"], ["apt-get", "--no-remove", "install",
                                        "--only-upgrade", "niri", "dms"]]
    raise ValueError(tr("Automatic upgrades are unavailable for {0}. Use the system updater.").format(distro))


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
    for name in ("settings.json", "plugin_settings.json"):
        path = dms / name
        if path.exists() or required or name == "settings.json":
            if not isinstance(install.read(path), dict):
                raise ValueError(tr("Expected a JSON object in {0}").format(path))
    print(tr("Plugin sources match the lock file"), plugins.verify(home, version)[:12])
    formatter = shutil.which("qmlformat")
    if not formatter:
        formatter = next((s for s in ("/usr/lib/qt6/bin/qmlformat", "/usr/lib64/qt6/bin/qmlformat")
                          if os.access(s, os.X_OK)), None)
    if not formatter:
        if required:
            raise ValueError(tr("Qt 6 qmlformat is required"))
        print(tr("Qt 6 qmlformat not installed. Skipping QML syntax checks."))
    else:
        for plugin in plugins.IDS:
            for path in sorted((home / plugins.DIRECTORY / plugin).rglob("*.qml")):
                subprocess.run([formatter, str(path)], check=True, stdout=subprocess.DEVNULL)
    print(tr("Niri and DMS plugin checks passed."))
    return current


def update(args):
    if args.project:
        if args.check or args.backup_only or args.candidates:
            raise ValueError(tr("Use --project only with --dry-run and --channel"))
        release.upgrade(args.channel, args.dry_run, versions())
        return
    if args.check:
        current = check_desktop(install.HOME, args.require_qml)
        compatibility.probe_components()
        compatibility.assess(current, args.channel)
        return
    if args.backup_only:
        install.snapshot(install.UPDATE_TARGETS, tr("Manual backup"))
        return
    distro = next(line[3:].strip().strip('"') for line in Path("/etc/os-release").read_text().splitlines()
                  if line.startswith("ID="))
    commands = package_commands(distro, Path("/run/ostree-booted").exists())
    if args.candidates:
        print(tr("Checking candidates (APT uses its local index)"))
        compatibility.assess(compatibility.candidates(distro, versions()), args.channel)
        return
    for cmd in commands:
        print(tr("Planned sudo command:"), *cmd, flush=True)
    if args.dry_run:
        return
    before = check_desktop(install.HOME)
    backup = install.snapshot(install.UPDATE_TARGETS, tr("Before update"), before)
    try:
        if distro in ("ubuntu", "debian"):
            subprocess.run(["sudo", *commands.pop(0)], check=True)
        print(tr("Checking version compatibility before upgrade"))
        compatibility.assess(compatibility.candidates(distro, before), args.channel)
        for cmd in commands:
            # DNF5 rewrites shared system state during upgrades (see system_dnf).
            subprocess.run(["sudo", *cmd], check=True, umask=0o022 if cmd[0] == "dnf" else -1)
        compatibility.assess(check_desktop(install.HOME), args.channel)
    except (Exception, KeyboardInterrupt):
        print(tr("Update failed. Packages were not rolled back. Configuration backup: {0}").format(backup), file=sys.stderr)
        raise
    print(tr("Update checks complete. Save your work and check Control Center after signing in again."))


def restore(args):
    backups = sorted((p for parent in install.BACKUP_ROOTS for p in parent.glob("*") if not p.is_symlink()
                      and (p / "manifest.json").is_file()), key=lambda p: p.stat().st_mtime_ns,
                     reverse=True)
    if not backups:
        raise ValueError(tr("No backups"))
    if not args.latest and not args.directory:
        for path in backups:
            try:
                info = install.read(path / "info.json") if (path / "info.json").exists() else {}
                print(path.name, info.get("kind", tr("Legacy backup")), *info.get("versions", []))
            except (OSError, ValueError):
                print(path.name, tr("Unreadable metadata"))
        return
    path = backups[0] if args.latest else Path(args.directory).expanduser()
    if not path.is_absolute() and len(path.parts) == 1:
        matches = [p for p in backups if p.name == path.name]
        if len(matches) != 1:
            raise ValueError(tr("Backup name missing or ambiguous. Provide the full path."))
        path = matches[0]
    if path.resolve() not in [p.resolve() for p in backups]:
        raise ValueError(tr("Choose a backup listed by ./restore.sh --list"))
    # An uninstall snapshot may include managed service files. Its after-state
    # and fixed allowlist must be checked by the dedicated undo path.
    from core import integrity, progress, removal
    repair = progress.state(integrity.UNDO)
    if repair.is_file() and path.resolve() == (install.BACKUPS / install.read(repair)["snapshot"]).resolve():
        subprocess.run([install.ROOT / "install.sh", "--undo-repair"], check=True)
        return
    last = removal.pointer()
    if last.is_file() and path.resolve() == (install.BACKUPS / install.read(last)["snapshot"]).resolve():
        subprocess.run([install.ROOT / "install.sh", "--undo-uninstall"], check=True)
        return
    print(tr("Backing up current settings before restoring {0}").format(path), flush=True)
    subprocess.run([str(install.ROOT / "install.sh"), "--restore", str(path)], check=True)


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(required=True)
    upd = commands.add_parser("update", prog="./update.sh")
    upd.set_defaults(func=update)
    upd.add_argument("--channel", choices=compatibility.CHANNELS, default="stable", help=tr("Default: stable. experimental permits untested versions."))
    upd.add_argument("--project", action="store_true", help=tr("Fast-forward only to a stable tag or main"))
    commands.add_parser("migrate-origin").set_defaults(func=lambda _: release.migrate_origin())
    options = upd.add_mutually_exclusive_group()
    options.add_argument("--candidates", action="store_true", help=tr("Preview available versions without installing"))
    options.add_argument("--check", action="store_true", help=tr("Check local settings only"))
    options.add_argument("--dry-run", action="store_true", help=tr("Show package manager commands"))
    options.add_argument("--backup-only", action="store_true", help=tr("Create a local backup only"))
    upd.add_argument("--require-qml", action="store_true", help=tr("Require qmlformat during checks"))
    res = commands.add_parser("restore", prog="./restore.sh")
    res.set_defaults(func=restore)
    options = res.add_mutually_exclusive_group()
    options.add_argument("--list", action="store_true", help=tr("List backups (default)"))
    options.add_argument("--latest", action="store_true", help=tr("Restore the latest backup"))
    options.add_argument("directory", nargs="?", help=tr("Backup name or full path"))
    args = parser.parse_args()
    check_home()
    args.func(args)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as error:
        sys.exit(tr("Could not complete operation: {0}").format(error))
