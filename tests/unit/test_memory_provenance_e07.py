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
from app.services.memory_provenance import describe_provenance  # noqa: E402


class TestProv(unittest.TestCase):
    def test_known_source_arabic_and_english(self):
        row = {"source": "chat", "confidence": 0.82, "provenance": '{"auto_curation": {"decision": "promote", "reason": "clear-fact"}}'}
        ar = describe_provenance(row)
        en = describe_provenance(row, lang="en")
        self.assertEqual(ar["label"], "من المحادثة")
        self.assertEqual(en["label"], "From chat")
        self.assertEqual(ar["confidence_pct"], 82)
        self.assertIn("promote", en["notes"][0])

    def test_unknown_source_and_bad_values(self):
        out = describe_provenance({"source": None, "confidence": None, "provenance": None})
        self.assertEqual(out["source"], "unknown")
        self.assertEqual(out["confidence_pct"], 0)

    def test_correction_chain(self):
        out = describe_provenance({"source": "user-correction", "provenance": {"correction": {"of": "m1"}}}, lang="en")
        self.assertEqual(out["notes"], ["Corrects item m1"])


if __name__ == "__main__":
    unittest.main()
