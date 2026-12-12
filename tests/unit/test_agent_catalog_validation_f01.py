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
from dataclasses import replace  # noqa: E402
from worker.agents import AGENT_CATALOG  # noqa: E402
from worker.catalog_validation import validate_catalog  # noqa: E402


class TestCatalog(unittest.TestCase):
    def test_shipped_catalog_is_valid(self):
        self.assertEqual(validate_catalog(), [])

    def test_detects_problems(self):
        bad = dict(AGENT_CATALOG)
        bad["research"] = replace(bad["research"], allowed_tools={"shell"}, can_handoff_to={"research", "ghost"}, default_complexity="extreme", max_steps=0)
        errs = "\n".join(validate_catalog(bad, {"x": "nobody"}))
        for needle in ("not registered", "itself", "ghost", "default_complexity", "positive", "unknown agent 'nobody'"):
            self.assertIn(needle, errs)

    def test_key_mismatch(self):
        bad = {"alias": AGENT_CATALOG["research"]}
        self.assertIn("does not match", validate_catalog(bad, {})[0])


if __name__ == "__main__":
    unittest.main()
