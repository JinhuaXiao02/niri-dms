"""Prepare terminal preferences for the same backup transaction as the desktop."""
import os
from pathlib import Path
import re
import shutil
import subprocess
from core.i18n import tr

NIRI = ".config/niri/config.kdl"
SESSION = ".local/state/dms/session.json"
LIST = ".config/xdg-terminals.list"
SELECTION = ".local/state/niri-dms/terminal-selection"
KITTY = (".config/kitty/niri-dms.conf", ".config/kitty/kitty.conf")
BAR = ".config/kitty/titlebar-local"
GHOSTTY = (".config/ghostty/niri-dms.conf", ".config/ghostty/niri-dms.css")
MAINS = (".config/ghostty/config.ghostty", ".config/ghostty/config")
ONLY = (NIRI, SESSION, LIST)
DESKTOP = {"kitty": "kitty.desktop", "ghostty": "com.mitchellh.ghostty.desktop"}


def selection():
    choice = os.getenv("NIRI_DMS_TERMINALS", "kitty")
    apps = tuple(DESKTOP) if choice == "both" else (choice,)
    default = os.getenv("NIRI_DMS_DEFAULT", apps[0])
    if default not in apps or any(app not in DESKTOP for app in apps):
        raise ValueError(tr("Invalid terminal selection"))
    return apps, default


def variants():
    # Exact allowlist for both old and new snapshots, independent of current choices.
    for kitty in ((), KITTY, KITTY + (BAR,)):
        for ghostty in ((), *(GHOSTTY + (name,) for name in MAINS)):
            if kitty or ghostty:
                yield (SELECTION,) + kitty + ghostty


def configure_niri(text, default):
    text, env = re.subn(r'(?m)^([ \t]*TERMINAL )"(?:kitty|ghostty)"[ \t]*$',
                        rf'\1"{default}"', text)
    text, bind = re.subn(
        r'(?m)^([ \t]*Ctrl\+Alt\+T hotkey-overlay-title="(?:Open a Terminal: |打开终端：))(?:Kitty|Ghostty)" \{ spawn "(?:kitty|ghostty)"; \}$',
        rf'\1{default.title()}" {{ spawn "{default}"; }}', text)
    if env != 1 or bind != 1:
        raise ValueError(tr("Expected one managed TERMINAL and Ctrl+Alt+T binding. Check custom shortcuts."))
    return text


def prepare(root, home, stage, apps, default):
    bar = os.getenv("NIRI_DMS_TITLEBAR")
    main = next((name for name in MAINS if (home / name).exists()), MAINS[0])
    files = (SELECTION,)
    if "kitty" in apps:
        files += KITTY + ((BAR,) if bar else ())
    if "ghostty" in apps:
        files += GHOSTTY + (main,)
    for name in files + (LIST,):
        path = home / name
        if path.is_symlink() or path.parent.is_symlink() or not path.parent.resolve().is_relative_to(home):
            raise ValueError(tr("Check the terminal configuration link. Kept {0}").format(path))
        (stage / name).parent.mkdir(parents=True, exist_ok=True)

    def previous(name):
        path = home / name
        return path.read_text(encoding="utf-8") if path.exists() else ""

    def theme(name, pattern):
        content = (root / name).read_text(encoding="utf-8")
        if os.getenv("NIRIFLOW_FONTS") == "keep":
            # Preserve font choices even when updating the rest of the theme.
            content = re.sub(pattern, "", content, flags=re.M)
            saved = re.findall(pattern, previous(name), flags=re.M)
            if saved:
                content += "\n" + "\n".join(saved) + "\n"
        (stage / name).write_text(content, encoding="utf-8")

    if "kitty" in apps:
        text = previous(KITTY[1])
        if not re.search(r"(?m)^[ \t]*include[ \t]+(?:\./)?niri-dms\.conf[ \t]*$", text):
            text = "include niri-dms.conf\n" + text
        if bar:
            shutil.copytree(Path(bar), stage / BAR)
        hook = "geninclude titlebar-local/titlebar.py"
        if (bar or os.getenv("NIRI_DMS_REUSE_BAR")) and hook not in text.splitlines():
            text = hook + "\n" + text
        theme(KITTY[0], r"^[ \t]*(?:font_family|font_size|font_features|symbol_map|disable_ligatures)[ \t]+.*$")
        (stage / KITTY[1]).write_text(text, encoding="utf-8")
    if "ghostty" in apps:
        theme(GHOSTTY[0], r"^[ \t]*font-(?:family|size|feature|codepoint-map)[ \t]*=.*$")
        shutil.copyfile(root / GHOSTTY[1], stage / GHOSTTY[1])
        text = previous(main)
        if not re.search(r'(?m)^[ \t]*config-file[ \t]*=[ \t]*"?(\./)?niri-dms\.conf"?[ \t]*$', text):
            text = "config-file = niri-dms.conf\n" + text
        (stage / main).write_text(text, encoding="utf-8")
        # Resolve CSS relative to the included config. Avoid a machine-specific path.
        subprocess.run(["ghostty", "+validate-config", "--config-file=" + str(stage / GHOSTTY[0])],
                       check=True)

    preferred = [DESKTOP[default]] + [DESKTOP[x] for x in apps if x != default]
    choices = preferred + [line for line in previous(LIST).splitlines() if line.strip() not in preferred]
    (stage / LIST).write_text("\n".join(choices) + "\n", encoding="utf-8")
    (stage / SELECTION).write_text(("both:" if len(apps) == 2 else "") + default + "\n")
    return files
