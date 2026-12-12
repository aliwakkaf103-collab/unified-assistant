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
from app.services.budget import BudgetExceededError, check_budget_before_execution, record_actual_usage  # noqa: E402
from providers.llm import LLMMessage, LLMResponse, MockLLMProvider  # noqa: E402
from providers.router import ModelProfile, ModelRouter, calculate_cost_usd  # noqa: E402
from uuid import uuid4


class _FailingProvider:
    provider_name = "gemini"

    def generate(self, **kwargs):
        raise TimeoutError("upstream timeout")


class _HealthyFallbackProvider:
    provider_name = "openai"

    def generate(self, **kwargs) -> LLMResponse:
        return LLMResponse(
            content="fallback ok",
            provider="openai",
            model=kwargs.get("model", "gpt-4o-mini"),
            tokens_in=100,
            tokens_out=50,
            latency_ms=120,
            is_actual_usage=True,
        )


class TestModelRouterAndBudgetP4(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        init_db(os.environ["DATABASE_URL"])
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls) -> None:
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def test_01_production_rejects_mock_and_missing_keys(self) -> None:
        with patch.dict(os.environ, {"APP_ENV": "production", "OPENAI_API_KEY": "", "GEMINI_API_KEY": ""}):
            with self.assertRaises(RuntimeError):
                MockLLMProvider()
            with self.assertRaises(RuntimeError):
                ModelRouter()

    def test_02_router_respects_budget_and_falls_back_on_failure(self) -> None:
        catalog = [
            ModelProfile("gemini", "gemini-3.5-flash-lite", 2, 0.00015, 0.0006, 600),
            ModelProfile("openai", "gpt-4o-mini", 2, 0.00015, 0.0006, 500),
            ModelProfile("openai", "gpt-4o", 3, 0.0025, 0.01, 1200),
        ]
        router = ModelRouter(
            providers={"gemini": _FailingProvider(), "openai": _HealthyFallbackProvider()},
            catalog=catalog,
        )
        # Tight budget (0.002) excludes gpt-4o (0.0025*2 + 0.01 = 0.015)
        cands, reason = router.select_candidates(task_type="code", complexity="high", remaining_budget_usd=0.002)
        self.assertNotIn("gpt-4o", [c.model_id for c in cands])
        self.assertIn("selected=", reason)

        # Failing primary falls back to healthy secondary
        resp, profile, _ = router.generate_with_fallback(
            messages=[LLMMessage(role="user", content="hello")],
            task_type="research",
            remaining_budget_usd=0.002,
        )
        self.assertEqual(resp.content, "fallback ok")
        self.assertEqual(profile.provider, "openai")

    def test_03_cost_calculation_and_budget_alerts_and_blocking(self) -> None:
        prof = ModelProfile("openai", "gpt-4o-mini", 2, 0.00015, 0.0006, 500)
        cost = calculate_cost_usd(prof, tokens_in=2000, tokens_out=1000)
        self.assertEqual(cost, 0.0009)

        with db_session() as conn:
            t_row = conn.execute("SELECT id FROM tenants WHERE slug = 'acme'").fetchone()
            tid = str(t_row["id"])
            conn.execute("DELETE FROM tenant_budgets WHERE tenant_id = ?", (tid,))
            conn.execute(
                "INSERT INTO tenant_budgets (id, tenant_id, daily_limit_usd, monthly_limit_usd, warn_threshold_pct, critical_threshold_pct, updated_at) VALUES (?, ?, 1.0, 10.0, 70, 90, '2026-11-23T00:00:00Z')",
                (str(uuid4()), tid),
            )
            record_actual_usage(
                conn,
                tenant_id=tid,
                user_id=None,
                project_id=None,
                task_id=None,
                agent_key="research",
                provider="openai",
                model="gpt-4o-mini",
                tokens_in=1000,
                tokens_out=500,
                cost_usd=0.75,
                is_actual=True,
            )
            info = check_budget_before_execution(conn, tenant_id=tid, estimated_cost_usd=0.05)
            self.assertEqual(info["alert"], "warning")

            with self.assertRaises(BudgetExceededError):
                check_budget_before_execution(conn, tenant_id=tid, estimated_cost_usd=0.30)

    def test_04_budget_api_endpoints(self) -> None:
        res = self.client.post("/api/v1/auth/session", json={"email": "owner@ai-platform.local", "password": "Admin123!"})
        hdrs = {"Authorization": f"Bearer {res.json()['data']['access_token']}"}
        g = self.client.get("/api/v1/budgets", headers=hdrs)
        self.assertEqual(g.status_code, 200)
        u = self.client.put("/api/v1/budgets", json={"daily_limit_usd": 25.0, "monthly_limit_usd": 500.0}, headers=hdrs)
        self.assertEqual(u.status_code, 200)
        self.assertEqual(float(u.json()["data"]["daily_limit_usd"]), 25.0)


if __name__ == "__main__":
    unittest.main()
