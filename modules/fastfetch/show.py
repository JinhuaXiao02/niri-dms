"""NiriFlow Fastfetch. Run the native binary with a per-invocation JSON config."""
import argparse
import hashlib
import json
import os
import platform
from pathlib import Path
import shutil
import sys
import tempfile

def message(en, zh):
    code = os.getenv("LC_ALL") or os.getenv("LC_MESSAGES") or os.getenv("LANG", "")
    return zh if code.lower().split(".")[0].replace("-", "_").split("_")[0] == "zh" else en


HERE = Path(__file__).resolve().parent
if __package__:
    from modules.shell import colors
else:
    sys.path.insert(0, str(HERE))
    import colors

# Field order is shared by both profiles. The short view joins the last two groups.
SYSTEM = (("os", "OS", ""), ("kernel", "Kernel", ""),
          ("packages", "Packages", ""), ("shell", "Shell", ""),
          ("initsystem", "Init", ""), ("locale", "Locale", ""), ("editor", "Editor", ""))
DESKTOP = (("de", "DE", ""), ("wm", "WM", ""), ("display", "Display", ""),
           ("theme", "Theme", ""), ("icons", "Icons", ""), ("font", "Font", ""),
           ("cursor", "Cursor", ""), ("terminal", "Terminal", ""),
           ("terminalfont", "Term Font", ""))
HARDWARE = (("host", "Host", ""), ("board", "Board", ""), ("bios", "Firmware", ""),
            ("cpu", "CPU", ""), ("gpu", "GPU", "󰢮"), ("sound", "Audio", ""))
USAGE = (("memory", "Memory", ""), ("swap", "Swap", ""), ("disk", "Disk", ""),
         ("battery", "Battery", ""), ("poweradapter", "Power", ""),
         ("localip", "Local IP", ""), ("uptime", "Uptime", ""))
BRIEF = frozenset("os kernel packages shell wm theme terminal host cpu gpu memory disk localip uptime".split())
OS_ICONS = {"arch": "", "cachyos": "", "fedora": "", "nixos": "",
            "debian": "", "ubuntu": ""}
AWESOME = {"os": "", "kernel": "", "packages": "", "shell": "", "wm": "",
           "theme": "", "terminal": "", "host": "", "cpu": "", "gpu": "",
           "memory": "", "disk": "", "localip": "", "uptime": ""}


def kitty_icon_map():
    # Use a separate private-use range. The original code points are shared
    # with Starship. A stale Kitty window must never use a newer ordering.
    icons = set(OS_ICONS.values())
    icons.update(icon for _, _, icon in SYSTEM + DESKTOP + HARDWARE + USAGE)
    points = "".join(sorted(icons))
    token = hashlib.sha256(points.encode()).hexdigest()[:16]
    return {ord(icon): 0x10F600 + i for i, icon in enumerate(points)}, token


def apply_kitty_icons(cfg):
    if not os.getenv("KITTY_WINDOW_ID") or os.getenv("TERM") != "xterm-kitty":
        return
    mapping, token = kitty_icon_map()
    if os.getenv("NIRIFLOW_KITTY_FETCH") != token:
        return
    for item in cfg["modules"]:
        if isinstance(item, dict) and "key" in item:
            item["key"] = item["key"].translate(mapping)


def configuration(palette, width, height, icons, ip, layout="full", mode=None, distro=""):
    # The built-in CachyOS logo alone occupies 57 columns including padding.
    wide_logo = distro == "cachyos"
    wide, narrow = (57, 27) if wide_logo else (46, 25)
    detailed = layout == "full"
    compact = layout == "compact" or width < wide + 50 or (not detailed and height < 24)
    small = compact and width >= narrow + 49 and height >= 19
    logo = "small" if small else "none" if compact else "auto"
    a, b, c = palette["accent"], palette["branch"], palette["mint"]
    key_width = 14 if icons else 11
    room = max(9, width - key_width - (0 if logo == "none" else narrow if small else wide) - 2)

    def limited(name):
        return "{" + name + ":" + str(room) + "}"

    formats = {"cpu": limited("name"), "gpu": limited("name"), "host": limited("name"),
               "board": limited("name"), "bios": "{type} {version}", "sound": limited("name"),
               "disk": "{size-used} / {size-total} ({size-percentage})",
               "memory": "{used} / {total} ({percentage})", "localip": "{ipv4}"}
    if compact:
        formats.update(os=limited("pretty-name"), packages="{all}", kernel=limited("release"))
    else:
        formats["disk"] += " - {filesystem}"
        if room >= 48:
            formats["cpu"] = ("{name}{?cores-online} ({cores-online}){?}{?freq-max} @ {freq-max}{?}"
                              "{/freq-max}{?freq-base} @ {freq-base}{?}{/}")
            formats["gpu"] = "{name}{?type} [{type}]{?}"
    if width < 50:
        formats.update(memory="{used} / {total}", disk="{size-used} / {size-total}")
    modules = [{"type": "title", "format": "{#" + a + "}{user-name}{#}@{#" + a + "}{host-name}"}]
    groups = ((SYSTEM, a), (DESKTOP, b), (HARDWARE + USAGE, c))
    if detailed:
        groups = ((SYSTEM, a), (DESKTOP, b), (HARDWARE, c),
                  (USAGE, colors.mix(palette["failure"], "#ffd480", .55)))
    for group, shade in groups:
        if not compact or height >= 20:
            modules.append("break")
        for name, label, icon in group:
            if not detailed and name not in BRIEF:
                continue
            if name == "localip" and not ip:
                continue
            if not detailed and compact and name in ("theme", "host"):
                continue
            if not detailed and compact and height < 16 and name in ("packages", "disk", "kernel"):
                continue
            if icons == "awesome":
                icon = AWESOME.get(name, icon)
            elif name == "os":
                icon = OS_ICONS.get(distro, icon)
            item = dict(type=name, key=(icon + "  " if icons else "") + label, keyColor=shade)
            if name == "theme" and mode in ("light", "dark"):
                item.update(type="custom", format=f"DMS ({mode})")
            if name in formats:
                item["format"] = formats[name]
            if name == "disk":
                item["folders"] = "/"
            modules.append(item)
    if height >= 18 and width >= 24:
        dots = (palette["faint"], palette["paper"], palette["detail"], a, b,
                colors.mix(a, b, .5), c, palette["failure"])
        modules += ["break", {"type": "custom", "format": "  ".join("{#" + v + "}●" for v in dots)}]
    return {
        "logo": {"type": logo, "padding": {"right": 3, "top": 4 if detailed and logo == "auto" else 0},
                 "color": {"1": a, "2": c, "3": b, "4": palette["detail"]}},
        "display": {"separator": " ", "key": {"width": key_width}},
        "modules": modules,
    }


def claim_session():
    runtime = os.getenv("XDG_RUNTIME_DIR")
    if not runtime:
        return None
    root = Path(runtime)
    if not root.is_absolute() or not root.is_dir() or root.stat().st_uid != os.getuid():
        return None
    session = os.getenv("XDG_SESSION_ID") or os.getenv("NIRI_SOCKET") or os.getenv("WAYLAND_DISPLAY", "")
    key = hashlib.sha256(session.encode()).hexdigest()[:16]
    path = root / ("niriflow-fastfetch-" + key)
    try:
        path.touch(mode=0o600, exist_ok=False)
    except FileExistsError:
        return False
    return path


def main():
    parser = argparse.ArgumentParser(prog="niriflow fastfetch")
    parser.add_argument("--greeting", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--layout", choices=("full", "brief", "compact"), default="full")
    parser.add_argument("--show-ip", action="store_true", help=message("Show LAN IPv4 for this run", "本次显示局域网 IPv4"))
    parser.add_argument("--config", action="store_true", help=message("Print the generated JSON configuration", "输出本次生成的 JSON 配置"))
    args = parser.parse_args()
    prefs = json.loads((HERE / "settings.json").read_text())
    marker = None
    if args.greeting:
        if not sys.stdout.isatty() or prefs["mode"] == "manual" or os.getenv("TERM") == "dumb":
            return
        if prefs["mode"] == "once":
            marker = claim_session()
            if marker is False:
                return
    try:
        size = shutil.get_terminal_size()
        home = Path.home()
        current = colors.current_theme(home)
        try:
            distro = platform.freedesktop_os_release().get("ID", "")
        except OSError:
            distro = ""
        cfg = configuration(colors.prompt_colors(colors.palette(home, current)), *size,
                            prefs["icons"], prefs.get("ip") is True or args.show_ip, args.layout,
                            current.get("mode"), distro)
        if not sys.stdout.isatty() and not args.config:
            # Absolute cursor positioning is only meaningful in a real terminal.
            cfg["display"] = {"separator": "  "}
        if args.config:
            print(json.dumps(cfg, ensure_ascii=False, indent=2))
            return
        if sys.stdout.isatty() and prefs["icons"] == "nerd":
            apply_kitty_icons(cfg)
        # Passing JSON on stdin avoids a stale shared file and preserves the shell parent.
        with tempfile.TemporaryFile() as stream:
            stream.write(json.dumps(cfg).encode())
            stream.seek(0)
            os.dup2(stream.fileno(), 0, inheritable=True)
            # Fastfetch otherwise reads the passwd home for terminal settings.
            os.environ.setdefault("XDG_CONFIG_HOME", str(home / ".config"))
            os.execvp("fastfetch", ["fastfetch", "--config", "-"])
    except Exception:
        if marker:
            marker.unlink(missing_ok=True)
        raise


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError) as exc:
        sys.exit(message("Could not start Fastfetch: ", "Fastfetch 启动失败，") + str(exc))
