"""PUT /budgets needs budget:write (admin/owner). It used project:write, which the developer role also holds, so a developer could raise the tenant spend limits."""
from __future__ import annotations

import os
import sys
import tempfile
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

from fastapi.testclient import TestClient  # noqa: E402
from app.db import db_session, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

_PW = "Strong-B6-Password-2026!"


def _register(client: TestClient, slug: str) -> dict[str, str]:
    email = f"{slug}@example.test"
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": _PW, "display_name": slug, "tenant_name": f"{slug} WS", "tenant_slug": f"{slug}-ws"},
    )
    assert reg.status_code == 201, reg.text
    login = TestClient(app, raise_server_exceptions=False).post("/api/v1/auth/session", json={"email": email, "password": _PW})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['data']['access_token']}"}


class ApiCase(unittest.TestCase):
    SLUGS: tuple[str, ...] = ("alpha", "beta")

    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _DB_URL
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_DB_URL)
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.hdrs = [_register(cls.client, s) for s in cls.SLUGS]
        cls.a = cls.hdrs[0]

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        if cls._old_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old_db_url
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def req(self, method: str, path: str, hdrs=None, **kw):
        # cookie-less client so the bearer header alone decides identity
        c = TestClient(app, raise_server_exceptions=False)
        return c.request(method, path, headers=hdrs if hdrs is not None else self.a, **kw)
from domain import Role  # noqa: E402
from policies import has_permission  # noqa: E402


class TestBudgetWritePermission(ApiCase):
    SLUGS = ("budgetperm",)

    def _set_role(self, role: str) -> None:
        user_id = self.req("GET", "/api/v1/me").json()["data"]["user"]["id"]
        tid = self.req("GET", "/api/v1/me").json()["data"]["active_tenant_id"]
        with db_session() as conn:
            conn.set_user_context(user_id)
            conn.set_tenant_context(tid)  # PG: RLS filters the UPDATE to 0 rows without it
            conn.execute("UPDATE tenant_memberships SET role = ? WHERE user_id = ? AND tenant_id = ?", (role, user_id, tid))

    def _put(self):
        return self.req("PUT", "/api/v1/budgets", json={"daily_limit_usd": 3, "monthly_limit_usd": 30})

    def test_policy_table(self) -> None:
        self.assertTrue(has_permission(Role.OWNER, "budget:write"))
        self.assertTrue(has_permission(Role.ADMIN, "budget:write"))
        for role in (Role.OPERATOR, Role.DEVELOPER, Role.REVIEWER, Role.MEMBER):
            self.assertFalse(has_permission(role, "budget:write"), role.value)

    def test_role_matrix_on_put_budgets(self) -> None:
        for role, expected in (("developer", 403), ("operator", 403), ("member", 403), ("admin", 200), ("owner", 200)):
            self._set_role(role)
            r = self._put()
            self.assertEqual(r.status_code, expected, f"{role}: {r.text}")
            if expected == 403:
                self.assertEqual(r.json()["error"]["code"], "POLICY_DENIED")
                self.assertIn("budget:write", r.json()["error"]["message"])
        self._set_role("developer")
        # developers can still read usage/budgets
        self.assertEqual(self.req("GET", "/api/v1/budgets").status_code, 200)
        self._set_role("owner")


if __name__ == "__main__":
    unittest.main()
