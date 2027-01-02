"""Mirror DMS's live mode and cursor in the current Niri session."""
import json
import os
from pathlib import Path
import signal
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from x11 import Bridge

HOME = Path.home()
CONFIG = HOME / ".config/dms/settings.json"
SESSION = HOME / ".local/state/dms/session.json"
SCHEMA = "org.gnome.desktop.interface"


def preferences(settings, session, adw):
    light = session.get("isLightMode", False)
    if type(light) is not bool:
        raise ValueError("invalid DMS mode")
    if adw:
        theme = "adw-gtk3" if light else "adw-gtk3-dark"
    else:
        theme = "Adwaita" if light else "NiriFlow-dark"
    cursor = settings.get("cursorSettings", {})
    name, size = cursor.get("theme"), cursor.get("size")
    if (not isinstance(name, str) or not name.isprintable() or any(c in name for c in "/,;\\")
            or name in ("", ".", "..") or type(size) is not int or not 1 <= size <= 512):
        raise ValueError("invalid DMS cursor")
    return {"gtk-theme": theme,
            "color-scheme": "default" if light else "prefer-dark",
            "cursor-theme": name, "cursor-size": size}


def has_theme():
    roots = [HOME / ".themes", HOME / ".local/share/themes"]
    roots.extend(Path(path) / "themes" for path in
                 os.getenv("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":") if path)
    return all(any((root / theme / "gtk-3.0/gtk.css").is_file() for root in roots)
               for theme in ("adw-gtk3", "adw-gtk3-dark"))


class CursorLinks:
    """Provide legacy default cursors only when no user default exists."""

    def __init__(self, home):
        self.roots = (home / ".icons", home / ".local/share/icons")
        self.home = home
        self.owned = {}
        self.defaults = {}
        self.name = None

    def clear(self):
        for path, target in self.owned.items():
            if path.is_symlink() and path.readlink() == target:
                path.unlink()
        self.owned.clear()
        for path, data in self.defaults.items():
            if path.is_file() and not path.is_symlink() and path.read_bytes() == data:
                path.unlink()
                try:
                    path.parent.rmdir()
                except OSError:
                    pass
        self.defaults.clear()

    def select(self, name):
        if self.name == name:
            return
        self.clear()
        self.name = name
        if name == "default" or any((root / "default").is_symlink() or
                                     (root / "default").exists() for root in self.roots):
            return
        source = next((root / name for root in (*self.roots, Path("/usr/share/icons"))
                       if (root / name / "cursors/left_ptr").is_file()), None)
        if source:
            for root in self.roots:
                if not root.resolve().is_relative_to(self.home):
                    continue
                root.mkdir(exist_ok=True, parents=True)
                alias = root / name
                if not alias.exists() and not alias.is_symlink():
                    alias.symlink_to(source)
                    self.owned[alias] = source
                path = root / "default/index.theme"
                path.parent.mkdir()
                data = f"[Icon Theme]\n# NiriFlow\nInherits={name}\n".encode()
                with path.open("xb") as stream:
                    stream.write(data)
                self.defaults[path] = data


def run():
    from gi.repository import Gio, GLib
    desktop = Gio.Settings.new(SCHEMA)
    original_cursor = desktop["cursor-theme"], desktop["cursor-size"]
    loop = GLib.MainLoop()
    bridge = None
    disconnected = False

    def process_x11(fd, condition):
        nonlocal disconnected
        if condition & (GLib.IO_HUP | GLib.IO_ERR):
            disconnected = True
            loop.quit()
            return False
        return bridge.events()

    if os.getenv("DISPLAY"):
        try:
            from Xlib.display import Display
            bridge = Bridge(Display())
            GLib.io_add_watch(bridge.d.fileno(), GLib.PRIORITY_DEFAULT, GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, process_x11)
        except ImportError:
            print("python-xlib missing. Syncing Wayland only.", flush=True)

    links = CursorLinks(HOME)
    saved, applied = {}, {}
    pending = None

    def sync():
        nonlocal pending
        pending = None
        try:
            values = preferences(json.loads(CONFIG.read_text()), json.loads(SESSION.read_text()), has_theme())
        except (OSError, ValueError, AttributeError) as err:
            print("Waiting for DMS settings", err, flush=True)
            return False
        try:
            links.select(values["cursor-theme"])
        except OSError as err:
            print("Cannot create cursor compatibility link", err, flush=True)
        for key, value in values.items():
            if desktop[key] != value:
                if key not in saved:
                    saved[key] = desktop.get_user_value(key)
                desktop[key] = value
                applied[key] = value
        if bridge:
            # GTK 4 on X11 does not always receive the portal's CSS media query.
            theme = values["gtk-theme"]
            if theme == "adw-gtk3-dark" and not (HOME / ".config/gtk-4.0/dank-colors.css").exists():
                theme = "NiriFlow-dark"
            xvalues = {"Net/ThemeName": theme,
                       "Net/IconThemeName": desktop["icon-theme"],
                       "Gtk/CursorThemeName": values["cursor-theme"],
                       "Gtk/CursorThemeSize": values["cursor-size"]}
            if xvalues != bridge.values:
                bridge.update(xvalues)
        return False

    def changed(*args):
        nonlocal pending
        if pending:
            GLib.source_remove(pending)
        pending = GLib.timeout_add(350, sync)

    def modified(monitor, file, other, event):
        if any(f and f.get_path() in (str(CONFIG), str(SESSION)) for f in (file, other)):
            changed()

    monitors = []
    for path in (CONFIG, SESSION):
        monitor = Gio.File.new_for_path(str(path.parent)).monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES, None)
        monitor.connect("changed", modified)
        monitors.append(monitor)
    desktop.connect("changed", lambda obj, key: changed() if key in (
        "icon-theme", "gtk-theme", "color-scheme", "cursor-theme", "cursor-size") else None)
    try:
        from gi.repository import GLibUnix
        add_signal = GLibUnix.signal_add
    except ImportError:
        add_signal = GLib.unix_signal_add
    add_signal(GLib.PRIORITY_DEFAULT, signal.SIGTERM, loop.quit)
    try:
        sync()
        loop.run()
    finally:
        for key, old in saved.items():
            if desktop[key] == applied[key]:
                if old is None:
                    desktop.reset(key)
                else:
                    desktop.set_value(key, old)
        Gio.Settings.sync()
        links.clear()
        if bridge and not disconnected:
            bridge.close(original_cursor)
    if disconnected:
        sys.exit("X11 connection closed")


if __name__ == "__main__":
    if not os.getenv("NIRI_SOCKET") or not Path(os.environ["NIRI_SOCKET"]).is_socket():
        sys.exit("Run in a Niri session")
    run()
