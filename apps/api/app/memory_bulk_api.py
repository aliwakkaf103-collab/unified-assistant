"""W27: bulk approve/reject for memory items.

The Memory screen reviewed items one at a time, which does not scale past a
handful of pending items. This endpoint applies one decision (active =
approve, or rejected) to up to 100 ids in one call. Supersede is deliberately
excluded: it needs a per-item target. Items that are missing, deleted, or
already in the requested state are reported as skipped, never as errors - a
bulk action must be safe to retry after a partial network failure.
"""
from __future__ import annotations

from fastapi import Depends, FastAPI, Request
from pydantic import BaseModel, Field

from app.db import db_session
from app.deps import ApiError, TenantContext, require_chat_user_scope, require_perm
from app.envelope import ok_response
from app.helpers import record_audit_event, require_uuid, utc_now

MAX_IDS = 100


class MemoryBulkDecideRequest(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=MAX_IDS)
    decision: str = Field(pattern=r"^(active|rejected)$")


def register_memory_bulk(app: FastAPI) -> None:
    @app.post("/api/v1/memory/items/bulk-decide", summary="Bulk approve/reject memory items (W27)", tags=["Memory"], dependencies=[Depends(require_chat_user_scope("memory_own"))])
    def bulk_decide(request: Request, body: MemoryBulkDecideRequest, ctx: TenantContext = Depends(require_perm("memory:approve"))):
        now = utc_now()
        decided: list[str] = []
        skipped: list[dict[str, str]] = []
        with db_session(tenant_id=ctx.tenant_id) as conn:
            for raw_id in body.ids:
                try:
                    item_id = require_uuid(raw_id, "ids[]")
                except ApiError:
                    skipped.append({"id": raw_id, "reason": "invalid_id"})
                    continue
                item = conn.execute(
                    "SELECT id, status FROM memory_items WHERE id = ? AND tenant_id = ? AND status != 'deleted'",
                    (item_id, ctx.tenant_id),
                ).fetchone()
                if item is None:
                    skipped.append({"id": item_id, "reason": "not_found"})
                    continue
                if str(item["status"]) == body.decision:
                    skipped.append({"id": item_id, "reason": "already_decided"})
                    continue
                conn.execute(
                    "UPDATE memory_items SET status = ?, reviewed_by = ?, reviewed_at = ?, updated_at = ? WHERE id = ? AND tenant_id = ?",
                    (body.decision, ctx.user_id, now, now, item_id, ctx.tenant_id),
                )
                record_audit_event(
                    conn, tenant_id=ctx.tenant_id, actor_type="user", actor_id=ctx.user_id,
                    action=f"memory.{body.decision}", resource_type="memory_item", resource_id=item_id,
                    outcome="success", correlation_id=ctx.correlation_id, trace_id=ctx.trace_id,
                    metadata={"bulk": True},
                )
                decided.append(item_id)
        return ok_response(request, {"decision": body.decision, "decided": decided, "skipped": skipped, "reviewed_at": now})
