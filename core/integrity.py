"""Offline inventory and narrowly scoped repair shared by the CLI and DMS."""
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from core import backup as b, first_login, ownership as own, plugins, progress, resources
from core.i18n import tr
from core.update_health import store
from modules.rdp import integration as rdp

ENTRY = (*b.EXTRAS, ".local/bin/dms-open-cheatsheet", ".local/bin/niri-workspace-tab",
         b.terminals.NIRI, first_login.COMMAND)
LAYOUT = {b.terminals.NIRI, own.FRAGMENTS, b.fonts.DMS, plugins.SETTINGS, b.SESSION, *b.EXTRAS}
UNDO = "last-repair.json"


def package_gaps(names, distro):
    """Query the local package database only. Never take command options from a receipt."""
    if not names:
        return []
    if not all(isinstance(n, str) and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.+_-]*", n) for n in names):
        raise ValueError(tr("Invalid install record"))
    if distro == "fedora":
        cmd = ["rpm", "-q", "--qf", "%{NAME}\\n"]
    elif distro in ("ubuntu", "debian"):
        cmd = ["dpkg-query", "-W", "-f=${db:Status-Status} ${Package}\\n"]
    elif distro in ("arch", "cachyos", "endeavouros"):
        cmd = ["pacman", "-Qq"]
    else:
        raise ValueError(tr("Unsupported distribution: {0}").format(distro))
    result = subprocess.run(cmd + sorted(names), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            text=True, timeout=20)
    found = {line.removeprefix("installed ") for line in result.stdout.splitlines()}
    if result.returncode not in (0, 1) and not found.intersection(names):
        raise ValueError(tr("Package database unavailable"))
    if result.returncode and not found.intersection(names):
        # Some tools suppress all output when a single argument is unknown.
        check = subprocess.run(cmd, capture_output=True, text=True, timeout=20) if cmd[0] == "pacman" else None
        if check and not check.returncode:
            found = set(check.stdout.splitlines())

    return sorted(set(names) - found)


def missing_members(live, expected, cursor=False):
    """Do not follow redirected subtrees or replace edited, non-empty settings."""
    current = b.inventory(live)
    gaps = []
    for key, sig in expected.items():
        if sig == ["directory"]:
            continue
        if current.get(key) == sig:
            continue
        if key not in current:
            gaps.append(key)
        elif cursor and sig[0] == current[key][0] == "file" and key.startswith("cursors/"):
            with (live / key).open("rb") as f:
                if f.read(4) != b"Xcur":
                    gaps.append(key)
    return gaps


def plugin_gaps(repo):
    """Repair individual missing links locally. Never replace a foreign checkout."""
    gaps = {}
    for key in plugins.IDS:
        name = f"{plugins.DIRECTORY}/{key}"
        for suffix in ("", ".meta"):
            path = own.safe(b.HOME, name + suffix)
            if not b.exists(path):
                gaps[name + suffix] = []
            elif not suffix and (not path.is_symlink() or path.resolve() != (repo / key).resolve()):
                raise ValueError(tr("Incorrect plugin path for {0}").format(key))
            elif suffix and (path.is_symlink() or not path.is_file()):
                raise ValueError(tr("Incorrect update source for {0}").format(key))
    if not (repo / ".git").is_dir():
        if b.exists(repo):
            raise ValueError(tr("Unexpected repository source or uncommitted changes. Kept {0}").format(repo))
        return {}, True
    if repo.is_symlink() or plugins.git("-C", repo, "config", "--get", "remote.origin.url") != plugins.URL:
        raise ValueError(tr("Plugin files or lock"))
    if plugins.dirty(repo):
        raise ValueError(tr("Save local plugin changes before updating."))
    if gaps and (b.HOME / plugins.LOCK).is_file():
        if plugins.git("-C", repo, "rev-parse", "HEAD") == plugins.revision(b.read(b.HOME / plugins.LOCK)):
            return gaps, False
    return {}, True


def inspect():
    from core import removal, update_center
    records = own.load()
    desktop = removal.legacy_desktop() or b.terminals.NIRI in records
    journal = progress.state("install.json")
    removed = removal.pointer()
    data = progress.load() if (desktop or not removed.exists() or
                               (journal.exists() and journal.stat().st_mtime_ns > removed.stat().st_mtime_ns)) else {}
    pending = data.get("step", len(progress.STEPS) - 1)
    resume = pending < len(progress.STEPS) - 1
    files, notes, packages = {}, [], []
    targets = set(records)
    if desktop:
        targets.update((*ENTRY, b.CURSOR, own.FRAGMENTS, b.fonts.DMS, plugins.SETTINGS, b.SESSION))
    for name in sorted(targets):
        if name in plugins.TARGETS or name == plugins.OLD_CHECKOUT:
            continue
        item = records.get(name, {})
        if name in rdp.ALLOWED and (b.HOME / rdp.BASE / "disabled.conf").exists():
            continue
        if item.get("last") == own.digest(None):
            continue
        try:
            live = own.safe(b.HOME, name)
            key = item.get("image")
            if name == b.CURSOR:
                if live.is_symlink() or (live.exists() and not live.is_dir()):
                    notes.append(name)
                elif not live.exists():
                    files[name] = []
                elif item.get("cursor"):
                    gaps = missing_members(live, item["cursor"], True)
                    if gaps:
                        files[name] = gaps
                elif not all((live / sub).is_file() for sub in ("cursors/default", "index.theme")):
                    files[name] = ["*"]
            elif key and name in own.RECOVERABLE:
                src = own.image(key)
                if not b.exists(live):
                    if b.exists(src):
                        files[name] = []
                    else:
                        notes.append(name)
                elif live.is_dir() and not live.is_symlink() and src.is_dir() and not src.is_symlink():
                    gaps = missing_members(live, b.inventory(src))
                    if gaps:
                        files[name] = gaps
                elif live.is_symlink() and not live.exists():
                    notes.append(name)
            elif not b.exists(live):
                if name in ENTRY or (desktop and name in LAYOUT and (b.ROOT / name).exists()):
                    files[name] = []
                else:
                    notes.append(name)
            if name in own.JSON_FILES and live.is_file() and not isinstance(b.read(live), dict):
                notes.append(name)
        except (ValueError, OSError, RuntimeError):
            notes.append(name)

    group = b.HOME / plugins.CHECKOUT
    wants_plugins = desktop or bool(targets.intersection(plugins.TARGETS)) or group.exists()
    sync = False
    if wants_plugins:
        try:
            plugins.verify(b.HOME)
            if plugins.dirty(group):
                notes.append(tr("Save local plugin changes before updating."))
        except (ValueError, SyntaxError, OSError, KeyError, TypeError, AttributeError, subprocess.SubprocessError):
            try:
                missing, sync = plugin_gaps(group)
                files.update(missing)
            except (ValueError, OSError, TypeError, KeyError, subprocess.SubprocessError):
                notes.append(tr("Plugin files or lock"))
    if desktop and not resume:
        selection = b.HOME / b.terminals.SELECTION
        if selection.is_file() and not selection.is_symlink():
            choice = selection.read_text().strip().split(":")[0]
            for app in b.terminals.DESKTOP:
                if choice in (app, "both") and not shutil.which(app) and app not in data.get("packages", []):
                    notes.append(app.title())
        if (b.HOME / b.fetch.LIB / ".managed").is_file() and not shutil.which("fastfetch") and "fastfetch" not in data.get("packages", []):
            notes.append("Fastfetch")
        if (b.HOME / b.shell.LIB / ".managed").is_file() and not (
                (b.HOME / b.shell.LIB / "starship").is_file() or shutil.which("starship")):
            notes.append("Starship")
    if desktop and data and not resume:
        selected = data["options"]
        if selected["font-profile"] != "keep":
            try:
                families = b.fonts.installed()
                for key, family in (("symbols", b.fonts.SYMBOLS), ("sarasa", "Sarasa Mono SC")):
                    if key == "sarasa" and selected["font-profile"] != "cjk":
                        continue
                    name = b.fonts.FILES + "/" + key
                    if family not in families and not b.exists(own.safe(b.HOME, name)):
                        files.setdefault(name, [])
            except (ValueError, OSError, subprocess.SubprocessError):
                notes.append(tr("Fonts"))
        try:
            packages = package_gaps(data["packages"], update_center.distro())
        except (OSError, ValueError, subprocess.SubprocessError):
            notes.append(tr("Package database unavailable"))
    if desktop:
        for cmd in ("niri", "dms"):
            if not shutil.which(cmd) and cmd not in packages and not (cmd == "dms" and "dux-shell" in packages):
                notes.append(cmd)
        if not files.keys() & LAYOUT and shutil.which("niri"):
            try:
                subprocess.run(["niri", "validate", "-c", b.HOME / b.terminals.NIRI],
                               capture_output=True, check=True, timeout=12)
            except (OSError, subprocess.SubprocessError):
                notes.append(tr("Check Niri configuration"))
    if data and not resume and desktop and not (b.HOME / rdp.BASE / "disabled.conf").exists():
        for name in (rdp.DROP, rdp.UNIT, rdp.LIB + "/.managed"):
            if not (b.HOME / name).is_file():
                notes.append(tr("Remote desktop integration"))
                break
    actions = [*packages, *files]
    if sync:
        actions.append(tr("DMS plugins"))
    if resume:
        actions.insert(0, tr("Continue installation") + " · " + progress.STEPS[pending])
    # Do not expose content hashes or installation paths of unrelated apps to DMS.
    return dict(files=files, packages=packages, sync=sync, review=sorted(set(notes)),
                actions=actions, resume=resume, logout=resume or bool(files.keys() & LAYOUT),
                limited=not bool(data), canUndo=progress.state(UNDO).is_file())


def stage_file(stage, name, members):
    from core import shortcuts
    live = own.safe(b.HOME, name)
    dest = stage / name
    item = own.load().get(name, {})
    if name in plugins.TARGETS and name not in (plugins.LOCK, plugins.CHECKOUT):
        dest.parent.mkdir(parents=True, exist_ok=True)
        key = dest.stem
        if dest.suffix:
            dest.write_text(f"repo={plugins.URL}\npath={key}\nrepodir={plugins.REPO_ID}\n")
        else:
            dest.symlink_to(Path(".repos") / plugins.REPO_ID / key)
    elif name == b.CURSOR:
        resources.stage_cursor(dest)
    elif name in own.RECOVERABLE and item.get("image"):
        src = own.image(item["image"])
        if own.stamp(src) != item["last"]:
            raise ValueError(tr("Installation backup missing or modified: {0}").format(name))
        b.copy(src, dest)
    elif name in own.ASSETS:
        key = dest.name
        b.fonts.provision(b.ROOT, b.HOME, stage, "cjk" if key == "sarasa" else "modern", only=key)
        if not dest.is_dir():
            raise ValueError(tr("Could not restore the font. Check the network or offline cache."))
    elif name == first_login.COMMAND:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.symlink_to(b.ROOT / "niriflow")
    elif name in (*ENTRY, *LAYOUT):
        b.copy(b.ROOT / b.EXTRAS.get(name, name), dest)
        if name == b.terminals.NIRI:
            selection = b.HOME / b.terminals.SELECTION
            choice = selection.read_text().strip().split(":")[-1] if selection.is_file() else "kitty"
            dest.write_text(shortcuts.localize(b.terminals.configure_niri(dest.read_text(), choice)))
    else:
        raise ValueError(tr("Unknown managed path: {0}").format(name))
    if not members:
        if b.exists(live):
            raise ValueError(tr("Concurrent change detected. Restore stopped."))
        return
    with tempfile.TemporaryDirectory(dir=stage) as tmp:
        fresh = Path(tmp) / "source"
        dest.rename(fresh)
        b.copy(live, dest)
        expected = b.inventory(fresh)
        gaps = missing_members(dest, expected, name == b.CURSOR)
        if members != ["*"] and sorted(members) != sorted(gaps):
            raise ValueError(tr("Installation changed. Review the current state again."))
        for key in gaps:
            dst = dest / key
            if dst.parent.resolve() != dst.parent:
                raise ValueError(tr("Unsafe target: {0}").format(dst))
            if b.exists(dst):
                dst.unlink()  # only invalid Xcursor data selected above
            b.copy(fresh / key, dst)


def commit(stage, names, before, undo=False):
    from core import removal
    if set(names) & LAYOUT:
        removal.require_idle()
    removal.validate_layout(stage, names)
    if removal.seen(names) != before:
        raise ValueError(tr("Concurrent change detected. Restore stopped."))
    new_fonts = [n for n in names if n in own.ASSETS and n not in own.load()] if not undo else []
    if new_fonts:
        names = [*names, own.RECEIPT]
        before.update(removal.seen([own.RECEIPT]))
        b.copy(b.HOME / own.RECEIPT, stage / own.RECEIPT)
    saved = b.snapshot(names, tr("Before undoing repair") if undo else tr("Before repair"))
    if removal.seen(names) != before or any(own.stamp(saved / n) != before[n] for n in names):
        raise ValueError(tr("Concurrent change detected. Restore stopped."))
    pointer = progress.state(UNDO)
    try:
        b.deploy(stage, names, backup=saved)
        if new_fonts:
            own.remember(saved, new_fonts)
        if not undo and set(names).intersection(plugins.TARGETS):
            plugins.verify(b.HOME)
        removal.reload_units(names)
        if undo:
            pointer.unlink()
        else:
            store(pointer, dict(snapshot=saved.name, manifest=resources.digest(saved / "manifest.json"),
                                after=removal.seen(names)))
    except BaseException:
        b.deploy(saved, names, backup=stage)
        raise


def undo():
    from core import update_center
    with update_center.exclusive():
        data = b.read(progress.state(UNDO))
        if not own.load() and not (b.HOME / plugins.CHECKOUT).exists() and not removal.legacy_desktop():
            raise ValueError(tr("No restore point created by Update Center yet"))
        saved = b.BACKUPS / data["snapshot"]
        names = tuple(data["after"])
        if (not names or not set(names) <= own.RECOVERABLE | {b.CURSOR, own.RECEIPT} | set(plugins.TARGETS)
                or saved.is_symlink() or saved.resolve().parent != b.BACKUPS.resolve()
                or not resources.valid(saved / "manifest.json", data["manifest"])
                or b.inventory(saved) != b.read(saved / "manifest.json")["entries"]
                or set(b.read(saved / "manifest.json")["targets"]) != set(names)):
            raise ValueError(tr("Backup missing or modified. Restore stopped."))
        commit(saved, names, data["after"], undo=True)


def repair(plan):
    from core import removal, update_center
    if plan["logout"]:
        removal.require_idle()
    with update_center.exclusive(), tempfile.TemporaryDirectory() as temp:
        if inspect() != plan or plan["resume"]:
            raise ValueError(tr("Installation changed. Review the current state again."))
        stage = Path(temp).resolve()
        files = plan["files"]
        names = list(files)
        if plan["sync"]:
            for name in plugins.TARGETS:
                own.safe(b.HOME, name)
            names += list(plugins.TARGETS)
        before = removal.seen(names)
        for name, members in files.items():
            stage_file(stage, name, members)
        if plan["sync"]:
            if plugins.stage_plugins(b.ROOT, b.HOME, stage):
                raise ValueError(tr("Check the old checkout and migrate plugin links"))
        if plan["packages"]:
            subprocess.run(["bash", "-euc", '. /etc/os-release; . ./distros/packages.sh; install_selected "$@"',
                            "niriflow", *plan["packages"]], cwd=b.ROOT, check=True, umask=0o022)
        if names:
            commit(stage, names, before)
