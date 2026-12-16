"""P06 task comments + P07 task timeline (task_collab_api) - coverage backfill.

Covers: create/list/delete comments, author-only delete, validation bounds,
cross-tenant isolation, and the timeline's cancel reason plus audit events.
"""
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

from app.db import db_session, init_db  # noqa: E402
from app.helpers import utc_now  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _sessions_common import PW, login, register  # noqa: E402

MISSING_TASK = "99999999-8888-7777-6666-555555555555"


class TestTaskCollab(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        # Owner A and their tenant + task.
        register(cls.client, "p06owner")
        cls.a = login(app, "p06owner@example.test")
        me = cls.client.get("/api/v1/me", headers=cls.a["h"]).json()["data"]
        cls.tid = me["active_tenant_id"]
        cls.a_uid = me["user"]["id"]
        with db_session() as conn:
            conn.set_user_context(cls.a_uid)
            conn.set_tenant_context(cls.tid)
            cls.pid = str(conn.execute("SELECT id FROM projects WHERE tenant_id = ? LIMIT 1", (cls.tid,)).fetchone()["id"])
        r = cls.client.post("/api/v1/tasks", headers=cls.a["h"], json={"project_id": cls.pid, "title": "p06 task"})
        assert r.status_code in (200, 201, 202), r.text
        cls.task_id = r.json()["data"]["id"]
        # Second user B, fabricated as a MEMBER of the SAME tenant (same password as A's hash).
        cls.b_uid = str(uuid4())
        with db_session() as conn:
            conn.set_user_context(cls.a_uid)
            conn.set_tenant_context(cls.tid)
            a_row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (cls.a_uid,)).fetchone()
            now = utc_now()  # PG has no datetime() function; utc_now() is dialect-safe
            conn.execute(
                "INSERT INTO users (id, email, display_name, password_hash, status, access_tier, created_at, updated_at) VALUES (?, ?, ?, ?, 'active', 'chat_user', ?, ?)",
                (cls.b_uid, "p06member@example.test", "P06 Member", a_row["password_hash"], now, now),
            )
            conn.execute(
                "INSERT INTO tenant_memberships (id, tenant_id, user_id, role, status, created_at) VALUES (?, ?, ?, 'member', 'active', ?)",
                (str(uuid4()), cls.tid, cls.b_uid, now),
            )
        cls.b = login(app, "p06member@example.test")
        # A second tenant for isolation checks.
        register(cls.client, "p06other")
        cls.c = login(app, "p06other@example.test")

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old_db is not None:
            os.environ["DATABASE_URL"] = cls._old_db

    def _comment(self, sess, body="first note", task=None):
        return self.client.post(f"/api/v1/tasks/{task or self.task_id}/comments", headers=sess["h"], json={"body": body})

    def test_create_and_list_comment_with_author_name(self):
        r = self._comment(self.a)
        self.assertEqual(r.status_code, 201, r.text)
        cid = r.json()["data"]["id"]
        items = self.client.get(f"/api/v1/tasks/{self.task_id}/comments", headers=self.a["h"]).json()["data"]["items"]
        mine = [i for i in items if i["id"] == cid]
        self.assertEqual(len(mine), 1)
        self.assertEqual(mine[0]["body"], "first note")
        self.assertTrue(mine[0]["author_name"])

    def test_blank_and_oversized_body_rejected(self):
        self.assertEqual(self._comment(self.a, "   ").status_code, 400)
        self.assertEqual(self._comment(self.a, "x" * 2001).status_code, 422)
        self.assertEqual(self._comment(self.a, "").status_code, 422)

    def test_comment_on_missing_or_malformed_task(self):
        self.assertEqual(self._comment(self.a, task=MISSING_TASK).status_code, 404)
        self.assertEqual(self._comment(self.a, task="not-a-uuid").status_code, 400)
        self.assertEqual(self.client.get(f"/api/v1/tasks/{MISSING_TASK}/comments", headers=self.a["h"]).status_code, 404)

    def test_cross_tenant_isolation(self):
        # Another tenant's user cannot see, comment on, or read the timeline of our task.
        self.assertEqual(self.client.get(f"/api/v1/tasks/{self.task_id}/comments", headers=self.c["h"]).status_code, 404)
        self.assertEqual(self._comment(self.c).status_code, 404)
        self.assertEqual(self.client.get(f"/api/v1/tasks/{self.task_id}/timeline", headers=self.c["h"]).status_code, 404)

    def test_delete_is_author_only(self):
        cid = self._comment(self.a, "only i can delete this").json()["data"]["id"]
        # B is a real member of the same tenant with task:write, but not the author.
        r = self.client.delete(f"/api/v1/tasks/{self.task_id}/comments/{cid}", headers=self.b["h"])
        self.assertEqual(r.status_code, 403, r.text)
        r = self.client.delete(f"/api/v1/tasks/{self.task_id}/comments/{cid}", headers=self.a["h"])
        self.assertEqual(r.status_code, 200, r.text)
        items = self.client.get(f"/api/v1/tasks/{self.task_id}/comments", headers=self.a["h"]).json()["data"]["items"]
        self.assertNotIn(cid, [i["id"] for i in items])
        # deleting again is a clean 404
        self.assertEqual(self.client.delete(f"/api/v1/tasks/{self.task_id}/comments/{cid}", headers=self.a["h"]).status_code, 404)

    def test_member_of_same_tenant_can_comment(self):
        r = self._comment(self.b, "member chimes in")
        self.assertEqual(r.status_code, 201, r.text)

    def test_timeline_shows_cancel_reason_and_comment_events(self):
        tid = self.task_id
        self._comment(self.a, "timeline marker")
        r = self.client.post(f"/api/v1/tasks/{tid}/cancel", headers=self.a["h"], json={"reason": "no longer needed"})
        self.assertIn(r.status_code, (200, 202), r.text)
        tl = self.client.get(f"/api/v1/tasks/{tid}/timeline", headers=self.a["h"]).json()["data"]
        self.assertEqual(tl["cancel_reason"], "no longer needed")
        actions = [e["action"] for e in tl["events"]]
        self.assertIn("task_comment.created", actions)
        self.assertTrue(any("cancel" in a for a in actions))
        self.assertEqual(tl["task_id"], tid)

    def test_timeline_missing_task(self):
        self.assertEqual(self.client.get(f"/api/v1/tasks/{MISSING_TASK}/timeline", headers=self.a["h"]).status_code, 404)


if __name__ == "__main__":
    unittest.main()
