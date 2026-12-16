"""Unbounded-input bounds: security probing showed 2MB message content, 2MB
memory content and 500 attachment refs were all accepted (no max_length).
Contracts now cap them (422 instead of storing unbounded rows)."""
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

from contracts import MemoryItemCreateRequest, MemoryItemUpdateRequest, MessageCreateRequest  # noqa: E402

LIMIT = 32768


class TestInputBounds(unittest.TestCase):
    def test_message_content_capped(self) -> None:
        MessageCreateRequest(content="x" * LIMIT)  # at the cap: fine
        with self.assertRaises(ValidationError):
            MessageCreateRequest(content="x" * (LIMIT + 1))

    def test_message_attachments_list_capped(self) -> None:
        att = {"type": "image", "attachment_id": "a"}
        MessageCreateRequest(content="hi", attachments=[att] * 16)
        with self.assertRaises(ValidationError):
            MessageCreateRequest(content="hi", attachments=[att] * 17)

    def test_memory_content_capped(self) -> None:
        MemoryItemCreateRequest(subject="s", memory_type="semantic", content="x" * LIMIT, source="t")
        with self.assertRaises(ValidationError):
            MemoryItemCreateRequest(subject="s", memory_type="semantic", content="x" * (LIMIT + 1), source="t")
        MemoryItemUpdateRequest(content="x" * LIMIT)
        with self.assertRaises(ValidationError):
            MemoryItemUpdateRequest(content="x" * (LIMIT + 1))


if __name__ == "__main__":
    unittest.main()
