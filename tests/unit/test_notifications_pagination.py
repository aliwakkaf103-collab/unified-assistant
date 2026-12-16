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
_TEST_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import auth_rate_limiter  # noqa: E402

_PW = "Strong-Chat-Password-2026!"


class ApiCase(unittest.TestCase):
    SLUG = "b5"

    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        auth_rate_limiter.reset()
        email = f"{cls.SLUG}@example.test"
        reg = cls.client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": _PW, "display_name": "B5", "tenant_name": "B5 WS", "tenant_slug": f"{cls.SLUG}-ws"},
        )
        assert reg.status_code == 201, reg.text
        login = cls.client.post("/api/v1/auth/session", json={"email": email, "password": _PW})
        assert login.status_code == 200, login.text
        cls.headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        if cls._old_db_url is not None:
            os.environ["DATABASE_URL"] = cls._old_db_url
        else:
            os.environ.pop("DATABASE_URL", None)
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)
from app.db import db_session  # noqa: E402


def seed_notifications(case, n, read_ids=()):
    me = case.client.get("/api/v1/me", headers=case.headers).json()["data"]
    uid = me["user"]["id"] if "user" in me else me["id"]
    tid = me["memberships"][0]["tenant_id"]
    ids = [str(uuid4()) for _ in range(n)]
    with db_session(tenant_id=tid) as conn:
        for i in range(n):
            conn.execute(
                "INSERT INTO notifications (id, tenant_id, user_id, notification_type, title, body, payload, read_at, created_at) VALUES (?, ?, ?, 'info', ?, '', '{}', ?, ?)",
                (ids[i], tid, uid, f"t{i}", "2026-01-01T00:00:00Z" if i in read_ids else None, f"2026-01-01T00:00:{i:02d}.000000Z"),
            )
    return ids


class TestNotificationsPagination(ApiCase):
    SLUG = "notifpage"

    def test_walk_all_pages(self) -> None:
        seed_notifications(self, 7)
        seen, url = [], "/api/v1/notifications?limit=3"
        for _ in range(10):
            d = self.client.get(url, headers=self.headers).json()["data"]
            seen += [n["id"] for n in d["items"]]
            if not d["next_cursor"]:
                break
            url = f"/api/v1/notifications?limit=3&cursor={d['next_cursor']}"
        self.assertEqual(len(seen), 7)
        self.assertEqual(len(set(seen)), 7)

    def _me_ids(self):
        me = self.client.get("/api/v1/me", headers=self.headers).json()["data"]
        uid = me["user"]["id"] if "user" in me else me["id"]
        return uid, me["memberships"][0]["tenant_id"]

    def _clear(self, uid: str, tid: str) -> None:
        with db_session(tenant_id=tid) as conn:
            conn.execute("DELETE FROM notifications WHERE tenant_id = ? AND user_id = ?", (tid, uid))

    def test_tied_timestamps_not_skipped(self) -> None:
        # Rows sharing created_at must survive pagination: the composite cursor
        # tie-breaks on id instead of skipping the rest of the tied batch.
        uid, tid = self._me_ids()
        ids = [str(uuid4()) for _ in range(5)]
        same_ts = "2026-01-01T00:00:00.000000Z"
        self._clear(uid, tid)
        try:
            with db_session(tenant_id=tid) as conn:
                for i, nid in enumerate(ids):
                    conn.execute(
                        "INSERT INTO notifications (id, tenant_id, user_id, notification_type, title, body, payload, read_at, created_at) VALUES (?, ?, ?, 'info', ?, '', '{}', NULL, ?)",
                        (nid, tid, uid, f"tie{i}", same_ts),
                    )
            seen, url = [], "/api/v1/notifications?limit=2"
            for _ in range(10):
                d = self.client.get(url, headers=self.headers).json()["data"]
                seen += [n["id"] for n in d["items"]]
                if not d["next_cursor"]:
                    break
                url = f"/api/v1/notifications?limit=2&cursor={d['next_cursor']}"
            self.assertEqual(sorted(seen), sorted(ids))
        finally:
            self._clear(uid, tid)

    def test_next_cursor_is_url_safe(self) -> None:
        # Front 3's canonical form is base64url: no '+', '/', '=' in the emitted cursor.
        uid, tid = self._me_ids()
        try:
            seed_notifications(self, 3)
            d = self.client.get("/api/v1/notifications?limit=2", headers=self.headers).json()["data"]
            self.assertIsNotNone(d["next_cursor"])
            for ch in ("+", "/", "="):
                self.assertNotIn(ch, d["next_cursor"])
        finally:
            self._clear(uid, tid)

    def test_legacy_bare_ts_cursor_accepted(self) -> None:
        # Clients holding a pre-fix bare-ts cursor (Z form) must keep paging.
        uid, tid = self._me_ids()
        try:
            seed_notifications(self, 4)
            d = self.client.get(
                "/api/v1/notifications?limit=50&cursor=2026-01-01T00:00:02.000000Z",
                headers=self.headers,
            ).json()["data"]
            got = {n["title"] for n in d["items"]}
            self.assertIn("t0", got)
            self.assertIn("t1", got)
            self.assertNotIn("t2", got)
            self.assertNotIn("t3", got)
        finally:
            self._clear(uid, tid)

    def test_legacy_raw_composite_cursor_accepted(self) -> None:
        # The legacy raw "<ts>|<id>" form Front 3's decoder documents must work here too.
        uid, tid = self._me_ids()
        try:
            seed_notifications(self, 4)
            # Page 1 without cursor to learn the boundary row (t3 is newest).
            d1 = self.client.get("/api/v1/notifications?limit=1", headers=self.headers).json()["data"]
            self.assertEqual(d1["items"][0]["title"], "t3")
            boundary = d1["items"][0]
            raw = f"{boundary['created_at']}|{boundary['id']}"
            d2 = self.client.get(
                f"/api/v1/notifications?limit=50&cursor={raw}",
                headers=self.headers,
            ).json()["data"]
            got = {n["title"] for n in d2["items"]}
            self.assertEqual(got, {"t0", "t1", "t2"})
        finally:
            self._clear(uid, tid)

    def test_default_returns_all_small_set_and_limit_validated(self) -> None:
        d = self.client.get("/api/v1/notifications", headers=self.headers).json()["data"]
        self.assertIsNone(d["next_cursor"])
        self.assertEqual(self.client.get("/api/v1/notifications?limit=0", headers=self.headers).status_code, 422)


if __name__ == "__main__":
    unittest.main()
