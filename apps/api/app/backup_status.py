"""Backup status ingest (M8). The weekly Neon backup runs outside the app (scripts/neon_backup.py), so it reports
its result here and a monitor (services/monitors.check_backup) alerts when reports stop or fail.

OFF by default: the route answers 404 unless BOTH A30_BACKUP_REPORT_TOKEN and A30_BACKUP_REPORT_TENANT_ID are set.
Auth is that one shared secret (Bearer, constant-time compare); it grants only this write-only report and nothing else.
No migration: a report is one audit_events row (actor system, action backup.reported) in the configured tenant.
The body carries no secrets or paths: ok, bytes, table_data_entries, sha256.
"""
from __future__ import annotations

import hmac
import os
import re
from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, Header, Request
from pydantic import BaseModel, Field

from app.db import db_session
from app.deps import ApiError
from app.envelope import ok_response
from app.helpers import record_audit_event

ACTION = "backup.reported"


class BackupReport(BaseModel):
    ok: bool
    bytes: int = Field(default=0, ge=0, le=10**13)
    table_data_entries: int = Field(default=0, ge=0, le=100000)
    sha256: str = Field(default="", max_length=64)


def report_config() -> tuple[str, str] | None:
    token = os.getenv("A30_BACKUP_REPORT_TOKEN", "").strip()
    tenant = os.getenv("A30_BACKUP_REPORT_TENANT_ID", "").strip()
    return (token, tenant) if token and tenant else None


def post_backup_report(request: Request, body: BackupReport, authorization: str | None = Header(default=None)):
    cfg = report_config()
    if cfg is None:
        raise ApiError(404, "NOT_FOUND", "Not found")
    token, tenant_id = cfg
    supplied = authorization[7:].strip() if authorization and authorization.lower().startswith("bearer ") else ""
    if not supplied or not hmac.compare_digest(supplied.encode(), token.encode()):
        raise ApiError(401, "UNAUTHENTICATED", "Invalid report token")
    if body.sha256 and not re.fullmatch(r"[0-9a-fA-F]{64}", body.sha256):
        raise ApiError(400, "VALIDATION_ERROR", "sha256 must be 64 hex characters")
    with db_session(tenant_id=tenant_id) as conn:
        if not conn.execute("SELECT 1 FROM tenants WHERE id = ?", (tenant_id,)).fetchone():
            raise ApiError(404, "NOT_FOUND", "Not found")
        record_audit_event(
            conn, tenant_id=tenant_id, actor_type="system", actor_id=None, action=ACTION, resource_type="backup",
            resource_id=None, outcome="success" if body.ok else "failed",
            metadata={"bytes": body.bytes, "table_data_entries": body.table_data_entries, "sha256": body.sha256.lower()},
        )
    return ok_response(request, {"recorded": True}, status_code=201)


def latest_report(conn: Any, tenant_id: str) -> dict[str, Any] | None:
    """Newest backup.reported event for the tenant: {at: datetime, ok: bool} or None."""
    row = conn.execute(
        "SELECT occurred_at, outcome FROM audit_events WHERE tenant_id = ? AND action = ? ORDER BY occurred_at DESC LIMIT 1",
        (tenant_id, ACTION),
    ).fetchone()
    if not row:
        return None
    at = row["occurred_at"]
    if not isinstance(at, datetime):
        at = datetime.fromisoformat(str(at).replace("Z", "+00:00"))
    return {"at": at if at.tzinfo else at.replace(tzinfo=timezone.utc), "ok": row["outcome"] == "success"}


def register_backup_status(app: FastAPI) -> None:
    app.post("/api/v1/ops/backup-report", status_code=201, summary="Report a backup result (token, off by default)", tags=["Operations"])(post_backup_report)
