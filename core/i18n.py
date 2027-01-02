"""NiriFlow message catalog. Desktop locale is independent of TTY rendering."""
import json
import os
from pathlib import Path
import re


def language(code):
    return "zh" if re.match(r"^zh(?:$|[_.-])", code or "", re.I) else "en"


def system_language():
    return language(os.getenv("LC_ALL") or os.getenv("LC_MESSAGES") or
                    os.getenv("LANGUAGE", "").split(":")[0] or os.getenv("LANG"))


def desktop_language():
    return language(os.getenv("NIRIFLOW_DESKTOP_LANG") or system_language())


def ui_language():
    override = os.getenv("NIRIFLOW_INSTALL_LANG")
    return override if override in ("zh", "en") else language(os.getenv("NIRIFLOW_LANG") or system_language())


def load_catalog(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except (OSError, ValueError):
        pass
    return {}


LANG = ui_language()
ZH = load_catalog(Path(__file__).with_name("zh.json")) if LANG == "zh" else {}


def tr(term):
    return ZH.get(term) or term
