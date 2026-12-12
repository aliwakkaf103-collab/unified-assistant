"""P23: re-index one document from its stored chunks. Kept out of main.py on purpose.

POST /api/v1/documents/{document_id}/reindex
The original upload bytes are not stored, so a re-index re-embeds the chunks already saved (same text, same order)
with the embedding provider that is current now. Use it after the embedding model or key changed, or when a
document shows 'failed' but still has chunks. The document stays searchable while it runs (status flips to
'processing' only for the compare-and-swap claim), and a failed run restores the previous status and keeps the
old vectors. Bounded to 500 chunks. A document that is already processing (fresh) is a 409.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import Depends, FastAPI, Request

from app.db import db_session, utc_now
from app.deps import ApiError, TenantContext, require_perm
from app.envelope import ok_response
from app.helpers import record_audit_event, require_uuid
from providers.embeddings import get_embedding_provider

MAX_CHUNKS = 500
STALE_PROCESSING = timedelta(minutes=10)


def _as_utc(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _embed_all(provider: Any, texts: list[str]) -> list[Any]:
    batch = getattr(provider, "embed_texts", None)
    out = batch(texts) if callable(batch) else [provider.embed_text(t) for t in texts]
    if len(out) != len(texts):
        raise RuntimeError("embedding count mismatch")
    return list(out)


def reindex_document(request: Request, document_id: str, ctx: TenantContext = Depends(require_perm("document:write"))):
    document_id = require_uuid(document_id, "document_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        doc = conn.execute("SELECT id, status, updated_at FROM documents WHERE id = ? AND tenant_id = ? AND status != 'deleted'", (document_id, ctx.tenant_id)).fetchone()
        if not doc:
            raise ApiError(404, "NOT_FOUND", "Document not found")
        previous = str(doc["status"])
        if previous == "processing":
            updated = _as_utc(doc["updated_at"])
            if updated is None or datetime.now(timezone.utc) - updated < STALE_PROCESSING:
                raise ApiError(409, "CONFLICT", "This document is already being processed")
        chunks = conn.execute(
            "SELECT id, content FROM document_chunks WHERE tenant_id = ? AND document_id = ? ORDER BY chunk_index LIMIT ?",
            (ctx.tenant_id, document_id, MAX_CHUNKS + 1),
        ).fetchall()
        if not chunks:
            raise ApiError(409, "CONFLICT", "This document has no stored chunks to re-index; upload it again")
        if len(chunks) > MAX_CHUNKS:
            raise ApiError(413, "PAYLOAD_TOO_LARGE", f"Documents over {MAX_CHUNKS} chunks cannot be re-indexed")
        claim = conn.execute(
            "UPDATE documents SET status = 'processing', progress_pct = 10, updated_at = ? WHERE id = ? AND tenant_id = ? AND status = ?",
            (utc_now(), document_id, ctx.tenant_id, previous),
        )
        if int(claim.rowcount or 0) != 1:
            raise ApiError(409, "CONFLICT", "This document changed while starting the re-index; try again")
    rows = [(str(c["id"]), str(c["content"])) for c in chunks]

    # Embed outside the DB session (network call).
    try:
        results = _embed_all(get_embedding_provider(), [text for _, text in rows])
        if any(not list(r.vector) for r in results):
            raise RuntimeError("empty vector")
    except Exception as exc:
        with db_session(tenant_id=ctx.tenant_id) as conn:
            conn.execute(
                "UPDATE documents SET status = ?, updated_at = ? WHERE id = ? AND tenant_id = ?",
                (previous if previous in ("indexed", "failed", "pending") else "failed", utc_now(), document_id, ctx.tenant_id),
            )
        raise ApiError(502, "UPSTREAM_ERROR", "Embedding failed; the previous index was kept") from exc

    with db_session(tenant_id=ctx.tenant_id) as conn:
        for (chunk_id, _), emb in zip(rows, results):
            conn.execute(
                "UPDATE document_chunks SET embedding = ?, embedding_model = ?, embedding_dim = ? WHERE id = ? AND tenant_id = ?",
                (json.dumps(list(emb.vector)), emb.model, emb.dimensions, chunk_id, ctx.tenant_id),
            )
        conn.execute(
            "UPDATE documents SET status = 'indexed', progress_pct = 100, error_detail = NULL, updated_at = ? WHERE id = ? AND tenant_id = ?",
            (utc_now(), document_id, ctx.tenant_id),
        )
        record_audit_event(
            conn, tenant_id=ctx.tenant_id, actor_type="user", actor_id=ctx.user_id, action="document.reindexed",
            resource_type="document", resource_id=document_id, outcome="success",
            correlation_id=ctx.correlation_id, trace_id=ctx.trace_id, metadata={"chunks": len(rows), "previous_status": previous},
        )
    return ok_response(request, {"id": document_id, "status": "indexed", "progress_pct": 100, "chunks_count": len(rows), "previous_status": previous})


def register_document_reindex(app: FastAPI) -> None:
    app.post("/api/v1/documents/{document_id}/reindex", summary="Re-index a document from its stored chunks", tags=["Documents"])(reindex_document)
