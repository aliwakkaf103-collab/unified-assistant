"""AI auto-titles for conversations.

A short title (max 3 words, same language as the conversation) is generated with one cheap model
call once the conversation has about 5 messages (a greeting-only opening gives a useless title).
Rules:
  * before FIRST_TITLE_AT messages the default title stays (neutral placeholder);
  * the first title is only set while the title is still the default or empty, and it is tried again
    on later replies (up to RETRY_UNTIL messages) if the model call failed;
  * a title this module set may be refreshed every REFRESH_EVERY messages, and only when the topic
    clearly changed (the model is told to repeat the current title otherwise);
  * a manually typed/edited title is never touched. Ownership is recorded as an audit event
    (conversation.autotitled, metadata title hash + message count; B057: the title itself is user
    content and stays out of the append-only audit log). The title counts as automatic only while
    its hash still equals the last recorded one, so any manual rename makes it manual (no schema change);
  * the overwrite guard is repeated inside the UPDATE statement, so a concurrent manual rename wins;
  * any error (provider, parsing, database) is swallowed and returns None.
"""

from __future__ import annotations

from app.verified_source_reply import for_history

import hashlib
import json
import re
from typing import Any, Callable

DEFAULT_TITLES: tuple[str, ...] = ("", "محادثة جديدة", "New conversation", "New Conversation")
MAX_WORDS = 3
MAX_CHARS = 40
FIRST_TITLE_AT = 5
RETRY_UNTIL = 16
REFRESH_EVERY = 20
CONTEXT_MESSAGES = 10
AUDIT_ACTION = "conversation.autotitled"

TITLE_SYSTEM_PROMPT = (
    "أعطِ عنواناً قصيراً جداً لهذه المحادثة يلخص الفكرة الأساسية فيها، من كلمتين إلى ثلاث كلمات كحد أقصى. "
    "اكتب العنوان بنفس لغة المستخدم (إذا كتب بالعربية فالعنوان بالعربية). "
    "بدون علامات تنصيص، بدون نقطة في الآخر، بدون شرح. رد بالعنوان فقط. "
    "Give this conversation a title of 2-3 words maximum, in the user's language. Reply with the title only."
)

_QUOTES = "\"'`“”‘’«»„‟「」『』"
_TRAILING = ".،,;:!?؟…。 \t\n-–—"


def is_default_title(title: Any) -> bool:
    return str(title or "").strip() in DEFAULT_TITLES


def clean_title(raw: Any) -> str:
    """Normalise a model reply into a 1-3 word title; returns '' when nothing usable is left."""
    text = str(raw or "").strip()
    if not text:
        return ""
    text = text.splitlines()[0].strip()
    text = re.sub(r"^(?:title|العنوان)\s*[:：]\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"^[#*\-\s]+", "", text)
    text = text.strip(_QUOTES + " ")
    text = text.replace("*", "").strip(_QUOTES + " ")
    text = text.rstrip(_TRAILING).strip(_QUOTES + " ").rstrip(_TRAILING)
    words = text.split()
    if not words:
        return ""
    text = " ".join(words[:MAX_WORDS])
    if len(text) > MAX_CHARS:
        text = text[:MAX_CHARS].rstrip()
    return text


REFRESH_SYSTEM_PROMPT = (
    "هذه محادثة لها عنوان حالي. إذا ما زال العنوان يصف موضوع المحادثة فأعد العنوان الحالي كما هو حرفياً. "
    "غيّره فقط إذا تغيّر الموضوع بوضوح، وفي هذه الحالة أعطِ عنواناً جديداً من كلمتين إلى ثلاث كلمات بلغة المستخدم. "
    "رد بالعنوان فقط بدون تنصيص ولا شرح. "
    "If the current title still fits, repeat it exactly; change it only when the topic clearly changed (2-3 words, user's language). Reply with the title only."
)


def _latest_auto_record(conn: Any, tenant_id: str, conversation_id: str) -> dict[str, Any] | None:
    from uuid import UUID

    try:
        rid = str(UUID(str(conversation_id)))
    except (ValueError, AttributeError):
        rid = str(conversation_id)
    row = conn.execute(
        "SELECT metadata FROM audit_events WHERE tenant_id = ? AND action = ? AND resource_id = ? ORDER BY occurred_at DESC LIMIT 1",
        (tenant_id, AUDIT_ACTION, rid),
    ).fetchone()
    if not row:
        return None
    try:
        meta = json.loads(row["metadata"]) if isinstance(row["metadata"], str) else dict(row["metadata"] or {})
    except Exception:
        return None
    return meta if isinstance(meta, dict) else None


def _title_hash(title: str) -> str:
    # Same SHA-256 scheme as security.hash_token; titles are low-entropy user content,
    # so the audit log stores only the digest needed for the ownership comparison.
    return hashlib.sha256(title.encode("utf-8")).hexdigest()


def _record(conn: Any, tenant_id: str, conversation_id: str, title: str, total: int) -> None:
    try:
        from app.helpers import record_audit_event

        record_audit_event(
            conn,
            tenant_id=tenant_id,
            actor_type="system",
            actor_id=None,
            action=AUDIT_ACTION,
            resource_type="conversation",
            resource_id=conversation_id,
            outcome="success",
            metadata={"title_hash": _title_hash(title), "messages": total},
        )
    except Exception as exc:  # noqa: BLE001 - the title is already saved; log that its audit row is missing
        from app.observability import log_event

        log_event("auto_title.audit_failed", tenant_id=tenant_id, error_type=type(exc).__name__)


def maybe_autotitle(
    conn: Any,
    tenant_id: str,
    conversation_id: str,
    generate: Callable[[list[tuple[str, str]]], str],
) -> str | None:
    """Try to auto-name (or refresh the auto-name of) the conversation. Returns the new title, or None.

    Call it after the assistant reply is stored. `generate` takes [(role, content), ...] and returns
    the model text; it may raise.
    """
    try:
        conv = conn.execute(
            "SELECT title FROM conversations WHERE id = ? AND tenant_id = ?", (conversation_id, tenant_id)
        ).fetchone()
        if not conv:
            return None
        current = str(conv["title"] or "").strip()
        total = int(
            conn.execute(
                "SELECT COUNT(*) AS n FROM messages WHERE tenant_id = ? AND conversation_id = ?",
                (tenant_id, conversation_id),
            ).fetchone()["n"]
        )
        refresh = False
        if is_default_title(current):
            if total < FIRST_TITLE_AT or total > RETRY_UNTIL:
                return None
        else:
            rec = _latest_auto_record(conn, tenant_id, conversation_id)
            if not rec:
                return None
            recorded_hash = str(rec.get("title_hash") or "")
            if recorded_hash:
                if recorded_hash != _title_hash(current):
                    return None  # typed or edited by the user: never touched
            elif str(rec.get("title", "")).strip() != current:
                # Rows written before the hash switch still carry the plaintext title.
                return None  # typed or edited by the user: never touched
            if total < int(rec.get("messages") or 0) + REFRESH_EVERY:
                return None
            refresh = True

        order = "DESC" if refresh else "ASC"
        rows = conn.execute(
            f"SELECT sender_type, content, attachments FROM messages WHERE tenant_id = ? AND conversation_id = ? ORDER BY sequence_no {order} LIMIT ?",  # nosec B608 - only fixed fragments, placeholders or schema identifiers are interpolated; all values are bound parameters
            (tenant_id, conversation_id, CONTEXT_MESSAGES),
        ).fetchall()
        if refresh:
            rows = list(reversed(rows))
        transcript = "\n".join(
            f"{'User' if r['sender_type'] == 'user' else 'Assistant'}: {for_history(r)[:300]}" for r in rows
        )
        if refresh:
            raw = generate([("system", REFRESH_SYSTEM_PROMPT), ("user", f"Current title: {current}\n---\n{transcript}")])
        else:
            raw = generate([("system", TITLE_SYSTEM_PROMPT), ("user", transcript)])
        title = clean_title(raw)
        if not title or is_default_title(title):
            return None
        if refresh:
            if title == current:
                _record(conn, tenant_id, conversation_id, current, total)  # re-check only after another REFRESH_EVERY
                return None
            conn.execute(
                "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ? AND tenant_id = ? AND title = ?",
                (title, _now(), conversation_id, tenant_id, current),
            )
        else:
            placeholders = ",".join("?" for _ in DEFAULT_TITLES)
            # The guard repeats in SQL so a manual rename made meanwhile is never overwritten.
            conn.execute(
                f"UPDATE conversations SET title = ?, updated_at = ? WHERE id = ? AND tenant_id = ? AND title IN ({placeholders})",  # nosec B608 - only fixed fragments, placeholders or schema identifiers are interpolated; all values are bound parameters
                (title, _now(), conversation_id, tenant_id, *DEFAULT_TITLES),
            )
        check = conn.execute(
            "SELECT title FROM conversations WHERE id = ? AND tenant_id = ?", (conversation_id, tenant_id)
        ).fetchone()
        if check and check["title"] == title:
            _record(conn, tenant_id, conversation_id, title, total)
            return title
        return None
    except Exception:
        return None


def _now() -> str:
    from app.helpers import utc_now

    return utc_now()
