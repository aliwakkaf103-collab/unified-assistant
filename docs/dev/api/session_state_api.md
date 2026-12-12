# session_state_api — GET /api/v1/auth/session-state

An always-200 authentication probe: it answers "could a session exist?" without
ever returning 401. Source module
`apps/api/app/session_state_api.py` (41 lines, W12). Every behaviour below names
the function it was read from. Verified against main `8e3e5e4` (batch base
`9f75c92`); the module itself is unchanged since commit `2c0f2f3`
("W12: always-200 /auth/session-state probe closes the cross-origin hint gap").

## Why it exists

The session is cookie-based (`session_hint_mw.py` mirrors every session
set/clear onto the JS-readable `a30_session_hint` cookie, and since 2026-12-06
the web client is cookie-only with the web app and API same-origin behind the
Cloudflare Pages proxy). A browser holding a valid HttpOnly cookie session but
no readable hint (site data cleared for the web origin, fresh profile) would
look "never logged in" and skip straight to the login screen. This endpoint lets the web boot ask
whether a session could exist without any 401 — browsers log network 401s in
the console regardless of JS handling. (Module docstring,
`apps/api/app/session_state_api.py`.)

## Route

`register_session_state(app)` registers one route:

- `GET /api/v1/auth/session-state` — handler `session_state(request)`,
  `tags=["Auth"]`, summary "Probe whether a session cookie verifies (always
  200)". Always returns HTTP 200 with body
  `{"data": {"authenticated": <bool>}}`.

It lives under `/api/v1/auth/` so the `ai_refresh_token` cookie
(`Path=/api/v1/auth`) is sent with the request. (Module docstring and
`register_session_state`, `apps/api/app/session_state_api.py`.)

## How the answer is computed

`session_state` returns the result of `_has_verifiable_session(request)`:

1. Read the `ai_access_token` cookie. If present and
   `decode_access_token` (`apps/api/app/security.py:144`) verifies it by
   signature and expiry, return `True`.
2. Otherwise read the `ai_refresh_token` cookie. If present and
   `decode_refresh_token` (`apps/api/app/security.py:90`) verifies it, return
   `True`. Access tokens live 15 minutes, refresh tokens 30 days, so an
   expired access cookie with a live refresh cookie still means the client can
   restore the session silently — the probe reports `True` and lets `/me` plus
   the refresh chain decide.
3. Otherwise return `False`.

"Authenticated" here means only that an access or refresh cookie verifies by
signature and expiry. Membership and lockout checks stay with `/me`, which
remains authoritative. (`_has_verifiable_session`, `session_state`,
`apps/api/app/session_state_api.py`.)

## What calls it

- Server side: `register_session_state(app)` is called from
  `apps/api/app/main.py:427` (imported at `main.py:126`), so the route exists
  on the API app.
- Client side: the web boot in `apps/web/src/App.tsx` (boot effect). When
  there is no session hint, it calls the probe through
  `probeWithShellDeadline` (`apps/web/src/api/bootShell.ts`) and
  `apiFetch("/auth/session-state")` (`App.tsx:211-212`, via `apiFetch` in
  `apps/web/src/api/client.ts`). If the probe reports `authenticated: false`
  (or fails), the boot sets the user logged out and shows the login screen
  without running the `/me` + refresh 401 chain; if it reports `true`, the
  boot proceeds to `/me`. The probe is a courtesy check only: after
  `SHELL_DEADLINE_MS` (1200 ms, `bootShell.ts`) the login shell paints while
  the probe keeps running.

## Reads and writes

Reads:

- The `ai_access_token` request cookie (`_has_verifiable_session`).
- The `ai_refresh_token` request cookie (`_has_verifiable_session`).
- Nothing else: no database access, no config, no other request state.

Writes:

- None. The module sets no cookies, writes no rows, rotates no tokens, and
  requires no CSRF token (safe GET). (Module docstring and
  `_has_verifiable_session`, `apps/api/app/session_state_api.py`.)

What it does not do: it does not mint, refresh, rotate or revoke tokens; it
does not check membership, lockout, or token version; it does not say who the
user is — only whether a session cookie verifies. All of that stays with
`/me` and the refresh chain.

## Tests

`tests/unit/test_session_state_api.py`, class `TestSessionState`, exercises the
route end to end through `TestClient(app)` (`app.main`). Five tests:

- `test_no_cookies_is_200_false` — no cookies: 200, `{"authenticated": False}`.
- `test_garbage_cookies_are_200_false` — unparseable cookies: 200, `False`.
- `test_valid_access_cookie_is_true` — a valid access token
  (`create_access_token`, `app.security`): `True`.
- `test_expired_access_with_live_refresh_is_true` — expired access token
  (`ttl_seconds=-60`) plus a live refresh token (`generate_refresh_token`,
  `app.security`): `True`.
- `test_expired_tokens_are_false` — expired access and expired refresh
  tokens: `False`.

The tests were read, not run, for this docs-only task; no test outcome is
claimed here.
