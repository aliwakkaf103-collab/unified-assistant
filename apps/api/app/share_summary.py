"""P02: share a conversation summary to the caller's own email.

Uses the existing transactional-mail channel cascade (gmail API -> SMTP ->
log), kind "conversation_summary" so the per-kind rate guard (5/hour default)
applies. Non-strict: a lost summary mail never fails the request. The summary
is a plain transcript excerpt - no model call, no cost.
"""
from __future__ import annotations

from typing import Any

from app.verified_source_reply import export_source

from fastapi import Depends, FastAPI, Request

from app.db import db_session
from app.deps import ApiError, TenantContext, require_chat_user_scope
from app.helpers import record_audit_event, require_uuid

FSI, PDI = "\u2068", "\u2069"  # first-strong isolate, pop directional isolate


def _iso(text: str) -> str:
    """Isolate a run so its own first strong letter sets its direction (Arabic lines read RTL)."""
    return f"{FSI}{text}{PDI}" if text.strip() else text


MAX_MESSAGES = 20
MAX_BODY_CHARS = 4000


def build_summary(title: str, messages: list[Any]) -> str:
    """Plain-text excerpt of the newest messages, oldest first. Pure."""
    lines = [f"Conversation: {_iso(title)}", ""]
    for m in messages[-MAX_MESSAGES:]:
        who = "You" if str(m["sender_type"]) == "user" else "A30"
        try:
            attachments = m["attachments"]
        except (KeyError, IndexError):
            attachments = None
        source = export_source(m["sender_type"], attachments)
        if source:
            who = f"A30 (external source: {_iso(source['label'])})"
        content = str(m["content"]).strip().replace("\r", "")
        # Label on its own line, content isolated per line: a mixed Arabic/English
        # line otherwise gets its words reordered by the mail client's bidi pass.
        lines.append(f"[{m['created_at']}] {who}:")
        lines.extend(_iso(part) for part in content.split("\n"))
        lines.append("")
    body = "\n".join(lines).strip()
    if len(body) > MAX_BODY_CHARS:
        body = body[: MAX_BODY_CHARS - 20].rstrip() + "\n[... truncated]"
    return body


def register_share_summary(app: FastAPI, *, require_perm, ok_response) -> None:
    @app.post("/api/v1/conversations/{conversation_id}/share-summary", summary="Email a summary of this conversation to myself", tags=["Conversations"], dependencies=[Depends(require_chat_user_scope("chat"))])
    def share_summary(
        request: Request,
        conversation_id: str,
        ctx: TenantContext = Depends(require_perm("conversation:read")),
    ):
        conversation_id = require_uuid(conversation_id, "conversation_id")
        with db_session(tenant_id=ctx.tenant_id) as conn:
            conv = conn.execute(
                "SELECT id, title FROM conversations WHERE id = ? AND tenant_id = ? AND deleted_at IS NULL",
                (conversation_id, ctx.tenant_id),
            ).fetchone()
            if not conv:
                raise ApiError(404, "NOT_FOUND", "Conversation not found")
            me = conn.execute("SELECT email, display_name FROM users WHERE id = ?", (ctx.user_id,)).fetchone()
            if not me or not me["email"]:
                raise ApiError(400, "VALIDATION_ERROR", "No email address on this account")
            messages = conn.execute(
                "SELECT sender_type, content, attachments, created_at FROM messages WHERE tenant_id = ? AND conversation_id = ? ORDER BY sequence_no DESC LIMIT ?",
                (ctx.tenant_id, conversation_id, MAX_MESSAGES),
            ).fetchall()
            title = str(conv["title"] or "Untitled")
            body = build_summary(title, list(reversed(messages)))

            from app.services.transactional_mail import _send_with_channels, build_plain_message

            recipient = str(me["email"])
            channel = _send_with_channels(
                conn,
                recipient=recipient,
                kind="conversation_summary",
                build_message=lambda sender: build_plain_message(sender, recipient, f"A30 summary: {title}", body),
                strict=False,
                log_context="conversation summary not sent; body omitted",
            )
            record_audit_event(
                conn,
                tenant_id=ctx.tenant_id,
                actor_type="user",
                actor_id=ctx.user_id,
                action="conversation.summary_shared",
                resource_type="conversation",
                resource_id=conversation_id,
                outcome="success",
                correlation_id=ctx.correlation_id,
                trace_id=ctx.trace_id,
            )
        return ok_response(request, {"id": conversation_id, "channel": channel})
