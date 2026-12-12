"""S25 soft-delete + retention sweep, W24 pin/unpin."""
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


class TestConvPinRetention(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = {k: os.environ.get(k) for k in ("DATABASE_URL", "A30_LOCKDOWN_ALLOWED_EMAILS")}
        os.environ["DATABASE_URL"] = _DB_URL
        os.environ["A30_LOCKDOWN_ALLOWED_EMAILS"] = "s25owner@example.test"
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        register(cls.client, "s25owner")
        cls.sess = login(app, "s25owner@example.test")
        me = cls.client.get("/api/v1/me", headers=cls.sess["h"]).json()["data"]
        cls.tid = me["active_tenant_id"]
        cls.uid = me["user"]["id"]
        with db_session() as conn:
            conn.set_user_context(cls.uid)
            conn.execute("UPDATE users SET access_tier = 'super_admin' WHERE id = ?", (cls.uid,))
        with db_session() as conn:
            conn.set_user_context(cls.uid)
            conn.set_tenant_context(cls.tid)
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

    def test_01_pin_and_unpin(self) -> None:
        r = self.client.post(f"/api/v1/conversations/{self.cid}/pin", headers=self.sess["h"], json={"pinned": True})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["data"]["pinned"])
        with db_session() as conn:
            conn.set_tenant_context(self.tid)
            self.assertEqual(int(conn.execute("SELECT pinned FROM conversations WHERE id = ?", (self.cid,)).fetchone()["pinned"]), 1)
        items = self.client.get("/api/v1/conversations", headers=self.sess["h"]).json()["data"]["items"]
        self.assertTrue(any(int(c.get("pinned") or 0) == 1 for c in items if c["id"] == self.cid))
        r = self.client.post(f"/api/v1/conversations/{self.cid}/pin", headers=self.sess["h"], json={"pinned": False})
        self.assertFalse(r.json()["data"]["pinned"])

    def test_02_pin_unknown_404_and_bad_id_400(self) -> None:
        r = self.client.post("/api/v1/conversations/00000000-0000-0000-0000-000000000000/pin", headers=self.sess["h"], json={"pinned": True})
        self.assertEqual(r.status_code, 404)
        r = self.client.post("/api/v1/conversations/not-a-uuid/pin", headers=self.sess["h"], json={"pinned": True})
        self.assertEqual(r.status_code, 400)

    def test_03_soft_delete_hides_conversation_but_keeps_rows(self) -> None:
        r = self.client.request("DELETE", f"/api/v1/conversations/{self.cid}", headers=self.sess["h"])
        self.assertEqual(r.status_code, 200, r.text)
        ids = [c["id"] for c in self.client.get("/api/v1/conversations", headers=self.sess["h"]).json()["data"]["items"]]
        self.assertNotIn(self.cid, ids)
        self.assertEqual(self.client.get(f"/api/v1/conversations/{self.cid}/messages", headers=self.sess["h"]).status_code, 404)
        self.assertEqual(self.client.post(f"/api/v1/conversations/{self.cid}/pin", headers=self.sess["h"], json={"pinned": True}).status_code, 404)
        with db_session() as conn:
            conn.set_tenant_context(self.tid)
            row = conn.execute("SELECT deleted_at FROM conversations WHERE id = ?", (self.cid,)).fetchone()
        self.assertIsNotNone(row, "rows must survive a soft delete")
        self.assertTrue(row["deleted_at"])

    def test_04_sweep_dry_run_counts_but_keeps(self) -> None:
        old = (datetime.now(timezone.utc) - timedelta(days=40)).isoformat().replace("+00:00", "Z")
        with db_session() as conn:
            conn.set_tenant_context(self.tid)
            conn.execute("UPDATE conversations SET deleted_at = ? WHERE id = ?", (old, self.cid))
        report = sweep_soft_deleted_conversations(dry_run=True)
        self.assertTrue(report["dry_run"])
        self.assertGreaterEqual(report["purged"], 1)
        with db_session() as conn:
            conn.set_tenant_context(self.tid)
            self.assertIsNotNone(conn.execute("SELECT id FROM conversations WHERE id = ?", (self.cid,)).fetchone())

    def test_05_sweep_purges_old_and_keeps_recent(self) -> None:
        recent = utc_now()
        old = (datetime.now(timezone.utc) - timedelta(days=40)).isoformat().replace("+00:00", "Z")
        with db_session() as conn:
            conn.set_user_context(self.uid)
            conn.set_tenant_context(self.tid)
            proj = conn.execute("SELECT id FROM projects WHERE tenant_id = ? LIMIT 1", (self.tid,)).fetchone()["id"]
            conn.execute(
                "INSERT INTO conversations (id, tenant_id, project_id, title, created_by, created_at, updated_at, deleted_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                ("11111111-2222-3333-4444-555555555555", self.tid, proj, "recent del", self.uid, recent, recent, recent),
            )
            conn.execute("UPDATE conversations SET deleted_at = ? WHERE id = ?", (old, self.cid))
        report = sweep_soft_deleted_conversations(dry_run=False)
        self.assertGreaterEqual(report["purged"], 1)
        with db_session() as conn:
            conn.set_tenant_context(self.tid)
            self.assertIsNone(conn.execute("SELECT id FROM conversations WHERE id = ?", (self.cid,)).fetchone(), "old soft-deleted purged")
            self.assertIsNotNone(conn.execute("SELECT id FROM conversations WHERE id = ?", ("11111111-2222-3333-4444-555555555555",)).fetchone(), "inside retention window kept")

    def test_06_owner_endpoint_gate(self) -> None:
        r = TestClient(app, raise_server_exceptions=False).post("/api/v1/admin/retention/sweep")
        self.assertIn(r.status_code, (401, 403))
        r = self.client.post("/api/v1/admin/retention/sweep?dry_run=true", headers=self.sess["h"])
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["data"]["dry_run"])


if __name__ == "__main__":
    unittest.main()
