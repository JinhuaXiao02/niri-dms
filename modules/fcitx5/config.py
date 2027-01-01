"""Add Fcitx5 defaults without rewriting personal profiles or generated themes."""
from pathlib import Path
import os
import re
import subprocess

PROFILE = ".config/fcitx5/profile"
HOTKEYS = ".config/fcitx5/config"
RIME_DIR = ".local/share/fcitx5/rime"
SCHEMA = f"{RIME_DIR}/default.custom.yaml"
KEYPAD_FILES = {name: f"{RIME_DIR}/{name}.custom.yaml"
                for name in ("luna_pinyin_simp", "luna_pinyin", "rime_ice")}
CLASSIC = ".config/fcitx5/conf/classicui.conf"
FALLBACK = ".local/share/niriflow/fcitx5-fallback/fcitx5/themes/dms"
TARGETS = (PROFILE, HOTKEYS, SCHEMA, *KEYPAD_FILES.values(), CLASSIC, FALLBACK)
NIRI = ".config/niri/config.kdl"
OLD_START = 'spawn-at-startup "fcitx5" "-d"'

# An editor binding only consumes KP_Enter during composition. A global Niri
# remap would also change how applications receive an ordinary keypad Enter.
KEYPAD_PATCH = """patch:
  "editor/bindings/KP_Enter": commit_raw_input
"""

RIME = """[Groups/0]
Name=Default
Default Layout=us
DefaultIM=rime

[Groups/0/Items/0]
Name=keyboard-us

[Groups/0/Items/1]
Name=rime

[GroupOrder]
0=Default
"""

# The compositor owns Ctrl+Space. Do not make the input method depend on it.
TRIGGER = """[Hotkey/TriggerKeys]
0=Control+Shift+space
"""


def uses_rime(home):
    profile = home / PROFILE
    if profile.is_symlink() or not profile.is_file() or not profile.resolve().is_relative_to(home):
        return False
    # A group can itself be named "rime" without containing the Rime engine.
    in_item = False
    for line in profile.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if line.startswith("["):
            in_item = bool(re.fullmatch(r"\[Groups/\d+/Items/\d+\]", line))
        elif in_item and re.fullmatch(r"Name\s*=\s*rime", line):
            return True
    return False


def message(zh, en):
    print(en if os.getenv("NIRIFLOW_INSTALL_LANG") == "en" else zh)


def stage_defaults(home, stage, system=Path("/")):
    created = []

    def add(name, text):
        live = home / name
        if live.is_symlink() or live.exists() or not live.parent.resolve().is_relative_to(home):
            return
        dest = stage / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(text, Path):
            dest.symlink_to(text)
        else:
            dest.write_text(text, encoding="utf-8")
        created.append(name)

    if (system / "usr/share/fcitx5/inputmethod/rime.conf").is_file():
        add(PROFILE, RIME)
        if PROFILE in created:
            add(HOTKEYS, TRIGGER)
            if HOTKEYS in created:
                message("已配置 Rime，Ctrl+Shift+空格切换输入法，Ctrl+空格打开搜索。",
                        "Rime enabled. Ctrl+Shift+Space switches input methods. Ctrl+Space opens search.")
        if PROFILE in created or uses_rime(home):
            patch = "patch:\n  menu/page_size: 7\n"
            if PROFILE in created and (system / "usr/share/rime-data/luna_pinyin_simp.schema.yaml").is_file():
                patch += "  schema_list:\n    - schema: luna_pinyin_simp\n    - schema: luna_pinyin\n"
            add(SCHEMA, patch)
            for schema, target in KEYPAD_FILES.items():
                source = schema + ".schema.yaml"
                if any((folder / source).is_file() for folder in
                       (system / "usr/share/rime-data", home / RIME_DIR)):
                    add(target, KEYPAD_PATCH)
    else:
        message("未检测到 fcitx5-rime，跳过 Rime 配置。", "fcitx5-rime missing. Skipping Rime defaults.")

    if (system / "usr/share/fcitx5/addon/classicui.conf").is_file():
        add(CLASSIC, Path(__file__).with_name("classicui.conf").read_text(encoding="utf-8"))
        if CLASSIC in created:
            # A lower-priority data path gives the first candidate a readable
            # highlight before DMS creates its files. Never link the output of
            # Matugen to a system file or ship a copy of the generated assets.
            native = system / "usr/share/fcitx5/themes/default"
            if (native / "theme.conf").is_file():
                add(FALLBACK, native)
            message("Fcitx5 候选框使用 DMS 配色，横排 11 号字。",
                    "Fcitx5: horizontal candidate panel, 11 pt, DMS colors.")
        else:
            message("保留已有 Fcitx5 候选框设置。", "Keeping existing Fcitx5 appearance.")
    return tuple(created)


def upgrade_startup(root, home, stage):
    """Only migrate the exact previous NiriFlow startup entry."""
    live = home / NIRI
    if live.is_symlink() or not live.is_file() or not live.resolve().is_relative_to(home):
        return ()
    text = live.read_text(encoding="utf-8")
    if 'spawn-sh-at-startup "exec ~/.local/bin/niriflow-session"' not in text.splitlines():
        return ()
    if text.splitlines().count(OLD_START) != 1:
        return ()
    line, = [line for line in (root / NIRI).read_text(encoding="utf-8").splitlines()
             if line.startswith("spawn-sh-at-startup ") and "fcitx5-fallback" in line]
    target = stage / NIRI
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("".join(line + "\n" if s.rstrip("\n") == OLD_START else s
                               for s in text.splitlines(keepends=True)), encoding="utf-8")
    for item in live.parent.iterdir():
        if item.name != target.name:
            (target.parent / item.name).symlink_to(item)
    subprocess.run(["niri", "validate", "-c", str(target)], check=True)
    return (NIRI,)
