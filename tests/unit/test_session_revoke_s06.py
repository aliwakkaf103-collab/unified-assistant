"""S06: DELETE /auth/sessions/{id} revokes only my own session; foreign/unknown/bad ids are 404/400."""
from __future__ import annotations

import os
import unittest
from uuid import uuid4

from _sessions_common import login, make_db, register, with_cookie

DB_FILE, DB_URL = make_db()
from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

URL = "/api/v1/auth/sessions"


class TestSessionRevoke(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.ea = register(cls.client, "s06a")
        cls.eb = register(cls.client, "s06b")

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old
        if os.path.exists(DB_FILE):
            os.remove(DB_FILE)

    def _items(self, s):
        return self.client.get(URL, headers=with_cookie(s)).json()["data"]["items"]

    def test_revoke_other_session_kills_its_refresh(self) -> None:
        keep, victim = login(app, self.ea), login(app, self.ea)
        vid = next(i["id"] for i in self._items(victim) if i["current"])
        r = self.client.delete(f"{URL}/{vid}", headers=with_cookie(keep))
        self.assertEqual(r.status_code, 200, r.text)
        self.assertFalse(r.json()["data"]["was_current"])
        self.assertNotIn(vid, {i["id"] for i in self._items(keep)})
        rr = self.client.post("/api/v1/auth/refresh", json={"refresh_token": victim["refresh"]})
        self.assertEqual(rr.status_code, 401, rr.text)
        # the kept session still refreshes
        self.assertEqual(self.client.post("/api/v1/auth/refresh", json={"refresh_token": keep["refresh"]}).status_code, 200)

    def test_revoked_session_bearer_access_token_window_documented(self) -> None:
        """B133 finding: S06 kills the victim's refresh token, but its Bearer access
        token keeps working until expiry (<= ACCESS_TOKEN_TTL_SECONDS, default 900s),
        because S06 does not bump users.token_version (a bump would also kill the
        revoking session). Same window exists on the cookie path. This test pins the
        current behavior: if S06 is changed to invalidate access tokens immediately
        (token_version bump or per-family binding), flip the first assertion to 401.
        S07 logout-all and S04 password change DO kill Bearer access tokens at once
        (token_version bump; covered in test_logout_all_s07.py)."""
        keep, victim = login(app, self.ea), login(app, self.ea)
        vid = next(i["id"] for i in self._items(victim) if i["current"])
        r = self.client.delete(f"{URL}/{vid}", headers=with_cookie(keep))
        self.assertEqual(r.status_code, 200, r.text)
        # Bearer fallback token of the revoked session: still accepted within the TTL window.
        self.assertEqual(self.client.get("/api/v1/me", headers={"Authorization": f"Bearer {victim['access']}"}).status_code, 200)
        # ...but it cannot be renewed: the refresh token is dead, so the window is bounded.
        self.assertEqual(self.client.post("/api/v1/auth/refresh", json={"refresh_token": victim["refresh"]}).status_code, 401)

    def test_second_revoke_is_404(self) -> None:
        s, t = login(app, self.ea), login(app, self.ea)
        tid = next(i["id"] for i in self._items(t) if i["current"])
        self.assertEqual(self.client.delete(f"{URL}/{tid}", headers=s["h"]).status_code, 200)
        self.assertEqual(self.client.delete(f"{URL}/{tid}", headers=s["h"]).status_code, 404)

    def test_cannot_revoke_foreign_session(self) -> None:
        a, b = login(app, self.ea), login(app, self.eb)
        bid = next(i["id"] for i in self._items(b) if i["current"])
        self.assertEqual(self.client.delete(f"{URL}/{bid}", headers=a["h"]).status_code, 404)
        self.assertIn(bid, {i["id"] for i in self._items(b)})

    def test_bad_and_unknown_ids(self) -> None:
        a = login(app, self.ea)
        self.assertEqual(self.client.delete(f"{URL}/not-a-uuid", headers=a["h"]).status_code, 400)
        self.assertEqual(self.client.delete(f"{URL}/{uuid4()}", headers=a["h"]).status_code, 404)
        self.assertEqual(self.client.delete(f"{URL}/{uuid4()}").status_code, 401)


if __name__ == "__main__":
    unittest.main()
