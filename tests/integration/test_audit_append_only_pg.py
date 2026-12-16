"""N9: audit_events is append-only for the runtime role, verified on real PostgreSQL.

Two layers make audit_events append-only: migrations 0002/0008 (and the restore regrant
script) revoke UPDATE and DELETE from ai_app_user, and the prevent_audit_mutation trigger
rejects UPDATE/DELETE for every role including the owner, so a compromised runtime session
cannot rewrite or erase audit history. Nothing in the runtime updates or deletes audit rows (verified by grep over
apps/, packages/, migrations/). This test proves the revoke is actually in force on a
migrated database: as ai_app_user with the tenant GUC set (so FORCE RLS admits the rows),
SELECT and INSERT work while UPDATE and DELETE raise insufficient_privilege.

Skipped unless TEST_POSTGRES_URL (owner connection) and POSTGRES_APP_PASSWORD are set; the
postgres-rls-integration CI job sets both. Verified locally against PostgreSQL 16.
"""
from __future__ import annotations

import os
import unittest
from urllib.parse import quote, urlsplit, urlunsplit
from uuid import uuid4

TEST_PG_URL = os.getenv("TEST_POSTGRES_URL")
APP_PW = os.getenv("POSTGRES_APP_PASSWORD")


def _runtime_url() -> str:
    """TEST_POSTGRES_URL with the credentials swapped to the runtime role."""
    parts = urlsplit(TEST_PG_URL)
    auth = f"ai_app_user:{quote(APP_PW or '', safe='')}"
    host = parts.hostname or ""
    port = f":{parts.port}" if parts.port else ""
    netloc = f"{auth}@{host}{port}" if host else f"{auth}@"
    return urlunsplit(("postgresql", netloc, parts.path, parts.query, ""))


@unittest.skipUnless(TEST_PG_URL and APP_PW, "TEST_POSTGRES_URL/POSTGRES_APP_PASSWORD not set; skipping append-only PG test")
class TestAuditEventsAppendOnly(unittest.TestCase):
    def setUp(self) -> None:
        import psycopg

        self.tenant = str(uuid4())
        with psycopg.connect(TEST_PG_URL, autocommit=True) as owner:
            owner.execute("INSERT INTO tenants (id, slug, name) VALUES (%s, %s, 'N9')", (self.tenant, f"n9-{self.tenant[:8]}"))
            owner.execute(
                "INSERT INTO audit_events (tenant_id, actor_type, actor_id, action, resource_type, resource_id, outcome)"
                " VALUES (%s, 'system', NULL, 'n9.probe', 'probe', NULL, 'success')",
                (self.tenant,),
            )

    # Nothing is cleaned up: the prevent_audit_mutation trigger blocks DELETE on
    # audit_events even for the owner, and the tenant row is referenced by those audit
    # rows via FK. Seeded rows use unique n9.* action names and a fresh tenant id per
    # run, so they never collide (same convention as test_postgres_new_sql.py).

    def test_runtime_role_select_insert_ok_update_delete_denied(self) -> None:
        import psycopg
        from psycopg import errors

        with psycopg.connect(_runtime_url(), autocommit=True) as app:
            # FORCE RLS admits only rows of the GUC tenant; set it so any denial below is
            # the REVOKE (insufficient_privilege), not row-level security.
            app.execute("SELECT set_config('app.tenant_id', %s, false)", (self.tenant,))

            rows = app.execute(
                "SELECT count(*) FROM audit_events WHERE tenant_id = %s AND action = 'n9.probe'", (self.tenant,)
            ).fetchone()
            self.assertEqual(rows[0], 1, "runtime role cannot SELECT audit_events")

            app.execute(
                "INSERT INTO audit_events (tenant_id, actor_type, actor_id, action, resource_type, resource_id, outcome)"
                " VALUES (%s, 'system', NULL, 'n9.probe2', 'probe', NULL, 'success')",
                (self.tenant,),
            )

            with self.assertRaises(errors.InsufficientPrivilege, msg="UPDATE on audit_events was not revoked"):
                app.execute("UPDATE audit_events SET outcome = 'tampered' WHERE tenant_id = %s", (self.tenant,))
            with self.assertRaises(errors.InsufficientPrivilege, msg="DELETE on audit_events was not revoked"):
                app.execute("DELETE FROM audit_events WHERE tenant_id = %s", (self.tenant,))


if __name__ == "__main__":
    unittest.main()
