"""S04: POST /auth/password/change verifies the current password, applies the password policy,
revokes every other session and keeps the calling one."""
from __future__ import annotations

import os
import unittest

from _sessions_common import PW, login, make_db, register, with_cookie

DB_FILE, DB_URL = make_db()
from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402
from app import sessions_api  # noqa: E402

URL = "/api/v1/auth/password/change"
NEW = "Another-Strong-W5-Pass-9917!"


class TestPasswordChange(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old
        if os.path.exists(DB_FILE):
            os.remove(DB_FILE)

    def setUp(self) -> None:
        sessions_api._change_limiter._buckets.clear()

    def test_requires_auth(self) -> None:
        self.assertEqual(TestClient(app, raise_server_exceptions=False).post(URL, json={"current_password": PW, "new_password": NEW}).status_code, 401)

    def test_wrong_current_password(self) -> None:
        e = register(self.client, "s04w")
        s = login(app, e)
        r = self.client.post(URL, json={"current_password": "nope-nope-nope", "new_password": NEW}, headers=s["h"])
        self.assertEqual(r.status_code, 403, r.text)
        self.assertEqual(login(app, e)["h"] is not None, True)  # old password still works

    def test_weak_or_same_password_rejected(self) -> None:
        e = register(self.client, "s04p")
        s = login(app, e)
        for bad in (PW, "password123", e.split("@")[0] + "12345"):
            r = self.client.post(URL, json={"current_password": PW, "new_password": bad}, headers=s["h"])
            self.assertEqual(r.status_code, 422, (bad, r.text))

    def test_change_revokes_others_keeps_current(self) -> None:
        e = register(self.client, "s04c")
        cur, other = login(app, e), login(app, e)
        r = self.client.post(URL, json={"current_password": PW, "new_password": NEW}, headers=with_cookie(cur))
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()["data"]
        self.assertTrue(d["kept_current_session"])
        self.assertGreaterEqual(d["revoked_sessions"], 1)
        # other session dead (access and refresh)
        self.assertEqual(self.client.get("/api/v1/me", headers=other["h"]).status_code, 401)
        self.assertEqual(self.client.post("/api/v1/auth/refresh", json={"refresh_token": other["refresh"]}).status_code, 401)
        # current session: new access token works, refresh still works, old access token does not
        self.assertEqual(self.client.get("/api/v1/me", headers={"Authorization": f"Bearer {d['access_token']}"}).status_code, 200)
        self.assertEqual(self.client.get("/api/v1/me", headers=cur["h"]).status_code, 401)
        self.assertEqual(self.client.post("/api/v1/auth/refresh", json={"refresh_token": cur["refresh"]}).status_code, 200)
        # new password works, old does not
        login(app, e, NEW)
        bad = TestClient(app, raise_server_exceptions=False).post("/api/v1/auth/session", json={"email": e, "password": PW})
        self.assertEqual(bad.status_code, 401)

    def test_unknown_current_session_revokes_all(self) -> None:
        e = register(self.client, "s04u")
        a, b = login(app, e), login(app, e)
        r = self.client.post(URL, json={"current_password": PW, "new_password": NEW}, headers=a["h"])
        self.assertEqual(r.status_code, 200, r.text)
        self.assertFalse(r.json()["data"]["kept_current_session"])
        self.assertNotIn("access_token", r.json()["data"])
        for s in (a, b):
            self.assertEqual(self.client.post("/api/v1/auth/refresh", json={"refresh_token": s["refresh"]}).status_code, 401)

    def test_attempts_are_limited(self) -> None:
        e = register(self.client, "s04l")
        s = login(app, e)
        codes = [self.client.post(URL, json={"current_password": "wrong-wrong-1", "new_password": NEW}, headers=s["h"]).status_code for _ in range(11)]
        self.assertEqual(codes[:10], [403] * 10)
        self.assertEqual(codes[10], 429)


if __name__ == "__main__":
    unittest.main()
