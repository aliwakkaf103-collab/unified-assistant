"""B07: budget/usage overview panel structure."""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PANEL = ROOT / "apps/web/src/admin/security/BudgetOverviewPanel.tsx"
REGISTRY = ROOT / "apps/web/src/admin/security/index.tsx"
TRANSLATIONS = ROOT / "apps/web/src/i18n/translations.ts"


class TestBudgetOverviewPanel(unittest.TestCase):
    def test_reads_budgets_and_usage_with_agent_breakdown(self) -> None:
        panel = PANEL.read_text(encoding="utf-8")
        self.assertIn('apiFetch<Budget>("/budgets")', panel)
        self.assertIn('apiFetch<{ items: UsageRecord[] }>("/usage?limit=100")', panel)
        self.assertIn("byAgent", panel)
        self.assertIn('role="progressbar"', panel)
        self.assertIn('role="alert"', panel)

    def test_registered(self) -> None:
        registry = REGISTRY.read_text(encoding="utf-8")
        self.assertIn('from "./BudgetOverviewPanel"', registry)
        self.assertIn("<BudgetOverviewPanel />", registry)

    def test_copy_exists_in_both_languages(self) -> None:
        translations = TRANSLATIONS.read_text(encoding="utf-8")
        for key in ("budgetOverview", "budgetDaily", "budgetCost"):
            self.assertEqual(translations.count(f"{key}:"), 2, key)


if __name__ == "__main__":
    unittest.main()
