"""W24: pin/unpin a conversation. Own module so main.py stays one import + one call.

Pinned conversations sort first in the web list (client-side, on the pinned
field that already rides the list response). Deleted conversations cannot be
pinned.
"""
from __future__ import annotations

from fastapi import Depends, FastAPI, Request

from app.db import db_session, utc_now
from app.deps import ApiError, TenantContext, require_chat_user_scope
from app.helpers import require_uuid
from contracts import ConversationPinRequest


def register_conversation_pins(app: FastAPI, *, require_perm, ok_response, record_audit_event) -> None:
    @app.post("/api/v1/conversations/{conversation_id}/pin", summary="Pin or unpin a conversation", tags=["Conversations"], dependencies=[Depends(require_chat_user_scope("chat"))])
    def pin_conversation(
        request: Request,
        conversation_id: str,
        body: ConversationPinRequest,
        ctx: TenantContext = Depends(require_perm("conversation:write")),
    ):
        conversation_id = require_uuid(conversation_id, "conversation_id")
        with db_session(tenant_id=ctx.tenant_id) as conn:
            conv = conn.execute(
                "SELECT id FROM conversations WHERE id = ? AND tenant_id = ? AND deleted_at IS NULL",
                (conversation_id, ctx.tenant_id),
            ).fetchone()
            if not conv:
                raise ApiError(404, "NOT_FOUND", "Conversation not found")
            conn.execute(
                "UPDATE conversations SET pinned = ? WHERE id = ? AND tenant_id = ?",
                (bool(body.pinned) if conn.dialect == "postgresql" else (1 if body.pinned else 0), conversation_id, ctx.tenant_id),
            )
            record_audit_event(
                conn,
                tenant_id=ctx.tenant_id,
                actor_type="user",
                actor_id=ctx.user_id,
                action="conversation.pinned" if body.pinned else "conversation.unpinned",
                resource_type="conversation",
                resource_id=conversation_id,
                outcome="success",
                correlation_id=ctx.correlation_id,
                trace_id=ctx.trace_id,
            )
        return ok_response(request, {"id": conversation_id, "pinned": body.pinned})
