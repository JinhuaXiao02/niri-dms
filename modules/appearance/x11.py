"""Publish Niri appearance alongside xwayland-satellite's per-display scale."""
import re
import struct

SCALE = {"Gdk/WindowScalingFactor", "Gdk/UnscaledDPI", "Xft/DPI"}
CURSOR = re.compile(rb"^[ \t]*Xcursor\.(?:theme|size)[ \t]*:")


def scale_settings(data):
    """Recognize only the three integer settings published by satellite."""
    if len(data) < 12 or data[0] not in (0, 1):
        return None
    endian = ">" if data[0] else "<"
    if struct.unpack_from(endian + "I", data, 8)[0] != len(SCALE):
        return None
    result = {}
    pos = 12
    try:
        for _ in SCALE:
            kind, size = struct.unpack_from(endian + "BxH", data, pos)
            if kind != 0:
                return None
            name = data[pos + 4:pos + 4 + size].decode("ascii")
            pos += 8 + ((size + 3) & ~3)
            result[name] = struct.unpack_from(endian + "i", data, pos)[0]
            pos += 4
    except (struct.error, UnicodeError):
        return None
    return result if result.keys() == SCALE and pos == len(data) else None


def pack(values, serial):
    data = bytearray(struct.pack("<B3xII", 0, serial, len(values)))
    for name, value in sorted(values.items()):
        key = name.encode()
        string = isinstance(value, str)
        data.extend(struct.pack("<BxH", string, len(key)))
        data.extend(key.ljust((len(key) + 3) & ~3, b"\0"))
        data.extend(struct.pack("<I", serial))
        if string:
            raw = value.encode()
            data.extend(struct.pack("<I", len(raw)))
            data.extend(raw.ljust((len(raw) + 3) & ~3, b"\0"))
        else:
            data.extend(struct.pack("<i", value))
    return bytes(data)


def merge_resources(raw, lines):
    keep = b"".join(row for row in raw.splitlines(True) if not CURSOR.match(row))
    if keep and not keep.endswith(b"\n") and lines:
        keep += b"\n"
    return keep + lines


class Bridge:
    def __init__(self, display):
        from Xlib import X
        self.d = display
        self.root = display.screen().root
        self.sel = display.intern_atom(f"_XSETTINGS_S{display.get_default_screen()}")
        self.prop = display.intern_atom("_XSETTINGS_SETTINGS")
        self.window = None
        self.serial = 0
        self.values = {}
        self.previous = display.get_selection_owner(self.sel)
        self.scale = {}
        self.saved = self.written = None
        if self.previous:
            self.previous.change_attributes(event_mask=X.PropertyChangeMask)
            self.scale = self.read_scale()
            if not self.scale:
                print("Keeping the existing XSettings manager", flush=True)
                return
        self.window = self.root.create_window(-1, -1, 1, 1, 0, X.CopyFromParent,
                                              event_mask=X.PropertyChangeMask)
        # Obtain a server timestamp so a newer owner always wins the selection.
        self.window.change_property(self.prop, self.prop, 8, pack({}, 0))
        while True:
            event = display.next_event()
            if event.type == X.PropertyNotify and event.window == self.window:
                stamp = event.time
                break
        if display.get_selection_owner(self.sel) != self.previous:
            self.window.destroy()
            self.window = None
            return
        self.window.set_selection_owner(self.sel, stamp)
        if display.get_selection_owner(self.sel) != self.window:
            self.window.destroy()
            self.window = None
            return
        from Xlib.protocol.event import ClientMessage
        self.root.send_event(ClientMessage(window=self.root, client_type=display.intern_atom("MANAGER"),
                                           data=(32, [stamp, self.sel, self.window.id, 0, 0])),
                             event_mask=X.StructureNotifyMask)

    def read_scale(self):
        prop = self.previous.get_full_property(self.prop, self.prop)
        return scale_settings(prop.value) if prop and prop.format == 8 else None

    def resources(self, new):
        from Xlib import Xatom
        prop = self.root.get_full_property(Xatom.RESOURCE_MANAGER, Xatom.STRING)
        raw = prop.value if prop else b""
        old = b"".join(row for row in raw.splitlines(True) if CURSOR.match(row))
        if self.saved is None:
            self.saved = old
        if new is None:
            if old != self.written:
                return
            new = self.saved
        if old != new:
            data = merge_resources(raw, new)
            if data:
                self.root.change_property(Xatom.RESOURCE_MANAGER, Xatom.STRING, 8, data)
            else:
                self.root.delete_property(Xatom.RESOURCE_MANAGER)
        self.written = new

    def update(self, values):
        name = values["Gtk/CursorThemeName"]
        size = values["Gtk/CursorThemeSize"]
        if (name, size) != (self.values.get("Gtk/CursorThemeName"), self.values.get("Gtk/CursorThemeSize")):
            set_root_cursor(name, size)
        self.values = values
        self.resources(f"Xcursor.theme:\t{name}\nXcursor.size:\t{size}\n".encode())
        self.publish()

    def publish(self):
        if self.window:
            self.serial += 1
            self.window.change_property(self.prop, self.prop, 8, pack(self.scale | self.values, self.serial))
        self.d.flush()

    def events(self, *_):
        from Xlib import X
        while self.d.pending_events():
            ev = self.d.next_event()
            if ev.type == X.SelectionClear:
                self.window = None
            elif (ev.type == X.PropertyNotify and ev.window == self.previous and ev.atom == self.prop):
                scale = self.read_scale()
                if scale and scale != self.scale:
                    self.scale = scale
                    self.publish()
        return True

    def close(self, original_cursor):
        if self.written is not None:
            self.resources(None)
            set_root_cursor(*original_cursor)
        # Satellite reacquires the selection on owner destruction.
        self.d.sync()
        self.d.close()


def set_root_cursor(name, size):
    """Set the X server's fallback arrow, including when entering an X window."""
    import ctypes as c
    try:
        x = c.CDLL("libX11.so.6")
        cursors = c.CDLL("libXcursor.so.1")
    except OSError:
        return
    x.XOpenDisplay.restype = c.c_void_p
    x.XDefaultRootWindow.restype = cursors.XcursorLibraryLoadCursor.restype = c.c_ulong
    display = c.c_void_p(x.XOpenDisplay(None))
    if not display:
        return
    try:
        cursors.XcursorSetTheme(display, name.encode())
        cursors.XcursorSetDefaultSize(display, size)
        arrow = cursors.XcursorLibraryLoadCursor(display, b"left_ptr")
        if arrow:
            x.XDefineCursor(display, c.c_ulong(x.XDefaultRootWindow(display)), c.c_ulong(arrow))
    finally:
        x.XCloseDisplay(display)
