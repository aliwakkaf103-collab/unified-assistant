from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)
from app.services.memory_retrieval_filter import filter_for_prompt  # noqa: E402


class TestFilter(unittest.TestCase):
    rows = [
        {"id": 1, "sensitivity": "public"},
        {"id": 2, "sensitivity": "internal"},
        {"id": 3, "sensitivity": "confidential"},
        {"id": 4, "sensitivity": "restricted"},
        {"id": 5, "sensitivity": "weird-label"},
        {"id": 6, "sensitivity": "internal", "status": "rejected"},
        {"id": 7, "sensitivity": "internal", "expires_at": "2020-01-01T00:00:00Z"},
    ]

    def test_default_ceiling_internal(self):
        self.assertEqual([r["id"] for r in filter_for_prompt(self.rows)], [1, 2])

    def test_higher_ceiling(self):
        self.assertEqual([r["id"] for r in filter_for_prompt(self.rows, ceiling="confidential")], [1, 2, 3])

    def test_unknown_ceiling_falls_back_safe(self):
        self.assertEqual([r["id"] for r in filter_for_prompt(self.rows, ceiling="bogus")], [1, 2])


if __name__ == "__main__":
    unittest.main()
