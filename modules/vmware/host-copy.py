#!/usr/bin/env python3
"""Optional Linux Workstation host helper. Nothing installs it automatically."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys


def message(en, zh):
    code = os.getenv("LC_ALL") or os.getenv("LC_MESSAGES") or os.getenv("LANG", "")
    return zh if re.match(r"^zh(?:[_.-]|$)", code, re.I) else en


def is_workstation(window):
    """Limit the optional focus listener to the local VMware UI process."""
    if not re.fullmatch(r"0x[0-9a-fA-F]{1,12}", window) or int(window, 16) == 0:
        return False
    result = subprocess.run(["xprop", "-id", window, "WM_CLASS", "_NET_WM_PID"],
                            capture_output=True, text=True)
    pid = re.search(r"_NET_WM_PID\(CARDINAL\) = (\d+)", result.stdout)
    if not pid or 'WM_CLASS(STRING) = "vmware", "Vmware"' not in result.stdout:
        return False
    proc = Path("/proc") / pid[1]
    try:
        return proc.stat().st_uid == os.getuid() and (proc / "comm").read_text().strip() == "vmware"
    except OSError:
        return False


def transfer(selection):
    ok, atoms = selection.wait_for_targets()
    if not ok:
        return False
    names = [a.name().lower() for a in atoms]
    if any(s.startswith(("image/", "text/uri-list", "x-special/")) or
           any(marker in s for marker in ("password", "sensitive", "secret")) for s in names):
        return False
    value = selection.wait_for_text()
    if not value:
        return False
    selection.set_text(value, -1)
    selection.store()
    return True


def main():
    parser = argparse.ArgumentParser(description=message("Forward plain text to the host XWayland clipboard", "把当前纯文本交给宿主机的 XWayland 剪贴板"))
    parser.add_argument("--watch", action="store_true", help=message("Refresh text when entering VMware. Press Ctrl+C to stop.", "只在切入 VMware 窗口时重新提供当前文本，Ctrl+C 退出"))
    args = parser.parse_args()
    if not os.environ.get("DISPLAY") or not os.environ.get("WAYLAND_DISPLAY"):
        sys.exit(message("Requires a Linux host with Wayland and XWayland.", "需要同时运行 Wayland 和 XWayland 的 Linux 宿主机。"))
    os.environ["GDK_BACKEND"] = "x11"
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, GLib, Gtk
    selection = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
    if not args.watch:
        if not transfer(selection):
            sys.exit(message("No text to forward. Skipped.", "没有可转交的文本，已跳过。"))
        print(message("Text forwarded to XWayland. Switch to VMware.", "已将当前文本提供给 XWayland，请切入 VMware。"), flush=True)
        def listen():
            selection.connect("owner-change", lambda *_: Gtk.main_quit())
            return False
        GLib.timeout_add(150, listen)
        GLib.timeout_add_seconds(45, Gtk.main_quit)
        Gtk.main()
        return

    # Subscribe only to window focus changes. Never monitor keys or clipboard history.
    with subprocess.Popen(["xprop", "-root", "-spy", "_NET_ACTIVE_WINDOW"],
                          stdout=subprocess.PIPE, text=True) as focus:
        last = None
        def changed(_fd, event):
            nonlocal last
            if event & (GLib.IO_HUP | GLib.IO_ERR):
                Gtk.main_quit()
                return False
            line = focus.stdout.readline()
            window = line.split()[-1] if line.strip() else ""
            if window != last and is_workstation(window):
                transfer(selection)
            last = window
            return True

        GLib.io_add_watch(focus.stdout, GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, changed)
        try:
            Gtk.main()
        finally:
            focus.terminate()


if __name__ == "__main__":
    main()
