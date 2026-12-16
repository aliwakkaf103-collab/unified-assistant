"""P09: memory item edit with version history. Kept out of main.py on purpose.

POST /api/v1/memory/items/{id}/revise   create a superseding item (old one becomes 'superseded')
GET  /api/v1/memory/items/{id}/history  the supersede chain, oldest first, read-only

No new table: the existing memory_items.supersedes_id / status='superseded' mechanism is used.
"""
from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

from fastapi import Depends, FastAPI, Request
from pydantic import BaseModel, Field

from app.db import db_session, utc_now
from app.deps import ApiError, TenantContext, require_chat_user_scope, require_perm
from app.envelope import ok_response
from app.helpers import record_audit_event, require_uuid
from policies import contains_secret
from providers.embeddings import get_embedding_provider

MAX_CHAIN = 50
REVISABLE = ("active", "candidate")


class MemoryReviseRequest(BaseModel):
    content: str = Field(min_length=1, max_length=32768)
    category: str | None = Field(default=None, pattern=r"^(preference|fact|project_context|instruction|reference)$")
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


def _can_touch(item: Any, ctx: TenantContext) -> bool:
    owner = item["owner_user_id"]
    return not owner or str(owner) == ctx.user_id or ctx.role.value in {"owner", "admin"}


def _load(conn: Any, tenant_id: str, item_id: str) -> Any:
    return conn.execute(
        "SELECT * FROM memory_items WHERE id = ? AND tenant_id = ? AND status != 'deleted'", (item_id, tenant_id)
    ).fetchone()


def chain_ids(conn: Any, tenant_id: str, item_id: str) -> list[str]:
    """Every revision id linked to item_id through supersedes_id, in both directions (deleted rows included)."""
    seen: list[str] = [item_id]
    frontier = [item_id]
    while frontier and len(seen) < 500:
        cur = frontier.pop()
        parent = conn.execute("SELECT supersedes_id FROM memory_items WHERE id = ? AND tenant_id = ?", (cur, tenant_id)).fetchone()
        if parent and parent["supersedes_id"] and str(parent["supersedes_id"]) not in seen:
            seen.append(str(parent["supersedes_id"]))
            frontier.append(str(parent["supersedes_id"]))
        for ch in conn.execute("SELECT id FROM memory_items WHERE supersedes_id = ? AND tenant_id = ?", (cur, tenant_id)).fetchall():
            if str(ch["id"]) not in seen:
                seen.append(str(ch["id"]))
                frontier.append(str(ch["id"]))
    return seen


def revise_memory_item(
    request: Request,
    item_id: str,
    body: MemoryReviseRequest,
    ctx: TenantContext = Depends(require_perm("memory:write")),
):
    item_id = require_uuid(item_id, "item_id")
    if contains_secret(body.content):
        raise ApiError(400, "VALIDATION_ERROR", "Secrets, passwords, or API keys cannot be stored in memory")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        old = _load(conn, ctx.tenant_id, item_id)
        if not old:
            raise ApiError(404, "NOT_FOUND", "Memory item not found")
        if not _can_touch(old, ctx):
            raise ApiError(403, "POLICY_DENIED", "Cannot modify another user's private memory")
        if old["status"] not in REVISABLE:
            raise ApiError(409, "CONFLICT", "Only the current version of a memory item can be edited")
        if body.content == old["content"] and body.category in (None, old["category"]) and body.confidence in (None, float(old["confidence"])):
            raise ApiError(400, "VALIDATION_ERROR", "No change to save")

        new_id = str(uuid4())
        now = utc_now()
        category = body.category if body.category is not None else old["category"]
        confidence = body.confidence if body.confidence is not None else float(old["confidence"])
        emb = get_embedding_provider().embed_text(f"{old['subject']}: {body.content}")
        try:
            prov = json.loads(old["provenance"] or "{}")
            if not isinstance(prov, dict):
                prov = {}
        except (TypeError, ValueError):
            prov = {}
        prov.update({"revised_from": item_id, "revised_at": now, "actor_id": ctx.user_id})
        # Old row first: it frees the (subject, category) 'active' slot for the new row.
        conn.execute(
            "UPDATE memory_items SET status = 'superseded', updated_at = ? WHERE id = ? AND tenant_id = ?",
            (now, item_id, ctx.tenant_id),
        )
        conn.execute(
            """
            INSERT INTO memory_items
                (id, tenant_id, project_id, owner_user_id, subject, memory_type, category, status, content, sensitivity,
                 confidence, source, provenance, embedding, embedding_model, conflict_with_id, supersedes_id, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?)
            """,
            (
                new_id, ctx.tenant_id, old["project_id"], old["owner_user_id"] or ctx.user_id, old["subject"], old["memory_type"],
                category, old["status"], body.content, old["sensitivity"], confidence, old["source"],
                json.dumps(prov, ensure_ascii=False), json.dumps(emb.vector), emb.model, item_id, now, now,
            ),
        )
        record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action="memory.revised",
            resource_type="memory_item",
            resource_id=new_id,
            outcome="success",
            correlation_id=ctx.correlation_id,
            trace_id=ctx.trace_id,
        )
    return ok_response(request, {"id": new_id, "supersedes_id": item_id, "status": old["status"], "category": category, "confidence": confidence, "created_at": now}, status_code=201)


def memory_item_history(
    request: Request,
    item_id: str,
    ctx: TenantContext = Depends(require_perm("memory:read")),
):
    item_id = require_uuid(item_id, "item_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        start = _load(conn, ctx.tenant_id, item_id)
        if not start:
            raise ApiError(404, "NOT_FOUND", "Memory item not found")
        if not _can_touch(start, ctx):
            raise ApiError(403, "POLICY_DENIED", "Cannot read another user's private memory")
        seen = {str(start["id"])}
        chain = [start]
        cur = start
        while cur["supersedes_id"] and len(chain) < MAX_CHAIN:  # walk back to the oldest version
            parent = _load(conn, ctx.tenant_id, str(cur["supersedes_id"]))
            if not parent or str(parent["id"]) in seen:
                break
            seen.add(str(parent["id"]))
            chain.insert(0, parent)
            cur = parent
        cur = start
        while len(chain) < MAX_CHAIN:  # walk forward to the newest version
            child = conn.execute(
                "SELECT * FROM memory_items WHERE supersedes_id = ? AND tenant_id = ? AND status != 'deleted' ORDER BY created_at DESC LIMIT 1",
                (str(cur["id"]), ctx.tenant_id),
            ).fetchone()
            if not child or str(child["id"]) in seen:
                break
            seen.add(str(child["id"]))
            chain.append(child)
            cur = child
        current_id = str(chain[-1]["id"])
        items = [
            {
                "id": str(r["id"]),
                "content": r["content"],
                "category": r["category"],
                "confidence": float(r["confidence"]),
                "status": r["status"],
                "created_at": r["created_at"],
                "updated_at": r["updated_at"],
                "is_current": str(r["id"]) == current_id,
            }
            for r in chain
        ]
    return ok_response(request, {"items": items, "current_id": current_id})


def register_memory_versions(app: FastAPI) -> None:
    app.post("/api/v1/memory/items/{item_id}/revise", status_code=201, summary="Edit a memory item by creating a superseding version", tags=["Memory"], dependencies=[Depends(require_chat_user_scope("memory_own"))])(revise_memory_item)
    app.get("/api/v1/memory/items/{item_id}/history", summary="Memory item version history (supersede chain)", tags=["Memory"], dependencies=[Depends(require_chat_user_scope("memory_own"))])(memory_item_history)
