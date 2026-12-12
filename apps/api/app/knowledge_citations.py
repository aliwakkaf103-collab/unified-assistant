"""P24: document citations with the full source chunk. Kept out of main.py on purpose.

GET /api/v1/knowledge/citations ?query= (required) &document_id= &limit=
Ranks document chunks with the same hybrid search as /knowledge/search, but returns the whole stored chunk
(not a 320-char snippet) with filename, page and section, so the UI can show exactly what a passage came from.
Retrieval only: no answer is generated here. Chunk text is untrusted data and is flagged as such.
"""
from __future__ import annotations

from typing import Any

from fastapi import Depends, FastAPI, Query, Request

from app.db import db_session
from app.deps import ApiError, TenantContext, require_perm
from app.envelope import ok_response
from app.helpers import require_uuid
from app.services.knowledge import hybrid_knowledge_search

MAX_CHUNK_CHARS = 2000


def get_citations(
    request: Request,
    query: str = Query(min_length=1, max_length=500),
    document_id: str | None = None,
    limit: int = Query(default=5, ge=1, le=10),
    ctx: TenantContext = Depends(require_perm("document:read")),
):
    if not query.strip():
        raise ApiError(400, "VALIDATION_ERROR", "query must not be blank")
    if document_id:
        document_id = require_uuid(document_id, "document_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        hits = [
            h for h in hybrid_knowledge_search(conn, tenant_id=ctx.tenant_id, query=query, document_id=document_id, limit=limit * 4)
            if h.get("source_type") == "document_chunk"
        ][:limit]
        full: dict[str, Any] = {}
        for h in hits:
            row = conn.execute(
                "SELECT content, chunk_index FROM document_chunks WHERE id = ? AND tenant_id = ?", (h["id"], ctx.tenant_id)
            ).fetchone()
            if row:
                full[str(h["id"])] = row
    items = []
    for n, h in enumerate(hits, start=1):
        row = full.get(str(h["id"]))
        text = str(row["content"]) if row else str(h.get("snippet") or "")
        items.append(
            {
                "n": n,
                "chunk_id": str(h["id"]),
                "document_id": str(h["document_id"]),
                "filename": h.get("filename"),
                "page_number": h.get("page_number"),
                "section_title": h.get("section_title"),
                "chunk_index": int(row["chunk_index"]) if row else None,
                "score": h.get("score"),
                "text": text[:MAX_CHUNK_CHARS],
                "truncated": len(text) > MAX_CHUNK_CHARS,
                "untrusted_content": True,
            }
        )
    return ok_response(request, {"query": query.strip(), "items": items})


def register_knowledge_citations(app: FastAPI) -> None:
    app.get("/api/v1/knowledge/citations", summary="Document passages for a question, with the full source chunk", tags=["Knowledge"])(get_citations)
