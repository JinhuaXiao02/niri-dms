"""One validated restore point per project operation, independent of package updates."""
from contextlib import contextmanager
from pathlib import Path
import hashlib
import json
import re
import shlex
import subprocess
import tempfile
import time

from core import backup, plugins, resources
from core.update_health import store
from modules.rdp import integration as remote
from core.i18n import tr

LAST = ".local/state/niriflow/rdp/last"
PLUGIN = (*plugins.TARGETS, plugins.OLD_CHECKOUT)
RDP = (*sorted(remote.ALLOWED), LAST)
ALLOWED = frozenset((*PLUGIN, *RDP))


def stamp(path, name):
    # Git may refresh its index when status is read. Track revision and changes
    # instead of mutable .git timestamps; the saved copy is checked in full.
    if name in (plugins.CHECKOUT, plugins.OLD_CHECKOUT) and path.is_dir() and not path.is_symlink():
        if plugins.dirty(path):
            raise ValueError(tr("Local plugin changes detected. Existing files preserved."))
        return ["git", plugins.git("-C", path, "rev-parse", "HEAD"),
                plugins.git("-C", path, "config", "--get", "remote.origin.url")]
    return remote.fingerprint(path)


def state(names):
    data = {}
    for name in names:
        if name not in ALLOWED:
            raise ValueError(tr("Target outside the project backup scope"))
        path = backup.HOME / name
        if not path.parent.resolve().is_relative_to(backup.HOME):
            raise ValueError(tr("Backup target outside the home directory"))
        data[name] = stamp(path, name)
    return data


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def clean(git):
    if git("branch", "--show-current") != "main" or git("status", "--porcelain"):
        raise ValueError(tr("Save local changes and switch to main first"))


@contextmanager
def capture(folder, git, plan):
    clean(git)
    before = git("rev-parse", "HEAD")
    names = (*(PLUGIN if plan["sync"] else ()), *(RDP if plan["guard"] else ()))
    previous = state(names)
    saved = backup.snapshot(names, tr("Update Center · Before project update"))
    # The old revision must stay reachable even after a later Git cleanup.
    git("update-ref", "refs/niriflow/backups/" + saved.name, before)
    try:
        yield
    finally:
        # Also cover a partially completed update. Never restore unrelated
        # targets, even when they happen to exist in the snapshot.
        after = git("rev-parse", "HEAD")
        live = state(names)
        changed = {n: item for n, item in live.items() if item != previous[n]}
        if after != before or changed:
            store(folder / "undo.json", dict(
                before=before, after=after, snapshot=saved.name, time=int(time.time()),
                manifest=resources.digest(saved / "manifest.json"), changed=changed))


def load(folder, git):
    entry = folder / "undo.json"
    if not entry.is_file():
        raise ValueError(tr("No restore point created by Update Center yet"))
    record = backup.read(entry)
    saved = backup.BACKUPS / record["snapshot"]
    if (saved.is_symlink() or saved.resolve().parent != backup.BACKUPS.resolve()
            or not resources.valid(saved / "manifest.json", record["manifest"])):
        raise ValueError(tr("Restore point missing or invalid"))
    manifest = backup.read(saved / "manifest.json")
    if not set(record["changed"]) <= set(manifest["targets"]) <= ALLOWED:
        raise ValueError(tr("Unexpected path in restore point"))
    if backup.inventory(saved) != manifest["entries"]:
        raise ValueError(tr("Backup changed. Cannot restore safely."))
    for key in ("before", "after"):
        if not re.fullmatch("[0-9a-f]{40}", record[key]):
            raise ValueError(tr("Invalid project revision"))
    clean(git)
    if (git("rev-parse", "HEAD") != record["after"]
            or git("rev-parse", "refs/niriflow/backups/" + saved.name) != record["before"]):
        raise ValueError(tr("Project revision changed. Later updates preserved."))
    if state(record["changed"]) != record["changed"]:
        raise ValueError(tr("Files changed after the update. Current files preserved."))
    return saved, record


def review(folder, git):
    _, record = load(folder, git)
    paths = set(record["changed"])
    actions = []
    if record["before"] != record["after"]:
        actions.append(tr("Project code"))
    if paths.intersection(PLUGIN):
        actions.append(tr("DMS plugins"))
    if paths.intersection(RDP):
        actions.append(tr("Remote components"))
    return dict(actions=actions, target=record["before"], time=record["time"],
                proof=digest(record), relogin=bool(paths))


def restore(folder, git, plan):
    saved, record = load(folder, git)
    if plan["proof"] != digest(record):
        raise ValueError(tr("Restore point changed. Confirm again."))
    names = tuple(record["changed"])
    if any(remote.LIB + "/" + slot in names and remote.running_compositor(slot)
           for slot in ("niri", "niri.alt", "niri-dpms")):
        raise ValueError(tr("The active compositor must be replaced. Sign out and roll back from a TTY."))
    safety = backup.snapshot(names, tr("Update Center · Before undo"))
    move = record["after"] != record["before"]
    git("update-ref", "refs/niriflow/backups/" + safety.name, record["after"])
    if state(names) != record["changed"]:
        raise ValueError(tr("Concurrent change detected. Restore stopped."))
    clean(git)
    if git("rev-parse", "HEAD") != record["after"]:
        raise ValueError(tr("Project changed"))
    if move:
        git("switch", "--no-overwrite-ignore", "-C", "main", record["before"])
    deployed = False
    try:
        if names:
            backup.deploy(saved, names, backup=safety)
            deployed = True
        if set(names).intersection(RDP):
            remote.refresh()
        (folder / "undo.json").unlink()
    except BaseException:
        if deployed:
            backup.deploy(safety, names, backup=saved)
        if move:
            git("switch", "--no-overwrite-ignore", "-C", "main", record["after"])
        if set(names).intersection(RDP):
            remote.refresh()
        raise


def stock_plan():
    remote.check_ownership()
    names = [n for n in (remote.OVERRIDE, remote.DPMS, remote.REFRESH_LINK) if backup.exists(backup.HOME / n)]
    if not set(names).intersection({remote.OVERRIDE, remote.DPMS}):
        raise ValueError(tr("Stock Niri already selected"))
    return dict(actions=[tr("Use stock Niri at next login"), tr("Disable privacy and local input protection")],
                proof=digest(state(names)), names=names, relogin=True)


def validate_stock():
    fields = shlex.split(remote.ctl("show", "niri.service", "-p", "Environment", "--value"))
    config = next((Path(v.split("=", 1)[1]) for v in fields if v.startswith("NIRI_CONFIG=")),
                  backup.HOME / ".config/niri/config.kdl")
    if not config.resolve().is_relative_to(backup.HOME / ".config/niri") or not config.is_file():
        raise ValueError(tr("Could not verify the system Niri configuration. Kept existing launcher."))
    subprocess.run(["/usr/bin/niri", "validate", "-c", config], capture_output=True, check=True, timeout=15)


def stock(plan):
    validate_stock()
    if plan != stock_plan():
        raise ValueError(tr("Launcher configuration changed. Check again."))
    names = plan["names"]
    saved = backup.snapshot(names, tr("Update Center · Before switching to stock Niri"))
    with tempfile.TemporaryDirectory() as tmp:
        backup.deploy(Path(tmp), names, backup=saved)
        try:
            remote.refresh()
        except BaseException:
            backup.deploy(saved, names, backup=Path(tmp))
            remote.refresh()
            raise
