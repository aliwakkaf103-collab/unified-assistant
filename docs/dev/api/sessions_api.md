# sessions_api — session list, revoke, logout-all, password change

Source module: `apps/api/app/sessions_api.py` (243 lines). All paths are
relative to the platform root
(`01_Projects/A30_AI_Executive/Implementation/AI-Platform/`), and every claim
below is checked against the source fetched from current main, HEAD
`8e3e5e4c94d3e37ae9bada51e2bb41c3cce29d25` ("MUSE_TASKS: batch 13
(tasks 479-528)"), not the task base commit `9f75c92`.

## What the module does

The module owns the caller's own refresh-token sessions: listing them,
revoking one, signing out everywhere, and changing the password while
revoking the other sessions. Its module docstring frames it as "S05-S07:
session list, revoke one session, logout-all. Kept out of main.py on
purpose" — and the file also holds the S04 password change
(`make_password_change` / `change_password`), so the docstring's S05–S07
scope understates the file by one feature.

A "session" is one refresh-token family (`family_id`): rotation inserts a
new row in the same family, so `created` is the oldest row, `last_used` is
the newest row, and a family is active when any of its rows is unrevoked
and unexpired (module docstring; implemented in `list_active_sessions`).

## Routes / entry points

All four routes are registered by `register_sessions` and all handlers take
the caller from `Depends(get_current_context)`:

| Route | Handler | Behaviour |
| --- | --- | --- |
| `GET /api/v1/auth/sessions` | `get_sessions` | Lists the caller's active sessions (`list_active_sessions`). |
| `DELETE /api/v1/auth/sessions/{session_id}` | `delete_session` | S06: revokes one of the caller's own sessions (`revoke_family`). |
| `POST /api/v1/auth/logout-all` | `make_logout_all` → `logout_all` | S07: revokes every refresh family and bumps `token_version`. Registered only when `clear_cookies` is passed. |
| `POST /api/v1/auth/password/change` | `make_password_change` → `change_password` | S04: changes the password and revokes every other session. Registered only when `set_cookies` is passed. |

Not in this module: single-session logout, `POST /api/v1/auth/logout`, is
`logout_session` in `apps/api/app/main.py` — it revokes one family inline
and does not call into this module.

## What calls it

- `apps/api/app/main.py` imports the module (`from app.sessions_api import
  register_sessions`, line 183) and calls `register_sessions(app,
  clear_cookies=_clear_auth_cookies, set_cookies=_set_auth_cookies)` at
  line 5196. That is the only wiring: the routes exist only because
  `main.py` registers them.
- `revoke_all_for_user` / `revoke_all_for_user_conn` are public helpers for
  other code to revoke a user's sessions (for example a password reset or an
  admin flow), but no caller was found in `main.py`, and a repo-wide search
  was not possible without authenticated code search — so no other caller is
  claimed here. If you add one, update this section.

## What it reads and writes

Reads and writes go through `db_session` (imported from `app.db`); the
route handlers open a tenant-scoped session, the revoke-all helpers open an
unscoped one and set the user/tenant context per membership.

Reads (`SELECT`):

- `refresh_tokens` — `_current_family` (the `family_id` for the
  `ai_refresh_token` cookie, matched by `hash_token`), `list_active_sessions`
  (all rows for the tenant + user, capped at `MAX_ROWS = 2000`, newest
  first), `change_password` (the family of the cookie or body refresh token).
- `users` — `change_password` reads `id`, `email`, `password_hash` (to verify
  the current password with `verify_password`), then `token_version` and
  `access_tier` (to mint the fresh access token).
- `tenant_memberships` — `revoke_all_for_user_conn` and `_revoke_others`
  read the user's active tenant memberships to revoke per tenant.

Writes (`UPDATE` / `INSERT`):

- `refresh_tokens.revoked_at` — `revoke_family` (one family, only rows still
  unrevoked; the returned row count decides 200 vs 404 in `delete_session`),
  `revoke_all_for_user_conn` (all families, or all except `except_family`),
  `_revoke_others` (same, without a `token_version` bump).
- `users.password_hash`, `users.token_version`, `users.updated_at` —
  `change_password` re-hashes the new password with `hash_password` and
  bumps `token_version` by 1, which invalidates outstanding access tokens;
  `revoke_all_for_user_conn` also bumps `token_version`, but only when
  `except_family is None` (a bump would also kill the kept session's access
  token).
- `audit_events` — `delete_session` records `auth.session.revoked`,
  `revoke_all_for_user_conn` records the caller-supplied `action` per tenant
  (with `revoked_tokens` in metadata), `_revoke_others` records
  `auth.password_changed` per tenant. All go through `record_audit_event`
  (`app.helpers`), which inserts into `audit_events`.

Notable behaviour, all in the code:

- `delete_session` validates the id with `require_uuid`, then treats an
  unknown, foreign, or already-revoked id as 404 `NOT_FOUND` ("no existence
  leak", per its docstring); the response is `{"status": "revoked", "id":
  ..., "was_current": ...}`.
- `list_active_sessions` returns only active families, each as `{id,
  device_id, created_at, last_used_at, current}` sorted by `last_used_at`
  descending; no token material is returned.
- `change_password` is rate-limited by `_change_limiter`
  (`SlidingWindowRateLimiter`, 10 requests per 300 seconds per user,
  keyed `pwchange:{user_id}`); over the limit is 429 `RATE_LIMITED` with
  `retry_after_seconds`. A wrong current password is 403
  `INVALID_CREDENTIALS`; a new password equal to the current one, or one
  failing `check_signup_password` (`policies.password_policy`), is 422
  `WEAK_PASSWORD`. The calling session is kept when it can be identified
  (refresh cookie or `PasswordChangeBody.refresh_token`); otherwise all
  sessions are revoked. When the session is kept, the caller gets a fresh
  access token from `create_access_token` (with the new `ver` and `tier`)
  and the auth cookies are re-set via the injected `set_cookies`.
- `revoke_all_for_user_conn` is the connection-taking variant: it runs inside
  the caller's transaction so a failure rolls the caller's changes back too
  (its docstring); `revoke_all_for_user` is the thin wrapper that opens its
  own `db_session()`.
- `generate_csrf_token` is imported from `app.security` but never used in
  this file — dead import, not a behaviour.

## What it imports

`app.db` (`db_session`, `utc_now`), `app.deps` (`ApiError`,
`TenantContext`, `get_current_context`), `app.envelope` (`ok_response`),
`app.helpers` (`is_past`, `iso_ts`, `record_audit_event`, `require_uuid`),
`app.rate_limit` (`SlidingWindowRateLimiter`), `app.security`
(`create_access_token`, `generate_csrf_token`, `hash_password`,
`hash_token`, `verify_password`), `policies.password_policy`
(`check_signup_password`).

## Tests

No test file imports this module's route handlers directly. Coverage is
through the full app (`TestClient(app)` from `app.main`, SQLite database)
in `tests/unit/`, sharing helpers in `tests/unit/_sessions_common.py`
(`make_db`, `register`, `login`, `with_cookie`):

| Test file | Covers |
| --- | --- |
| `tests/unit/test_sessions_list_s05.py` | S05: `GET /api/v1/auth/sessions` via `get_sessions` — lists own sessions, marks exactly one `current`, hides other users' and revoked sessions, requires auth. |
| `tests/unit/test_session_revoke_s06.py` | S06: `DELETE /api/v1/auth/sessions/{id}` via `delete_session` — revoking kills the victim's refresh token, a second revoke is 404, a foreign session is 404 and untouched. Also pins that the victim's Bearer <redacted> token keeps working until expiry (S06 does not bump `token_version`). |
| `tests/unit/test_logout_all_s07.py` | S07: `POST /api/v1/auth/logout-all` via `make_logout_all` — revokes every session and token of the caller only. |
| `tests/unit/test_password_change_s04.py` | S04: `POST /api/v1/auth/password/change` via `make_password_change` — the only test file that names the module (`from app import sessions_api`), to clear `sessions_api._change_limiter` between cases. |

`revoke_all_for_user` / `revoke_all_for_user_conn` have no direct unit
test; they are exercised only indirectly, if at all, through the logout-all
and password-change routes above. The tests were listed and read, not run.
