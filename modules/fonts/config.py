"""Shared font policy for the desktop, terminals, Fastfetch and Starship."""
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import subprocess

from core import resources
from modules.terminals import config as terminals
from core.i18n import tr

PROFILES = {
    "modern": ("Inter", "JetBrains Mono"),
    "gnome": ("Adwaita Sans", "Adwaita Mono"),
    "noto": ("Noto Sans", "Noto Sans Mono"),
    "cjk": ("Noto Sans CJK SC", "Sarasa Mono SC"),
}
CJK = "Noto Sans CJK SC"
MONO_CJK = "Noto Sans Mono CJK SC"
SYMBOLS = "Symbols Nerd Font"
EMOJI = "Noto Color Emoji"
STATE = ".config/niriflow/fonts"
FILES = ".local/share/fonts/niriflow"
FC = ".config/fontconfig/conf.d/50-niriflow.conf"
DMS = ".config/dms/settings.json"
GTK = (".config/gtk-3.0/settings.ini", ".config/gtk-4.0/settings.ini")
KDE = ".config/kdeglobals"
COMMON = (STATE, FC, *GTK, KDE)
HAN = ("U+3000-U+303F,U+3100-U+312F,U+31A0-U+31BF,U+3400-U+4DBF,"
       "U+4E00-U+9FFF,U+F900-U+FAFF,U+FF01-U+FF60,U+20000-U+2FA1F,U+30000-U+323AF")
HOOKS = {"kitty": "include ../niriflow/fonts/kitty.conf",
         "ghostty": "config-file = ../niriflow/fonts/ghostty.conf"}


def icon_ranges():
    # Include every distribution and all detail rows, even on single-GPU hosts.
    from modules.fastfetch import show
    from modules.shell import styles
    glyphs = list(styles.PLAIN) + list(show.OS_ICONS.values())
    for group in (show.SYSTEM, show.DESKTOP, show.HARDWARE, show.USAGE):
        glyphs.extend(icon for _, _, icon in group)
    points = {ord(c) for text in glyphs for c in text
              if 0xE000 <= ord(c) <= 0xF8FF or 0xF0000 <= ord(c) <= 0xFFFFD}
    return ",".join(f"U+{n:04X}" for n in sorted(points - {0xE0B0, 0xE0B2, 0xE0B4, 0xE0B6}))


def installed():
    if not shutil.which("fc-list"):
        return set()
    output = subprocess.check_output(["fc-list", ":", "-f", "%{family}\\n"], text=True, timeout=10)
    return {family for line in output.splitlines() for family in line.split(",")}


def ready():
    required = set(PROFILES[os.environ["NIRIFLOW_FONTS"]]) | {CJK, MONO_CJK, EMOJI}
    if shutil.which("7z"):
        required.discard("Sarasa Mono SC")
    return required <= installed()


def safe(home, name):
    path = home / name
    if path.is_symlink() or not path.parent.resolve().is_relative_to(home):
        raise ValueError(tr("Check font configuration path {0}").format(path))
    return path


def store(stage, name, text):
    path = stage / name
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def provision(root, home, stage, profile, *, only=None):
    available = installed()
    source = root / "modules/fonts"
    extra = ()
    for key, family, file in (("symbols", SYMBOLS, "SymbolsNerdFont-Regular.ttf"),
                              ("sarasa", "Sarasa Mono SC", "SarasaMonoSC-Regular.ttf")):
        if (only and key != only) or family in available or (key == "sarasa" and profile != "cjk"):
            continue
        dest = FILES + "/" + key
        old = safe(home, dest)
        if old.exists() and not (old / ".managed").is_file():
            raise ValueError(tr("Kept unmanaged font directory {0}").format(old))
        asset = resources.catalog()[key]
        if (os.getenv("NIRIFLOW_DOWNLOADS_OFFLINE") == "1"
                and not (resources.cache_root() / asset.sha256).exists()):
            print(tr("{0} missing from offline cache. Using available fonts.").format(family))
            continue
        archive = resources.fetch(key)
        target = stage / dest
        target.mkdir(parents=True)
        if key == "symbols":
            shutil.copyfile(archive, target / file)
        else:
            with (target / file).open("xb") as stream:
                subprocess.run(["7z", "x", "-so", str(archive), file], stdout=stream, check=True)
        check = subprocess.check_output(["fc-query", "-f", "%{family}\\n", str(target / file)], text=True)
        if family not in check:
            raise ValueError(tr("Font verification failed for {0}").format(family))
        shutil.copyfile(source / (key.title() + "-LICENSE.txt"), target / "LICENSE.txt")
        (target / ".managed").touch()
        available.add(family)
        extra += (dest,)
    return available, extra


def ini(text, group, updates):
    # Replace only our keys. Preserve comments, case and other toolkit settings.
    lines = text.splitlines(keepends=True)
    start = next((i for i, line in enumerate(lines) if line.strip() == f"[{group}]"), None)
    if start is None:
        lines.append(("\n" if text and not text.endswith("\n") else "") + f"[{group}]\n")
        start = len(lines) - 1
    end = next((i for i in range(start + 1, len(lines)) if lines[i].lstrip().startswith("[")), len(lines))
    keep = [line for line in lines[start + 1:end] if line.partition("=")[0].strip() not in updates]
    lines[start + 1:end] = [f"{key}={value}\n" for key, value in updates.items()] + keep
    return "".join(lines)


def fontconfig(ui, mono, zh, icon):
    # Use explicit locale-specific faces before the generic system fallbacks.
    rules = []
    for generic, latin, chinese in (("sans-serif", ui, CJK), ("monospace", mono, zh)):
        families = list(dict.fromkeys([latin, chinese, EMOJI] + ([icon] if icon else [])))
        prefer = "".join(f"<family>{name}</family>" for name in families)
        rules.append(f'<alias binding="strong"><family>{generic}</family><prefer>{prefer}</prefer></alias>')
        rest = "".join(f"<string>{name}</string>" for name in families[1:])
        rules.append(f'<match target="pattern"><test name="family" qual="first" compare="eq">'
                     f'<string>{latin}</string></test><edit name="family" mode="append" '
                     f'binding="strong">{rest}</edit></match>')
    rules.append(f'<alias binding="strong"><family>emoji</family><prefer><family>{EMOJI}</family></prefer></alias>')
    return '<?xml version="1.0"?>\n<!DOCTYPE fontconfig SYSTEM "urn:fontconfig:fonts.dtd">\n<fontconfig>\n' + "\n".join(rules) + "\n</fontconfig>\n"


def terminal_configs(mono, zh, icon, ligatures):
    kitty = [f"font_family {mono}",
             "disable_ligatures " + ("never" if ligatures else "always")]
    # Ghostty appends repeated families unless explicitly reset.
    ghost = ["font-family =", f"font-family = {mono}"]
    if not ligatures:
        ghost.append("font-feature = -calt, -liga, -dlig")
    for points, family in ((HAN, zh), (icon_ranges(), icon)):
        if family:
            kitty.append(f"symbol_map {points} {family}")
            ghost.append(f"font-codepoint-map = {points}={family}")
    return "\n".join(kitty) + "\n", "\n".join(ghost) + "\n"


def stage_profile(root, home, stage):
    profile = os.getenv("NIRIFLOW_FONTS", "keep")
    if profile == "keep":
        return ()
    ui, mono = PROFILES[profile]
    old = safe(home, STATE)
    if old.exists() and not (old / ".managed").is_file():
        raise ValueError(tr("Kept unmanaged directory {0}").format(old))
    available, extra = provision(root, home, stage, profile)
    for name in (ui, mono, CJK, MONO_CJK, EMOJI):
        if name not in available:
            print(tr("{0} not installed. Using font fallback.").format(name))
    icon = next((f for f in (SYMBOLS, "MesloLGS Nerd Font", "JetBrainsMono Nerd Font")
                 if f in available), "")
    if not icon:
        print(tr("No dedicated icon font found. Using system fallback."))
    zh = mono if profile == "cjk" and mono in available else MONO_CJK
    ligatures = os.getenv("NIRIFLOW_LIGATURES", "off")
    kc, gc = terminal_configs(mono, zh, icon, ligatures == "on")
    for name in COMMON:
        safe(home, name)
    if icon == SYMBOLS and os.getenv("NIRI_DMS_TERMINALS") != "ghostty":
        from modules.fonts import fetch_icons
        dest = FILES + "/kitty-fetch"
        previous = safe(home, dest)
        if previous.exists() and not (previous / ".managed").is_file():
            raise ValueError(tr("Kept unmanaged font directory {0}").format(previous))
        source = stage / FILES / "symbols/SymbolsNerdFont-Regular.ttf"
        mapping = fetch_icons.prepare(root, stage, source, dest)
        if mapping:
            kc += mapping
            extra += (dest,)
    store(stage, STATE + "/.managed", "")
    store(stage, STATE + "/selection", f"{profile} {ligatures}\n")
    store(stage, STATE + "/kitty.conf", kc)
    store(stage, STATE + "/ghostty.conf", gc)
    store(stage, STATE + "/icon", icon)
    store(stage, FC, fontconfig(ui, mono, zh, icon))
    for name in (*GTK, KDE):
        path = home / name
        text = path.read_text() if path.exists() else ""
        if name == KDE:
            text = ini(text, "General", {"font": ui + ",10,-1,5,50,0,0,0,0,0",
                                        "fixed": mono + ",10,-1,5,50,0,0,0,0,0"})
        else:
            text = ini(text, "Settings", {"gtk-font-name": ui + " 10"})
        store(stage, name, text)
    label = {"modern": tr("Modern"), "gnome": "GNOME", "noto": tr("General"), "cjk": tr("Chinese")}[profile]
    print(tr("Font profile {0} · {1} / {2} / {3} / {4}").format(label, ui, mono, zh, icon or tr('System icons')))
    return COMMON + extra


def apply_desktop(home, stage, apps, *, standalone=False):
    profile = os.getenv("NIRIFLOW_FONTS", "keep")
    if profile == "keep":
        if not standalone and (home / DMS).is_file():
            old = json.loads((home / DMS).read_text())
            settings = json.loads((stage / DMS).read_text())
            for key in ("fontFamily", "monoFontFamily", "displayFontFamily"):
                if key in old:
                    settings[key] = old[key]
                else:
                    settings.pop(key, None)
            store(stage, DMS, json.dumps(settings, ensure_ascii=False, indent=2) + "\n")
        return ()
    source = safe(home, DMS) if standalone else stage / DMS
    settings = json.loads(source.read_text()) if source.is_file() else {}
    ui, mono = PROFILES[profile]
    settings.update(fontFamily=ui, monoFontFamily=mono, displayFontFamily=ui)
    store(stage, DMS, json.dumps(settings, ensure_ascii=False, indent=2) + "\n")
    extra = (DMS,) if standalone else ()
    for app in apps:
        main = terminals.KITTY[1] if app == "kitty" else next(
            (name for name in terminals.MAINS if (home / name).exists()), terminals.MAINS[0])
        path = safe(home, main) if standalone else stage / main
        text = path.read_text() if path.is_file() else ""
        hook = HOOKS[app]
        text = "".join(line for line in text.splitlines(keepends=True) if line.strip() != hook)
        store(stage, main, text + ("\n" if text and not text.endswith("\n") else "") + hook + "\n")
        if standalone:
            extra += (main,)
    return extra


def reuse_terminal(home, stage, apps):
    """When adding a terminal later, reuse the active profile without touching the desktop."""
    if not (home / STATE / ".managed").is_file():
        return
    for app in apps:
        if not (home / STATE / (app + ".conf")).is_file():
            continue
        path = stage / (terminals.KITTY[1] if app == "kitty" else
                        next(name for name in terminals.MAINS if (stage / name).is_file()))
        text = path.read_text()
        if HOOKS[app] not in text.splitlines():
            path.write_text(text.rstrip("\n") + "\n" + HOOKS[app] + "\n")


def icon_family(home, stage):
    for root in (stage, home):
        path = root / STATE / "icon"
        if path.is_file():
            return path.read_text().strip()
    return ""


# GTK under Wayland can prefer the desktop settings over settings.ini.
# Never send a staged/foreign HOME's settings to a live desktop bus.
KEYS = ("font-name", "monospace-font-name")
PREFIX = "/org/gnome/desktop/interface/"


def desktop_values(home):
    if home != Path(pwd.getpwuid(os.getuid()).pw_dir) or not shutil.which("dconf"):
        return None
    if not os.getenv("DBUS_SESSION_BUS_ADDRESS") and not (
            os.getenv("XDG_RUNTIME_DIR") and (Path(os.environ["XDG_RUNTIME_DIR"]) / "bus").is_socket()):
        return None
    return {key: subprocess.check_output(["dconf", "read", PREFIX + key], text=True, timeout=6).strip()
            for key in KEYS}


def write_desktop(values):
    for key in KEYS:
        value = values[key]
        args = ["write", PREFIX + key, value] if value else ["reset", PREFIX + key]
        subprocess.run(["dconf", *args], timeout=8, check=True)


def activate(stage, backup):
    previous = backup / "desktop-fonts.json"
    if not previous.exists():
        if (stage / "desktop-fonts.json").exists():
            raise ValueError(tr("Restore desktop fonts in the original user’s D-Bus session"))
        return
    restore = stage / "desktop-fonts.json"
    if restore.is_file():
        desired = json.loads(restore.read_text())
    elif (stage / STATE / "selection").is_file():
        profile = (stage / STATE / "selection").read_text().split()[0]
        desired = {key: f"'{font} 10'" for key, font in zip(KEYS, PROFILES[profile])}
    else:
        return
    try:
        write_desktop(desired)
    except BaseException:
        write_desktop(json.loads(previous.read_text()))
        raise
