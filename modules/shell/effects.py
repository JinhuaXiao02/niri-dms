"""Generate the two terminal profiles from the same Starship glyph set."""
import os
import shutil
import subprocess
import tarfile

from core import resources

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
                raise ValueError(f"已有自定义动效，未覆盖 {path}")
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
        raise ValueError(f"请检查字体目录链接 {old}")
    if old.exists() and not (old / ".managed").is_file():
        if has_family():
            return ()
        raise ValueError(f"保留已有字体目录 {old}")
    asset = resources.catalog()["meslo"]
    if has_family():
        if not old.exists() or ((old / FONT).is_file() and
                                (old / ".managed").read_text().strip() == asset.sha256):
            return ()
    cached = resources.cache_root() / asset.sha256
    if not cached.exists() and os.getenv("NIRIFLOW_DOWNLOADS_OFFLINE") == "1":
        print("离线缓存中没有 Meslo，沿用现有字体。")
        return ()
    try:
        archive = resources.fetch("meslo")
    except (OSError, subprocess.CalledProcessError):
        print("无法下载 Meslo，沿用现有字体。可稍后用 niriflow deps --fetch meslo 重试。")
        return ()
    dest = stage / FONT_DIR
    dest.mkdir(parents=True)
    with tarfile.open(archive, "r:xz") as tar:
        for name in (FONT, "LICENSE.txt"):
            member = tar.getmember(name)
            if not member.isfile() or not 0 < member.size < 16 << 20:
                raise ValueError("Meslo 字体归档无效")
            with tar.extractfile(member) as src, (dest / name).open("xb") as out:
                shutil.copyfileobj(src, out)
    (dest / ".managed").write_text(asset.sha256 + "\n")
    return (FONT_DIR,)


def refresh_font(home):
    if shutil.which("fc-cache"):
        directory = home / FONT_DIR
        result = subprocess.run(["fc-cache", "-f", str(directory if directory.exists() else directory.parent)])
        if result.returncode:
            print("请在重新登录后检查 Meslo 字体缓存。")


def stage_profiles(source, target, meslo, mode):
    if mode not in ("off", "auto", "full"):
        raise ValueError("未知的终端动效模式")
    folder = target / "effects"
    shutil.copytree(source / "effects", folder, ignore=shutil.ignore_patterns("__pycache__"))
    (folder / "mode").write_text(mode + "\n")
    kitty, ghostty = [], ["adjust-icon-height = 18%"]
    if meslo:
        # Only map prompt icons. Terminals draw Powerline joins themselves.
        icons = {ord(c) for c in (target / "starship.toml").read_text()
                 if 0xE000 <= ord(c) <= 0xF8FF or 0xF0000 <= ord(c) <= 0xFFFFD}
        points = sorted(icons - {0xE0B0, 0xE0B2, 0xE0B4, 0xE0B6})
        if points:
            codes = ",".join(f"U+{point:04X}" for point in points)
            kitty.append(f"symbol_map {codes} {FAMILY}")
            ghostty.append(f"font-codepoint-map = {codes}={FAMILY}")
    if mode != "off":
        kitty += ["cursor_trail 25", "cursor_trail_start_threshold 2",
                  "cursor_trail_decay 0.055 0.16", "geninclude nf-prompt.py"]
    if mode == "full":
        ghostty.append("config-file = nf-effects.conf")
    (folder / "kitty.conf").write_text("\n".join(kitty) + "\n")
    (folder / "ghostty.conf").write_text("\n".join(ghostty) + "\n")
    print("Starship 动效", mode, "·", "Meslo 大图标" if meslo else "系统字体")
