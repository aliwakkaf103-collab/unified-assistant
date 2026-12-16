"""GET /conversations must not issue per-row queries (N+1)."""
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


class _Counting:
    def __init__(self, conn):
        self._c = conn
        self.n = 0

    def execute(self, sql, params=None):
        self.n += 1
        return self._c.execute(sql, params)

    def __getattr__(self, name):
        return getattr(self._c, name)


class TestConversationListQueryCount(unittest.TestCase):
    def test_query_count_is_constant_and_unread_counts_correct(self):
        import types

        from app import db as app_db
        from app import conversations_api as api_main

        tmp = tempfile.mkdtemp()
        url = f"sqlite:///{tmp}/q.db"
        prev = os.environ.get("DATABASE_URL")
        self.addCleanup(lambda: os.environ.__setitem__("DATABASE_URL", prev) if prev is not None else os.environ.pop("DATABASE_URL", None))
        os.environ["DATABASE_URL"] = url
        app_db.init_db(url)
        from uuid import uuid4
        t, u, proj = str(uuid4()), str(uuid4()), str(uuid4())
        now = "2026-12-03T00:00:00Z"
        with app_db.db_session(url) as c:
            c.execute("INSERT INTO tenants (id, slug, name, plan, status, created_at, updated_at) VALUES (?,?,?,?,?,?,?)", (t, "qt", "qt", "standard", "active", now, now))
            c.execute("INSERT INTO users (id, email, display_name, password_hash, mfa_enabled, status, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)", (u, "q@q.local", "q", "x", 0, "active", now, now))
            c.execute("INSERT INTO projects (id, tenant_id, owner_id, key, name, description, status, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?)", (proj, t, u, "k", "p", "", "active", now, now))
            for i in range(6):
                cid = str(uuid4())
                c.execute("INSERT INTO conversations (id, tenant_id, project_id, title, created_by, created_at, updated_at) VALUES (?,?,?,?,?,?,?)", (cid, t, proj, f"c{i}", u, now, f"2026-12-03T00:00:0{i}Z"))
                for seq, (st, ts) in enumerate([("user", "2026-12-03T01:00:00Z"), ("assistant", "2026-12-03T02:00:00Z"), ("assistant", "2026-12-03T03:00:00Z")], 1):
                    c.execute("INSERT INTO messages (id, tenant_id, conversation_id, sequence_no, sender_type, content, created_at) VALUES (?,?,?,?,?,?,?)", (str(uuid4()), t, cid, seq, st, f"m{seq}", ts))
                if i == 0:
                    c.execute("INSERT INTO conversation_reads (tenant_id, user_id, conversation_id, last_read_at) VALUES (?,?,?,?)", (t, u, cid, "2026-12-03T01:30:00Z"))

        counter = {}
        real = app_db.db_session

        def wrapped(*a, **k):
            import contextlib

            @contextlib.contextmanager
            def cm():
                with real(*a, **k) as conn:
                    counter["c"] = _Counting(conn)
                    yield counter["c"]
            return cm()

        orig = api_main.db_session
        api_main.db_session = wrapped
        try:
            req = types.SimpleNamespace(state=types.SimpleNamespace(request_id="r"), headers={})
            ctx = types.SimpleNamespace(tenant_id=t, user_id=u, correlation_id="c", trace_id="t")
            import json
            resp = api_main._list_conversations(req, limit=25, ctx=ctx)
            items = json.loads(resp.body)["data"]["items"]
        finally:
            api_main.db_session = orig
        self.assertEqual(len(items), 6)
        self.assertLessEqual(counter["c"].n, 4)
        by_title = {i["title"]: i for i in items}
        self.assertEqual(by_title["c0"]["unread_count"], 2)
        self.assertEqual(by_title["c1"]["unread_count"], 0)
        self.assertEqual(by_title["c0"]["last_message"], "m3")
        self.assertEqual(by_title["c0"]["last_message_sender"], "assistant")


if __name__ == "__main__":
    unittest.main()
