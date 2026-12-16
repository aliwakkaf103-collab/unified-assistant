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
from worker.gateway_allowlist_review import review_allowlists  # noqa: E402


class TestReview(unittest.TestCase):
    def test_shipped_state_has_no_errors_and_flags_notify(self):
        out = review_allowlists()
        self.assertEqual(out["errors"], 0)
        warn = [f for f in out["findings"] if f["level"] == "warn"]
        self.assertEqual([(f["agent"], f["tool"]) for f in warn], [("communication", "external_notify")])
        self.assertIn("research", out["usage"]["knowledge_search"])

    def test_unregistered_tool_is_error(self):
        cat = {"research": replace(AGENT_CATALOG["research"], allowed_tools={"shell"})}
        out = review_allowlists(cat)
        self.assertEqual(out["errors"], 1)

    def test_low_risk_side_effect_is_error(self):
        tools = [{"name": "t", "side_effect": True, "risk_level": "low"}]
        cat = {"research": replace(AGENT_CATALOG["research"], allowed_tools={"t"})}
        self.assertEqual(review_allowlists(cat, tools)["errors"], 1)


if __name__ == "__main__":
    unittest.main()
