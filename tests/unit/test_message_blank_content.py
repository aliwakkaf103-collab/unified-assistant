"""Whitespace-only chat message content must be rejected (422), not stored as a
blank bubble. Contract-level regression test."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from pydantic import ValidationError  # noqa: E402

from contracts import MessageCreateRequest  # noqa: E402


class TestMessageBlankContent(unittest.TestCase):
    def test_whitespace_only_rejected(self) -> None:
        for blank in ("   ", "\n\t ", " \u00a0 "):
            with self.assertRaises(ValidationError, msg=repr(blank)):
                MessageCreateRequest(content=blank)

    def test_normal_content_accepted(self) -> None:
        req = MessageCreateRequest(content="hello")
        self.assertEqual(req.content, "hello")
        req2 = MessageCreateRequest(content="  padded ok  ")
        self.assertEqual(req2.content, "  padded ok  ")


if __name__ == "__main__":
    unittest.main()
