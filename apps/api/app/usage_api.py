"""Usage routes: /api/v1/usage and /api/v1/usage/series.

Extracted from main.py 2026-12-06 (route-group split, audit item 8). Handlers
unchanged; deps come from the shared modules, not from main.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import Depends, Query, Request

from app.db import db_session
from app.deps import TenantContext, require_perm
from app.envelope import ok_response
from app.usage_purpose import purpose_of


def register_usage(app) -> None:
    app.get("/api/v1/usage", summary="Get usage and cost records", tags=["Usage"])(
        _list_usage
    )
    app.get("/api/v1/usage/series", summary="Daily (last 30 days) and monthly (last 6 months) actual spend", tags=["Usage"])(
        _usage_series
    )


def _list_usage(request: Request, limit: int = Query(default=25, ge=1, le=100), ctx: TenantContext = Depends(require_perm("usage:read"))):
    with db_session(tenant_id=ctx.tenant_id) as conn:
        rows = [dict(r) for r in conn.execute("SELECT * FROM usage_records WHERE tenant_id = ? ORDER BY created_at DESC LIMIT ?", (ctx.tenant_id, limit)).fetchall()]
    for row in rows:
        row["purpose"] = purpose_of(row.get("agent_key"))  # what the call was for (chat_reply, chat_title, ..., task_run)
    return ok_response(request, {"items": rows, "next_cursor": None})


def _usage_series(request: Request, ctx: TenantContext = Depends(require_perm("usage:read"))):
    """P18: aggregates the existing usage_records counters; zero-filled, UTC, oldest first."""
    today = datetime.now(timezone.utc).date()
    days = [(today - timedelta(days=i)).isoformat() for i in range(29, -1, -1)]
    months: list[str] = []
    y, m = today.year, today.month
    for _ in range(6):
        months.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    months.reverse()
    with db_session(tenant_id=ctx.tenant_id) as conn:
        rows = conn.execute(
            "SELECT cost_usd, created_at FROM usage_records WHERE tenant_id = ? AND is_actual = ? AND created_at >= ?",
            (ctx.tenant_id, True if conn.dialect == "postgresql" else 1, months[0] + "-01"),
        ).fetchall()
    daily = {d: 0.0 for d in days}
    monthly = {mo: 0.0 for mo in months}
    for r in rows:
        ts = str(r["created_at"])
        cost = float(r["cost_usd"])
        if ts[:10] in daily:
            daily[ts[:10]] += cost
        if ts[:7] in monthly:
            monthly[ts[:7]] += cost
    return ok_response(
        request,
        {
            "daily": [{"date": d, "cost_usd": round(v, 6)} for d, v in daily.items()],
            "monthly": [{"month": mo, "cost_usd": round(v, 6)} for mo, v in monthly.items()],
        },
    )
