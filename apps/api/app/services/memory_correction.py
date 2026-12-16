"""E02 Memory correction API (service layer).

A user corrects a fact instead of deleting it: the old row becomes
``superseded`` (kept for history) and a new ``active`` row points back to it
through ``supersedes_id``. Both rows live in the caller's tenant only.
"""

from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

from app.db import DBConnection
from app.helpers import parse_json_field, utc_now

MAX_CONTENT_CHARS = 4000


class MemoryCorrectionError(ValueError):
    pass


def correct_memory(
    conn: DBConnection,
    *,
    tenant_id: str,
    item_id: str,
    new_content: str,
    corrected_by: str,
    reason: str = "",
) -> dict[str, Any]:
    content = (new_content or "").strip()
    if not content:
        raise MemoryCorrectionError("new_content must not be empty")
    if len(content) > MAX_CONTENT_CHARS:
        raise MemoryCorrectionError(f"new_content exceeds {MAX_CONTENT_CHARS} characters")
    old = conn.execute(
        "SELECT * FROM memory_items WHERE id = ? AND tenant_id = ?", (item_id, tenant_id)
    ).fetchone()
    if not old:
        raise MemoryCorrectionError("memory item not found")
    old = dict(old)
    if old["status"] not in ("active", "candidate"):
        raise MemoryCorrectionError(f"cannot correct an item in status {old['status']}")

    now = utc_now()
    new_id = str(uuid4())
    provenance = parse_json_field(old.get("provenance"), default={})
    provenance = {
        **provenance,
        "correction": {"of": item_id, "by": corrected_by, "reason": reason, "at": now},
    }
    conn.execute(
        "UPDATE memory_items SET status = 'superseded', updated_at = ? WHERE id = ? AND tenant_id = ?",
        (now, item_id, tenant_id),
    )
    conn.execute(
        """
        INSERT INTO memory_items (id, tenant_id, project_id, subject, memory_type, status, content,
            sensitivity, confidence, source, provenance, owner_user_id, category, embedding,
            embedding_model, supersedes_id, reviewed_by, reviewed_at, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, 'active', ?, ?, 1.0, 'user-correction', ?, ?, ?, NULL, '', ?, ?, ?, ?, ?)
        """,
        (
            new_id, tenant_id, old.get("project_id"), old["subject"], old["memory_type"], content,
            old["sensitivity"], json.dumps(provenance, ensure_ascii=False), old.get("owner_user_id"),
            old["category"], item_id, corrected_by, now, now, now,
        ),
    )
    return {"id": new_id, "supersedes_id": item_id, "status": "active", "content": content}
