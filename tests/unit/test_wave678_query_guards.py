"""Regression guards for the hot list endpoints (perf audit 2026-12-04).

The conversations list used to fan out up to three queries per row (N+1);
it now runs one page query plus two batched queries. These tests pin that
shape: pagination must cap the page, and the per-request query count must be
constant as the page size grows. If either regresses, these tests fail.
"""
from __future__ import annotations

import contextlib
import os
import sys
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
_TEST_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402
from app import main as app_main  # noqa: E402
from app.db import db_session, init_db  # noqa: E402
from app.helpers import utc_now  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

_PW = "Strong-W678-Password-2026!"


class _CountingConn:
    def __init__(self, real):
        self._real = real
        self.count = 0

    def execute(self, *a, **k):
        self.count += 1
        return self._real.execute(*a, **k)

    def __getattr__(self, name):
        return getattr(self._real, name)


@contextlib.contextmanager
def _counting_session(real_fn, counter, *a, **k):
    with real_fn(*a, **k) as conn:
        proxy = _CountingConn(conn)
        counter.append(proxy)
        yield proxy


class TestListQueryGuards(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        reg = cls.client.post(
            "/api/v1/auth/register",
            json={"email": "guard@example.test", "password": _PW, "display_name": "G", "tenant_name": "G WS", "tenant_slug": "w678-guard"},
        )
        assert reg.status_code == 201, reg.text
        cls.project_id = reg.json()["data"]["project_id"]
        login = cls.client.post("/api/v1/auth/session", json={"email": "guard@example.test", "password": _PW})
        assert login.status_code == 200, login.text
        cls.headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}
        me = cls.client.get("/api/v1/me", headers=cls.headers)
        cls.tenant_id = me.json()["data"]["active_tenant_id"]
        cls.user_id = me.json()["data"]["user"]["id"]

        # 30 conversations, 2 messages each, one read marker per conversation;
        # 60 notifications for the same user.
        with db_session(tenant_id=cls.tenant_id) as conn:
            for i in range(30):
                cid = str(uuid4())
                conn.execute(
                    "INSERT INTO conversations (id, tenant_id, project_id, title, created_by, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (cid, cls.tenant_id, cls.project_id, f"chat {i}", cls.user_id, utc_now(), utc_now()),
                )
                for seq in (1, 2):
                    conn.execute(
                        "INSERT INTO messages (id, tenant_id, conversation_id, sender_type, content, sequence_no, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (str(uuid4()), cls.tenant_id, cid, "agent", f"msg {seq}", seq, utc_now()),
                    )
                conn.execute(
                    "INSERT INTO conversation_reads (tenant_id, user_id, conversation_id, last_read_at) VALUES (?, ?, ?, ?)",
                    (cls.tenant_id, cls.user_id, cid, utc_now()),
                )
            for i in range(60):
                conn.execute(
                    "INSERT INTO notifications (id, tenant_id, user_id, notification_type, title, body, payload, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (str(uuid4()), cls.tenant_id, cls.user_id, "task", f"n {i}", "b", "{}", utc_now()),
                )

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old_db_url
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _count_queries(self, method: str, url: str) -> int:
        counts: list[_CountingConn] = []
        orig = app_main.db_session
        app_main.db_session = lambda *a, **k: _counting_session(orig, counts, *a, **k)
        try:
            res = self.client.request(method, url, headers=self.headers)
            assert res.status_code == 200, res.text
        finally:
            app_main.db_session = orig
        return sum(c.count for c in counts)

    def test_conversations_list_is_paginated(self) -> None:
        res = self.client.get("/api/v1/conversations?limit=25", headers=self.headers)
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()["data"]
        self.assertEqual(len(data["items"]), 25)
        self.assertTrue(data["next_cursor"])

    def test_conversations_list_query_count_is_constant(self) -> None:
        # N+1 regression guard: the batched shape means a bigger page must not
        # cost more queries.
        small = self._count_queries("GET", "/api/v1/conversations?limit=5")
        large = self._count_queries("GET", "/api/v1/conversations?limit=25")
        self.assertEqual(small, large, f"query count grew with page size: {small} vs {large}")
        self.assertLessEqual(large, 6, f"expected the page + 2 batched queries, got {large}")

    def test_notifications_list_is_paginated(self) -> None:
        res = self.client.get("/api/v1/notifications?limit=50", headers=self.headers)
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()["data"]
        self.assertEqual(len(data["items"]), 50)
        self.assertTrue(data["next_cursor"])

    def test_notifications_list_query_count_is_constant(self) -> None:
        small = self._count_queries("GET", "/api/v1/notifications?limit=10")
        large = self._count_queries("GET", "/api/v1/notifications?limit=30")
        self.assertEqual(small, large, f"query count grew with page size: {small} vs {large}")


if __name__ == "__main__":
    unittest.main()
