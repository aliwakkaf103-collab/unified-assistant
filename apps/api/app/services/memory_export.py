"""E03 Memory export: a tenant's own memory as portable JSON (no embeddings, no other tenants)."""

from __future__ import annotations

from typing import Any

from app.db import DBConnection
from app.helpers import parse_json_field, utc_now

EXPORT_STATUSES = ("active", "candidate", "superseded")
_FIELDS = (
    "id", "subject", "memory_type", "category", "status", "content", "sensitivity",
    "confidence", "source", "provenance", "created_at", "updated_at", "supersedes_id",
)


def export_memory(conn: DBConnection, *, tenant_id: str, include_sensitive: bool = False) -> dict[str, Any]:
    marks = ", ".join("?" * len(EXPORT_STATUSES))
    rows = conn.execute(
        f"SELECT {', '.join(_FIELDS)} FROM memory_items WHERE tenant_id = ? AND status IN ({marks}) ORDER BY created_at, id",  # nosec B608 - only fixed fragments, placeholders or schema identifiers are interpolated; all values are bound parameters
        (tenant_id, *EXPORT_STATUSES),
    ).fetchall()
    items: list[dict[str, Any]] = []
    withheld = 0
    for row in rows:
        item = dict(row)
        if not include_sensitive and item["sensitivity"] in ("confidential", "restricted"):
            withheld += 1
            continue
        item["provenance"] = parse_json_field(item.get("provenance"), default={})
        items.append(item)
    return {"format": "a30-memory-export/1", "exported_at": utc_now(), "tenant_id": tenant_id,
            "count": len(items), "withheld_sensitive": withheld, "items": items}
