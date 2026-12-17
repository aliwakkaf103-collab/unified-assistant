"""Tenant-scoped crash-safe receipts for the isolated Telegram pilot."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re

from app.config import require_rex_receipt_mode
from app.db import db_session
from app.deps import ApiError
from app.observability import log_event

_CAP = 2048
_ROTATE_BATCH = 128


def _unavailable() -> ApiError:
    return ApiError(503, "SERVICE_UNAVAILABLE", "Pilot update store is unavailable")


def _paused() -> ApiError:
    return ApiError(503, "SERVICE_UNAVAILABLE", "Pilot Telegram intake is paused")


def _capacity_event(**fields: str | int) -> None:
    """Diagnostics must never be able to fail or undo a receipt decision."""
    try:
        log_event("telegram.pilot_receipt_capacity", **fields)
    except Exception:
        # The log path can fail after commit. Returning 503 for a committed
        # insertion would misreport admission and delay the legitimate turn.
        pass


def _config() -> tuple[int, str, str, bytes]:
    owner = os.getenv("A30_PILOT_TELEGRAM_OWNER_ID", "")
    slug = os.getenv("A30_PILOT_TELEGRAM_TENANT_SLUG", "")
    bot = os.getenv("TELEGRAM_BOT_TOKEN", "").strip().partition(":")[0]
    secret = os.getenv("A30_PILOT_RECEIPT_KEY", "")
    if (not re.fullmatch(r"[1-9][0-9]{0,15}", owner)
            or not re.fullmatch(r"[a-z0-9][a-z0-9-]{2,62}", slug)
            or not re.fullmatch(r"[1-9][0-9]{0,15}", bot)
            or not re.fullmatch(r"[a-f0-9]{64}", secret)):
        raise _unavailable()
    return int(owner), slug, bot, bytes.fromhex(secret)


def owner_allows(update, slug: str) -> bool:
    owner, wanted_slug, _, _ = _config()
    if slug != wanted_slug or not isinstance(update, dict) or set(update) != {"update_id", "message"}:
        return False
    mid = update["update_id"]
    message = update["message"]
    if type(mid) is not int or not 0 <= mid < 2**63 or not isinstance(message, dict):
        return False
    actor, chat = message.get("from"), message.get("chat")
    return (isinstance(actor, dict) and isinstance(chat, dict)
            and type(actor.get("id")) is int and actor["id"] == owner and actor.get("is_bot") is False
            and type(chat.get("id")) is int and chat["id"] == owner and chat.get("type") == "private"
            and isinstance(message.get("text"), str) and bool(message["text"].strip())
            and not any(n in message for n in ("sender_chat", "via_bot", "external_reply", "forward_origin",
                                               "forward_date", "forward_from", "forward_from_chat", "forward_sender_name",
                                               "is_automatic_forward", "business_connection_id")))


def _prepare(conn) -> None:
    if conn.dialect != "postgresql":
        raise _unavailable()
    conn.execute("SET LOCAL synchronous_commit = on")
    conn.execute("SET LOCAL statement_timeout = '2s'")


def require_receipt_schema() -> None:
    """Startup is gated on the applied schema, not a successful database ping."""
    try:
        with db_session(postgres_read_committed=True, pooled=False) as conn:
            conn.execute("SET LOCAL statement_timeout = '2s'")
            # Preview and container must both prove the restricted role can
            # see the version stamp and archive column before serving traffic.
            conn.execute("SET LOCAL ROLE ai_app_user")
            revisions = conn.execute("SELECT version_num FROM alembic_version LIMIT 2").fetchall()
            if [row["version_num"] for row in revisions] != ["0057_tg_receipt_retention"]:
                raise RuntimeError("Unexpected receipt schema revision")
            conn.execute("SELECT archived_at FROM telegram_pilot_receipts LIMIT 0")
    except Exception:
        raise RuntimeError("Rex receipt schema is not ready; verify the reviewed migration and runtime role") from None


def transition(update, slug: str, operation: str) -> str:
    if operation not in {"receive", "start", "finish"} or not owner_allows(update, slug):
        return "invalid"
    _, _, bot, secret = _config()
    try:
        mode = require_rex_receipt_mode()
    except RuntimeError:
        raise _unavailable() from None
    try:
        body = json.dumps(update, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode()
    except (TypeError, ValueError, RecursionError):
        return "invalid"
    key = hmac.new(secret, f"key:{slug}:{bot}:{update['update_id']}".encode(), hashlib.sha256).hexdigest()
    digest = hmac.new(secret, b"body:" + body, hashlib.sha256).hexdigest()
    signals: list[dict[str, str | int]] = []
    try:
        with db_session(postgres_read_committed=True) as conn:
            _prepare(conn)
            tenant = conn.execute("SELECT id FROM tenants WHERE slug = ? AND status = 'active'", (slug,)).fetchone()
        if tenant is None:
            return "invalid"
        tenant_id = str(tenant["id"])
        with db_session(tenant_id=tenant_id, postgres_read_committed=True) as conn:
            _prepare(conn)
            # Serialize admissions to this small pilot ledger, including the quota check.
            # Transaction exits and COMMIT finishes before an "admitted" outcome is visible to callers.
            conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(?, 0))", ("wave78-tg:" + tenant_id,))
            row = conn.execute("SELECT body_digest, phase FROM telegram_pilot_receipts WHERE tenant_id = ? AND receipt_key = ?",
                               (tenant_id, key)).fetchone()
            if mode == "safe_stop":
                # This rollback posture never admits, advances, or archives rows.
                # Previously completed deliveries can still be acknowledged,
                # including cold receipts; unresolved work stays unresolved.
                if row is None:
                    raise _paused()
                if not hmac.compare_digest(row["body_digest"], digest):
                    return "conflict"
                if row["phase"] != "complete":
                    raise _paused()
                return "complete"
            if row is None:
                if operation != "receive":
                    return "missing"
                active = conn.execute(
                    "SELECT count(*) AS n FROM telegram_pilot_receipts WHERE tenant_id = ? AND archived_at IS NULL",
                    (tenant_id,),
                ).fetchone()["n"]
                if active >= _CAP:
                    rotated = _rotate_completed(conn, tenant_id)
                    active -= rotated
                    if active >= _CAP:
                        signals.append({"state": "full", "remaining": 0})
                        raise _unavailable()
                else:
                    rotated = 0
                if active == _CAP * 9 // 10:
                    signals.append({"state": "near_limit", "remaining": _CAP - active - 1})
                conn.execute("INSERT INTO telegram_pilot_receipts (tenant_id, receipt_key, body_digest, phase) VALUES (?, ?, ?, 'pending')",
                             (tenant_id, key, digest))
                # Exit the transaction before reporting rotation; its update
                # and the new receipt commit or roll back together.
                outcome = "pending"
            else:
                return _advance_existing(conn, row, digest, tenant_id, key, operation)
        if rotated:
            signals.append({"state": "rotated", "archived": rotated, "remaining": _CAP - active - 1})
        for signal in signals:
            _capacity_event(**signal)
        return outcome
    except ApiError:
        # Log a full ledger after its failed transaction has released the lock.
        for signal in signals:
            if signal["state"] == "full":
                _capacity_event(**signal)
        raise
    except Exception:
        # Errors include an ambiguous COMMIT result. Never attempt the handler after one.
        raise _unavailable() from None


def _rotate_completed(conn, tenant_id: str) -> int:
    """Retire only terminal rows, under the same tenant admission lock.

    The primary key, payload digest and phase stay in place permanently. A
    retired row is still found by the same lookup before capacity is checked.
    """
    return conn.execute("""
        WITH eligible AS (
            SELECT receipt_key FROM telegram_pilot_receipts
            WHERE tenant_id = ? AND archived_at IS NULL AND phase = 'complete'
            ORDER BY changed_at, receipt_key LIMIT ?
        )
        UPDATE telegram_pilot_receipts AS r SET archived_at = now()
        FROM eligible WHERE r.tenant_id = ? AND r.receipt_key = eligible.receipt_key
          AND r.archived_at IS NULL AND r.phase = 'complete'
        """, (tenant_id, _ROTATE_BATCH, tenant_id)).rowcount


def _advance_existing(conn, row, digest: str, tenant_id: str, key: str, operation: str) -> str:
    if not hmac.compare_digest(row["body_digest"], digest):
        return "conflict"
    phase = row["phase"]
    if operation == "start" and phase == "pending":
        target = "admitted"
    elif operation == "finish" and phase == "admitted":
        target = "complete"
    else:
        return "in_doubt" if phase == "admitted" else phase
    conn.execute("UPDATE telegram_pilot_receipts SET phase = ?, changed_at = now() WHERE tenant_id = ? AND receipt_key = ?",
                 (target, tenant_id, key))
    return target
