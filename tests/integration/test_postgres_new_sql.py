"""Runs the M8 / P19 SQL paths on real PostgreSQL (jsonb payloads, FORCE RLS via the tenant context).

SQLite unit tests passed while `payload LIKE ?` failed on Postgres jsonb (monitors, budget warnings), so these
paths run here too. Skipped unless TEST_POSTGRES_URL is set (the postgres-rls-integration CI job sets it).
Each test seeds its own tenant with fresh ids and removes nothing: ids never collide.
"""
from __future__ import annotations

import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock
from uuid import uuid4

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_PG_URL = os.getenv("TEST_POSTGRES_URL")
NOW = datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc)


@unittest.skipUnless(TEST_PG_URL, "TEST_POSTGRES_URL not set; skipping live PostgreSQL new-SQL test")
class TestNewSqlOnPostgres(unittest.TestCase):
    def setUp(self) -> None:
        import psycopg
        from psycopg.rows import dict_row

        env = mock.patch.dict(os.environ, {"DATABASE_URL": TEST_PG_URL}, clear=False)
        env.start()
        self.addCleanup(env.stop)
        self.t = str(uuid4())
        self.owner = str(uuid4())
        self.member = str(uuid4())
        self.project = str(uuid4())
        with psycopg.connect(TEST_PG_URL, row_factory=dict_row) as c:
            c.execute("INSERT INTO tenants (id, slug, name) VALUES (%s, %s, 'T')", (self.t, f"t-{self.t[:8]}"))
            for uid, role in ((self.owner, "owner"), (self.member, "member")):
                c.execute(
                    "INSERT INTO users (id, email, display_name, password_hash) VALUES (%s, %s, 'U', 'h')",
                    (uid, f"u-{uid[:8]}@test.local"),
                )
                c.execute(
                    "INSERT INTO tenant_memberships (id, tenant_id, user_id, role, status, created_at) VALUES (%s, %s, %s, %s, 'active', now())",
                    (str(uuid4()), self.t, uid, role),
                )
            c.execute(
                "INSERT INTO projects (id, tenant_id, owner_id, key, name) VALUES (%s, %s, %s, %s, 'P')",
                (self.project, self.t, self.owner, f"k{self.t[:8]}"),
            )
            c.commit()

    def _admin(self, sql: str, params: tuple = ()):
        import psycopg
        from psycopg.rows import dict_row

        with psycopg.connect(TEST_PG_URL, row_factory=dict_row) as c:
            rows = c.execute(sql, params).fetchall() if sql.lstrip().upper().startswith("SELECT") else c.execute(sql, params)
            c.commit()
            return rows

    def _count(self, ntype: str, user: str | None = None) -> int:
        sql = "SELECT count(*) AS n FROM notifications WHERE tenant_id = %s AND notification_type = %s"
        params: tuple = (self.t, ntype)
        if user:
            sql += " AND user_id = %s"
            params += (user,)
        return int(self._admin(sql, params)[0]["n"])

    def _stuck_task(self) -> None:
        old = NOW - timedelta(hours=30)
        self._admin(
            "INSERT INTO tasks (id, tenant_id, project_id, created_by, title, status, created_at, updated_at) VALUES (%s, %s, %s, %s, 'x', 'running', %s, %s)",
            (str(uuid4()), self.t, self.project, self.owner, old, old),
        )

    def test_stuck_tasks_notify_once_per_day_to_every_member(self) -> None:
        from app.db import db_session
        from app.services.monitors import check_stuck_tasks

        self._stuck_task()
        with db_session(tenant_id=self.t) as conn:
            first = check_stuck_tasks(conn, self.t, now=NOW)
        with db_session(tenant_id=self.t) as conn:
            again = check_stuck_tasks(conn, self.t, now=NOW)
        self.assertEqual((first["stuck"], first["notified"]), (1, 2))
        self.assertEqual(again["notified"], 0)  # dedupe on the jsonb marker works
        self.assertEqual(self._count("monitor_stuck_tasks"), 2)
        with db_session(tenant_id=self.t) as conn:
            nxt = check_stuck_tasks(conn, self.t, now=NOW + timedelta(days=1))
        self.assertEqual(nxt["notified"], 2)  # a new day is a new marker

    def test_site_down_dedupes_per_url_and_bucket_to_owners_only(self) -> None:
        from app.db import db_session
        from app.services.monitors import check_sites

        urls = ["https://a.example/x_y", "https://b.example/"]
        for _ in range(2):
            with db_session(tenant_id=self.t) as conn:
                out = check_sites(conn, self.t, urls, fetch=lambda u: 503, now=NOW)
        self.assertEqual(out["notified"], 0)
        self.assertEqual(self._count("monitor_site_down"), 2)  # 2 urls x 1 owner, not 2 x 2 members
        self.assertEqual(self._count("monitor_site_down", self.member), 0)

    def test_muted_type_and_quiet_hours_flag(self) -> None:
        from app.db import db_session
        from app.services.monitors import check_stuck_tasks

        self._stuck_task()
        self._admin(
            "INSERT INTO notification_prefs (tenant_id, user_id, notification_type, enabled, updated_at) VALUES (%s, %s, 'monitor_stuck_tasks', 0, now())",
            (self.t, self.member),
        )
        for k, v in (("quiet_enabled", "1"), ("quiet_start", "00:00"), ("quiet_end", "23:59"), ("quiet_tz", "UTC")):
            self._admin(
                "INSERT INTO user_settings (user_id, tenant_id, key, value, updated_at) VALUES (%s, %s, %s, %s, now())",
                (self.owner, self.t, k, v),
            )
        with db_session(tenant_id=self.t) as conn:
            out = check_stuck_tasks(conn, self.t, now=NOW)
        self.assertEqual(out["notified"], 1)  # the member muted it
        row = self._admin("SELECT payload FROM notifications WHERE tenant_id = %s", (self.t,))[0]
        self.assertTrue(row["payload"].get("quiet"))  # jsonb comes back as a dict

    def test_backup_monitor_alerts_owners_only_and_dedupes(self) -> None:
        from app.db import db_session
        from app.services.monitors import check_backup

        env = {"A30_BACKUP_REPORT_TOKEN": "t" * 24, "A30_BACKUP_REPORT_TENANT_ID": self.t}
        with mock.patch.dict(os.environ, env):
            with db_session(tenant_id=self.t) as conn:
                first = check_backup(conn, self.t, now=NOW)  # no report yet
            with db_session(tenant_id=self.t) as conn:
                again = check_backup(conn, self.t, now=NOW)
            self.assertEqual((first["problem"], first["notified"], again["notified"]), (1, 1, 0))
            self.assertEqual(self._count("monitor_backup", self.owner), 1)
            self.assertEqual(self._count("monitor_backup", self.member), 0)
            # a fresh good report clears the problem
            self._admin(
                "INSERT INTO audit_events (id, tenant_id, actor_type, action, resource_type, outcome, metadata, occurred_at) VALUES (%s, %s, 'system', 'backup.reported', 'backup', 'success', '{}'::jsonb, %s)",
                (str(uuid4()), self.t, NOW - timedelta(hours=1)),
            )
            with db_session(tenant_id=self.t) as conn:
                ok = check_backup(conn, self.t, now=NOW)
            self.assertEqual(ok["problem"], 0)

    def test_backup_report_route_failure_and_success_rows_on_postgres(self) -> None:
        """POST /ops/backup-report writes an audit_events row; the outcome must satisfy the PG check constraint."""
        from fastapi.testclient import TestClient

        from app.backup_status import latest_report
        from app.db import db_session
        from app.main import app

        token = "r" * 32
        env = {"A30_BACKUP_REPORT_TOKEN": token, "A30_BACKUP_REPORT_TENANT_ID": self.t}
        with mock.patch.dict(os.environ, env):
            client = TestClient(app)
            hdr = {"Authorization": f"Bearer {token}"}
            bad = client.post("/api/v1/ops/backup-report", json={"ok": False}, headers=hdr)
            self.assertEqual(bad.status_code, 201, bad.text)
            with db_session(tenant_id=self.t) as conn:
                rep = latest_report(conn, self.t)
            self.assertFalse(rep["ok"])
            self.assertIsNotNone(rep["at"].tzinfo)
            good = client.post("/api/v1/ops/backup-report", json={"ok": True, "bytes": 10, "table_data_entries": 3, "sha256": "a" * 64}, headers=hdr)
            self.assertEqual(good.status_code, 201, good.text)
            with db_session(tenant_id=self.t) as conn:
                self.assertTrue(latest_report(conn, self.t)["ok"])

    def test_budget_warning_fires_once_per_month_per_member(self) -> None:
        from app.db import db_session
        from app.services.budget_warnings import check_tenant_budget

        self._admin(
            "INSERT INTO tenant_budgets (id, tenant_id, monthly_limit_usd, warn_threshold_pct) VALUES (%s, %s, 10, 70)",
            (str(uuid4()), self.t),
        )
        self._admin(
            "INSERT INTO usage_records (id, tenant_id, provider, model, cost_usd, created_at, is_actual) VALUES (%s, %s, 'p', 'm', 8, %s, true), (%s, %s, 'p', 'm', 50, %s, false)",
            (str(uuid4()), self.t, NOW - timedelta(days=1), str(uuid4()), self.t, NOW - timedelta(days=1)),
        )  # the estimated 50 must not count
        with db_session(tenant_id=self.t) as conn:
            first = check_tenant_budget(conn, self.t, now=NOW)
        with db_session(tenant_id=self.t) as conn:
            again = check_tenant_budget(conn, self.t, now=NOW)
        self.assertEqual(first["warned"], 2)
        self.assertEqual(first["pct"], 80.0)
        self.assertEqual(again["warned"], 0)
        self.assertEqual(self._count("budget_warning"), 2)
        with db_session(tenant_id=self.t) as conn:
            nxt = check_tenant_budget(conn, self.t, now=datetime(2027, 1, 2, tzinfo=timezone.utc))
        self.assertEqual(nxt.get("warned", 0), 0)  # new month, no spend yet

    def test_run_passes_under_rls_with_per_tenant_context(self) -> None:
        from app.services.budget_warnings import run_budget_warnings
        from app.services.monitors import run_monitors

        self._stuck_task()
        stats = run_monitors(urls=[], now=NOW)
        self.assertGreaterEqual(stats["tenants"], 1)
        self.assertEqual(self._count("monitor_stuck_tasks"), 2)
        self.assertGreaterEqual(run_budget_warnings(now=NOW)["tenants"], 1)

    def test_other_tenants_rows_are_invisible_in_the_dedupe_scan(self) -> None:
        from app.db import db_session

        other = str(uuid4())
        self._admin("INSERT INTO tenants (id, slug, name) VALUES (%s, %s, 'O')", (other, f"o-{other[:8]}"))
        self._admin(
            "INSERT INTO notifications (id, tenant_id, user_id, notification_type, title, payload) VALUES (%s, %s, %s, 'monitor_stuck_tasks', 't', %s::jsonb)",
            (str(uuid4()), other, self.owner, '{"day": "2026-12-04"}'),
        )
        with db_session(tenant_id=self.t) as conn:
            n = conn.execute("SELECT count(*) AS n FROM notifications WHERE notification_type = 'monitor_stuck_tasks'").fetchone()["n"]
        self.assertEqual(int(n), 0)


if __name__ == "__main__":
    unittest.main()
