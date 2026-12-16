"""Document routes: /api/v1/documents CRUD, upload and delete.

Extracted from main.py 2026-12-06 (route-group split, audit item 8). Handlers
unchanged; deps come from the shared modules, not from main.
"""

from __future__ import annotations

from uuid import uuid4

from fastapi import Depends, Query, Request

from app.db import db_session
from app.deps import ApiError, TenantContext, require_perm
from app.envelope import ok_response
from app.helpers import record_audit_event, require_uuid, utc_now
from contracts import DocumentCreateRequest, DocumentUploadRequest
from worker.documents import DocumentSecurityError, process_document_bytes, sanitize_upload_filename, validate_uploaded_bytes


def register_documents(app) -> None:
    app.get("/api/v1/documents", summary="List documents", tags=["Documents"])(_list_documents)
    app.post("/api/v1/documents", status_code=201, summary="Register document", tags=["Documents"])(_create_document)
    app.get("/api/v1/documents/{document_id}", summary="Get document status", tags=["Documents"])(_get_document)
    app.post("/api/v1/documents/upload", status_code=201, summary="Upload, validate, and index document", tags=["Documents"])(_upload_document)
    app.delete("/api/v1/documents/{document_id}", summary="Delete document and all derived chunks/embeddings", tags=["Documents"])(_delete_document)


def _list_documents(request: Request, limit: int = Query(default=25, ge=1, le=100), ctx: TenantContext = Depends(require_perm("document:read"))):
    with db_session(tenant_id=ctx.tenant_id) as conn:
        rows = [dict(r) for r in conn.execute("SELECT * FROM documents WHERE tenant_id = ? AND status != 'deleted' ORDER BY created_at DESC LIMIT ?", (ctx.tenant_id, limit)).fetchall()]
    return ok_response(request, {"items": rows, "next_cursor": None})


def _create_document(request: Request, body: DocumentCreateRequest, ctx: TenantContext = Depends(require_perm("document:write"))):
    doc_id = str(uuid4())
    now = utc_now()
    with db_session(tenant_id=ctx.tenant_id) as conn:
        if body.project_id:
            project_id = require_uuid(body.project_id, "project_id")
            if not conn.execute("SELECT 1 FROM projects WHERE id = ? AND tenant_id = ?", (project_id, ctx.tenant_id)).fetchone():
                raise ApiError(404, "NOT_FOUND", "Project not found")
        conn.execute(
            """
            INSERT INTO documents (id, tenant_id, project_id, owner_id, filename, storage_key, mime_type, size_bytes, checksum, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)
            """,
            (doc_id, ctx.tenant_id, body.project_id, ctx.user_id, body.filename, body.storage_key, body.mime_type, body.size_bytes, body.checksum, now, now),
        )
    return ok_response(request, {"id": doc_id, "filename": body.filename, "status": "pending", "created_at": now}, status_code=201)


def _get_document(request: Request, document_id: str, ctx: TenantContext = Depends(require_perm("document:read"))):
    document_id = require_uuid(document_id, "document_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = conn.execute("SELECT * FROM documents WHERE id = ? AND tenant_id = ? AND status != 'deleted'", (document_id, ctx.tenant_id)).fetchone()
    if not row:
        raise ApiError(404, "NOT_FOUND", "Document not found")
    return ok_response(request, dict(row))


def _upload_document(
    request: Request,
    body: DocumentUploadRequest,
    ctx: TenantContext = Depends(require_perm("document:write")),
):
    import base64
    import hashlib

    try:
        raw_bytes = base64.b64decode(body.content_base64, validate=True)
    except Exception:
        raise ApiError(400, "VALIDATION_ERROR", "Invalid base64 document payload")

    try:
        validate_uploaded_bytes(raw_bytes, mime_type=body.mime_type, filename=body.filename)
    except DocumentSecurityError as exc:
        raise ApiError(400, "VALIDATION_ERROR", str(exc))

    doc_id = str(uuid4())
    now = utc_now()
    checksum = hashlib.sha256(raw_bytes).hexdigest()
    # S23: client-supplied names can carry path segments/control chars; store
    # only a sanitized basename, capped, before it reaches the DB/storage key.
    filename = sanitize_upload_filename(body.filename)
    storage_key = f"tenants/{ctx.tenant_id}/documents/{doc_id}/{filename}"

    project_id = body.project_id
    with db_session(tenant_id=ctx.tenant_id) as conn:
        if project_id is not None:
            # The client supplies project_id; without a tenant-scoped existence check a
            # document could be anchored to another tenant's (or a nonexistent) project.
            project_id = require_uuid(project_id, "project_id")
            proj = conn.execute(
                "SELECT id FROM projects WHERE id = ? AND tenant_id = ? AND status = 'active'",
                (project_id, ctx.tenant_id),
            ).fetchone()
            if not proj:
                raise ApiError(404, "NOT_FOUND", "Project not found")
        conn.execute(
            """
            INSERT INTO documents
                (id, tenant_id, project_id, owner_id, filename, storage_key, mime_type, size_bytes, checksum, status, progress_pct, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', 0, ?, ?)
            """,
            (doc_id, ctx.tenant_id, project_id, ctx.user_id, filename, storage_key, body.mime_type, len(raw_bytes), checksum, now, now),
        )
        record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action="document.uploaded",
            resource_type="document",
            resource_id=doc_id,
            outcome="success",
            correlation_id=ctx.correlation_id,
            trace_id=ctx.trace_id,
        )

    try:
        proc = process_document_bytes(
            tenant_id=ctx.tenant_id,
            document_id=doc_id,
            raw_bytes=raw_bytes,
            mime_type=body.mime_type,
            filename=filename,
            chunk_size=body.chunk_size,
            chunk_overlap=body.chunk_overlap,
        )
    except DocumentSecurityError as exc:
        raise ApiError(400, "VALIDATION_ERROR", str(exc))

    return ok_response(request, proc, status_code=201)


def _delete_document(
    request: Request,
    document_id: str,
    ctx: TenantContext = Depends(require_perm("document:write")),
):
    document_id = require_uuid(document_id, "document_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = conn.execute(
            "SELECT id FROM documents WHERE id = ? AND tenant_id = ? AND status != 'deleted'",
            (document_id, ctx.tenant_id),
        ).fetchone()
        if not row:
            raise ApiError(404, "NOT_FOUND", "Document not found")

        conn.execute("DELETE FROM document_chunks WHERE tenant_id = ? AND document_id = ?", (ctx.tenant_id, document_id))
        # S24: tags also derive from the document; leave no orphans behind.
        conn.execute("DELETE FROM document_tags WHERE tenant_id = ? AND document_id = ?", (ctx.tenant_id, document_id))
        conn.execute(
            "UPDATE documents SET status = 'deleted', progress_pct = 0, updated_at = ? WHERE id = ? AND tenant_id = ?",
            (utc_now(), document_id, ctx.tenant_id),
        )
        record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action="document.deleted",
            resource_type="document",
            resource_id=document_id,
            outcome="success",
            correlation_id=ctx.correlation_id,
            trace_id=ctx.trace_id,
        )
    return ok_response(request, {"id": document_id, "status": "deleted"})


