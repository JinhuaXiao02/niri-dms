"""Check both desktop languages, separate from the installer terminal."""
import ast
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core import i18n, shortcuts
from modules.terminals import config as terminals


class Language(unittest.TestCase):
    def test_catalog_coverage(self):
        catalog = json.loads((ROOT / "core/zh.json").read_text())
        for f in (*ROOT.glob("core/*.py"), *ROOT.glob("modules/**/*.py")):
            for n in ast.walk(ast.parse(f.read_text())):
                if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "tr"
                        and isinstance(n.args[0], ast.Constant)):
                    key = n.args[0].value
                    self.assertTrue(catalog[key], (f, key))
                    self.assertEqual(sorted(re.findall(r"{[^}]+}", key)),
                                     sorted(re.findall(r"{[^}]+}", catalog[key])))
        self.assertEqual(i18n.tr("Fallback"), "Fallback")

    def test_console_override_not_desktop(self):
        for code in ("zh_CN.UTF-8", "zh", "zh-Hans", "zh_TW"):
            with patch.dict(os.environ, dict(LANG=code, NIRIFLOW_INSTALL_LANG="en"), clear=True):
                self.assertEqual(i18n.desktop_language(), "zh")
                self.assertEqual(i18n.ui_language(), "en")
        with patch.dict(os.environ, dict(LANG="zh", LC_MESSAGES="fr_FR"), clear=True):
            self.assertEqual(i18n.ui_language(), "en")

    def test_desktop_locale_precedes_machine_default(self):
        rule = 'hotkey-overlay-title="NiriFlow Search"'
        with patch("core.first_login.desktop_language", return_value="zh_CN.UTF-8"):
            with patch.dict(os.environ, dict(NIRIFLOW_DESKTOP_LANG="en"), clear=True):
                self.assertEqual(shortcuts.localize(rule), rule)
            with patch.dict(os.environ, dict(NIRIFLOW_DESKTOP_LANG="auto"), clear=True):
                self.assertIn("搜索", shortcuts.localize(rule))

    def test_shortcuts_round_trip(self):
        for filename in ("config.kdl", "dms/binds.kdl"):
            en = (ROOT / ".config/niri" / filename).read_text()
            zh = shortcuts.localize(en, "zh")
            self.assertNotEqual(en, zh)
            self.assertEqual(shortcuts.localize(zh, "en"), en)
            self.assertEqual(shortcuts.localize(zh, "zh"), zh)
            if filename == "config.kdl":
                changed = terminals.configure_niri(zh, "ghostty")
                self.assertIn('打开终端：Ghostty', changed)
                self.assertEqual(shortcuts.localize(changed, "en"), terminals.configure_niri(en, "ghostty"))
        custom = 'hotkey-overlay-title="My custom binding" { spawn "test"; }'
        self.assertEqual(shortcuts.localize(custom, "zh"), custom)

    def test_health_reports(self):
        for lang, label in (("en", "Pair verified"), ("zh", "组合已验证"), ("de", "Pair verified")):
            data = subprocess.check_output([sys.executable, "-B", "-c",
                    'from core.update_health import rows;print(rows(dict(niri="26.12",dms="2.2.2",lamco="1.4.6"),{})[0]["status"])'],
                    cwd=ROOT, text=True, env=dict(os.environ, NIRIFLOW_LANG=lang, NIRIFLOW_INSTALL_LANG="auto"))
            self.assertEqual(data.strip(), label)


if __name__ == "__main__":
    unittest.main()
