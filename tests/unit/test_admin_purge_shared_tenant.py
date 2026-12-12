"""purge_user must never purge a tenant that still has other members.

Simulates FORCE RLS: rows of a tenant are only visible while that tenant's
context is set. A membership count run under the wrong context sees zero rows.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api",):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from app.services.admin_purge import purge_user  # noqa: E402


class _Result:
    def __init__(self, rows):
        self._rows = rows

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)


class FakeRLSConn:
    """In-memory tables with Postgres FORCE-RLS visibility rules."""

    dialect = "postgresql"

    def __init__(self):
        # The shared tenant is listed first so it is NOT the last context set
        # by the probe loop: a count run under a stale context sees 0 rows.
        self.tenants = [{"id": "t-shared"}, {"id": "t-solo"}]
        self.memberships = [
            {"tenant_id": "t-shared", "user_id": "u-victim"},
            {"tenant_id": "t-shared", "user_id": "u-other"},
            {"tenant_id": "t-solo", "user_id": "u-victim"},
        ]
        self.projects = [
            {"tenant_id": "t-shared", "name": "shared-data"},
            {"tenant_id": "t-solo", "name": "solo-data"},
        ]
        self.users = [{"id": "u-victim"}, {"id": "u-other"}]
        self.email_login_codes = [{"email": "victim@example.com"}]
        self._tenant_ctx = None

    def set_tenant_context(self, tid):
        self._tenant_ctx = tid

    def set_user_context(self, uid):
        pass

    def _visible(self, rows):
        return [r for r in rows if r.get("tenant_id") == self._tenant_ctx]

    def execute(self, sql, params=()):
        s = " ".join(str(sql).split()).lower()
        if s.startswith(("savepoint", "release savepoint", "rollback to savepoint")):
            return _Result([])
        if "information_schema" in s:
            (column,) = params
            tables = {"tenant_id": ["projects"], "user_id": [], "owner_id": [], "created_by": []}
            return _Result([{"table_name": t} for t in tables.get(column, [])])
        if "from pg_constraint" in s:
            return _Result([])  # no extra user-referencing columns in this fake schema
        if s.startswith("select count(*) as n from audit_events"):
            return _Result([{"n": 0}])
        if s.startswith("select id from tenants"):
            return _Result(list(self.tenants))
        if s.startswith("select 1 as x from tenant_memberships"):
            (user_id,) = params
            return _Result([{"x": 1}] if any(r["user_id"] == user_id for r in self._visible(self.memberships)) else [])
        if s.startswith("select count(*) as n from tenant_memberships"):
            (tid,) = params
            visible = self._visible(self.memberships) if tid == self._tenant_ctx else []
            return _Result([{"n": len(visible)}])
        if s.startswith('delete from "projects"'):
            (tid,) = params
            assert tid == self._tenant_ctx, "purge_tenant must set the tenant context"
            self.projects = [r for r in self.projects if r["tenant_id"] != tid]
            return _Result([])
        if s.startswith("delete from tenant_memberships"):
            (user_id,) = params
            self.memberships = [
                r for r in self.memberships
                if not (r["user_id"] == user_id and r["tenant_id"] == self._tenant_ctx)
            ]
            return _Result([])
        if s.startswith("delete from tenants"):
            (tid,) = params
            self.tenants = [t for t in self.tenants if t["id"] != tid]
            return _Result([])
        if s.startswith("delete from email_login_codes"):
            (email,) = params
            self.email_login_codes = [r for r in self.email_login_codes if r["email"] != email]
            return _Result([])
        if s.startswith("delete from mail_deliveries"):
            return _Result([])
        if s.startswith("delete from users"):
            (uid,) = params
            self.users = [u for u in self.users if u["id"] != uid]
            return _Result([])
        raise AssertionError(f"unexpected SQL: {sql}")


class TestPurgeUserSharedTenant(unittest.TestCase):
    def test_shared_tenant_and_its_data_survive(self):
        conn = FakeRLSConn()
        purge_user(conn, "u-victim", "victim@example.com")

        tenant_ids = sorted(t["id"] for t in conn.tenants)
        self.assertEqual(tenant_ids, ["t-shared"], "shared tenant must not be purged")
        self.assertEqual([p["name"] for p in conn.projects], ["shared-data"], "shared tenant data must survive")
        self.assertEqual(
            sorted((m["tenant_id"], m["user_id"]) for m in conn.memberships),
            [("t-shared", "u-other")],
            "only the victim's memberships are removed",
        )
        self.assertEqual([u["id"] for u in conn.users], ["u-other"])
        self.assertEqual(conn.email_login_codes, [])


if __name__ == "__main__":
    unittest.main()
