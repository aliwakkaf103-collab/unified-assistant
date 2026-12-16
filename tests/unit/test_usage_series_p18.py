"""P18: GET /usage/series aggregates actual usage per day (30) and month (6), tenant-scoped."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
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


class TestUsageSeriesP18(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _TEST_DB_URL
        init_db(_TEST_DB_URL)
        cls.client = TestClient(app)
        auth_rate_limiter.reset()
        cls.h = _signup(cls.client, "series-p18-a")
        cls.hb = _signup(cls.client, "series-p18-b")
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

    def test_shape_and_aggregation(self):
        r = self.client.get("/api/v1/usage/series", headers=self.h)
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()["data"]
        self.assertEqual(len(d["daily"]), 30)
        self.assertEqual(len(d["monthly"]), 6)
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        self.assertEqual(d["daily"][-1]["date"], today)
        self.assertEqual(d["monthly"][-1]["month"], today[:7])
        self.assertTrue(all(x["cost_usd"] == 0 for x in d["daily"]))
        # Tenant A rows only, actual only.
        me = self.client.get("/api/v1/budgets", headers=self.h).json()["data"]
        tenant_id = me["tenant_id"]
        with db_session() as conn:
            for i, (cost, actual) in enumerate([(1.5, 1), (0.25, 1), (9.0, 0)]):
                conn.execute(
                    "INSERT INTO usage_records (id, tenant_id, provider, model, cost_usd, is_actual, created_at) VALUES (?,?,?,?,?,?,?)",
                    (f"00000000-0000-4000-8000-0000000000{i:02d}", tenant_id, "p", "m", cost, bool(actual), datetime.now(timezone.utc).isoformat()),
                )
        d = self.client.get("/api/v1/usage/series", headers=self.h).json()["data"]
        self.assertAlmostEqual(d["daily"][-1]["cost_usd"], 1.75)
        self.assertAlmostEqual(d["monthly"][-1]["cost_usd"], 1.75)
        other = self.client.get("/api/v1/usage/series", headers=self.hb).json()["data"]
        self.assertEqual(other["daily"][-1]["cost_usd"], 0)

    def test_requires_auth(self):
        self.assertIn(TestClient(app).get("/api/v1/usage/series").status_code, (401, 403))


if __name__ == "__main__":
    unittest.main()
