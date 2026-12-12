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
from app.services.memory_curation import decide_candidate, is_noise, min_confidence_for  # noqa: E402

_NO = lambda raw: None


def _decide(**kw):
    base = dict(subject="s", content="Ali prefers dark mode in every app", confidence=0.9, sensitivity="internal",
                embedding=None, active_items=[], coerce_embedding=_NO)
    base.update(kw)
    return decide_candidate(**base)


class TestCurationTuning(unittest.TestCase):
    def test_new_noise_forms(self):
        for text in ["صباح الخير", "good morning!", "123 456 789 000", "...?!?!?!?!?!", "يعطيك العافية"]:
            self.assertTrue(is_noise(text), text)
        self.assertFalse(is_noise("Ali moved to Damascus in 2024"))

    def test_category_floor(self):
        self.assertLess(min_confidence_for("preference"), min_confidence_for("fact"))
        self.assertGreater(min_confidence_for("task"), min_confidence_for("fact"))
        self.assertEqual(_decide(category="preference", confidence=0.58)["decision"], "promote")
        self.assertEqual(_decide(category="fact", confidence=0.58)["decision"], "review")

    def test_env_override_and_backward_compat(self):
        os.environ["A30_MEMORY_MIN_CONFIDENCE_FACT"] = "0.3"
        try:
            self.assertEqual(_decide(category="fact", confidence=0.4)["decision"], "promote")
        finally:
            del os.environ["A30_MEMORY_MIN_CONFIDENCE_FACT"]
        self.assertEqual(_decide()["decision"], "promote")  # no category argument still works


if __name__ == "__main__":
    unittest.main()
