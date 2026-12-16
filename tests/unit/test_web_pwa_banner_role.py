"""PWA install banner must not claim role="dialog".

Found 2026-12-03: pwa/InstallPrompt.tsx rendered the non-modal install
banner with role="dialog". role="dialog" tells assistive tech the element
is a dialog that captures the interaction flow; a passive bottom banner
that never traps focus and stays up alongside page content misleads screen
reader users about the page structure. It now uses role="region" with the
same accessible name, which fits a labeled landmark area.
"""
from __future__ import annotations

import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src/pwa/InstallPrompt.tsx"


class TestPwaBannerRole(unittest.TestCase):
    def test_banner_uses_region_role(self):
        src = SRC.read_text()
        self.assertIn('role="region"', src)
        self.assertNotIn('role="dialog"', src)

    def test_banner_keeps_accessible_name(self):
        src = SRC.read_text()
        self.assertIn('aria-label={t("pwaInstallTitle")}', src)


if __name__ == "__main__":
    unittest.main()
