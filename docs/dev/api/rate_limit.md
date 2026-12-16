# Rate limiting (`apps/api/app/rate_limit.py`)

The in-memory sliding-window rate limiter the API uses for its global,
auth, and password-reset throttles. One file, 63 lines, standard library
only (`os`, `time`, `collections.deque`, `threading.Lock`). Verified
against current main `8e3e5e4c94d3e37ae9bada51e2bb41c3cce29d25`
("MUSE_TASKS: batch 13 (tasks 479-528)", 2026-12-05); the file is
identical to base commit `9f75c92`.

## What it does

`SlidingWindowRateLimiter` keeps, per key, a deque of `time.monotonic()`
timestamps of allowed calls inside the window. `allow()` first drops
timestamps older than the window, then blocks the call when the deque
already holds `effective_limit` entries; a blocked call is not recorded,
so it does not extend the window. When the map grows past 10,000 keys,
`allow()` evicts buckets that are empty or whose newest timestamp is
already outside the window; active keys are untouched. All bucket access
is guarded by one `threading.Lock`, so the limiter is safe to share
between threads in one process.

## Entry points

All entry points live in `apps/api/app/rate_limit.py`.

| Function / object | What it does |
|---|---|
| `SlidingWindowRateLimiter.__init__(max_requests=120, window_seconds=60)` | Creates a limiter with a default per-key cap and window. |
| `SlidingWindowRateLimiter.allow(key, *, limit=None)` | Returns `(True, 0)` and records the call, or `(False, retry_after_seconds)` when the key is at its limit. `limit` overrides the instance default for that call only. `retry_after_seconds` is `max(1, int(window_seconds - (now - oldest_timestamp)))`. |
| `SlidingWindowRateLimiter.reset()` | Clears every bucket. Used by tests, not by production code. |
| `api_rate_limiter` | `SlidingWindowRateLimiter` with `max_requests` from `RATE_LIMIT_PER_MINUTE` (default 120), 60 s window. |
| `auth_rate_limiter` | `max_requests` from `AUTH_RATE_LIMIT_PER_MINUTE` (default 20), 60 s window. |
| `login_email_limiter` | `max_requests` from `LOGIN_EMAIL_RATE_LIMIT_PER_MINUTE` (default 10), 60 s window. Per-email login throttle, so rotating source IPs does not dodge the per-IP auth limiter. |
| `password_reset_request_limiter` | `max_requests=5`, 900 s window. |
| `password_reset_confirm_limiter` | `max_requests=10`, 900 s window. |

The module defines no routes and no HTTP handlers. It has no database,
file, or network access of its own.

## Routes and entry points where the limits bite

| Caller | Limit applied |
|---|---|
| `apps/api/app/main.py` — `rate_limit_and_trace_middleware` | `POST /api/v1/auth/session`, `/api/v1/auth/register`, `/api/v1/auth/password-reset/request`, `/api/v1/auth/password-reset/confirm`: `auth_rate_limiter.allow(f"auth:{client_ip}")`. Otherwise, in staging/production only, `api_rate_limiter.allow(f"api:{client_ip}")`, except paths starting with `/livez`, `/readyz`, `/api/v1/livez`, `/api/v1/readyz`, `/api/v1/health`. A refused call gets HTTP 429, code `RATE_LIMITED`, and a `Retry-After` header. The same middleware then calls `check_route_limit` (`apps/api/app/route_limits.py`), which uses its own `SlidingWindowRateLimiter` instance (`route_limiter`, 120/60 s) with per-route limits. |
| `apps/api/app/main.py` — `create_session` (`POST /api/v1/auth/session`) | `login_email_limiter.allow(f"login-email:{email}")` before the credential check; refused calls get 429 `RATE_LIMITED` with `Retry-After`. |
| `apps/api/app/main.py` — `verify_email_code` (`POST /api/v1/auth/email-code/verify`) | `auth_rate_limiter.allow(f"auth:{client_ip}")`; refused calls raise 429 `RATE_LIMITED`. |
| `apps/api/app/main.py` — `request_registration_code` (`POST /api/v1/auth/register/code`) | Reuses `password_reset_request_limiter`: `allow(f"regip:{client_ip}", limit=10)` and `allow(f"regem:{hash_token(email)}", limit=5)`. Refusal is silent — the endpoint still returns 202 with the generic message. |
| `apps/api/app/main.py` — `request_password_reset` (`POST /api/v1/auth/password-reset/request`) | `password_reset_request_limiter.allow(f"ip:{client_ip}", limit=10)` and `allow(f"email:{hash_token(email)}", limit=5)`. Refusal is silent — the endpoint still returns 202 with the generic message, so throttling cannot become an account-enumeration oracle. |
| `apps/api/app/main.py` — `confirm_password_reset` (`POST /api/v1/auth/password-reset/confirm`) | `password_reset_confirm_limiter.allow(f"ip:{client_ip}", limit=10)`; refused calls raise 429 `RATE_LIMITED`. |
| `apps/api/app/device_pairing.py` — `pair_device` (`POST /api/v1/devices/pair`) | `auth_rate_limiter.allow(f"devpair:{client_ip}", limit=10)`; refused calls raise 429 `RATE_LIMITED`. |
| `apps/api/app/sessions_api.py` — `change_password` (inside `make_password_change`) | Uses its own instance, `_change_limiter = SlidingWindowRateLimiter(max_requests=10, window_seconds=300)`, keyed `pwchange:{user_id}`; refused calls raise 429 `RATE_LIMITED`. |

## What calls it

Production callers of the module's objects (found by reading every
`apps/api/app/*.py` file on current main):

- `apps/api/app/main.py` imports all five module-level limiters and uses
  them in `rate_limit_and_trace_middleware`, `create_session`,
  `verify_email_code`, `request_registration_code`,
  `request_password_reset`, and `confirm_password_reset`.
- `apps/api/app/route_limits.py` imports `SlidingWindowRateLimiter` for
  its own `route_limiter` instance, used by `check_route_limit`.
- `apps/api/app/device_pairing.py` imports `auth_rate_limiter` for
  `pair_device`.
- `apps/api/app/sessions_api.py` imports `SlidingWindowRateLimiter` for
  its own `_change_limiter`, used by `change_password`.

No other file under `apps/api/app/` references this module.

## What it reads and writes

- Reads: the three `*_RATE_LIMIT_PER_MINUTE` environment variables, once,
  at import time; and the monotonic clock (`time.monotonic()`) on every
  `allow()` call. It reads no request data, no database, and no files.
- Writes: only the in-memory `_buckets` dict (`dict[str, deque[float]]`)
  on the limiter instance. It writes nothing to disk, the database, or
  the network, and it emits no metrics itself — callers increment the
  `*_rate_limited_total` counters in `main.py`.
- State is per process: each API process holds its own buckets, so limits
  are enforced per process, not shared across workers. This follows from
  the storage being a plain instance attribute; there is no shared store.

## Tests

Tests were identified by reading the test files on current main; they
were not executed by this worker, so no pass/fail claim is made here.

| Test file | What it covers |
|---|---|
| `tests/unit/test_rate_limiter_b6.py` (8 tests) | `TestSlidingWindow`: `allow()` blocks at the limit and reports `retry_after` (`test_blocks_at_limit_and_reports_retry_after`), window expiry frees capacity (`test_window_expiry_frees_capacity`), keys are isolated and blocked calls do not extend the window (`test_keys_are_isolated_and_blocked_calls_do_not_extend_the_window`), per-call `limit` overrides the default and `retry_after` is at least 1 (`test_per_call_limit_overrides_default_and_retry_after_is_at_least_one`), `reset()` clears every bucket (`test_reset_clears_every_bucket`). `TestApiRateLimitMiddleware`: 429 envelope in production (`test_api_limiter_returns_429_envelope_in_production`), health probes exempt when the limit is exhausted (`test_health_probes_are_exempt_even_when_limit_is_exhausted`), limiter off in development (`test_api_limiter_is_off_in_development`). |
| `tests/unit/test_rate_limiter_eviction.py` (4 tests) | `TestEviction`: idle keys evicted over the 10,000-key threshold (`test_idle_keys_evicted_over_threshold`), active keys survive eviction (`test_active_keys_survive_eviction`), no eviction below the threshold (`test_below_threshold_no_eviction`), limiting still works (`test_limiting_still_works`). |
| `tests/unit/test_health_probes_not_rate_limited.py` (1 test) | `test_probes_skip_api_rate_limit_in_production`: stubs `api_rate_limiter.allow` to always refuse and checks probes still pass. |
| `tests/security/test_auth_throttles_b7.py` (5 tests) | End-to-end throttling through the app: password login throttled per IP even with rotating emails (`test_password_login_throttled_per_ip_even_with_rotating_emails`), per email across requests (`test_password_login_throttled_per_email_even_across_requests`), register throttled (`test_register_is_throttled`), password-reset request throttled (`test_password_reset_request_is_throttled`), password-reset confirm guessing throttled (`test_password_reset_confirm_guessing_is_throttled`). Resets all five module limiters in `_reset_all()`. |
| `tests/security/test_password_reset.py` (4 tests) | Imports `auth_rate_limiter`, `password_reset_confirm_limiter`, and `password_reset_request_limiter` and resets them in setup; its tests exercise the reset endpoints that use those limiters (`TestPasswordResetFlow`). |

Not covering this module: `tests/unit/test_mail_rate_guard.py` and
`tests/unit/test_web_rate_limit_panel.py` do not import `app.rate_limit`
(the former tests the mail-delivery guard, the latter the web panel's
reading of `rate_limited` metrics counters).
