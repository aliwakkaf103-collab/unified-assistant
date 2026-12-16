"""S13: require_tier("super_admin") guards the routes that are owner-only today, with the same 403 envelope."""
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
_TEST_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import get_connection, init_db  # noqa: E402
from app.deps import require_tier  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import auth_rate_limiter  # noqa: E402

_PW = "Strong-Require-Tier-2026!"
OWNER = "owner13@example.test"
OTHER = "other13@example.test"
ADMIN_GETS = [  # path-param routes (invite revoke, account delete) keep their inline owner check: it runs after id validation
    "/api/v1/admin/invites", "/api/v1/admin/accounts", "/api/v1/admin/health", "/api/v1/admin/email-log"]


class TestRequireTier(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        cls._old_allow = os.environ.get("A30_LOCKDOWN_ALLOWED_EMAILS")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        os.environ["A30_LOCKDOWN_ALLOWED_EMAILS"] = OWNER
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        auth_rate_limiter.reset()
        for i, e in enumerate((OWNER, OTHER)):
            r = cls.client.post(
                "/api/v1/auth/register",
                json={"email": e, "password": _PW, "display_name": "T", "tenant_name": "T WS", "tenant_slug": f"tier13-{i}"},
            )
            assert r.status_code == 201, r.text

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        for k, v in (("DATABASE_URL", cls._old), ("A30_LOCKDOWN_ALLOWED_EMAILS", cls._old_allow)):
            if v is not None:
                os.environ[k] = v
            else:
                os.environ.pop(k, None)
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _token(self, email: str) -> str:
        r = self.client.post("/api/v1/auth/session", json={"email": email, "password": _PW})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["data"]["access_token"]

    def _set_tier(self, email: str, tier: str) -> None:
        c = get_connection()
        c.execute("UPDATE users SET access_tier = ? WHERE email = ?", (tier, email))
        c.commit()
        c.close()

    def _get(self, path: str, tok: str):
        return self.client.get(path, headers={"Authorization": f"Bearer {tok}"})

    def test_non_owner_denied_with_existing_envelope_for_every_tier(self):
        for tier in ("chat_user", "subscriber"):
            self._set_tier(OTHER, tier)
            tok = self._token(OTHER)
            for path in ADMIN_GETS:
                r = self._get(path, tok)
                self.assertEqual(r.status_code, 403, (tier, path, r.text))
                err = r.json()["error"]
                self.assertEqual(err["code"], "POLICY_DENIED")
                self.assertEqual(err["message"], "Owner account only")

    def test_owner_allowlisted_not_locked_out_even_if_tier_unpromoted(self):
        self._set_tier(OWNER, "chat_user")  # ADR-0002 backfill never ran for this owner
        tok = self._token(OWNER)
        for path in ADMIN_GETS:
            self.assertEqual(self._get(path, tok).status_code, 200, path)

    def test_owner_super_admin_allowed(self):
        self._set_tier(OWNER, "super_admin")
        tok = self._token(OWNER)
        for path in ADMIN_GETS:
            self.assertEqual(self._get(path, tok).status_code, 200, path)

    def test_super_admin_tier_alone_passes_the_tier_guard(self):
        # Tier guard in isolation: a super_admin not on the allowlist passes require_tier.
        # (The route's own owner-allowlist check still applies and keeps the route owner-only.)
        from domain import TenantContext, Role
        ctx = TenantContext("t", "u", Role.OWNER, "c", "tr", access_tier="super_admin")
        self.assertIs(require_tier("super_admin")(ctx), ctx)

    def test_unknown_tier_rejected_at_definition(self):
        with self.assertRaises(ValueError):
            require_tier("root")

    def test_unauthenticated_still_401(self):
        self.client.cookies.clear()  # login set auth cookies on the shared client
        self.assertEqual(self.client.get("/api/v1/admin/invites").status_code, 401)


if __name__ == "__main__":
    unittest.main()
