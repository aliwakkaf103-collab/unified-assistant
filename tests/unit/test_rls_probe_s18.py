"""S18: RLS probe suite.

Three layers:
1. Static: every table with a tenant_id column in the PG schema SQL and the migrations is
   enabled, forced and has a tenant policy somewhere in the migration chain.
2. SQLite (always runs): the emulated schema keeps tenant_id NOT NULL on every tenant table,
   its table set matches the PG migrations, and the API denies cross-tenant access with 404.
3. Live Postgres (runs only when TEST_POSTGRES_URL is set): scripts/rls_probe.py db.
"""
from __future__ import annotations

import importlib.util
import os
import re
import sqlite3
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
_DB_URL = f"sqlite:///{TEST_DB_FILE.name}"

from fastapi.testclient import TestClient  # noqa: E402
from app.db import get_connection, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rate_limit import api_rate_limiter, auth_rate_limiter  # noqa: E402

_spec = importlib.util.spec_from_file_location("rls_probe", ROOT_DIR / "scripts" / "rls_probe.py")
rls_probe = importlib.util.module_from_spec(_spec)
sys.modules["rls_probe"] = rls_probe
_spec.loader.exec_module(rls_probe)

MIGRATIONS = ROOT_DIR / "migrations" / "versions"
SCHEMA_SQL = ROOT_DIR / "migrations" / "sql" / "AI_PostgreSQL_Schema_v2_0.sql"

# Tables with no tenant_id column that the app role can read and write without RLS. Reported by
# S18 as gaps; this baseline makes any NEW tenant-less table or a regression show up as a failure.
# users, tenants and the auth tables are pre-tenant by design (login happens before a tenant is
# chosen). contacts is user-scoped and has no database-level isolation at all.
KNOWN_TENANTLESS_GAPS = {
    "contacts", "email_login_codes", "invite_codes", "mail_deliveries",
    "password_reset_tokens", "tenants", "users",
}
# Tenant tables that exist in the SQLite emulation only because the PG name differs or the table
# is created lazily. Keep empty unless a real difference is explained here.
SQLITE_ONLY_ALLOWED: set[str] = set()

_CREATE = re.compile(r"CREATE TABLE(?: IF NOT EXISTS)?\s+(\w+)\s*\((.*?)\n\s*\)\s*;", re.S | re.I)


def pg_tenant_tables() -> set[str]:
    found: set[str] = set()
    sources = [SCHEMA_SQL.read_text(encoding="utf-8")] + [p.read_text(encoding="utf-8") for p in sorted(MIGRATIONS.glob("*.py"))]
    for text in sources:
        for m in _CREATE.finditer(text):
            if re.search(r"\btenant_id\b", m.group(2)):
                found.add(m.group(1))
    # 0002 adds RLS to a list of tables that 0001 already created.
    text = (MIGRATIONS / "0002_p1_rls_and_core_tables.py").read_text(encoding="utf-8")
    block = re.search(r"TENANT_TABLES = \[(.*?)\]", text, re.S)
    found.update(re.findall(r'"(\w+)"', block.group(1)))
    return found


def migration_text() -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in sorted(MIGRATIONS.glob("*.py")))


class TestStaticRlsCoverage(unittest.TestCase):
    def test_enumeration_finds_the_known_tables(self) -> None:
        tables = pg_tenant_tables()
        for known in ("projects", "tasks", "messages", "memory_items", "audit_events", "plan_gates", "chat_attachments"):
            self.assertIn(known, tables)
        self.assertGreaterEqual(len(tables), 38)

    def test_every_tenant_table_is_enabled_forced_and_has_a_policy(self) -> None:
        text = migration_text()
        # Tables handled by a loop over TENANT_TABLES in 0002 get ENABLE, FORCE and tenant_isolation there.
        block = re.search(r"TENANT_TABLES = \[(.*?)\]", (MIGRATIONS / "0002_p1_rls_and_core_tables.py").read_text(encoding="utf-8"), re.S)
        looped = set(re.findall(r'"(\w+)"', block.group(1)))
        explicit_enable = set(re.findall(r"ALTER TABLE\s+(\w+)\s+ENABLE ROW LEVEL SECURITY", text, re.I))
        explicit_force = set(re.findall(r"ALTER TABLE\s+(\w+)\s+FORCE ROW LEVEL SECURITY", text, re.I))
        policy = set(re.findall(r"CREATE POLICY\s+tenant_isolation\s+ON\s+(\w+)", text, re.I))
        # The receipt ledger uses a different name for its tenant policy. Count it
        # only if the policy scopes both visible rows and writes to the tenant.
        receipt_tenant = "tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid"
        receipt_policy = (
            "CREATE POLICY telegram_pilot_tenant ON telegram_pilot_receipts "
            f"USING ({receipt_tenant}) WITH CHECK ({receipt_tenant});"
        )
        if receipt_policy in " ".join(text.split()):
            policy.add("telegram_pilot_receipts")
        # Later loops: `for tbl in (...)` lists of quoted names inside a migration that also forces RLS.
        for path in sorted(MIGRATIONS.glob("*.py")):
            body = path.read_text(encoding="utf-8")
            if re.search(r"for\s+tbl\s+in", body) and re.search(r"FORCE ROW LEVEL SECURITY", body, re.I):
                names = set(re.findall(r'"([a-z_]+)"', body))
                explicit_enable |= names
                explicit_force |= names
                policy |= names
        gaps = []
        for table in sorted(pg_tenant_tables()):
            enabled = table in explicit_enable or table in looped
            forced = table in explicit_force or table in looped
            has_policy = table in policy or table in looped
            if not (enabled and forced and has_policy):
                gaps.append((table, enabled, forced, has_policy))
        self.assertEqual(gaps, [], f"tenant tables missing ENABLE/FORCE/policy in migrations: {gaps}")


class TestSqliteEmulation(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._saved = {k: os.environ.get(k) for k in ("DATABASE_URL", "A30_LOCKDOWN", "A30_LOCKDOWN_ALLOWED_EMAILS")}
        os.environ["DATABASE_URL"] = _DB_URL
        os.environ["A30_LOCKDOWN"] = "false"
        os.environ.pop("A30_LOCKDOWN_ALLOWED_EMAILS", None)
        auth_rate_limiter.reset()
        api_rate_limiter.reset()
        init_db(_DB_URL)
        probe = get_connection()
        dialect = probe.dialect
        probe.close()
        if dialect != "sqlite":
            raise unittest.SkipTest("sqlite emulation checks apply only to the sqlite dialect")
        cls.client = TestClient(app, raise_server_exceptions=False)

    @classmethod
    def tearDownClass(cls) -> None:
        for k, v in cls._saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        auth_rate_limiter.reset()
        api_rate_limiter.reset()

    def test_sqlite_tenant_tables_keep_tenant_id_not_null(self) -> None:
        raw = sqlite3.connect(TEST_DB_FILE.name)
        try:
            tables = [r[0] for r in raw.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
            sqlite_tenant: dict[str, bool] = {}
            for t in tables:
                cols = raw.execute(f"PRAGMA table_info({t})").fetchall()
                for _, name, _, notnull, _, pk in cols:
                    if name == "tenant_id":
                        sqlite_tenant[t] = bool(notnull or pk)
        finally:
            raw.close()
        self.assertGreaterEqual(len(sqlite_tenant), 30)
        nullable = sorted(t for t, ok in sqlite_tenant.items() if not ok)
        self.assertEqual(nullable, [], f"tenant_id must be NOT NULL: {nullable}")
        extra = set(sqlite_tenant) - pg_tenant_tables() - SQLITE_ONLY_ALLOWED
        self.assertEqual(sorted(extra), [], f"tenant tables in SQLite but not in the PG migrations: {sorted(extra)}")

    def _register(self, slug: str):
        creds = {"email": f"{slug}@example.test", "password": "Strong-RLS-Probe-2026!", "display_name": slug,
                 "tenant_name": f"{slug} WS", "tenant_slug": slug}
        reg = self.client.post("/api/v1/auth/register", json=creds)
        self.assertEqual(reg.status_code, 201, reg.text)
        login = self.client.post("/api/v1/auth/session", json={"email": creds["email"], "password": creds["password"]})
        self.assertEqual(login.status_code, 200, login.text)
        return {"Authorization": f"Bearer {login.json()['data']['access_token']}"}

    def test_api_denies_cross_tenant_access_with_404(self) -> None:
        a = self._register("rlsprobe-a")
        b = self._register("rlsprobe-b")

        class Caller:
            def __init__(self, client, headers):
                self.client, self.headers = client, headers

            def call(self, method, path, body=None):
                r = self.client.request(method, path, json=body, headers=self.headers)
                try:
                    return r.status_code, r.json()
                except ValueError:
                    return r.status_code, None

        ids = rls_probe.seed_api_tenant_a(Caller(self.client, a))
        for table, method, path, codes in rls_probe.API_PROBES:
            with self.subTest(route=f"{method} {path}"):
                r = self.client.request(method, path.format(id=ids[table]),
                                        json=rls_probe.other_tenant_payload(method), headers=b)
                self.assertIn(r.status_code, codes, r.text)
        listed = self.client.get("/api/v1/projects", headers=b)
        self.assertEqual(listed.status_code, 200, listed.text)
        self.assertNotIn(ids["projects"], {i["id"] for i in listed.json()["data"]["items"]})
        # Tenant A's rows are untouched by B's PATCH and DELETE attempts.
        own = self.client.get(f"/api/v1/projects/{ids['projects']}", headers=a)
        self.assertEqual(own.status_code, 200, own.text)
        self.assertEqual(own.json()["data"]["name"], "RLS A")
        msgs = self.client.get(f"/api/v1/conversations/{ids['conversations']}/messages", headers=a)
        self.assertEqual(msgs.status_code, 200, msgs.text)


class TestProbeScript(unittest.TestCase):
    def test_api_mode_is_a_dry_run_without_allow_writes(self) -> None:
        plan = rls_probe.api_plan("https://example.invalid")
        self.assertIn("POST /api/v1/auth/register", plan)
        for _, method, path, codes in rls_probe.API_PROBES:
            self.assertIn(f"{method} {path}", plan)
            self.assertEqual(codes, (404,))
        self.assertEqual(rls_probe.main(["api", "--base-url", "https://example.invalid"]), 0)

    def test_probe_routes_exist_in_openapi(self) -> None:
        spec = (ROOT_DIR / "openapi.yaml").read_text(encoding="utf-8")
        for _, _, path, _ in rls_probe.API_PROBES:
            self.assertIn(re.sub(r"\{id\}", "{", path).split("{")[0].rstrip("/"), spec)


TEST_PG_URL = os.getenv("TEST_POSTGRES_URL")


@unittest.skipUnless(TEST_PG_URL, "TEST_POSTGRES_URL not set; skipping live PostgreSQL RLS probe")
class TestLivePostgresProbe(unittest.TestCase):
    def test_every_discovered_tenant_table_denies_cross_tenant_access(self) -> None:
        report = rls_probe.run_db_probe(TEST_PG_URL)
        tenant_gaps = [g for g in report.gaps if g.table not in KNOWN_TENANTLESS_GAPS]
        self.assertEqual(tenant_gaps, [], f"cross-tenant gaps: {[(g.table, g.check, g.detail) for g in tenant_gaps]}")
        # Discovery must cover every table the migrations say is tenant scoped.
        discovered = {f.table for f in report.findings if f.check == "RLS enabled"}
        self.assertEqual(sorted(pg_tenant_tables() - discovered), [])
        tenantless = {g.table for g in report.gaps if g.check == "tenant-less table has RLS"}
        self.assertEqual(tenantless - KNOWN_TENANTLESS_GAPS, set(), "new tenant-less table without RLS")


if __name__ == "__main__":
    unittest.main()
