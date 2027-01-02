"""Translate only known Niri titles. Never interpret user labels or edit commands."""
import os
import re
from pathlib import Path

from core.i18n import desktop_language, load_catalog

TITLES = load_catalog(Path(__file__).with_name("shortcuts.zh.json"))
ENGLISH = {zh: en for en, zh in TITLES.items()}


def localize(text, lang=None):
    if lang is None:
        from core.first_login import desktop_language as configured_locale
        from core.i18n import language
        # Only recover a stripped TTY locale when no effective language remains.
        code = os.getenv("NIRIFLOW_DESKTOP_LANG") or os.getenv("LC_ALL") or os.getenv("LC_MESSAGES") or os.getenv("LANG", "")
        if code.lower().split(".")[0] in ("", "auto", "c", "posix"):
            lang = language(configured_locale(Path("/"), Path.home()))
        else:
            lang = desktop_language()
    chinese = lang == "zh"

    def label(match):
        title = match[1]
        original = ENGLISH.get(title, title)
        return 'hotkey-overlay-title="' + (TITLES.get(original, original) if chinese else original) + '"'

    return re.sub(r'hotkey-overlay-title="([^"\n]*)"', label, text)
