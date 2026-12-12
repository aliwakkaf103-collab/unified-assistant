"""P02: share-to-self conversation summary email."""
from __future__ import annotations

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
_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402

from app.db import db_session, init_db, utc_now  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402
from app.share_summary import MAX_BODY_CHARS, MAX_MESSAGES, build_summary  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _sessions_common import PW, login, register  # noqa: E402


class TestBuildSummary(unittest.TestCase):
    def test_oldest_first_and_roles(self) -> None:
        msgs = [
            {"sender_type": "user", "content": "hello", "created_at": "t1"},
            {"sender_type": "agent", "content": "hi there", "created_at": "t2"},
        ]
        body = build_summary("Chat", msgs)
        self.assertIn("Conversation: \u2068Chat\u2069", body)
        self.assertLess(body.index("You:\n\u2068hello\u2069"), body.index("A30:\n\u2068hi there\u2069"))

    def test_arabic_lines_are_isolated(self) -> None:
        msgs = [{"sender_type": "user", "content": "مرحبا a@b.com\nسطر ثان", "created_at": "t"}]
        body = build_summary("عنوان", msgs)
        self.assertIn("\u2068مرحبا a@b.com\u2069", body)
        self.assertIn("\u2068سطر ثان\u2069", body)

    def test_truncation(self) -> None:
        msgs = [{"sender_type": "user", "content": "x" * 3000, "created_at": "t"} for _ in range(MAX_MESSAGES)]
        body = build_summary("Long", msgs)
        self.assertLessEqual(len(body), MAX_BODY_CHARS)
        self.assertIn("truncated", body)


class TestShareEndpoint(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        register(cls.client, "p02share")
        cls.sess = login(app, "p02share@example.test")
        me = cls.client.get("/api/v1/me", headers=cls.sess["h"]).json()["data"]
        cls.tid, cls.uid = me["active_tenant_id"], me["user"]["id"]
        with db_session() as conn:
            conn.set_user_context(cls.uid)
            conn.set_tenant_context(cls.tid)
            proj = str(conn.execute("SELECT id FROM projects WHERE tenant_id = ? LIMIT 1", (cls.tid,)).fetchone()["id"])
        r = cls.client.post("/api/v1/conversations", headers=cls.sess["h"], json={"title": "p02 chat", "project_id": proj})
        assert r.status_code == 201, r.text
        cls.cid = r.json()["data"]["id"]
        with db_session() as conn:
            conn.set_tenant_context(cls.tid)
            conn.execute(
                "INSERT INTO messages (id, tenant_id, conversation_id, sequence_no, sender_type, sender_id, content, created_at) VALUES (?, ?, ?, 1, 'user', ?, 'first message', ?)",
                (str(uuid4()), cls.tid, cls.cid, cls.uid, utc_now()),
            )

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        if cls._old_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old_db_url
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def test_share_to_self_via_log_channel_in_dev(self) -> None:
        r = self.client.post(f"/api/v1/conversations/{self.cid}/share-summary", headers=self.sess["h"])
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn(r.json()["data"]["channel"], ("log", "gmail", "smtp"))
        with db_session() as conn:
            conn.set_tenant_context(self.tid)
            audit = conn.execute(
                "SELECT COUNT(*) AS n FROM audit_events WHERE action = 'conversation.summary_shared' AND resource_id = ?",
                (self.cid,),
            ).fetchone()["n"]
        self.assertGreaterEqual(int(audit), 1)

    def test_unknown_conversation_404(self) -> None:
        r = self.client.post("/api/v1/conversations/00000000-0000-0000-0000-000000000000/share-summary", headers=self.sess["h"])
        self.assertEqual(r.status_code, 404)

    def test_anonymous_401(self) -> None:
        r = TestClient(app, raise_server_exceptions=False).post(f"/api/v1/conversations/{self.cid}/share-summary")
        self.assertIn(r.status_code, (401, 403))


if __name__ == "__main__":
    unittest.main()
