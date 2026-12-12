"""B01: SOC incidents board polish - structure."""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PANEL = ROOT / "apps/web/src/admin/security/IncidentsBoard.tsx"
REGISTRY = ROOT / "apps/web/src/admin/security/index.tsx"
TRANSLATIONS = ROOT / "apps/web/src/i18n/translations.ts"


class TestIncidentsBoard(unittest.TestCase):
    def test_reads_incidents_and_updates_status(self) -> None:
        panel = PANEL.read_text(encoding="utf-8")
        self.assertIn('apiFetch<{ items: Record<string, unknown>[] }>("/soc/incidents")', panel)
        self.assertIn('apiFetch(`/soc/incidents/${incidentId}/status`, { method: "PATCH"', panel)
        # lifecycle statuses match the API contract
        for status in ("detected", "triaged", "investigating", "contained", "resolved", "closed"):
            self.assertIn(status, panel)
        self.assertIn('role="alert"', panel)
        # status filter present
        self.assertIn("statusFilter", panel)

    def test_registered(self) -> None:
        registry = REGISTRY.read_text(encoding="utf-8")
        self.assertIn('from "./IncidentsBoard"', registry)
        self.assertIn("<IncidentsBoard />", registry)

    def test_copy_exists_in_both_languages(self) -> None:
        translations = TRANSLATIONS.read_text(encoding="utf-8")
        for key in ("incidentsBoard", "incidentFilterStatus", "incidentMarkAs"):
            self.assertEqual(translations.count(f"{key}:"), 2, key)


if __name__ == "__main__":
    unittest.main()
