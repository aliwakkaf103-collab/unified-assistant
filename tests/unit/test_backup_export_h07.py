from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from io import StringIO
from threading import Barrier
from unittest.mock import patch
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
        payload = mod._export_tables(self.conn, all_tenants=True)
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
        payload = mod._export_tables(self.conn, all_tenants=True)
        for table in ("contacts", "task_comments", "user_settings"):
            self.assertIn(table, payload["tables"])
        self.assertTrue(all(t not in payload["tables"] for t in ("tool_connections", "device_tokens")))

    def test_operational_review_and_receipt_journals_are_explicitly_not_portable(self):
        payload = mod._export_tables(self.conn, all_tenants=True)
        for table in ("gmail_draft_reviews", "telegram_pilot_receipts"):
            self.assertTrue(mod.EXPORT_EXCLUDED[table], table)
            self.assertNotIn(table, payload["tables"])
            self.assertNotIn(table, payload["counts"])

    def test_tenant_filter(self):
        tid = self.conn.execute("SELECT id FROM tenants LIMIT 1").fetchone()["id"]
        payload = mod._export_tables(self.conn, tenant_id=tid)
        self.assertEqual(payload["counts"]["tasks"], len(payload["tables"]["tasks"]))
        for row in payload["tables"]["projects"]:
            self.assertEqual(row["tenant_id"], tid)
        with self.assertRaisesRegex(ValueError, "not found"):
            mod._export_tables(self.conn, tenant_id=str(uuid4()))

    def test_tenant_export_scopes_tenants_and_users_on_multi_tenant_database(self):
        with tempfile.TemporaryDirectory() as scratch:
            url = f"sqlite:///{Path(scratch) / 'scope.db'}"
            init_db(url)
            conn = get_connection(url)
            try:
                tenant_a, tenant_b, member_a, member_b, shared, invited, revoked, disabled, contact = [str(uuid4()) for _ in range(9)]
                for tenant, slug in ((tenant_a, "fixture-a"), (tenant_b, "fixture-b")):
                    conn.execute("INSERT INTO tenants(id,slug,name,created_at,updated_at) VALUES (?,?,?,?,?)",
                                 (tenant, slug, slug, utc_now(), utc_now()))
                members = (member_a, member_b, shared, invited, revoked, disabled)
                for uid in members:
                    conn.execute("INSERT INTO users(id,email,display_name,password_hash,status,created_at,updated_at) VALUES (?,?,?,?,?,?,?)",
                                 (uid, f"{uid}@example.test", "Synthetic member", "not-a-password",
                                  "disabled" if uid == disabled else "active", utc_now(), utc_now()))
                memberships = ((tenant_a, member_a, "active"), (tenant_b, member_b, "active"),
                               (tenant_a, shared, "active"), (tenant_b, shared, "active"),
                               (tenant_a, invited, "invited"), (tenant_a, revoked, "revoked"), (tenant_a, disabled, "active"))
                for tenant, uid, status in memberships:
                    conn.execute("INSERT INTO tenant_memberships(id,tenant_id,user_id,role,status,created_at) VALUES (?,?,?,?,?,?)",
                                 (str(uuid4()), tenant, uid, "member", status, utc_now()))
                conn.execute("INSERT INTO contacts (id,user_id,name,created_at,updated_at) VALUES (?,?,?,?,?)",
                             (contact, shared, "Private synthetic contact", utc_now(), utc_now()))
                conn.execute("INSERT INTO contact_tags (contact_id,user_id,tag,created_at) VALUES (?,?,?,?)",
                             (contact, shared, "private synthetic tag", utc_now()))
                for tenant, expected in ((tenant_a, {member_a, shared}), (tenant_b, {member_b, shared})):
                    data = mod._export_tables(conn, tenant_id=tenant)
                    tables = data["tables"]
                    self.assertEqual({r["id"] for r in tables["tenants"]}, {tenant})
                    self.assertEqual({r["id"] for r in tables["users"]}, expected)
                    self.assertTrue(all(set(r) == {"id"} for r in tables["users"]))
                    self.assertEqual({r["user_id"] for r in tables["tenant_memberships"]}, expected)
                    for table in ("contacts", "contact_tags"):
                        self.assertNotIn(table, tables)
                        self.assertNotIn(table, data["counts"])
                with self.assertRaisesRegex(ValueError, "not found"):
                    mod._export_tables(conn, tenant_id=str(uuid4()))
                with self.assertRaisesRegex(ValueError, "UUID"):
                    mod._export_tables(conn, tenant_id="invalid")
                all_tables = mod._export_tables(conn, all_tenants=True)["tables"]
                self.assertTrue({tenant_a, tenant_b} <= {r["id"] for r in all_tables["tenants"]})
                self.assertTrue(set(members) <= {r["id"] for r in all_tables["users"]})
                self.assertEqual(len(all_tables["contacts"]), 1)
                self.assertEqual(len(all_tables["contact_tags"]), 1)
            finally:
                conn.close()

    def test_invalid_cli_scope_never_writes_an_export(self):
        with tempfile.TemporaryDirectory() as scratch:
            out = Path(scratch) / "should-not-exist.json"
            test_url = f"sqlite:///{Path(scratch) / 'guard.db'}"
            init_db(test_url)
            for flags in ((), ("--tenant", ""), ("--tenant",), ("--tennant", "fixture"),
                          ("--tenant", "invalid"), ("--tenant", str(uuid4())),
                          ("--tenant", "a", "--tenant", "b"), ("--tenant", str(uuid4()), "--all-tenants")):
                with self.subTest(flags=flags):
                    r = subprocess.run([sys.executable, str(ROOT_DIR / "scripts" / "backup_export.py"), str(out), "--database", str(Path(scratch) / "guard.db"), *flags],
                                       env=dict(os.environ, DATABASE_URL=test_url), text=True, capture_output=True, timeout=15)
                    self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
                    self.assertFalse(out.exists())

    def test_cli_all_tenants_requires_an_explicit_database_and_writes_private_json(self):
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch) / "all.json"
            url = f"sqlite:///{Path(scratch) / 'explicit.db'}"
            init_db(url)
            cmd = [sys.executable, str(ROOT_DIR / "scripts" / "backup_export.py"), str(path), "--database", str(Path(scratch) / "explicit.db"), "--all-tenants"]
            env = dict(os.environ)
            env.pop("DATABASE_URL", None)
            refused = subprocess.run(cmd, env=env, text=True, capture_output=True, timeout=15)
            self.assertEqual(refused.returncode, 2, refused.stderr)
            self.assertFalse(path.exists())
            run = subprocess.run(cmd, env=dict(env, DATABASE_URL=url), text=True, capture_output=True, timeout=15)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            archive = json.loads(path.read_text())
            self.assertIsNone(archive["tenant_id"])
            self.assertIn("contacts", archive["tables"])

    def test_file_not_published_on_serialization_error_or_shared_directory(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            invalid = {}
            invalid["cycle"] = invalid
            with self.assertRaises(ValueError):
                mod.write_private(root / "failed.json", invalid)
            self.assertEqual(list(root.iterdir()), [])
            root.chmod(0o777)
            try:
                with self.assertRaises(PermissionError):
                    mod.write_private(root / "unsafe.json", {"a": 1})
                self.assertEqual(list(root.iterdir()), [])
            finally:
                root.chmod(0o700)

    def test_file_is_private_and_existing_paths_are_not_overwritten(self):
        with tempfile.TemporaryDirectory() as scratch:
            path = Path(scratch) / "b.json"
            mod.write_private(path, {"a": 1})
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            self.assertEqual(json.loads(path.read_text()), {"a": 1})
            path.chmod(0o644)
            with self.assertRaises(FileExistsError):
                mod.write_private(path, {"a": 2})
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o644)
            self.assertEqual(json.loads(path.read_text()), {"a": 1})
            link = Path(scratch) / "link.json"
            link.symlink_to(path)
            with self.assertRaises(FileExistsError):
                mod.write_private(link, {"a": 3})
            self.assertTrue(link.is_symlink())
            self.assertEqual(sorted(p.name for p in Path(scratch).iterdir()), ["b.json", "link.json"])

    def test_internal_export_demands_an_explicit_scope(self):
        with self.assertRaisesRegex(ValueError, "explicitly select"):
            mod._export_tables(self.conn)
        with self.assertRaisesRegex(ValueError, "explicitly select"):
            mod._export_tables(self.conn, tenant_id=str(uuid4()), all_tenants=True)

    def test_missing_sqlite_input_does_not_create_directories_or_database(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            missing = root / "missing" / "nowhere.db"
            result = subprocess.run(
                [sys.executable, str(ROOT_DIR / "scripts" / "backup_export.py"), str(root / "export.json"),
                 "--database", str(missing), "--all-tenants"],
                env=dict(os.environ, DATABASE_URL=f"sqlite:///{missing}"), capture_output=True, text=True, timeout=15,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(list(root.iterdir()), [])

    def test_connection_exception_never_exposes_a_fake_dsn(self):
        fake = "postgresql://fake:fake-credential@not-a-host.invalid/not-a-db"
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            stderr = StringIO()
            with patch.dict(os.environ, {"DATABASE_URL": fake}), patch.object(mod, "open_operator_database", side_effect=ValueError(fake)), patch.object(sys, "stderr", stderr):
                rc = mod.main([str(root / "export.json"), "--database", "not-a-db", "--all-tenants"])
            self.assertEqual(rc, 1)
            self.assertEqual(stderr.getvalue().strip(), "Export refused: could not read the selected database safely.")
            self.assertEqual(list(root.iterdir()), [])

    def test_read_only_sqlite_export_includes_committed_wal_rows(self):
        with tempfile.TemporaryDirectory() as scratch:
            source = Path(scratch) / "wal-fixture.db"
            url = f"sqlite:///{source}"
            init_db(url)
            actor = sqlite3.connect(source)
            try:
                self.assertEqual(actor.execute("PRAGMA journal_mode=WAL").fetchone()[0], "wal")
                actor.execute("PRAGMA wal_autocheckpoint=0")
                tenant = str(uuid4())
                actor.execute("INSERT INTO tenants (id,slug,name,created_at,updated_at) VALUES (?,?,?,?,?)",
                              (tenant, "wal-fixture", "Synthetic WAL tenant", utc_now(), utc_now()))
                actor.commit()
                self.assertTrue(source.with_name(source.name + "-wal").is_file())
                reader = mod.open_operator_database(url)
                try:
                    with self.assertRaisesRegex(sqlite3.OperationalError, "readonly"):
                        reader.execute("CREATE TABLE refused_write (id INTEGER)")
                    reader.rollback()
                    payload = mod.export_snapshot(reader, str(source), tenant_id=tenant)
                    self.assertEqual([r["id"] for r in payload["tables"]["tenants"]], [tenant])
                finally:
                    reader.close()
            finally:
                actor.close()

    def test_sqlite_wal_open_failure_never_produces_an_archive(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            source = root / "existing-wal-fixture.db"
            source.touch()
            path = root / "refused.json"
            with patch.dict(os.environ, {"DATABASE_URL": f"sqlite:///{source}"}), patch.object(
                mod.sqlite3, "connect", side_effect=sqlite3.OperationalError("simulated WAL sidecar unavailable")
            ), patch.object(sys, "stderr", StringIO()) as stderr:
                rc = mod.main([str(path), "--database", str(source), "--all-tenants"])
            self.assertEqual(rc, 1)
            self.assertEqual(stderr.getvalue().strip(), "Export refused: could not read the selected database safely.")
            self.assertEqual(list(root.iterdir()), [source])

    def test_directory_fsync_failure_removes_new_archive_when_cleanup_succeeds(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            real_fsync = os.fsync
            path = root / "not-durable.json"

            def fail_directory(fd):
                if stat.S_ISDIR(os.fstat(fd).st_mode):
                    raise OSError("synthetic directory fsync error")
                real_fsync(fd)

            with patch.object(mod.os, "fsync", side_effect=fail_directory):
                with self.assertRaisesRegex(OSError, "directory fsync"):
                    mod.write_private(path, {"synthetic": True})
            self.assertEqual(list(root.iterdir()), [])

    def test_temp_cleanup_failure_reports_refusal_even_if_names_remain(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            source = root / "source.db"
            target = root / "do-not-use.json"
            url = f"sqlite:///{source}"
            init_db(url)
            real_unlink = os.unlink

            def fail_temp(path, *args, **kwargs):
                if isinstance(path, str) and path.startswith(".backup-"):
                    raise OSError("synthetic temp cleanup error")
                return real_unlink(path, *args, **kwargs)

            with patch.dict(os.environ, {"DATABASE_URL": url}), patch.object(mod.os, "unlink", side_effect=fail_temp), patch.object(sys, "stderr", StringIO()) as stderr:
                rc = mod.main([str(target), "--database", str(source), "--all-tenants"])
            self.assertEqual(rc, 1)
            self.assertIn("Export refused", stderr.getvalue())
            leftovers = list(root.glob(".backup-*"))
            self.assertEqual(len(leftovers), 1)
            self.assertTrue(target.samefile(leftovers[0]))
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o600)

    def test_column_filter_does_not_scrub_free_text(self):
        note = "Synthetic note containing a fictional password"
        self.assertEqual(mod.clean_row({"password_hash": "not-real", "content": note}), {"content": note})

    def test_concurrent_output_never_replaces_the_winner(self):
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            path = root / "only-one.json"
            start = Barrier(2)

            def writer(n):
                start.wait(timeout=5)
                try:
                    mod.write_private(path, {"winner": n})
                except FileExistsError:
                    return None
                return n

            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(writer, (1, 2)))
            winners = [w for w in results if w is not None]
            self.assertEqual(len(winners), 1)
            self.assertEqual(json.loads(path.read_text()), {"winner": winners[0]})
            self.assertEqual(list(root.iterdir()), [path])

    def test_clean_row(self):
        self.assertEqual(mod.clean_row({"id": 1, "password_hash": "x", "embedding": "[1]", "api_token": "t", "name": "n"}), {"id": 1, "name": "n"})


if __name__ == "__main__":
    unittest.main()
