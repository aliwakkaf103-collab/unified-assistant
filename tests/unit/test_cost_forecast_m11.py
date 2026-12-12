"""M11 slice 1: advisory cost forecast, pure math + route (tenant-scoped, actual-only, basis shown)."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
_TEST_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402
from app.cost_forecast import compute_forecast, compute_outlook  # noqa: E402
from app.db import init_db, db_session  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import auth_rate_limiter  # noqa: E402

PW = "Strong-Chat-Password-2026!"


def _signup(client, slug):
    r = client.post("/api/v1/auth/register", json={"email": f"{slug}@example.test", "password": PW, "display_name": slug, "tenant_name": slug, "tenant_slug": slug})
    assert r.status_code == 201, r.text
    l = client.post("/api/v1/auth/session", json={"email": f"{slug}@example.test", "password": PW})
    assert l.status_code == 200, l.text
    return {"Authorization": f"Bearer {l.json()['data']['access_token']}"}


class TestForecastMath(unittest.TestCase):
    def test_flat_spend_projection(self):
        today = date(2026, 12, 10)
        daily = {(today - timedelta(days=i)).isoformat(): 2.0 for i in range(10)}
        f = compute_forecast(daily, today, 200.0)
        self.assertAlmostEqual(f["avg_daily_usd"], 2.0)
        self.assertAlmostEqual(f["month_to_date_usd"], 20.0)  # Dec 1..10
        self.assertEqual(f["basis"]["remaining_days_in_month"], 21)
        self.assertAlmostEqual(f["projected_month_end_usd"], 20.0 + 2.0 * 21)
        self.assertFalse(f["would_exceed_limit"])
        self.assertIsNone(f["limit_reached_on"])
        self.assertEqual(f["basis"]["confidence"], "medium")

    def test_no_data_is_zero_and_low_confidence(self):
        f = compute_forecast({}, date(2026, 12, 10), 200.0)
        self.assertEqual(f["projected_month_end_usd"], 0)
        self.assertEqual(f["basis"]["confidence"], "low")
        self.assertEqual(f["basis"]["days_with_spend"], 0)

    def test_exceeding_limit_gives_date_inside_month(self):
        today = date(2026, 12, 10)
        daily = {(today - timedelta(days=i)).isoformat(): 10.0 for i in range(10)}
        f = compute_forecast(daily, today, 200.0)  # mtd 100, +10/day
        self.assertTrue(f["would_exceed_limit"])
        self.assertEqual(f["limit_reached_on"], "2026-12-20")
        self.assertGreater(f["projected_pct_of_limit"], 100)

    def test_previous_month_spend_not_in_mtd(self):
        today = date(2026, 12, 2)
        daily = {"2026-11-30": 50.0, "2026-12-01": 1.0, "2026-12-02": 1.0}
        f = compute_forecast(daily, today, 200.0)
        self.assertAlmostEqual(f["month_to_date_usd"], 2.0)
        self.assertAlmostEqual(f["avg_daily_usd"], 52.0 / 7, places=5)

    def test_zero_limit_is_safe(self):
        f = compute_forecast({"2026-12-10": 5.0}, date(2026, 12, 10), 0.0)
        self.assertIsNone(f["projected_pct_of_limit"])
        self.assertFalse(f["would_exceed_limit"])


class TestOutlookMath(unittest.TestCase):
    def test_groups_sorted_with_shares(self):
        today = date(2026, 12, 10)
        rows = []
        for i in range(10):
            d = (today - timedelta(days=i)).isoformat()
            rows += [("a", "big", d, 3.0), ("b", "small", d, 1.0)]
        o = compute_outlook(rows, today)
        self.assertEqual([i["key"] for i in o["items"]], ["a/big", "b/small"])
        self.assertAlmostEqual(o["items"][0]["share_pct"], 75.0)
        self.assertAlmostEqual(o["items"][0]["projected_month_end_usd"], 30.0 + 3.0 * 21)
        self.assertAlmostEqual(o["projected_total_usd"], 30.0 + 63.0 + 10.0 + 21.0)
        self.assertTrue(o["basis"]["advisory"])

    def test_tail_folds_into_other(self):
        today = date(2026, 12, 10)
        rows = [("p", f"m{i}", today.isoformat(), float(i + 1)) for i in range(9)]
        o = compute_outlook(rows, today)
        self.assertEqual(len(o["items"]), 7)
        self.assertEqual(o["items"][-1]["key"], "other")
        self.assertEqual(o["items"][-1]["groups"], 3)
        self.assertAlmostEqual(sum(i["share_pct"] for i in o["items"]), 100.0, places=0)

    def test_empty_is_zero(self):
        o = compute_outlook([], date(2026, 12, 10))
        self.assertEqual(o["items"], [])
        self.assertEqual(o["projected_total_usd"], 0)


class TestForecastRoute(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app)
        auth_rate_limiter.reset()
        cls.h = _signup(cls.client, "forecast-m11-a")
        cls.hb = _signup(cls.client, "forecast-m11-b")
        cls.hc = _signup(cls.client, "forecast-m11-c")
        cls.client.cookies.clear()

    @classmethod
    def tearDownClass(cls) -> None:
        auth_rate_limiter.reset()
        if cls._old is not None:
            os.environ["DATABASE_URL"] = cls._old
        else:
            os.environ.pop("DATABASE_URL", None)
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def test_route_scopes_tenant_actual_only_and_shows_basis(self):
        tenant_id = self.client.get("/api/v1/budgets", headers=self.h).json()["data"]["tenant_id"]
        now = datetime.now(timezone.utc).isoformat()
        with db_session() as conn:
            for i, (cost, actual) in enumerate([(3.5, 1), (7.0, 0)]):
                conn.execute(
                    "INSERT INTO usage_records (id, tenant_id, provider, model, cost_usd, is_actual, created_at) VALUES (?,?,?,?,?,?,?)",
                    (f"00000000-0000-4000-8000-0000000011{i:02d}", tenant_id, "p", "m", cost, bool(actual), now),  # is_actual is boolean on PG
                )
        r = self.client.get("/api/v1/usage/forecast", headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()["data"]
        self.assertAlmostEqual(d["month_to_date_usd"], 3.5)  # estimate row (7.0) excluded
        self.assertAlmostEqual(d["avg_daily_usd"], 0.5)
        self.assertTrue(d["basis"]["advisory"])
        self.assertEqual(d["basis"]["confidence"], "low")
        self.assertGreater(d["monthly_limit_usd"], 0)
        other = self.client.get("/api/v1/usage/forecast", headers=self.hb).json()["data"]
        self.assertEqual(other["month_to_date_usd"], 0)

    def test_outlook_route_groups_tenant_scoped_actual_only(self):
        tenant_id = self.client.get("/api/v1/budgets", headers=self.hc).json()["data"]["tenant_id"]
        now = datetime.now(timezone.utc).isoformat()
        with db_session() as conn:
            for i, (prov, model, cost, actual) in enumerate([("prov", "mx", 2.0, 1), ("prov", "my", 1.0, 1), ("prov", "mz", 9.0, 0)]):
                conn.execute(
                    "INSERT INTO usage_records (id, tenant_id, provider, model, cost_usd, is_actual, created_at) VALUES (?,?,?,?,?,?,?)",
                    (f"00000000-0000-4000-8000-0000000012{i:02d}", tenant_id, prov, model, cost, bool(actual), now),  # is_actual is boolean on PG
                )
        r = self.client.get("/api/v1/usage/outlook", headers=self.hc)
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()["data"]
        keys = {i["key"] for i in d["items"]}
        self.assertIn("prov/mx", keys)
        self.assertNotIn("prov/mz", keys)  # estimate row excluded
        self.assertTrue(d["basis"]["advisory"])
        other = self.client.get("/api/v1/usage/outlook", headers=self.hb).json()["data"]
        self.assertEqual(other["items"], [])

    def test_outlook_requires_auth(self):
        self.client.cookies.clear()
        self.assertIn(self.client.get("/api/v1/usage/outlook").status_code, (401, 403))

    def test_requires_auth(self):
        self.assertIn(TestClient(app).get("/api/v1/usage/forecast").status_code, (401, 403))


if __name__ == "__main__":
    unittest.main()
