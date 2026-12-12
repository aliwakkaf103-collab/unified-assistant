"""Unit tests for memory-only chat grounding recall (stage 2)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from app.services.knowledge import recall_memories  # noqa: E402


class _StubEmbedding:
    def __init__(self, vector: list[float]) -> None:
        self.vector = vector

    def embed_text(self, text: str):  # noqa: ANN001
        return self


class _FailingEmbedding:
    def embed_text(self, text: str):  # noqa: ANN001
        raise RuntimeError("provider down")


class _FakeConn:
    def __init__(self, rows: list[dict]) -> None:
        self._rows = rows
        self.queries: list[str] = []

    def execute(self, sql: str, params: list | None = None):  # noqa: ANN001
        self.queries.append(sql)
        return self

    def fetchall(self) -> list[dict]:
        return self._rows


def _row(subject: str, content: str, embedding: list[float], status_note: str = "") -> dict:
    return {
        "id": f"id-{subject}",
        "subject": subject,
        "memory_type": "semantic",
        "category": "fact",
        "content": content,
        "confidence": 0.9,
        "embedding": embedding,
        "expires_at": None,
        "pinned": 0,
        "updated_at": "2026-01-01T00:00:00Z",
    }


class TestRecallMemories(unittest.TestCase):
    def test_filters_to_active_only_in_sql(self) -> None:
        conn = _FakeConn([])
        recall_memories(conn, tenant_id="t1", query="anything", embedding_provider=_StubEmbedding([1.0]))
        self.assertIn("status = 'active'", conn.queries[0])
        self.assertNotIn("document_chunks", conn.queries[0])

    def test_ranks_relevant_memory_first_and_limits(self) -> None:
        rows = [
            _row("unrelated", "nothing to do with the question", [0.0, 1.0]),
            _row("Owner language", "Ali speaks Syrian Arabic dialect", [1.0, 0.0]),
        ]
        conn = _FakeConn(rows)
        out = recall_memories(
            conn, tenant_id="t1", query="what language does Ali speak",
            limit=1, embedding_provider=_StubEmbedding([1.0, 0.0]),
        )
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["subject"], "Owner language")
        self.assertGreater(out[0]["score"], 0.15)

    def test_drops_low_similarity_results(self) -> None:
        rows = [_row("unrelated", "completely different topic xyz", [0.0, 1.0])]
        conn = _FakeConn(rows)
        out = recall_memories(
            conn, tenant_id="t1", query="qqq", embedding_provider=_StubEmbedding([1.0, 0.0]),
        )
        self.assertEqual(out, [])

    def test_empty_query_returns_all_within_limit(self) -> None:
        rows = [_row(f"m{i}", "content", [0.5]) for i in range(8)]
        conn = _FakeConn(rows)
        out = recall_memories(conn, tenant_id="t1", query="", limit=5, embedding_provider=_StubEmbedding([0.5]))
        self.assertEqual(len(out), 5)


if __name__ == "__main__":
    unittest.main()
