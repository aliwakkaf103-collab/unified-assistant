"""Budget reservations: the check-and-hold is atomic per tenant, so concurrent
task creation cannot overspend daily/monthly limits; reservations settle on real
usage, release on cancel, and expire after 24h."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"
os.environ["DATABASE_URL"] = _DB_URL

from app.db import db_session, init_db  # noqa: E402
from app.helpers import utc_now  # noqa: E402
from app.services.budget import (  # noqa: E402
    BudgetExceededError,
    check_budget_before_execution,
    record_actual_usage,
    release_reservations_for_task,
    reserve_budget,
)

_counter = 0


def _mk_tenant() -> str:
    """Fresh tenant per test: reservations and usage are tenant-scoped."""
    global _counter
    _counter += 1
    tid = f"t-resv-{_counter}"
    with db_session(tenant_id=tid) as conn:
        conn.execute(
            "INSERT INTO tenants (id, slug, name, plan, status, created_at, updated_at) VALUES (?, ?, ?, 'standard', 'active', ?, ?)",
            (tid, f"resv-ws-{_counter}", "Resv WS", utc_now(), utc_now()),
        )
        conn.execute(
            "INSERT INTO tenant_budgets (id, tenant_id, daily_limit_usd, monthly_limit_usd, warn_threshold_pct, critical_threshold_pct, updated_at) "
            "VALUES (?, ?, 5.0, 20.0, 70, 90, ?)",
            (f"b-resv-{_counter}", tid, utc_now()),
        )
    return tid


def _reserved_open(tenant: str, tid: str | None = None) -> list[dict]:
    with db_session(tenant_id=tenant) as conn:
        q = "SELECT * FROM tenant_budget_reservations WHERE tenant_id = ? AND status = 'reserved'"
        args: tuple = (tenant,)
        if tid:
            q += " AND task_id = ?"
            args = (tenant, tid)
        return [dict(r) for r in conn.execute(q, args).fetchall()]


class ReservationCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = _DB_URL
        init_db(_DB_URL)

    @classmethod
    def tearDownClass(cls) -> None:
        if cls._old is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._old
        if os.path.exists(TEST_DB_FILE.name):
            os.remove(TEST_DB_FILE.name)

    def test_reservations_count_against_limit(self) -> None:
        # daily limit 5.0; two reservations of 3.0 cannot both succeed
        tenant = _mk_tenant()
        with db_session(tenant_id=tenant) as conn:
            reserve_budget(conn, tenant_id=tenant, task_id="task-a", amount_usd=3.0)
            with self.assertRaises(BudgetExceededError):
                reserve_budget(conn, tenant_id=tenant, task_id="task-b", amount_usd=3.0)
            # the plain check now also sees the outstanding reservation
            with self.assertRaises(BudgetExceededError):
                check_budget_before_execution(conn, tenant_id=tenant, estimated_cost_usd=2.5)

    def test_release_frees_headroom(self) -> None:
        tenant = _mk_tenant()
        with db_session(tenant_id=tenant) as conn:
            reserve_budget(conn, tenant_id=tenant, task_id="task-a", amount_usd=3.0)
            release_reservations_for_task(conn, tenant_id=tenant, task_id="task-a")
            self.assertEqual(_reserved_open(tenant), [])
            reserve_budget(conn, tenant_id=tenant, task_id="task-c", amount_usd=4.0)

    def test_settle_on_actual_usage(self) -> None:
        tenant = _mk_tenant()
        with db_session(tenant_id=tenant) as conn:
            reserve_budget(conn, tenant_id=tenant, task_id="task-c", amount_usd=4.0)
            record_actual_usage(
                conn, tenant_id=tenant, user_id=None, project_id=None, task_id="task-c",
                agent_key="general", provider="gemini", model="m", tokens_in=1, tokens_out=1, cost_usd=1.0,
            )
            self.assertEqual(_reserved_open(tenant, "task-c"), [])

    def test_expired_reservation_is_swept(self) -> None:
        tenant = _mk_tenant()
        old_ts = (datetime.now(timezone.utc) - timedelta(hours=25)).isoformat().replace("+00:00", "Z")
        with db_session(tenant_id=tenant) as conn:
            conn.execute(
                "INSERT INTO tenant_budget_reservations (id, tenant_id, task_id, amount_usd, status, created_at) "
                "VALUES ('r-stale', ?, 'task-stale', 4.9, 'reserved', ?)",
                (tenant, old_ts),
            )
            # a fresh reservation must not be blocked by the stale one
            reserve_budget(conn, tenant_id=tenant, task_id="task-d", amount_usd=4.0)
            row = conn.execute("SELECT status FROM tenant_budget_reservations WHERE id = 'r-stale'").fetchone()
            self.assertEqual(row["status"], "released")
            release_reservations_for_task(conn, tenant_id=tenant, task_id="task-d")


if __name__ == "__main__":
    unittest.main()
