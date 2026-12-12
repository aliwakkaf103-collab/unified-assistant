"""P19 regression: soft warning must count actual spend only, like enforcement."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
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

from app.db import db_session, init_db, utc_now  # noqa: E402
from app.services.budget_warnings import check_tenant_budget  # noqa: E402

NOW = datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)


class TestBudgetWarningActualOnly(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _DB_URL
        init_db(_DB_URL)

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old_db_url
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _spend(self, tid: str, amount: float, *, actual: bool) -> None:
        with db_session(tenant_id=tid) as conn:
            conn.execute(
                "INSERT INTO usage_records (id, tenant_id, user_id, provider, model, tokens_in, tokens_out, cost_usd, is_actual, created_at) "
                "VALUES (?, ?, ?, 'test', 'test-model', 1, 1, ?, ?, ?)",
                (str(uuid4()), tid, self._uid, amount, actual, "2026-12-02T00:00:00Z"),
            )

    def test_estimated_rows_do_not_trigger_warning(self) -> None:
        tid = str(uuid4())  # id columns are uuid on PG
        self._uid = str(uuid4())
        with db_session() as conn:
            now = utc_now()
            conn.execute("INSERT INTO tenants (id, name, slug, status, created_at, updated_at) VALUES (?, ?, ?, 'active', ?, ?)", (tid, "est", "est", now, now))
            conn.execute(
                "INSERT INTO users (id, email, password_hash, display_name, status, created_at, updated_at) VALUES (?, ?, 'x', 'P19A', 'active', ?, ?)",
                (self._uid, "p19a-est@example.test", now, now),
            )
            conn.execute(
                "INSERT INTO tenant_memberships (id, tenant_id, user_id, role, created_at) VALUES (?, ?, ?, 'owner', ?)",
                (str(uuid4()), tid, self._uid, now),
            )
            conn.execute(
                "INSERT INTO tenant_budgets (id, tenant_id, daily_limit_usd, monthly_limit_usd, warn_threshold_pct, critical_threshold_pct, updated_at) "
                "VALUES (?, ?, 10.0, 100.0, 80, 90, ?)",
                (str(uuid4()), tid, now),
            )
        self._spend(tid, 50.0, actual=True)   # 50% actual
        self._spend(tid, 40.0, actual=False)  # estimated; enforcement ignores it
        with db_session(tenant_id=tid) as conn:
            report = check_tenant_budget(conn, tid, now=NOW)
            n = conn.execute(
                "SELECT COUNT(*) AS n FROM notifications WHERE tenant_id = ? AND notification_type = 'budget_warning'",
                (tid,),
            ).fetchone()["n"]
        self.assertAlmostEqual(report["pct"], 50.0)
        self.assertEqual(report["warned"], 0)
        self.assertEqual(int(n), 0)


if __name__ == "__main__":
    unittest.main()
