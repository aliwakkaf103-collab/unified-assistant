"""Notifications: list is per user and newest first, capped at 50; a user cannot read-mark another user's notification (same tenant or other tenant); id validation; auth."""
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

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import db_session, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

_PW = "Strong-B6-Password-2026!"


def _register(client: TestClient, slug: str) -> dict[str, str]:
    email = f"{slug}@example.test"
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": _PW, "display_name": slug, "tenant_name": f"{slug} WS", "tenant_slug": f"{slug}-ws"},
    )
    assert reg.status_code == 201, reg.text
    login = TestClient(app, raise_server_exceptions=False).post("/api/v1/auth/session", json={"email": email, "password": _PW})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['data']['access_token']}"}


class ApiCase(unittest.TestCase):
    SLUGS: tuple[str, ...] = ("alpha", "beta")

    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.hdrs = [_register(cls.client, s) for s in cls.SLUGS]
        cls.a = cls.hdrs[0]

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

    def req(self, method: str, path: str, hdrs=None, **kw):
        # cookie-less client so the bearer header alone decides identity
        c = TestClient(app, raise_server_exceptions=False)
        return c.request(method, path, headers=hdrs if hdrs is not None else self.a, **kw)
from uuid import uuid4  # noqa: E402


class TestNotifications(ApiCase):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        me = [cls.req(cls, "GET", "/api/v1/me", hdrs=h).json()["data"] for h in cls.hdrs]
        cls.uid = [m["user"]["id"] for m in me]
        cls.tid = [m["active_tenant_id"] for m in me]

    def _add(self, tenant: str, user: str, created: str, title: str = "t") -> str:
        nid = str(uuid4())
        with db_session(tenant_id=tenant) as conn:
            conn.execute(
                "INSERT INTO notifications (id, tenant_id, user_id, notification_type, title, body, payload, created_at) VALUES (?, ?, ?, 'info', ?, '', '{}', ?)",
                (nid, tenant, user, title, created),
            )
        return nid

    def test_list_is_newest_first_capped_at_50_and_only_own(self) -> None:
        for i in range(52):
            self._add(self.tid[0], self.uid[0], f"2026-02-01T00:{i:02d}:00Z", f"n{i}")
        other_user_same_tenant = self._add(self.tid[0], self.uid[1], "2026-03-01T00:00:00Z", "not-mine")
        items = self.req("GET", "/api/v1/notifications").json()["data"]["items"]
        self.assertEqual(len(items), 50)
        created = [i["created_at"] for i in items]
        self.assertEqual(created, sorted(created, reverse=True))
        self.assertNotIn(other_user_same_tenant, {i["id"] for i in items})
        self.assertEqual(items[0]["title"], "n51")
        b_items = self.req("GET", "/api/v1/notifications", hdrs=self.hdrs[1]).json()["data"]["items"]
        self.assertTrue(all(i["user_id"] == self.uid[1] and i["tenant_id"] == self.tid[1] for i in b_items))
        self.assertNotIn("n51", {i["title"] for i in b_items})

    def test_cannot_mark_someone_elses_notification_read(self) -> None:
        theirs_same_tenant = self._add(self.tid[0], self.uid[1], "2026-04-01T00:00:00Z")
        theirs_own_tenant = self._add(self.tid[1], self.uid[1], "2026-04-01T00:00:00Z")
        for nid in (theirs_same_tenant, theirs_own_tenant):
            r = self.req("POST", f"/api/v1/notifications/{nid}/read")
            self.assertEqual(r.status_code, 404, r.text)
        with db_session(tenant_id=self.tid[0]) as conn:
            row = conn.execute("SELECT read_at FROM notifications WHERE id = ?", (theirs_same_tenant,)).fetchone()
        self.assertIsNone(row["read_at"])
        # the owner of the notification can
        self.assertEqual(self.req("POST", f"/api/v1/notifications/{theirs_own_tenant}/read", hdrs=self.hdrs[1]).status_code, 200)

    def test_read_sets_timestamp_and_unknown_or_bad_ids(self) -> None:
        nid = self._add(self.tid[0], self.uid[0], "2026-05-01T00:00:00Z")
        r = self.req("POST", f"/api/v1/notifications/{nid}/read")
        self.assertEqual(r.status_code, 200, r.text)
        listed = {i["id"]: i for i in self.req("GET", "/api/v1/notifications").json()["data"]["items"]}
        self.assertEqual(listed[nid]["read_at"], r.json()["data"]["read_at"])
        self.assertEqual(self.req("POST", f"/api/v1/notifications/{uuid4()}/read").status_code, 404)
        self.assertEqual(self.req("POST", "/api/v1/notifications/nope/read").status_code, 400)

    def test_unauthenticated(self) -> None:
        c = TestClient(app, raise_server_exceptions=False)
        self.assertEqual(c.get("/api/v1/notifications").status_code, 401)
        self.assertEqual(c.post(f"/api/v1/notifications/{uuid4()}/read").status_code, 401)


if __name__ == "__main__":
    unittest.main()
