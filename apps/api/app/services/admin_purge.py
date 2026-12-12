"""Owner-only account purge (PostgreSQL): removes a user and any tenant they alone belong to.

FORCE-RLS tables hide other tenants' rows, so each tenant is purged inside a
tenant-scoped context. Tables are discovered from information_schema and
deleted with savepoints in repeated passes so foreign-key order never matters.
"""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger("a30.api")

MAX_PASSES = 8


def _tables_with_column(conn: Any, column: str) -> list[str]:
    rows = conn.execute(
        """
        SELECT c.table_name FROM information_schema.columns c
        JOIN information_schema.tables t ON t.table_schema = c.table_schema AND t.table_name = c.table_name
        WHERE c.table_schema = 'public' AND c.column_name = ? AND t.table_type = 'BASE TABLE'
        """,
        (column,),
    ).fetchall()
    return sorted(str(r["table_name"]) for r in rows)


def _delete_where(conn: Any, tables: list[str], column: str, value: str) -> list[str]:
    """Delete rows; return tables that still failed (FK order)."""
    pending: list[str] = []
    for table in tables:
        conn.execute("SAVEPOINT purge_sp")
        try:
            conn.execute(f'DELETE FROM "{table}" WHERE "{column}" = ?', (value,))  # nosec B608 - table/column come from information_schema/pg_catalog and are double-quoted
            conn.execute("RELEASE SAVEPOINT purge_sp")
        except Exception:
            conn.execute("ROLLBACK TO SAVEPOINT purge_sp")
            conn.execute("RELEASE SAVEPOINT purge_sp")
            pending.append(table)
    return pending


# Columns purge_user already deletes by value (see purge_user). Every other column that
# references users(id) is detached inside each shared tenant so the final DELETE FROM users
# is not blocked by a foreign key (found 2026-12-04: 12 such columns, e.g. task_comments.author_id).
_DELETED_BY_VALUE = ("user_id", "owner_id", "created_by")
# Personal data owned by the user: removed, not just detached.
_OWNED_ROWS = (("memory_items", "owner_user_id"),)


def user_reference_columns(conn: Any) -> list[dict[str, Any]]:
    """Foreign-key columns that point at users(id), with nullability, from the live catalog."""
    rows = conn.execute(
        """
        SELECT cl.relname AS tbl, a.attname AS col, a.attnotnull AS notnull
        FROM pg_constraint c
        JOIN pg_class cl ON cl.oid = c.conrelid
        JOIN pg_namespace n ON n.oid = cl.relnamespace AND n.nspname = 'public'
        JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = c.conkey[1]
        WHERE c.contype = 'f' AND c.confrelid = 'users'::regclass AND array_length(c.conkey, 1) = 1
        """
    ).fetchall()
    return sorted(
        ({"table": str(r["tbl"]), "column": str(r["col"]), "notnull": bool(r["notnull"])} for r in rows),
        key=lambda d: (d["table"], d["column"]),
    )


def detach_user_references(conn: Any, user_id: str) -> None:
    """In the current tenant context: delete the user's personal rows, delete rows whose
    NOT NULL author column is the user, and set nullable reviewer/approver columns to NULL."""
    for ref in user_reference_columns(conn):
        table, column = ref["table"], ref["column"]
        if column in _DELETED_BY_VALUE:
            continue
        if (table, column) in _OWNED_ROWS or ref["notnull"]:
            sql = f'DELETE FROM "{table}" WHERE "{column}" = ?'  # nosec B608 - table/column come from information_schema/pg_catalog and are double-quoted
        else:
            sql = f'UPDATE "{table}" SET "{column}" = NULL WHERE "{column}" = ?'  # nosec B608 - table/column come from information_schema/pg_catalog and are double-quoted
        conn.execute("SAVEPOINT detach_sp")
        try:
            conn.execute(sql, (user_id,))
            conn.execute("RELEASE SAVEPOINT detach_sp")
        except Exception:
            conn.execute("ROLLBACK TO SAVEPOINT detach_sp")
            conn.execute("RELEASE SAVEPOINT detach_sp")
            logger.warning("purge: could not detach %s.%s", table, column, exc_info=True)


def purge_tenant(conn: Any, tenant_id: str) -> None:
    conn.set_tenant_context(tenant_id)
    # audit_events is append-only: the app role has no DELETE (and a trigger forbids it), so it is
    # never purged. If audit rows exist the tenant row must stay (FK RESTRICT): it is tombstoned.
    tables = [t for t in _tables_with_column(conn, "tenant_id") if t not in ("tenants", "audit_events")]
    for _ in range(MAX_PASSES):
        tables = _delete_where(conn, tables, "tenant_id", tenant_id)
        if not tables:
            break
    if tables:
        raise RuntimeError(f"could not purge tenant tables: {','.join(tables)}")
    audit = conn.execute("SELECT COUNT(*) AS n FROM audit_events WHERE tenant_id = ?", (tenant_id,)).fetchone()
    if int(audit["n"]) > 0:
        tag = str(tenant_id).replace("-", "")[:12]
        conn.execute(
            "UPDATE tenants SET name = ?, slug = ?, status = 'deleted', updated_at = now() WHERE id = ?",
            (f"deleted-{tag}", f"deleted-{tag}", tenant_id),
        )
    else:
        conn.execute("DELETE FROM tenants WHERE id = ?", (tenant_id,))


def purge_user(conn: Any, user_id: str, email: str) -> None:
    """Delete the user's solo tenants and the user row. Shared tenants are left."""
    # FORCE RLS hides memberships without a tenant context, so probe each tenant.
    tenant_ids = [str(r["id"]) for r in conn.execute("SELECT id FROM tenants").fetchall()]
    memberships: list[dict[str, str]] = []
    solo: list[str] = []
    for tid in tenant_ids:
        conn.set_tenant_context(tid)
        mine = conn.execute("SELECT 1 AS x FROM tenant_memberships WHERE user_id = ?", (user_id,)).fetchone()
        if not mine:
            continue
        memberships.append({"tenant_id": tid})
        n = conn.execute("SELECT COUNT(*) AS n FROM tenant_memberships WHERE tenant_id = ?", (tid,)).fetchone()
        if int(n["n"]) <= 1:
            solo.append(tid)
    for m in memberships:
        conn.set_tenant_context(str(m["tenant_id"]))
        if m["tenant_id"] not in solo:
            detach_user_references(conn, user_id)
        conn.execute("DELETE FROM tenant_memberships WHERE user_id = ?", (user_id,))
    conn.set_user_context(user_id)
    for tid in solo:
        purge_tenant(conn, tid)
        conn.set_user_context(user_id)
    conn.execute("DELETE FROM email_login_codes WHERE email = ?", (email,))
    # mail_deliveries has no user or tenant key, only the recipient address (and an error text
    # that can echo it): it is personal data and must go with the account.
    conn.execute("DELETE FROM mail_deliveries WHERE lower(recipient) = lower(?)", (email,))
    for column in ("user_id", "owner_id", "created_by"):
        tables = [t for t in _tables_with_column(conn, column) if t not in ("users",)]
        for _ in range(MAX_PASSES):
            tables = _delete_where(conn, tables, column, user_id)
            if not tables:
                break
    conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
