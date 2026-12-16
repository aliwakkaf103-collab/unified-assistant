# Route limits (`route_limits.py`)

Per-route rate limits (S21): one table of per-route, per-minute caps on a
60-second sliding window, enforced in staging/production only. Source:
`apps/api/app/route_limits.py`.

## What the module does

- `ROUTE_LIMITS` is the table: eight named limits, each a `RouteLimit`
  (frozen dataclass) with a name, an HTTP method, a regex path pattern and
  a per-minute cap, built by `_rl`.
- `_rl` reads an optional per-route override from the environment,
  `ROUTE_LIMIT_<NAME>_PER_MINUTE` (for example
  `ROUTE_LIMIT_CHAT_SEND_PER_MINUTE`); a non-numeric, empty or non-positive
  value falls back to the compiled-in default.
- `match_route_limit` returns the `RouteLimit` for a method + path, or
  `None` for an unlisted route. It strips a trailing `/` before matching,
  so `/api/v1/chat/tts/` matches the same rule as `/api/v1/chat/tts`.
- `check_route_limit` is the enforcement entry point. It returns
  `(allowed, retry_after_seconds, route_name)`; unlisted routes are always
  allowed. For a listed route it calls `route_limiter.allow` with the key
  `route:<name>:<subject>` and that route's per-minute cap.
- `route_limiter` is a module-level `SlidingWindowRateLimiter`
  (from `app.rate_limit`, `SlidingWindowRateLimiter`) with
  `max_requests=120, window_seconds=60`; the 120 is only a fallback — every
  call passes the route's own cap as `limit`, so the effective cap is always
  the route's cap.

## The limit table (`ROUTE_LIMITS`, via `_rl`)

All eight entries are `POST`:

| Name | Path pattern | Per minute |
| --- | --- | --- |
| `auth_login` | `^/api/v1/auth/session$` | 20 |
| `email_code_request` | `^/api/v1/auth/email-code/request$` | 10 |
| `email_code_verify` | `^/api/v1/auth/email-code/verify$` | 20 |
| `upload_document` | `^/api/v1/documents/upload$` | 30 |
| `upload_chat_image` | `^/api/v1/chat/attachments$` | 30 |
| `voice_transcribe` | `^/api/v1/chat/transcribe$` | 30 |
| `voice_tts` | `^/api/v1/chat/tts$` | 60 |
| `chat_send` | `^/api/v1/conversations/[^/]+/messages$` | 60 |

The caps sit above normal use by design (module docstring). `chat_send`
matches any single conversation id segment; a deeper path such as
`/api/v1/conversations/x/messages/extra` does not match (`match_route_limit`).

## Routes / entry points

This module defines no HTTP routes. Its entry points are the two functions
above:

- `match_route_limit(method, path)` — pure lookup, used by tests and by
  `check_route_limit`.
- `check_route_limit(method, path, client_ip, user=None)` — the only
  enforcement call; called once per request by the API middleware (below).

## What calls it

- `apps/api/app/main.py`, `rate_limit_and_trace_middleware`: imports
  `check_route_limit` and, when `settings.app_env` is `staging` or
  `production`, calls it for every request with the request method, path,
  client IP (`client_ip_of`) and the signed-in user key
  (`request_user_key`, i.e. `app.client_ip.user_key`). If the route is over
  its cap it increments the `route_rate_limited_total` metric and returns a
  429 `RATE_LIMITED` error ("Too many requests for this action",
  `details={"route": route_name}`) with a `Retry-After` header. In
  development (and tests) this check is skipped entirely.
- No other caller was found: `check_route_limit` is referenced only in
  `main.py` (import + the one call site) and in the tests below.
- Note the ordering in `rate_limit_and_trace_middleware`: the global
  `api_rate_limiter` check runs first for staging/production requests, and
  the per-route check runs after it, so a request can be 429'd by either.

## Per-IP vs per-user keying (`check_route_limit`, `USER_KEYED`)

- `USER_KEYED` is the frozenset
  `{"upload_document", "upload_chat_image", "voice_transcribe",
  "voice_tts", "chat_send"}` — the routes that cost real money or storage.
- For a route in `USER_KEYED`, when a signed-in user is present, the bucket
  key uses the user (`user:<id>` from `app.client_ip.user_key`, which decodes
  the bearer/`ai_access_token` access token) instead of the client IP, so one
  account cannot dodge the limit by rotating IPs and a shared NAT does not
  throttle other users.
- For all other routes, and for user-keyed routes with no signed-in user,
  the bucket key uses the client IP.

## What it reads and writes

Reads:

- Environment variables `ROUTE_LIMIT_<NAME>_PER_MINUTE`, read once at
  import time by `_rl` (changing one after startup has no effect).
- The in-memory buckets of `route_limiter`
  (`SlidingWindowRateLimiter.allow`), keyed `route:<name>:<subject>`.

Writes:

- In-memory only: `check_route_limit` → `route_limiter.allow` appends the
  current timestamp to the caller's bucket (and evicts timestamps older
  than the 60-second window). Buckets live in the process; a restart clears
  them. There is no database, file or cache write, and no persistence.
- It does not read or write request bodies, the database, or any other
  module's state. The 429 response itself is produced by the caller in
  `main.py`, not by this module.

## Tests

- `tests/unit/test_route_limits_s21.py` — the direct tests for this module:
  `test_every_listed_route_is_covered` asserts the eight names in
  `ROUTE_LIMITS` and that `match_route_limit` resolves each one (plus that
  a `GET` on a listed path and a too-deep chat path return `None`);
  `test_429_with_retry_after_in_production` drives the real app through
  `TestClient` with `app_env="production"` and asserts the
  `limit + 1`-th `POST /api/v1/chat/tts` returns 429 with a `Retry-After`
  header and `error.code == "RATE_LIMITED"`, while another route is
  unaffected; `test_not_enforced_in_development` asserts no 429 past the
  limit when the env is not staging/production. All three use
  `match_route_limit` / `route_limiter.reset` from this module.
- `tests/unit/test_client_ip_and_user_limits.py` — covers the keying side:
  it imports `match_route_limit` and `route_limiter` from this module and
  asserts that chat/upload limits key on the user (a spoofed extra header
  cannot dodge the limit, separate callers get separate buckets).
- No other test file names this module. The limiter it depends on,
  `SlidingWindowRateLimiter`, is covered separately by
  `tests/unit/test_rate_limiter_b6.py` and
  `tests/unit/test_rate_limiter_eviction.py`.
