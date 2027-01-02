"""Transactional deployment and validated NiriFlow / niri-dms snapshots."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime

from core import first_login, plugins as plugin_sources, resources
from modules.terminals import config as terminals
from modules.shell import config as shell
from modules.fastfetch import config as fetch
from modules.fonts import config as fonts
from modules.fcitx5 import config as fcitx
from modules.appearance import config as appearance
from core.i18n import tr

ROOT = Path(__file__).resolve().parents[1]
HOME = Path.home().resolve()
BACKUPS = HOME / ".local/state/niriflow/backups"
LEGACY_BACKUPS = HOME / ".local/state/niri-dms-backups"
BACKUP_ROOTS = (BACKUPS, LEGACY_BACKUPS)
SESSION = terminals.SESSION
DMS_UNIT = ".config/systemd/user/dms.service.d/90-niri-only.conf"
EXTRAS = {
    ".local/bin/niriflow-session": "modules/desktop/niriflow-session",
    DMS_UNIT: "modules/desktop/90-niri-only.conf",
}
CURSOR = ".icons/Bibata-Modern-Ice"
LEGACY_TARGETS = (
    ".local/bin/niri-dms-start", DMS_UNIT,
    ".config/niri/config.kdl", ".config/niri/dms",
    ".config/dms/settings.json", ".config/dms/plugin_settings.json",
    ".config/dms/plugins.lock.json", ".config/dms/plugins/displayOutput",
    ".config/dms/.firstlaunch", ".config/dms/.changelog-2.2",
    ".local/bin/dms-open-cheatsheet", ".local/bin/niri-workspace-tab",
    CURSOR, ".local/state/dms/dms-colors.json", SESSION,
)
PRE_KITTY_TARGETS = LEGACY_TARGETS + (".config/dms/plugins/remoteDesktop",)
TERMINALS = terminals.LIST
PRE_SPLIT_TARGETS = PRE_KITTY_TARGETS + (TERMINALS,)
CONFIG_FILES = (*EXTRAS, *(name for name in PRE_KITTY_TARGETS[2:] if name not in plugin_sources.TARGETS))
PRE_STYLE_TARGETS = CONFIG_FILES + (TERMINALS,) + plugin_sources.TARGETS
KITTY_THEME, KITTY_CONFIG = terminals.KITTY
PRE_CHOICE_TARGETS = PRE_STYLE_TARGETS + terminals.KITTY
TARGETS = PRE_CHOICE_TARGETS + (terminals.SELECTION, terminals.BAR) + terminals.GHOSTTY + terminals.MAINS
UPDATE_EXTRAS = (
    ".config/dms/monitors.json",
    ".local/bin/niri-select-gpu",
    ".config/systemd/user/niri.service.d/30-render-device.conf",
)
XWAYLAND = (".local/lib/niriflow/xwayland", ".config/niri/niriflow-xwayland.kdl")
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
        raise ValueError(tr("Unexpected file format. Kept {0}").format(path))
    return data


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
            entries[key] = ["file", resources.digest(path)]
        else:
            raise ValueError(tr("Unsupported backup file: {0}").format(key))
    return entries


def snapshot(targets, kind=tr("Before deployment"), versions=None):
    BACKUPS.mkdir(mode=0o700, parents=True, exist_ok=True)
    backup = Path(tempfile.mkdtemp(prefix=datetime.now().strftime("%Y%m%d-%H%M%S-"), dir=BACKUPS))
    print(tr("Backup directory: {0}").format(backup), flush=True)
    for name in targets:
        dst = HOME / name
        if not dst.parent.resolve().is_relative_to(HOME) or ROOT.is_relative_to(dst.resolve()):
            raise ValueError(tr("Unsafe target: {0}").format(dst))
        if exists(dst):
            copy(dst, backup / name)
    if fonts.STATE in targets:
        values = fonts.desktop_values(HOME)
        if values is not None:
            write(backup / "desktop-fonts.json", values)
    write(backup / "info.json", {"kind": kind, "versions": versions or []})
    manifest = {"format": 2, "targets": {name: exists(backup / name) for name in targets},
                "entries": inventory(backup)}
    write(backup / "manifest.json", manifest)
    return backup


def legacy_path(path):
    if path == plugin_sources.CHECKOUT:
        return plugin_sources.OLD_CHECKOUT
    return path.replace("niriflow-session", "niri-dms-start")


def backup_targets(backup):
    manifest = read(backup / "manifest.json")
    if manifest.get("format") == 2:
        if manifest["entries"] != inventory(backup):
            raise ValueError(tr("Backup missing or modified. Restore stopped."))
        manifest = manifest["targets"]
    selected = [base + variant for base in (PRE_STYLE_TARGETS, terminals.ONLY)
                for variant in terminals.variants()]
    families = [*selected, plugin_sources.TARGETS, TARGETS, UPDATE_TARGETS]
    for base in (PRE_CHOICE_TARGETS, PRE_STYLE_TARGETS, LEGACY_TARGETS,
                 PRE_KITTY_TARGETS, PRE_SPLIT_TARGETS):
        families.extend((base, base + UPDATE_EXTRAS))
    families.extend(group + XWAYLAND for group in selected if plugin_sources.CHECKOUT in group)
    families.extend(shell.variants())
    families.append(shell.STYLE_FILES)
    families += [group + (shell.LIB,) for group in families
                 if KITTY_CONFIG in group or any(name in group for name in terminals.MAINS)]
    families += [group + (shell.effects.FONT_DIR,) for group in families if shell.LIB in group]
    families += [group + (fetch.LIB,) for group in families
                 if KITTY_CONFIG in group or any(name in group for name in terminals.MAINS)]
    if fonts.STATE in manifest:
        assets = tuple(fonts.FILES + "/" + key for key in ("symbols", "sarasa", "kitty-fetch")
                       if fonts.FILES + "/" + key in manifest)
        full = [group for group in families if group[:len(PRE_STYLE_TARGETS)] == PRE_STYLE_TARGETS
                and terminals.SELECTION in group]
        full += [(fonts.DMS,) + group for group in shell.variants()]
        families = [group + fonts.COMMON + assets for group in full]
    full_layouts = {group for group in families if group[:len(PRE_STYLE_TARGETS)] == PRE_STYLE_TARGETS}
    families.append(XWAYLAND + (terminals.NIRI,))
    families.append(plugin_sources.TARGETS + (plugin_sources.SETTINGS,))
    families.append(plugin_sources.TARGETS + (plugin_sources.SETTINGS, plugin_sources.SEARCH_BIND))
    # Snapshots taken before the launcher plugin did not own either of its links.
    families += [tuple(name for name in group if name not in plugin_sources.SEARCH_TARGETS)
                 for group in families if plugin_sources.CHECKOUT in group]
    # Keep pre-update-center layouts valid, including backups with fonts
    # and appearance defaults. Both the old link and its meta file are absent.
    if not any(name in manifest for name in plugin_sources.CENTER_TARGETS):
        def old_center(group):
            return tuple(item for item in group if item not in plugin_sources.CENTER_TARGETS)
        full_layouts = {old_center(group) for group in full_layouts}
        families = [old_center(group) for group in families]
    # New defaults are backed up only if this install created them. Older
    # snapshots have no such entries. No unrecognized path is accepted.
    added = tuple(name for name in first_login.TARGETS if name in manifest)
    # Standalone Fcitx5 snapshots contain only known input defaults and,
    # for older NiriFlow sessions, the single validated startup change.
    if added and set(added) <= set(fcitx.TARGETS):
        targets = added
        if fcitx.FALLBACK in added and fcitx.NIRI in manifest:
            targets += (fcitx.NIRI,)
        if set(targets) == set(manifest) and all(
                exists(backup / name) is manifest[name] for name in targets):
            return targets
    if appearance.LIB in manifest:
        families = [group + appearance.TARGETS for group in families
                    if group in full_layouts] + [appearance.TARGETS]
    for group in families:
        if added:
            if group in full_layouts or group[:-len(appearance.TARGETS)] in full_layouts:
                group += added
            elif (plugin_sources.SETTINGS in group or plugin_sources.CHECKOUT in group) and added == (first_login.COMMAND,):
                group += added
            else:
                continue
        legacy = tuple(legacy_path(path) for path in group)
        options = [group, legacy]
        if plugin_sources.CHECKOUT in group:
            options.append(group + (plugin_sources.OLD_CHECKOUT,))
        for targets in options:
            if set(manifest) == set(targets) and all(
                    exists(backup / name) is manifest[name] for name in targets):
                return targets
    raise ValueError(tr("Incomplete backup manifest"))


def deploy(stage, targets, kind=tr("Before deployment"), *, backup=None, managed=False):
    if backup is None:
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
        if fonts.STATE in targets:
            fonts.activate(stage, backup)
        if managed:
            from core import ownership
            ownership.remember(backup, targets)
    except BaseException:
        print(tr("Write failed. Restoring backup."), file=sys.stderr)
        for name in reversed(changed):
            dst = HOME / name
            if exists(dst):
                if dst.is_symlink() or not dst.is_dir():
                    dst.unlink()
                else:
                    shutil.rmtree(dst)
            if exists(backup / name):
                copy(backup / name, dst)
        if managed and fonts.STATE in targets and (backup / "desktop-fonts.json").is_file():
            fonts.write_desktop(read(backup / "desktop-fonts.json"))
        raise
    if shell.effects.FONT_DIR in targets:
        shell.effects.refresh_font(HOME)
    if any(item.startswith(fonts.FILES + "/") for item in targets) and shutil.which("fc-cache"):
        subprocess.run(["fc-cache", "-f", str(HOME / ".local/share/fonts")], check=False)
