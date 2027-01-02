"""Track the first pre-install copy and last deployed fingerprints per managed path."""
import hashlib
import json
import os
from pathlib import Path
import tempfile

from core import backup as b, first_login, plugins, resources
from core.i18n import tr
from modules.rdp import integration as rdp

RECEIPT = ".local/state/niriflow/managed.json"
FRAGMENTS = ".config/niri/dms"
JSON_FILES = {b.fonts.DMS, b.SESSION, plugins.SETTINGS, plugins.LOCK}
OLD_STOCK = ".config/systemd/user/niri.service.d/94-niriflow-stock-test.conf"
VM_DIR = ".local/lib/niri-dms/vmware"
VM_UNIT = r".config/systemd/user/app-vmware\x2duser@autostart.service.d/70-niri-dms-vmware.conf"
VM = (VM_UNIT, *(VM_DIR + "/" + p for p in
                ("start.sh", "build-id", "plugins/libdndcp.so", "plugins/libdesktopEvents.so")))
ASSETS = tuple(b.fonts.FILES + "/" + part for part in ("symbols", "sarasa", "kitty-fetch"))
ALLOWED = frozenset((*b.TARGETS, *b.XWAYLAND, *b.appearance.TARGETS, *first_login.TARGETS,
                     *b.fonts.COMMON, *ASSETS, b.shell.LIB, b.fetch.LIB, b.shell.effects.FONT_DIR,
                     *rdp.ALLOWED, *VM, OLD_STOCK, plugins.SEARCH_BIND, plugins.OLD_CHECKOUT,
                     ".local/bin/niri-dms-start", rdp.LIB + "/active.kdl"))


def safe(base, name):
    if name not in ALLOWED and name != RECEIPT:
        raise ValueError(tr("Unknown managed path: {0}").format(name))
    path = base / name
    # A symlink at the leaf can be saved and unlinked without following it.
    if path.parent.resolve() != path.parent or b.ROOT.is_relative_to(path.resolve()):
        raise ValueError(tr("Unsafe target: {0}").format(path))
    return path


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def stamp(path):
    return digest(rdp.fingerprint(path))


def attributes(path, name):
    if name in JSON_FILES and path.is_file() and not path.is_symlink():
        data = b.read(path)
        if name == plugins.LOCK:
            data = data["plugins"]
        return {key: digest(value) for key, value in data.items()}
    if name == FRAGMENTS and path.is_dir() and not path.is_symlink():
        return {p.name: stamp(p) for p in path.iterdir()}
    return {}


def load():
    path = safe(b.HOME, RECEIPT)
    if not b.exists(path):
        return {}
    if path.is_symlink():
        raise ValueError(tr("Unsafe target: {0}").format(path))
    record = b.read(path)
    if not isinstance(record, dict) or not set(record) <= ALLOWED:
        raise ValueError(tr("Invalid install record"))
    return record


def remember(saved, names):
    record = load()
    for name in names:
        if name in b.shell.STYLE_FILES:
            if b.shell.LIB in record:
                record[b.shell.LIB]["last"] = stamp(b.HOME / b.shell.LIB)
                remember_image(b.shell.LIB, record[b.shell.LIB])
            continue
        if name not in ALLOWED:
            raise ValueError(tr("Unknown managed path: {0}").format(name))
        old, new = safe(saved, name), safe(b.HOME, name)
        if name == plugins.SEARCH_BIND and FRAGMENTS in record:
            entry = record[FRAGMENTS]
            entry["last"] = stamp(b.HOME / FRAGMENTS)
            entry["fields"]["binds.kdl"] = stamp(new)
            remember_image(FRAGMENTS, entry)
            continue
        if name == FRAGMENTS and plugins.SEARCH_BIND in record:
            # A previous search-only deployment predates the desktop snapshot.
            record.setdefault(name, baseline(saved, name))["bind"] = record.pop(plugins.SEARCH_BIND)
        before, after = stamp(old), stamp(new)
        if name not in record and name in plugins.TARGETS and (saved / plugins.CHECKOUT / ".git").is_dir():
            # A plugin upgrade on a pre-receipt desktop must not turn the old
            # NiriFlow checkout into a user's pre-installation configuration.
            continue
        if name not in record and name == b.terminals.NIRI and old.is_file() and not old.is_symlink():
            prior = old.read_text()
            if "niriflow-session" in prior or "niri-dms-start" in prior:
                continue
        if before == after and name not in record:
            continue
        if name not in record:
            record[name] = baseline(saved, name)
        entry = record[name]
        entry.update(last=after, fields=attributes(new, name))
        remember_image(name, entry)
    if record:
        path = safe(b.HOME, RECEIPT)
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
            file = Path(tmp) / "receipt"
            b.write(file, record)
            os.replace(file, path)


def baseline(saved, name):
    item = {"snapshot": saved.name, "original": stamp(safe(saved, name))}
    fonts = saved / "desktop-fonts.json"
    if name == b.fonts.STATE and fonts.is_file():
        item["fonts"] = resources.digest(fonts)
    return item


def source(entry, name):
    saved = b.BACKUPS / entry["snapshot"]
    if saved.is_symlink() or saved.resolve().parent != b.BACKUPS.resolve():
        raise ValueError(tr("Invalid install record"))
    old = safe(saved, name)
    if not saved.is_dir() or stamp(old) != entry["original"]:
        raise ValueError(tr("Installation backup missing or modified: {0}").format(name))
    return old


# Keep a content-addressed copy of generated settings, not whole plugin clones,
# credentials, system packages or compositor builds. Repeated installs reuse it.
RECOVERABLE = frozenset((*b.CONFIG_FILES, b.TERMINALS, *b.terminals.KITTY,
                         *b.terminals.GHOSTTY, *b.terminals.MAINS, b.terminals.SELECTION,
                         *b.appearance.TARGETS, b.fonts.STATE, b.fonts.FC, b.fetch.LIB,
                         b.shell.LIB, b.terminals.BAR, *ASSETS, b.shell.effects.FONT_DIR, *first_login.TARGETS)) - {b.CURSOR, plugins.LOCK}


def image(key):
    import re
    if not re.fullmatch("[a-f0-9]{64}", key):
        raise ValueError(tr("Invalid install record"))
    base = b.HOME / ".local/state/niriflow/repair-files"
    if base.resolve() != base:
        raise ValueError(tr("Unsafe target: {0}").format(base))
    return base / key


def remember_image(name, item):
    path = safe(b.HOME, name)
    item.pop("image", None)
    if name == b.CURSOR and path.is_dir() and not path.is_symlink():
        item["cursor"] = b.inventory(path)
    if name not in RECOVERABLE or not b.exists(path):
        return
    dest = image(item["last"])
    dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not b.exists(dest):
        with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
            new = Path(temp) / "copy"
            b.copy(path, new)
            if stamp(new) != item["last"]:
                raise ValueError(tr("Concurrent change detected. Restore stopped."))
            new.rename(dest)
    item["image"] = item["last"]
