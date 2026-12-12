#!/usr/bin/env python3
"""Restore rehearsal on a throwaway PostgreSQL (never point it at production).

Dumps SOURCE_DB with pg_dump -Fc, restores it into a fresh database the same way
restore_postgres.sh does (--no-owner --no-privileges) and compares what must survive:
per-table row counts, forced-RLS table count, policy count, alembic revision, indexes,
and the runtime role's privileges (ai_app_user). Prints one PASS/FAIL line per check and
exits 1 on any FAIL. Nothing here is a secret; pass connection info via env, never a repo file.

  ADMIN_URL=postgresql://user@host/postgres SOURCE_DB=a30_test \
  PG_BIN=/usr/lib/postgresql/16/bin python3 infra/backup/restore_rehearsal.py

ADMIN_URL accepts any libpq URI/keyword string; the database name in it is replaced.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import time

PG_BIN = os.environ.get("PG_BIN", "")
ADMIN_URL = os.environ["ADMIN_URL"]
SOURCE_DB = os.environ.get("SOURCE_DB", "a30_test")
TARGET_DB = os.environ.get("TARGET_DB", "a30_restore_rehearsal")
for name in (SOURCE_DB, TARGET_DB):
    if not re.fullmatch(r"[A-Za-z0-9_]+", name):
        sys.exit(f"bad database name: {name}")


def url_for(db: str) -> str:
    if "?" in ADMIN_URL:
        base, q = ADMIN_URL.split("?", 1)
        return re.sub(r"/[^/]*$", f"/{db}", base) + "?" + q
    return re.sub(r"/[^/]*$", f"/{db}", ADMIN_URL)


def tool(name: str) -> str:
    return os.path.join(PG_BIN, name) if PG_BIN else name


def psql(db: str, sql: str) -> list[list[str]]:
    r = subprocess.run([tool("psql"), url_for(db), "-v", "ON_ERROR_STOP=1", "-At", "-F", "\t", "-c", sql],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip()[:500])
    return [line.split("\t") for line in r.stdout.splitlines() if line]


def run(args: list[str]) -> None:
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip()[:800])


def counts(db: str) -> dict[str, int]:
    tables = [t[0] for t in psql(db, "SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY 1")]
    return {t: int(psql(db, f'SELECT count(*) FROM "{t}"')[0][0]) for t in tables}


def scalar(db: str, sql: str) -> str:
    rows = psql(db, sql)
    return rows[0][0] if rows else ""


def main() -> int:
    failures: list[str] = []

    def check(label: str, ok: bool, detail: str = "") -> None:
        print(("PASS " if ok else "FAIL ") + label + (f" ({detail})" if detail else ""))
        if not ok:
            failures.append(label)

    with tempfile.TemporaryDirectory() as tmp:
        dump = os.path.join(tmp, "rehearsal.dump")
        t0 = time.time()
        run([tool("pg_dump"), "-Fc", "--no-owner", "--no-privileges", "-f", dump, url_for(SOURCE_DB)])
        dump_s = time.time() - t0
        size = os.path.getsize(dump)
        run([tool("pg_restore"), "--list", dump])
        psql("postgres", f"DROP DATABASE IF EXISTS {TARGET_DB}")
        psql("postgres", f"CREATE DATABASE {TARGET_DB}")
        t1 = time.time()
        run([tool("pg_restore"), "--no-owner", "--no-privileges", "--exit-on-error", "-d", url_for(TARGET_DB), dump])
        restore_s = time.time() - t1
    print(f"INFO dump {size} bytes in {dump_s:.1f}s, restore in {restore_s:.1f}s")

    src, dst = counts(SOURCE_DB), counts(TARGET_DB)
    check("same table set", sorted(src) == sorted(dst), f"{len(src)} tables")
    diff = {t: (src[t], dst.get(t)) for t in src if src[t] != dst.get(t)}
    check("row counts identical", not diff, str(diff) if diff else f"{sum(src.values())} rows")
    q_rls = "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' AND c.relforcerowsecurity"
    check("forced-RLS table count", scalar(SOURCE_DB, q_rls) == scalar(TARGET_DB, q_rls), scalar(TARGET_DB, q_rls))
    q_pol = "SELECT count(*) FROM pg_policies WHERE schemaname='public'"
    check("policy count", scalar(SOURCE_DB, q_pol) == scalar(TARGET_DB, q_pol), scalar(TARGET_DB, q_pol))
    q_idx = "SELECT count(*) FROM pg_indexes WHERE schemaname='public'"
    check("index count", scalar(SOURCE_DB, q_idx) == scalar(TARGET_DB, q_idx), scalar(TARGET_DB, q_idx))
    q_rev = "SELECT version_num FROM alembic_version"
    check("alembic revision", scalar(SOURCE_DB, q_rev) == scalar(TARGET_DB, q_rev), scalar(TARGET_DB, q_rev))
    q_trg = "SELECT count(*) FROM pg_trigger WHERE NOT tgisinternal"
    check("trigger count (audit immutability)", scalar(SOURCE_DB, q_trg) == scalar(TARGET_DB, q_trg), scalar(TARGET_DB, q_trg))
    # With --no-privileges the dump carries no GRANTs: the runtime role must be re-granted after a restore.
    q_priv = "SELECT count(*) FROM information_schema.role_table_grants WHERE grantee='ai_app_user' AND table_schema='public'"
    s_priv, d_priv = scalar(SOURCE_DB, q_priv), scalar(TARGET_DB, q_priv)
    print(f"INFO ai_app_user table grants: source {s_priv}, restored {d_priv} "
          f"({'must be re-applied after restore' if d_priv != s_priv else 'preserved'})")
    regrant = os.path.join(os.path.dirname(os.path.abspath(__file__)), "regrant_app_role.sql")
    if scalar(TARGET_DB, "SELECT 1 FROM pg_roles WHERE rolname='ai_app_user'") == "1":
        run([tool("psql"), url_for(TARGET_DB), "-v", "ON_ERROR_STOP=1", "-q", "-f", regrant])
        q_audit = "SELECT has_table_privilege('ai_app_user','audit_events','DELETE')::text || has_table_privilege('ai_app_user','audit_events','INSERT')::text"
        check("regrant restores grants, audit_events stays append-only",
              scalar(TARGET_DB, q_priv) == s_priv and scalar(TARGET_DB, q_audit) == "falsetrue", scalar(TARGET_DB, q_priv))
    psql("postgres", f"DROP DATABASE IF EXISTS {TARGET_DB}")
    print("RESULT " + ("FAIL: " + ", ".join(failures) if failures else "PASS"))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
