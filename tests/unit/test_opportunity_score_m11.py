"""M11 slice 2: advisory opportunity scoring."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from app.opportunity_score import CRITERIA, score_opportunity  # noqa: E402


def _all(score_up, score_down, note="n"):
    return [{"name": n, "score": score_up if d == "up" else score_down, "note": note} for n, (d, _w) in CRITERIA.items()]


class ScoreTests(unittest.TestCase):
    def test_best_and_worst_bounds(self):
        self.assertEqual(score_opportunity("a", _all(5, 0), ["x"])["total"], 100.0)
        self.assertEqual(score_opportunity("a", _all(0, 5), ["x"])["total"], 0.0)

    def test_risk_cost_effort_count_against(self):
        hi = score_opportunity("a", _all(3, 1), ["x"])["total"]
        lo = score_opportunity("a", _all(3, 4), ["x"])["total"]
        self.assertGreater(hi, lo)

    def test_partial_input_is_low_confidence_and_lists_missing(self):
        r = score_opportunity("a", [{"name": "demand", "score": 4, "note": ""}], [])
        self.assertEqual(r["basis"]["confidence"], "low")
        self.assertIn("risk", r["basis"]["missing"])
        self.assertEqual(r["status"], "advisory")

    def test_full_notes_and_assumptions_is_medium_never_high(self):
        self.assertEqual(score_opportunity("a", _all(4, 2), ["market data is a guess"])["basis"]["confidence"], "medium")
        self.assertEqual(score_opportunity("a", _all(4, 2, note=""), ["x"])["basis"]["confidence"], "low")

    def test_unknown_and_duplicate_criteria_are_ignored_and_reported(self):
        rows = _all(3, 3) + [{"name": "vibes", "score": 5, "note": ""}, {"name": "demand", "score": 0, "note": ""}]
        r = score_opportunity("a", rows, ["x"])
        self.assertEqual(r["basis"]["unknown_ignored"], ["vibes"])
        self.assertEqual(next(c for c in r["criteria"] if c["name"] == "demand")["score"], 3.0)


if __name__ == "__main__":
    unittest.main()
