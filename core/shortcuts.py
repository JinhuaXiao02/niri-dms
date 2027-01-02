"""Translate only known Niri titles. Never interpret user labels or edit commands."""
import re
from pathlib import Path

from core.i18n import desktop_language, load_catalog

TITLES = load_catalog(Path(__file__).with_name("shortcuts.zh.json"))
ENGLISH = {zh: en for en, zh in TITLES.items()}


def localize(text, lang=None):
    if lang is None:
        from core.first_login import desktop_language as configured_locale
        from core.i18n import language
        saved = configured_locale(Path("/"), Path.home())
        lang = language(saved) if saved else desktop_language()
    chinese = lang == "zh"

    def label(match):
        title = match[1]
        original = ENGLISH.get(title, title)
        return 'hotkey-overlay-title="' + (TITLES.get(original, original) if chinese else original) + '"'

    return re.sub(r'hotkey-overlay-title="([^"\n]*)"', label, text)
