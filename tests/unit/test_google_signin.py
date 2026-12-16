from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_FILE.name}"
os.environ["APP_ENV"] = "development"
os.environ["A30_LOCKDOWN"] = "false"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.config import settings  # noqa: E402
from app.services.google_signin import challenge_for, issue_state  # noqa: E402

GOOGLE_ENV = {
    "GOOGLE_SIGNIN_CLIENT_ID": "test-client-id.apps.googleusercontent.com",
    "GOOGLE_SIGNIN_CLIENT_SECRET": "test-secret",
    "GOOGLE_SIGNIN_REDIRECT_URI": "https://app.example.test/auth/google/callback",
}

OWNER_EMAIL = "owner@ai-platform.local"
NONCE = "test-browser-nonce"
CN = challenge_for(NONCE)


class TestGoogleSignIn(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db(os.environ["DATABASE_URL"])
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls) -> None:
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def test_01_not_configured_returns_501(self) -> None:
        with patch.dict(os.environ, {}, clear=False):
            for key in GOOGLE_ENV:
                os.environ.pop(key, None)
            res = self.client.get(f"/api/v1/auth/google/start?cn={CN}")
            self.assertEqual(res.status_code, 501)
            self.assertEqual(res.json()["error"]["code"], "GOOGLE_SIGNIN_NOT_CONFIGURED")

    def test_02_start_returns_authorization_url(self) -> None:
        with patch.dict(os.environ, GOOGLE_ENV):
            res = self.client.get(f"/api/v1/auth/google/start?cn={CN}")
            self.assertEqual(res.status_code, 200)
            data = res.json()["data"]
            self.assertIn("accounts.google.com", data["authorization_url"])
            self.assertIn("openid", data["authorization_url"])
            self.assertNotIn("gmail", data["authorization_url"])  # identity scopes only
            self.assertTrue(data["state"])

    def test_03_bad_state_rejected(self) -> None:
        with patch.dict(os.environ, GOOGLE_ENV):
            res = self.client.post("/api/v1/auth/google/callback", json={"code": "x", "state": "bogus.state.sig"})
            self.assertEqual(res.status_code, 401)

    def test_04_full_flow_links_and_logs_in(self) -> None:
        with patch.dict(os.environ, GOOGLE_ENV):
            start = self.client.get(f"/api/v1/auth/google/start?cn={CN}").json()["data"]
            state = start["state"]

            def fake_post(url, fields):
                self.assertEqual(fields["code"], "google-auth-code")
                return {"id_token": "header.payload.sig", "access_token": "ya29.fake"}

            def fake_get(url):
                return {
                    "aud": GOOGLE_ENV["GOOGLE_SIGNIN_CLIENT_ID"],
                    "sub": "google-sub-123",
                    "email": OWNER_EMAIL,
                    "email_verified": "true",
                    "exp": "9999999999",
                    "name": "Owner",
                }

            with patch("app.services.google_signin._http_post_form", side_effect=fake_post), patch(
                "app.services.google_signin._http_get_json", side_effect=fake_get
            ):
                # Patch where the endpoint module imported the callables is not
                # needed: the service module calls its own defaults through
                # exchange_code/verify_id_token parameters, so patch at source.
                res = self.client.post(
                    "/api/v1/auth/google/callback", json={"code": "google-auth-code", "state": state, "nonce": NONCE}
                )
            self.assertEqual(res.status_code, 200, res.text)
            data = res.json()["data"]
            self.assertTrue(data["access_token"])
            self.assertEqual(data["role"], "owner")

    def test_05_second_login_uses_linked_identity(self) -> None:
        with patch.dict(os.environ, GOOGLE_ENV):
            state = issue_state(settings.secret_key, CN)  # sign with the app's configured secret, not ambient env

            def fake_post(url, fields):
                return {"id_token": "header.payload.sig"}

            def fake_get(url):
                return {
                    "aud": GOOGLE_ENV["GOOGLE_SIGNIN_CLIENT_ID"],
                    "sub": "google-sub-123",
                    "email": OWNER_EMAIL,
                    "email_verified": "true",
                    "exp": "9999999999",
                }

            with patch("app.services.google_signin._http_post_form", side_effect=fake_post), patch(
                "app.services.google_signin._http_get_json", side_effect=fake_get
            ):
                res = self.client.post(
                    "/api/v1/auth/google/callback", json={"code": "google-auth-code-2", "state": state, "nonce": NONCE}
                )
            self.assertEqual(res.status_code, 200, res.text)

    def test_06_unknown_google_account_cannot_enter(self) -> None:
        with patch.dict(os.environ, GOOGLE_ENV):
            state = issue_state(settings.secret_key, CN)  # sign with the app's configured secret, not ambient env

            def fake_post(url, fields):
                return {"id_token": "header.payload.sig"}

            def fake_get(url):
                return {
                    "aud": GOOGLE_ENV["GOOGLE_SIGNIN_CLIENT_ID"],
                    "sub": "google-sub-stranger",
                    "email": "stranger@example.test",
                    "email_verified": "true",
                    "exp": "9999999999",
                }

            with patch("app.services.google_signin._http_post_form", side_effect=fake_post), patch(
                "app.services.google_signin._http_get_json", side_effect=fake_get
            ):
                res = self.client.post(
                    "/api/v1/auth/google/callback", json={"code": "google-auth-code-3", "state": state, "nonce": NONCE}
                )
            self.assertEqual(res.status_code, 403)
            self.assertEqual(res.json()["error"]["code"], "REGISTRATION_CLOSED")


if __name__ == "__main__":
    unittest.main()
