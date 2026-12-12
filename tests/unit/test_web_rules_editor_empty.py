"""Rules editor must say when no detection rules exist instead of rendering an empty table.

A `loaded` flag keeps the empty state from flashing before the first fetch resolves.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PANEL = ROOT / "apps" / "web" / "src" / "admin" / "security" / "RulesEditorPanel.tsx"
TRANSLATIONS = ROOT / "apps" / "web" / "src" / "i18n" / "translations.ts"


def test_empty_state_rendered_after_first_load_and_localized():
    src = PANEL.read_text(encoding="utf-8")
    assert "setLoaded(true)" in src
    assert 'loaded && rules.length === 0 ? <p>{t("rulesEmpty")}</p>' in src
    t = TRANSLATIONS.read_text(encoding="utf-8")
    assert len(re.findall(r"\brulesEmpty:", t)) == 2
