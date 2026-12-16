"""System group: public analytics config, health probes, platform status, registered tools.

Extracted from main.py (main.py split, slice 20). Handlers are private; register_system()
attaches them to the app. Dependencies come from app.* and providers modules, never from
main (circular import).
"""
from __future__ import annotations

from app.envutil import env_float

import asyncio
import os
import time
from concurrent.futures import ThreadPoolExecutor

from fastapi import Depends, Request

from app.analytics import posthog_host, project_token
from app.db import db_session
from app.deps import require_perm
from app.envelope import error_response, ok_response
from app.lockdown import lockdown_enabled
from app.readiness import llm_key_present, worker_heartbeat_age_seconds
from domain import TenantContext
from providers.tool_gateway import ProductionToolGateway

import logging

logger = logging.getLogger("a30.api")


def register_system(app) -> None:
    app.get("/api/v1/analytics/config", summary="Public browser analytics configuration", tags=["Analytics"])(_public_analytics_config)
    app.get("/api/v1/livez", summary="Kubernetes/Docker liveness probe", tags=["Health"])(_health_live)
    app.get("/api/v1/health/live", summary="Liveness check", tags=["Health"])(_health_live)
    app.get("/api/v1/public/status", summary="Public platform status (freeze notice)", tags=["Health"])(_public_status)
    app.get("/api/v1/readyz", summary="Kubernetes/Docker readiness probe", tags=["Health"])(_health_ready)
    app.get("/api/v1/health/ready", summary="Readiness check", tags=["Health"])(_health_ready)
    app.get("/api/v1/tools", summary="List registered tools and JSON schemas", tags=["Tools"])(_list_registered_tools)


def _public_analytics_config(request: Request):
    # The PostHog project token is a public ingestion key intended for browser SDKs.
    return ok_response(
        request,
        {"enabled": bool(project_token), "project_token": project_token or None, "host": posthog_host},
    )


def _health_live(request: Request):
    return ok_response(request, {"status": "alive"})


def _public_status(request: Request):
    """Unauthenticated, no secrets: lets the site show the closed-for-development notice."""
    return ok_response(request, {"frozen": bool(lockdown_enabled())})


# Health checks run on their own small executor: the default request threadpool (40 threads)
# can be fully busy with slow voice/LLM calls, and a starved /readyz makes Render restart the
# instance (seen 2026-12-03: two restarts under TTS load).
_HEALTH_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="readyz")


async def _health_ready(request: Request):
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(_HEALTH_EXECUTOR, _readiness_check, request)


_READYZ_DB_OK_AT = 0.0
_READYZ_DB_CACHE_SECONDS = env_float("READYZ_DB_CACHE_SECONDS", 30)


def _readiness_check(request: Request):
    global _READYZ_DB_OK_AT
    try:
        # Direct (non-pooled) connection: readiness must fail fast when the DB is
        # down instead of waiting on the pool's checkout timeout. A successful ping is
        # cached briefly so frequent platform probes do not keep a free-tier database awake.
        if time.monotonic() - _READYZ_DB_OK_AT >= _READYZ_DB_CACHE_SECONDS or _READYZ_DB_OK_AT == 0.0:
            with db_session(pooled=False) as conn:
                conn.execute("SELECT 1").fetchone()
            _READYZ_DB_OK_AT = time.monotonic()
        hb_age = worker_heartbeat_age_seconds()
        llm_ok = llm_key_present()
        return ok_response(
            request,
            {
                "status": "ready",
                "db": "ok",
                "worker_heartbeat_age_seconds": hb_age,
                "llm_key_present": llm_ok,
                # Informational: a missing worker or LLM key never fails readiness.
                "degraded": [name for name, bad in (("worker", hb_age is None), ("llm", not llm_ok)) if bad],
            },
        )
    except Exception as exc:
        # Class name only: connection errors can embed the DSN.
        logger.warning("readiness check failed: %s", type(exc).__name__)
        return error_response(request, status_code=503, code="SERVICE_UNAVAILABLE", message="Database is not ready")


def _list_registered_tools(request: Request, ctx: TenantContext = Depends(require_perm("agent:read"))):
    return ok_response(request, {"items": ProductionToolGateway().list_tools()})
