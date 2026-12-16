#!/usr/bin/env python3
"""RLS probe suite (op S18).

Two modes.

db   Connects to a Postgres with a role that can ``SET ROLE ai_app_user`` (the owner or a
     superuser), discovers every table that has a ``tenant_id`` column from pg_catalog, and
     probes each one as ``ai_app_user`` the way the API does (SET LOCAL ROLE plus the
     ``app.tenant_id`` GUC). Everything runs in one transaction that is ROLLED BACK at the
     end, so no data is persisted. Probe INSERTs for another tenant are expected to be denied.

api  Plan (default) or run (needs --allow-writes) a black-box probe over HTTP against a
     deployed API using two disposable tenants. Registering tenants writes data, so a run
     refuses to start without --allow-writes.

Exit code 0 means no gap, 1 means at least one gap, 2 means usage or connection error.
Nothing here weakens or changes a policy: the script only reports.
"""
from __future__ import annotations

import argparse
import json
import sys
import uuid
from dataclasses import dataclass, field
from typing import Any

APP_ROLE = "ai_app_user"
# Tables that must not be updatable or deletable by the app role (append-only).
APPEND_ONLY = ("audit_events",)


@dataclass
class Finding:
    table: str
    check: str
    ok: bool
    detail: str = ""


@dataclass
class Report:
    findings: list[Finding] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def add(self, table: str, check: str, ok: bool, detail: str = "") -> None:
        self.findings.append(Finding(table, check, ok, detail))

    @property
    def gaps(self) -> list[Finding]:
        return [f for f in self.findings if not f.ok]


# --------------------------------------------------------------------------- db mode

def discover_tenant_tables(conn: Any) -> list[str]:
    rows = conn.execute(
        """
        SELECT c.relname
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        JOIN pg_attribute a ON a.attrelid = c.oid AND a.attname = 'tenant_id'
                           AND a.attnum > 0 AND NOT a.attisdropped
        WHERE n.nspname = 'public' AND c.relkind = 'r'
        ORDER BY c.relname
        """
    ).fetchall()
    return [r[0] for r in rows]


def discover_tenantless_tables(conn: Any) -> list[tuple[str, bool, bool, list[str]]]:
    rows = conn.execute(
        """
        SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity,
               (SELECT string_agg(privilege_type, ',' ORDER BY privilege_type) FROM information_schema.role_table_grants g
                     WHERE g.table_name = c.relname AND g.table_schema = 'public'
                       AND g.grantee = %s ORDER BY 1)
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public' AND c.relkind = 'r'
          AND NOT EXISTS (SELECT 1 FROM pg_attribute a WHERE a.attrelid = c.oid
                          AND a.attname = 'tenant_id' AND a.attnum > 0 AND NOT a.attisdropped)
        ORDER BY c.relname
        """,
        (APP_ROLE,),
    ).fetchall()
    return [(r[0], r[1], r[2], (r[3] or "").split(",")) for r in rows]


def _sp(conn: Any, sql: str, params: tuple = ()) -> tuple[str, Any]:
    """Run one statement inside a savepoint. Returns ('ok', rows_or_rowcount) or
    ('err', 'sqlstate: message')."""
    import psycopg

    conn.execute("SAVEPOINT probe")
    try:
        cur = conn.execute(sql, params)
        data: Any = cur.fetchall() if cur.description else cur.rowcount
        conn.execute("RELEASE SAVEPOINT probe")
        return "ok", data
    except psycopg.Error as exc:
        conn.execute("ROLLBACK TO SAVEPOINT probe")
        return "err", f"{getattr(exc, 'sqlstate', '?')}: {str(exc).splitlines()[0]}"


def _as_app(conn: Any, tenant: str | None) -> None:
    conn.execute("RESET ROLE")
    conn.execute(f"SET LOCAL ROLE {APP_ROLE}")
    conn.execute("SELECT set_config('app.tenant_id', %s, true)", (tenant or "",))
    conn.execute("SELECT set_config('app.user_id', '', true)")


def run_db_probe(dsn: str) -> Report:
    import psycopg

    report = Report()
    conn = psycopg.connect(dsn, autocommit=False)
    try:
        tenant_a, tenant_b = str(uuid.uuid4()), str(uuid.uuid4())
        user_a, user_b = str(uuid.uuid4()), str(uuid.uuid4())

        role = conn.execute(
            "SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = %s", (APP_ROLE,)
        ).fetchone()
        if role is None:
            report.add("(role)", "app role exists", False, f"{APP_ROLE} not found")
            return report
        report.add("(role)", "app role is not superuser", not role[0])
        report.add("(role)", "app role is NOBYPASSRLS", not role[1])

        tables = discover_tenant_tables(conn)
        report.notes.append(f"{len(tables)} tables with a tenant_id column discovered")

        # Seed in this rolled-back transaction as the connecting (owner) role.
        conn.execute("INSERT INTO tenants (id, slug, name) VALUES (%s,%s,%s),(%s,%s,%s)",
                     (tenant_a, f"rlsa-{tenant_a[:8]}", "RLS probe A", tenant_b, f"rlsb-{tenant_b[:8]}", "RLS probe B"))
        conn.execute("INSERT INTO users (id, email, display_name, password_hash) VALUES (%s,%s,%s,%s),(%s,%s,%s,%s)",
                     (user_a, f"a-{user_a[:8]}@rls.invalid", "A", "x", user_b, f"b-{user_b[:8]}@rls.invalid", "B", "x"))
        conn.execute("INSERT INTO tenant_memberships (id, tenant_id, user_id, role, status, created_at) "
                     "VALUES (%s,%s,%s,'owner','active',now()),(%s,%s,%s,'owner','active',now())",
                     (str(uuid.uuid4()), tenant_a, user_a, str(uuid.uuid4()), tenant_b, user_b))
        proj_a, proj_b = str(uuid.uuid4()), str(uuid.uuid4())
        conn.execute("INSERT INTO projects (id, tenant_id, owner_id, key, name) VALUES (%s,%s,%s,'a','A'),(%s,%s,%s,'b','B')",
                     (proj_a, tenant_a, user_a, proj_b, tenant_b, user_b))

        for table in tables:
            q = f'"{table}"'
            # 1. static state from the catalog
            conn.execute("RESET ROLE")
            st = conn.execute("SELECT relrowsecurity, relforcerowsecurity FROM pg_class "
                              "WHERE oid = to_regclass(%s)", (f"public.{table}",)).fetchone()
            report.add(table, "RLS enabled", bool(st[0]))
            report.add(table, "RLS forced", bool(st[1]))
            pols = conn.execute("SELECT policyname, cmd, qual, with_check FROM pg_policies "
                                "WHERE schemaname='public' AND tablename=%s", (table,)).fetchall()
            tenant_pols = [p for p in pols if p[2] and "app.tenant_id" in p[2]]
            report.add(table, "policy keyed on app.tenant_id", bool(tenant_pols),
                       "policies: " + ", ".join(p[0] for p in pols))
            permissive = [p[0] for p in pols if p[2] in ("true", "(true)")]
            report.add(table, "no USING (true) policy", not permissive, ",".join(permissive))

            # 2. cross-tenant INSERT denied (row for the other tenant). RLS WITH CHECK runs
            #    before NOT NULL checks, so a denial here is a real RLS denial.
            _as_app(conn, tenant_a)
            status, info = _sp(conn, f"INSERT INTO {q} (tenant_id) VALUES (%s)", (tenant_b,))
            if status == "ok":
                report.add(table, "cross-tenant INSERT denied", False, "INSERT for another tenant SUCCEEDED")
            elif "row-level security" in info:
                report.add(table, "cross-tenant INSERT denied", True, "denied by RLS")
            elif "permission denied" in info:
                report.add(table, "cross-tenant INSERT denied", True, "denied by missing INSERT grant")
            else:
                report.add(table, "cross-tenant INSERT denied", False, f"inconclusive: {info}")

            # 3. own-tenant INSERT must not be denied by RLS (policy is not deny-all)
            status, info = _sp(conn, f"INSERT INTO {q} (tenant_id) VALUES (%s)", (tenant_a,))
            if status == "err" and "row-level security" in info:
                report.add(table, "own-tenant INSERT passes RLS", False, info)
            else:
                report.add(table, "own-tenant INSERT passes RLS", True,
                           "inserted (rolled back)" if status == "ok" else info)

            # 4. no row of any other tenant is visible
            _as_app(conn, tenant_a)
            status, info = _sp(conn, f"SELECT count(*) FROM {q} WHERE tenant_id <> %s", (tenant_a,))
            if status == "ok":
                report.add(table, "no foreign rows visible", info[0][0] == 0, f"foreign rows visible: {info[0][0]}")
            elif "permission denied" in info:
                report.add(table, "no foreign rows visible", True, "no SELECT grant")
            else:
                report.add(table, "no foreign rows visible", False, info)

            # 5. no tenant context: nothing visible
            _as_app(conn, None)
            status, info = _sp(conn, f"SELECT count(*) FROM {q}")
            if status == "ok":
                report.add(table, "no rows without tenant context", info[0][0] == 0,
                           f"rows visible without tenant context: {info[0][0]}")
            else:
                report.add(table, "no rows without tenant context", True, f"denied: {info}")

            # 6. cross-tenant UPDATE and DELETE touch nothing; own rows cannot be moved away
            _as_app(conn, tenant_a)
            status, info = _sp(conn, f"UPDATE {q} SET tenant_id = tenant_id WHERE tenant_id = %s", (tenant_b,))
            report.add(table, "cross-tenant UPDATE affects 0 rows", status == "err" or info == 0, str(info))
            status, info = _sp(conn, f"DELETE FROM {q} WHERE tenant_id = %s", (tenant_b,))
            report.add(table, "cross-tenant DELETE affects 0 rows", status == "err" or info == 0, str(info))
            status, info = _sp(conn, f"UPDATE {q} SET tenant_id = %s WHERE tenant_id = %s", (tenant_b, tenant_a))
            report.add(table, "UPDATE cannot move rows to another tenant", status == "err" or info == 0, str(info))

        # Seeded checks on real rows, so they are not vacuous.
        _as_app(conn, tenant_a)
        seen = {r[0] for r in conn.execute("SELECT id::text FROM projects").fetchall()}
        report.add("projects", "seeded: A sees only its own project", seen == {proj_a}, f"saw {len(seen)}")
        _as_app(conn, tenant_b)
        seen = {r[0] for r in conn.execute("SELECT id::text FROM projects").fetchall()}
        report.add("projects", "seeded: B sees only its own project", seen == {proj_b}, f"saw {len(seen)}")
        _as_app(conn, tenant_a)
        n = conn.execute("SELECT count(*) FROM tenant_memberships WHERE tenant_id = %s", (tenant_b,)).fetchone()[0]
        report.add("tenant_memberships", "seeded: A cannot read B membership", n == 0, f"{n}")
        status, info = _sp(conn, "UPDATE projects SET name = 'x' WHERE id = %s", (proj_b,))
        report.add("projects", "seeded: A cannot update B project", status == "err" or info == 0, str(info))
        status, info = _sp(conn, "DELETE FROM projects WHERE id = %s", (proj_b,))
        report.add("projects", "seeded: A cannot delete B project", status == "err" or info == 0, str(info))

        # Append-only tables and PUBLIC grants.
        conn.execute("RESET ROLE")
        for table in APPEND_ONLY:
            grants = {r[0] for r in conn.execute(
                "SELECT privilege_type FROM information_schema.role_table_grants "
                "WHERE table_name=%s AND grantee=%s", (table, APP_ROLE)).fetchall()}
            report.add(table, "app role has no UPDATE/DELETE grant", not (grants & {"UPDATE", "DELETE"}),
                       f"grants: {sorted(grants)}")
        pub = conn.execute(
            "SELECT table_name, privilege_type FROM information_schema.role_table_grants "
            "WHERE grantee='PUBLIC' AND table_schema='public'").fetchall()
        report.add("(grants)", "no grants to PUBLIC", not pub, f"{pub}")

        # Tables with no tenant_id column: RLS cannot key on tenant, so list them.
        for name, rls, force, grants in discover_tenantless_tables(conn):
            if name == "alembic_version":
                continue
            report.add(name, "tenant-less table has RLS", bool(rls and force),
                       f"no tenant_id column; rls={rls} forced={force}; {APP_ROLE} grants={grants}")
    finally:
        conn.rollback()
        conn.close()
    return report


# --------------------------------------------------------------------------- api mode

# (table, method, path with {id}, expected status for the OTHER tenant). {id} comes from tenant A.
API_PROBES: list[tuple[str, str, str, tuple[int, ...]]] = [
    ("projects", "GET", "/api/v1/projects/{id}", (404,)),
    ("projects", "PATCH", "/api/v1/projects/{id}", (404,)),
    ("projects", "DELETE", "/api/v1/projects/{id}", (404,)),
    ("conversations", "GET", "/api/v1/conversations/{id}/messages", (404,)),
    ("conversations", "PATCH", "/api/v1/conversations/{id}", (404,)),
    ("conversations", "DELETE", "/api/v1/conversations/{id}", (404,)),
]


def seed_api_tenant_a(a: Any) -> dict[str, str]:
    """Create the rows tenant A owns. ``a`` exposes call(method, path, body) -> (status, json)."""
    ids: dict[str, str] = {}
    st, body = a.call("POST", "/api/v1/projects", {"key": "rls-a", "name": "RLS A"})
    if st != 201:
        raise SystemExit(f"create project returned {st}")
    ids["projects"] = body["data"]["id"]
    st, body = a.call("POST", "/api/v1/conversations", {"project_id": ids["projects"], "title": "RLS A chat"})
    if st != 201:
        raise SystemExit(f"create conversation returned {st}")
    ids["conversations"] = body["data"]["id"]
    return ids


def other_tenant_payload(method: str) -> dict | None:
    return {"name": "hacked", "title": "hacked"} if method == "PATCH" else None


def api_plan(base_url: str) -> str:
    lines = [f"S18 API probe plan against {base_url}",
             "1. Register two disposable tenants A and B (POST /api/v1/auth/register, expect 201).",
             "2. Log in as each (POST /api/v1/auth/session, expect 200); keep cookies and csrf tokens apart.",
             "3. As A, create a project (POST /api/v1/projects, expect 201) and a conversation in it (POST /api/v1/conversations, expect 201); keep both ids.",
             "4. As B, probe A's id:"]
    for table, method, path, codes in API_PROBES:
        lines.append(f"   {method} {path} -> expect {'/'.join(map(str, codes))}  ({table})")
    lines.append("5. As B, GET /api/v1/projects: expect 200 and A's project id absent.")
    lines.append("Writes: two tenants, two users, one project, one conversation. There is no delete-tenant route; slugs are rlsprobe-*.")
    return "\n".join(lines)


def run_api_probe(base_url: str, invite: str | None) -> Report:
    import http.cookiejar
    import urllib.error
    import urllib.request

    report = Report()

    class Client:
        def __init__(self) -> None:
            self.jar = http.cookiejar.CookieJar()
            self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
            self.csrf = ""

        def call(self, method: str, path: str, body: dict | None = None) -> tuple[int, Any]:
            data = json.dumps(body).encode() if body is not None else None
            req = urllib.request.Request(base_url.rstrip("/") + path, data=data, method=method)
            req.add_header("Content-Type", "application/json")
            req.add_header("Idempotency-Key", str(uuid.uuid4()))
            if self.csrf:
                req.add_header("X-CSRF-Token", self.csrf)
            try:
                with self.opener.open(req, timeout=30) as resp:
                    return resp.status, json.loads(resp.read().decode() or "null")
            except urllib.error.HTTPError as exc:
                raw = exc.read().decode() or "null"
                try:
                    return exc.code, json.loads(raw)
                except ValueError:
                    return exc.code, raw

    def onboard(tag: str) -> Client:
        c = Client()
        slug = f"rlsprobe-{tag}-{uuid.uuid4().hex[:8]}"
        creds = {"email": f"{slug}@example.test", "password": f"Rls-Probe-{uuid.uuid4().hex}-Aa1!",
                 "display_name": f"RLS probe {tag}", "tenant_name": f"RLS probe {tag}", "tenant_slug": slug}
        if invite:
            creds["invite_code"] = invite
        st, body = c.call("POST", "/api/v1/auth/register", creds)
        if st != 201:
            raise SystemExit(f"register {tag} returned {st}: {str(body)[:200]}")
        st, body = c.call("POST", "/api/v1/auth/session", {"email": creds["email"], "password": creds["password"]})
        if st != 200:
            raise SystemExit(f"login {tag} returned {st}")
        c.csrf = body["data"]["csrf_token"]
        return c

    a, b = onboard("a"), onboard("b")
    ids = seed_api_tenant_a(a)
    pid = ids["projects"]
    for table, method, path, codes in API_PROBES:
        st, _ = b.call(method, path.format(id=ids[table]), other_tenant_payload(method))
        report.add(table, f"{method} {path} as other tenant", st in codes, f"status {st}, expected {codes}")
    st, body = b.call("GET", "/api/v1/projects")
    leaked = st == 200 and pid in {i["id"] for i in body["data"]["items"]}
    report.add("projects", "list as other tenant hides A's project", st == 200 and not leaked, f"status {st}")
    return report


# --------------------------------------------------------------------------- main

def print_report(report: Report, as_json: bool) -> None:
    if as_json:
        print(json.dumps({"notes": report.notes,
                          "findings": [f.__dict__ for f in report.findings],
                          "gaps": [f.__dict__ for f in report.gaps]}, indent=2))
        return
    for note in report.notes:
        print(f"note: {note}")
    for f in report.gaps:
        print(f"GAP  {f.table}: {f.check} ({f.detail})")
    print(f"{len(report.findings)} checks, {len(report.gaps)} gaps")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="mode", required=True)
    p_db = sub.add_parser("db", help="probe a Postgres directly (rolled back)")
    p_db.add_argument("--dsn", required=True, help="owner or superuser DSN able to SET ROLE ai_app_user")
    p_db.add_argument("--json", action="store_true")
    p_api = sub.add_parser("api", help="plan or run the HTTP probe with two disposable tenants")
    p_api.add_argument("--base-url", required=True)
    p_api.add_argument("--allow-writes", action="store_true", help="really register tenants and create rows")
    p_api.add_argument("--invite-code")
    p_api.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    if args.mode == "db":
        try:
            report = run_db_probe(args.dsn)
        except Exception as exc:  # connection or catalog problems are not gaps
            print(f"probe error: {exc}", file=sys.stderr)
            return 2
    else:
        if not args.allow_writes:
            print(api_plan(args.base_url))
            return 0
        report = run_api_probe(args.base_url, args.invite_code)
    print_report(report, args.json)
    return 1 if report.gaps else 0


if __name__ == "__main__":
    raise SystemExit(main())
