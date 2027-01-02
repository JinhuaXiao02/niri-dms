"""Stage a standalone Fastfetch runtime. Never edit distribution or user rc files."""
import json
import os
import shutil
import subprocess
from modules.fonts import config as fonts
from core.i18n import tr

LIB = ".local/lib/niriflow/fastfetch"
MODES = ("always", "once", "manual")


def prepare(root, home, stage, mode, ip):
    if mode not in MODES or ip not in ("keep", "show", "hide"):
        raise ValueError(tr("Invalid Fastfetch option"))
    old = home / LIB
    if (old.is_symlink() or not old.parent.resolve().is_relative_to(home)
            or (old.exists() and not (old / ".managed").is_file())):
        raise ValueError(tr("Kept unmanaged directory {0}").format(old))
    if not shutil.which("fastfetch"):
        raise ValueError(tr("Install fastfetch first"))
    prefs = old / "settings.json"
    previous = json.loads(prefs.read_text()) if prefs.is_file() else {}
    reveal = (previous.get("ip") is True) if ip == "keep" else ip == "show"
    icons = False
    if fonts.icon_family(home, stage) or (stage / ".local/share/fonts/niriflow-meslo/.managed").is_file():
        icons = "nerd"
    elif shutil.which("fc-list"):
        result = subprocess.run(["fc-list", ":", "-f", "%{family}\\n"],
                                text=True, capture_output=True, timeout=5)
        if "Nerd Font" in result.stdout:
            icons = "nerd"
        elif "Font Awesome" in result.stdout and "Free" in result.stdout and "Brands" in result.stdout:
            icons = "awesome"
    dest = stage / LIB
    dest.mkdir(parents=True)
    for file in ("show.py", "init.fish", "init.sh"):
        shutil.copyfile(root / "modules/fastfetch" / file, dest / file)
    shell = root / "modules/shell"
    shutil.copyfile(shell / "colors.py", dest / "colors.py")
    # Bash and Zsh take a single startup path. Chain the existing entry point
    # only for terminals which already opted into Starship.
    for starship in (False, True):
        folder = dest / "starship" if starship else dest
        folder.mkdir(exist_ok=True)
        for src, dst in (("bashrc", "bashrc"), ("zshenv", ".zshenv"), ("zshrc", ".zshrc")):
            text = (shell / src).read_text()
            if src == "zshenv":
                text = text.replace(".local/lib/niriflow/shell", str(folder.relative_to(stage)))
            else:
                prompt = 'source "$HOME/.local/lib/niriflow/shell/init.sh"'
                text = text.replace(prompt, (prompt + "\n" if starship else "") +
                                    'source "$HOME/.local/lib/niriflow/fastfetch/init.sh"')
            (folder / dst).write_text(text)
    (dest / ".managed").touch()
    (dest / "settings.json").write_text(json.dumps(
        {"mode": mode, "ip": reveal, "icons": icons}, indent=2) + "\n")
    label = {"always": tr("Every terminal"), "once": tr("Once per login"), "manual": tr("Manual")}[mode]
    print("Fastfetch", label, "·", tr("Show LAN IP") if reveal else tr("Hide IP"),
          "·", {"nerd": "Nerd Font", "awesome": "Font Awesome"}.get(icons, tr("Text labels")))
