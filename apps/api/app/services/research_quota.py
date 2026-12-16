"""Per-tenant daily web search quota (M5). Counts reset by UTC day; tenants never share a count."""
from __future__ import annotations

from datetime import datetime, timezone

from app.db import DBConnection


class SearchQuotaExceeded(Exception):
    """The tenant used its daily web searches (QUOTA_EXCEEDED, 429 where surfaced over HTTP)."""


def today_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def consume(conn: DBConnection, tenant_id: str, limit: int, *, day: str | None = None) -> int:
    """Count one search. Returns searches left today, or raises SearchQuotaExceeded."""
    day = day or today_utc()
    conn.execute(
        "INSERT INTO web_search_usage (tenant_id, day, count) VALUES (?, ?, 0) ON CONFLICT (tenant_id, day) DO NOTHING",
        (tenant_id, day),
    )
    cur = conn.execute(
        "UPDATE web_search_usage SET count = count + 1 WHERE tenant_id = ? AND day = ? AND count < ?",
        (tenant_id, day, limit),
    )
    if getattr(cur, "rowcount", 1) == 0:
        raise SearchQuotaExceeded(f"daily web search limit reached ({limit}); it resets at 00:00 UTC")
    used = int(conn.execute("SELECT count FROM web_search_usage WHERE tenant_id = ? AND day = ?", (tenant_id, day)).fetchone()["count"])
    return max(0, limit - used)
