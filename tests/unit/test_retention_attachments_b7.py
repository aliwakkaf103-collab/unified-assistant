"""Retention sweep also removes chat image blobs that only the purged conversation used."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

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
from app.services.conversation_retention import sweep_soft_deleted_conversations  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _sessions_common import PW, login, register  # noqa: E402


class TestRetentionAttachments(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = {k: os.environ.get(k) for k in ("DATABASE_URL", "A30_LOCKDOWN_ALLOWED_EMAILS")}
        os.environ["DATABASE_URL"] = _DB_URL
        os.environ["A30_LOCKDOWN_ALLOWED_EMAILS"] = "attowner@example.test"
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        register(cls.client, "attowner")
        cls.sess = login(app, "attowner@example.test")
        me = cls.client.get("/api/v1/me", headers=cls.sess["h"]).json()["data"]
        cls.tid = me["active_tenant_id"]
        cls.uid = me["user"]["id"]
        with db_session() as conn:
            conn.set_user_context(cls.uid)
            conn.execute("UPDATE users SET access_tier = 'super_admin' WHERE id = ?", (cls.uid,))
        with db_session(tenant_id=cls.tid) as conn:
            conn.set_user_context(cls.uid)
            cls.pid = str(conn.execute("SELECT id FROM projects WHERE tenant_id = ? LIMIT 1", (cls.tid,)).fetchone()["id"])
        r = cls.client.post("/api/v1/conversations", headers=cls.sess["h"], json={"title": "s25 chat", "project_id": cls.pid})
        assert r.status_code == 201, r.text
        cls.cid = r.json()["data"]["id"]

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        for k, v in cls._old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _conv(self, conn, cid, deleted_at):
        now = utc_now()
        conn.execute(
            "INSERT INTO conversations (id, tenant_id, project_id, title, created_by, created_at, updated_at, deleted_at) VALUES (?, ?, ?, 't', ?, ?, ?, ?)",
            (cid, self.tid, self.pid, self.uid, now, now, deleted_at),
        )

    def _att(self, conn, aid):
        conn.execute(
            "INSERT INTO chat_attachments (id, tenant_id, user_id, filename, mime_type, size_bytes, data_base64, created_at) VALUES (?, ?, ?, 'a.png', 'image/png', 3, 'QUJD', ?)",
            (aid, self.tid, self.uid, utc_now()),
        )

    def _msg(self, conn, mid, cid, atts):
        import json
        conn.execute(
            "INSERT INTO messages (id, tenant_id, conversation_id, sequence_no, sender_type, sender_id, content, attachments, created_at) VALUES (?, ?, ?, 1, 'user', ?, 'x', ?, ?)",
            (mid, self.tid, cid, self.uid, json.dumps([{"type": "image", "attachment_id": a} for a in atts]), utc_now()),
        )

    def test_sweep_removes_only_unshared_image_blobs(self) -> None:
        old = (datetime.now(timezone.utc) - timedelta(days=40)).isoformat().replace("+00:00", "Z")
        dead, live = "aaaaaaaa-0000-4000-8000-000000000001", "aaaaaaaa-0000-4000-8000-000000000002"
        own, shared = "bbbbbbbb-0000-4000-8000-000000000001", "bbbbbbbb-0000-4000-8000-000000000002"
        with db_session(tenant_id=self.tid) as conn:
            conn.set_user_context(self.uid)
            self._conv(conn, dead, old)
            self._conv(conn, live, None)
            self._att(conn, own)
            self._att(conn, shared)
            self._msg(conn, "cccccccc-0000-4000-8000-000000000001", dead, [own, shared])
            self._msg(conn, "cccccccc-0000-4000-8000-000000000002", live, [shared])
        dry = sweep_soft_deleted_conversations(dry_run=True)
        self.assertEqual(dry.get("attachments_purged", 0), 0)
        report = sweep_soft_deleted_conversations(dry_run=False)
        self.assertEqual(report["attachments_purged"], 1)
        with db_session() as conn:
            conn.set_tenant_context(self.tid)
            self.assertIsNone(conn.execute("SELECT id FROM chat_attachments WHERE id = ?", (own,)).fetchone())
            self.assertIsNotNone(conn.execute("SELECT id FROM chat_attachments WHERE id = ?", (shared,)).fetchone(), "still used by a live message")


if __name__ == "__main__":
    unittest.main()
