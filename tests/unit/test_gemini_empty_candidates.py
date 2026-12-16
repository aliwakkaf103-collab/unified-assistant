from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from providers import llm  # noqa: E402


class TestGeminiEmptyCandidates(unittest.TestCase):
    def _gen(self, data):
        with patch.object(llm, "_post_with_retry", return_value=data):
            return llm.GeminiLLMProvider("k").generate(messages=[llm.LLMMessage("user", "hi")], model="m")

    def test_blocked_response_with_empty_candidates_list(self):
        r = self._gen({"candidates": [], "promptFeedback": {"blockReason": "SAFETY"}, "usageMetadata": {"promptTokenCount": 3}})
        self.assertEqual((r.content, r.tokens_in, r.tool_calls), ("", 3, []))

    def test_missing_and_null_candidates(self):
        self.assertEqual(self._gen({}).content, "")
        self.assertEqual(self._gen({"candidates": None}).content, "")

    def test_normal_response_unchanged(self):
        r = self._gen({"candidates": [{"content": {"parts": [{"text": "hello"}]}}]})
        self.assertEqual(r.content, "hello")


if __name__ == "__main__":
    unittest.main()
