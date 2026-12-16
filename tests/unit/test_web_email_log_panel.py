"""B05: email-delivery log panel structure."""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PANEL = ROOT / "apps/web/src/admin/security/EmailLogPanel.tsx"
REGISTRY = ROOT / "apps/web/src/admin/security/index.tsx"
APP = ROOT / "apps/web/src/App.tsx"
TRANSLATIONS = ROOT / "apps/web/src/i18n/translations.ts"


class TestEmailLogPanel(unittest.TestCase):
    def test_panel_reads_admin_email_log(self) -> None:
        panel = PANEL.read_text(encoding="utf-8")
        self.assertIn("apiFetch<{ deliveries: MailDelivery[] }>", panel)
        self.assertIn("/admin/email-log/retry-failed", panel)
        self.assertIn('role="alert"', panel)
        for field in ("recipient", "kind", "channel", "status", "created_at"):
            self.assertIn(field, panel)

    def test_panel_registered_and_mounted(self) -> None:
        registry = REGISTRY.read_text(encoding="utf-8")
        self.assertIn('from "./EmailLogPanel"', registry)
        self.assertIn("<EmailLogPanel />", registry)
        app = APP.read_text(encoding="utf-8")
        self.assertIn('import("./admin/security")', app)
        self.assertIn("<AdminSecurityPanels />", app)

    def test_copy_exists_in_both_languages(self) -> None:
        translations = TRANSLATIONS.read_text(encoding="utf-8")
        for key in ("emailLogPanel", "emailLogEmpty", "emailLogRecipient", "emailLogStatus"):
            self.assertEqual(translations.count(f"{key}:"), 2, key)


if __name__ == "__main__":
    unittest.main()
