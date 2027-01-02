"""Generate the two terminal profiles from the same Starship glyph set."""
import os
import shutil
import subprocess
import tarfile

from core import resources
from modules.fonts import config as fonts
from core.i18n import tr

FONT_DIR = ".local/share/fonts/niriflow-meslo"
FONT = "MesloLGSNerdFont-Regular.ttf"
FAMILY = "MesloLGS Nerd Font"
# Both emulators resolve these relative to their primary config directory.
BASE = "../../.local/lib/niriflow/shell/effects"
HOOKS = {"kitty": f"include {BASE}/kitty.conf", "ghostty": f"config-file = {BASE}/ghostty.conf"}

# Retire only the exact references to the original per-device trial. Never
# delete those files or remove includes pointing at edited configurations.
TRIAL = {
    "kitty": {
        "include nf-motion.conf": "3ca30adfbd00ba9102b1c91438e5a025747c4b8d13772bc4299c1b7bea1a0afb",
        "geninclude nf-prompt.py": "f06bc2f230d3ea8d9def0a136a4cefc5721b7cbe25e46baba0b8bc360bad11c0",
    },
    "ghostty": {
        "config-file = nf-motion.conf": "0cc308b27a5b0b60d08f165e19ed15d149b51e500a7657cf9564a015d5dd6694",
    },
}


def without_trial(text, directory, app):
    lines = text.splitlines(keepends=True)
    for line, digest in TRIAL[app].items():
        if line in text.splitlines():
            path = directory / line.split()[-1]
            if not resources.valid(path, digest):
                raise ValueError(tr("Kept custom effects at {0}").format(path))
            lines = [s for s in lines if s.rstrip("\n") != line]
    return "".join(lines)


def has_family():
    if not shutil.which("fc-list"):
        return False
    result = subprocess.run(["fc-list", ":charset=f303", "-f", "%{family}\\n"],
                            text=True, capture_output=True, timeout=5)
    return any(FAMILY in row.split(",") for row in result.stdout.splitlines())


def stage_font(home, stage):
    old = home / FONT_DIR
    if old.is_symlink() or not old.parent.resolve().is_relative_to(home):
        raise ValueError(tr("Check font link {0}").format(old))
    if old.exists() and not (old / ".managed").is_file():
        if has_family():
            return ()
        raise ValueError(tr("Kept existing font directory {0}").format(old))
    asset = resources.catalog()["meslo"]
    if has_family():
        if not old.exists() or ((old / FONT).is_file() and
                                (old / ".managed").read_text().strip() == asset.sha256):
            return ()
    cached = resources.cache_root() / asset.sha256
    if not cached.exists() and os.getenv("NIRIFLOW_DOWNLOADS_OFFLINE") == "1":
        print(tr("Meslo missing from offline cache. Keeping current fonts."))
        return ()
    try:
        archive = resources.fetch("meslo")
    except (OSError, subprocess.CalledProcessError):
        print(tr("Could not download Meslo. Keeping current fonts. Retry with niriflow deps --fetch meslo."))
        return ()
    dest = stage / FONT_DIR
    dest.mkdir(parents=True)
    with tarfile.open(archive, "r:xz") as tar:
        for name in (FONT, "LICENSE.txt"):
            member = tar.getmember(name)
            if not member.isfile() or not 0 < member.size < 16 << 20:
                raise ValueError(tr("Invalid Meslo font archive"))
            with tar.extractfile(member) as src, (dest / name).open("xb") as out:
                shutil.copyfileobj(src, out)
    (dest / ".managed").write_text(asset.sha256 + "\n")
    return (FONT_DIR,)


def refresh_font(home):
    if shutil.which("fc-cache"):
        directory = home / FONT_DIR
        result = subprocess.run(["fc-cache", "-f", str(directory if directory.exists() else directory.parent)])
        if result.returncode:
            print(tr("Check the Meslo font cache after signing in again."))


def stage_profiles(source, target, meslo, mode):
    if mode not in ("off", "auto", "full"):
        raise ValueError(tr("Unknown terminal effects mode"))
    folder = target / "effects"
    shutil.copytree(source / "effects", folder, ignore=shutil.ignore_patterns("__pycache__"))
    (folder / "mode").write_text(mode + "\n")
    kitty, ghostty = [], ["adjust-icon-height = 18%"]
    if meslo:
        codes = fonts.icon_ranges()
        kitty.append(f"symbol_map {codes} {FAMILY}")
        ghostty.append(f"font-codepoint-map = {codes}={FAMILY}")
    if mode != "off":
        kitty += ["cursor_trail 25", "cursor_trail_start_threshold 2",
                  "cursor_trail_decay 0.055 0.16", "geninclude nf-prompt.py"]
    if mode == "full":
        ghostty.append("config-file = nf-effects.conf")
    (folder / "kitty.conf").write_text("\n".join(kitty) + "\n")
    (folder / "ghostty.conf").write_text("\n".join(ghostty) + "\n")
    label = {"auto": tr("Kitty only"), "full": tr("Both terminals"), "off": tr("Larger icons only")}[mode]
    print(tr("Starship effects"), label, "·", tr("Large Meslo icons") if meslo else tr("System fonts"))
