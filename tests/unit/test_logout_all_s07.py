"""S07: POST /auth/logout-all revokes every refresh family and every access token of the caller only."""
from __future__ import annotations

import os
import unittest

from _sessions_common import login, make_db, register

DB_FILE, DB_URL = make_db()
from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

URL = "/api/v1/auth/logout-all"


class TestLogoutAll(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.ea = register(cls.client, "s07a")
        cls.eb = register(cls.client, "s07b")

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old
        if os.path.exists(DB_FILE):
            os.remove(DB_FILE)

    def test_requires_auth(self) -> None:
        self.assertEqual(self.client.post(URL).status_code, 401)

    def test_revokes_all_sessions_and_tokens_of_caller_only(self) -> None:
        a1, a2, b = login(app, self.ea), login(app, self.ea), login(app, self.eb)
        r = self.client.post(URL, headers=a1["h"])
        self.assertEqual(r.status_code, 200, r.text)
        self.assertGreaterEqual(r.json()["data"]["revoked_tokens"], 2)
        for s in (a1, a2):
            self.assertEqual(self.client.get("/api/v1/me", headers=s["h"]).status_code, 401)
            self.assertEqual(self.client.post("/api/v1/auth/refresh", json={"refresh_token": s["refresh"]}).status_code, 401)
        # the other user is untouched
        self.assertEqual(self.client.get("/api/v1/me", headers=b["h"]).status_code, 200)
        self.assertEqual(self.client.post("/api/v1/auth/refresh", json={"refresh_token": b["refresh"]}).status_code, 200)
        # can sign in again
        again = login(app, self.ea)
        self.assertEqual(self.client.get("/api/v1/me", headers=again["h"]).status_code, 200)

    def test_cookies_cleared(self) -> None:
        s = login(app, self.eb)
        r = self.client.post(URL, headers=s["h"])
        self.assertEqual(r.status_code, 200)
        self.assertIn("ai_refresh_token", r.headers.get("set-cookie", ""))


if __name__ == "__main__":
    unittest.main()
