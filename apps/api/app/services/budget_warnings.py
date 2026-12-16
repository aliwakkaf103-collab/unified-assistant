"""P19: budget soft-warning notification.

When a tenant's month-to-date spend crosses its warn threshold (the
tenant_budgets.warn_threshold_pct when configured, otherwise 80 percent),
every member gets one in-app notification per calendar month. Idempotent per
period: the payload marker makes repeat runs no-ops. No email, no cost.
"""
from __future__ import annotations

from app.envutil import env_int
import json
import os
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

DEFAULT_WARN_PCT = env_int("A30_BUDGET_WARN_PCT", 80, 1, 100)


def _month_bounds(now: datetime) -> tuple[str, str]:
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return start.isoformat().replace("+00:00", "Z"), now.strftime("%Y-%m")


def check_tenant_budget(conn: Any, tenant_id: str, *, now: datetime | None = None) -> dict[str, Any]:
    """Warn a tenant's members once per month when spend crosses the threshold. Returns a small report."""
    now = now or datetime.now(timezone.utc)
    month_start, period = _month_bounds(now)
    row = conn.execute(
        "SELECT monthly_limit_usd, warn_threshold_pct FROM tenant_budgets WHERE tenant_id = ?", (tenant_id,)
    ).fetchone()
    limit = float(row["monthly_limit_usd"]) if row else 0.0
    warn_pct = int(row["warn_threshold_pct"]) if row else DEFAULT_WARN_PCT
    if limit <= 0:
        return {"tenant_id": tenant_id, "skipped": "no_limit"}
    spend = float(
        conn.execute(
            "SELECT COALESCE(SUM(cost_usd), 0) AS total FROM usage_records WHERE tenant_id = ? AND created_at >= ? AND is_actual = ?",
            (tenant_id, month_start, True if conn.dialect == "postgresql" else 1),
        ).fetchone()["total"]
    )
    pct = (spend / limit) * 100.0
    report = {"tenant_id": tenant_id, "spend_usd": round(spend, 4), "limit_usd": limit, "pct": round(pct, 1), "warn_pct": warn_pct, "warned": 0}
    if pct < warn_pct:
        return report
    members = conn.execute("SELECT user_id FROM tenant_memberships WHERE tenant_id = ?", (tenant_id,)).fetchall()
    for m in members:
        uid = str(m["user_id"])
        existing = conn.execute(
            "SELECT id FROM notifications WHERE tenant_id = ? AND user_id = ? AND notification_type = 'budget_warning' AND CAST(payload AS TEXT) LIKE ?",
            (tenant_id, uid, f'%"period": "{period}"%'),
        ).fetchone()
        if existing:
            continue
        conn.execute(
            "INSERT INTO notifications (id, tenant_id, user_id, notification_type, title, body, payload, read_at, created_at) VALUES (?, ?, ?, 'budget_warning', ?, ?, ?, NULL, ?)",
            (
                uuid4().hex,
                tenant_id,
                uid,
                "Budget warning",
                f"This month's usage is at {pct:.0f}% of the ${limit:.2f} monthly budget (${spend:.2f} used).",
                json.dumps({"period": period, "pct": round(pct, 1), "spend_usd": round(spend, 4), "limit_usd": limit}),
                now.isoformat().replace("+00:00", "Z"),
            ),
        )
        report["warned"] += 1
    return report


def run_budget_warnings(*, now: datetime | None = None) -> dict[str, int]:
    """One pass over all tenants. usage_records is tenant-scoped (FORCE-RLS on PG), so scan per tenant."""
    from app.db import db_session

    stats = {"tenants": 0, "warned": 0, "over_threshold": 0}
    with db_session() as conn:
        tenant_ids = [str(r["id"]) for r in conn.execute("SELECT id FROM tenants").fetchall()]
    for tid in tenant_ids:
        with db_session(tenant_id=tid) as conn:
            report = check_tenant_budget(conn, tid, now=now)
        stats["tenants"] += 1
        if report.get("pct", 0) >= report.get("warn_pct", DEFAULT_WARN_PCT):
            stats["over_threshold"] += 1
        stats["warned"] += int(report.get("warned", 0))
    return stats
