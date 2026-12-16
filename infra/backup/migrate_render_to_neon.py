from __future__ import annotations

import difflib
import hashlib
import os
import subprocess
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import psycopg
from psycopg import sql
from urllib.parse import urlsplit


MARKER_SCHEMA = "a30_migration_control"
MARKER_TABLE = "migration_state"
# The Render Postgres instance is named a30_ai_platform_db; never self-copy Neon.
EXPECTED_SOURCE_DATABASE = "a30_ai_platform_db"


def _pg_tool(name: str) -> str:
    versioned = Path("/usr/lib/postgresql/16/bin") / name
    return str(versioned) if versioned.is_file() else name


def _run(command: list[str]) -> None:
    # Never print command arguments: database URLs contain credentials.
    result = subprocess.run(command, check=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if result.returncode != 0:
        detail = (result.stderr or "no diagnostic output").strip()[-4000:]
        raise RuntimeError(f"{Path(command[0]).name} failed with exit code {result.returncode}: {detail}")


def _ensure_runtime_role(target_url: str, password: str) -> None:
    with psycopg.connect(target_url, autocommit=True) as conn:
        row = conn.execute(
            "SELECT rolcanlogin, rolsuper, rolcreatedb, rolcreaterole, rolbypassrls "
            "FROM pg_roles WHERE rolname = 'ai_app_user'"
        ).fetchone()
        if row is None:
            conn.execute(
                sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
                    sql.Identifier("ai_app_user"), sql.Literal(password)
                )
            )
        else:
            can_login, is_super, can_createdb, can_createrole, bypass_rls = row
            if not can_login or is_super or can_createdb or can_createrole or bypass_rls:
                raise RuntimeError("Existing ai_app_user role has an unsafe privilege configuration")
            conn.execute(
                sql.SQL("ALTER ROLE {} LOGIN PASSWORD {}").format(
                    sql.Identifier("ai_app_user"), sql.Literal(password)
                )
            )


def migration_already_completed(target_url: str) -> bool:
    """True when the target carries a verified completion marker for the Render source."""
    return _migration_completed(target_url, EXPECTED_SOURCE_DATABASE)


def _migration_completed(target_url: str, expected_source_database: str) -> bool:
    """Accept a completion marker only when it proves the intended source."""
    with psycopg.connect(target_url) as conn:
        exists = conn.execute(
            "SELECT to_regclass('a30_migration_control.migration_state')"
        ).fetchone()[0]
        if exists is None:
            return False
        row = conn.execute(
            "SELECT status, source_database FROM a30_migration_control.migration_state "
            "ORDER BY completed_at DESC LIMIT 1"
        ).fetchone()
        return bool(
            row
            and row[0] == "completed"
            and row[1] == expected_source_database
        )


def _schema_digest(url: str, directory: Path, filename: str) -> str:
    output = directory / filename
    _run([
        _pg_tool("pg_dump"), "--schema-only", "--no-owner", "--no-privileges",
        "--no-password", "--dbname", url, "--file", str(output),
    ])
    # pg_dump emits random psql \\restrict / \\unrestrict guards per file.
    # They are transport protections, not schema objects; normalize them and
    # trailing whitespace before comparing independent dumps.
    lines = output.read_text().splitlines()
    normalized = "\n".join(
        line.rstrip() for line in lines
        if line.strip()
        and not line.lstrip().startswith("--")
        and not line.startswith("\\")
        and not line.startswith("SET ")
    ).strip() + "\n"
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def _restore_force_rls(source_url: str, target_url: str) -> None:
    """Preserve FORCE ROW LEVEL SECURITY flags omitted during the safe source dump."""
    with psycopg.connect(source_url) as source:
        protected = source.execute(
            "SELECT n.nspname, c.relname FROM pg_class c "
            "JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE c.relkind IN ('r', 'p') AND c.relforcerowsecurity "
            "AND n.nspname NOT IN ('pg_catalog', 'information_schema') "
            "ORDER BY n.nspname, c.relname"
        ).fetchall()
    with psycopg.connect(target_url, autocommit=True) as target:
        for schema_name, table_name in protected:
            target.execute(
                sql.SQL("ALTER TABLE {}.{} FORCE ROW LEVEL SECURITY").format(
                    sql.Identifier(schema_name), sql.Identifier(table_name)
                )
            )


def _table_counts(url: str) -> dict[tuple[str, str], int]:
    with psycopg.connect(url) as conn:
        conn.execute("SET row_security = off")
        tables = conn.execute(
            "SELECT table_schema, table_name FROM information_schema.tables "
            "WHERE table_type = 'BASE TABLE' "
            "AND table_schema NOT IN ('pg_catalog', 'information_schema', 'a30_migration_control') "
            "ORDER BY table_schema, table_name"
        ).fetchall()
        counts: dict[tuple[str, str], int] = {}
        for schema_name, table_name in tables:
            query = sql.SQL("SELECT count(*) FROM {}.{}").format(
                sql.Identifier(schema_name), sql.Identifier(table_name)
            )
            counts[(schema_name, table_name)] = int(conn.execute(query).fetchone()[0])
        return counts


@contextmanager
def _source_dump_rls_window(source_url: str):
    """Allow a complete dump without exporting an RLS-filtered subset.

    PostgreSQL owners normally bypass RLS. FORCE ROW LEVEL SECURITY removes
    that owner bypass, so temporarily disable FORCE only on tables owned by
    the migration role, and restore every original flag in a finally block.
    A role without BYPASSRLS or table ownership is never granted extra access.
    """
    changed: list[tuple[str, str]] = []
    with psycopg.connect(source_url) as conn:
        current_user, is_superuser, bypass_rls = conn.execute(
            "SELECT current_user, r.rolsuper, r.rolbypassrls "
            "FROM pg_roles r WHERE r.rolname = current_user"
        ).fetchone()
        if is_superuser or bypass_rls:
            yield
            return

        protected = conn.execute(
            "SELECT n.nspname, c.relname, pg_get_userbyid(c.relowner), c.relforcerowsecurity "
            "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE c.relkind IN ('r', 'p') AND c.relrowsecurity "
            "AND n.nspname NOT IN ('pg_catalog', 'information_schema') "
            "ORDER BY n.nspname, c.relname"
        ).fetchall()

    force_targets = []
    for schema_name, table_name, owner_name, force_rls in protected:
        if owner_name != current_user:
            raise RuntimeError(
                "The Render migration connection cannot perform a complete backup: "
                f"role {current_user!r} does not own RLS-protected table "
                f"{schema_name}.{table_name!s} and does not have BYPASSRLS. "
                "Use the database owner migration connection; do not enable row-filtered dumps."
            )
        if force_rls:
            force_targets.append((schema_name, table_name))

    if force_targets and os.environ.get("A30_MAINTENANCE_MODE", "false").lower() not in {"1", "true", "yes"}:
        raise RuntimeError("RLS-safe migration requires A30_MAINTENANCE_MODE=true")

    try:
        if force_targets:
            with psycopg.connect(source_url, autocommit=True) as conn:
                for schema_name, table_name in force_targets:
                    conn.execute(
                        sql.SQL("ALTER TABLE {}.{} NO FORCE ROW LEVEL SECURITY").format(
                            sql.Identifier(schema_name), sql.Identifier(table_name)
                        )
                    )
                    changed.append((schema_name, table_name))
        yield
    finally:
        if changed:
            with psycopg.connect(source_url, autocommit=True) as conn:
                for schema_name, table_name in reversed(changed):
                    conn.execute(
                        sql.SQL("ALTER TABLE {}.{} FORCE ROW LEVEL SECURITY").format(
                            sql.Identifier(schema_name), sql.Identifier(table_name)
                        )
                    )


def _grant_runtime_role(target_url: str) -> None:
    with psycopg.connect(target_url, autocommit=True) as conn:
        conn.execute("GRANT USAGE ON SCHEMA public TO ai_app_user")
        conn.execute(
            "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO ai_app_user"
        )
        conn.execute(
            "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO ai_app_user"
        )
        conn.execute(
            "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
            "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO ai_app_user"
        )
        conn.execute(
            "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
            "GRANT USAGE, SELECT ON SEQUENCES TO ai_app_user"
        )
        # The source snapshot may legitimately predate this optional table.
        # Apply the immutable-audit restriction only when the restored table exists.
        conn.execute(
            "DO $$ BEGIN "
            "IF to_regclass('public.audit_events') IS NOT NULL THEN "
            "REVOKE UPDATE, DELETE ON TABLE public.audit_events FROM ai_app_user; "
            "END IF; END; $$"
        )


def migrate_render_to_neon(source_url: str, target_url: str, app_password: str) -> None:
    if not source_url.startswith(("postgres://", "postgresql://")):
        raise RuntimeError("Render source database URL is missing or invalid")
    if not target_url.startswith(("postgres://", "postgresql://")):
        raise RuntimeError("Neon destination database URL is missing or invalid")
    if len(app_password) < 24:
        raise RuntimeError("POSTGRES_APP_PASSWORD must be configured before migration")

    source_database = urlsplit(source_url).path.lstrip("/")
    expected_source_database = EXPECTED_SOURCE_DATABASE
    if _migration_completed(target_url, expected_source_database):
        print(
            "A30 migration marker matches the configured Render source database; "
            "using the previously verified Neon snapshot.",
            flush=True,
        )
        return

    if source_database != expected_source_database:
        raise RuntimeError(
            "MIGRATION_DATABASE_URL must point to the Render source database "
            f"{expected_source_database!r}; refusing to migrate from an unexpected database."
        )

    # The destination is a dedicated migration database. Remove only an
    # incomplete control schema left by an interrupted prior attempt.
    with psycopg.connect(target_url, autocommit=True) as conn:
        conn.execute("DROP SCHEMA IF EXISTS a30_migration_control CASCADE")

    _ensure_runtime_role(target_url, app_password)

    with tempfile.TemporaryDirectory(prefix="a30-db-migration-") as tmp:
        directory = Path(tmp)
        dump_file = directory / "render-source.dump"

        print("Starting non-destructive PostgreSQL 16 source dump.", flush=True)
        with _source_dump_rls_window(source_url):
            _run([
                _pg_tool("pg_dump"), "--format=custom", "--no-owner", "--no-privileges",
                "--no-password", "--dbname", source_url, "--file", str(dump_file),
            ])
        if not dump_file.is_file() or dump_file.stat().st_size == 0:
            raise RuntimeError("Source database dump is empty; migration stopped")

        _run([_pg_tool("pg_restore"), "--list", str(dump_file)])

        print("Restoring source snapshot into the dedicated Neon migration database.", flush=True)
        _run([
            _pg_tool("pg_restore"), "--clean", "--if-exists", "--no-owner", "--no-privileges",
            "--exit-on-error", "--no-password", "--dbname", target_url, str(dump_file),
        ])

        # The source dump temporarily disables FORCE RLS to avoid filtering
        # rows. Restore the original enforcement flags on Neon before validation.
        _restore_force_rls(source_url, target_url)
        _grant_runtime_role(target_url)

        print("Comparing source and destination schema definitions.", flush=True)
        source_schema = _schema_digest(source_url, directory, "source-schema.sql")
        target_schema = _schema_digest(target_url, directory, "target-schema.sql")
        if source_schema != target_schema:
            source_lines = (directory / "source-schema.sql").read_text().splitlines()
            target_lines = (directory / "target-schema.sql").read_text().splitlines()
            diff = list(difflib.unified_diff(
                source_lines, target_lines, fromfile="render-source", tofile="neon-target", lineterm=""
            ))
            summary = "\n".join(diff[:100])
            raise RuntimeError(
                "Source and Neon schema digests differ; source remains unchanged. "
                "First schema differences:\n" + summary
            )

        print("Comparing every application table row count.", flush=True)
        with _source_dump_rls_window(source_url):
            source_counts = _table_counts(source_url)
        with _source_dump_rls_window(target_url):
            target_counts = _table_counts(target_url)
        if source_counts != target_counts:
            missing = sorted(set(source_counts) - set(target_counts))
            extra = sorted(set(target_counts) - set(source_counts))
            mismatched = sorted(
                (key, source_counts[key], target_counts.get(key))
                for key in source_counts
                if target_counts.get(key) != source_counts[key]
            )
            raise RuntimeError(
                f"Row-count validation failed; missing={missing}, extra={extra}, mismatched={mismatched}"
            )

        with psycopg.connect(source_url) as source, psycopg.connect(target_url) as target:
            source_version = source.execute(
                "SELECT version_num FROM alembic_version ORDER BY version_num"
            ).fetchall()
            target_version = target.execute(
                "SELECT version_num FROM alembic_version ORDER BY version_num"
            ).fetchall()
            if source_version != target_version:
                raise RuntimeError("Alembic migration versions differ after restore")

        _grant_runtime_role(target_url)

        with psycopg.connect(target_url, autocommit=True) as conn:
            conn.execute(
                sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(MARKER_SCHEMA))
            )
            conn.execute(
                sql.SQL("REVOKE ALL ON SCHEMA {} FROM PUBLIC").format(sql.Identifier(MARKER_SCHEMA))
            )
            conn.execute(
                sql.SQL(
                    "CREATE TABLE IF NOT EXISTS {}.{} ("
                    "status text NOT NULL, source_database text NOT NULL, "
                    "table_count integer NOT NULL, row_count bigint NOT NULL, "
                    "schema_sha256 text NOT NULL, completed_at timestamptz NOT NULL)"
                ).format(sql.Identifier(MARKER_SCHEMA), sql.Identifier(MARKER_TABLE))
            )
            conn.execute(
                sql.SQL(
                    "INSERT INTO {}.{} "
                    "(status, source_database, table_count, row_count, schema_sha256, completed_at) "
                    "VALUES ('completed', %s, %s, %s, %s, %s)"
                ).format(sql.Identifier(MARKER_SCHEMA), sql.Identifier(MARKER_TABLE)),
                (
                    urlsplit(source_url).path.lstrip("/"),
                    len(source_counts),
                    sum(source_counts.values()),
                    source_schema,
                    datetime.now(timezone.utc),
                ),
            )

        print(
            f"Migration verified: {len(source_counts)} tables, "
            f"{sum(source_counts.values())} rows; source database was not modified.",
            flush=True,
        )
