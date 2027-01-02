"""Prepare additive NiriFlow defaults without replacing existing user choices."""
from pathlib import Path
import re

from modules.fcitx5 import config as fcitx
from core.i18n import tr

COMMAND = ".local/bin/niriflow"
LOCALE = ".config/systemd/user/niri.service.d/90-niriflow-locale.conf"
TARGETS = (COMMAND, LOCALE, *fcitx.TARGETS)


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


def stage_defaults(root, home, stage, system=Path("/"), *, command_only=False):
    created = []

    def add(name, text=None):
        live = home / name
        if live.exists() or live.is_symlink():
            return
        if not live.parent.resolve().is_relative_to(home):
            print(tr("Preserving an external configuration directory. Skipping {0}").format(name))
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

    return tuple(created) + fcitx.stage_defaults(home, stage, system)
