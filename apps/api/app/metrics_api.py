"""Metrics routes: /api/v1/metrics and /api/v1/metrics/prometheus.

Extracted from main.py 2026-12-06 (route-group split, audit item 8). Handlers
unchanged; deps come from the shared modules, not from main.
"""

from __future__ import annotations

from fastapi import Depends, Request
from fastapi.responses import PlainTextResponse

from app.deps import TenantContext, enforce_prometheus_access, require_perm
from app.envelope import ok_response
from app.observability import metrics


def register_metrics(app) -> None:
    app.get("/api/v1/metrics", summary="Get runtime orchestration metrics", tags=["Observability"])(
        _get_runtime_metrics
    )
    app.get("/api/v1/metrics/prometheus", summary="Prometheus text exposition metrics", tags=["Observability"])(
        _get_prometheus_metrics
    )


def _get_runtime_metrics(request: Request, ctx: TenantContext = Depends(require_perm("usage:read"))):
    return ok_response(request, {"counters": metrics.snapshot()})


def _get_prometheus_metrics(request: Request):
    # Closed by default (session with usage:read); A30_PROMETHEUS_PUBLIC=1 opens it for an internal scraper.
    enforce_prometheus_access(request)
    return PlainTextResponse(metrics.to_prometheus_text(), media_type="text/plain; version=0.0.4")
