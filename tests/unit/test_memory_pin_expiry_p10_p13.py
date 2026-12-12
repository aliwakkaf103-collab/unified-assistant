"""P10 pin (always in chat context, capped) and P13 expiry (future date, expired memory never recalled)."""
from __future__ import annotations

import os
import unittest
from datetime import datetime, timedelta, timezone

from _sessions_common import PW, login, make_db, register

DB_FILE, DB_URL = make_db()
from fastapi.testclient import TestClient  # noqa: E402
from app.db import db_session, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402
from app.services.knowledge import recall_memories  # noqa: E402

ITEMS = "/api/v1/memory/items"


class TestPinExpiry(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        cls._old_pin = os.environ.get("MEMORY_PIN_LIMIT")
        os.environ["DATABASE_URL"] = DB_URL
        os.environ["MEMORY_PIN_LIMIT"] = "2"
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.email = register(cls.client, "p10a")
        cls.h = login(app, cls.email)["h"]
        with db_session() as conn:
            u = conn.execute("SELECT id FROM users WHERE email = ?", (cls.email,)).fetchone()
            cls.tid = str(conn.execute("SELECT tenant_id FROM tenant_memberships WHERE user_id = ?", (u["id"],)).fetchone()["tenant_id"])

    @classmethod
    def tearDownClass(cls) -> None:
        for k, v in (("DATABASE_URL", cls._old), ("MEMORY_PIN_LIMIT", cls._old_pin)):
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        if os.path.exists(DB_FILE):
            os.remove(DB_FILE)

    def _active(self, subject: str, content: str) -> str:
        r = self.client.post(ITEMS, headers=self.h, json={"subject": subject, "memory_type": "semantic", "content": content, "source": "test"})
        self.assertIn(r.status_code, (200, 201), r.text)
        iid = r.json()["data"]["id"]
        a = self.client.post(f"{ITEMS}/{iid}/approve", headers=self.h, json={"decision": "active"})
        self.assertEqual(a.status_code, 200, a.text)
        return iid

    def _patch(self, iid, **body):
        return self.client.patch(f"{ITEMS}/{iid}", headers=self.h, json=body)

    def test_pin_is_capped_and_unpin_frees_a_slot(self) -> None:
        a, b, c = (self._active(f"pincap{i}", f"pin cap item {i} zzqq") for i in range(3))
        self.assertTrue(self._patch(a, pinned=True).json()["data"]["pinned"])
        self.assertEqual(self._patch(b, pinned=True).status_code, 200)
        r = self._patch(c, pinned=True)
        self.assertEqual(r.status_code, 409, r.text)
        self.assertEqual(self._patch(a, pinned=False).status_code, 200)
        self.assertEqual(self._patch(c, pinned=True).status_code, 200)
        self._patch(b, pinned=False)
        self._patch(c, pinned=False)

    def test_candidate_cannot_be_pinned(self) -> None:
        r = self.client.post(ITEMS, headers=self.h, json={"subject": "cand", "memory_type": "semantic", "content": "ephemeral candidate", "source": "test", "confidence": 0.1})
        iid = r.json()["data"]["id"]
        st = r.json()["data"].get("status")
        if st == "active":
            self.skipTest("auto-promoted")
        self.assertEqual(self._patch(iid, pinned=True).status_code, 400)

    def test_pinned_is_always_in_recall_even_for_unrelated_query(self) -> None:
        pid = self._active("pinrecall", "Ali prefers short answers in Arabic")
        self._patch(pid, pinned=True)
        with db_session(tenant_id=self.tid) as conn:
            hits = recall_memories(conn, tenant_id=self.tid, query="completely unrelated weather question", limit=5)
        self.assertIn(pid, [h["id"] for h in hits])
        first = next(h for h in hits if h["id"] == pid)
        self.assertTrue(first["pinned"])
        self.assertEqual(len([h for h in hits if h["id"] == pid]), 1)
        self._patch(pid, pinned=False)
        with db_session(tenant_id=self.tid) as conn:
            hits = recall_memories(conn, tenant_id=self.tid, query="completely unrelated weather question", limit=5)
        self.assertNotIn(pid, [h["id"] for h in hits])

    def test_expiry_validation(self) -> None:
        iid = self._active("expval", "expiry validation item")
        past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        self.assertEqual(self._patch(iid, expires_at=past).status_code, 422)
        self.assertEqual(self._patch(iid, expires_at="not-a-date").status_code, 422)
        fut = (datetime.now(timezone.utc) + timedelta(days=30)).date().isoformat()
        r = self._patch(iid, expires_at=fut)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["data"]["expires_at"].startswith(fut))
        r2 = self._patch(iid, clear_expiry=True)
        self.assertIsNone(r2.json()["data"]["expires_at"])
        self.assertEqual(self._patch(iid).status_code, 422)  # no field at all

    def test_expired_memory_is_never_recalled_or_pinned_into_context(self) -> None:
        iid = self._active("expired", "uniqueexpiredtoken stays secret")
        self._patch(iid, pinned=True)
        with db_session(tenant_id=self.tid) as conn:
            conn.execute("UPDATE memory_items SET expires_at = ? WHERE id = ?", ((datetime.now(timezone.utc) - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ"), iid))
        with db_session(tenant_id=self.tid) as conn:
            hits = recall_memories(conn, tenant_id=self.tid, query="uniqueexpiredtoken", limit=5)
        self.assertNotIn(iid, [h["id"] for h in hits])
        self._patch(iid, pinned=False)


if __name__ == "__main__":
    unittest.main()
