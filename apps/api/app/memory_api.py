"""Memory routes: /api/v1/memory search, export, items and auto-curation.

Extracted from main.py 2026-12-06 (route-group split, audit item 8). Handlers
unchanged; deps come from the shared modules, not from main. The curation
helpers (_coerce_embedding, _load_active_memory_items, _apply_auto_curation)
moved to app/services/memory_curation.py, which both this module and main.py
import.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

from fastapi import Depends, Header, Query, Request

from app.conv_search import escape_like as _escape_like
from app.db import db_session
from app.deps import ApiError, TenantContext, require_chat_user_scope, require_perm
from app.envelope import ok_response
from app.helpers import (
    dump_model,
    enqueue_outbox_event,
    get_idempotency_record,
    hash_payload,
    iso_ts,
    record_audit_event,
    require_uuid,
    save_idempotency_record,
    utc_now,
)
from app.memory_pins import check_can_pin, is_pinned, parse_expiry
from app.services.memory_curation import _apply_auto_curation
from app.services.memory_export import export_memory
from contracts import MemoryApproveRequest, MemoryItemCreateRequest, MemoryItemUpdateRequest
from policies import contains_secret
from providers.embeddings import get_embedding_provider

_MEMORY_SCOPE = [Depends(require_chat_user_scope("memory_own"))]


def register_memory(app) -> None:
    app.get("/api/v1/memory/search", summary="Search memory items", tags=["Memory"], dependencies=_MEMORY_SCOPE)(_search_memory)
    app.get("/api/v1/memory/export", summary="Export my memory as JSON", tags=["Memory"], dependencies=_MEMORY_SCOPE)(_export_memory_items)
    app.post("/api/v1/memory/items", status_code=201, summary="Create memory item", tags=["Memory"], dependencies=_MEMORY_SCOPE)(_create_memory_item)
    app.post("/api/v1/memory/auto-curate", summary="Auto-curate pending memory candidates", tags=["Memory"], dependencies=_MEMORY_SCOPE)(_auto_curate_memory)
    app.post("/api/v1/memory/items/{item_id}/approve", summary="Approve or reject memory item", tags=["Memory"], dependencies=_MEMORY_SCOPE)(_approve_memory_item)
    app.delete("/api/v1/memory/items/{item_id}", summary="Delete memory item", tags=["Memory"], dependencies=_MEMORY_SCOPE)(_delete_memory_item)
    app.patch("/api/v1/memory/items/{item_id}", summary="Update or merge memory item", tags=["Memory"], dependencies=_MEMORY_SCOPE)(_update_memory_item)


def _search_memory(
    request: Request,
    subject: str | None = Query(default=None, max_length=200),
    query: str | None = Query(default=None, max_length=500),
    types: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=25, ge=1, le=100),
    cursor: str | None = Query(default=None, max_length=12, pattern=r"^[0-9]{1,6}$"),
    ctx: TenantContext = Depends(require_perm("memory:read")),
):
    offset = int(cursor) if cursor else 0
    with db_session(tenant_id=ctx.tenant_id) as conn:
        sql = "SELECT * FROM memory_items WHERE tenant_id = ? AND status IN ('active', 'candidate')"
        params: list[Any] = [ctx.tenant_id]
        if subject:
            sql += " AND subject = ?"
            params.append(subject)
        if types:
            type_list = [t.strip() for t in types.split(",") if t.strip()]
            if type_list:
                placeholders = ",".join("?" for _ in type_list)
                sql += f" AND memory_type IN ({placeholders})"
                params.extend(type_list)
        if query:
            # PostgreSQL LIKE is case-sensitive (SQLite's is not) and % / _ in
            # user input acted as wildcards: lower both sides and escape.
            sql += " AND LOWER(content) LIKE LOWER(?) ESCAPE '\\'"
            params.append(f"%{_escape_like(query)}%")
        # id breaks ties so pages never repeat or skip rows. One extra row tells us whether another page exists.
        sql += " ORDER BY confidence DESC, created_at DESC, id LIMIT ? OFFSET ?"
        params.extend([limit + 1, offset])
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    next_cursor = str(offset + limit) if len(rows) > limit else None
    return ok_response(request, {"items": rows[:limit], "next_cursor": next_cursor})


def _export_memory_items(
    request: Request,
    ctx: TenantContext = Depends(require_perm("memory:read")),
):
    # E03 service; confidential/restricted items stay withheld (counted in withheld_sensitive).
    with db_session(tenant_id=ctx.tenant_id) as conn:
        payload = export_memory(conn, tenant_id=ctx.tenant_id)
    return ok_response(request, payload)


def _create_memory_item(
    request: Request,
    body: MemoryItemCreateRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key", max_length=200),
    ctx: TenantContext = Depends(require_perm("memory:write")),
):
    if contains_secret(body.content):
        raise ApiError(400, "VALIDATION_ERROR", "Secrets, passwords, or API keys cannot be stored in memory")

    req_hash = hash_payload(dump_model(body))
    if idempotency_key:
        # B132-followup: same replay semantics as POST /projects. Checked in its own
        # short read before the embedding call so a replay stays cheap; the record is
        # saved inside the create transaction below.
        with db_session(tenant_id=ctx.tenant_id) as conn:
            existing_idem = get_idempotency_record(conn, tenant_id=ctx.tenant_id, idempotency_key=idempotency_key)
            if existing_idem:
                if existing_idem["request_hash"] != req_hash:
                    raise ApiError(409, "CONFLICT", "Idempotency-Key reused with different payload")
                cached = existing_idem["response_body"]
                return ok_response(
                    request,
                    cached if isinstance(cached, dict) else json.loads(cached),
                    status_code=existing_idem["response_status"],
                )

    item_id = str(uuid4())
    now = utc_now()
    provenance = {"extracted_at": now, "actor_id": ctx.user_id, "policy_version": "v2.0"}
    emb = get_embedding_provider().embed_text(f"{body.subject}: {body.content}")
    conflict_id = None
    project_id = body.project_id
    with db_session(tenant_id=ctx.tenant_id) as conn:
        if project_id:
            # Client-supplied id: it must be one of this tenant's projects, never another tenant's.
            project_id = require_uuid(project_id, "project_id")
            if not conn.execute("SELECT 1 FROM projects WHERE id = ? AND tenant_id = ?", (project_id, ctx.tenant_id)).fetchone():
                raise ApiError(404, "NOT_FOUND", "Project not found")
        existing_active = conn.execute(
            """
            SELECT id, content FROM memory_items
            WHERE tenant_id = ? AND subject = ? AND category = ? AND status = 'active'
            ORDER BY updated_at DESC LIMIT 1
            """,
            (ctx.tenant_id, body.subject, body.category),
        ).fetchone()
        if existing_active and existing_active["content"] == body.content:
            # The identical fact is already live: storing it again would be pure noise.
            return ok_response(
                request,
                {"id": str(existing_active["id"]), "status": "active", "duplicate": True, "conflict_with_id": None},
                status_code=200,
            )
        if existing_active and existing_active["content"] != body.content:
            conflict_id = str(existing_active["id"])

        conn.execute(
            """
            INSERT INTO memory_items
                (id, tenant_id, project_id, owner_user_id, subject, memory_type, category, status, content, sensitivity, confidence, source, provenance, embedding, embedding_model, conflict_with_id, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'candidate', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                item_id,
                ctx.tenant_id,
                project_id,
                ctx.user_id,
                body.subject,
                body.memory_type,
                body.category,
                body.content,
                body.sensitivity,
                body.confidence,
                body.source,
                json.dumps(provenance, ensure_ascii=False),
                json.dumps(emb.vector),
                emb.model,
                conflict_id,
                now,
                now,
            ),
        )
        enqueue_outbox_event(
            conn,
            tenant_id=ctx.tenant_id,
            source="ai.memory",
            event_type="memory.candidate_created.v1",
            aggregate_type="memory_item",
            aggregate_id=item_id,
            correlation_id=ctx.correlation_id,
            data={"memory_item_id": item_id, "subject": body.subject, "category": body.category, "conflict_with_id": conflict_id},
        )
        curation = _apply_auto_curation(
            conn, ctx.tenant_id, item_id, actor_id=ctx.user_id, correlation_id=ctx.correlation_id, trace_id=ctx.trace_id
        )
        final_status = {"promote": "active", "reject": "rejected"}.get(curation["decision"], "candidate")
        result = {
            "id": item_id,
            "status": final_status,
            "auto_curation": curation,
            "conflict_with_id": curation.get("conflict_with_id") or conflict_id,
            "created_at": now,
        }
        if idempotency_key:
            save_idempotency_record(
                conn,
                tenant_id=ctx.tenant_id,
                idempotency_key=idempotency_key,
                method="POST",
                path="/api/v1/memory/items",
                request_hash=req_hash,
                response_status=201,
                response_body=result,
            )
    return ok_response(request, result, status_code=201)


def _auto_curate_memory(request: Request, ctx: TenantContext = Depends(require_perm("memory:approve"))):
    """Sweep every queued candidate through automatic curation: clear facts go
    active, duplicates/noise are rejected, and only genuine conflicts or
    sensitive/low-confidence items stay in the review queue."""
    batch_cap = 50
    with db_session(tenant_id=ctx.tenant_id) as conn:
        rows = conn.execute(
            # Oldest-touched first: the review path bumps updated_at, so kept items
            # rotate to the back and a capped batch cannot starve the tail.
            "SELECT id FROM memory_items WHERE tenant_id = ? AND status = 'candidate' ORDER BY updated_at ASC LIMIT ?",
            (ctx.tenant_id, batch_cap + 1),
        ).fetchall()
        has_more = len(rows) > batch_cap
        rows = rows[:batch_cap]
        summary = {"promoted": 0, "rejected": 0, "kept": 0}
        details: list[dict[str, Any]] = []
        for row in rows:
            outcome = _apply_auto_curation(
                conn, ctx.tenant_id, str(row["id"]), actor_id=ctx.user_id, correlation_id=ctx.correlation_id, trace_id=ctx.trace_id
            )
            key = {"promote": "promoted", "reject": "rejected"}.get(outcome["decision"], "kept")
            summary[key] += 1
            details.append({"id": str(row["id"]), **outcome})
    return ok_response(request, {"processed": len(rows), **summary, "items": details, "has_more": has_more})


def _approve_memory_item(
    request: Request,
    item_id: str,
    body: MemoryApproveRequest,
    ctx: TenantContext = Depends(require_perm("memory:approve")),
):
    item_id = require_uuid(item_id, "item_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        item = conn.execute("SELECT * FROM memory_items WHERE id = ? AND tenant_id = ? AND status != 'deleted'", (item_id, ctx.tenant_id)).fetchone()
        if not item:
            raise ApiError(404, "NOT_FOUND", "Memory item not found")

        if body.supersedes_id:
            if body.supersedes_id == item_id:
                raise ApiError(400, "VALIDATION_ERROR", "A memory item cannot supersede itself")
            supersedes_id = require_uuid(body.supersedes_id, "supersedes_id")
            target = conn.execute(
                "SELECT id FROM memory_items WHERE id = ? AND tenant_id = ? AND status != 'deleted'", (supersedes_id, ctx.tenant_id)
            ).fetchone()
            if not target:
                raise ApiError(404, "NOT_FOUND", "Superseded memory item not found")

        now = utc_now()
        conn.execute(
            """
            UPDATE memory_items
            SET status = ?, supersedes_id = ?, reviewed_by = ?, reviewed_at = ?, updated_at = ?
            WHERE id = ? AND tenant_id = ?
            """,
            (body.decision, body.supersedes_id, ctx.user_id, now, now, item_id, ctx.tenant_id),
        )
        if body.supersedes_id:
            conn.execute(
                "UPDATE memory_items SET status = 'superseded', updated_at = ? WHERE id = ? AND tenant_id = ?",
                (now, body.supersedes_id, ctx.tenant_id),
            )
        record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action=f"memory.{body.decision}",
            resource_type="memory_item",
            resource_id=item_id,
            outcome="success",
            correlation_id=ctx.correlation_id,
            trace_id=ctx.trace_id,
        )
    return ok_response(request, {"id": item_id, "status": body.decision, "reviewed_at": now})


def _delete_memory_item(request: Request, item_id: str, ctx: TenantContext = Depends(require_perm("memory:delete"))):
    item_id = require_uuid(item_id, "item_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        item = conn.execute("SELECT id FROM memory_items WHERE id = ? AND tenant_id = ? AND status != 'deleted'", (item_id, ctx.tenant_id)).fetchone()
        if not item:
            raise ApiError(404, "NOT_FOUND", "Memory item not found")
        now = utc_now()
        # Deleting an item removes every revision of it (P09 history keeps superseded text otherwise).
        from app.memory_versions import chain_ids

        for rid in chain_ids(conn, ctx.tenant_id, item_id):
            conn.execute("UPDATE memory_items SET status = 'deleted', content = '', embedding = NULL, updated_at = ? WHERE id = ? AND tenant_id = ?", (now, rid, ctx.tenant_id))
        record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action="memory.deleted",
            resource_type="memory_item",
            resource_id=item_id,
            outcome="success",
            correlation_id=ctx.correlation_id,
            trace_id=ctx.trace_id,
        )
    return ok_response(request, {"id": item_id, "status": "deleted"})


# ============================================================
# Approvals
# ============================================================


def _update_memory_item(
    request: Request,
    item_id: str,
    body: MemoryItemUpdateRequest,
    ctx: TenantContext = Depends(require_perm("memory:write")),
):
    item_id = require_uuid(item_id, "item_id")
    if body.content and contains_secret(body.content):
        raise ApiError(400, "VALIDATION_ERROR", "Secrets, passwords, or API keys cannot be stored in memory")

    with db_session(tenant_id=ctx.tenant_id) as conn:
        item = conn.execute(
            "SELECT * FROM memory_items WHERE id = ? AND tenant_id = ? AND status != 'deleted'",
            (item_id, ctx.tenant_id),
        ).fetchone()
        if not item:
            raise ApiError(404, "NOT_FOUND", "Memory item not found")
        if item["owner_user_id"] and str(item["owner_user_id"]) != ctx.user_id and ctx.role.value not in {"owner", "admin"}:
            raise ApiError(403, "POLICY_DENIED", "Cannot modify another user's private memory")

        new_content = body.content if body.content is not None else item["content"]
        new_cat = body.category if body.category is not None else item["category"]
        new_conf = body.confidence if body.confidence is not None else float(item["confidence"])
        emb = get_embedding_provider().embed_text(f"{item['subject']}: {new_content}")
        now = utc_now()
        conflict_id = None if body.resolve_conflict else item["conflict_with_id"]
        new_pinned = is_pinned(item["pinned"]) if body.pinned is None else body.pinned
        if body.pinned and not is_pinned(item["pinned"]):
            check_can_pin(conn, ctx.tenant_id, item)  # P10: active only, capped per tenant
        new_expiry = item["expires_at"]
        if body.clear_expiry:
            new_expiry = None
        elif body.expires_at is not None:
            new_expiry = parse_expiry(body.expires_at)  # P13: ISO, future

        conn.execute(
            """
            UPDATE memory_items
            SET content = ?, category = ?, confidence = ?, embedding = ?, embedding_model = ?, conflict_with_id = ?, pinned = ?, expires_at = ?, updated_at = ?
            WHERE id = ? AND tenant_id = ?
            """,
            (new_content, new_cat, new_conf, json.dumps(emb.vector), emb.model, conflict_id, bool(new_pinned) if conn.dialect == "postgresql" else int(bool(new_pinned)), new_expiry, now, item_id, ctx.tenant_id),
        )
        record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action="memory.updated",
            resource_type="memory_item",
            resource_id=item_id,
            outcome="success",
            correlation_id=ctx.correlation_id,
            trace_id=ctx.trace_id,
        )
    return ok_response(request, {"id": item_id, "category": new_cat, "confidence": new_conf, "pinned": bool(new_pinned), "expires_at": iso_ts(new_expiry) or None, "updated_at": now})


