"""W12: /api/v1/auth/session-state always returns 200 and reports whether an access or
refresh cookie verifies by signature+expiry, so cross-origin boots can probe without 401s."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.security import create_access_token, generate_refresh_token  # noqa: E402

UID = "00000000-0000-0000-0000-00000000b001"
TID = "00000000-0000-0000-0000-00000000b002"


class TestSessionState(unittest.TestCase):
    def setUp(self) -> None:
        self.c = TestClient(app)
        self.c.cookies.clear()

    def test_no_cookies_is_200_false(self) -> None:
        r = self.c.get("/api/v1/auth/session-state")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["data"], {"authenticated": False})

    def test_garbage_cookies_are_200_false(self) -> None:
        self.c.cookies.set("ai_access_token", "not-a-token")
        self.c.cookies.set("ai_refresh_token", "r1.bad.sig")
        r = self.c.get("/api/v1/auth/session-state")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["data"], {"authenticated": False})

    def test_valid_access_cookie_is_true(self) -> None:
        token = create_access_token({"sub": UID, "tenant_id": TID, "ver": 0})
        self.c.cookies.set("ai_access_token", token)
        r = self.c.get("/api/v1/auth/session-state")
        self.assertEqual(r.json()["data"], {"authenticated": True})

    def test_expired_access_with_live_refresh_is_true(self) -> None:
        expired_access = create_access_token({"sub": UID, "tenant_id": TID, "ver": 0}, ttl_seconds=-60)
        refresh = generate_refresh_token(user_id=UID, tenant_id=TID)
        self.c.cookies.set("ai_access_token", expired_access)
        self.c.cookies.set("ai_refresh_token", refresh)
        r = self.c.get("/api/v1/auth/session-state")
        self.assertEqual(r.json()["data"], {"authenticated": True})

    def test_expired_tokens_are_false(self) -> None:
        expired_access = create_access_token({"sub": UID, "tenant_id": TID, "ver": 0}, ttl_seconds=-60)
        expired_refresh = generate_refresh_token(user_id=UID, tenant_id=TID, ttl_seconds=-60)
        self.c.cookies.set("ai_access_token", expired_access)
        self.c.cookies.set("ai_refresh_token", expired_refresh)
        r = self.c.get("/api/v1/auth/session-state")
        self.assertEqual(r.json()["data"], {"authenticated": False})


if __name__ == "__main__":
    unittest.main()
