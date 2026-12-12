"""Budget routes: GET/PUT /api/v1/budgets.

Extracted from main.py 2026-12-06 (route-group split, audit item 8). Handlers
unchanged; deps come from the shared modules, not from main.
"""

from __future__ import annotations

from fastapi import Depends, Request

from app.db import db_session
from app.deps import TenantContext, require_perm
from app.envelope import ok_response
from app.helpers import record_audit_event, utc_now
from app.services.budget import get_or_create_budget, get_spend_summary
from contracts import BudgetUpdateRequest


def register_budgets(app) -> None:
    app.get("/api/v1/budgets", summary="Get tenant budget limits and current actual spend", tags=["Usage"])(
        _get_tenant_budget
    )
    app.put("/api/v1/budgets", summary="Update tenant daily and monthly budget limits", tags=["Usage"])(
        _update_tenant_budget
    )


def _get_tenant_budget(request: Request, ctx: TenantContext = Depends(require_perm("usage:read"))):
    with db_session(tenant_id=ctx.tenant_id) as conn:
        budget = get_or_create_budget(conn, ctx.tenant_id)
        spend = get_spend_summary(conn, ctx.tenant_id)
    return ok_response(request, {**budget, **spend})


def _update_tenant_budget(
    request: Request,
    body: BudgetUpdateRequest,
    ctx: TenantContext = Depends(require_perm("budget:write")),
):
    now = utc_now()
    with db_session(tenant_id=ctx.tenant_id) as conn:
        get_or_create_budget(conn, ctx.tenant_id)
        conn.execute(
            """
            UPDATE tenant_budgets
            SET daily_limit_usd = ?, monthly_limit_usd = ?, warn_threshold_pct = ?, critical_threshold_pct = ?, updated_at = ?
            WHERE tenant_id = ?
            """,
            (body.daily_limit_usd, body.monthly_limit_usd, body.warn_threshold_pct, body.critical_threshold_pct, now, ctx.tenant_id),
        )
        record_audit_event(
            conn,
            tenant_id=ctx.tenant_id,
            actor_type="user",
            actor_id=ctx.user_id,
            action="budget.updated",
            resource_type="tenant_budget",
            resource_id=ctx.tenant_id,
            outcome="success",
            correlation_id=ctx.correlation_id,
            trace_id=ctx.trace_id,
        )
        budget = get_or_create_budget(conn, ctx.tenant_id)
    return ok_response(request, budget)
