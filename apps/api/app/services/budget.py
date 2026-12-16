from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from app.db import DBConnection
from app.helpers import record_audit_event, utc_now
from app.observability import log_event, metrics


class BudgetExceededError(RuntimeError):
    pass


def get_or_create_budget(conn: DBConnection, tenant_id: str) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM tenant_budgets WHERE tenant_id = ?", (tenant_id,)).fetchone()
    if row:
        out = dict(row)
        # psycopg returns uuid columns as UUID objects; the create path below
        # returns plain strings, so normalize for a consistent contract.
        for key in ("id", "tenant_id"):
            if key in out and out[key] is not None:
                out[key] = str(out[key])
        return out
    bid = str(uuid4())
    now = utc_now()
    conn.execute(
        """
        INSERT INTO tenant_budgets (id, tenant_id, daily_limit_usd, monthly_limit_usd, warn_threshold_pct, critical_threshold_pct, updated_at)
        VALUES (?, ?, 10.0, 200.0, 70, 90, ?)
        """,
        (bid, tenant_id, now),
    )
    return {
        "id": bid,
        "tenant_id": tenant_id,
        "daily_limit_usd": 10.0,
        "monthly_limit_usd": 200.0,
        "warn_threshold_pct": 70,
        "critical_threshold_pct": 90,
        "updated_at": now,
    }


def get_spend_summary(conn: DBConnection, tenant_id: str) -> dict[str, float]:
    now = datetime.now(timezone.utc)
    day_prefix = now.strftime("%Y-%m-%d")
    month_prefix = now.strftime("%Y-%m")

    rows = conn.execute(
        "SELECT cost_usd, created_at FROM usage_records WHERE tenant_id = ? AND is_actual = ?",
        (tenant_id, True if conn.dialect == "postgresql" else 1),
    ).fetchall()

    daily = 0.0
    monthly = 0.0
    for r in rows:
        ts = str(r["created_at"])
        cost = float(r["cost_usd"])
        if ts.startswith(month_prefix):
            monthly += cost
        if ts.startswith(day_prefix):
            daily += cost
    return {"daily_spend_usd": round(daily, 6), "monthly_spend_usd": round(monthly, 6)}


# Reservations hold estimated spend between task creation and real usage so two
# concurrent task creations cannot both pass the read-then-check limit test.
RESERVATION_TTL = timedelta(hours=24)


def _lock_budget_row(conn: DBConnection, tenant_id: str) -> None:
    """Serialize check-and-reserve per tenant. PostgreSQL takes a row lock on the
    tenant_budgets row; SQLite serializes writes on the connection instead."""
    get_or_create_budget(conn, tenant_id)
    if conn.dialect == "postgresql":
        conn.execute("SELECT id FROM tenant_budgets WHERE tenant_id = ? FOR UPDATE", (tenant_id,)).fetchone()


def _sweep_expired_reservations(conn: DBConnection, tenant_id: str) -> None:
    cutoff = (datetime.now(timezone.utc) - RESERVATION_TTL).isoformat().replace("+00:00", "Z")
    conn.execute(
        "UPDATE tenant_budget_reservations SET status = 'released', settled_at = ? "
        "WHERE tenant_id = ? AND status = 'reserved' AND created_at < ?",
        (utc_now(), tenant_id, cutoff),
    )


def _reserved_sum(conn: DBConnection, tenant_id: str) -> float:
    _sweep_expired_reservations(conn, tenant_id)
    row = conn.execute(
        "SELECT COALESCE(SUM(amount_usd), 0) AS total FROM tenant_budget_reservations "
        "WHERE tenant_id = ? AND status = 'reserved'",
        (tenant_id,),
    ).fetchone()
    return float(row["total"] if row else 0) or 0.0


def reserve_budget(conn: DBConnection, *, tenant_id: str, task_id: str | None, amount_usd: float) -> str:
    """Atomically check the limits and hold estimated spend for a task.

    The limit check and the reservation insert run under the tenant budget row
    lock, so concurrent creators cannot both pass against the same headroom.
    """
    if amount_usd <= 0:
        amount_usd = 0.0
    _lock_budget_row(conn, tenant_id)
    budget = get_or_create_budget(conn, tenant_id)
    spend = get_spend_summary(conn, tenant_id)
    reserved = _reserved_sum(conn, tenant_id)
    daily_limit = float(budget["daily_limit_usd"])
    monthly_limit = float(budget["monthly_limit_usd"])
    if spend["daily_spend_usd"] + reserved + amount_usd > daily_limit:
        metrics.inc("budget.daily_exceeded")
        raise BudgetExceededError(f"Daily budget limit (${daily_limit:.2f}) exceeded")
    if spend["monthly_spend_usd"] + reserved + amount_usd > monthly_limit:
        metrics.inc("budget.monthly_exceeded")
        raise BudgetExceededError(f"Monthly budget limit (${monthly_limit:.2f}) exceeded")
    rid = str(uuid4())
    conn.execute(
        "INSERT INTO tenant_budget_reservations (id, tenant_id, task_id, amount_usd, status, created_at) "
        "VALUES (?, ?, ?, ?, 'reserved', ?)",
        (rid, tenant_id, task_id, amount_usd, utc_now()),
    )
    metrics.inc("budget.reserved")
    return rid


def settle_reservations_for_task(conn: DBConnection, *, tenant_id: str, task_id: str | None) -> int:
    """Mark a task's open reservations settled once real usage is recorded."""
    if not task_id:
        return 0
    res = conn.execute(
        "UPDATE tenant_budget_reservations SET status = 'settled', settled_at = ? "
        "WHERE tenant_id = ? AND task_id = ? AND status = 'reserved'",
        (utc_now(), tenant_id, task_id),
    )
    return int(res.rowcount or 0)


def release_reservations_for_task(conn: DBConnection, *, tenant_id: str, task_id: str | None) -> int:
    """Release a task's open reservations when the task is cancelled."""
    if not task_id:
        return 0
    res = conn.execute(
        "UPDATE tenant_budget_reservations SET status = 'released', settled_at = ? "
        "WHERE tenant_id = ? AND task_id = ? AND status = 'reserved'",
        (utc_now(), tenant_id, task_id),
    )
    return int(res.rowcount or 0)


def check_budget_before_execution(conn: DBConnection, *, tenant_id: str, estimated_cost_usd: float = 0.0) -> dict[str, Any]:
    budget = get_or_create_budget(conn, tenant_id)
    spend = get_spend_summary(conn, tenant_id)
    reserved = _reserved_sum(conn, tenant_id)
    daily_limit = float(budget["daily_limit_usd"])
    monthly_limit = float(budget["monthly_limit_usd"])

    if spend["daily_spend_usd"] + reserved + estimated_cost_usd > daily_limit:
        metrics.inc("budget.daily_exceeded")
        raise BudgetExceededError(f"Daily budget limit (${daily_limit:.2f}) exceeded")
    if spend["monthly_spend_usd"] + reserved + estimated_cost_usd > monthly_limit:
        metrics.inc("budget.monthly_exceeded")
        raise BudgetExceededError(f"Monthly budget limit (${monthly_limit:.2f}) exceeded")

    daily_pct = (spend["daily_spend_usd"] / daily_limit) * 100.0 if daily_limit > 0 else 0.0
    monthly_pct = (spend["monthly_spend_usd"] / monthly_limit) * 100.0 if monthly_limit > 0 else 0.0
    max_pct = max(daily_pct, monthly_pct)

    alert = None
    if max_pct >= float(budget["critical_threshold_pct"]):
        alert = "critical"
    elif max_pct >= float(budget["warn_threshold_pct"]):
        alert = "warning"

    if alert:
        log_event("budget.threshold_alert", tenant_id=tenant_id, level=alert, usage_pct=round(max_pct, 2))
        metrics.inc(f"budget.alert_{alert}")

    return {
        **spend,
        "daily_limit_usd": daily_limit,
        "monthly_limit_usd": monthly_limit,
        "remaining_daily_usd": round(max(0.0, daily_limit - spend["daily_spend_usd"]), 6),
        "remaining_monthly_usd": round(max(0.0, monthly_limit - spend["monthly_spend_usd"]), 6),
        "alert": alert,
    }


def record_actual_usage(
    conn: DBConnection,
    *,
    tenant_id: str,
    user_id: str | None,
    project_id: str | None,
    task_id: str | None,
    agent_key: str,
    provider: str,
    model: str,
    tokens_in: int,
    tokens_out: int,
    cost_usd: float,
    is_actual: bool = True,
) -> str:
    rec_id = str(uuid4())
    now = utc_now()
    actual_val = is_actual if conn.dialect == "postgresql" else int(is_actual)
    conn.execute(
        """
        INSERT INTO usage_records
            (id, tenant_id, user_id, project_id, task_id, agent_key, provider, model, tokens_in, tokens_out, cost_usd, is_actual, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (rec_id, tenant_id, user_id, project_id, task_id, agent_key, provider, model, tokens_in, tokens_out, cost_usd, actual_val, now),
    )
    record_audit_event(
        conn,
        tenant_id=tenant_id,
        actor_type="system",
        actor_id=user_id,
        action="usage.recorded",
        resource_type="usage_record",
        resource_id=rec_id,
        outcome="success",
        metadata={"provider": provider, "model": model, "tokens_in": tokens_in, "tokens_out": tokens_out, "cost_usd": cost_usd, "is_actual": is_actual},
    )
    settle_reservations_for_task(conn, tenant_id=tenant_id, task_id=task_id)
    metrics.inc("usage.tokens_in", tokens_in)
    metrics.inc("usage.tokens_out", tokens_out)
    return rec_id
