"""Reversible, user-only removal. Only known destinations may enter a transaction."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from core import backup as b, first_login, ownership as own, plugins, resources, update_center
from core.i18n import tr
from core.update_health import store
from modules.rdp import integration as rdp
from modules.terminals import config as term

LAST = ".local/state/niriflow/uninstall.json"
MISSING = object()


def text(path):
    if not path.is_symlink() and path.is_file():
        return path.read_text(encoding="utf-8")
    return ""


def legacy_desktop():
    config = text(b.HOME / term.NIRI)
    return ("~/.local/bin/niriflow-session" in config or "~/.local/bin/niri-dms-start" in config)


def installed():
    return term.NIRI in own.load()


def require_idle():
    if os.environ.get("NIRI_SOCKET") or subprocess.run(
        ["pgrep", "-u", str(os.getuid()), "-x", "niri|niri-dpms|dms"],
        stdout=subprocess.DEVNULL, check=False
    ).returncode != 1:
        raise ValueError(tr("Log out of Niri and DMS first. Switching to another TTY alone is not enough."))


def safe_service(names):
    require_idle()
    if not set(names).intersection(rdp.ALLOWED):
        return
    if any(b.exists(b.HOME / n) for n in (rdp.DROP, rdp.UNIT)) or subprocess.run(
            ["pgrep", "-u", str(os.getuid()), "-x", "lamco-rdp-serve"], stdout=subprocess.DEVNULL
    ).returncode != 1:
        rdp.idle()
        for unit in (rdp.SERVICE, rdp.SERVICE.removesuffix(".service") + ".socket", rdp.GUARD):
            state = rdp.ctl("show", unit, "-p", "ActiveState", "--value")
            if state not in ("inactive", "failed"):
                raise ValueError(tr("Stop the remote desktop service and socket first: {0}").format(unit))


def managed_plugins():
    repo = b.HOME / plugins.CHECKOUT
    if not (repo / ".git").is_dir() or repo.is_symlink():
        return False
    if plugins.git("-C", repo, "config", "--get", "remote.origin.url") != plugins.URL:
        return False
    if plugins.dirty(repo):
        raise ValueError(tr("Save local plugin changes before updating."))
    return True


def legacy_targets():
    """Only adopt explicit project signatures, never a desktop based on its name."""
    home = b.HOME
    result = set()
    if legacy_desktop():
        result.add(term.NIRI)
        for name in (*b.EXTRAS, ".local/bin/dms-open-cheatsheet", ".local/bin/niri-workspace-tab"):
            src = b.ROOT / b.EXTRAS.get(name, name)
            if src.is_file() and resources.valid(home / name, resources.digest(src)):
                result.add(name)
        if "niri-dms-start" in text(home / term.NIRI) and resources.valid(
            home / ".local/bin/niri-dms-start", resources.digest(b.ROOT / b.EXTRAS[".local/bin/niriflow-session"])
        ):
            result.add(".local/bin/niri-dms-start")
    link = home / first_login.COMMAND
    if link.is_symlink() and link.resolve() == b.ROOT / "niriflow":
        result.add(first_login.COMMAND)
    if managed_plugins():
        result.update((plugins.CHECKOUT, plugins.LOCK))
        if legacy_desktop():
            result.add(plugins.SETTINGS)
        for name in plugins.IDS:
            path = home / plugins.DIRECTORY / name
            if path.is_symlink() and path.resolve() == home / plugins.CHECKOUT / name:
                result.add(str(path.relative_to(home)))
                meta = path.with_suffix(".meta")
                if "repo=" + plugins.URL in text(meta).splitlines():
                    result.add(str(meta.relative_to(home)))
        if "/plugins/flowSearch/launcher.py" in text(home / plugins.SEARCH_BIND):
            result.add(plugins.SEARCH_BIND)
    if (home / rdp.LIB / ".managed").is_file():
        rdp.check_ownership()
        result.update((*rdp.FILES, *rdp.DPMS_FILES, *rdp.DPMS_BINARY, rdp.UNIT, rdp.WANTS,
                       rdp.KEY, rdp.OVERRIDE, rdp.LIB + "/active.kdl"))
        if text(home / own.OLD_STOCK).strip() == (
            "[Service]\nExecStart=\nExecStart=/usr/bin/niri --session --config %h/" + rdp.LIB + "/session.kdl"
        ):
            result.add(own.OLD_STOCK)
        if text(home / rdp.CURSOR).strip() == rdp.POINTER.strip():
            result.add(rdp.CURSOR)
        if "ExecStart=%h/" + rdp.BASE + "/launch" in text(home / rdp.DROP):
            result.add(rdp.DROP)
        if "lamco-rdp-server" in text(home / rdp.BASE / "launch"):
            result.add(rdp.BASE)
            if "80-dms-disconnect.conf" in text(home / rdp.UNDO):
                result.add(rdp.UNDO)
    if (home / b.appearance.LIB / "sync.py").is_file() and b.appearance.LIB in text(home / b.appearance.TARGETS[2]):
        result.update(b.appearance.TARGETS)
    if (text(home / b.XWAYLAND[1]).startswith("// Managed by NiriFlow XWayland")
            and (home / b.XWAYLAND[0] / "installation.json").is_file()):
        result.update(b.XWAYLAND)
    if "# Managed by niri-dms/vmware" in text(home / own.VM_UNIT).splitlines():
        result.update(own.VM)
    for folder in (b.shell.LIB, b.shell.effects.FONT_DIR, b.fetch.LIB, b.fonts.STATE, *own.ASSETS):
        if (home / folder / ".managed").is_file():
            result.add(folder)
    if b.fonts.STATE in result:
        result.add(b.fonts.FC)
    for name in (term.KITTY[1], *term.MAINS):
        content = text(home / name)
        if b.shell.BEGIN in content or "../niriflow/fonts/" in content or (
                legacy_desktop() and "niri-dms.conf" in content):
            result.add(name)
            if legacy_desktop():
                for theme in term.GHOSTTY if name in term.MAINS else (term.KITTY[0],):
                    if resources.valid(home / theme, resources.digest(b.ROOT / theme)):
                        result.add(theme)
    if (home / term.BAR / "titlebar.patch").is_file() and legacy_desktop() and resources.valid(
            home / term.BAR / "titlebar.patch", resources.digest(b.ROOT / "modules/terminals/titlebar.patch")):
        result.add(term.BAR)
    return {name for name in result if b.exists(own.safe(home, name))}


def legacy_directory(name, folder):
    allowed = {
        rdp.BASE: {"launch", "lamco-rdp-server", "LICENSE", "disabled.conf"},
        b.shell.LIB: {".managed", "starship", "starship.toml", "colors.py", "bashrc", ".zshenv",
                      ".zshrc", "init.sh", "init.fish", "effects", "selection", "style"},
        b.fetch.LIB: {".managed", "show.py", "init.fish", "init.sh", "settings.json", "colors.py",
                      "bashrc", ".zshenv", ".zshrc", "starship"},
        b.appearance.LIB: {"sync.py", "x11.py"},
        b.appearance.THEME: {"gtk-3.0", "gtk-4.0"},
        b.XWAYLAND[0]: {"launch", "installation.json", "xwayland-satellite", "disabled"},
        term.BAR: {"titlebar.py", "titlebar.patch", "glfw-wayland.so"},
        b.fonts.STATE: {".managed", "selection", "icon", "kitty.conf", "ghostty.conf"},
        b.shell.effects.FONT_DIR: {".managed", "LICENSE.txt", "MesloLGSNerdFont-Regular.ttf"},
    }
    if name in own.ASSETS:
        return all(f.name == ".managed" or f.suffix in (".ttf", ".otf") for f in folder.iterdir())
    return name in allowed and all(f.name in allowed[name] for f in folder.iterdir())


def prior_install():
    """Find a verified pre-deployment snapshot from installations without a receipt."""
    for root in reversed(b.BACKUP_ROOTS):
        if not root.is_dir() or root.is_symlink():
            continue
        for folder in sorted(root.iterdir()):
            if not folder.is_dir() or folder.is_symlink() or not (folder / "info.json").is_file():
                continue
            try:
                if b.read(folder / "info.json").get("kind") not in ("Before deployment", "部署前"):
                    continue
                names = b.backup_targets(folder)
                if term.NIRI in names and b.fonts.DMS in names and "niri-dms-start" not in text(folder / term.NIRI) and "niriflow-session" not in text(folder / term.NIRI):
                    return folder, set(names)
            except (OSError, KeyError, ValueError, TypeError):
                continue
    return None, set()


def json_merge(path, old, name, item):
    """Restore unchanged installed fields and leave later customizations in place."""
    current = b.read(path)
    original = b.read(old) if old and old.is_file() and not old.is_symlink() else {}
    if not isinstance(current, dict) or not isinstance(original, dict):
        raise ValueError(tr("Invalid install record"))
    live, previous = current, original
    if name == plugins.LOCK:
        live, previous = current.get("plugins", {}), original.get("plugins", {})
    if not isinstance(live, dict) or not isinstance(previous, dict):
        raise ValueError(tr("Invalid install record"))
    if name in (plugins.LOCK, plugins.SETTINGS):
        keys = plugins.IDS
    else:
        keys = set(item.get("fields", {})) | set(previous)
    for key in keys:
        value = live.get(key, MISSING)
        if name == plugins.LOCK:
            if value is not MISSING and value.get("repo") != plugins.URL:
                continue
        elif name != plugins.SETTINGS:
            if key not in item.get("fields", {}):
                if value is not MISSING:
                    continue
            elif value is MISSING or own.digest(value) != item["fields"][key]:
                continue
        if key in previous:
            live[key] = previous[key]
        else:
            live.pop(key, None)
    return current


def terminal(text_now, prior):
    cleaned = b.shell.strip_block(text_now)
    hooks = {"include niri-dms.conf", "config-file = niri-dms.conf",
             "geninclude titlebar-local/titlebar.py", *b.fonts.HOOKS.values()}
    return "".join(line for line in cleaned.splitlines(True)
                   if line.strip() not in hooks or line.strip() in prior.splitlines())


def detach(text_now):
    # Preserve personal bindings and window rules. Remove only our project hooks.
    return "".join(line for line in text_now.splitlines(True) if not (
        line.lstrip().startswith(("spawn-sh-at-startup ", "spawn-at-startup ", "include optional=true ",
                                  "Ctrl+", "Mod+", "Super+", "Alt+"))
        and any(s in line for s in ("~/.local/bin/niriflow-session", "~/.local/bin/niri-dms-start",
                "~/.local/bin/dms-open-cheatsheet", "~/.local/bin/niri-workspace-tab",
                '"niriflow-rdp.kdl"', '"niriflow-xwayland.kdl"', "/plugins/flowSearch/launcher.py"))))


def write(stage, name, value):
    path = stage / name
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(value, str):
        path.write_text(value)
    else:
        b.write(path, value)
    path.chmod((b.HOME / name).stat().st_mode & 0o777)


def fragments(stage, old, item, keep):
    path = b.HOME / own.FRAGMENTS
    target = stage / own.FRAGMENTS
    if old and old.is_dir() and not old.is_symlink():
        b.copy(old, target)
    for src in path.iterdir():
        name = src.name
        if not keep and item.get("fields", {}).get(name) == own.stamp(src):
            continue
        dst = target / name
        if name == "binds.kdl" and src.is_file() and not src.is_symlink():
            updated = detach(src.read_text())
            if updated != src.read_text() and not keep and not updated.strip():
                continue
            if not b.exists(dst) or updated != src.read_text():
                if b.exists(dst):
                    dst.unlink()
                write(stage, own.FRAGMENTS + "/" + name, updated)
                continue
        if b.exists(dst):
            if dst.is_dir() and not dst.is_symlink():
                shutil.rmtree(dst)
            else:
                dst.unlink()
        b.copy(src, dst)


def check_plugins():
    if not managed_plugins():
        raise ValueError(tr("Plugin checkout and lock file differ. Run ./install.sh --plugins-only."))
    folder = b.HOME / plugins.DIRECTORY
    repo = b.HOME / plugins.CHECKOUT
    if any(link.is_symlink() and link.name not in plugins.IDS and link.resolve().is_relative_to(repo)
           for link in folder.iterdir()):
        raise ValueError(tr("Other plugins use this checkout. Keep it until they are moved."))
    if (b.HOME / plugins.LOCK).is_file():
        data = b.read(b.HOME / plugins.LOCK)["plugins"]
        if any(name not in plugins.IDS and value.get("repo") == plugins.URL for name, value in data.items()):
            raise ValueError(tr("Other plugins use this checkout. Keep it until they are moved."))


def original(name, item, legacy, old_names):
    if item:
        return own.source(item, name)
    if name in old_names:
        return own.safe(legacy, name)
    return None


def plan(stage):
    record = own.load()
    known = legacy_targets()
    names = set(record) | known
    if plugins.CHECKOUT in names and b.exists(b.HOME / plugins.CHECKOUT):
        check_plugins()
    if names.intersection(rdp.ALLOWED):
        rdp.check_ownership()
    legacy, old_names = prior_install() if legacy_desktop() and not installed() else (None, set())
    if legacy:
        # A legacy snapshot proves ownership of the original shared files,
        # but not of new files later placed at optional component paths.
        names.update(old_names.intersection({own.FRAGMENTS, b.SESSION, b.fonts.DMS, term.SELECTION,
                                             term.LIST, *b.fonts.GTK, b.fonts.KDE, b.CURSOR,
                                             ".config/dms/.firstlaunch", ".config/dms/.changelog-2.2"}))
    if not record and not known:
        return [], []
    if own.FRAGMENTS in names:
        names.discard(plugins.SEARCH_BIND)
    keep = False
    actions, retained = [], []
    for name in sorted(names, key=lambda n: (n != term.NIRI, n)):
        live = own.safe(b.HOME, name)
        item = record.get(name, {})
        old = original(name, item, legacy, old_names)
        exists = old is not None and b.exists(old)
        same = bool(item) and own.stamp(live) == item["last"]
        if name == term.NIRI:
            keep = not same
            if not item and legacy and exists and legacy_desktop():
                # The original desktop is in a verified pre-install snapshot.
                keep = False
            if not exists and (live.parent / "hardware.kdl").exists():
                keep = True
        if not item and name in own.JSON_FILES and name in old_names and name not in (plugins.LOCK, plugins.SETTINGS):
            source = b.ROOT / name
            if source.is_file():
                item = {"fields": own.attributes(source, name)}
        if not b.exists(live):
            if exists and item.get("last") == own.digest(None):
                b.copy(old, stage / name)
                actions.append(name)
            continue
        if item and own.stamp(live) == item.get("original"):
            continue
        if name == own.FRAGMENTS and not live.is_dir():
            raise ValueError(tr("Unsafe target: {0}").format(live))
        if name in (term.NIRI, plugins.SEARCH_BIND, term.KITTY[1], *term.MAINS) and not live.is_file():
            raise ValueError(tr("Unsafe target: {0}").format(live))
        if item and not same and name.startswith(".config/systemd/user/"):
            raise ValueError(tr("Custom service override detected. Review {0} first.").format(name))
        if live.is_symlink() and not same and not (not item and (
                name in plugins.TARGETS or name in (rdp.REFRESH_LINK, rdp.WANTS, first_login.COMMAND,
                                                     b.appearance.TARGETS[-1], *own.VM))):
            retained.append(name)
            continue
        if (name == term.NIRI and keep) or (name == plugins.SEARCH_BIND and not same):
            updated = detach(text(live))
            if updated == text(live):
                retained.append(name)
                continue
            write(stage, name, updated)
        elif name == own.FRAGMENTS and (keep or not same or "bind" in item):
            if not item and legacy:
                item = {"fields": own.attributes(b.ROOT / own.FRAGMENTS, own.FRAGMENTS)}
            fragments(stage, old, item, keep)
            if "bind" in item and not keep:
                prior = own.source(item["bind"], plugins.SEARCH_BIND)
                bind = stage / plugins.SEARCH_BIND
                if b.exists(bind) and own.stamp(bind) == item["bind"]["last"]:
                    bind.unlink()
                    if b.exists(prior):
                        b.copy(prior, bind)
        elif name in own.JSON_FILES and not same:
            data = json_merge(live, old, name, item)
            if data == b.read(live):
                retained.append(name)
                continue
            write(stage, name, data)
        elif name in (term.KITTY[1], *term.MAINS) and not same:
            write(stage, name, terminal(text(live), text(old) if exists else ""))
        elif same or (not item and name in known) or name == plugins.CHECKOUT:
            # Never recursively remove unknown objects added to legacy runtimes.
            if not item and live.is_dir() and not live.is_symlink() and name not in (
                    plugins.CHECKOUT, plugins.OLD_CHECKOUT) and not legacy_directory(name, live):
                retained.append(name)
                continue
            if exists:
                b.copy(old, stage / name)
        else:
            retained.append(name)
            continue
        if own.stamp(live) != own.stamp(stage / name):
            actions.append(name)
    if record:
        actions.append(own.RECEIPT)
    return actions, retained


def seen(names):
    return {name: own.stamp(own.safe(b.HOME, name)) for name in names}


def reload_units(names):
    if any(name.startswith(".config/systemd/user/") for name in names):
        runtime = os.getenv("XDG_RUNTIME_DIR")
        if shutil.which("systemctl") and (os.getenv("DBUS_SESSION_BUS_ADDRESS") or
                                          (runtime and (Path(runtime) / "bus").is_socket())):
            rdp.ctl("daemon-reload")


def pointer():
    path = b.HOME / LAST
    if path.parent.resolve() != path.parent or path.is_symlink():
        raise ValueError(tr("Unsafe target: {0}").format(path))
    return path


def recovery():
    last = pointer()
    if not last.is_file():
        raise ValueError(tr("No uninstall restore point"))
    record = b.read(last)
    folder = b.BACKUPS / record["snapshot"]
    if folder.is_symlink() or folder.resolve().parent != b.BACKUPS.resolve():
        raise ValueError(tr("Invalid install record"))
    if not resources.valid(folder / "manifest.json", record["manifest"]):
        raise ValueError(tr("Restore point missing or invalid"))
    data = b.read(folder / "manifest.json")
    names = list(data["targets"])
    if (not names or not set(names) <= own.ALLOWED | {own.RECEIPT}
            or set(names) != set(record["after"]) or b.inventory(folder) != data["entries"]):
        raise ValueError(tr("Restore point missing or invalid"))
    if seen(names) != record["after"]:
        raise ValueError(tr("Files changed since uninstall. Kept the current configuration."))
    return folder, names


def fonts_before(stage, names):
    if b.fonts.STATE not in names:
        return
    entry = own.load().get(b.fonts.STATE, {})
    if not entry.get("fonts"):
        return
    path = b.BACKUPS / entry["snapshot"] / "desktop-fonts.json"
    if not resources.valid(path, entry["fonts"]):
        raise ValueError(tr("Restore point missing or invalid"))
    active = b.fonts.desktop_values(b.HOME)
    if active is None:
        return
    selected = text(b.HOME / b.fonts.STATE / "selection").split()
    if selected and selected[0] in b.fonts.PROFILES:
        saved = b.read(path)
        for key, font in zip(b.fonts.KEYS, b.fonts.PROFILES[selected[0]]):
            if active[key] == f"'{font} 10'":
                active[key] = saved[key]
        b.write(stage / "desktop-fonts.json", active)


def validate_layout(stage, names):
    # Check the actual include graph before replacing the Niri configuration.
    if not {term.NIRI, own.FRAGMENTS, plugins.SEARCH_BIND, rdp.KEY, b.XWAYLAND[1]}.intersection(names):
        return
    if not shutil.which("niri"):
        return
    root = b.HOME / ".config/niri"
    config = (stage if term.NIRI in names else b.HOME) / term.NIRI
    if not config.is_file() or config.is_symlink():
        return
    with tempfile.TemporaryDirectory() as temp:
        tmp = Path(temp)
        for name in ("config.kdl", "dms", "niriflow-rdp.kdl", "niriflow-xwayland.kdl"):
            rel = ".config/niri/" + name
            src = (stage if rel in names else b.HOME) / rel
            if b.exists(src):
                b.copy(src, tmp / name)
        if plugins.SEARCH_BIND in names:
            bind = tmp / "dms/binds.kdl"
            if bind.parent.is_symlink():
                raise ValueError(tr("Unsafe target: {0}").format(bind))
            bind.unlink(missing_ok=True)
            if b.exists(stage / plugins.SEARCH_BIND):
                b.copy(stage / plugins.SEARCH_BIND, bind)
        if root.is_dir():
            for other in root.iterdir():
                rel = ".config/niri/" + other.name
                if rel not in names and not b.exists(tmp / other.name):
                    (tmp / other.name).symlink_to(other)
        subprocess.run(["niri", "validate", "-c", tmp / "config.kdl"], check=True, timeout=15)


def transact(stage, names, before, undo=False):
    safe_service(names)
    validate_layout(stage, names)
    if seen(names) != before:
        raise ValueError(tr("Concurrent change detected. Restore stopped."))
    saved = b.snapshot(names, tr("Before undoing uninstall") if undo else tr("Before uninstall"))
    if seen(names) != before or any(own.stamp(saved / name) != sig for name, sig in before.items()):
        raise ValueError(tr("Concurrent change detected. Restore stopped."))
    try:
        b.deploy(stage, names, backup=saved)
        reload_units(names)
        if undo:
            pointer().unlink()
        else:
            store(pointer(), dict(snapshot=saved.name, manifest=resources.digest(saved / "manifest.json"),
                                  after=seen(names)))
    except BaseException:
        b.deploy(saved, names, backup=stage)
        reload_units(names)
        raise


def run(*, undo=False, dry=False, yes=False):
    if not dry:
        require_idle()
    with tempfile.TemporaryDirectory() as temp:
        if undo:
            stage, names = recovery()
        else:
            stage = Path(temp)
            names, retained = plan(stage)
            for name in retained:
                print(tr("Preserve"), name)
            fonts_before(stage, names)
        if not names:
            print(tr("No managed files to remove."))
            return 0
        before = seen(names)
        print(tr("Restore the pre-uninstall snapshot") if undo else tr("Uninstall NiriFlow for this user"))
        for name in names:
            print("  " + (tr("Restore or merge") if b.exists(stage / name) else tr("Remove")), name)
        print(tr("Keeps installed applications, login manager, system packages, personal files, credentials, firewall, project checkout and backups."))
        if dry:
            print(tr("Preview only. Nothing changed."))
            return 0
        if not yes and input(tr("Apply this plan? [y/N] ")).strip().casefold() not in ("yes", "y", "是"):
            print(tr("Cancelled."))
            return 0
        with update_center.exclusive():
            if undo:
                if recovery() != (stage, names):
                    raise ValueError(tr("Restore point changed. Confirm again."))
            else:
                # Recheck the selection after confirmation, including paths skipped earlier.
                with tempfile.TemporaryDirectory() as check:
                    again, _ = plan(Path(check))
                    if names != again or any(own.stamp(stage / n) != own.stamp(Path(check) / n) for n in names):
                        raise ValueError(tr("Concurrent change detected. Restore stopped."))
            transact(stage, names, before, undo)
        print(tr("Uninstall undone. Sign in again to apply.") if undo else
              tr("Uninstalled. To undo, run ./install.sh --undo-uninstall from this checkout."))
        return 0


def repair():
    require_idle()
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        names = []
        records = own.load()
        for name in (*b.EXTRAS, ".local/bin/dms-open-cheatsheet", ".local/bin/niri-workspace-tab",
                     term.NIRI, first_login.COMMAND):
            live = own.safe(b.HOME, name)
            if b.exists(live) or (name not in records and not legacy_desktop()):
                continue
            target = stage / name
            if name == first_login.COMMAND:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.symlink_to(b.ROOT / "niriflow")
            else:
                b.copy(b.ROOT / b.EXTRAS.get(name, name), target)
            if name == term.NIRI:
                from core import shortcuts
                choice = text(b.HOME / term.SELECTION).strip().split(":")[-1]
                if choice not in term.DESKTOP:
                    continue
                target.write_text(shortcuts.localize(term.configure_niri(target.read_text(), choice)))
                (target.parent / "dms").symlink_to(b.HOME / own.FRAGMENTS)
                subprocess.run(["niri", "validate", "-c", target], check=True)
            names.append(name)
        if not names:
            print(tr("No missing entry files found. Use plugin repair or redeploy for other components."))
            return 0
        print(tr("Restore missing entries"), *names, sep="\n  ")
        if input(tr("Continue? [y/N] ")).strip().casefold() not in ("y", "yes", "是"):
            return 0
        with update_center.exclusive():
            require_idle()
            if any(b.exists(own.safe(b.HOME, name)) for name in names):
                raise ValueError(tr("Concurrent change detected. Restore stopped."))
            b.deploy(stage, names, tr("Before repair"), managed=True)
            reload_units(names)
        return 0
