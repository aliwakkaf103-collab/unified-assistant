"""Budget overview must say when no agent has usage instead of rendering an empty table."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PANEL = ROOT / "apps" / "web" / "src" / "admin" / "security" / "BudgetOverviewPanel.tsx"
TRANSLATIONS = ROOT / "apps" / "web" / "src" / "i18n" / "translations.ts"


def test_empty_state_rendered_and_localized():
    src = PANEL.read_text(encoding="utf-8")
    assert 'byAgent.length === 0 ? <p>{t("budgetAgentsEmpty")}</p>' in src
    t = TRANSLATIONS.read_text(encoding="utf-8")
    assert len(re.findall(r"\bbudgetAgentsEmpty:", t)) == 2
