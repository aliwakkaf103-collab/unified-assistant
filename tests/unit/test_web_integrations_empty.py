"""Integration health must say when nothing is configured instead of rendering an empty table."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PANEL = ROOT / "apps" / "web" / "src" / "admin" / "security" / "IntegrationHealthPanel.tsx"
TRANSLATIONS = ROOT / "apps" / "web" / "src" / "i18n" / "translations.ts"


def test_empty_state_rendered_and_localized():
    src = PANEL.read_text(encoding="utf-8")
    assert 'integrations.length === 0 ? <p>{t("integrationsEmpty")}</p>' in src
    t = TRANSLATIONS.read_text(encoding="utf-8")
    assert len(re.findall(r"\bintegrationsEmpty:", t)) == 2
