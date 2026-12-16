"""M8 relevance measurement: pure maths and the endpoint (per user, tenant scoped, advice only)."""
from __future__ import annotations

import os
import unittest
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from _sessions_common import login, make_db, register

DB_FILE, DB_URL = make_db()
from fastapi.testclient import TestClient  # noqa: E402
from app.db import db_session, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.notification_relevance import compute_relevance  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

NOW = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)


def row(t, age_h, read_after_min=None):
    c = NOW - timedelta(hours=age_h)
    return {"notification_type": t, "created_at": c.isoformat(), "read_at": None if read_after_min is None else (c + timedelta(minutes=read_after_min)).isoformat()}


class TestMaths(unittest.TestCase):
    def test_counts_rate_and_median(self) -> None:
        r = compute_relevance([row("task", 48, 2), row("task", 48, 10), row("task", 48), row("task", 1)], NOW)[0]
        self.assertEqual((r["sent"], r["read"], r["ignored"], r["pending"]), (4, 2, 1, 1))
        self.assertEqual(r["read_rate"], 0.667)
        self.assertEqual(r["median_minutes_to_read"], 6.0)
        self.assertFalse(r["suggest_mute"])

    def test_young_unread_is_pending_not_ignored(self) -> None:
        r = compute_relevance([row("a", 23)], NOW)[0]
        self.assertEqual((r["ignored"], r["pending"], r["read_rate"]), (0, 1, None))

    def test_mute_advice_needs_enough_settled_and_low_rate(self) -> None:
        few = compute_relevance([row("a", 48) for _ in range(9)], NOW)[0]
        self.assertFalse(few["suggest_mute"])
        many = compute_relevance([row("a", 48) for _ in range(19)] + [row("a", 48, 1)], NOW)[0]
        self.assertEqual(many["read_rate"], 0.05)
        self.assertTrue(many["suggest_mute"])
        healthy = compute_relevance([row("a", 48) for _ in range(5)] + [row("a", 48, 1) for _ in range(5)], NOW)[0]
        self.assertFalse(healthy["suggest_mute"])

    def test_empty_and_bad_rows(self) -> None:
        self.assertEqual(compute_relevance([], NOW), [])
        self.assertEqual(compute_relevance([{"notification_type": "x", "created_at": "garbage", "read_at": None}], NOW), [])


class TestEndpoint(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(DB_URL)
        cls.c = TestClient(app, raise_server_exceptions=False)
        cls.ea, cls.eb = register(cls.c, "m8ra"), register(cls.c, "m8rb")
        cls.a, cls.b = login(app, cls.ea)["h"], login(app, cls.eb)["h"]

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old
        if os.path.exists(DB_FILE):
            os.remove(DB_FILE)

    def _ids(self, email):
        with db_session() as conn:
            u = conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
            t = conn.execute("SELECT tenant_id FROM tenant_memberships WHERE user_id = ?", (u["id"],)).fetchone()
        return str(t["tenant_id"]), str(u["id"])

    def _add(self, email, typ, age_h, read):
        tid, uid = self._ids(email)
        created = datetime.now(timezone.utc) - timedelta(hours=age_h)
        with db_session(tenant_id=tid) as conn:
            conn.execute(
                "INSERT INTO notifications (id, tenant_id, user_id, notification_type, title, body, payload, read_at, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (str(uuid4()), tid, uid, typ, "t", "", "{}", (created + timedelta(minutes=5)).isoformat() if read else None, created.isoformat()),
            )

    def test_requires_auth(self) -> None:
        self.assertEqual(self.c.get("/api/v1/notifications/relevance").status_code, 401)

    def test_per_user_window_and_validation(self) -> None:
        self._add(self.ea, "task", 48, True)
        self._add(self.ea, "task", 48, False)
        self._add(self.ea, "task", 24 * 60, True)  # older than the 30 day window
        items = self.c.get("/api/v1/notifications/relevance", headers=self.a).json()["data"]["items"]
        self.assertEqual(len(items), 1)
        self.assertEqual((items[0]["type"], items[0]["sent"], items[0]["read"], items[0]["ignored"]), ("task", 2, 1, 1))
        self.assertEqual(self.c.get("/api/v1/notifications/relevance", headers=self.b).json()["data"]["items"], [])
        wide = self.c.get("/api/v1/notifications/relevance?days=365", headers=self.a).json()["data"]["items"]
        self.assertEqual(wide[0]["sent"], 3)
        self.assertEqual(self.c.get("/api/v1/notifications/relevance?days=0", headers=self.a).status_code, 422)


if __name__ == "__main__":
    unittest.main()
