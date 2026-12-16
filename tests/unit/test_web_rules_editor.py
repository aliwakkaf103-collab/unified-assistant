"""B09: SOC detection rules editor structure."""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PANEL = ROOT / "apps/web/src/admin/security/RulesEditorPanel.tsx"
REGISTRY = ROOT / "apps/web/src/admin/security/index.tsx"
TRANSLATIONS = ROOT / "apps/web/src/i18n/translations.ts"


class TestRulesEditorPanel(unittest.TestCase):
    def test_lists_and_creates_rules_per_contract(self) -> None:
        panel = PANEL.read_text(encoding="utf-8")
        self.assertIn('apiFetch<{ items: DetectionRule[] }>("/soc/rules")', panel)
        self.assertIn('apiFetch("/soc/rules", {', panel)
        for field in ("rule_key", "name", "severity", "mitre_tactic", "condition_json"):
            self.assertIn(field, panel)
        # severity options match the API contract
        for sev in ("low", "medium", "high", "critical"):
            self.assertIn(f'"{sev}"', panel)
        # invalid JSON blocked client-side
        self.assertIn("ruleInvalidJson", panel)
        self.assertIn('role="alert"', panel)

    def test_registered(self) -> None:
        registry = REGISTRY.read_text(encoding="utf-8")
        self.assertIn('from "./RulesEditorPanel"', registry)
        self.assertIn("<RulesEditorPanel />", registry)

    def test_copy_exists_in_both_languages(self) -> None:
        translations = TRANSLATIONS.read_text(encoding="utf-8")
        for key in ("rulesEditor", "ruleCreate", "ruleInvalidJson"):
            self.assertEqual(translations.count(f"{key}:"), 2, key)


if __name__ == "__main__":
    unittest.main()
