from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from app.db import _translate_qmark_to_pyformat, db_session, get_connection, init_db  # noqa: E402


class TestDBLayer(unittest.TestCase):
    def test_qmark_translation_preserves_quoted_literals(self) -> None:
        sql = "SELECT * FROM tasks WHERE tenant_id = ? AND title = 'what?' AND status = ?"
        self.assertEqual(
            _translate_qmark_to_pyformat(sql),
            "SELECT * FROM tasks WHERE tenant_id = %s AND title = 'what?' AND status = %s",
        )

    def test_sqlite_forbidden_in_production(self) -> None:
        with patch.dict(os.environ, {"APP_ENV": "production", "DATABASE_URL": "sqlite:///./test.db"}):
            with self.assertRaises(RuntimeError):
                get_connection("sqlite:///./test.db")

    def test_init_db_creates_all_core_and_p1_tables(self) -> None:
        tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        tmp.close()
        try:
            url = f"sqlite:///{tmp.name}"
            init_db(url)
            with db_session(url) as conn:
                rows = conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
                tables = {r["name"] for r in rows}
                expected = {
                    "tenants", "users", "tenant_memberships", "projects",
                    "agent_definitions", "agent_instances", "tasks", "task_dependencies",
                    "conversations", "messages", "memory_items", "tool_connections",
                    "approval_requests", "audit_events", "outbox_events", "idempotency_records",
                    "refresh_tokens", "devices", "documents", "document_chunks",
                    "skills", "notifications", "usage_records",
                }
                self.assertTrue(expected.issubset(tables), f"Missing tables: {expected - tables}")
        finally:
            if os.path.exists(tmp.name):
                os.remove(tmp.name)

    def test_migration_0002_syntax_and_rls_clauses(self) -> None:
        mig_path = ROOT_DIR / "migrations" / "versions" / "0002_p1_rls_and_core_tables.py"
        content = mig_path.read_text(encoding="utf-8")
        compile(content, str(mig_path), "exec")
        self.assertIn("FORCE ROW LEVEL SECURITY", content)
        self.assertIn("ai_app_user", content)
        self.assertIn("WITH CHECK", content)


if __name__ == "__main__":
    unittest.main()
