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

from fastapi.testclient import TestClient  # noqa: E402
from app.db import db_session, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.services.crypto_vault import decrypt_secret, encrypt_secret  # noqa: E402


class TestOAuthIntegrationsP7(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db(os.environ["DATABASE_URL"])
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls) -> None:
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _login(self) -> dict[str, str]:
        res = self.client.post("/api/v1/auth/session", json={"email": "owner@ai-platform.local", "password": "Admin123!"})
        return {"Authorization": f"Bearer {res.json()['data']['access_token']}"}

    def test_01_pkce_state_redirect_allowlist_and_scope_validation(self) -> None:
        hdrs = self._login()

        # Disallowed redirect URI -> 400
        bad_redir = self.client.post(
            "/api/v1/integrations/connect",
            json={"provider": "google", "redirect_uri": "https://evil.com/steal", "scopes": ["openid"]},
            headers=hdrs,
        )
        self.assertEqual(bad_redir.status_code, 400)

        # Disallowed scope -> 400
        bad_scope = self.client.post(
            "/api/v1/integrations/connect",
            json={"provider": "google", "redirect_uri": "http://localhost:5173/oauth/callback", "scopes": ["https://mail.google.com/"]},
            headers=hdrs,
        )
        self.assertEqual(bad_scope.status_code, 400)

        # The offline draft rehearsal must not quietly acquire a real compose
        # grant through this generic OAuth entry point.
        compose_only = self.client.post(
            "/api/v1/integrations/connect",
            json={"provider":"google", "redirect_uri":"http://localhost:5173/oauth/callback",
                  "scopes":["https://www.googleapis.com/auth/gmail.compose"]},
            headers=hdrs,
        )
        self.assertEqual(compose_only.status_code,400)
        self.assertNotIn("authorization_url",compose_only.text)

        # Valid Google PKCE authorization URL
        ok = self.client.post(
            "/api/v1/integrations/connect",
            json={"provider": "google", "redirect_uri": "http://localhost:5173/oauth/callback", "scopes": ["openid", "email"]},
            headers=hdrs,
        )
        self.assertEqual(ok.status_code, 200)
        url = ok.json()["data"]["authorization_url"]
        self.assertIn("code_challenge_method=S256", url)
        self.assertIn("response_type=code", url)

    def test_02_encrypted_vault_callback_state_replay_and_revoke(self) -> None:
        ct = encrypt_secret("ya29.super-secret-token")
        self.assertNotIn("ya29.super-secret-token", ct)
        self.assertEqual(decrypt_secret(ct), "ya29.super-secret-token")

        hdrs = self._login()
        conn_res = self.client.post(
            "/api/v1/integrations/connect",
            json={"provider": "microsoft", "redirect_uri": "http://localhost:5173/oauth/callback", "scopes": ["openid", "User.Read"]},
            headers=hdrs,
        )
        state = conn_res.json()["data"]["state"]

        with patch.dict(os.environ, {"MICROSOFT_OAUTH_CLIENT_ID": "ms-cid", "MICROSOFT_OAUTH_CLIENT_SECRET": "ms-csec"}):
            with patch("providers.oauth.StandardOAuth2Adapter.exchange_code", return_value={"access_token": "ms_access_123", "refresh_token": "ms_refresh_456"}):
                cb = self.client.post(
                    "/api/v1/integrations/callback",
                    json={"provider": "microsoft", "state": state, "code": "auth_code_xyz", "redirect_uri": "http://localhost:5173/oauth/callback"},
                    headers=hdrs,
                )
                self.assertEqual(cb.status_code, 200)
                cid = cb.json()["data"]["connection_id"]

                # Replaying same state must be rejected with 401
                replay = self.client.post(
                    "/api/v1/integrations/callback",
                    json={"provider": "microsoft", "state": state, "code": "auth_code_xyz", "redirect_uri": "http://localhost:5173/oauth/callback"},
                    headers=hdrs,
                )
                self.assertEqual(replay.status_code, 401)

        # Verify token is encrypted at rest in oauth_tokens
        with db_session() as conn:
            tok = conn.execute("SELECT access_token_enc, refresh_token_enc FROM oauth_tokens WHERE connection_id = ?", (cid,)).fetchone()
            self.assertNotEqual(tok["access_token_enc"], "ms_access_123")
            self.assertEqual(decrypt_secret(tok["access_token_enc"]), "ms_access_123")

        # Revoke integration
        rev = self.client.post(f"/api/v1/integrations/{cid}/revoke", headers=hdrs)
        self.assertEqual(rev.status_code, 200)
        self.assertEqual(rev.json()["data"]["status"], "revoked")


if __name__ == "__main__":
    unittest.main()
