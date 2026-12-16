# API application entrypoint (`apps/api/app/main.py`)

The FastAPI application module: app construction, the lifespan hook, the
middleware stack, the global exception handlers, and every route that is
declared inline instead of in a feature module. One file, 5864 lines.
Verified against main `0ac4617a` ("docs: align citations summary with route
and add per-screen endpoint map", 2026-12-05).

## What it does

`main.py` builds the single `app = FastAPI(...)` object
(`apps/api/app/main.py:242`) that uvicorn serves. Interactive docs and the
schema are only mounted outside production: `APP_ENV=production` sets
`openapi_url`, `docs_url` and `redoc_url` to `None` (`main.py:239-249`); the
same schema ships in the repo as `openapi.yaml`. `app.openapi` is replaced
with `build_openapi_schema(app)` (`main.py:250`).

The lifespan hook (`main.py:223`) runs `validate_security_config()` and
`init_db()` at startup, and on shutdown closes the DB pools (`close_pools()`)
and flushes the PostHog client when configured.

## Middleware stack

Starlette wraps later registrations around earlier ones, so the outermost
middleware is the one added last. Registration order in the file:

| Registration (in file order) | What it does |
|---|---|
| `PosthogASGIMiddleware` (`main.py:257`) | Analytics capture; only added when a PostHog client is configured. |
| `CORSMiddleware` (`main.py:259-277`) | Origins from `settings.cors_origins_list`, credentials allowed, methods GET/POST/PUT/PATCH/DELETE/OPTIONS, and a fixed allow-header list (Authorization, Content-Type, X-CSRF-Token, X-Request-ID, X-Correlation-ID, X-Trace-ID, Idempotency-Key, X-POSTHOG-DISTINCT-ID, X-POSTHOG-SESSION-ID). |
| `maintenance_mode_middleware` (`main.py:279`) | When `A30_MAINTENANCE_MODE` is set, every non-OPTIONS request outside `/api/v1/livez`, `/api/v1/readyz`, `/api/v1/health/live`, `/api/v1/health/ready` gets 503 `MAINTENANCE_MODE`. |
| `request_context_middleware` (`main.py:296`) | Sanitizes or generates `X-Request-ID`, stores it on `request.state.request_id`, echoes it on the response. |
| `rate_limit_and_trace_middleware` (`main.py:388`) | Extracts the W3C `traceparent` trace id, applies the auth/global/per-route rate limits (see [rate_limit.md](rate_limit.md) and [route_limits.md](route_limits.md)), counts `http_requests_total` and `http_5xx_total`, and sets `X-Trace-Id` on the response. |
| `BodySizeLimitMiddleware` (`main.py:426`) | S20: 413 on oversized bodies. |
| `SecurityHeadersMiddleware` (`main.py:427`) | S10: baseline security headers on every response, including the short-circuit 429/maintenance responses; see [security_headers_mw.md](security_headers_mw.md). |
| `SessionHintMiddleware` via `register_session_hint` (`main.py:428`) | W12: outermost middleware; mirrors the `ai_access_token` cookie into the JS-readable `a30_session_hint` cookie; see [session_hint_mw.md](session_hint_mw.md). |

## Exception handlers

All registered with `@app.exception_handler` (`main.py:304-386`):
`ApiError` renders the standard error envelope; `RequestValidationError`
returns 422 `VALIDATION_ERROR`; `StarletteHTTPException` maps framework
errors onto the envelope; `EmbeddingProviderError` returns 502; the catch-all
`Exception` handler logs and returns 500 `INTERNAL_ERROR` without leaking
details.

## Inline route groups

Routes declared directly in this file, in file order (each with the line of
its first decorator):

| Group | Lines (approx.) | Routes |
|---|---|---|
| Health and analytics config | 433-501 | `GET /api/v1/analytics/config`, `GET /api/v1/livez` + `/api/v1/health/live`, `GET /api/v1/public/status`, `GET /api/v1/readyz` + `/api/v1/health/ready` (readiness result cached per `READYZ_DB_CACHE_SECONDS`, `main.py:471`). |
| Auth | 575-1529 | Registration code + register (`main.py:575`, `main.py:630`), login `POST /auth/session` (`main.py:746`), email-code request/verify (`main.py:823`, `main.py:862`), Google sign-in start/callback/redirect/exchange (`main.py:943-1070`, built on [google_signin service](../services/google_signin.md)), session issue/refresh/logout (`main.py:1077`, `main.py:1186`, `main.py:1327`), password reset request/confirm (`main.py:1407`, `main.py:1458`). Cookie helpers `_set_auth_cookies` / `_clear_auth_cookies` at `main.py:503` / `main.py:535`. |
| `GET /api/v1/me` | 1530 | Current user profile and memberships. |
| Admin | 1566-1918 | Invite CRUD, account list/delete, platform health, email log and retry-failed, owner Gmail send. All gated by `require_tier("super_admin")` or the lockdown allowlist (`_require_owner_allowlist`, `main.py:1558`). |
| Contacts | 1939-2004 | List/create/update/delete. |
| Projects | 2028-2215 | CRUD with cursor pagination (`_encode_ts_cursor`, `main.py:2006`). |
| Agents | 2217-2545 | Definitions, presets, approval, instance launch/stop/list. |
| Tasks | 2547-2793 | Create/list/get/cancel/retry. |
| Conversations and chat | 2795-3905 | Conversation CRUD, search, read markers, export, messages, memory extraction (`_extract_memory_candidates`, `main.py:3458`), auto-curation (`_apply_auto_curation`, `main.py:3386`), transcribe/TTS/attachments. |
| Memory | 3907-4180 | Search/export/create/approve/update/delete, auto-curate. |
| Approvals | 4182-4364 | List and decision. |
| Devices | 4366-4409 | List and enroll. |
| Documents | 4410-4991 | List/get, upload (`main.py:4880`), delete with derived-data cascade. |
| Knowledge | 4993-5019 | Hybrid search. |
| Budgets and usage | 4576-4620, 5020-5060 | Usage records, usage series, budget get/put. |
| Tools and catalog | 5061-5073 | Registered tools, specialized agents catalog. |
| Skills | 4446-4535, 5074-5303 | Skill CRUD, activate, versions, test, publish, execute, runs. |
| OAuth integrations | 4508-4575, 5331-5630 | Integration CRUD plus the OAuth 2.0 + PKCE connect/callback/revoke flow. |
| SOC | 5632-5863 | Assets, events, rules, incidents, approval-gated responses (`propose_soc_response`, `main.py:5783`; `execute_soc_response`, `main.py:5821`). |
| Observability | 4809-4819 | `GET /api/v1/metrics` (session + `usage:read`) and `GET /api/v1/metrics/prometheus` (public while `A30_PROMETHEUS_PUBLIC` is unset/`1`). |

## Feature modules registered from this file

One-line `register_*` calls wire the modules that own their own routes;
each has (or is a candidate for) its own page under `docs/dev/api/` or
`docs/dev/services/`. In file order: `register_task_tree_routes`,
`register_task_review_routes`, `register_plan_gate_routes`,
`register_skill_foundry` (`main.py:251-254`), `register_session_state`,
`register_support_contact` (`main.py:429-430`), then the block at
`main.py:5304-5328` (skill versions, notification prefs/relevance, quiet
hours, backup status, contact tags, memory versions/bulk/import, task
templates, sessions, dead letter, quota, task collab, user prefs, digest,
cost forecast, agent definition ops, agent registry, conversation pins,
conversation retention, share summary, audit export, document tags), and
`register_wave8(app)` (`main.py:5328`; see [wave8_routes.md](wave8_routes.md)).
`register_member_roles(app)` is the last line of the file (`main.py:5864`).

## What calls it

`apps/api/render_entrypoint.py` starts uvicorn against this module's `app`
in production; tests import `app` directly. This module defines the ASGI
root, so nothing in the repo imports it.
