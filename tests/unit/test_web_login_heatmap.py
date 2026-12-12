"""B03: login-attempt heatmap panel structure."""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PANEL = ROOT / "apps/web/src/admin/security/LoginHeatmapPanel.tsx"
REGISTRY = ROOT / "apps/web/src/admin/security/index.tsx"
TRANSLATIONS = ROOT / "apps/web/src/i18n/translations.ts"


class TestLoginHeatmapPanel(unittest.TestCase):
    def test_pulls_session_audit_events_and_buckets_7x24(self) -> None:
        panel = PANEL.read_text(encoding="utf-8")
        self.assertIn('action=auth.session.created&limit=100', panel)
        self.assertIn("Array.from({ length: DAYS }", panel)
        self.assertIn("Array.from({ length: HOURS }", panel)
        self.assertIn('e.outcome === "success"', panel)
        self.assertIn('role="alert"', panel)

    def test_registered(self) -> None:
        registry = REGISTRY.read_text(encoding="utf-8")
        self.assertIn('from "./LoginHeatmapPanel"', registry)
        self.assertIn("<LoginHeatmapPanel />", registry)

    def test_copy_exists_in_both_languages(self) -> None:
        translations = TRANSLATIONS.read_text(encoding="utf-8")
        for key in ("loginHeatmap", "loginHeatmapHint"):
            self.assertEqual(translations.count(f"{key}:"), 2, key)


if __name__ == "__main__":
    unittest.main()
