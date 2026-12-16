"""Android app hand-off for Sign in with Google (M2): the state remembers the app started it.

The web app keeps a secret nonce and sends only sha256(nonce) as cn to /start. cn rides inside the
signed state; the GET callback copies it onto the one-time ticket; the ticket (or the direct POST
callback) is redeemed only with the matching nonce. No cookies are involved.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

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
from app.services.google_signin import (  # noqa: E402
    challenge_for,
    is_valid_challenge,
    issue_state,
    nonce_matches,
    parse_state_full,
    parse_state,
    verify_state,
)

GOOGLE_ENV = {
    "GOOGLE_SIGNIN_CLIENT_ID": "test-client-id.apps.googleusercontent.com",
    "GOOGLE_SIGNIN_CLIENT_SECRET": "test-secret",
    "GOOGLE_SIGNIN_REDIRECT_URI": "https://api.example.test/api/v1/auth/google/callback",
    "A30_WEB_URL": "https://web.example.test",
}
SECRET = os.environ.get("APP_SECRET_KEY", "dev-secret-change-in-production")
OWNER_EMAIL = "owner@ai-platform.local"
NONCE = "victim-browser-nonce"
CN = challenge_for(NONCE)
ATTACKER_NONCE = "attacker-browser-nonce"


def fake_post(url, fields):
    return {"id_token": "header.payload.sig"}


def fake_get(url):
    return {
        "aud": GOOGLE_ENV["GOOGLE_SIGNIN_CLIENT_ID"],
        "sub": "google-sub-nonce-test",
        "email": OWNER_EMAIL,
        "email_verified": "true",
        "exp": "9999999999",
        "name": "Owner",
    }


def fail_if_exchanged(url, fields):
    raise AssertionError("Google code exchange must not run for a state without a valid challenge")


class TestAppHandoff(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db(os.environ["DATABASE_URL"])
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls) -> None:
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def test_state_app_flag_roundtrip_and_tamper(self) -> None:
        web = issue_state(SECRET, CN)
        app_state = issue_state(SECRET, CN, app=True)
        self.assertEqual(parse_state_full(web, SECRET), (CN, False))
        self.assertEqual(parse_state_full(app_state, SECRET), (CN, True))
        self.assertEqual(parse_state(app_state, SECRET), CN)
        nonce, exp, cn_field, sig = app_state.split(".")
        # Dropping the app marker (or adding one) breaks the signature.
        self.assertIsNone(parse_state_full(".".join([nonce, exp, CN, sig]), SECRET))
        w_nonce, w_exp, _c, w_sig = web.split(".")
        self.assertIsNone(parse_state_full(".".join([w_nonce, w_exp, CN + "_a", w_sig]), SECRET))
        self.assertIsNone(parse_state_full(issue_state(SECRET, None, app=True) + "x", SECRET))

    def _redirect(self, state: str, **extra):
        with patch("app.services.google_signin._http_post_form", side_effect=fake_post), patch(
            "app.services.google_signin._http_get_json", side_effect=fake_get
        ):
            return self.client.get("/api/v1/auth/google/callback", params={"code": "c", "state": state, **extra}, follow_redirects=False)

    def test_app_flow_redirects_to_app_scheme_and_ticket_redeems(self) -> None:
        with patch.dict(os.environ, GOOGLE_ENV):
            start = self.client.get(f"/api/v1/auth/google/start?cn={CN}&app=1").json()["data"]
            res = self._redirect(start["state"])
            self.assertEqual(res.status_code, 302)
            loc = urlparse(res.headers["location"])
            self.assertEqual((loc.scheme, loc.netloc, loc.path), ("a30app", "auth", "/google"))
            ticket = parse_qs(loc.query)["gt"][0]
            ex = self.client.post("/api/v1/auth/google/exchange", json={"ticket": ticket, "nonce": NONCE})
            self.assertEqual(ex.status_code, 200, ex.text)

    def test_app_flow_errors_also_go_to_app_scheme(self) -> None:
        with patch.dict(os.environ, GOOGLE_ENV):
            start = self.client.get(f"/api/v1/auth/google/start?cn={CN}&app=1").json()["data"]
            res = self.client.get("/api/v1/auth/google/callback", params={"error": "access_denied", "state": start["state"]}, follow_redirects=False)
            self.assertTrue(res.headers["location"].startswith("a30app://auth/google?"))
            self.assertEqual(parse_qs(urlparse(res.headers["location"]).query)["google_error"], ["cancelled"])

    def test_web_flow_still_redirects_to_web_url(self) -> None:
        with patch.dict(os.environ, GOOGLE_ENV):
            start = self.client.get(f"/api/v1/auth/google/start?cn={CN}").json()["data"]
            res = self._redirect(start["state"])
            self.assertTrue(res.headers["location"].startswith("https://web.example.test/?gt="))


if __name__ == "__main__":
    unittest.main()
