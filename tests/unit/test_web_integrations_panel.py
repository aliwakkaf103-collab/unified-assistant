"""G08: integration disconnect/revoke UI structure."""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PANEL = ROOT / "apps/web/src/integrations/IntegrationsPanel.tsx"
SCREENS = ROOT / "apps/web/src/screens/KnowledgeAndGovernanceScreens.tsx"
TRANSLATIONS = ROOT / "apps/web/src/i18n/translations.ts"


class TestIntegrationsPanel(unittest.TestCase):
    def test_panel_calls_revoke_and_disconnect_endpoints(self) -> None:
        panel = PANEL.read_text(encoding="utf-8")
        self.assertIn('apiFetch(`/integrations/${integrationId}/revoke`, { method: "POST" })', panel)
        self.assertIn('apiFetch(`/integrations/${integrationId}`, { method: "DELETE" })', panel)
        # destructive actions confirm first
        self.assertIn("window.confirm", panel)
        # errors surface instead of dying silently
        self.assertIn('role="alert"', panel)

    def test_panel_is_wired_into_admin_screens(self) -> None:
        screens = SCREENS.read_text(encoding="utf-8")
        self.assertIn('from "../integrations/IntegrationsPanel"', screens)
        self.assertIn("<IntegrationsPanel integrations={integrations} onReload={onReload} />", screens)

    def test_copy_exists_in_both_languages(self) -> None:
        translations = TRANSLATIONS.read_text(encoding="utf-8")
        for key in ("integrationRevoke", "integrationDisconnect", "integrationConfirm", "integrationNone"):
            self.assertEqual(translations.count(f"{key}:"), 2, key)


if __name__ == "__main__":
    unittest.main()
