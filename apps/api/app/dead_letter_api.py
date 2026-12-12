"""S33: read-only dead-letter view for tasks that exhausted retries.

The worker pushes a DLQ entry (Redis list ai:dlq:{tenant}:tasks) whenever a
task fails for the last time (max attempts reached, execution error, or a
stale lock that could not be recovered). This module exposes that queue to
the tenant so failed work is visible instead of vanishing. Read-only on
purpose: re-running a dead task goes through the existing POST
/tasks/{id}/retry endpoint.
"""
from __future__ import annotations

from fastapi import Depends, FastAPI, Query, Request

from app.deps import TenantContext, require_perm
from app.envelope import ok_response

MAX_LIMIT = 200


def register_dead_letter(app: FastAPI) -> None:
    @app.get("/api/v1/dead-letter/tasks", summary="List dead-lettered tasks (read-only; distinct path because /tasks/{task_id} is registered first)", tags=["Tasks"])
    def list_dead_letter(
        request: Request,
        limit: int = Query(default=50, ge=1, le=MAX_LIMIT),
        ctx: TenantContext = Depends(require_perm("task:read")),
    ):
        # Imported lazily so the API still boots when the worker package is absent.
        try:
            from worker.queue import RedisTaskQueue
        except ImportError:
            RedisTaskQueue = None  # type: ignore[assignment]
        items = None
        if RedisTaskQueue is not None:
            items = RedisTaskQueue().list_dlq(tenant_id=ctx.tenant_id, limit=limit)
        if items is None:
            # Queue backend unreachable: say so explicitly rather than faking an empty list.
            return ok_response(request, {"items": [], "dlq_available": False})
        return ok_response(request, {"items": items, "dlq_available": True})
