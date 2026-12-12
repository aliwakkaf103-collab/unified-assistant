"""Knowledge group: hybrid semantic + keyword search across documents and memory.

Extracted from main.py (main.py split, slice 20). Handlers are private; register_knowledge()
attaches them to the app.
"""
from __future__ import annotations

from fastapi import Depends, Query, Request

from app.db import db_session
from app.deps import require_perm
from app.envelope import ok_response
from app.helpers import require_uuid
from app.services.knowledge import hybrid_knowledge_search
from domain import TenantContext


def register_knowledge(app) -> None:
    app.get("/api/v1/knowledge/search", summary="Hybrid semantic and keyword search across documents and memory", tags=["Knowledge"])(_search_knowledge)


def _search_knowledge(
    request: Request,
    query: str = Query(default=""),
    project_id: str | None = None,
    document_id: str | None = None,
    category: str | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    ctx: TenantContext = Depends(require_perm("memory:read")),
):
    if project_id:
        project_id = require_uuid(project_id, "project_id")
    if document_id:
        document_id = require_uuid(document_id, "document_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        items = hybrid_knowledge_search(
            conn,
            tenant_id=ctx.tenant_id,
            query=query,
            project_id=project_id,
            document_id=document_id,
            category=category,
            limit=limit,
        )
    return ok_response(request, {"items": items, "next_cursor": None})
