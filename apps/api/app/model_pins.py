"""Per-user model pins (Korona /model semantics, unified store).

A pinned model is tried first for that user's chat replies; on failure the
router falls back normally and records the failure, so a stale pin degrades
gracefully instead of breaking chat.
"""
from __future__ import annotations

from typing import Any

from app.db import utc_now


def get_pin(conn: Any, tenant_id: str, user_id: str) -> str | None:
    row = conn.execute(
        "SELECT model_id FROM user_model_pins WHERE tenant_id = ? AND user_id = ?",
        (tenant_id, user_id),
    ).fetchone()
    return str(row["model_id"]) if row else None


def set_pin(conn: Any, tenant_id: str, user_id: str, model_id: str) -> None:
    conn.execute(
        """
        INSERT INTO user_model_pins (tenant_id, user_id, model_id, updated_at) VALUES (?, ?, ?, ?)
        ON CONFLICT (tenant_id, user_id) DO UPDATE SET model_id = excluded.model_id, updated_at = excluded.updated_at
        """,
        (tenant_id, user_id, model_id, utc_now()),
    )


def clear_pin(conn: Any, tenant_id: str, user_id: str) -> bool:
    cur = conn.execute("DELETE FROM user_model_pins WHERE tenant_id = ? AND user_id = ?", (tenant_id, user_id))
    return cur.rowcount > 0
