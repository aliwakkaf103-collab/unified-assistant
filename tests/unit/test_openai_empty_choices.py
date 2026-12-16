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


class _FakeStreamResponse:
    def __init__(self, lines):
        self._lines = lines
        self.status_code = 200
        self.headers = {}

    def raise_for_status(self):
        return None

    def iter_lines(self):
        return iter(self._lines)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class _FakeClient:
    def __init__(self, lines):
        self._lines = lines

    def stream(self, *args, **kwargs):
        return _FakeStreamResponse(self._lines)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class TestOpenAIEmptyChoices(unittest.TestCase):
    def _gen(self, data):
        with patch.object(llm, "_post_with_retry", return_value=data):
            return llm.OpenAILLMProvider("k").generate(messages=[llm.LLMMessage("user", "hi")], model="m")

    def test_empty_choices_list(self):
        r = self._gen({"choices": [], "usage": {"prompt_tokens": 5, "completion_tokens": 0}})
        self.assertEqual((r.content, r.tokens_in, r.tool_calls), ("", 5, []))

    def test_missing_choices_and_null_usage(self):
        r = self._gen({"usage": None})
        self.assertEqual((r.content, r.tokens_in, r.tokens_out), ("", 0, 0))

    def test_normal_response_unchanged(self):
        r = self._gen({
            "choices": [{"message": {"content": "hello", "tool_calls": [{"id": "1"}]}}],
            "usage": {"prompt_tokens": 3, "completion_tokens": 2},
        })
        self.assertEqual((r.content, r.tokens_in, r.tokens_out, len(r.tool_calls)), ("hello", 3, 2, 1))

    def test_stream_skips_chunks_without_choices(self):
        lines = [
            'data: {"choices": []}',
            'data: {"choices": [{"delta": {"content": "hi"}}]}',
            'data: {"choices": [{"delta": {}}]}',
            'data: [DONE]',
        ]
        with patch.object(llm.httpx, "Client", return_value=_FakeClient(lines)):
            chunks = list(llm.OpenAILLMProvider("k").stream(messages=[llm.LLMMessage("user", "hi")], model="m"))
        self.assertEqual(chunks, ["hi"])


if __name__ == "__main__":
    unittest.main()
