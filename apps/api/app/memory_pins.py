"""P10 pin and P13 expiry helpers for memory items. Kept out of main.py on purpose.

Pinned active items are always added to the chat context (at most pin_limit of them, newest first).
Expired items never reach a prompt, even before any retention sweep retires them.
"""
from __future__ import annotations

from app.envutil import env_int

import os
from datetime import datetime, timezone
from typing import Any

from app.deps import ApiError
from app.helpers import is_past

DEFAULT_PIN_LIMIT = 10


def pin_limit() -> int:
    try:
        return max(1, min(50, env_int("MEMORY_PIN_LIMIT", DEFAULT_PIN_LIMIT)))
    except ValueError:
        return DEFAULT_PIN_LIMIT


def is_pinned(value: Any) -> bool:
    return value is True or (value is not None and not isinstance(value, bool) and int(value) != 0)


def parse_expiry(raw: str) -> str:
    """ISO date or datetime (Z or offset) in the future -> normalized UTC 'YYYY-MM-DDTHH:MM:SSZ'. 422 otherwise."""
    text = raw.strip()
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        raise ApiError(422, "VALIDATION_ERROR", "expires_at must be an ISO date or datetime")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    dt = dt.astimezone(timezone.utc)
    if dt <= datetime.now(timezone.utc):
        raise ApiError(422, "VALIDATION_ERROR", "expires_at must be in the future")
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def count_pinned(conn: Any, tenant_id: str, *, exclude_id: str | None = None) -> int:
    rows = conn.execute(
        "SELECT id, pinned, expires_at FROM memory_items WHERE tenant_id = ? AND status = 'active'", (tenant_id,)
    ).fetchall()
    return sum(1 for r in rows if is_pinned(r["pinned"]) and str(r["id"]) != exclude_id and not (r["expires_at"] and is_past(r["expires_at"])))


def check_can_pin(conn: Any, tenant_id: str, item: Any) -> None:
    if str(item["status"]) != "active":
        raise ApiError(400, "VALIDATION_ERROR", "Only approved (active) memory can be pinned")
    if count_pinned(conn, tenant_id, exclude_id=str(item["id"])) >= pin_limit():
        raise ApiError(409, "CONFLICT", f"Pin limit reached ({pin_limit()}). Unpin another memory first")


def load_pinned(conn: Any, tenant_id: str, *, limit: int | None = None) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT id, subject, category, content, confidence, pinned, expires_at, updated_at FROM memory_items "
        "WHERE tenant_id = ? AND status = 'active' ORDER BY updated_at DESC",
        (tenant_id,),
    ).fetchall()
    out = []
    for r in rows:
        if not is_pinned(r["pinned"]) or (r["expires_at"] and is_past(r["expires_at"])):
            continue
        out.append(
            {
                "id": str(r["id"]),
                "subject": r["subject"],
                "category": r["category"],
                "confidence": float(r["confidence"]),
                "snippet": str(r["content"])[:320],
                "score": 1.0,
                "pinned": True,
            }
        )
    return out[: (limit if limit is not None else pin_limit())]
