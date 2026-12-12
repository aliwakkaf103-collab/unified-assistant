"""Conversation read-state: unread_count per user, POST /read, tenant isolation.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
_TEST_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import auth_rate_limiter  # noqa: E402


class TestConversationReads(unittest.TestCase):
    # The whole suite runs in one process against one IP, and auth endpoints
    # share a 20-requests/minute window. Use a single register+login for both
    # tests and hand a clean window back to sibling modules afterwards.
    @classmethod
    def setUpClass(cls) -> None:
        # DATABASE_URL is read dynamically per connection, so scope the
        # override to this test class and restore it afterwards; mutating
        # the shared env at import time breaks sibling test modules.
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app)
        auth_rate_limiter.reset()
        slug = "conv-reads"
        reg = cls.client.post(
            "/api/v1/auth/register",
            json={
                "email": f"{slug}@example.test",
                "password": "Strong-Chat-Password-2026!",
                "display_name": "Chat",
                "tenant_name": "Chat WS",
                "tenant_slug": slug,
            },
        )
        assert reg.status_code == 201, reg.text
        login = cls.client.post("/api/v1/auth/session", json={"email": f"{slug}@example.test", "password": "Strong-Chat-Password-2026!"})
        assert login.status_code == 200, login.text
        cls.headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}
        # A second, unrelated tenant for isolation checks.
        slug_b = "conv-reads-b"
        reg_b = cls.client.post(
            "/api/v1/auth/register",
            json={
                "email": f"{slug_b}@example.test",
                "password": "Strong-Chat-Password-2026!",
                "display_name": "Other",
                "tenant_name": "Other WS",
                "tenant_slug": slug_b,
            },
        )
        assert reg_b.status_code == 201, reg_b.text
        login_b = cls.client.post("/api/v1/auth/session", json={"email": f"{slug_b}@example.test", "password": "Strong-Chat-Password-2026!"})
        assert login_b.status_code == 200, login_b.text
        cls.headers_b = {"Authorization": f"Bearer {login_b.json()['data']['access_token']}"}

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        if cls._old_db_url is not None:
            os.environ["DATABASE_URL"] = cls._old_db_url
        else:
            os.environ.pop("DATABASE_URL", None)
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _new_conversation(self) -> str:
        c = self.client
        projects = c.get("/api/v1/projects", headers=self.headers).json()["data"]["items"]
        self.assertTrue(projects)
        conv = c.post("/api/v1/conversations", json={"project_id": projects[0]["id"], "title": "t"}, headers=self.headers)
        self.assertEqual(conv.status_code, 201, conv.text)
        return conv.json()["data"]["id"]

    def _list(self, conv_id):
        items = self.client.get("/api/v1/conversations", headers=self.headers).json()["data"]["items"]
        return next(i for i in items if i["id"] == conv_id)

    def test_unread_count_and_mark_read(self) -> None:
        c = self.client
        conv_id = self._new_conversation()
        self.assertEqual(self._list(conv_id)["unread_count"], 0)
        posted = c.post(f"/api/v1/conversations/{conv_id}/messages", json={"content": "hi"}, headers=self.headers)
        self.assertEqual(posted.status_code, 202, posted.text)
        # A30's reply is stored after the marker, user's own message never counts.
        self.assertGreaterEqual(self._list(conv_id)["unread_count"], 1)
        r = c.post(f"/api/v1/conversations/{conv_id}/read", headers=self.headers)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["data"]["conversation_id"], conv_id)
        self.assertEqual(self._list(conv_id)["unread_count"], 0)

    def test_no_marker_means_zero_and_unknown_is_404(self) -> None:
        from app.db import db_session

        c = self.client
        conv_id = self._new_conversation()
        c.post(f"/api/v1/conversations/{conv_id}/messages", json={"content": "hi"}, headers=self.headers)
        me = c.get("/api/v1/me", headers=self.headers).json()["data"]
        with db_session() as conn:
            conn.execute("DELETE FROM conversation_reads WHERE conversation_id = ?", (conv_id,))
        # pre-existing conversations (no marker) show no badge
        self.assertEqual(self._list(conv_id)["unread_count"], 0)
        import uuid

        self.assertEqual(c.post(f"/api/v1/conversations/{uuid.uuid4()}/read", headers=self.headers).status_code, 404)
        self.assertEqual(c.delete(f"/api/v1/conversations/{conv_id}", headers=self.headers).status_code, 200)
        self.assertTrue(me)

    def test_other_tenant_cannot_mark_read_or_create_marker(self) -> None:
        from app.db import db_session

        c = self.client
        conv_id = self._new_conversation()
        c.post(f"/api/v1/conversations/{conv_id}/messages", json={"content": "hi"}, headers=self.headers)
        before = self._list(conv_id)["unread_count"]
        self.assertGreaterEqual(before, 1)
        with db_session() as conn:
            marker_before = dict(conn.execute("SELECT * FROM conversation_reads WHERE conversation_id = ?", (conv_id,)).fetchone())

        # tenant B hits tenant A's conversation id: 404, same as an unknown id (no existence leak)
        r = c.post(f"/api/v1/conversations/{conv_id}/read", headers=self.headers_b)
        self.assertEqual(r.status_code, 404, r.text)
        import uuid

        unknown = c.post(f"/api/v1/conversations/{uuid.uuid4()}/read", headers=self.headers_b)
        self.assertEqual(unknown.status_code, 404)
        self.assertEqual(r.json()["error"]["code"], unknown.json()["error"]["code"])

        with db_session() as conn:
            rows = [dict(x) for x in conn.execute("SELECT * FROM conversation_reads WHERE conversation_id = ?", (conv_id,)).fetchall()]
        self.assertEqual(rows, [marker_before])  # no marker for B, A's marker untouched
        self.assertEqual(self._list(conv_id)["unread_count"], before)  # A's badge unaffected

        # B never sees A's conversation in its own list
        items_b = c.get("/api/v1/conversations", headers=self.headers_b).json()["data"]["items"]
        self.assertNotIn(conv_id, [i["id"] for i in items_b])


if __name__ == "__main__":
    unittest.main()
