"""B02: audit-event explorer panel structure."""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PANEL = ROOT / "apps/web/src/admin/security/AuditExplorerPanel.tsx"
REGISTRY = ROOT / "apps/web/src/admin/security/index.tsx"
TRANSLATIONS = ROOT / "apps/web/src/i18n/translations.ts"


class TestAuditExplorerPanel(unittest.TestCase):
    def test_filters_and_pagination_hit_audit_endpoint(self) -> None:
        panel = PANEL.read_text(encoding="utf-8")
        self.assertIn("/audit/events?", panel)
        self.assertIn('params.set("action"', panel)
        self.assertIn('params.set("resource_type"', panel)
        self.assertIn('params.set("cursor"', panel)
        self.assertIn("next_cursor", panel)
        self.assertIn('role="alert"', panel)

    def test_registered(self) -> None:
        registry = REGISTRY.read_text(encoding="utf-8")
        self.assertIn('from "./AuditExplorerPanel"', registry)
        self.assertIn("<AuditExplorerPanel />", registry)

    def test_copy_exists_in_both_languages(self) -> None:
        translations = TRANSLATIONS.read_text(encoding="utf-8")
        for key in ("auditExplorer", "auditFilterAction", "auditLoadMore"):
            self.assertEqual(translations.count(f"{key}:"), 2, key)


if __name__ == "__main__":
    unittest.main()
