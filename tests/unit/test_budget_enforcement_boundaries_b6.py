"""Budget enforcement boundaries beyond the single P4 scenario: exact-limit allowance, monthly vs daily blocking, estimates ignored, old-day spend counted monthly only, tenant isolation, alert tiers, defaults, and the budget API contract (authz + validation)."""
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
from datetime import datetime, timedelta, timezone  # noqa: E402
from uuid import uuid4  # noqa: E402

from app.services.budget import (  # noqa: E402
    BudgetExceededError,
    check_budget_before_execution,
    get_or_create_budget,
    get_spend_summary,
    record_actual_usage,
)


class TestBudgetEnforcement(ApiCase):
    @classmethod
    def setUpClass(cls) -> None:
        super().setUpClass()
        cls.tenants = [cls.req(cls, "GET", "/api/v1/me", hdrs=h).json()["data"]["active_tenant_id"] for h in cls.hdrs]

    def _limits(self, tid: str, daily: float, monthly: float, warn: int = 70, crit: int = 90) -> None:
        with db_session(tenant_id=tid) as conn:
            get_or_create_budget(conn, tid)
            conn.execute(
                "UPDATE tenant_budgets SET daily_limit_usd = ?, monthly_limit_usd = ?, warn_threshold_pct = ?, critical_threshold_pct = ? WHERE tenant_id = ?",
                (daily, monthly, warn, crit, tid),
            )
            conn.execute("DELETE FROM usage_records WHERE tenant_id = ?", (tid,))

    def _spend(self, tid: str, cost: float, *, actual: bool = True, days_ago: int = 0) -> None:
        with db_session(tenant_id=tid) as conn:
            rid = record_actual_usage(conn, tenant_id=tid, user_id=None, project_id=None, task_id=None, agent_key="t", provider="p", model="m",
                                      tokens_in=1, tokens_out=1, cost_usd=cost, is_actual=actual)
            if days_ago:
                ts = (datetime.now(timezone.utc) - timedelta(days=days_ago)).isoformat()
                conn.execute("UPDATE usage_records SET created_at = ? WHERE id = ?", (ts, rid))

    def _check(self, tid: str, est: float = 0.0) -> dict:
        with db_session(tenant_id=tid) as conn:
            return check_budget_before_execution(conn, tenant_id=tid, estimated_cost_usd=est)

    def test_defaults_are_created_once(self) -> None:
        tid = self.tenants[0]
        with db_session(tenant_id=tid) as conn:
            conn.execute("DELETE FROM tenant_budgets WHERE tenant_id = ?", (tid,))
            first = get_or_create_budget(conn, tid)
            second = get_or_create_budget(conn, tid)
        self.assertEqual((first["daily_limit_usd"], first["monthly_limit_usd"], first["warn_threshold_pct"], first["critical_threshold_pct"]), (10.0, 200.0, 70, 90))
        self.assertEqual(first["id"], second["id"])

    def test_spend_exactly_at_limit_is_allowed_but_over_is_blocked(self) -> None:
        tid = self.tenants[0]
        self._limits(tid, daily=1.0, monthly=100.0)
        self._spend(tid, 0.5)
        info = self._check(tid, 0.5)  # 0.5 + 0.5 == limit: allowed
        self.assertEqual(info["remaining_daily_usd"], 0.5)
        with self.assertRaises(BudgetExceededError) as cm:
            self._check(tid, 0.51)
        self.assertIn("Daily budget limit", str(cm.exception))

    def test_monthly_limit_blocks_even_when_daily_has_room(self) -> None:
        tid = self.tenants[0]
        self._limits(tid, daily=50.0, monthly=5.0)
        self._spend(tid, 4.9)
        with self.assertRaises(BudgetExceededError) as cm:
            self._check(tid, 0.2)
        self.assertIn("Monthly budget limit", str(cm.exception))

    def test_previous_days_count_toward_month_not_today(self) -> None:
        tid = self.tenants[0]
        now = datetime.now(timezone.utc)
        if now.day == 1:
            self.skipTest("no earlier day in the current month on the 1st")
        self._limits(tid, daily=1.0, monthly=100.0)
        self._spend(tid, 0.9, days_ago=1)
        s = self._summary(tid)
        self.assertEqual(s["daily_spend_usd"], 0.0)
        self.assertEqual(s["monthly_spend_usd"], 0.9)
        self._check(tid, 0.9)  # today is still empty, so this fits

    def _summary(self, tid: str) -> dict:
        with db_session(tenant_id=tid) as conn:
            return get_spend_summary(conn, tid)

    def test_estimates_are_not_counted_as_spend(self) -> None:
        tid = self.tenants[0]
        self._limits(tid, daily=1.0, monthly=10.0)
        self._spend(tid, 100.0, actual=False)
        self.assertEqual(self._summary(tid), {"daily_spend_usd": 0.0, "monthly_spend_usd": 0.0})
        self.assertIsNone(self._check(tid, 0.5)["alert"])

    def test_budgets_are_per_tenant(self) -> None:
        a, b = self.tenants
        self._limits(a, daily=1.0, monthly=10.0)
        self._limits(b, daily=1.0, monthly=10.0)
        self._spend(a, 0.95)
        with self.assertRaises(BudgetExceededError):
            self._check(a, 0.1)
        self.assertEqual(self._check(b, 0.1)["remaining_daily_usd"], 1.0)

    def test_alert_tiers_use_the_highest_of_daily_and_monthly_percent(self) -> None:
        tid = self.tenants[0]
        self._limits(tid, daily=10.0, monthly=10.0, warn=50, crit=80)
        self.assertIsNone(self._check(tid)["alert"])
        self._spend(tid, 5.0)
        self.assertEqual(self._check(tid)["alert"], "warning")
        self._spend(tid, 3.0)
        self.assertEqual(self._check(tid)["alert"], "critical")

    def test_already_over_budget_blocks_any_positive_estimate(self) -> None:
        tid = self.tenants[0]
        self._limits(tid, daily=1.0, monthly=10.0)
        self._spend(tid, 2.0)  # already over (spend recorded after the fact)
        info = None
        with self.assertRaises(BudgetExceededError):
            info = self._check(tid, 0.0001)
        self.assertIsNone(info)
        self.assertEqual(self._summary(tid)["daily_spend_usd"], 2.0)

    def test_budget_api_get_reflects_spend_and_put_validates(self) -> None:
        tid = self.tenants[0]
        self._limits(tid, daily=10.0, monthly=100.0)
        self._spend(tid, 1.25)
        g = self.req("GET", "/api/v1/budgets").json()["data"]
        self.assertEqual((g["daily_spend_usd"], g["monthly_spend_usd"], g["daily_limit_usd"]), (1.25, 1.25, 10.0))
        for body in ({"daily_limit_usd": 0, "monthly_limit_usd": 10}, {"daily_limit_usd": 20, "monthly_limit_usd": 10},
                     {"daily_limit_usd": 1, "monthly_limit_usd": 10, "warn_threshold_pct": 95, "critical_threshold_pct": 90}, {}):
            r = self.req("PUT", "/api/v1/budgets", json=body)
            self.assertEqual(r.status_code, 422, f"{body}: {r.text}")
        r = self.req("PUT", "/api/v1/budgets", json={"daily_limit_usd": 2, "monthly_limit_usd": 20, "warn_threshold_pct": 60, "critical_threshold_pct": 95})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual((r.json()["data"]["daily_limit_usd"], r.json()["data"]["warn_threshold_pct"]), (2.0, 60))
        # the other tenant's budget is untouched
        other = self.req("GET", "/api/v1/budgets", hdrs=self.hdrs[1]).json()["data"]
        self.assertNotEqual(other["daily_limit_usd"], 2.0)

    def test_budget_api_requires_auth(self) -> None:
        c = TestClient(app, raise_server_exceptions=False)
        self.assertEqual(c.get("/api/v1/budgets").status_code, 401)
        self.assertEqual(c.put("/api/v1/budgets", json={"daily_limit_usd": 1, "monthly_limit_usd": 2}).status_code, 401)


if __name__ == "__main__":
    unittest.main()
