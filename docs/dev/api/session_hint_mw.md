# Session hint middleware (`apps/api/app/session_hint_mw.py`)

W12: a pure-ASGI middleware that maintains `a30_session_hint`, a
non-HttpOnly cookie mirroring whether the real `ai_access_token` cookie
was just set or cleared. One file, 83 lines. Verified against main
`0ac4617a` (2026-12-05).

## Why it exists

A logged-out visitor's boot fires `/me`, `/users/me/preferences` and
`/auth/refresh`, and each one 401s; browsers log network 401s in the
console no matter how the JS catches them, so the only fix is not sending
the requests. The web app cannot gate on stored tokens alone because
cookie-based sessions exist with no stored tokens (module docstring,
`session_hint_mw.py:1-18`). The hint cookie is the gate.

## What it does

`SessionHintMiddleware` (`session_hint_mw.py:51`) inspects outgoing
`set-cookie` headers on `http.response.start`:

- When a response sets `ai_access_token=...` (login, register, refresh,
  Google handoff), it appends `a30_session_hint=1` with `Max-Age` equal to
  `settings.refresh_token_ttl_seconds`, `Path=/`, and the configured
  `SameSite` / `Secure` flags (`_hint_set_value`, `session_hint_mw.py:26`).
- When a response deletes `ai_access_token` (logout; detected by
  `max-age=0` in the cookie value), it appends a deletion cookie for the
  hint (`_hint_delete_value`, `session_hint_mw.py:38`).

The hint is a UX optimization only, never a security boundary: the server
stays authoritative, and a stale hint just costs one 401 cycle that then
clears it (module docstring).

## What calls it

`register_session_hint(app)` (`session_hint_mw.py:82`) is called from
`apps/api/app/main.py:428`. It is the last middleware registered, so in
Starlette semantics it is the outermost wrapper and sees every response,
including short-circuits from inner middleware.
