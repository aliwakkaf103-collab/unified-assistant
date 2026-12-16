"""P19: budget soft-warning at the warn threshold, idempotent per month."""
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
from app.services.budget_warnings import check_tenant_budget, run_budget_warnings  # noqa: E402

NOW = datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)


class TestBudgetWarning(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _DB_URL
        init_db(_DB_URL)

    # PG-safe fixtures: id columns are uuid in the production schema, so the
    # helpers generate real UUIDs and track the owner id per tenant (SQLite
    # accepted the old readable ids like "t-p19-scan").
    _owner_uids: dict = {}

    def _make_tenant(self, suffix: str, *, limit: float = 100.0, warn_pct: int = 80) -> str:
        tid = str(uuid4())
        uid = str(uuid4())
        self._owner_uids[tid] = uid
        with db_session() as conn:
            now = utc_now()
            conn.execute("INSERT INTO tenants (id, name, slug, status, created_at, updated_at) VALUES (?, ?, ?, 'active', ?, ?)", (tid, suffix, suffix, now, now))
            conn.execute(
                "INSERT INTO users (id, email, password_hash, display_name, status, created_at, updated_at) VALUES (?, ?, 'x', 'P19', 'active', ?, ?)",
                (uid, f"p19-{suffix}@example.test", now, now),
            )
            conn.execute(
                "INSERT INTO tenant_memberships (id, tenant_id, user_id, role, created_at) VALUES (?, ?, ?, 'owner', ?)",
                (str(uuid4()), tid, uid, now),
            )
            conn.execute(
                "INSERT INTO tenant_budgets (id, tenant_id, daily_limit_usd, monthly_limit_usd, warn_threshold_pct, critical_threshold_pct, updated_at) "
                "VALUES (?, ?, 10.0, ?, ?, 90, ?)",
                (str(uuid4()), tid, limit, warn_pct, now),
            )
        return tid

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old_db_url
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def _spend(self, tid: str, amount: float, *, created_at: str = "2026-12-02T00:00:00Z") -> None:
        with db_session(tenant_id=tid) as conn:
            conn.execute(
                "INSERT INTO usage_records (id, tenant_id, user_id, provider, model, tokens_in, tokens_out, cost_usd, is_actual, created_at) "
                "VALUES (?, ?, ?, 'test', 'test-model', 1, 1, ?, TRUE, ?)",
                (str(uuid4()), tid, self._owner_uids[tid], amount, created_at),
            )

    def _add_member(self, tid: str, suffix: str) -> str:
        uid = str(uuid4())
        with db_session() as conn:
            now = utc_now()
            conn.execute(
                "INSERT INTO users (id, email, password_hash, display_name, status, created_at, updated_at) VALUES (?, ?, 'x', 'P19', 'active', ?, ?)",
                (uid, f"p19-{suffix}@example.test", now, now),
            )
            conn.execute(
                "INSERT INTO tenant_memberships (id, tenant_id, user_id, role, created_at) VALUES (?, ?, ?, 'member', ?)",
                (str(uuid4()), tid, uid, now),
            )
        return uid

    def _warning_count(self, tid: str) -> int:
        with db_session(tenant_id=tid) as conn:
            return int(
                conn.execute(
                    "SELECT COUNT(*) AS n FROM notifications WHERE tenant_id = ? AND notification_type = 'budget_warning'",
                    (tid,),
                ).fetchone()["n"]
            )

    def test_under_threshold_no_notification(self) -> None:
        tid = self._make_tenant("under")
        self._spend(tid, 50.0)
        with db_session(tenant_id=tid) as conn:
            report = check_tenant_budget(conn, tid, now=NOW)
        self.assertEqual(report["warned"], 0)
        self.assertAlmostEqual(report["pct"], 50.0)

    def test_crossing_threshold_notifies_once_per_month(self) -> None:
        tid = self._make_tenant("over")
        self._spend(tid, 85.0)  # 85% of 100
        with db_session(tenant_id=tid) as conn:
            report = check_tenant_budget(conn, tid, now=NOW)
            self.assertEqual(report["warned"], 1)
            # Second pass in the same period: no duplicate.
            report2 = check_tenant_budget(conn, tid, now=NOW)
            self.assertEqual(report2["warned"], 0)
            n = conn.execute(
                "SELECT COUNT(*) AS n FROM notifications WHERE tenant_id = ? AND notification_type = 'budget_warning'",
                (tid,),
            ).fetchone()["n"]
        self.assertEqual(int(n), 1)

    def test_run_budget_warnings_scans_tenants(self) -> None:
        tid = self._make_tenant("scan")
        self._spend(tid, 95.0)
        stats = run_budget_warnings(now=NOW)
        self.assertGreaterEqual(stats["tenants"], 1)
        self.assertGreaterEqual(stats["over_threshold"], 1)

    def test_threshold_boundary_exact_pct_warns(self) -> None:
        tid = self._make_tenant("edge")
        self._spend(tid, 80.0)  # exactly 80% of 100
        with db_session(tenant_id=tid) as conn:
            report = check_tenant_budget(conn, tid, now=NOW)
        self.assertEqual(report["warned"], 1)
        self.assertAlmostEqual(report["pct"], 80.0)

    def test_reset_on_new_period(self) -> None:
        tid = self._make_tenant("reset")
        self._spend(tid, 85.0, created_at="2026-12-02T00:00:00Z")
        with db_session(tenant_id=tid) as conn:
            report = check_tenant_budget(conn, tid, now=NOW)
        self.assertEqual(report["warned"], 1)
        # New month: December spend no longer counts toward the percentage.
        jan = datetime(2027, 1, 15, 12, 0, tzinfo=timezone.utc)
        with db_session(tenant_id=tid) as conn:
            quiet = check_tenant_budget(conn, tid, now=jan)
        self.assertEqual(quiet["warned"], 0)
        self.assertAlmostEqual(quiet["pct"], 0.0)
        # Crossing again in January warns again for the new period.
        self._spend(tid, 90.0, created_at="2027-01-10T00:00:00Z")
        with db_session(tenant_id=tid) as conn:
            report2 = check_tenant_budget(conn, tid, now=jan)
        self.assertEqual(report2["warned"], 1)
        self.assertEqual(self._warning_count(tid), 2)

    def test_custom_warn_threshold_pct(self) -> None:
        tid = self._make_tenant("custom", warn_pct=50)
        self._spend(tid, 60.0)  # 60% >= custom 50%
        with db_session(tenant_id=tid) as conn:
            report = check_tenant_budget(conn, tid, now=NOW)
        self.assertEqual(report["warned"], 1)
        self.assertEqual(report["warn_pct"], 50)

    def test_no_budget_row_skips(self) -> None:
        tid = str(uuid4())
        with db_session() as conn:
            now = utc_now()
            conn.execute("INSERT INTO tenants (id, name, slug, status, created_at, updated_at) VALUES (?, ?, ?, 'active', ?, ?)", (tid, "nolimit", "nolimit", now, now))
        with db_session(tenant_id=tid) as conn:
            report = check_tenant_budget(conn, tid, now=NOW)
        self.assertEqual(report.get("skipped"), "no_limit")

    def test_multi_member_fanout_one_each(self) -> None:
        tid = self._make_tenant("multi")
        second = self._add_member(tid, "multi2")
        self._spend(tid, 85.0)
        with db_session(tenant_id=tid) as conn:
            report = check_tenant_budget(conn, tid, now=NOW)
            self.assertEqual(report["warned"], 2)
            # Repeat run: no duplicates for either member.
            report2 = check_tenant_budget(conn, tid, now=NOW)
            self.assertEqual(report2["warned"], 0)
            rows = conn.execute(
                "SELECT user_id, COUNT(*) AS n FROM notifications WHERE tenant_id = ? AND notification_type = 'budget_warning' GROUP BY user_id",
                (tid,),
            ).fetchall()
        self.assertEqual(sorted(str(r["user_id"]) for r in rows), sorted([self._owner_uids[tid], second]))
        for r in rows:
            self.assertEqual(int(r["n"]), 1)


if __name__ == "__main__":
    unittest.main()
