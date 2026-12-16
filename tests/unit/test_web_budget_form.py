from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_budget_form_syncs_with_loaded_budget_and_confirms_save():
    s = (SRC / "screens/KnowledgeAndGovernanceScreens.tsx").read_text()
    i = s.index("export function BudgetsUsageScreen")
    seg = s[i:i + 5000]
    assert "[budgetDaily, budgetMonthly]" in seg and "setDaily(String(budgetDaily))" in seg
    assert "setBudgetSaved(true)" in seg and 'budgetSaved && !budgetError' in seg
    t = (SRC / "i18n/translations.ts").read_text()
    assert t.count("budgetSaved:") == 2
