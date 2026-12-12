from __future__ import annotations

import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_FILE.name}"
os.environ["APP_ENV"] = "development"

from fastapi.testclient import TestClient  # noqa: E402
from app.config import Settings, validate_security_config  # noqa: E402
from app.db import db_session, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.security import create_access_token, hash_password, needs_rehash, verify_password  # noqa: E402


class TestSecurityHardeningP12(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db(os.environ["DATABASE_URL"])
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls) -> None:
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def test_01_fail_closed_secret_and_cors_in_production(self) -> None:
        with patch.dict(
            os.environ,
            {
                "APP_ENV": "production",
                "APP_SECRET_KEY": "dev-secret-change-in-production",
                "CORS_ALLOWED_ORIGINS": "https://app.example.com",
                "DATABASE_URL": "postgresql://u:p@db:5432/ai",
            },
        ):
            with self.assertRaises(RuntimeError):
                validate_security_config(Settings())

        with patch.dict(
            os.environ,
            {
                "APP_ENV": "production",
                "APP_SECRET_KEY": "a" * 48,
                "CORS_ALLOWED_ORIGINS": "*",
                "DATABASE_URL": "postgresql://u:p@db:5432/ai",
            },
        ):
            with self.assertRaises(RuntimeError):
                validate_security_config(Settings())

    def test_02_legacy_pbkdf2_password_transparently_upgrades_on_login(self) -> None:
        salt_hex = os.urandom(16).hex()
        dk = hashlib.pbkdf2_hmac("sha256", b"Acme123!", bytes.fromhex(salt_hex), 100_000)
        legacy_hash = f"pbkdf2_sha256${salt_hex}${dk.hex()}"
        self.assertTrue(verify_password("Acme123!", legacy_hash))
        self.assertTrue(needs_rehash(legacy_hash))

        with db_session() as conn:
            conn.execute("UPDATE users SET password_hash = ? WHERE email = ?", (legacy_hash, "user@acme.local"))

        res = self.client.post("/api/v1/auth/session", json={"email": "user@acme.local", "password": "Acme123!"})
        self.assertEqual(res.status_code, 200)

        with db_session() as conn:
            row = conn.execute("SELECT password_hash FROM users WHERE email = ?", ("user@acme.local",)).fetchone()
            self.assertFalse(row["password_hash"].startswith("pbkdf2_sha256$"))
            self.assertTrue(verify_password("Acme123!", row["password_hash"]))

    def test_03_cookie_auth_csrf_refresh_rotation_reuse_detection_and_logout(self) -> None:
        c = TestClient(app)
        login_res = c.post("/api/v1/auth/session", json={"email": "owner@ai-platform.local", "password": "Admin123!"})
        self.assertEqual(login_res.status_code, 200)
        self.assertIn("ai_access_token", login_res.cookies)
        self.assertIn("ai_refresh_token", login_res.cookies)
        self.assertIn("ai_csrf_token", login_res.cookies)
        first_refresh = login_res.json()["data"]["refresh_token"]
        csrf_token = login_res.json()["data"]["csrf_token"]

        # Mutating cookie request without CSRF header -> 403
        no_csrf = c.post("/api/v1/projects", json={"key": "no-csrf-proj", "name": "Fail", "description": ""})
        self.assertEqual(no_csrf.status_code, 403)
        self.assertEqual(no_csrf.json()["error"]["code"], "CSRF_FAILED")

        # Mutating cookie request WITH CSRF header -> 201
        with_csrf = c.post(
            "/api/v1/projects",
            json={"key": "csrf-ok-proj", "name": "Pass", "description": ""},
            headers={"X-CSRF-Token": csrf_token},
        )
        self.assertEqual(with_csrf.status_code, 201)

        # Refresh token rotation
        rot = c.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": csrf_token})
        self.assertEqual(rot.status_code, 200)
        second_refresh = rot.json()["data"]["refresh_token"]
        new_csrf = rot.json()["data"]["csrf_token"]
        self.assertNotEqual(first_refresh, second_refresh)

        # Reuse detection: presenting old refresh token revokes entire family
        reuse = c.post("/api/v1/auth/refresh", json={"refresh_token": first_refresh})
        self.assertEqual(reuse.status_code, 401)
        second_after_reuse = c.post("/api/v1/auth/refresh", json={"refresh_token": second_refresh})
        self.assertEqual(second_after_reuse.status_code, 401)

        # Fresh login + logout revokes session
        login2 = c.post("/api/v1/auth/session", json={"email": "owner@ai-platform.local", "password": "Admin123!"})
        self.assertEqual(login2.status_code, 200)
        csrf2 = login2.json()["data"]["csrf_token"]
        refresh2 = login2.json()["data"]["refresh_token"]
        out = c.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf2})
        self.assertEqual(out.status_code, 200)
        after_logout = c.post("/api/v1/auth/refresh", json={"refresh_token": refresh2})
        self.assertEqual(after_logout.status_code, 401)

    def test_04_expired_access_token_rejected(self) -> None:
        expired = create_access_token({"sub": "u1", "tenant_id": "t1", "role": "owner"}, ttl_seconds=-10)
        res = self.client.get("/api/v1/me", headers={"Authorization": f"Bearer {expired}"})
        self.assertEqual(res.status_code, 401)

    def test_05_web_app_has_no_localstorage_or_default_credentials(self) -> None:
        web_src = (ROOT_DIR / "apps" / "web" / "src" / "App.tsx").read_text(encoding="utf-8")
        client_src = (ROOT_DIR / "apps" / "web" / "src" / "api" / "client.ts").read_text(encoding="utf-8")
        self.assertNotIn("ai_token", web_src)
        self.assertNotIn("Admin123!", web_src)
        self.assertNotIn("owner@ai-platform.local", web_src)
        self.assertIn("X-CSRF-Token", client_src)
        self.assertIn('credentials: "include"', client_src)


if __name__ == "__main__":
    unittest.main()
