"""S05: GET /auth/sessions lists my active sessions, marks the current one, hides revoked and other users' sessions."""
from __future__ import annotations

import os
import unittest

from _sessions_common import PW, login, make_db, register, with_cookie

DB_FILE, DB_URL = make_db()
from fastapi.testclient import TestClient  # noqa: E402
from app.db import db_session, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

URL = "/api/v1/auth/sessions"


class TestSessionList(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.ea = register(cls.client, "s05a")
        cls.eb = register(cls.client, "s05b")

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old
        if os.path.exists(DB_FILE):
            os.remove(DB_FILE)

    def test_requires_auth(self) -> None:
        self.assertEqual(self.client.get(URL).status_code, 401)

    def test_lists_own_sessions_and_marks_current(self) -> None:
        s1, s2 = login(app, self.ea), login(app, self.ea)
        r = self.client.get(URL, headers=with_cookie(s2))
        self.assertEqual(r.status_code, 200, r.text)
        items = r.json()["data"]["items"]
        self.assertGreaterEqual(len(items), 2)
        self.assertEqual(sum(1 for i in items if i["current"]), 1)
        for i in items:
            self.assertTrue(i["created_at"] and i["last_used_at"])
            self.assertNotIn("token_hash", i)
        # Without the refresh cookie nothing is marked current.
        r2 = self.client.get(URL, headers=s1["h"])
        self.assertFalse(any(i["current"] for i in r2.json()["data"]["items"]))

    def test_other_user_not_visible(self) -> None:
        sa = login(app, self.ea)
        sb = login(app, self.eb)
        ids_a = {i["id"] for i in self.client.get(URL, headers=sa["h"]).json()["data"]["items"]}
        ids_b = {i["id"] for i in self.client.get(URL, headers=sb["h"]).json()["data"]["items"]}
        self.assertFalse(ids_a & ids_b)

    def test_revoked_session_hidden(self) -> None:
        s = login(app, self.ea)
        self.client.post("/api/v1/auth/logout", json={"refresh_token": s["refresh"]})
        other = login(app, self.ea)
        cur = {i["id"] for i in self.client.get(URL, headers=with_cookie(other)).json()["data"]["items"] if i["current"]}
        self.assertEqual(len(cur), 1)
        with db_session() as conn:
            fam = conn.execute("SELECT family_id FROM refresh_tokens WHERE revoked_at IS NOT NULL ORDER BY created_at DESC LIMIT 1").fetchone()
        ids = {i["id"] for i in self.client.get(URL, headers=other["h"]).json()["data"]["items"]}
        self.assertNotIn(str(fam["family_id"]), ids)


if __name__ == "__main__":
    unittest.main()
