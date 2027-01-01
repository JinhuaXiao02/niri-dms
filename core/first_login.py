"""Prepare additive NiriFlow defaults without replacing existing user choices."""
from pathlib import Path
import re

COMMAND = ".local/bin/niriflow"
LOCALE = ".config/systemd/user/niri.service.d/90-niriflow-locale.conf"
PROFILE = ".config/fcitx5/profile"
HOTKEYS = ".config/fcitx5/config"
RIME_DIR = ".local/share/fcitx5/rime"
SCHEMA = f"{RIME_DIR}/default.custom.yaml"
KEYPAD_FILES = {name: f"{RIME_DIR}/{name}.custom.yaml"
                for name in ("luna_pinyin_simp", "luna_pinyin", "rime_ice")}
TARGETS = (COMMAND, LOCALE, PROFILE, HOTKEYS, SCHEMA, *KEYPAD_FILES.values())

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


def desktop_language(system, home):
    """Use only a literal locale, never source a user's shell configuration."""
    lang = ""
    for path in (system / "etc/locale.conf", home / ".i18n", home / ".config/locale.conf"):
        if path.is_file():
            for line in path.read_text().splitlines():
                value = re.fullmatch(r"""(?:export\s+)?LANG=["']?([a-zA-Z0-9_@.-]+)["']?""", line.strip())
                if value:
                    lang = value[1]
    return lang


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


def stage_defaults(root, home, stage, system=Path("/"), *, command_only=False):
    created = []

    def add(name, text=None):
        live = home / name
        if live.exists() or live.is_symlink():
            return
        if not live.parent.resolve().is_relative_to(home):
            print(f"保留外部配置目录，不写入 {name}")
            return
        dest = stage / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        if text is None:
            dest.symlink_to(root / "niriflow")
        else:
            dest.write_text(text, encoding="utf-8")
        created.append(name)

    add(COMMAND)
    if command_only:
        return tuple(created)

    # Fedora /etc/profile.d/lang.sh downgrades CJK languages on a Linux VT.
    # Apply the intended locale only to the graphical session, not to the TTY.
    lang = desktop_language(system, home)
    if (system / "etc/fedora-release").is_file() and lang.startswith(("zh_", "ko_", "ja_")):
        add(LOCALE, f"[Service]\nEnvironment=LANG={lang}\n")

    if (system / "usr/share/fcitx5/inputmethod/rime.conf").is_file():
        add(PROFILE, RIME)
        if PROFILE in created:
            add(HOTKEYS, TRIGGER)
            if (system / "usr/share/rime-data/luna_pinyin_simp.schema.yaml").is_file():
                add(SCHEMA, "patch:\n  schema_list:\n    - schema: luna_pinyin_simp\n    - schema: luna_pinyin\n")
            if HOTKEYS in created:
                print("已配置 Rime。Ctrl+Shift+空格切换中英文输入，Ctrl+空格打开独立搜索。")
        else:
            print("已保留现有 Fcitx5 输入法配置。")

        if PROFILE in created or uses_rime(home):
            # Rime reads editor bindings from each schema, not default.custom.yaml.
            # Only add missing files. Never replace user patches or symlinks.
            for schema, target in KEYPAD_FILES.items():
                source = schema + ".schema.yaml"
                if any((folder / source).is_file() for folder in
                       (system / "usr/share/rime-data", home / RIME_DIR)):
                    add(target, KEYPAD_PATCH)
    else:
        print("未检测到 fcitx5-rime，未写入输入法配置。")
    return tuple(created)
