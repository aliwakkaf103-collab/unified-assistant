# Auth flow overview

How sign-in, sessions, refresh and expiry work in the A30 AI Platform today,
as the code does them at base commit `64bee44`. Every behaviour below names
the file and function it was read from; anything not read is marked
`not verified`.

For the logged-out boot sequence and why it avoids 401s, see
[Auth boot order](../auth-boot-order.md). That page covers the session-hint
cookie and the `session-state` probe in depth; this page covers the whole
sign-in/session lifecycle and only summarises the boot gating.

## The two token types

Sign-in issues two tokens, both minted in `apps/api/app/security.py`:

- **Access token** — `create_access_token` (`security.py:132`). An HS256 JWT
  carrying `sub`, `tenant_id`, `role`, `ver` (the user's `token_version`),
  `tier`, `jti`, `iat` and `exp`. Default lifetime 900 seconds (15 minutes),
  from `access_token_ttl_seconds` (`apps/api/app/config.py:20`,
  env `ACCESS_TOKEN_TTL_SECONDS`).
- **Refresh token** — `generate_refresh_token` (`security.py:72`). A signed
  `r1.<body>.<sig>` token (HMAC-SHA256) carrying `sub`, `tenant_id`, `jti`,
  `iat` and `exp`. Default lifetime 2592000 seconds (30 days), from
  `refresh_token_ttl_seconds` (`apps/api/app/config.py:21`,
  env `REFRESH_TOKEN_TTL_SECONDS`). Only its SHA-256 hash is stored, in the
  `refresh_tokens` table, together with a `family_id`, `device_id` and
  `expires_at` (`_issue_session`, `apps/api/app/main.py:1075`).

A third value travels with every session: a CSRF token from
`generate_csrf_token` (`security.py:115`), a random 32-byte string.

## How a session is delivered: cookies and the JSON body

`_set_auth_cookies` (`apps/api/app/main.py:501`) sets three cookies on every
sign-in and refresh response:

| Cookie | HttpOnly | Path | Max-Age |
| --- | --- | --- | --- |
| `ai_access_token` | yes | `/` | access-token TTL (15 min default) |
| `ai_refresh_token` | yes | `/api/v1/auth` | refresh-token TTL (30 days default) |
| `ai_csrf_token` | no (JavaScript-readable) | `/` | refresh-token TTL (30 days default) |

`Secure` follows `effective_cookie_secure` (the `COOKIE_SECURE` env flag, or
automatic in staging/production) and `SameSite` follows `cookie_samesite`
(default `lax`) (`apps/api/app/config.py:26,48`). `_clear_auth_cookies`
(`main.py:533`) deletes all three on logout and after a password reset.

The same response also returns the tokens in its JSON body
(`access_token`, `refresh_token`, `csrf_token`, `token_type: bearer`,
`expires_in`, `tenant_id`, `user_id`, `role`). The web client relies on the
cookies only: since 2026-12-06 the web app and API are same-origin behind the
Cloudflare Pages proxy, and the old fallback that kept a token copy in
localStorage and sent `Authorization: Bearer` (needed when the two were
sibling `*.onrender.com` sites with third-party cookies blocked) is removed.
The server still accepts Bearer for non-browser clients.

## Sign-in methods

All three sign-in methods end in the same shared issuer, `_issue_session`
(`main.py:1075`). It resolves the tenant — the requested `tenant_slug`, or
the user's earliest active membership — and returns 403
(`POLICY_DENIED`, "No active tenant membership found") when there is none.
It inserts one row in `refresh_tokens`, records the audit event
`auth.session.created`, and returns the token set plus the cookies above.

### Password sign-in

`POST /api/v1/auth/session` — `create_session` (`main.py:744`). The caller
sends email and password; the server looks up the user, requires status
`active`, and checks the password with `verify_password` (`security.py:44`,
Argon2id, with legacy hashes re-hashed on a successful login via
`needs_rehash`). Wrong credentials return 401 `UNAUTHENTICATED`. Sign-in
attempts are rate-limited per email and per IP (`login_email_limiter`,
`auth_rate_limiter`; the exact numeric limits were not verified — see
Review notes).

On the web, `AuthScreen` (`apps/web/src/screens/AuthScreen.tsx`,
`handleSubmit`, login mode) posts to `/auth/session`, stores the returned
tokens with `storeAuthTokens`, clears the password field, and calls
`onAuthenticated()`.

### Email-code sign-in

`POST /api/v1/auth/email-code/request` (`main.py:821`) returns 202 with a
generic "If the address is registered, a sign-in code will be sent" message,
so it never reveals whether an address exists. A 6-digit code is stored
hashed in `email_login_codes`, valid for 10 minutes, single-use
(`consumed_at`), and sent in the background by `_deliver_login_code`
(`main.py:790`).

`POST /api/v1/auth/email-code/verify` (`main.py:860`) checks the latest
unconsumed code for the email: missing, expired or wrong codes return 401
`UNAUTHENTICATED`, wrong guesses increment `attempts`, and a correct code
is consumed and issues a session via `_issue_session` with
`auth_method="email_code"`.

Note: the web login screen does not offer this method. `AuthScreen.tsx`
contains no call to `/auth/email-code/*`; its code field belongs to
registration (below). Email-code sign-in exists server-side only at this
base.

### Sign in with Google

`GET /api/v1/auth/google/start` — `google_signin_start` (`main.py:1012`)
returns an `authorization_url` and `expires_in`; the state lives 600
seconds (`STATE_TTL_SECONDS`, `apps/api/app/services/google_signin.py:25`).
`AuthScreen.startGoogle` fetches it (with a per-browser nonce from
`beginGoogleNonce`) and redirects the browser to Google. The Google button
is hidden inside the Android wrapper WebView (`isAndroidAppWebView`,
`AuthScreen.tsx`), because that flow cannot complete there.

`GET /api/v1/auth/google/callback` — `google_signin_redirect`
(`main.py:941`) exchanges the code, verifies the Google ID token, links
`google_sub` to an existing account when the email matches, or provisions
a new account when the email is allowed, and mints a one-time hand-off
ticket that expires after 2 minutes and is stored hashed in
`email_login_codes`. It redirects back to the web app with `?gt=<ticket>`.

`POST /api/v1/auth/google/exchange` — `google_signin_exchange`
(`main.py:992`) trades that ticket (plus the browser nonce) for a session
via `_issue_session` with `auth_method="google"`. An expired or already
used ticket returns 401 `UNAUTHENTICATED`. `AuthScreen` reads the ticket
from `window.__A30_GOOGLE_TICKET__` on mount and exchanges it, storing the
returned tokens the same way as password login.

Google sign-in is unavailable when it is not configured: the start and
callback endpoints return 501 `GOOGLE_SIGNIN_NOT_CONFIGURED`.

## Registration does not sign in

`POST /api/v1/auth/register/code` (`main.py:573`) emails a 6-digit
registration code: single-use, 10 minutes, 5 attempts
(`_consume_registration_code`, `main.py:543`), after checking the invite
code when registration is closed.

`POST /api/v1/auth/register` — `register_account` (`main.py:628`) creates
a tenant, a user (status `active`), an owner membership and a primary
project, and returns 201 with only ids (`user_id`, `tenant_id`,
`tenant_slug`, `project_id`, `role`). It never calls `_issue_session`, so
it sets no cookies and returns no tokens; the new user must sign in
afterwards. Registration requires a password that passes
`check_signup_password` (422 `WEAK_PASSWORD` when too common or containing
the email), rejects an already-registered email or a taken tenant slug with
409 `CONFLICT`, and is closed (403 `REGISTRATION_CLOSED`) unless the email
is allowlisted or a valid, unrevoked, unexpired invite code with remaining
uses is supplied.

`AuthScreen` register mode sends the code first (`sendRegistrationCode`),
then registers with the code, shows a success message and switches back
to login mode; it does not auto-sign-in.

## How every request is authenticated

`get_current_context` (`apps/api/app/deps.py:41`) runs on protected routes:

1. It takes the token from the `Authorization: Bearer` header when present,
   otherwise from the `ai_access_token` cookie. No token at all returns 401
   `UNAUTHENTICATED` ("Missing authentication token").
2. When the token came from a cookie, mutating requests must also pass
   `verify_csrf_if_cookie_auth` (`deps.py:32`): the `X-CSRF-Token` header
   must equal the `ai_csrf_token` cookie, or the request fails with 403
   `CSRF_FAILED`. Safe methods (`GET`/`HEAD`/`OPTIONS`) are exempt, and
   Bearer-token requests skip the check.
3. `decode_access_token` (`security.py:144`) verifies the HS256 header, the
   signature and expiry. A refresh token is rejected here on purpose: the
   header check stops an `r1.…` token from acting as a 30-day access token
   that would survive logout and rotation.
4. The claims must carry `sub` and `tenant_id`, and the database must show
   an active membership, an active user and an active tenant, or the
   request fails with 403 `POLICY_DENIED` (or 403 `ACCESS_LOCKED` when the
   email is not allowlisted and the user was not invited).
5. The token's `ver` claim must equal the user's current `token_version`
   (`deps.py:88`); a mismatch returns 401 `UNAUTHENTICATED` ("Session has
   been revoked"). This is how logout-everywhere and password resets kill
   access tokens before their 15 minutes are up.

`GET /api/v1/me` (`get_me`, `main.py:1528`) is the endpoint the web boot
uses to decide whether a session is live.

## Refresh and rotation

`POST /api/v1/auth/refresh` — `refresh_session` (`main.py:1184`):

1. The refresh token comes from the request body or from the
   `ai_refresh_token` cookie. Cookie use requires the CSRF check above;
   the stored-token (body) path does not. No token returns 401.
2. `decode_refresh_token` verifies the signature and expiry first, so the
   tenant is known before any database query protected by row-level
   security. A bad token returns 401.
3. The token family is locked (`_lock_refresh_token_family`,
   `main.py:1163`) so concurrent refresh/logout operations on the same
   family cannot race. An unknown token returns 401.
4. **Reuse detection:** presenting an already-revoked (already-rotated)
   refresh token revokes the entire family, records the audit event
   `auth.refresh_reuse_detected`, and returns 401 ("Refresh token reuse
   detected; session family revoked").
5. An expired stored token returns 401 ("Refresh token expired"); a user
   or tenant that is no longer active returns 403 `POLICY_DENIED`.
6. **Rotation:** a new refresh token is issued in the same family, the old
   row is marked revoked with `replaced_by_id` pointing at the new row,
   and a new access token is minted carrying the *current*
   `token_version`, so a refreshed session survives a password reset. The
   response returns the new token set and re-sets all three cookies, and
   records `auth.session.refreshed`.

The client retries a failed request once after a successful refresh, and
only once: `apiFetch` (`client.ts:265`) calls `tryRefreshSession`
(`client.ts:190`) on a 401 from a non-`/auth/` path, deduplicates
concurrent refreshes into one in-flight request, stores any new tokens,
and replays the original request. The refresh endpoint itself is never
auto-retried, and a 401 that survives refresh fires the
`a30:session-expired` event (`apps/web/src/api/sessionExpiry.ts`), which
returns the user to the login screen with the "session expired" banner.

## Logout and session management

`POST /api/v1/auth/logout` — `logout_session` (`main.py:1325`) revokes
the whole refresh-token family of the presented token, records
`auth.logout`, and clears the auth cookies. It always answers
`{status: "logged_out"}` and clears the cookies even when no usable token
was presented, so logout never fails on an already-dead session.

`POST /api/v1/auth/logout-all` (`make_logout_all`,
`apps/api/app/sessions_api.py:144`, registered at `main.py:5196`) revokes
every refresh family for the user and bumps `token_version`, which also
invalidates every outstanding access token immediately.

`GET /api/v1/auth/sessions` (`get_sessions`, `sessions_api.py:71`) lists
the caller's active sessions (one entry per refresh-token family, with
device, creation and expiry). `DELETE /api/v1/auth/sessions/{session_id}`
(`delete_session`, `sessions_api.py:78`) revokes one family; unknown,
foreign or already-revoked ids return 404 without leaking existence.

`POST /api/v1/auth/password/change` (`make_password_change`,
`sessions_api.py:162`) changes the caller's password and revokes every
*other* session, keeping the current one when it can be identified from
the refresh cookie or body token.

## Password reset signs the user out everywhere

`POST /api/v1/auth/password-reset/request` (`main.py:1405`) returns 202
with a generic response and, for a registered email, stores a reset token
in `password_reset_tokens` valid for 30 minutes and emails the reset link
in the background (`_deliver_password_reset_email`, `main.py:1385`).

`POST /api/v1/auth/password-reset/confirm` — `confirm_password_reset`
(`main.py:1456`) requires matching `password` and
`password_confirmation` (422 otherwise) and a token that exists, is
unused and unexpired (400 `INVALID_RESET_TOKEN` otherwise). On success it
consumes the token, sets the new password, bumps `token_version` by one,
revokes **all** of the user's refresh tokens in every tenant, marks every
other unused reset token used, and clears the auth cookies. The response
says "Password updated. Please sign in again." — every session, including
the browser that requested the reset, is signed out.

`AuthScreen` reset mode requests the link, or — when opened with a reset
token — lets the user choose a new password and returns to login mode on
success.

## Boot gating: the session hint and the probe

The full design lives in [Auth boot order](../auth-boot-order.md); the
short version, as the code does it today:

- `SessionHintMiddleware` (`apps/api/app/session_hint_mw.py`, registered
  at `main.py:426`) mirrors every response that sets `ai_access_token`
  with a JavaScript-readable `a30_session_hint=1` cookie (`Path=/`,
  `Max-Age` equal to the refresh-token TTL, same `SameSite`/`Secure` as
  the real cookies), and deletes the hint whenever `ai_access_token` is
  deleted. The hint carries no identity or token and is never a security
  boundary.
- The web boot (`apps/web/src/App.tsx:200`, `hasSessionHint`,
  `client.ts:161`) treats the hint cookie *or* stored localStorage tokens
  as "a session may exist". With neither, it first sends the always-200
  probe `GET /api/v1/auth/session-state`
  (`apps/api/app/session_state_api.py`: verifies the access or refresh
  cookie by signature and expiry only, no database, rotates nothing) and
  goes straight to the login screen when the probe reports no session —
  zero 401s. With a hint, it calls `GET /api/v1/me` as before.
- A 401 from `/me` clears the hint (`App.tsx:231`), so the next boot
  skips cleanly; a network error or 5xx keeps the hint and offers a retry
  (`App.tsx:236`).

## Expiry at a glance

| Item | Lifetime | Where it is set |
| --- | --- | --- |
| Access token | 15 min default | `config.py:20` (`ACCESS_TOKEN_TTL_SECONDS`) |
| Refresh token | 30 days default | `config.py:21` (`REFRESH_TOKEN_TTL_SECONDS`) |
| Session-hint cookie | refresh-token TTL | `session_hint_mw.py` |
| Email sign-in code | 10 min, single-use | `main.py:848` |
| Registration code | 10 min, single-use, 5 attempts | `main.py:544,605` |
| Google OAuth state | 10 min (600 s) | `google_signin.py:25` |
| Google hand-off ticket | 2 min, single-use | `main.py:983` |
| Password-reset token | 30 min, single-use | `main.py:1441` (insert) |

All lifetimes are defaults overridable by environment; the values above
are what the code uses when no env override is set.
