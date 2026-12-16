"""E08 Duplicate-memory merge: find active duplicates (same normalized content) and merge them.

The oldest row survives, the others become ``superseded`` pointing at it.
Dry-run by default.
"""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Any

from app.db import DBConnection
from app.helpers import utc_now


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", (text or "").lower())).strip()


def find_duplicate_groups(conn: DBConnection, *, tenant_id: str) -> list[list[str]]:
    rows = conn.execute(
        "SELECT id, content FROM memory_items WHERE tenant_id = ? AND status = 'active' ORDER BY created_at, id",
        (tenant_id,),
    ).fetchall()
    groups: dict[str, list[str]] = defaultdict(list)
    for r in rows:
        key = _norm(str(r["content"]))
        if key:
            groups[key].append(r["id"])
    return [ids for ids in groups.values() if len(ids) > 1]


def merge_duplicates(conn: DBConnection, *, tenant_id: str, dry_run: bool = True) -> dict[str, Any]:
    groups = find_duplicate_groups(conn, tenant_id=tenant_id)
    merged = 0
    if not dry_run:
        ts = utc_now()
        for ids in groups:
            keep = ids[0]
            for dup in ids[1:]:
                conn.execute(
                    "UPDATE memory_items SET status = 'superseded', supersedes_id = ?, updated_at = ? WHERE id = ? AND tenant_id = ?",
                    (keep, ts, dup, tenant_id),
                )
                merged += 1
    return {"dry_run": dry_run, "groups": groups, "merged": merged}
