"""P22: document tags plus tag/text filter. Kept out of main.py on purpose.

Documents live under /api/v1/documents/{document_id}, which would shadow sibling literals such as
/documents/tags, so the list endpoints use their own prefixes:
  GET /api/v1/document-search   ?q= (filename or tag text) &tag= (exact tag) &limit=
  GET /api/v1/document-tags     the tenant's document tags with counts
  PUT /api/v1/documents/{id}/tags  replace a document's tag set
Tenant scoped; another tenant's document id is a 404. Deleted documents never show.
"""
from __future__ import annotations

from typing import Any

from fastapi import Depends, FastAPI, Query, Request
from pydantic import BaseModel, Field

from app.db import db_session, utc_now
from app.deps import ApiError, TenantContext, require_perm
from app.envelope import ok_response
from app.helpers import record_audit_event, require_uuid
from app.tag_utils import like_pattern, normalize_tag, normalize_tags


class DocumentTagsBody(BaseModel):
    tags: list[str] = Field(max_length=50)


def _tags_for(conn: Any, tenant_id: str, doc_ids: list[str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {d: [] for d in doc_ids}
    if not doc_ids:
        return out
    marks = ",".join("?" for _ in doc_ids)
    rows = conn.execute(
        f"SELECT document_id, tag FROM document_tags WHERE tenant_id = ? AND document_id IN ({marks}) ORDER BY tag",  # nosec B608 - only fixed fragments, placeholders or schema identifiers are interpolated; all values are bound parameters
        (tenant_id, *doc_ids),
    ).fetchall()
    for r in rows:
        out.setdefault(str(r["document_id"]), []).append(str(r["tag"]))
    return out


def search_documents(
    request: Request,
    q: str | None = Query(default=None, max_length=100),
    tag: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=100, ge=1, le=100),
    ctx: TenantContext = Depends(require_perm("document:read")),
):
    where = ["d.tenant_id = ?", "d.status != 'deleted'"]
    params: list[Any] = [ctx.tenant_id]
    if tag and tag.strip():
        where.append("EXISTS (SELECT 1 FROM document_tags ft WHERE ft.document_id = d.id AND ft.tenant_id = ? AND ft.tag = ?)")
        params += [ctx.tenant_id, normalize_tag(tag)]
    if q and q.strip():
        like = like_pattern(q)
        where.append(
            "(lower(d.filename) LIKE ? ESCAPE '\\' "
            "OR EXISTS (SELECT 1 FROM document_tags qt WHERE qt.document_id = d.id AND qt.tenant_id = ? AND qt.tag LIKE ? ESCAPE '\\'))"
        )
        params += [like, ctx.tenant_id, like]
    with db_session(tenant_id=ctx.tenant_id) as conn:
        rows = [dict(r) for r in conn.execute(f"SELECT d.* FROM documents d WHERE {' AND '.join(where)} ORDER BY d.created_at DESC, d.id LIMIT ?", (*params, limit)).fetchall()]  # nosec B608 - only fixed fragments, placeholders or schema identifiers are interpolated; all values are bound parameters
        tags = _tags_for(conn, ctx.tenant_id, [str(r["id"]) for r in rows])
    for r in rows:
        r["tags"] = tags.get(str(r["id"]), [])
    return ok_response(request, {"items": rows, "next_cursor": None})


def list_document_tags(request: Request, ctx: TenantContext = Depends(require_perm("document:read"))):
    with db_session(tenant_id=ctx.tenant_id) as conn:
        rows = conn.execute(
            "SELECT t.tag AS tag, COUNT(*) AS n FROM document_tags t JOIN documents d ON d.id = t.document_id AND d.tenant_id = t.tenant_id "
            "WHERE t.tenant_id = ? AND d.status != 'deleted' GROUP BY t.tag ORDER BY COUNT(*) DESC, t.tag",
            (ctx.tenant_id,),
        ).fetchall()
    return ok_response(request, {"items": [{"tag": str(r["tag"]), "count": int(r["n"])} for r in rows]})


def set_document_tags(request: Request, document_id: str, body: DocumentTagsBody, ctx: TenantContext = Depends(require_perm("document:write"))):
    document_id = require_uuid(document_id, "document_id")
    tags = normalize_tags(body.tags)
    now = utc_now()
    with db_session(tenant_id=ctx.tenant_id) as conn:
        if not conn.execute("SELECT id FROM documents WHERE id = ? AND tenant_id = ? AND status != 'deleted'", (document_id, ctx.tenant_id)).fetchone():
            raise ApiError(404, "NOT_FOUND", "Document not found")
        conn.execute("DELETE FROM document_tags WHERE document_id = ? AND tenant_id = ?", (document_id, ctx.tenant_id))
        for t in tags:
            conn.execute("INSERT INTO document_tags (document_id, tenant_id, tag, created_at) VALUES (?, ?, ?, ?)", (document_id, ctx.tenant_id, t, now))
        record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action="document.tags.update",
            resource_type="document",
            resource_id=document_id,
            outcome="success",
            correlation_id=ctx.correlation_id,
            metadata={"tag_count": len(tags)},
        )
    return ok_response(request, {"id": document_id, "tags": sorted(tags)})


def register_document_tags(app: FastAPI) -> None:
    app.get("/api/v1/document-search", summary="Search documents by filename and tag", tags=["Documents"])(search_documents)
    app.get("/api/v1/document-tags", summary="List document tags with counts", tags=["Documents"])(list_document_tags)
    app.put("/api/v1/documents/{document_id}/tags", summary="Replace a document's tags", tags=["Documents"])(set_document_tags)
