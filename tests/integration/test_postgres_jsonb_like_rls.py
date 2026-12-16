"""Live PostgreSQL check: jsonb LIKE search under tenant RLS.

Pairs a jsonb text search (`payload->>'note' LIKE ...`) with the row-level
security path every API query takes (`db_session` SET ROLE ai_app_user +
app.tenant_id). The point is the combination: a LIKE that would match another
tenant's row must still return only the current tenant's rows, and a session
without a tenant context must see nothing.

Runs only when TEST_POSTGRES_URL points at a migrated database (CI job
a30-postgres-tests.yml); skipped everywhere else.
"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from uuid import uuid4

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_PG_URL = os.getenv("TEST_POSTGRES_URL")


@unittest.skipUnless(TEST_PG_URL, "TEST_POSTGRES_URL not set; skipping live PostgreSQL jsonb/RLS integration test")
class TestPostgresJsonbLikeRLS(unittest.TestCase):
    def setUp(self) -> None:
        from unittest.mock import patch

        patcher = patch.dict(os.environ, {"A30_LOCKDOWN": "false", "A30_REQUIRE_REGISTRATION_CODE": "false"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_jsonb_like_search_returns_only_current_tenant_rows(self) -> None:
        import psycopg
        from psycopg.rows import dict_row
        from app.db import db_session

        t1, t2 = str(uuid4()), str(uuid4())
        u1, u2 = str(uuid4()), str(uuid4())
        n_match_t1, n_other_t1, n_match_t2 = str(uuid4()), str(uuid4()), str(uuid4())

        with psycopg.connect(TEST_PG_URL, row_factory=dict_row) as admin_conn:
            admin_conn.execute(
                "INSERT INTO tenants (id, slug, name) VALUES (%s, %s, %s), (%s, %s, %s)",
                (t1, f"t1-{t1[:8]}", "Tenant 1", t2, f"t2-{t2[:8]}", "Tenant 2"),
            )
            admin_conn.execute(
                "INSERT INTO users (id, email, display_name, password_hash) VALUES (%s, %s, %s, %s), (%s, %s, %s, %s)",
                (u1, f"u-{u1[:8]}@test.local", "Test User", "hash",
                 u2, f"u-{u2[:8]}@test.local", "Other User", "hash"),
            )
            admin_conn.execute(
                "INSERT INTO notifications (id, tenant_id, user_id, notification_type, title, payload) VALUES "
                "(%s, %s, %s, 'system', 'Invoice', %s::jsonb), "
                "(%s, %s, %s, 'system', 'Stretch', %s::jsonb), "
                "(%s, %s, %s, 'system', 'Invoice', %s::jsonb)",
                (
                    n_match_t1, t1, u1, '{"kind": "invoice", "note": "payment due soon"}',
                    n_other_t1, t1, u1, '{"kind": "reminder", "note": "stretch break"}',
                    n_match_t2, t2, u2, '{"kind": "invoice", "note": "payment due soon"}',
                ),
            )
            admin_conn.commit()

        # Tenant 1: the LIKE matches its own invoice row only - the reminder row
        # fails the LIKE, and Tenant 2's identical invoice row is hidden by RLS.
        with db_session(TEST_PG_URL, tenant_id=t1) as conn:
            rows = conn.execute(
                "SELECT id FROM notifications WHERE payload->>'note' LIKE ?",
                ("%payment due%",),
            ).fetchall()
            self.assertEqual([str(r["id"]) for r in rows], [n_match_t1])

            rows = conn.execute(
                "SELECT id FROM notifications WHERE payload::text LIKE ?",
                ('%"invoice"%',),
            ).fetchall()
            self.assertEqual([str(r["id"]) for r in rows], [n_match_t1])

        # Tenant 2 sees its own matching row, never Tenant 1's.
        with db_session(TEST_PG_URL, tenant_id=t2) as conn:
            rows = conn.execute(
                "SELECT id FROM notifications WHERE payload->>'note' LIKE ?",
                ("%payment due%",),
            ).fetchall()
            self.assertEqual([str(r["id"]) for r in rows], [n_match_t2])

        # No tenant context: the tenant_isolation policy compares against an unset
        # app.tenant_id, so even a matching LIKE returns nothing.
        with db_session(TEST_PG_URL) as conn:
            conn.set_user_context(u1)
            rows = conn.execute(
                "SELECT id FROM notifications WHERE payload->>'note' LIKE ?",
                ("%payment due%",),
            ).fetchall()
            self.assertEqual(rows, [])


if __name__ == "__main__":
    unittest.main()
