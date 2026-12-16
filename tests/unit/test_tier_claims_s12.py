"""S12: access_tier is in the session claims and in GET /me; the DB stays the source of truth."""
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
_TEST_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import get_connection, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import auth_rate_limiter  # noqa: E402
from app.security import create_access_token, decode_access_token  # noqa: E402

_PW = "Strong-Tier-Claims-2026!"


class TestTierClaims(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        auth_rate_limiter.reset()
        r = cls.client.post(
            "/api/v1/auth/register",
            json={"email": "tier12@example.test", "password": _PW, "display_name": "T", "tenant_name": "T WS", "tenant_slug": "tier12-ws"},
        )
        assert r.status_code == 201, r.text

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        if cls._old is not None:
            os.environ["DATABASE_URL"] = cls._old
        else:
            os.environ.pop("DATABASE_URL", None)
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _login(self) -> dict:
        r = self.client.post("/api/v1/auth/session", json={"email": "tier12@example.test", "password": _PW})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["data"]

    def _set_tier(self, tier: str) -> None:
        c = get_connection()
        c.execute("UPDATE users SET access_tier = ? WHERE email = 'tier12@example.test'", (tier,))
        c.commit()
        c.close()

    def _me(self, token: str):
        return self.client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})

    def test_login_claim_and_me_field(self):
        self._set_tier("chat_user")
        d = self._login()
        self.assertEqual(decode_access_token(d["access_token"])["tier"], "chat_user")
        me = self._me(d["access_token"])
        self.assertEqual(me.status_code, 200, me.text)
        self.assertEqual(me.json()["data"]["access_tier"], "chat_user")

    def test_refresh_carries_current_tier(self):
        self._set_tier("subscriber")
        d = self._login()
        r = self.client.post("/api/v1/auth/refresh", json={"refresh_token": d["refresh_token"]})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(decode_access_token(r.json()["data"]["access_token"])["tier"], "subscriber")
        self._set_tier("chat_user")

    def test_old_token_without_claim_resolves_tier_from_db(self):
        self._set_tier("subscriber")
        d = self._login()
        claims = decode_access_token(d["access_token"])
        old = create_access_token({k: claims[k] for k in ("sub", "tenant_id", "role", "ver")})
        self.assertNotIn("tier", decode_access_token(old))
        me = self._me(old)
        self.assertEqual(me.status_code, 200, me.text)
        self.assertEqual(me.json()["data"]["access_tier"], "subscriber")
        self._set_tier("chat_user")

    def test_stale_claim_does_not_override_db(self):
        d = self._login()  # claim says chat_user
        self._set_tier("subscriber")
        self.assertEqual(self._me(d["access_token"]).json()["data"]["access_tier"], "subscriber")
        self._set_tier("chat_user")


if __name__ == "__main__":
    unittest.main()
