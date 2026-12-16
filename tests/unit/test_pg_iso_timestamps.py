"""PG returns TIMESTAMPTZ as datetime; str() on it is 'YYYY-MM-DD HH:MM:SS+00:00'
(a space, no T), which is not ISO 8601 and parses inconsistently in browsers.

These tests feed datetime rows (what psycopg returns) into the conversation and
knowledge search paths and assert the API payload carries real ISO 8601 text.
"""
from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from app.conv_search import _score  # noqa: E402
from app.helpers import iso_ts  # noqa: E402
from app.services.knowledge import hybrid_knowledge_search  # noqa: E402

PG_DT = datetime(2026, 12, 3, 9, 30, 0, tzinfo=timezone.utc)


class _Cur:
    def __init__(self, rows):
        self._rows = rows

    def fetchall(self):
        return list(self._rows)

    def fetchone(self):
        return self._rows[0] if self._rows else None


class _FakeEmbed:
    def embed_text(self, text):  # pragma: no cover - never called with an empty query
        raise AssertionError("embed_text should not run for an empty query")


def test_iso_ts_normalizes_datetime_and_passthrough_text() -> None:
    assert iso_ts(PG_DT) == "2026-12-03T09:30:00+00:00"
    assert iso_ts("2026-12-03T09:30:00Z") == "2026-12-03T09:30:00Z"
    assert iso_ts(None) == ""


def test_conv_search_last_at_is_iso_with_pg_datetime_rows() -> None:
    acc: dict[str, dict] = {}
    msgs = [{"conversation_id": "c1", "title": "t", "project_id": "p", "content": "مرحبا", "created_at": PG_DT}]
    titles = [{"conversation_id": "c1", "title": "t", "project_id": "p", "created_at": PG_DT}]
    _score(msgs, titles, ["مرحبا"], 1.0, acc)
    last_at = acc["c1"]["last_at"]
    assert last_at == "2026-12-03T09:30:00+00:00", f"not ISO 8601: {last_at!r}"
    assert " " not in last_at.replace("+00:00", "")


class _KnowledgeConn:
    dialect = "postgresql"

    def execute(self, sql, params=()):
        s = " ".join(sql.split())
        if "FROM document_chunks" in s:
            return _Cur([
                {"id": "ch1", "document_id": "d1", "chunk_index": 0, "content": "محتوى", "embedding": None,
                 "page_number": 1, "section_title": "s", "filename": "f.pdf", "project_id": "p1", "created_at": PG_DT},
            ])
        if "FROM memory_items" in s:
            return _Cur([
                {"id": "m1", "project_id": "p1", "owner_user_id": None, "subject": "s", "memory_type": "fact",
                 "category": "fact", "content": "محتوى", "source": "user", "confidence": 0.9, "embedding": None,
                 "created_at": PG_DT},
            ])
        return _Cur([])


def test_knowledge_search_created_at_is_iso_with_pg_datetime_rows() -> None:
    results = hybrid_knowledge_search(_KnowledgeConn(), tenant_id="t", query="", embedding_provider=_FakeEmbed())
    assert results, "expected rows back for an empty query"
    for r in results:
        assert r["created_at"] == "2026-12-03T09:30:00+00:00", f"not ISO 8601: {r['created_at']!r}"


class _ListConn:
    """PG-like connection for the conversations list endpoint: datetime rows."""

    dialect = "postgresql"

    def execute(self, sql, params=()):
        q = " ".join(sql.split())
        if q.startswith("SELECT * FROM conversations WHERE tenant_id"):
            return _Cur([{"id": "c1", "tenant_id": "t", "title": "محادثة", "project_id": "p1",
                          "status": "active", "created_at": PG_DT, "updated_at": PG_DT}])
        if "FROM messages m WHERE m.tenant_id = ? AND m.conversation_id IN" in q and "MAX(m2.sequence_no)" in q:
            return _Cur([{"conversation_id": "c1", "content": "أهلاً", "sender_type": "user", "created_at": PG_DT}])
        return _Cur([])


class _Session:
    def __init__(self, conn):
        self._conn = conn

    def __call__(self, **kwargs):
        return self

    def __enter__(self):
        return self._conn

    def __exit__(self, *args):
        return False


def test_conversations_list_last_message_at_is_iso_with_pg_datetime_rows(monkeypatch) -> None:
    import json as _json
    import types

    from app import conversations_api as api_conv

    monkeypatch.setattr(api_conv, "db_session", _Session(_ListConn()))
    request = types.SimpleNamespace(state=types.SimpleNamespace(request_id="r1"), headers={})
    ctx = types.SimpleNamespace(tenant_id="t", user_id="u1", correlation_id="c", trace_id="tr")
    resp = api_conv._list_conversations(request, limit=25, ctx=ctx)
    items = _json.loads(resp.body)["data"]["items"]
    assert items[0]["last_message_at"] == "2026-12-03T09:30:00+00:00", items[0]["last_message_at"]
