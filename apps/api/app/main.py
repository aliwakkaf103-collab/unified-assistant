from __future__ import annotations

import base64
import json
import os
import re
import secrets
import sys
import logging
import threading
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException

# Ensure workspace packages are importable regardless of working directory
ROOT_DIR = Path(__file__).resolve().parents[3]
for pkg in ("apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    pkg_path = str(ROOT_DIR / pkg)
    if pkg_path not in sys.path:
        sys.path.insert(0, pkg_path)

from pydantic import BaseModel, Field

from app.auto_title import maybe_autotitle
from app.conv_search import EXPAND_PROMPT, parse_expansion, search_conversations
from app.conv_search import escape_like as _escape_like
from app.config import settings, validate_security_config
from app.email import is_email_configured, send_password_reset_email  # noqa: F401  (import names kept patchable for tests)
from app.analytics import PosthogASGIMiddleware, posthog_client
from app.db import close_pools, db_session, init_db
from app.deps import ApiError, enforce_prometheus_access, get_current_context, require_chat_user_scope, require_perm, require_tier
from app.envelope import build_openapi_schema, error_response, get_request_id, ok_response, sanitize_request_id
from app.memory_pins import check_can_pin, is_pinned, parse_expiry
from app.helpers import (
    dump_model,
    is_past,
    enqueue_outbox_event,
    get_idempotency_record,
    hash_payload,
    iso_utc,
    iso_ts,
    parse_json_field,
    record_audit_event,
    save_idempotency_record,
    utc_after,
    utc_now,
)
from contracts import (
    AgentDefinitionApproveRequest,
    AgentDefinitionCreateRequest,
    AgentInstanceCreateRequest,
    AgentInstanceStopRequest,
    ApprovalDecisionRequest,
    BudgetUpdateRequest,
    ConversationCreateRequest,
    VoiceTranscribeRequest,
    VoiceTtsRequest,
    ChatAttachmentUploadRequest,
    DeviceEnrollRequest,
    DocumentCreateRequest,
    DocumentUploadRequest,
    MemoryApproveRequest,
    MemoryItemCreateRequest,
    MemoryItemUpdateRequest,
    MessageCreateRequest,
    PlanExecuteRequest,
    ProjectCreateRequest,
    ProjectUpdateRequest,
    ContactCreateRequest,
    ContactUpdateRequest,
    TaskCancelRequest,
    TaskCreateRequest,
)
from app.observability import extract_trace_id, log_event, metrics
from app.security_headers_mw import SecurityHeadersMiddleware
from app.session_hint_mw import register_session_hint
from app.session_state_api import register_session_state
from app.support_api import register_support_contact
from app.member_roles_api import register_member_roles
from app.conversations_api import register_conversations
from app.skills_api import register_skills
from app.integrations_api import register_integrations
from app.soc_api import register_soc
from app.auth_api import register_auth, _clear_auth_cookies, _set_auth_cookies
from app.system_api import register_system
from app.audit_api import register_audit
from app.knowledge_api import register_knowledge
from app.control_api import register_control
from app.admin_api import register_admin
from app.agents_api import register_agents
from app.tasks_api import register_tasks
from app.memory_api import register_memory
from app.documents_api import register_documents
from app.projects_api import register_projects
from app.chat_api import _CHAT_IMAGE_MAX_PER_MESSAGE, register_chat_media
from app.contacts_api import register_contacts
from app.notifications_api import register_notifications
from app.approvals_api import register_approvals
from app.devices_api import register_devices
from app.budgets_api import register_budgets
from app.monitors_api import register_monitors
from app.telegram_channel import register_telegram
from app.metrics_api import register_metrics
from app.usage_api import register_usage
from app.body_size_mw import BodySizeLimitMiddleware
from app.services.transactional_mail import deliver_welcome_task as _deliver_welcome
from app.services.transactional_mail import record_mail_delivery as _record_mail_delivery
from app.client_ip import client_ip as client_ip_of, user_key as request_user_key
from app.route_limits import check_route_limit
from app.rate_limit import (
    api_rate_limiter,
    auth_rate_limiter,
)
from app.usage_purpose import flush_usage, purpose_of, start_buffer, tracked_generate
from app.skill_foundry_api import register as register_skill_foundry
from app.services.budget import check_budget_before_execution, get_or_create_budget, get_spend_summary
from app.services.knowledge import recall_memories
from app.services.memory_curation import _apply_auto_curation, _coerce_embedding, _load_active_memory_items, auto_curate_enabled, decide_candidate
from app.services.memory_export import export_memory

logger = logging.getLogger("a30.api")
from app.log_redaction import install_access_log_redaction  # noqa: E402

install_access_log_redaction()
from app.skill_versions import register as register_skill_versions
from app.notification_prefs import register_notification_prefs
from app.quiet_hours import annotate_silenced, register_quiet_hours
from app.backup_status import register_backup_status
from app.notification_relevance import register_notification_relevance
from app.contacts_tags import register_contact_tags
from app.memory_versions import register_memory_versions
from app.task_templates import register_task_templates
from app.sessions_api import register_sessions
from app.dead_letter_api import register_dead_letter
from app.quota_api import register_quota_handler
from app.task_collab_api import register_task_collab
from app.user_prefs_api import register_user_prefs
from app.memory_bulk_api import register_memory_bulk
from app.digest_api import register_digest
from app.cost_forecast import register_cost_forecast
from app.opportunity_score import register_opportunity_score
from app.soc_playbooks import register_soc_playbooks
from app.agent_definition_ops import register_agent_definition_ops
from app.agent_registry import check_evaluation_gate, register_agent_registry
from app.conversation_pins import register_conversation_pins
from app.services.conversation_retention import register_conversation_retention
from app.share_summary import register_share_summary
from app.memory_import import register_memory_import
from app.audit_export import register_audit_export
from app.documents_tags import register_document_tags
from app.wave8_routes import register_wave8
from worker.agents import AGENT_CATALOG
from app.services.agent_presets import PresetCloneRequest, list_presets, preset_default_name, preset_definition_fields
from app.services.plan_subtasks import create_subtasks_from_plan
from app.services.planner import build_execution_plan
from app.services.task_tree import register_task_tree_routes
from app.services.task_review import register_task_review_routes
from app.services.plan_gate import create_gate as create_plan_gate, register_plan_gate_routes
from providers.embeddings import EmbeddingProviderError, cosine_similarity, get_embedding_provider
from providers.llm import LLMMessage
from providers.router import ModelRouter
from worker.documents import DocumentSecurityError, process_document_bytes, sanitize_upload_filename, validate_uploaded_bytes
from domain import AgentState, AutonomyLevel, TaskStatus, TenantContext, validate_agent_transition, validate_task_transition
from domain.intent import parse_intent
from policies import contains_secret

@asynccontextmanager
async def lifespan(_: FastAPI):
    validate_security_config()
    init_db()
    from app import embedded_worker

    embedded_worker.start()
    try:
        yield
    finally:
        embedded_worker.stop()
        close_pools()
        if posthog_client is not None:
            try:
                posthog_client.flush()
            except Exception:
                log_event("posthog.flush_failed")

from fastapi.responses import PlainTextResponse

# Interactive docs and the schema are off in production (reduces the public surface);
# the same schema is in the repo as openapi.yaml. APP_ENV=development/test keep them on.
_DOCS_ON = os.getenv("APP_ENV", settings.app_env).lower() != "production"
app = FastAPI(
    title="A30 AI Executive API",
    version="2.0.0",
    openapi_url="/api/v1/openapi.json" if _DOCS_ON else None,
    docs_url="/api/v1/docs" if _DOCS_ON else None,
    redoc_url=None,
    lifespan=lifespan,
)
app.openapi = lambda: build_openapi_schema(app)  # type: ignore[method-assign]
register_task_tree_routes(app)
register_task_review_routes(app)
register_plan_gate_routes(app)
register_skill_foundry(app)

if posthog_client is not None and PosthogASGIMiddleware is not None:
    app.add_middleware(PosthogASGIMiddleware, client=posthog_client)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "X-CSRF-Token",
        "X-Request-ID",
        "X-Correlation-ID",
        "X-Trace-ID",
        "Idempotency-Key",
        "X-POSTHOG-DISTINCT-ID",
        "X-POSTHOG-SESSION-ID",
    ],
)

@app.middleware("http")
async def maintenance_mode_middleware(request: Request, call_next):
    maintenance_enabled = os.getenv("A30_MAINTENANCE_MODE", "false").lower() in {"1", "true", "yes"}
    health_paths = {
        "/api/v1/livez", "/api/v1/readyz",
        "/api/v1/health/live", "/api/v1/health/ready",
    }
    if maintenance_enabled and request.method != "OPTIONS" and request.url.path not in health_paths:
        return error_response(
            request,
            status_code=503,
            code="MAINTENANCE_MODE",
            message="The service is temporarily unavailable for a scheduled database migration",
        )
    return await call_next(request)

@app.middleware("http")
async def request_context_middleware(request: Request, call_next):
    request_id = sanitize_request_id(request.headers.get("X-Request-ID")) or str(uuid4())
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response

@app.exception_handler(ApiError)
async def api_error_handler(request: Request, exc: ApiError):
    resp = error_response(request, status_code=exc.status_code, code=exc.code, message=exc.message, details=exc.details)
    if exc.status_code == 429 and "Retry-After" not in resp.headers:
        # Several limiters raise ApiError (reset confirm, email-code verify, pairing); clients need the header too.
        import re as _re

        hinted = exc.details.get("retry_after_seconds") if isinstance(exc.details, dict) else None
        found = _re.search(r"(\d+)\s*(?:s\b|seconds)", exc.message)
        secs = int(hinted) if isinstance(hinted, (int, float)) and hinted > 0 else (int(found.group(1)) if found else 60)
        resp.headers["Retry-After"] = str(max(1, secs))
    return resp

@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    safe_errors = [{"loc": e.get("loc"), "msg": e.get("msg"), "type": e.get("type")} for e in exc.errors()]
    return error_response(
        request,
        status_code=422,
        code="VALIDATION_ERROR",
        message="Invalid request payload or parameters",
        details=safe_errors,
    )

@app.exception_handler(StarletteHTTPException)
async def http_error_handler(request: Request, exc: StarletteHTTPException):
    # S28: every status a route or Starlette can raise maps to a stable machine code, never the generic HTTP_ERROR for common cases.
    code_map = {
        400: "BAD_REQUEST", 401: "UNAUTHENTICATED", 403: "POLICY_DENIED", 404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED",
        408: "REQUEST_TIMEOUT", 409: "CONFLICT", 410: "GONE", 413: "REQUEST_TOO_LARGE", 415: "UNSUPPORTED_MEDIA_TYPE",
        422: "VALIDATION_ERROR", 429: "RATE_LIMITED", 500: "INTERNAL_ERROR", 502: "UPSTREAM_ERROR",
        503: "SERVICE_UNAVAILABLE", 504: "UPSTREAM_TIMEOUT",
    }
    resp = error_response(
        request,
        status_code=exc.status_code,
        code=code_map.get(exc.status_code, "HTTP_ERROR"),
        message=str(exc.detail) if isinstance(exc.detail, str) else "Request error",
    )
    for k, v in (getattr(exc, "headers", None) or {}).items():  # keep Retry-After / WWW-Authenticate set by the raiser
        resp.headers[k] = v
    return resp

@app.exception_handler(EmbeddingProviderError)
async def embedding_error_handler(request: Request, exc: EmbeddingProviderError):
    # A failed embedding call is an upstream problem, not an internal bug: say so, without
    # leaking URLs, keys or provider bodies (the message is already scrubbed at the source).
    return error_response(request, status_code=502, code="UPSTREAM_ERROR", message=f"Embedding service error: {exc}")

@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception):
    # Previously swallowed silently: a 500 left no trace in the logs at all.
    # Structured line with request id, route, exception class, redacted message
    # and the innermost frame; never the request body or headers.
    try:
        import traceback

        from app.log_redaction import redact_text

        tb = traceback.extract_tb(exc.__traceback__)
        where = f"{Path(tb[-1].filename).name}:{tb[-1].lineno} in {tb[-1].name}" if tb else None
        log_event(
            "http.unhandled_exception",
            request_id=getattr(request.state, "request_id", None),
            method=request.method,
            path=request.url.path,
            error_type=type(exc).__name__,
            error=redact_text(str(exc))[:500],
            where=where,
        )
    except Exception:  # pragma: no cover - logging must never mask the 500 response
        pass
    # This handler runs outside the request-id middleware, so set the header here too.
    resp = error_response(request, status_code=500, code="INTERNAL_ERROR", message="An unexpected error occurred")
    resp.headers["X-Request-ID"] = get_request_id(request)
    return resp

@app.middleware("http")
async def rate_limit_and_trace_middleware(request: Request, call_next):
    trace_id = extract_trace_id(request.headers.get("traceparent"))
    metrics.inc("http_requests_total")
    client_ip = client_ip_of(request)

    if request.url.path in ("/api/v1/auth/session", "/api/v1/auth/register", "/api/v1/auth/password-reset/request", "/api/v1/auth/password-reset/confirm") and request.method == "POST":
        allowed, retry_after = auth_rate_limiter.allow(f"auth:{client_ip}")
        if not allowed:
            metrics.inc("auth_rate_limited_total")
            resp = error_response(request, status_code=429, code="RATE_LIMITED", message="Too many authentication attempts")
            resp.headers["Retry-After"] = str(retry_after)
            return resp
    elif settings.app_env in ("staging", "production") and not request.url.path.startswith(("/livez", "/readyz", "/api/v1/livez", "/api/v1/readyz", "/api/v1/health")):
        allowed, retry_after = api_rate_limiter.allow(f"api:{client_ip}")
        if not allowed:
            metrics.inc("api_rate_limited_total")
            resp = error_response(request, status_code=429, code="RATE_LIMITED", message="Rate limit exceeded")
            resp.headers["Retry-After"] = str(retry_after)
            return resp

    if settings.app_env in ("staging", "production"):
        route_ok, route_retry, route_name = check_route_limit(request.method, request.url.path, client_ip, request_user_key(request))
        if not route_ok:
            metrics.inc("route_rate_limited_total")
            resp = error_response(request, status_code=429, code="RATE_LIMITED", message="Too many requests for this action", details={"route": route_name})
            resp.headers["Retry-After"] = str(route_retry)
            return resp

    response = await call_next(request)
    if request.method == "POST" and response.status_code < 300 and request.url.path.startswith("/api/v1/tasks"):
        from app import embedded_worker

        embedded_worker.poke()  # no-op unless the embedded worker is running
    if response.status_code >= 500:
        metrics.inc("http_5xx_total")
    response.headers["X-Trace-Id"] = trace_id
    return response

# S10: added after the @app.middleware stack so it is outermost and covers short-circuit responses (429, maintenance).
app.add_middleware(BodySizeLimitMiddleware)  # S20: 413 on oversized bodies (inside security headers, outside the rest)
app.add_middleware(SecurityHeadersMiddleware)
register_session_hint(app)  # W12: JS-readable a30_session_hint mirrors ai_access_token set/clear
register_session_state(app)  # W12: always-200 session probe for cross-origin boots without stored tokens
register_support_contact(app)  # P17: support email/WhatsApp from env, owner session only

# ============================================================
# Projects
# ============================================================

from app.device_pairing import router as device_pairing_router  # noqa: E402  (op 12)
from app.device_command_policy import router as device_command_policy_router  # noqa: E402  (ops 13/14)

app.router.routes.extend(device_pairing_router.routes)  # same routes on any FastAPI version
app.router.routes.extend(device_command_policy_router.routes)
from app.phone_nl import router as phone_nl_router  # noqa: E402  (plain-language phone control)

app.router.routes.extend(phone_nl_router.routes)

register_skill_versions(app)
register_notification_prefs(app)
register_quiet_hours(app)
register_backup_status(app)
register_notification_relevance(app)
register_contact_tags(app)
register_memory_versions(app)
register_task_templates(app)
register_sessions(app, clear_cookies=_clear_auth_cookies, set_cookies=_set_auth_cookies)
register_dead_letter(app)
register_quota_handler(app)
from app.db_errors import register_db_error_handlers

register_db_error_handlers(app)
register_task_collab(app)
register_user_prefs(app)
register_memory_bulk(app)
register_digest(app)
register_cost_forecast(app)
register_opportunity_score(app)
register_soc_playbooks(app)
register_agent_definition_ops(app)
register_agent_registry(app)
register_conversation_pins(app, require_perm=require_perm, ok_response=ok_response, record_audit_event=record_audit_event)
register_conversation_retention(app, require_tier=require_tier, ok_response=ok_response)
register_share_summary(app, require_perm=require_perm, ok_response=ok_response)
register_memory_import(app, require_perm=require_perm, ok_response=ok_response)
register_audit_export(app, require_tier=require_tier)
register_document_tags(app)
register_wave8(app)

register_conversations(app)
register_skills(app)
register_integrations(app)
register_soc(app)
register_admin(app)
register_auth(app)
register_system(app)
register_audit(app)
register_knowledge(app)
register_control(app)
register_agents(app)
register_tasks(app)
register_memory(app)
register_documents(app)
register_projects(app)
register_chat_media(app)
register_contacts(app)
register_notifications(app)
register_approvals(app)
register_devices(app)
register_budgets(app)
register_monitors(app)
register_telegram(app)
register_metrics(app)
register_usage(app)
register_member_roles(app)  # S08: platform-owner membership role changes with instant revocation

if _web_dist := os.getenv("UNIFIED_WEB_DIST", "").strip():
    from app.web_bundle import mount_web_bundle

    mount_web_bundle(app, Path(_web_dist))
