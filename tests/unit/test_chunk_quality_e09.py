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
from app.services.chunk_quality import check_chunks  # noqa: E402


class TestChunks(unittest.TestCase):
    def test_clean(self):
        out = check_chunks(["a" * 100, "b" * 200])
        self.assertTrue(out["ok"])
        self.assertEqual(out["good_ratio"], 1.0)

    def test_issues_detected(self):
        good = "x" * 100
        out = check_chunks([good, "", "tiny", good, "y" * 5000, "bad \ufffd text " + "z" * 50])
        kinds = {(i["index"], i["issue"]) for i in out["issues"]}
        self.assertIn((1, "empty"), kinds)
        self.assertIn((2, "too_short"), kinds)
        self.assertIn((3, "duplicate_of"), kinds)
        self.assertIn((4, "too_long"), kinds)
        self.assertIn((5, "replacement_characters"), kinds)
        self.assertFalse(out["ok"])

    def test_empty_list(self):
        self.assertEqual(check_chunks([])["good_ratio"], 1.0)


if __name__ == "__main__":
    unittest.main()
