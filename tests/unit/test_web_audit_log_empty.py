"""Audit explorer must say when no entries match instead of rendering an empty table."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PANEL = ROOT / "apps" / "web" / "src" / "admin" / "security" / "AuditExplorerPanel.tsx"
TRANSLATIONS = ROOT / "apps" / "web" / "src" / "i18n" / "translations.ts"


def test_empty_state_rendered_and_localized():
    src = PANEL.read_text(encoding="utf-8")
    assert 'items.length === 0 ? <p>{t("auditLogEmpty")}</p>' in src
    t = TRANSLATIONS.read_text(encoding="utf-8")
    assert len(re.findall(r"\bauditLogEmpty:", t)) == 2
