"""B7/B062+B079: /api/v1/support-contact authorization review tests (on top of the p17 branch).

Final design (Ali's rule, 2026-12-05, commit 6100afc): the endpoint serves the env-backed
support contacts to ANY signed-in user - the privacy page sends every user to the in-app
Help and Support screen - and anonymous callers get 401. These tests pin that contract:
401 for anonymous, 200 with exactly the two contact fields for a tenant owner, and 200 for
an authenticated MEMBER of a tenant (seeded directly, since every registration creates a
fresh tenant owned by the registrant, so Role.OWNER covers every registered account).

History: an earlier design restricted the endpoint to the platform owner; it was superseded
by the 2026-12-05 decision. Ticket 465's "owner only" premise referred to that old design.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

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
from app.db import db_session, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402
from app.security import create_access_token, hash_password  # noqa: E402

PW = "Strong-Orchid-Delta-2026!"
URL = "/api/v1/support-contact"


class TestSupportContactAuthz(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._saved = {k: os.environ.get(k) for k in _ENV}
        os.environ["DATABASE_URL"] = _DB_URL
        os.environ["APP_ENV"] = "development"
        os.environ["A30_LOCKDOWN"] = "false"
        init_db(_DB_URL)
        api_rate_limiter.reset()
        auth_rate_limiter.reset()
        c = TestClient(app, raise_server_exceptions=False)
        r = c.post("/api/v1/auth/register", json={"email": "p17-review-owner@example.test", "password": PW,
                                                  "display_name": "p17rev", "tenant_name": "P17 Review WS",
                                                  "tenant_slug": "p17-review-ws"})
        assert r.status_code == 201, r.text
        cls.tenant_id = r.json()["data"]["tenant_id"]
        r = c.post("/api/v1/auth/session", json={"email": "p17-review-owner@example.test", "password": PW})
        assert r.status_code == 200, r.text
        cls.owner = {"Authorization": f"Bearer {r.json()['data']['access_token']}"}
        # A second account that is a MEMBER (not owner) of the same tenant. Registration
        # alone cannot produce this: every registrant owns a fresh tenant.
        cls.member_id = str(uuid4())
        now = "2026-12-05T00:00:00"
        with db_session() as conn:
            conn.execute(
                "INSERT INTO users (id, email, display_name, password_hash, mfa_enabled, status, invited, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, 0, 'active', 1, ?, ?)",
                (cls.member_id, "p17-review-member@example.test", "member", hash_password(PW), now, now),
            )
            conn.set_tenant_context(cls.tenant_id)
            conn.execute(
                "INSERT INTO tenant_memberships (id, tenant_id, user_id, role, status, created_at)"
                " VALUES (?, ?, ?, 'member', 'active', ?)",
                (str(uuid4()), cls.tenant_id, cls.member_id, now),
            )

    @classmethod
    def tearDownClass(cls) -> None:
        api_rate_limiter.reset()
        auth_rate_limiter.reset()
        for k, v in cls._saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def _member_headers(self) -> dict[str, str]:
        token = create_access_token({"sub": self.member_id, "tenant_id": self.tenant_id, "ver": 0})
        return {"Authorization": f"Bearer {token}"}

    def test_member_session_gets_200_with_only_the_two_fields(self):
        # Decision (Ali via main, 2026-12-05): every signed-in user may read the support contact.
        r = TestClient(app, raise_server_exceptions=False).get(URL, headers=self._member_headers())
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(set(r.json()["data"]), {"email", "whatsapp"})

    def test_owner_session_still_gets_200(self):
        r = TestClient(app, raise_server_exceptions=False).get(URL, headers=self.owner)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn("email", r.json()["data"])

    def test_anonymous_is_401(self):
        r = TestClient(app, raise_server_exceptions=False).get(URL)
        self.assertEqual(r.status_code, 401, r.text)


if __name__ == "__main__":
    unittest.main()
