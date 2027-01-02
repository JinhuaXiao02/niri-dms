"""Private checkpoint for the full installer. Never load shell code from disk."""
from pathlib import Path
import os
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import backup as b
from core.i18n import tr
from core.update_health import store

STEPS = (tr("System dependencies"), tr("Fonts and shell"), tr("Lamco server"),
         tr("Firewall preferences"), tr("VMware guest integration"), tr("Desktop configuration"),
         tr("Graphical login"), tr("Remote desktop integration"), tr("Complete"))
# Only replay enumerated choices. No addresses, authentication data or shell arguments.
OPTIONS = {
    "terminal": ("NIRI_DMS_TERMINALS", "both kitty ghostty"),
    "default-terminal": ("NIRI_DMS_DEFAULT", "kitty ghostty"),
    "font-profile": ("NIRIFLOW_FONTS", "modern gnome noto cjk keep"),
    "ligatures": ("NIRIFLOW_LIGATURES", "on off"),
    "shell": ("NIRIFLOW_SHELL", "fish bash zsh keep"),
    "prompt": ("NIRIFLOW_PROMPT", "starship keep"),
    "prompt-style": ("NIRIFLOW_PROMPT_STYLE", "capsule powerline line"),
    "prompt-effects": ("NIRIFLOW_PROMPT_EFFECTS", "auto full off"),
    "fastfetch": ("NIRIFLOW_FASTFETCH", "always once manual keep"),
    "fastfetch-ip": ("NIRIFLOW_FASTFETCH_IP", "show hide keep"),
    "rdp-backend": ("NF_BACKEND", "keep dpms niri biri"),
    "playerctl": ("NF_MEDIA", "install skip"),
}


def state(name):
    path = b.HOME / ".local/state/niriflow" / name
    if path.parent.resolve() != path.parent or path.is_symlink():
        raise ValueError(tr("Unsafe target: {0}").format(path))
    return path


def args(values):
    if set(values) != set(OPTIONS) or any(values[k] not in allowed.split() for k, (_, allowed) in OPTIONS.items()):
        raise ValueError(tr("Invalid install record"))
    omit = set()
    if values["font-profile"] == "keep":
        omit.add("ligatures")
    if values["prompt"] == "keep":
        omit.update(("prompt-style", "prompt-effects"))
    if values["fastfetch-ip"] == "keep":
        omit.add("fastfetch-ip")
    return [s for k in OPTIONS if k not in omit for s in ("--" + k, values[k])]


def load():
    path = state("install.json")
    if not path.exists():
        return {}
    data = b.read(path)
    if not isinstance(data, dict) or data.get("step") not in range(len(STEPS)):
        raise ValueError(tr("Invalid install record"))
    if (not isinstance(data.get("options"), dict) or not isinstance(data.get("packages"), list)
            or type(data["step"]) is not int):
        raise ValueError(tr("Invalid install record"))
    args(data["options"])
    return data


def pending():
    data = load()
    return data if data and data["step"] < len(STEPS) - 1 else {}


def checkpoint(action, parts):
    path = state("install.json")
    if action == "begin":
        values = {k: os.environ[v] for k, (v, _) in OPTIONS.items()}
        args(values)
        data = dict(step=0, options=values, packages=[], keep_firewall=os.getenv("NIRIFLOW_KEEP_FIREWALL") == "1")
    else:
        data = load()
        if action == "packages":
            data["packages"] = sorted(set(data["packages"]) | {
                p for p in parts if re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.+_-]*", p)})
        elif action == "step":
            step = int(parts[0])
            if step != data["step"] + 1 or step >= len(STEPS):
                raise ValueError(tr("Installation changed. Review the current state again."))
            data["step"] = step
        else:
            raise ValueError(tr("Invalid maintenance options. See ./install.sh --help"))
    store(path, data)


if __name__ == "__main__":
    from core.installer import check_home
    check_home()
    checkpoint(sys.argv[1], sys.argv[2:])
