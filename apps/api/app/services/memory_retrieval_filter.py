"""E06 Retrieval classification filter.

Decides which memory rows may be placed in a model prompt. Rows above the
caller's sensitivity ceiling, non-active rows, and expired rows never pass.
"""

from __future__ import annotations

from typing import Any, Iterable

from app.helpers import is_past

_RANK = {"public": 0, "internal": 1, "confidential": 2, "restricted": 3}
DEFAULT_CEILING = "internal"


def filter_for_prompt(rows: Iterable[dict[str, Any]], *, ceiling: str = DEFAULT_CEILING) -> list[dict[str, Any]]:
    limit = _RANK.get(ceiling, _RANK[DEFAULT_CEILING])
    out = []
    for row in rows:
        if str(row.get("status", "active")) != "active":
            continue
        # An unknown label is treated as the most sensitive, never as public.
        if _RANK.get(str(row.get("sensitivity") or "internal"), 3) > limit:
            continue
        if row.get("expires_at") and is_past(row["expires_at"]):
            continue
        out.append(row)
    return out
