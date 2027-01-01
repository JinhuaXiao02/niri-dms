"""Render only validated DMS foreground colors, never shell code."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

DIR = Path(__file__).resolve().parent
DEFAULTS = {"primary": "#86cffa", "secondary": "#b7e3ff", "tertiary": "#c6b6ff", "error": "#ff8697"}
ROLES = {"accent": "primary", "detail": "secondary", "branch": "tertiary", "failure": "error"}


def current_theme(home):
    # The NiriFlow bridge reports the active DMS theme even for built-in or
    # custom themes, where the last Matugen file can belong to an old wallpaper.
    try:
        proc = subprocess.run(["dms", "ipc", "call", "flowSearch", "colors"], capture_output=True,
                              check=True, timeout=0.35, text=True)
        result = json.loads(proc.stdout)
        if isinstance(result, dict) and result.get("mode") in ("light", "dark"):
            return result
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    try:
        light = json.loads((home / ".local/state/dms/session.json").read_text())["isLightMode"]
        if isinstance(light, bool):
            return {"mode": "light" if light else "dark"}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return {}


def palette(home):
    current = current_theme(home)
    colors = {}
    sources = [home / p / "dms/dms-colors.json" for p in (".local/state", ".cache")]
    files = []
    for path in sources:
        try:
            files.append((path.stat().st_mtime_ns, path))
        except OSError:
            pass
    for _, path in sorted(files, reverse=True):
        try:
            data = json.loads(path.read_text())
            mode = current.get("mode") or data["mode"]
            if mode not in ("light", "dark"):
                continue
            values = data["colors"][mode]
            if isinstance(values, dict) and values:
                colors.update(values)
                break
        except (OSError, ValueError, KeyError, TypeError):
            continue
    colors.update(current)
    return {k: readable(colors.get(k), v) for k, v in DEFAULTS.items()}


def readable(value, fallback):
    if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        return fallback
    # Both NiriFlow terminal backgrounds stay dark even in DMS light mode.
    rgb = [int(value[i:i + 2], 16) for i in (1, 3, 5)]
    if sum(a * b for a, b in zip(rgb, (.2126, .7152, .0722))) < 150:
        return "#" + "".join(f"{round(145 + c * 110 / 255):02x}" for c in rgb)
    return value


def render(home):
    target = home / ".cache/niriflow/shell/starship.toml"
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    colors = palette(home)
    text = (DIR / "starship.toml").read_text() + "\n[palettes.dms]\n"
    text += "".join(f'{key} = "{colors[role]}"\n' for key, role in ROLES.items())
    with tempfile.NamedTemporaryFile("w", dir=target.parent, delete=False) as f:
        f.write(text)
    os.replace(f.name, target)


if __name__ == "__main__":
    render(Path.home())
