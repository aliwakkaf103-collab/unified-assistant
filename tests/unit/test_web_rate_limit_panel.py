"""B04: rate-limit hit panel structure."""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PANEL = ROOT / "apps/web/src/admin/security/RateLimitPanel.tsx"
REGISTRY = ROOT / "apps/web/src/admin/security/index.tsx"
TRANSLATIONS = ROOT / "apps/web/src/i18n/translations.ts"


class TestRateLimitPanel(unittest.TestCase):
    def test_reads_metrics_counters_and_filters_rate_limited(self) -> None:
        panel = PANEL.read_text(encoding="utf-8")
        self.assertIn('apiFetch<{ counters: Record<string, number> }>("/metrics")', panel)
        self.assertIn('name.includes("rate_limited")', panel)
        self.assertIn('role="alert"', panel)

    def test_registered(self) -> None:
        registry = REGISTRY.read_text(encoding="utf-8")
        self.assertIn('from "./RateLimitPanel"', registry)
        self.assertIn("<RateLimitPanel />", registry)

    def test_copy_exists_in_both_languages(self) -> None:
        translations = TRANSLATIONS.read_text(encoding="utf-8")
        for key in ("rateLimitPanel", "rateLimitNone"):
            self.assertEqual(translations.count(f"{key}:"), 2, key)


if __name__ == "__main__":
    unittest.main()
