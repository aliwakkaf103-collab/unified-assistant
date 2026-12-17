"""Conversation routes and the chat reply pipeline.

Extracted from main.py 2026-12-06 (route-group split, audit item 8). Handlers
and their private helpers unchanged; deps come from the shared modules, not
from main.
"""

from __future__ import annotations

import json
import logging
import os
import re
from typing import Any, Literal
from uuid import uuid4

from fastapi import Depends, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from app.auto_title import maybe_autotitle
from app import answer_quality
from app.chat_api import _CHAT_IMAGE_MAX_PER_MESSAGE
from app.conv_search import EXPAND_PROMPT, parse_expansion, search_conversations
from app.db import db_session
from app.untrusted import wrap_untrusted
from app import gmail_draft_chat, public_browser_fixture, rex_pilot_limits, verified_source_reply
from app.deps import ApiError, TenantContext, require_chat_user_scope, require_perm
from app.envelope import ok_response
from app.helpers import (
    _decode_ts_cursor,
    _encode_ts_cursor,
    iso_ts,
    parse_json_field,
    record_audit_event,
    require_uuid,
    utc_now,
)
from app.lockdown import allowed_emails
from app.observability import log_event
from app.services.knowledge import hybrid_knowledge_search, recall_memories
from app.services.memory_curation import _apply_auto_curation, _coerce_embedding
from app.usage_purpose import flush_usage, start_buffer, tracked_generate
from contracts import ConversationCreateRequest, MessageCreateRequest
from policies import contains_secret
from providers.embeddings import cosine_similarity, get_embedding_provider
from providers.llm import LLMMessage
from providers.router import ModelRouter

logger = logging.getLogger("a30.api")

_CHAT_SCOPE = [Depends(require_chat_user_scope("chat"))]


def register_conversations(app) -> None:
    app.get("/api/v1/conversations", summary="List conversations", tags=["Conversations"], dependencies=_CHAT_SCOPE)(_list_conversations)
    app.get("/api/v1/conversations/search", summary="Search conversations by title and content", tags=["Conversations"], dependencies=_CHAT_SCOPE)(_search_conversations_endpoint)
    app.post("/api/v1/conversations/{conversation_id}/read", summary="Mark a conversation read for the current user", tags=["Conversations"], dependencies=_CHAT_SCOPE)(_mark_conversation_read_route)
    app.post("/api/v1/conversations", status_code=201, summary="Create conversation", tags=["Conversations"], dependencies=_CHAT_SCOPE)(_create_conversation)
    app.get("/api/v1/conversations/{conversation_id}/messages", summary="List conversation messages", tags=["Conversations"], dependencies=_CHAT_SCOPE)(_list_messages)
    app.get("/api/v1/conversations/{conversation_id}/export", summary="Export one conversation as Markdown or JSON", tags=["Conversations"], dependencies=_CHAT_SCOPE)(_export_conversation)
    app.patch("/api/v1/conversations/{conversation_id}", summary="Rename conversation", tags=["Conversations"], dependencies=_CHAT_SCOPE)(_rename_conversation)
    app.delete("/api/v1/conversations/{conversation_id}", summary="Delete conversation and its messages", tags=["Conversations"], dependencies=_CHAT_SCOPE)(_delete_conversation)
    app.post("/api/v1/conversations/{conversation_id}/messages", status_code=202, summary="Post message", tags=["Conversations"], dependencies=_CHAT_SCOPE)(_post_message)
    app.post("/api/v1/conversations/{conversation_id}/local-draft-review/{review_id}", include_in_schema=False,
             dependencies=_CHAT_SCOPE)(_approve_local_draft_review)


def _list_conversations(
    request: Request,
    project_id: str | None = None,
    cursor: str | None = None,
    limit: int = Query(default=25, ge=1, le=100),
    ctx: TenantContext = Depends(require_perm("conversation:read")),
):
    if project_id:
        project_id = require_uuid(project_id, "project_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        # Chat UX: order by recent activity (updated_at is bumped on every new
        # message and rename), not by creation time - an old conversation with a
        # new message must rise to the top. The cursor rides the same key.
        query = "SELECT * FROM conversations WHERE tenant_id = ? AND deleted_at IS NULL"
        params: list[Any] = [ctx.tenant_id]
        if project_id:
            query += " AND project_id = ?"
            params.append(project_id)
        if cursor:
            query += " AND updated_at < ?"
            params.append(_decode_ts_cursor(cursor))
        query += " ORDER BY updated_at DESC LIMIT ?"
        params.append(limit + 1)
        rows = [dict(r) for r in conn.execute(query, params).fetchall()]
        page = rows[:limit]
        # Three batched queries for the whole page instead of up to three per
        # conversation (N+1: ~75 round trips at limit=100 against PostgreSQL).
        ids = [row["id"] for row in page]
        last_by_conv: dict[str, Any] = {}
        unread_by_conv: dict[str, int] = {}
        if ids:
            marks = ",".join("?" for _ in ids)
            for m in conn.execute(
                "SELECT m.conversation_id, m.content, m.sender_type, m.created_at FROM messages m "  # nosec B608 - only fixed fragments, placeholders or schema identifiers are interpolated; all values are bound parameters
                "WHERE m.tenant_id = ? AND m.conversation_id IN (" + marks + ") "  # nosec B608 - only fixed fragments, placeholders or schema identifiers are interpolated; all values are bound parameters
                "AND m.sequence_no = (SELECT MAX(m2.sequence_no) FROM messages m2 "
                "WHERE m2.tenant_id = m.tenant_id AND m2.conversation_id = m.conversation_id)",
                [ctx.tenant_id, *ids],
            ).fetchall():
                last_by_conv[str(m["conversation_id"])] = m
            # Per-user read marker: no marker row means 0 unread (baseline for
            # conversations that existed before read-state shipped).
            for u in conn.execute(
                "SELECT m.conversation_id, COUNT(*) AS n FROM messages m "  # nosec B608 - only fixed fragments, placeholders or schema identifiers are interpolated; all values are bound parameters
                "JOIN conversation_reads r ON r.tenant_id = m.tenant_id AND r.conversation_id = m.conversation_id "
                "AND r.user_id = ? "
                "WHERE m.tenant_id = ? AND m.conversation_id IN (" + marks + ") "
                "AND m.sender_type <> 'user' AND m.created_at > r.last_read_at "
                "GROUP BY m.conversation_id",
                [ctx.user_id, ctx.tenant_id, *ids],
            ).fetchall():
                unread_by_conv[str(u["conversation_id"])] = int(u["n"])
        for row in page:
            last = last_by_conv.get(str(row["id"]))
            row["last_message"] = re.sub(r"\s+", " ", str(last["content"])).strip()[:160] if last else ""
            row["last_message_sender"] = str(last["sender_type"]) if last else None
            row["last_message_at"] = iso_ts(last["created_at"]) if last else None
            row["unread_count"] = unread_by_conv.get(str(row["id"]), 0)
    # Cursor is the page's own last row: "updated_at < cursor" excludes it, so
    # pointing at the next page's first row (rows[limit]) would skip that row.
    next_cursor = _encode_ts_cursor(page[-1]["updated_at"], None) if len(rows) > limit and page else None
    return ok_response(request, {"items": page, "next_cursor": next_cursor})


def _expand_search_query(query: str) -> list[str]:
    """One short model call that adds related keywords. Raises on provider failure (caller swallows)."""
    resp, _profile, _reason = tracked_generate(_get_chat_router(), "chat_search", 
        messages=[LLMMessage(role="system", content=EXPAND_PROMPT), LLMMessage(role="user", content=query[:200])],
        task_type="conversation_search",
        complexity="low",
        remaining_budget_usd=1.0,
    )
    return parse_expansion(resp.content)


def _search_conversations_endpoint(
    request: Request,
    q: str = Query(min_length=1, max_length=200),
    project_id: str | None = None,
    limit: int = Query(default=20, ge=1, le=50),
    ai: bool = True,
    ctx: TenantContext = Depends(require_perm("conversation:read")),
):
    if project_id:
        project_id = require_uuid(project_id, "project_id")
    start_buffer()
    with db_session(tenant_id=ctx.tenant_id) as conn:
        result = search_conversations(
            conn, ctx.tenant_id, q, project_id=project_id, limit=limit, expand=_expand_search_query if ai else None
        )
        flush_usage(conn, tenant_id=ctx.tenant_id, user_id=ctx.user_id, project_id=project_id)
    return ok_response(request, result)


def _mark_conversation_read(conn, tenant_id: str, user_id: str, conversation_id: str, at: str) -> None:
    updated = conn.execute(
        "UPDATE conversation_reads SET last_read_at = ? WHERE tenant_id = ? AND user_id = ? AND conversation_id = ?",
        (at, tenant_id, user_id, conversation_id),
    )
    if not getattr(updated, "rowcount", 0):
        conn.execute(
            "INSERT INTO conversation_reads (tenant_id, user_id, conversation_id, last_read_at) VALUES (?, ?, ?, ?)",
            (tenant_id, user_id, conversation_id, at),
        )


def _mark_conversation_read_route(
    request: Request,
    conversation_id: str,
    ctx: TenantContext = Depends(require_perm("conversation:read")),
):
    conversation_id = require_uuid(conversation_id, "conversation_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        conv = conn.execute("SELECT id FROM conversations WHERE id = ? AND tenant_id = ? AND deleted_at IS NULL", (conversation_id, ctx.tenant_id)).fetchone()
        if not conv:
            raise ApiError(404, "NOT_FOUND", "Conversation not found")
        now = utc_now()
        _mark_conversation_read(conn, ctx.tenant_id, ctx.user_id, conversation_id, now)
    return ok_response(request, {"conversation_id": conversation_id, "last_read_at": now})


def _create_conversation(
    request: Request,
    body: ConversationCreateRequest,
    ctx: TenantContext = Depends(require_perm("conversation:write")),
):
    with db_session(tenant_id=ctx.tenant_id) as conn:
        project_id = require_uuid(body.project_id, "project_id")
        proj = conn.execute("SELECT id FROM projects WHERE id = ? AND tenant_id = ?", (project_id, ctx.tenant_id)).fetchone()
        if not proj:
            raise ApiError(404, "NOT_FOUND", "Project not found")
        conv_id = str(uuid4())
        now = utc_now()
        conn.execute(
            "INSERT INTO conversations (id, tenant_id, project_id, title, created_by, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (conv_id, ctx.tenant_id, body.project_id, body.title, ctx.user_id, now, now),
        )
        _mark_conversation_read(conn, ctx.tenant_id, ctx.user_id, conv_id, now)
    return ok_response(request, {"id": conv_id, "project_id": body.project_id, "title": body.title, "created_at": now}, status_code=201)


def _read_message_attachments(conn, request, ctx, conversation_id, row):
    from app.gmail_draft_local_save import web_review_display

    attachments = parse_json_field(row.get("attachments"), default=[])
    if not isinstance(attachments,list):
        return []
    result = []
    for attachment in attachments:
        if isinstance(attachment,dict) and attachment.get("type") == gmail_draft_chat.APPROVAL_MARK:
            if row.get("sender_type") == "agent" and isinstance(attachment.get("id"),str):
                approved = web_review_display(conn,request,ctx,conversation_id,attachment["id"])
                if approved:
                    result.append(approved)
        else:
            result.append(attachment)
    return result


def _list_messages(
    request: Request,
    conversation_id: str,
    cursor: int | None = None,
    limit: int = Query(default=25, ge=1, le=100),
    tail: bool = False,
    before: int | None = None,
    ctx: TenantContext = Depends(require_perm("conversation:read")),
):
    conversation_id = require_uuid(conversation_id, "conversation_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        conv = conn.execute("SELECT id FROM conversations WHERE id = ? AND tenant_id = ? AND deleted_at IS NULL", (conversation_id, ctx.tenant_id)).fetchone()
        if not conv:
            raise ApiError(404, "NOT_FOUND", "Conversation not found")

        if tail or before is not None:
            # Newest-first page, returned oldest-first. `before` pages toward older messages.
            tq = "SELECT * FROM messages WHERE tenant_id = ? AND conversation_id = ?"
            tparams: list[Any] = [ctx.tenant_id, conversation_id]
            if before is not None:
                tq += " AND sequence_no < ?"
                tparams.append(before)
            tq += " ORDER BY sequence_no DESC LIMIT ?"
            tparams.append(limit + 1)
            trows = [dict(r) for r in conn.execute(tq, tparams).fetchall()]
            more_before = len(trows) > limit
            page = list(reversed(trows[:limit]))
            for row in page:
                row["attachments"] = _read_message_attachments(conn, request, ctx, conversation_id, row)
            prev_cursor = str(page[0]["sequence_no"]) if more_before and page else None
            return ok_response(request, {"items": page, "next_cursor": None, "prev_cursor": prev_cursor})

        query = "SELECT * FROM messages WHERE tenant_id = ? AND conversation_id = ?"
        params: list[Any] = [ctx.tenant_id, conversation_id]
        if cursor is not None:
            query += " AND sequence_no > ?"
            params.append(cursor)
        query += " ORDER BY sequence_no ASC LIMIT ?"
        params.append(limit + 1)
        rows = [dict(r) for r in conn.execute(query, params).fetchall()]
        for row in rows:
            row["attachments"] = _read_message_attachments(conn, request, ctx, conversation_id, row)
    next_cursor = str(rows[limit - 1]["sequence_no"]) if len(rows) > limit else None
    return ok_response(request, {"items": rows[:limit], "next_cursor": next_cursor})


_EXPORT_MESSAGE_CAP = 2000


def _export_conversation(
    request: Request,
    conversation_id: str,
    format: str = Query(default="md"),
    ctx: TenantContext = Depends(require_perm("conversation:read")),
):
    """P01: own-tenant export, first 2000 messages by sequence_no."""
    conversation_id = require_uuid(conversation_id, "conversation_id")
    fmt = (format or "md").strip().lower()
    if fmt not in ("md", "json"):
        raise ApiError(400, "VALIDATION_ERROR", "format must be md or json")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        conv = conn.execute(
            "SELECT id, title, created_at FROM conversations WHERE id = ? AND tenant_id = ? AND deleted_at IS NULL",
            (conversation_id, ctx.tenant_id),
        ).fetchone()
        if not conv:
            raise ApiError(404, "NOT_FOUND", "Conversation not found")
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT sequence_no, sender_type, content, attachments, created_at FROM messages "
                "WHERE tenant_id = ? AND conversation_id = ? ORDER BY sequence_no ASC LIMIT ?",
                (ctx.tenant_id, conversation_id, _EXPORT_MESSAGE_CAP + 1),
            ).fetchall()
        ]
    truncated = len(rows) > _EXPORT_MESSAGE_CAP
    rows = rows[:_EXPORT_MESSAGE_CAP]
    title = str(conv["title"] or "").strip() or "Conversation"
    fname = f"conversation-{conversation_id[:8]}.{fmt}"
    headers = {
        "Content-Disposition": f'attachment; filename="{fname}"',
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
    }
    for row in rows:
        row["export_source"] = verified_source_reply.export_source(row["sender_type"], row["attachments"])
    if fmt == "json":
        payload = {
            "id": conversation_id,
            "title": title,
            "created_at": str(conv["created_at"]),
            "truncated": truncated,
            "message_count": len(rows),
            "messages": [
                ({"sequence_no": r["sequence_no"], "sender_type": r["sender_type"], "content": r["content"], "created_at": str(r["created_at"])}
                 | ({"source": r["export_source"]} if r["export_source"] else {}))
                for r in rows
            ],
        }
        return Response(content=json.dumps(payload, ensure_ascii=False, indent=2), media_type="application/json", headers=headers)
    lines = [f"# {title}", "", f"Exported messages: {len(rows)}" + (" (truncated at 2000)" if truncated else ""), ""]
    for r in rows:
        who = "You" if r["sender_type"] == "user" else str(r["sender_type"]).capitalize()
        lines += [f"## {who} - {r['created_at']}", ""]
        if r["export_source"]:
            label = re.sub(r"([^\w .,&-])", r"\\\1", r["export_source"]["label"])
            lines += [f"External source: {label}", ""]
        lines += [str(r["content"]), ""]
    return Response(content="\n".join(lines), media_type="text/markdown; charset=utf-8", headers=headers)


# Honesty rule pinned in both chat prompts and by test_chat_action_claim_guard: the chat
# path performs no tool calls, so the model must never claim an action happened.
_CHAT_ACTION_HONESTY_RULE = (
    "أبداً ما تقول إنك أنشأت أو جدولت أو حددت أو بعتّت أو خزّنت أو ذكّرت بشي: "
    "الدردشة هون ما فيها تنفيذ أوامر حقيقي، وأي ادعاء إنو صار شي يكون كذب. "
    "إذا طلب منك ينفّذ شي، قوله بصراحة إنو التنفيذ ما بينعمل من هون ودلّه على شاشة المهام."
)

# B129: the owner's real first name is never hardcoded in prompts; it comes from
# users.display_name (B061). Only these neutral fallback labels appear in source,
# behind constants so the labeling decision is a one-line flip.
OWNER_FALLBACK_LABEL = "صاحب الحساب"
NON_OWNER_FALLBACK_LABEL = "المستخدم"

_CHAT_SYSTEM_PROMPT_TEMPLATE = (
    "أنت A30، النسخة الرقمية والمساعد التنفيذي الشخصي ل{who}. "
    "تحكي معه دائماً بالعربية، باللهجة السورية اليومية، بجمل قصيرة ودافئة ومباشرة. "
    "جاوب باختصار (سطرين أو ثلاثة كحد أقصى إلا إذا طلب تفصيل). "
    "إذا سألك مين أنت: قول إنك A30، نسخته الرقمية يلي بتساعده وبتحمي شغله. "
    "ما بتدّعي إنك إنسان، وما بتختلق معلومات عن حياته إذا ما بتعرفها — اسأله بدل التخمين. "
    + _CHAT_ACTION_HONESTY_RULE
)

def _persona_for_user(conn: Any, user_id: str | None) -> tuple[bool, str]:
    """(is_owner, display_name) for the chat user. Only the platform owner gets the
    'digital copy of the owner' persona; every other account gets a neutral assistant
    that addresses them by their own name (isolation: never greet user B as the owner).
    Implementation lives in answer_quality so every chat surface resolves it once."""
    return answer_quality.persona_for(conn, user_id)


def _chat_system_prompt(is_owner: bool, name: str) -> str:
    if is_owner:
        return _CHAT_SYSTEM_PROMPT_TEMPLATE.format(who=name or OWNER_FALLBACK_LABEL)
    who = name or NON_OWNER_FALLBACK_LABEL
    return (
        f"أنت A30، مساعد تنفيذي ذكي لـ{who}. "
        "تحكي معه بالعربية، باللهجة السورية اليومية، بجمل قصيرة ودافئة ومباشرة. "
        "جاوب باختصار (سطرين أو ثلاثة كحد أقصى إلا إذا طلب تفصيل). "
        f"ناديه باسمه ({who}) فقط، وما تذكر أي شخص ثاني ولا أي معلومة عن مستخدمين آخرين. "
        "إذا سألك مين أنت: قول إنك A30، مساعد ذكي. "
        "ما بتدّعي إنك إنسان، وما بتختلق معلومات عن حياته إذا ما بتعرفها، اسأله بدل التخمين. "
        + _CHAT_ACTION_HONESTY_RULE
    )


_chat_router: ModelRouter | None = None

_smalltalk = None


def _get_smalltalk():
    """Lazily import the ported Korona smalltalk layer (packages/persona)."""
    global _smalltalk
    if _smalltalk is None:
        from persona.smalltalk import SmalltalkSkill

        _smalltalk = SmalltalkSkill()
    return _smalltalk


def _rotation_key(conversation_id: str) -> int:
    """Stable per-conversation key for greeting rotation (no cross-chat state)."""
    import hashlib

    return int(hashlib.sha256(str(conversation_id).encode()).hexdigest()[:8], 16)


def _get_chat_router() -> ModelRouter:
    """Lazily build the chat model router from the configured provider env (same discovery as the worker)."""
    global _chat_router
    if _chat_router is None:
        _chat_router = ModelRouter()
    return _chat_router


_TASK_STATUS_TRIGGERS = (
    "شو صار بمه",
    "شو صار بالمه",
    "وين وصلت مه",
    "وين صارت مه",
    "وين وصلو المه",
    "حالة المه",
    "حالة مهام",
    "خلصت المهمة",
    "خلصت مهمتي",
    "شو أخبار المه",
    "اخبار المهام",
    "أخبار المهام",
    "المهام تبعي",
    "task status",
    "status of my task",
    "my tasks",
)

_TASK_STATUS_LABELS = {
    "pending": "لسا ما بدت",
    "queued": "بالطابور",
    "planning": "عم تنخطط",
    "awaiting_approval": "بانتظار موافقتك",
    "blocked": "محجوبة",
    "running": "عم تشتغل هلأ",
    "retrying": "عم تنعاد",
    "verifying": "عم تنتحقق",
    "completed": "خلصت ✅",
    "failed": "فشلت ❌",
    "cancelled": "ملغية",
    "expired": "انتهت مهلتها",
}


def _task_status_reply(conn: Any, tenant_id: str, user_id: str, message: str) -> str | None:
    """Answer "شو صار بمهمتي" style questions from the real tasks table.

    Deterministic (no LLM): exact live status, in Syrian Arabic, for free."""
    normalized = message.strip().lower()
    if not any(trig in normalized for trig in _TASK_STATUS_TRIGGERS):
        return None
    rows = conn.execute(
        "SELECT title, status, result, error_detail FROM tasks WHERE tenant_id = ? AND created_by = ? ORDER BY created_at DESC LIMIT 5",
        (tenant_id, user_id),
    ).fetchall()
    if not rows:
        return "ما في عندك مهام مسجلة بعد. ابعت مهمة من شاشة المهام وبتابعها معك أول بأول."
    lines = []
    for r in rows:
        label = _TASK_STATUS_LABELS.get(str(r["status"]), str(r["status"]))
        line = f"- {r['title']}: {label}"
        if str(r["status"]) in ("failed", "expired"):
            err_line = ""
            try:
                raw_err = r["error_detail"] if "error_detail" in r.keys() else None
                parsed_err = raw_err if isinstance(raw_err, dict) else json.loads(raw_err or "{}")
                err_line = str(parsed_err.get("error") or parsed_err.get("reason") or "").strip()
            except Exception:
                err_line = ""
            if err_line:
                line += f"\n  السبب: {err_line[:160]}"
        if str(r["status"]) == "completed":
            try:
                raw_result = r["result"]
                # PG returns JSONB already parsed; SQLite returns text.
                parsed = raw_result if isinstance(raw_result, dict) else json.loads(raw_result or "{}")
                summary = str(parsed.get("summary", "")).strip()
            except Exception:
                summary = ""
            if summary:
                line += f"\n  {summary[:200]}"
        lines.append(line)
    return "آخر مهامك:\n" + "\n".join(lines)


def _message_images(conn: Any, tenant_id: str, row: Any) -> tuple:
    """Resolve image attachment ids on the newest user message into (mime, base64) pairs.
    Tenant-scoped; any failure just means the reply is text-only."""
    try:
        atts = parse_json_field(row["attachments"], default=[])
        ids = [str(a.get("attachment_id")) for a in atts if isinstance(a, dict) and a.get("type") == "image" and a.get("attachment_id")]
        out = []
        for att_id in ids[:_CHAT_IMAGE_MAX_PER_MESSAGE]:
            r = conn.execute(
                "SELECT mime_type, data_base64 FROM chat_attachments WHERE id = ? AND tenant_id = ?", (att_id, tenant_id)
            ).fetchone()
            if r:
                out.append((str(r["mime_type"]), str(r["data_base64"])))
        return tuple(out)
    except Exception:
        logger.warning('chat image resolve failed', exc_info=True)
        return ()


def _generate_chat_reply(conn: Any, tenant_id: str, conversation_id: str, user_id: str | None = None) -> tuple[str, list[dict[str, str]]]:
    """Generate the assistant reply and report which memories/documents grounded it."""
    """Generate A30's reply from the recent conversation history. Raises on provider failure."""
    rows = conn.execute(
        """
        SELECT sender_type, content, attachments FROM messages
        WHERE tenant_id = ? AND conversation_id = ?
        ORDER BY sequence_no DESC LIMIT 20
        """,
        (tenant_id, conversation_id),
    ).fetchall()
    history = [
        LLMMessage(
            role="user" if row["sender_type"] == "user" else "assistant",
            content=verified_source_reply.for_history(row),
            images=_message_images(conn, tenant_id, row) if idx == len(rows) - 1 and row["sender_type"] == "user" else (),
        )
        for idx, row in enumerate(reversed(rows))
    ]
    latest_user_message = next(
        (str(row["content"]) for row in rows if row["sender_type"] == "user"),
        "",
    )
    from app.intent_router import classify
    from app.observability import log_event as log_intent_event

    private_pilot = rex_pilot_limits.private_chat_only()
    log_intent_event("chat.intent", surface="shared", intent=classify(latest_user_message))
    if user_id and not private_pilot:
        try:
            task_reply = _task_status_reply(conn, tenant_id, user_id, latest_user_message)
        except Exception:
            task_reply = None  # task-status intent must never break chat
        if task_reply:
            from app.observability import log_event

            log_event("chat.answer_path", layer="task_status", surface="web")
            return task_reply, []
    ar = answer_quality.is_arabic(latest_user_message)
    has_images = bool(history and history[-1].images)
    if latest_user_message and not has_images:
        # Deterministic smalltalk/capability answers from the ported Korona persona
        # layer: greetings, thanks, bye and "what can you do" never reach the model.
        try:
            from persona.smalltalk import capability_answer

            # Read configuration only; no provider probes and no implication
            # that a configured channel or model has passed a live check.
            provider = os.getenv("MODEL_PROVIDER", "auto").strip().lower()
            model_configured = any(
                provider in ("auto", name) and os.getenv(key, "").strip()
                for name, key in (("openai", "OPENAI_API_KEY"), ("gemini", "GEMINI_API_KEY"))
            )
            telegram_configured = bool(os.getenv("TELEGRAM_BOT_TOKEN", "").strip() and os.getenv("TELEGRAM_WEBHOOK_SECRET", "").strip())
            small = _get_smalltalk().try_handle_sync(
                _rotation_key(conversation_id), latest_user_message,
                capabilities=("هالنسخة للمحادثة النصّية فقط، بدون أدوات أو تنبيهات أو بحث مباشر." if ar
                              else "This pilot supports text chat only, without tools, alerts, or live search.")
                if private_pilot else capability_answer(telegram_configured=telegram_configured, model_configured=model_configured),
            )
        except Exception:
            small = None  # smalltalk is a nicety; it must never break chat
        if small:
            from app.observability import log_event

            log_event("chat.answer_path", layer="smalltalk", surface="web")
            return small, []
        # Deterministic keyless helpers (ported Korona skills: weather first) with
        # real provider numbers; the model never sees a question a helper can answer.
        try:
            from helpers import dispatch as _helpers

            helper_out = None if private_pilot else _helpers.answer(_rotation_key(conversation_id), latest_user_message)
        except Exception:
            helper_out = None  # helpers must never break chat
        if helper_out:
            from app.observability import log_event

            log_event("chat.answer_path", layer="helper", surface="web")
            return helper_out, []
        # Reminders (ported Korona jobs): deterministic paths always work;
        # free-text one-shots parse via the chat router, failure falls through.
        try:
            from app.unified_reminders import try_answer as _rem_try

            rem = None if private_pilot else _rem_try(conn, tenant_id, conversation_id, user_id, latest_user_message)
        except Exception:
            rem = None  # reminders must never break chat
        if rem:
            from app.observability import log_event

            log_event("chat.answer_path", layer="reminder", surface="web")
            return rem, []
        # Notes (ported Korona jobs): fully deterministic, never touches a model.
        try:
            from app.unified_notes import try_answer as _notes_try

            note_out = None if private_pilot else _notes_try(conn, tenant_id, conversation_id, user_id, latest_user_message)
        except Exception:
            note_out = None  # notes must never break chat
        if note_out:
            from app.observability import log_event

            log_event("chat.answer_path", layer="notes", surface="web")
            return note_out, []
        # Daily brief (ported Korona jobs): subscribe/cancel/on-demand build.
        try:
            from app.unified_brief import try_answer as _brief_try

            brief_out = None if private_pilot else _brief_try(conn, tenant_id, conversation_id, user_id, latest_user_message)
        except Exception:
            brief_out = None  # briefs must never break chat
        if brief_out:
            from app.observability import log_event

            log_event("chat.answer_path", layer="brief", surface="web")
            return brief_out, []
        # Deterministic quick answers before any model call (same layer telegram uses).
        from app import quick_answers

        quick = quick_answers.answer(latest_user_message, enable_provider_lookups=not private_pilot and verified_source_reply.lookups_enabled(), provider_allowlist=verified_source_reply.provider_allowlist())
        if quick:
            from app.observability import log_event
            from app.telegram_channel import localize_reply

            sources = ([{"kind": verified_source_reply.KIND, "label": quick.provider}]
                       if isinstance(quick, verified_source_reply.ProviderReply) else [])
            if isinstance(quick, verified_source_reply.ProviderStatus):
                sources = [{"kind": verified_source_reply.STATUS_KIND, "label": "A30 public lookup"}]
            log_event("chat.answer_path", layer="quick", surface="web")
            return localize_reply(quick, ar), sources
        # Search-then-synthesize: fact questions and explicit search asks try live
        # search first; any failure falls through to the model below.
        if not private_pilot and (answer_quality.wants_lookup(latest_user_message) or answer_quality.wants_web_search(latest_user_message)):
            from app import live_tools
            from app.observability import log_event

            try:
                found = live_tools.web_search({"query": live_tools.clean_query(latest_user_message)[:200]})
            except ValueError:
                found = ""
            except Exception:
                found = ""
            if found.startswith("I searched but found no reliable results"):
                log_event("chat.answer_path", layer="search_empty", surface="web")
                return answer_quality.failure_line("search_empty", ar), []
            if found:
                ans = answer_quality.synthesize_answer(latest_user_message, found, ar)
                if ans:
                    log_event("chat.answer_path", layer="search", surface="web")
                    return answer_quality.guard_reply(ans, question=latest_user_message, grounding_text=found, ar=ar), []
    # Grounding (memories + document chunks) is built by the shared answer-quality
    # layer: never raises, always untrusted-wrapped, same on every chat surface.
    memories, doc_hits = answer_quality.build_grounding(conn, tenant_id=tenant_id, query=latest_user_message)
    sources = answer_quality.grounding_sources(memories, doc_hits)
    is_owner, user_name = _persona_for_user(conn, user_id)
    owner_label = answer_quality.owner_label(is_owner, user_name)
    system_prompt = _chat_system_prompt(is_owner, user_name)
    if private_pilot:
        system_prompt += "\nRex is a text-only pilot. You cannot browse, schedule, or run tools. Do not claim you performed or verified any external action. If the user needs current evidence, say you cannot verify it here and ask for the source text."
    # Reply-language hint from the ported Korona language layer: English in ->
    # English out, Arabizi in -> Arabic script out, formal Arabic -> simple Syrian.
    try:
        from persona.langdetect import hint_for

        lang_hint = hint_for(latest_user_message)
    except Exception:
        lang_hint = ""
    if lang_hint:
        system_prompt = lang_hint + "\n" + system_prompt
    # Fit the base prompt first, then append grounding (trimmed to its own budget,
    # document chunks first), so grounding survives the trim - same order as phone_nl.
    system_prompt = answer_quality.fit_prompt(system_prompt, latest_user_message)
    grounding_text = answer_quality.grounding_blocks(memories, doc_hits, owner_label, budget=6000)
    system_prompt += grounding_text
    messages = [LLMMessage(role="system", content=system_prompt), *history]
    pinned = None
    if user_id:
        try:
            from app import model_pins

            pinned = model_pins.get_pin(conn, tenant_id, user_id)
        except Exception:
            pinned = None  # a pin lookup must never break chat
    resp, _profile, _reason = tracked_generate(_get_chat_router(), "chat_reply",
        messages=messages,
        task_type="conversation",
        complexity="low",
        remaining_budget_usd=1.0,
        pinned_model=pinned,
    )
    from app.observability import log_event

    log_event("chat.answer_path", layer="model", surface="web")
    return answer_quality.guard_reply(resp.content.strip(), question=latest_user_message, grounding_text=grounding_text, ar=ar), sources


# Post-filter for the chat reply. The chat path performs no tool calls, so any reply
# claiming a completed or promised action (created/scheduled/sent/saved/reminded/...)
# is false by construction; replace the whole reply with a plain fallback that says so
# and points to the Tasks screen. Detection is deliberately conservative: only
# first-person action claims and explicit future promises, never questions or proposals.
# The action-claim guard lives in answer_quality (shared with the phone/telegram
# chat path); these names stay here as the stable import surface pinned by tests.
CHAT_ACTION_CLAIM_FALLBACK = answer_quality.CHAT_ACTION_CLAIM_FALLBACK
_ACTION_CLAIM_RE = answer_quality._ACTION_CLAIM_RE


def _guard_action_claims(reply: str) -> str:
    """Replace a chat reply that claims an action no tool call performed."""
    return answer_quality.guard_action_claims(reply)


_MEMORY_EXTRACTION_PROMPT = (
    "من هاد الحوار القصير بين __WHO__ ومساعده A30، استخرج فقط الحقائق الدائمة الجديدة يلي ذكرها __WHO__ بكلامه هو: "
    "تفضيلاته، مشاريعه، قواعده، أو معلومات شخصية مهمة رح يحتاجها المساعد بالمستقبل. "
    "تجاهل كل شي قاله A30، حتى لو كان صحيحاً أو مهماً، وتجاهل التحيات والأسئلة يلي ما فيها معلومة جديدة عن __WHO__. "
    "رد فقط بمصفوفة JSON بدون أي نص زيادة، بالشكل: "
    '[{"subject": "عنوان قصير", "memory_type": "semantic", "category": "preference", "content": "الحقيقة بجملة وحدة"}] '
    "القيم المسموحة لـ memory_type: working, episodic, semantic, procedural, profile. "
    "القيم المسموحة لـ category: preference, fact, project_context, instruction, reference. "
    "وإذا ما في شي يستاهل التذكر، رد بـ [] فقط."
)

_EXTRACTION_MEMORY_TYPES = {"working", "episodic", "semantic", "procedural", "profile"}
_EXTRACTION_CATEGORIES = {"preference", "fact", "project_context", "instruction", "reference"}


def _parse_extraction_json(text: str) -> list[dict[str, str]]:
    """Parse the model's extraction output; returns [] on anything malformed."""
    start, end = text.find("["), text.rfind("]")
    if start == -1 or end == -1 or end <= start:
        return []
    try:
        data = json.loads(text[start : end + 1])
    except (ValueError, TypeError):
        return []
    if not isinstance(data, list):
        return []
    out: list[dict[str, str]] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        subject = str(item.get("subject", "")).strip()[:120]
        content = str(item.get("content", "")).strip()[:600]
        if not subject or not content:
            continue
        memory_type = str(item.get("memory_type", "semantic")).strip()
        category = str(item.get("category", "fact")).strip()
        out.append(
            {
                "subject": subject,
                "memory_type": memory_type if memory_type in _EXTRACTION_MEMORY_TYPES else "semantic",
                "category": category if category in _EXTRACTION_CATEGORIES else "fact",
                "content": content,
            }
        )
    return out


def _extract_memory_candidates(
    conn: Any,
    tenant_id: str,
    user_id: str,
    conversation_id: str,
    user_text: str,
    reply_text: str,
) -> int:
    """Extract durable facts from the exchange into candidate memory items.

    Candidates land in the owner's approval queue (status 'candidate', source
    'chat-extraction'); nothing becomes active without his approval. Never
    raises: a failed extraction must not break chat.
    """
    try:
        known_subjects = [
            str(row["subject"])
            for row in conn.execute(
                "SELECT subject FROM memory_items WHERE tenant_id = ? AND status IN ('active', 'candidate') ORDER BY updated_at DESC LIMIT 50",
                (tenant_id,),
            ).fetchall()
        ]
        is_owner, user_name = _persona_for_user(conn, user_id)
        speaker = user_name or (OWNER_FALLBACK_LABEL if is_owner else NON_OWNER_FALLBACK_LABEL)
        prompt = _MEMORY_EXTRACTION_PROMPT.replace("__WHO__", speaker)
        if known_subjects:
            prompt += (
                "\n\nهاد المواضيع محفوظة عندك من قبل، لا تستخرج أي معلومة بتغطيها أو بتشبهها:\n- "
                + "\n- ".join(known_subjects)
            )
        resp, _profile, _reason = tracked_generate(_get_chat_router(), "memory_extraction", 
            messages=[
                LLMMessage(role="system", content=prompt),
                LLMMessage(role="user", content=f"{speaker}: {user_text}\nA30: {reply_text}"),
            ],
            task_type="memory_extraction",
            complexity="low",
            remaining_budget_usd=1.0,
        )
        created = 0
        for item in _parse_extraction_json(resp.content)[:3]:
            if contains_secret(item["content"]):
                continue
            duplicate = conn.execute(
                """
                SELECT id FROM memory_items
                WHERE tenant_id = ? AND subject = ? AND status IN ('active', 'candidate')
                LIMIT 1
                """,
                (tenant_id, item["subject"]),
            ).fetchone()
            if duplicate:
                existing_content = conn.execute(
                    "SELECT content FROM memory_items WHERE id = ?", (duplicate["id"],)
                ).fetchone()
                if existing_content and str(existing_content["content"]).strip() == str(item["content"]).strip():
                    continue
                # Same subject, different content: a correction or conflict.
                # Route it to the review queue (auto-curation marks it
                # "conflict-with-active") instead of silently dropping the update.
                item["conflict_with_id"] = str(duplicate["id"])
            emb = get_embedding_provider().embed_text(f"{item['subject']}: {item['content']}")
            # Same fact rephrased lands under a different subject, so also skip
            # anything semantically near-identical the tenant already has.
            # Bounded: compare against the most recently updated memories only;
            # an unbounded scan re-read every embedding on every extraction.
            try:
                near_limit = max(1, min(5000, int(os.getenv("MEMORY_NEARDUPE_SCAN_LIMIT", "500"))))
            except ValueError:
                near_limit = 500
            near = conn.execute(
                """
                SELECT embedding FROM memory_items
                WHERE tenant_id = ? AND status IN ('active', 'candidate') AND embedding IS NOT NULL
                ORDER BY updated_at DESC LIMIT ?
                """,
                (tenant_id, near_limit),
            ).fetchall()
            if not item.get("conflict_with_id") and any(
                cosine_similarity(emb.vector, _coerce_embedding(row["embedding"])) > 0.85
                for row in near
            ):
                continue
            now = utc_now()
            new_item_id = str(uuid4())
            provenance = {
                "extracted_at": now,
                "actor_id": "chat-extraction",
                "policy_version": "v2.0",
                "conversation_id": conversation_id,
            }
            conn.execute(
                """
                INSERT INTO memory_items
                    (id, tenant_id, project_id, owner_user_id, subject, memory_type, category, status, content, sensitivity, confidence, source, provenance, embedding, embedding_model, conflict_with_id, created_at, updated_at)
                VALUES (?, ?, NULL, ?, ?, ?, ?, 'candidate', ?, 'internal', 0.7, 'chat-extraction', ?, ?, ?, ?, ?, ?)
                """,
                (
                    new_item_id,
                    tenant_id,
                    user_id,
                    item["subject"],
                    item["memory_type"],
                    item["category"],
                    item["content"],
                    json.dumps(provenance, ensure_ascii=False),
                    json.dumps(emb.vector),
                    emb.model,
                    item.get("conflict_with_id"),
                    now,
                    now,
                ),
            )
            _apply_auto_curation(conn, tenant_id, new_item_id, actor_id=user_id)
            created += 1
        return created
    except Exception:
        return 0


def _generate_title_text(pairs: list[tuple[str, str]]) -> str:
    """One short model call for auto-titles. Raises on provider failure (the caller swallows it)."""
    resp, _profile, _reason = tracked_generate(_get_chat_router(), "chat_title", 
        messages=[LLMMessage(role=role, content=content) for role, content in pairs],
        task_type="conversation_title",
        complexity="low",
        remaining_budget_usd=1.0,
    )
    return resp.content


class ConversationRenameRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)


def _rename_conversation(
    request: Request,
    conversation_id: str,
    body: ConversationRenameRequest,
    ctx: TenantContext = Depends(require_perm("conversation:write")),
):
    conversation_id = require_uuid(conversation_id, "conversation_id")
    title = body.title.strip()
    if not title:
        raise ApiError(400, "VALIDATION_ERROR", "Title cannot be empty")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        conv = conn.execute("SELECT id FROM conversations WHERE id = ? AND tenant_id = ? AND deleted_at IS NULL", (conversation_id, ctx.tenant_id)).fetchone()
        if not conv:
            raise ApiError(404, "NOT_FOUND", "Conversation not found")
        conn.execute(
            "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ? AND tenant_id = ?",
            (title, utc_now(), conversation_id, ctx.tenant_id),
        )
    return ok_response(request, {"id": conversation_id, "title": title})


def _delete_conversation(
    request: Request,
    conversation_id: str,
    ctx: TenantContext = Depends(require_perm("conversation:write")),
):
    conversation_id = require_uuid(conversation_id, "conversation_id")
    with db_session(tenant_id=ctx.tenant_id) as conn:
        conv = conn.execute("SELECT id FROM conversations WHERE id = ? AND tenant_id = ? AND deleted_at IS NULL", (conversation_id, ctx.tenant_id)).fetchone()
        if not conv:
            raise ApiError(404, "NOT_FOUND", "Conversation not found")
        # S25: soft-delete. Rows stay for the retention window (30 days), then
        # the sweep job hard-purges them. Until then the conversation is hidden
        # from every read path via deleted_at IS NULL filters.
        conn.execute(
            "UPDATE conversations SET deleted_at = ?, updated_at = ? WHERE id = ? AND tenant_id = ?",
            (utc_now(), utc_now(), conversation_id, ctx.tenant_id),
        )
        record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action="conversation.deleted",
            resource_type="conversation",
            resource_id=conversation_id,
            outcome="success",
            correlation_id=ctx.correlation_id,
            trace_id=ctx.trace_id,
        )
    return ok_response(request, {"id": conversation_id, "deleted": True})


# Stored as A30's reply when reply generation fails without a quota signal
# (missing key, provider down): the user always sees a visible bilingual
# answer instead of a silent thread. Levantine Arabic first, English second.
CHAT_REPLY_FALLBACK_TEXT = (
    "عذراً، صار خلل تقني وما قدرت أرد على رسالتك هلق. جرّب تبعتها مرة ثانية.\n"
    "Sorry, a technical problem stopped me from replying. Please send your message again."
)


def _post_message(
    request: Request,
    conversation_id: str,
    body: MessageCreateRequest,
    ctx: TenantContext = Depends(require_perm("conversation:write")),
):
    return _shared_post_message(request, conversation_id, body, ctx)


class LocalDraftConfirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirm: Literal["save_local_unsent_draft"]


def _approve_local_draft_review(request: Request, conversation_id: str, review_id: str,
                                body: LocalDraftConfirmation,
                                ctx: TenantContext = Depends(require_perm("conversation:write"))):
    from app.gmail_draft_local_save import explicit_local_save

    if not gmail_draft_chat.configured_fixture(request,ctx):
        raise ApiError(404,"NOT_FOUND","Local draft rehearsal unavailable")
    result = explicit_local_save(request,ctx,require_uuid(conversation_id,"conversation_id"),review_id)
    return ok_response(request,{"status":result.status,"reply":result.reply})


def _shared_post_message(request, conversation_id, body, ctx, *, draft_direct=True, draft_link=None):
    conversation_id = require_uuid(conversation_id, "conversation_id")
    reply_payload: dict[str, Any] = {"reply_status": "unavailable"}
    start_buffer()
    with db_session(tenant_id=ctx.tenant_id) as conn:
        conv = conn.execute("SELECT id, project_id FROM conversations WHERE id = ? AND tenant_id = ? AND deleted_at IS NULL", (conversation_id, ctx.tenant_id)).fetchone()
        if not conv:
            raise ApiError(404, "NOT_FOUND", "Conversation not found")

        # Attachments are references into chat_attachments / documents; storing an
        # unknown id leaves a dangling ref that renders as a broken image/chip.
        for att in body.attachments:
            att_type = att.get("type")
            if att_type in {gmail_draft_chat.HISTORY_MARK, gmail_draft_chat.APPROVAL_MARK}:
                raise ApiError(400, "VALIDATION_ERROR", "Reserved attachment type")
            if att_type == "image":
                att_id = require_uuid(att.get("attachment_id"), "attachment_id")
                found = conn.execute(
                    "SELECT id FROM chat_attachments WHERE id = ? AND tenant_id = ?", (att_id, ctx.tenant_id)
                ).fetchone()
            elif att_type == "document":
                doc_id = require_uuid(att.get("document_id"), "document_id")
                found = conn.execute(
                    "SELECT id FROM documents WHERE id = ? AND tenant_id = ?", (doc_id, ctx.tenant_id)
                ).fetchone()
            else:
                continue
            if not found:
                raise ApiError(400, "VALIDATION_ERROR", "Unknown attachment")

        seq_row = conn.execute(
            "SELECT COALESCE(MAX(sequence_no), 0) AS max_seq FROM messages WHERE tenant_id = ? AND conversation_id = ?",
            (ctx.tenant_id, conversation_id),
        ).fetchone()
        seq = int(seq_row["max_seq"]) + 1
        msg_id = str(uuid4())
        now = utc_now()
        private_pilot = rex_pilot_limits.private_chat_only()
        pilot_notice = rex_pilot_limits.reply_for_unavailable_action(body.content)
        draft_preview = None if private_pilot or pilot_notice else gmail_draft_chat.prepare_chat_preview(
            conn, request, ctx, conversation_id, msg_id, body.content,
            direct_owner_text=draft_direct, linked_chat=draft_link, has_attachments=bool(body.attachments),
        )
        attachments = body.attachments if not draft_preview else [*body.attachments, {"type": gmail_draft_chat.HISTORY_MARK}]
        conn.execute(
            """
            INSERT INTO messages (id, tenant_id, conversation_id, sequence_no, sender_type, sender_id, content, attachments, created_at)
            VALUES (?, ?, ?, ?, 'user', ?, ?, ?, ?)
            """,
            (msg_id, ctx.tenant_id, conversation_id, seq, ctx.user_id, body.content, json.dumps(attachments), now),
        )

        # A30 answers right away: generate the reply and store it as the next
        # message so the client's reload after send shows it immediately.
        reply_failed = False
        try:
            browser_reply = None if private_pilot or draft_preview or pilot_notice else public_browser_fixture.reply(
                request,ctx,conn,conversation_id,body.content,direct=draft_direct,linked_chat=draft_link,
                has_attachments=bool(body.attachments))
            if pilot_notice:
                reply_text, grounding_sources = pilot_notice.text, []
                log_event("chat.pilot_capability_unavailable", capability=pilot_notice.kind)
            elif draft_preview:
                reply_text, grounding_sources = draft_preview.reply, []
            elif browser_reply is not None:
                reply_text, grounding_sources = browser_reply
            else:
                reply_text, grounding_sources = _generate_chat_reply(conn, ctx.tenant_id, conversation_id, ctx.user_id)
        except Exception as reply_exc:
            from providers.llm import LLMQuotaExhausted

            if isinstance(reply_exc, LLMQuotaExhausted):
                raise  # S34: client gets 503 + Retry-After instead of a silent no-reply
            # Any other provider failure (missing key, model error, all router
            # candidates down) must still produce a visible answer: store a
            # bilingual fallback message so the user never stares at a silent
            # thread. Log only the error type, never the provider's raw text.
            log_event("chat.reply_failed", tenant_id=ctx.tenant_id, conversation_id=conversation_id, error_type=type(reply_exc).__name__)
            reply_text, grounding_sources = CHAT_REPLY_FALLBACK_TEXT, []
            reply_failed = True
        if reply_text:
            reply_id = str(uuid4())
            reply_attachments = ([{"type": gmail_draft_chat.HISTORY_MARK}] if draft_preview else [])
            if draft_preview and draft_preview.review_id and draft_preview.action_enabled and not draft_link:
                reply_attachments.append({"type": gmail_draft_chat.APPROVAL_MARK, "id": draft_preview.review_id})
            conn.execute(
                """
                INSERT INTO messages (id, tenant_id, conversation_id, sequence_no, sender_type, sender_id, content, attachments, created_at)
                VALUES (?, ?, ?, ?, 'agent', NULL, ?, ?, ?)
                """,
                (
                    reply_id,
                    ctx.tenant_id,
                    conversation_id,
                    seq + 1,
                    reply_text,
                    json.dumps(reply_attachments +
                               [{"type": "grounding_source", **s} for s in grounding_sources]),
                    utc_now(),
                ),
            )
            reply_payload = {"reply_status": "failed" if reply_failed else "sent", "reply_message_id": reply_id, "reply_content": reply_text, "reply_sources": grounding_sources}
            if draft_preview and draft_preview.review_id:
                reply_payload["local_draft_preview"] = {"id": draft_preview.review_id, "route": draft_preview.route, "saved": False,
                                                        "action_enabled": draft_preview.action_enabled}
            if not pilot_notice and not draft_preview and not reply_failed and not any(s.get("kind") in {verified_source_reply.KIND, verified_source_reply.STATUS_KIND, public_browser_fixture.KIND, public_browser_fixture.LIVE_KIND} for s in grounding_sources):
                # Autotitle and memory extraction call the model again; skip both
                # when the model just failed so the send itself cannot 500.
                new_title = maybe_autotitle(conn, ctx.tenant_id, conversation_id, _generate_title_text)
                if new_title:
                    reply_payload["conversation_title"] = new_title
                candidates = _extract_memory_candidates(conn, ctx.tenant_id, ctx.user_id, conversation_id, body.content, reply_text)
                if candidates:
                    reply_payload["memory_candidates_created"] = candidates
        # Bump activity AFTER the reply/autotitle so the list's activity
        # ordering sees this exchange as the conversation's last activity.
        conn.execute(
            "UPDATE conversations SET updated_at = ? WHERE id = ? AND tenant_id = ?",
            (utc_now(), conversation_id, ctx.tenant_id),
        )
        flush_usage(conn, tenant_id=ctx.tenant_id, user_id=ctx.user_id, project_id=str(conv["project_id"]))

    return ok_response(request, {"message_id": msg_id, "sequence_no": seq, "status": "accepted", **reply_payload}, status_code=202)


# ============================================================
# Memory
# ============================================================
