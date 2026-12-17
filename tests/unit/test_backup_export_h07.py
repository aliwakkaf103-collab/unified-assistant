from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

TEST_DB_FILE = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
TEST_DB_FILE.close()
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_FILE.name}"
os.environ["APP_ENV"] = "development"
os.environ["A30_LOCKDOWN"] = "false"

from uuid import uuid4  # noqa: E402
from app.db import get_connection, init_db  # noqa: E402
from app.helpers import utc_now  # noqa: E402
import importlib.util  # noqa: E402


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT_DIR / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod
import json  # noqa: E402
import stat  # noqa: E402

mod = load_script("backup_export")


class TestBackup(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db(os.environ["DATABASE_URL"])
        cls.conn = get_connection()

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()
        os.path.exists(TEST_DB_FILE.name) and os.remove(TEST_DB_FILE.name)

    def test_secrets_never_exported(self):
        payload = mod.export(self.conn)
        text = json.dumps(payload, default=str)
        self.assertGreaterEqual(payload["counts"]["users"], 1)
        self.assertNotIn("password_hash", text)
        self.assertNotIn("argon2", text)
        for table in ("refresh_tokens", "oauth_tokens", "password_reset_tokens", "email_login_codes", "invite_codes"):
            self.assertNotIn(table, payload["tables"])

    def test_every_table_is_exported_or_explicitly_excluded(self):
        if self.conn.dialect == "postgresql":
            names = {r["tablename"] for r in self.conn.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'").fetchall()}
            names -= {"alembic_version"}
        else:
            names = {r["name"] for r in self.conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            names -= {n for n in names if n.startswith("sqlite_")}
        covered = set(mod.EXPORT_TABLES) | set(mod.EXPORT_EXCLUDED)
        self.assertEqual(sorted(names - covered), [], "new table: add it to EXPORT_TABLES or EXPORT_EXCLUDED (with a reason)")
        self.assertEqual(sorted(set(mod.EXPORT_TABLES) & set(mod.EXPORT_EXCLUDED)), [])

    def test_new_tables_export_and_credentials_stay_out(self):
        payload = mod.export(self.conn)
        for table in ("contacts", "task_comments", "user_settings"):
            self.assertIn(table, payload["tables"])
        self.assertTrue(all(t not in payload["tables"] for t in ("tool_connections", "device_tokens")))

    def test_operational_review_and_receipt_journals_are_explicitly_not_portable(self):
        payload = mod.export(self.conn)
        for table in ("gmail_draft_reviews", "telegram_pilot_receipts"):
            self.assertTrue(mod.EXPORT_EXCLUDED[table], table)
            self.assertNotIn(table, payload["tables"])
            self.assertNotIn(table, payload["counts"])

    def test_user_scoped_tables_filtered_by_tenant_membership(self):
        tid = self.conn.execute("SELECT id FROM tenants LIMIT 1").fetchone()["id"]
        payload = mod.export(self.conn, tid)
        self.assertIn("contacts", payload["tables"])

    def test_tenant_filter(self):
        tid = self.conn.execute("SELECT id FROM tenants LIMIT 1").fetchone()["id"]
        payload = mod.export(self.conn, tid)
        self.assertEqual(payload["counts"]["tasks"], len(payload["tables"]["tasks"]))
        for row in payload["tables"]["projects"]:
            self.assertEqual(row["tenant_id"], tid)
        self.assertEqual(mod.export(self.conn, str(uuid4()))["counts"]["projects"], 0)  # unknown tenant, uuid type on PG

    def test_file_mode_0600(self):
        path = Path(tempfile.mkdtemp()) / "b.json"
        mod.write_private(path, {"a": 1})
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertEqual(json.loads(path.read_text()), {"a": 1})

    def test_clean_row(self):
        self.assertEqual(mod.clean_row({"id": 1, "password_hash": "x", "embedding": "[1]", "api_token": "t", "name": "n"}), {"id": 1, "name": "n"})


if __name__ == "__main__":
    unittest.main()
