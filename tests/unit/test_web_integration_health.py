"""B06: integration health panel structure."""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PANEL = ROOT / "apps/web/src/admin/security/IntegrationHealthPanel.tsx"
REGISTRY = ROOT / "apps/web/src/admin/security/index.tsx"
TRANSLATIONS = ROOT / "apps/web/src/i18n/translations.ts"


class TestIntegrationHealthPanel(unittest.TestCase):
    def test_reads_integrations_and_maintenance_notifications(self) -> None:
        panel = PANEL.read_text(encoding="utf-8")
        self.assertIn('apiFetch<{ items: Integration[] }>("/integrations")', panel)
        self.assertIn('apiFetch<{ items: AppNotification[] }>("/notifications")', panel)
        self.assertIn('"gmail_token_maintenance"', panel)
        self.assertIn('role="alert"', panel)

    def test_registered(self) -> None:
        registry = REGISTRY.read_text(encoding="utf-8")
        self.assertIn('from "./IntegrationHealthPanel"', registry)
        self.assertIn("<IntegrationHealthPanel />", registry)

    def test_copy_exists_in_both_languages(self) -> None:
        translations = TRANSLATIONS.read_text(encoding="utf-8")
        for key in ("integrationHealth", "integrationGmail", "integrationNotConnected"):
            self.assertEqual(translations.count(f"{key}:"), 2, key)


if __name__ == "__main__":
    unittest.main()
