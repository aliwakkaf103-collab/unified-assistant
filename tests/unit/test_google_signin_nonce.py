"""Cookie-free login-CSRF binding for Sign in with Google (PKCE-style nonce).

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


class TestStateHelpers(unittest.TestCase):
    def test_challenge_roundtrip_and_validation(self) -> None:
        self.assertTrue(is_valid_challenge(CN))
        self.assertFalse(is_valid_challenge(None))
        self.assertFalse(is_valid_challenge("abc"))
        self.assertFalse(is_valid_challenge("G" * 64))
        self.assertTrue(nonce_matches(NONCE, CN))
        self.assertFalse(nonce_matches(ATTACKER_NONCE, CN))
        self.assertFalse(nonce_matches(None, CN))
        self.assertFalse(nonce_matches(NONCE, "-"))

    def test_state_carries_challenge_and_is_tamper_proof(self) -> None:
        state = issue_state(SECRET, CN)
        self.assertEqual(parse_state(state, SECRET), CN)
        self.assertTrue(verify_state(state, SECRET))
        nonce, exp, _cn, sig = state.split(".")
        swapped = ".".join([nonce, exp, challenge_for(ATTACKER_NONCE), sig])
        self.assertIsNone(parse_state(swapped, SECRET))
        self.assertIsNone(parse_state(state, "another-secret"))
        self.assertIsNone(parse_state("a.b.c", SECRET))

    def test_state_without_challenge_is_unbound(self) -> None:
        self.assertEqual(parse_state(issue_state(SECRET), SECRET), "-")


class TestGoogleNonceFlow(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db(os.environ["DATABASE_URL"])
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls) -> None:
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _start(self, cn: str | None = CN):
        suffix = f"?cn={cn}" if cn is not None else ""
        return self.client.get(f"/api/v1/auth/google/start{suffix}")

    def _callback_ticket(self, state: str) -> str:
        with patch("app.services.google_signin._http_post_form", side_effect=fake_post), patch(
            "app.services.google_signin._http_get_json", side_effect=fake_get
        ):
            res = self.client.get("/api/v1/auth/google/callback", params={"code": "c", "state": state}, follow_redirects=False)
        self.assertEqual(res.status_code, 302, res.text)
        return parse_qs(urlparse(res.headers["location"]).query)["gt"][0]

    def test_01_start_requires_valid_challenge_and_sets_no_cookie(self) -> None:
        with patch.dict(os.environ, GOOGLE_ENV):
            for bad in (None, "short", "Z" * 64):
                self.assertEqual(self._start(bad).status_code, 400, bad)
            ok = self._start()
            self.assertEqual(ok.status_code, 200)
            self.assertNotIn("set-cookie", ok.headers)
            self.assertEqual(parse_state(ok.json()["data"]["state"], SECRET), CN)

    def test_02_valid_flow_ticket_redeemed_with_matching_nonce(self) -> None:
        with patch.dict(os.environ, GOOGLE_ENV):
            ticket = self._callback_ticket(self._start().json()["data"]["state"])
            ex = self.client.post("/api/v1/auth/google/exchange", json={"ticket": ticket, "nonce": NONCE})
            self.assertEqual(ex.status_code, 200, ex.text)
            self.assertTrue(ex.json()["data"]["access_token"])

    def test_03_login_csrf_attacker_ticket_cannot_be_redeemed_by_victim(self) -> None:
        with patch.dict(os.environ, GOOGLE_ENV):
            # Attacker starts sign-in with THEIR nonce and tricks the victim into finishing the callback.
            attacker_state = self._start(challenge_for(ATTACKER_NONCE)).json()["data"]["state"]
            ticket = self._callback_ticket(attacker_state)
            # The victim's browser holds a different nonce, or none.
            for nonce in (NONCE, None):
                body = {"ticket": ticket} if nonce is None else {"ticket": ticket, "nonce": nonce}
                self.assertEqual(self.client.post("/api/v1/auth/google/exchange", json=body).status_code, 401)
            # The failed attempt burned the ticket, so even the attacker's own nonce no longer works.
            late = self.client.post("/api/v1/auth/google/exchange", json={"ticket": ticket, "nonce": ATTACKER_NONCE})
            self.assertEqual(late.status_code, 401)

    def test_04_get_callback_rejects_state_without_challenge(self) -> None:
        with patch.dict(os.environ, GOOGLE_ENV):
            unbound = issue_state(SECRET)
            with patch("app.services.google_signin._http_post_form", side_effect=fail_if_exchanged):
                res = self.client.get("/api/v1/auth/google/callback", params={"code": "c", "state": unbound}, follow_redirects=False)
            self.assertEqual(res.status_code, 302)
            self.assertIn("google_error=state", res.headers["location"])

    def test_05_post_callback_requires_matching_nonce_before_exchange(self) -> None:
        with patch.dict(os.environ, GOOGLE_ENV):
            state = self._start().json()["data"]["state"]
            with patch("app.services.google_signin._http_post_form", side_effect=fail_if_exchanged):
                for body in (
                    {"code": "c", "state": state},
                    {"code": "c", "state": state, "nonce": ATTACKER_NONCE},
                    {"code": "c", "state": issue_state(SECRET), "nonce": NONCE},
                ):
                    self.assertEqual(self.client.post("/api/v1/auth/google/callback", json=body).status_code, 401)

    def test_06_post_callback_valid_flow_unchanged(self) -> None:
        with patch.dict(os.environ, GOOGLE_ENV):
            state = self._start().json()["data"]["state"]
            with patch("app.services.google_signin._http_post_form", side_effect=fake_post), patch(
                "app.services.google_signin._http_get_json", side_effect=fake_get
            ):
                res = self.client.post("/api/v1/auth/google/callback", json={"code": "c", "state": state, "nonce": NONCE})
            self.assertEqual(res.status_code, 200, res.text)
            self.assertTrue(res.json()["data"]["access_token"])


if __name__ == "__main__":
    unittest.main()
