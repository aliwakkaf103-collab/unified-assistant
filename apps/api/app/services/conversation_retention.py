"""S25: retention sweep for soft-deleted conversations.

A deleted conversation keeps its rows for RETENTION_DAYS (30), then this job
hard-purges it: messages and read markers first (messages.conversation_id is
ON DELETE RESTRICT), then the conversation. dry_run reports what would be
purged without touching a row. Runs in the worker loop; also exposed as an
owner-only endpoint so it can be triggered and verified by hand.
"""
from __future__ import annotations

from app.envutil import env_int

import os
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import Depends, FastAPI, Query, Request

from app.db import db_session
from app.deps import ApiError, TenantContext
from app.helpers import parse_json_field
from app.lockdown import allowed_emails

RETENTION_DAYS = env_int("A30_CONVERSATION_RETENTION_DAYS", 30)


def _tenant_ids(conn: Any) -> list[str]:
    return [str(r["id"]) for r in conn.execute("SELECT id FROM tenants").fetchall()]


def _image_ids(rows: Any) -> set[str]:
    """Image attachment ids referenced by message rows (messages.attachments JSON)."""
    out: set[str] = set()
    for r in rows:
        for a in parse_json_field(r["attachments"], default=[]) or []:
            if isinstance(a, dict) and a.get("type") == "image" and a.get("attachment_id"):
                out.add(str(a["attachment_id"]))
    return out


def _still_referenced(conn: Any, tid: str, att_id: str) -> bool:
    row = conn.execute(
        "SELECT 1 AS x FROM messages WHERE tenant_id = ? AND CAST(attachments AS TEXT) LIKE ? LIMIT 1",
        (tid, f"%{att_id}%"),
    ).fetchone()
    return bool(row)


def sweep_soft_deleted_conversations(*, dry_run: bool = True, retention_days: int = RETENTION_DAYS) -> dict[str, Any]:
    """Purge (or count, when dry_run) soft-deleted conversations older than retention_days."""
    cutoff = (datetime.now(timezone.utc) - timedelta(days=retention_days)).isoformat().replace("+00:00", "Z")
    report: dict[str, Any] = {"dry_run": dry_run, "retention_days": retention_days, "cutoff": cutoff, "tenants": {}, "purged": 0, "messages_purged": 0}
    with db_session() as conn:
        tenant_ids = _tenant_ids(conn)
    for tid in tenant_ids:
        with db_session(tenant_id=tid) as conn:
            rows = conn.execute(
                "SELECT id FROM conversations WHERE tenant_id = ? AND deleted_at IS NOT NULL AND deleted_at < ?",
                (tid, cutoff),
            ).fetchall()
            ids = [str(r["id"]) for r in rows]
            if not ids:
                continue
            msg_count = 0
            att_count = 0
            if not dry_run:
                for cid in ids:
                    # Image blobs (base64 in chat_attachments) have no FK to messages: remove those
                    # only this conversation used, otherwise they would outlive the purge forever.
                    msgs = conn.execute(
                        "SELECT attachments FROM messages WHERE tenant_id = ? AND conversation_id = ?", (tid, cid)
                    ).fetchall()
                    gone_msgs = _image_ids(msgs)
                    msg_count += conn.execute(
                        "DELETE FROM messages WHERE tenant_id = ? AND conversation_id = ?", (tid, cid)
                    ).rowcount
                    conn.execute("DELETE FROM conversation_reads WHERE tenant_id = ? AND conversation_id = ?", (tid, cid))
                    conn.execute("DELETE FROM conversations WHERE tenant_id = ? AND id = ?", (tid, cid))
                    for att_id in gone_msgs:
                        if not _still_referenced(conn, tid, att_id):
                            att_count += conn.execute(
                                "DELETE FROM chat_attachments WHERE tenant_id = ? AND id = ?", (tid, att_id)
                            ).rowcount
            else:
                marks = ",".join("?" for _ in ids)
                msg_count = int(
                    conn.execute(
                        f"SELECT COUNT(*) AS n FROM messages WHERE tenant_id = ? AND conversation_id IN ({marks})",  # nosec B608 - only fixed fragments, placeholders or schema identifiers are interpolated; all values are bound parameters
                        [tid, *ids],
                    ).fetchone()["n"]
                )
            report["tenants"][tid] = {"conversations": len(ids), "messages": msg_count, "attachments": att_count}
            report["attachments_purged"] = int(report.get("attachments_purged", 0)) + att_count
            report["purged"] += len(ids)
            report["messages_purged"] += msg_count
    return report


def register_conversation_retention(app: FastAPI, *, require_tier, ok_response) -> None:
    @app.post("/api/v1/admin/retention/sweep", summary="Purge soft-deleted conversations past retention (owner only; dry-run by default)", tags=["Admin"])
    def admin_retention_sweep(
        request: Request,
        dry_run: bool = Query(default=True),
        retention_days: int = Query(default=RETENTION_DAYS, ge=1, le=3650),
        ctx: TenantContext = Depends(require_tier("super_admin")),
    ):
        with db_session() as conn:
            conn.set_user_context(ctx.user_id)
            me = conn.execute("SELECT email FROM users WHERE id = ?", (ctx.user_id,)).fetchone()
            if not me or str(me["email"]).strip().lower() not in allowed_emails():
                raise ApiError(403, "POLICY_DENIED", "Owner account only")
        return ok_response(request, sweep_soft_deleted_conversations(dry_run=dry_run, retention_days=retention_days))
