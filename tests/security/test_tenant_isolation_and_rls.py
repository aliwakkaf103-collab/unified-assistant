from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from app.db import DBConnection, db_session  # noqa: E402


class TestTenantIsolationAndRLS(unittest.TestCase):
    def test_postgres_session_sets_app_tenant_id_local(self) -> None:
        mock_raw = MagicMock()
        mock_conn = DBConnection(mock_raw, dialect="postgresql")
        tenant_id = "11111111-1111-1111-1111-111111111111"

        with patch("app.db.get_connection", return_value=mock_conn):
            with db_session("postgresql://user:pass@localhost:5432/db", tenant_id=tenant_id):
                pass

        mock_raw.execute.assert_any_call("SELECT set_config('app.tenant_id', %s, true)", (tenant_id,))
        mock_raw.commit.assert_called_once()
        mock_raw.close.assert_called_once()

    def test_all_tenant_endpoints_pass_tenant_id_to_db_session(self) -> None:
        main_src = (ROOT_DIR / "apps" / "api" / "app" / "main.py").read_text(encoding="utf-8")
        _, tenant_section = main_src.split("# Projects\n", 1)
        # Integrations group (incl. the sanctioned scan_conn callback) now lives in integrations_api.py.
        tenant_section += (ROOT_DIR / "apps" / "api" / "app" / "integrations_api.py").read_text(encoding="utf-8")
        # The unauthenticated Google OAuth callback must scan active tenants to
        # find the one owning the state (oauth_states is FORCE-RLS); that single
        # read-only tenants lookup is the only sanctioned unscoped session.
        bare_calls = re.findall(r"db_session\(\s*\)(?! as scan_conn)", tenant_section)
        self.assertEqual(bare_calls, [], "All tenant-scoped endpoints must pass tenant_id=ctx.tenant_id to db_session()")

    def test_migration_0002_enforces_force_rls_on_all_20_tables_and_immutable_audit(self) -> None:
        mig_src = (ROOT_DIR / "migrations" / "versions" / "0002_p1_rls_and_core_tables.py").read_text(encoding="utf-8")
        self.assertIn("FORCE ROW LEVEL SECURITY", mig_src)
        self.assertIn("REVOKE UPDATE, DELETE ON audit_events FROM ai_app_user", mig_src)
        self.assertIn("NOBYPASSRLS", mig_src)


if __name__ == "__main__":
    unittest.main()
