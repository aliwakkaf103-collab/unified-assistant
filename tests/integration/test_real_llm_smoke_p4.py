from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("packages/providers",):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from providers.llm import GeminiLLMProvider, LLMMessage, OpenAILLMProvider  # noqa: E402

OPENAI_KEY = os.getenv("OPENAI_API_KEY")
GEMINI_KEY = os.getenv("GEMINI_API_KEY")
PROVIDER_TEST_MODE = os.getenv("PROVIDER_TEST_MODE", "all").strip().lower()
GEMINI_FREE_MODE = PROVIDER_TEST_MODE == "gemini_free"


class TestRealLLMSmokeP4(unittest.TestCase):
    @unittest.skipUnless(OPENAI_KEY and not GEMINI_FREE_MODE, "OpenAI live smoke test disabled in Gemini free-tier mode")
    def test_real_openai_completion(self) -> None:
        provider = OpenAILLMProvider(OPENAI_KEY)  # type: ignore[arg-type]
        resp = provider.generate(messages=[LLMMessage(role="user", content="Reply with OK only.")], model="gpt-4o-mini")
        self.assertTrue(resp.is_actual_usage)
        self.assertGreater(resp.tokens_in, 0)
        self.assertIn("OK", resp.content.upper())

    @unittest.skipUnless(GEMINI_KEY, "GEMINI_API_KEY not set; skipping real Gemini smoke test")
    def test_real_gemini_completion(self) -> None:
        provider = GeminiLLMProvider(GEMINI_KEY)  # type: ignore[arg-type]
        resp = provider.generate(messages=[LLMMessage(role="user", content="Reply with OK only.")], model="gemini-3.5-flash-lite")  # Free-tier model for the initial no-billing deployment.
        self.assertTrue(resp.is_actual_usage)
        self.assertGreater(resp.tokens_in, 0)
        self.assertIn("OK", resp.content.upper())


if __name__ == "__main__":
    unittest.main()
