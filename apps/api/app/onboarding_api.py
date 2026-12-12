"""P28: onboarding checklist status. Kept out of main.py on purpose.

GET /api/v1/onboarding -> four steps for the caller: first chat, first memory, first document, first task.
Derived from the caller's own rows (nothing is stored), so it cannot drift. Dismissal is a client-side choice.
"""
from __future__ import annotations

from fastapi import Depends, FastAPI, Request

from app.db import db_session
from app.deps import TenantContext, get_current_context
from app.envelope import ok_response

_QUERIES = (
    ("chat", "SELECT 1 FROM conversations c WHERE c.tenant_id = ? AND c.created_by = ? AND EXISTS (SELECT 1 FROM messages m WHERE m.conversation_id = c.id AND m.tenant_id = c.tenant_id AND m.sender_type = 'user') LIMIT 1"),
    ("memory", "SELECT 1 FROM memory_items WHERE tenant_id = ? AND owner_user_id = ? AND status IN ('candidate', 'active') LIMIT 1"),
    ("document", "SELECT 1 FROM documents WHERE tenant_id = ? AND owner_id = ? AND status != 'deleted' LIMIT 1"),
    ("task", "SELECT 1 FROM tasks WHERE tenant_id = ? AND created_by = ? LIMIT 1"),
)


def get_onboarding(request: Request, ctx: TenantContext = Depends(get_current_context)):
    steps = []
    with db_session(tenant_id=ctx.tenant_id) as conn:
        for key, sql in _QUERIES:
            steps.append({"key": key, "done": conn.execute(sql, (ctx.tenant_id, ctx.user_id)).fetchone() is not None})
    done = sum(1 for s in steps if s["done"])
    return ok_response(request, {"steps": steps, "done": done, "total": len(steps), "complete": done == len(steps)})


def register_onboarding(app: FastAPI) -> None:
    app.get("/api/v1/onboarding", summary="Onboarding checklist status for the caller", tags=["Account"])(get_onboarding)
