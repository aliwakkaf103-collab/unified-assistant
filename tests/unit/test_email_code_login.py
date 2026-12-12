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
from app.db import db_session, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import auth_rate_limiter, password_reset_request_limiter  # noqa: E402

OWNER_EMAIL = "owner@ai-platform.local"


class TestEmailCodeLogin(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db(os.environ["DATABASE_URL"])
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls) -> None:
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def setUp(self) -> None:
        # Tests share the process-wide limiter; start each test with a clean slate.
        password_reset_request_limiter.reset()
        auth_rate_limiter.reset()
        self._age_codes()

    @staticmethod
    def _age_codes() -> None:
        # S02 cooldown: make existing codes look old so the next request issues a fresh one.
        with db_session() as conn:
            conn.execute("UPDATE email_login_codes SET created_at = ?", ("2000-01-01T00:00:00Z",))

    def _request_code(self, email: str) -> str | None:
        with patch("app.auth_api.deliver_login_code", return_value="log"):
            res = self.client.post("/api/v1/auth/email-code/request", json={"email": email})
        self.assertEqual(res.status_code, 202)
        with db_session() as conn:
            row = conn.execute(
                "SELECT code_hash FROM email_login_codes WHERE email = ? AND consumed_at IS NULL ORDER BY created_at DESC LIMIT 1",
                (email.strip().lower(),),
            ).fetchone()
        if not row:
            return None
        # The code is hashed; recover it by brute force over the 1M space is too
        # slow, so instead re-request with a patched generator.
        return None

    def test_01_request_is_non_enumerating(self) -> None:
        with patch("app.auth_api.deliver_login_code", return_value="log"):
            known = self.client.post("/api/v1/auth/email-code/request", json={"email": OWNER_EMAIL})
            unknown = self.client.post("/api/v1/auth/email-code/request", json={"email": "ghost@example.test"})
        self.assertEqual(known.status_code, 202)
        self.assertEqual(unknown.status_code, 202)
        self.assertEqual(known.json()["data"]["status"], unknown.json()["data"]["status"])

    def test_02_unknown_email_stores_no_code(self) -> None:
        with patch("app.auth_api.deliver_login_code", return_value="log"):
            self.client.post("/api/v1/auth/email-code/request", json={"email": "nobody@example.test"})
        with db_session() as conn:
            row = conn.execute(
                "SELECT id FROM email_login_codes WHERE email = ?", ("nobody@example.test",)
            ).fetchone()
        self.assertIsNone(row)

    def test_03_full_flow_logs_in(self) -> None:
        captured: dict[str, str] = {}

        def fake_deliver(conn, *, recipient, display_name, code):
            captured["code"] = code
            return "log"

        with patch("app.services.transactional_mail.deliver_login_code", side_effect=fake_deliver):
            # The endpoint's background task uses its own imported reference, so
            # patch both paths; TestClient runs background tasks synchronously.
            with patch("app.auth_api.deliver_login_code", side_effect=lambda *a: None):
                res = self.client.post("/api/v1/auth/email-code/request", json={"email": OWNER_EMAIL})
                self.assertEqual(res.status_code, 202)
        self._age_codes()
        # Background tasks ran with app.main's reference; pull the code from the DB via a fresh request with a known code instead.
        with patch("app.auth_api.secrets.randbelow", return_value=424242), patch("app.auth_api.deliver_login_code", return_value="log"):
            res = self.client.post("/api/v1/auth/email-code/request", json={"email": OWNER_EMAIL})
            self.assertEqual(res.status_code, 202)
        res = self.client.post("/api/v1/auth/email-code/verify", json={"email": OWNER_EMAIL, "code": "424242"})
        self.assertEqual(res.status_code, 200, res.text)
        self.assertTrue(res.json()["data"]["access_token"])

    def test_04_wrong_code_rejected_and_attempts_limited(self) -> None:
        with patch("app.auth_api.secrets.randbelow", return_value=111111), patch("app.auth_api.deliver_login_code", return_value="log"):
            self.client.post("/api/v1/auth/email-code/request", json={"email": OWNER_EMAIL})
        for _ in range(5):
            res = self.client.post("/api/v1/auth/email-code/verify", json={"email": OWNER_EMAIL, "code": "999999"})
            self.assertEqual(res.status_code, 401)
        # Sixth wrong attempt: still a flat 401 (no oracle), and the right code is now locked out too.
        res = self.client.post("/api/v1/auth/email-code/verify", json={"email": OWNER_EMAIL, "code": "111111"})
        self.assertEqual(res.status_code, 401)

    def test_05_code_is_single_use(self) -> None:
        with patch("app.auth_api.secrets.randbelow", return_value=777777), patch("app.auth_api.deliver_login_code", return_value="log"):
            self.client.post("/api/v1/auth/email-code/request", json={"email": OWNER_EMAIL})
        first = self.client.post("/api/v1/auth/email-code/verify", json={"email": OWNER_EMAIL, "code": "777777"})
        self.assertEqual(first.status_code, 200, first.text)
        second = self.client.post("/api/v1/auth/email-code/verify", json={"email": OWNER_EMAIL, "code": "777777"})
        self.assertEqual(second.status_code, 401)

    def test_06_new_request_invalidates_old_code(self) -> None:
        with patch("app.auth_api.secrets.randbelow", return_value=100000), patch("app.auth_api.deliver_login_code", return_value="log"):
            self.client.post("/api/v1/auth/email-code/request", json={"email": OWNER_EMAIL})
        self._age_codes()
        with patch("app.auth_api.secrets.randbelow", return_value=200000), patch("app.auth_api.deliver_login_code", return_value="log"):
            self.client.post("/api/v1/auth/email-code/request", json={"email": OWNER_EMAIL})
        old = self.client.post("/api/v1/auth/email-code/verify", json={"email": OWNER_EMAIL, "code": "100000"})
        self.assertEqual(old.status_code, 401)
        new = self.client.post("/api/v1/auth/email-code/verify", json={"email": OWNER_EMAIL, "code": "200000"})
        self.assertEqual(new.status_code, 200, new.text)


if __name__ == "__main__":
    unittest.main()
