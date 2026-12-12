"""B7 pass 2: token type confusion, forged tokens, refresh rotation and logout invalidation."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import sys
import tempfile
import time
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
_ENV = ("DATABASE_URL", "APP_ENV", "A30_LOCKDOWN")

from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter, login_email_limiter  # noqa: E402
from app.security import create_access_token, decode_access_token, decode_refresh_token, settings  # noqa: E402

PW = "Strong-Orchid-Token-2026!"
EMAIL = "tokens@example.test"


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _forge(header: dict, payload: dict, secret: str | None) -> str:
    h, b = _b64(json.dumps(header).encode()), _b64(json.dumps(payload).encode())
    sig = hmac.new(secret.encode(), f"{h}.{b}".encode(), hashlib.sha256).digest() if secret is not None else b""
    return f"{h}.{b}.{_b64(sig)}"


class TestTokenConfusion(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._saved = {k: os.environ.get(k) for k in _ENV}
        os.environ["DATABASE_URL"] = _DB_URL
        os.environ["APP_ENV"] = "development"
        os.environ["A30_LOCKDOWN"] = "false"
        init_db(_DB_URL)

    @classmethod
    def tearDownClass(cls) -> None:
        for k, v in cls._saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def setUp(self) -> None:
        for lim in (api_rate_limiter, auth_rate_limiter, login_email_limiter):
            lim.reset()
        self.client = TestClient(app, raise_server_exceptions=False)
        self.client.post("/api/v1/auth/register", json={"email": EMAIL, "password": PW, "display_name": "T", "tenant_name": "Tok WS", "tenant_slug": "tok-ws"})
        res = self.client.post("/api/v1/auth/session", json={"email": EMAIL, "password": PW})
        self.assertEqual(res.status_code, 200, res.text)
        self.data = res.json()["data"]

    def _get(self, token: str):
        with TestClient(app, raise_server_exceptions=False) as anon:
            return anon.get("/api/v1/projects", headers={"Authorization": f"Bearer {token}"})

    def test_refresh_token_is_not_an_access_token(self):
        self.assertEqual(self._get(self.data["access_token"]).status_code, 200)
        self.assertIsNone(decode_access_token(self.data["refresh_token"]))
        self.assertEqual(self._get(self.data["refresh_token"]).status_code, 401)

    def test_access_token_is_not_a_refresh_token(self):
        self.assertIsNone(decode_refresh_token(self.data["access_token"]))
        with TestClient(app, raise_server_exceptions=False) as anon:
            r = anon.post("/api/v1/auth/refresh", json={"refresh_token": self.data["access_token"]})
        self.assertEqual(r.status_code, 401)

    def test_forged_tokens_are_rejected(self):
        now = int(time.time())
        claims = {"sub": self.data["user_id"], "tenant_id": self.data["tenant_id"], "ver": 0, "exp": now + 600}
        good_secret = os.getenv("APP_SECRET_KEY", settings.secret_key)
        forged = {
            "alg none, empty signature": _forge({"alg": "none", "typ": "JWT"}, claims, None),
            "wrong secret": _forge({"alg": "HS256", "typ": "JWT"}, claims, "not-the-secret"),
            "HS512 header with HS256 signature": _forge({"alg": "HS512", "typ": "JWT"}, claims, good_secret),
            "expired": _forge({"alg": "HS256", "typ": "JWT"}, {**claims, "exp": now - 5}, good_secret),
        }
        for name, tok in forged.items():
            self.assertEqual(self._get(tok).status_code, 401, name)
        # sanity: the same claims signed correctly DO work, so the rejections above are about the forgery
        self.assertEqual(self._get(_forge({"alg": "HS256", "typ": "JWT"}, claims, good_secret)).status_code, 200)

    def test_tampered_payload_is_rejected(self):
        h, b, s = self.data["access_token"].split(".")
        payload = json.loads(base64.urlsafe_b64decode(b + "=" * (-len(b) % 4)))
        payload["tenant_id"] = "00000000-0000-0000-0000-000000000000"
        self.assertEqual(self._get(f"{h}.{_b64(json.dumps(payload).encode())}.{s}").status_code, 401)

    def test_logout_revokes_refresh_and_reuse_kills_family(self):
        rt = self.data["refresh_token"]
        with TestClient(app, raise_server_exceptions=False) as c:
            rotated = c.post("/api/v1/auth/refresh", json={"refresh_token": rt})
            self.assertEqual(rotated.status_code, 200, rotated.text)
            new_rt = rotated.json()["data"]["refresh_token"]
            self.assertNotEqual(new_rt, rt)
            # replaying the old token is reuse: rejected, and the whole family is revoked
            self.assertEqual(c.post("/api/v1/auth/refresh", json={"refresh_token": rt}).status_code, 401)
            self.assertEqual(c.post("/api/v1/auth/refresh", json={"refresh_token": new_rt}).status_code, 401)

    def test_logout_then_refresh_fails(self):
        rt = self.data["refresh_token"]
        with TestClient(app, raise_server_exceptions=False) as c:
            self.assertEqual(c.post("/api/v1/auth/logout", json={"refresh_token": rt}).status_code, 200)
            self.assertEqual(c.post("/api/v1/auth/refresh", json={"refresh_token": rt}).status_code, 401)
            self.assertEqual(self._get(rt).status_code, 401)

    def test_create_access_token_round_trip_still_works(self):
        tok = create_access_token({"sub": "u", "tenant_id": "t"})
        self.assertEqual(decode_access_token(tok)["sub"], "u")


if __name__ == "__main__":
    unittest.main()
