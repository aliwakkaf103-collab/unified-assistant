#!/usr/bin/env python3
"""H07 Manual backup export (free, no cloud): dump the user's own data tables to one JSON file.

Reads through the app's DB layer (SQLite or PostgreSQL per DATABASE_URL).  Only
an allowlist of data tables is exported; secret-looking columns (password hashes,
token hashes, secrets) and embedding vectors are dropped. Credential tables
(refresh/OAuth/reset/email-code/invite tokens) are never exported.  The output is a new private file (mode 0600), not a tenant deliverable.

  python scripts/backup_export.py backup.json --database NAME_OR_PATH (--tenant TENANT_ID | --all-tenants)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]
for pkg in ("apps/api", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    sys.path.insert(0, str(ROOT / pkg))

EXPORT_TABLES = (
    "tenants", "users", "tenant_memberships", "projects", "tasks", "conversations", "messages",
    "memory_items", "documents", "skills", "usage_records", "notifications", "audit_events",
    # added 2026-12-04 (b7/data-safety): user-owned data that was silently missing from exports
    "contacts", "contact_tags", "user_settings", "notification_prefs", "task_comments", "task_templates",
    "task_reviews", "task_dependencies", "plan_gates", "document_tags", "conversation_reads", "skill_versions",
    "approval_requests", "tenant_budgets", "tenant_budget_reservations", "tenant_automation_controls", "devices", "agent_definitions", "agent_instances", "opportunity_sheets",
    # added 2026-12-12 (unified): per-user model pins, a user preference with no credential content
    "user_model_pins", "user_reminders", "user_reminder_fired", "user_notes", "user_briefs",
)
# Personal address books belong to the account, not to any tenant.
TENANT_EXPORT_EXCLUDED = {"contacts", "contact_tags"}
# Tables deliberately NOT exported. Every table must be in EXPORT_TABLES or here (guarded by a unit test),
# so a new table cannot be forgotten silently.
EXPORT_EXCLUDED = {
    "audit_chain_heads": "chain head, rebuilt from audit_events",
    "web_search_usage": "operational daily counter",
    "telegram_links": "channel binding, re-link after restore", "telegram_link_codes": "credential",
    "telegram_pilot_receipts": "operational replay ledger; preserve with the private PostgreSQL backup and receipt identity",
    "gmail_draft_reviews": "private local review/attempt journal; not portable user content",
    "monitors": "re-creatable watcher config with runtime state",
    "email_login_codes": "credential", "invite_codes": "credential", "password_reset_tokens": "credential",
    "refresh_tokens": "credential", "oauth_tokens": "credential", "oauth_states": "credential",
    "device_tokens": "credential", "device_pairing_codes": "credential", "tool_connections": "may hold secret config",
    "document_chunks": "derived from documents, large (re-index after restore)",
    "chat_attachments": "binary payloads, not JSON-exportable",
    "idempotency_records": "transient", "outbox_events": "transient", "device_commands": "transient command queue",
    "mail_deliveries": "operational log with recipient addresses",
    "security_events": "operational security telemetry", "security_incidents": "operational security telemetry",
    "detection_rules": "operational SOC config", "authorized_assets": "operational SOC config",
    "incident_responses": "operational security telemetry",
    "agent_evaluations": "operational", "agent_messages": "operational", "skill_runs": "operational run history",
    "supervisor_findings": "operational",
}
DROP_COLUMN_RE = re.compile(r"(password|hash|secret|token|embedding)", re.IGNORECASE)


def clean_row(row: dict) -> dict:
    return {k: v for k, v in row.items() if not DROP_COLUMN_RE.search(k)}


class ExportRefused(ValueError):
    """A fixed diagnostic that cannot contain credentials or DB errors."""


def normalized_tenant_id(value: str) -> str:
    try:
        return str(UUID(value))
    except (ValueError, AttributeError) as exc:
        raise ExportRefused("--tenant requires one valid UUID") from exc


def explicit_scope(tenant_id: str | None, all_tenants: bool) -> str | None:
    if (tenant_id is not None) == all_tenants:
        raise ExportRefused("select one tenant or explicitly select all tenants")
    return normalized_tenant_id(tenant_id) if tenant_id is not None else None


def _export_tables(conn, *, tenant_id: str | None = None, all_tenants: bool = False) -> dict:
    tenant_id = explicit_scope(tenant_id, all_tenants)
    schema = "public." if conn.dialect == "postgresql" else "main."
    if tenant_id is not None:
        tenant = conn.execute(f"SELECT * FROM {schema}tenants WHERE id = ?", (tenant_id,)).fetchone()
        if tenant is None:
            raise ExportRefused("selected tenant not found")
    data: dict[str, list[dict]] = {}
    for table in EXPORT_TABLES:
        if tenant_id is None:
            cur = conn.execute(f"SELECT * FROM {schema}{table}")
        elif table in TENANT_EXPORT_EXCLUDED:
            continue
        elif table == "tenants":
            data[table] = [clean_row(dict(tenant))]
            continue
        elif table == "users":
            # Account-global email, names, identifiers and settings stay out.
            cur = conn.execute(f"""
                SELECT u.id FROM {schema}users u
                JOIN {schema}tenant_memberships m ON m.user_id = u.id
                WHERE m.tenant_id = ? AND m.status = 'active' AND u.status = 'active'
                """, (tenant_id,))
        elif table == "tenant_memberships":
            cur = conn.execute(f"""
                SELECT m.id, m.tenant_id, m.user_id, m.role, m.status, m.created_at
                FROM {schema}tenant_memberships m JOIN {schema}users u ON u.id = m.user_id
                WHERE m.tenant_id = ? AND m.status = 'active' AND u.status = 'active'
                """, (tenant_id,))
        else:
            cur = conn.execute(f"SELECT * FROM {schema}{table} WHERE tenant_id = ?", (tenant_id,))
        data[table] = [clean_row(dict(r)) for r in cur.fetchall()]
    return {
        "format": "a30-backup/1",
        "created_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "tenant_id": tenant_id,
        "counts": {t: len(v) for t, v in data.items()},
        "tables": data,
    }


def export_snapshot(conn, expected_database: str, *, tenant_id: str | None = None, all_tenants: bool = False) -> dict:
    """Start the CLI's single read-only snapshot on a fresh direct connection."""
    tenant_id = explicit_scope(tenant_id, all_tenants)
    if conn.dialect == "postgresql":
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        conn.execute("SET LOCAL search_path = pg_catalog, public, pg_temp")
        role = conn.execute("""
            SELECT current_database() AS name, rolsuper OR rolbypassrls AS backup_role
            FROM pg_catalog.pg_roles WHERE rolname = current_user
            """).fetchone()
        if not role or role["name"] != expected_database:
            raise ExportRefused("connected PostgreSQL database does not match the selected name")
        if not role["backup_role"]:
            raise ExportRefused("PostgreSQL export requires an existing operator backup role; do not grant it to the runtime")
        expected = set(EXPORT_TABLES) - (TENANT_EXPORT_EXCLUDED if tenant_id is not None else set())
        readable = conn.execute("""
            SELECT c.relname FROM pg_catalog.pg_class c
            JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p')
              AND c.relname::text = ANY(?) AND has_table_privilege(c.oid, 'SELECT')
              AND has_schema_privilege(n.oid, 'USAGE')
            """, (sorted(expected),)).fetchall()
        if {r["relname"] for r in readable} != expected:
            raise ExportRefused("selected database does not contain all required readable public tables")
    else:
        db = next((r["file"] for r in conn.execute("PRAGMA database_list").fetchall() if r["name"] == "main"), None)
        if not db or Path(db) != Path(expected_database).resolve():
            raise ExportRefused("opened SQLite database does not match the selected file")
        conn.execute("PRAGMA query_only = ON")
        conn.execute("BEGIN")
    return _export_tables(conn, tenant_id=tenant_id, all_tenants=all_tenants)


def open_operator_database(db_url: str):
    from app.db import DBConnection, get_connection

    if db_url.startswith(("postgresql://", "postgres://")):
        return get_connection(db_url, pooled=False)
    if not db_url.startswith("sqlite:///"):
        raise ExportRefused("unsupported database URL scheme")
    path = Path(db_url.removeprefix("sqlite:///")).resolve(strict=True)
    if not path.is_file():
        raise ExportRefused("SQLite export requires an existing database file")
    conn = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return DBConnection(conn, "sqlite")


def write_private(path: Path, payload: dict) -> None:
    # Hold the trusted directory itself, so a path swap cannot redirect a write.
    directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(directory)
        if info.st_uid != os.geteuid() or info.st_mode & 0o022:
            raise PermissionError("choose an output directory you own that is not group/world writable")
        temp = ".backup-" + secrets.token_hex(16)
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                os.fchmod(fh.fileno(), 0o600)
                json.dump(payload, fh, ensure_ascii=False, indent=1, default=str)
                fh.flush()
                os.fsync(fh.fileno())
            # A hard link atomically names the completed file and never replaces any
            # existing entry, including a symlink or an overly permissive old file.
            os.link(temp, path.name, src_dir_fd=directory, dst_dir_fd=directory, follow_symlinks=False)
        finally:
            os.unlink(temp, dir_fd=directory)
        try:
            os.fsync(directory)
        except OSError:
            # A failed directory sync does not attest that the name reached disk.
            os.unlink(path.name, dir_fd=directory)
            raise
    finally:
        os.close(directory)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Export allowlisted data for the trusted operator", allow_abbrev=False)
    parser.add_argument("output", type=Path)
    parser.add_argument("--database", required=True, metavar="NAME_OR_PATH",
                        help="exact PostgreSQL database name or SQLite file path")
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("--tenant", action="append", metavar="UUID", help="limit export to one tenant")
    scope.add_argument("--all-tenants", action="store_true", help="explicitly request a database-wide owner export")
    args = parser.parse_args(argv)
    try:
        if args.tenant and len(args.tenant) != 1:
            raise ValueError("supply --tenant exactly once")
        tenant = normalized_tenant_id(args.tenant[0]) if args.tenant else None
    except ValueError as exc:
        parser.error(str(exc))

    db_url = os.getenv("DATABASE_URL")
    if not db_url:
        parser.error("set DATABASE_URL to the intended database explicitly")

    try:
        conn = open_operator_database(db_url)
        try:
            payload = export_snapshot(conn, args.database, tenant_id=tenant, all_tenants=args.all_tenants)
        finally:
            conn.close()
    except ExportRefused as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except Exception:
        print("Export refused: could not read the selected database safely.", file=sys.stderr)
        return 1
    try:
        write_private(args.output, payload)
    except OSError:
        print("Export refused: use a new file in a private, supported output directory.", file=sys.stderr)
        return 1
    print("exported", sum(payload["counts"].values()), "rows from", len(payload["counts"]), "tables")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
