# transactional_mail — transactional mail routing

Source: `apps/api/app/services/transactional_mail.py` (432 lines)
Base commit: `35575ad`

## What it does

Routes all platform transactional mail through one channel cascade, defined in
`_send_with_channels`: Gmail API first, then SMTP, then a log-only fallback.
The module docstring states the reason: Render's free tier blocks outbound
SMTP ports, so the primary path is the Gmail API (HTTPS) through the owner's
OAuth connection with the `gmail.send` scope; SMTP env config is honoured
until that connection exists (works off-Render and on paid tiers), and
development falls back to logging the code so the flow stays testable.

Every send returns the channel used: `"gmail"`, `"smtp"`, or `"log"`.
Strict sends (`deliver_login_code`, `deliver_password_reset`) raise
`RuntimeError` in staging/production when no channel works, so the caller can
invalidate the code or token. Non-strict sends (`deliver_welcome_email`) fall
back to the log channel and never raise.

## Public entry points

| Function | Kind | Strict | Purpose |
| --- | --- | --- | --- |
| `deliver_login_code(conn, *, recipient, display_name, code, purpose="login")` | `login_code`, or `register_code` when `purpose="register"` | Yes | One-time login / registration code. Message built by `_build_login_code_message`. |
| `deliver_password_reset(conn, *, recipient, display_name, reset_url)` | `password_reset` | Yes | Password-reset link. Template `password_reset` via `render_template`. |
| `deliver_welcome_email(conn, *, recipient, display_name, tenant_name)` | `welcome` | No | Post-registration welcome mail (Arabic template). A lost welcome mail must not fail registration. |
| `reset_delivery_configured()` | — | — | `True` when at least one channel can deliver a reset mail: SMTP configured (`is_email_configured`) or the owner's Gmail token exists. |
| `public_app_url()` | — | — | `PUBLIC_APP_URL` stripped of whitespace and trailing `/`; empty string when unconfigured. Used to build the reset link. |
| `owner_gmail_token(force_refresh=False)` | — | — | Owner's Gmail send token, resolved under the owner's tenant context (see below). |
| `gmail_connection_token(conn)` | — | — | Public wrapper around `_gmail_connection_token`. |
| `build_plain_message(sender, recipient, subject, body)` | — | — | General-purpose plain-text `EmailMessage` (compose + owner-approved sends). |
| `send_with_retry(send_fn, *, sleep=None)` | — | — | Runs `send_fn()` with backoff retries (G09). Returns `True`/`False`. |
| `check_mail_rate_guard(conn, *, recipient, kind)` | — | — | Send throttle (G04). Raises `MailRateLimitedError` when over the limit; never raises on lookup failure. |

## Channel cascade (`_send_with_channels`)

1. **Gmail API.** Token from `_gmail_connection_token(conn)` or
   `owner_gmail_token()`; message sent by `_send_via_gmail_api` (POST to
   `GMAIL_SEND_URL`, `https://gmail.googleapis.com/gmail/v1/users/me/messages/send`,
   base64url-encoded raw message, 15 s timeout, 2xx = success).
   The send is wrapped in `send_with_retry`. If the Gmail send fails, one
   forced token refresh is tried (`_gmail_connection_token(..., force_refresh=True)`
   / `owner_gmail_token(force_refresh=True)`) and the send retried once, because
   a stored access token can be rejected (401) while its `expires_at` still
   looks valid.
2. **SMTP.** Only if `is_email_configured()` (from `app.email`); config from
   `_required_config()`; `SMTP_SSL` when configured, otherwise `SMTP` with
   optional `STARTTLS`, login when a username is set, 10 s timeout.
3. **Log channel.** In staging/production with `strict=True`, raises
   `RuntimeError("No transactional mail channel available for {kind} delivery")`.
   Otherwise logs the kind and `log_context`; the log line records only the
   recipient's domain, never the local part.

## Token handling

- `_gmail_connection_token(conn, force_refresh=False)`: selects the newest
  non-revoked `oauth_tokens` row for provider `'google'` whose scopes contain
  `gmail.send` (`CAST(scopes AS TEXT) LIKE '%gmail.send%'`). If the token is
  expired and a refresh token exists, refreshes it; if expired with no refresh
  token, logs an error and returns `None`. Returns `None` (not an exception)
  when the query fails or decryption fails.
- `_refresh_gmail_token(conn, row)`: POSTs `grant_type=refresh_token` to
  `GMAIL_TOKEN_URL` (`https://oauth2.googleapis.com/token`) with
  `GOOGLE_OAUTH_CLIENT_ID` / `GOOGLE_OAUTH_CLIENT_SECRET` from the environment
  and the decrypted refresh token; on success persists the new encrypted
  access token, `expires_at` (from `expires_in`, default 3600 s) and
  `rotated_at` to `oauth_tokens`. Returns `None` when client id/secret are
  missing, the request fails, or no `access_token` is returned.
- `owner_gmail_token(force_refresh=False)`: `oauth_tokens` is FORCE-RLS, so a
  plain session sees no rows. It reads `A30_MAIL_FROM`, finds that sender in
  `users`, finds their active `tenant_memberships` row, then queries inside a
  tenant-scoped `db_session(tenant_id=...)`. Returns `None` when
  `A30_MAIL_FROM` is empty, the user is not found, or there is no active
  membership.

## Rate guard and retries

- `check_mail_rate_guard(conn, *, recipient, kind)` (G04): per rolling hour,
  `A30_MAIL_RATE_PER_RECIPIENT_HOUR` (default 10) across all kinds and
  `A30_MAIL_RATE_PER_KIND_HOUR` (default 5) for one kind to one recipient,
  counted from `mail_deliveries` rows with `status = 'sent'`. A limit of 0
  disables that dimension; both 0 disables the guard. `conn is None` skips
  the guard.
- `_retry_delays()` (G09): `A30_MAIL_RETRY_ATTEMPTS` (default 3 total tries),
  `A30_MAIL_RETRY_BASE_DELAY` (default 1.0 s, doubling per retry). A malformed
  base delay falls back to 1.0 s so mail never breaks sign-in / reset.
- `MailRateLimitedError` (`RuntimeError` subclass) is raised when the guard
  refuses a send.

## What it reads and writes

Reads:

- Environment: `A30_MAIL_FROM` (no built-in default — mail must originate from
  the owner's address), `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`,
  `PUBLIC_APP_URL`, `APP_ENV`, `A30_MAIL_RETRY_ATTEMPTS`,
  `A30_MAIL_RETRY_BASE_DELAY`, `A30_MAIL_RATE_PER_RECIPIENT_HOUR`,
  `A30_MAIL_RATE_PER_KIND_HOUR`. SMTP settings are read by `app.email`
  (`_required_config` / `is_email_configured`), not here.
- Database: `oauth_tokens` (Gmail send connection), `users` and
  `tenant_memberships` (in `owner_gmail_token`), `mail_deliveries` counts (in
  `check_mail_rate_guard`).
- Templates: `app.services.mail_templates.render_template` for `login_code`,
  `password_reset`, and `welcome`.
- Helpers: `app.helpers` (`is_past`, `utc_after`, `utc_now`),
  `app.services.crypto_vault` (`decrypt_secret`, `encrypt_secret`),
  `app.db.db_session`.

Writes:

- Database: `_refresh_gmail_token` updates `oauth_tokens`
  (`access_token_enc`, `expires_at`, `rotated_at`) for the connection row.
- Network: Gmail API send endpoint and Google OAuth token endpoint (above).
- This module does **not** write `mail_deliveries` itself. Callers in
  `app/main.py` record every attempt via `_record_mail_delivery` (insert into
  `mail_deliveries` with `recipient`, `kind`, `channel`, `status`, `error`).

## Callers (all in `apps/api/app/main.py`)

- `deliver_login_code` imported at the top of `main.py` (with
  `deliver_password_reset`, `deliver_welcome_email`, `public_app_url`,
  `reset_delivery_configured`).
- `_deliver_registration_code` — `deliver_login_code(..., purpose="register")`
  for `POST /api/v1/auth/register/code`; on failure marks the code consumed
  and records a failed delivery.
- `_deliver_login_code` — `deliver_login_code(...)` for the email-code login
  flow (background task); on failure invalidates the code (`consumed_at`) and
  records a failed delivery.
- `_deliver_welcome` — `deliver_welcome_email(...)` after registration
  (background task, G02); never raises.
- `_deliver_password_reset_email` — `deliver_password_reset(...)` with
  `reset_url` built from `public_app_url()`; raises when `PUBLIC_APP_URL` is
  unconfigured; on failure invalidates the reset token.
- Password-reset request endpoint — `reset_delivery_configured()` gates the
  request with 503 `SERVICE_UNAVAILABLE` when no channel is configured.
- `admin_gmail_send` (`POST /api/v1/admin/gmail/send`, super-admin only) —
  imports `_send_via_gmail_api`, `build_plain_message`,
  `gmail_connection_token`, and `owner_gmail_token` locally; owner-only
  (recipient check against the lockdown allowlist), records the attempt in
  `mail_deliveries` with kind `compose`, and does **not** go through
  `_send_with_channels` (no SMTP fallback, no rate guard, no retry).

## Tests that cover it

No dedicated test file for this module was found (see Review notes). It is
exercised indirectly, with the deliver functions mocked at the `app.main`
import site — so these tests do **not** execute `transactional_mail.py` code:

- `tests/unit/test_email_code_cooldown_s02.py` —
  `TestEmailCodeCooldown` patches `app.main.deliver_login_code`
  (return `"log"`): `test_second_request_inside_cooldown_sends_nothing_new`,
  `test_request_after_cooldown_issues_new_code`,
  `test_response_stays_generic_during_cooldown`.
- `tests/security/test_password_reset.py` — patches
  `app.main.deliver_password_reset` (return `"log"`, or
  `side_effect=RuntimeError("smtp down")`):
  `test_request_is_non_enumerating_and_stores_only_token_digest`,
  `test_reset_changes_password_revokes_refresh_and_token_is_single_use`,
  `test_expired_token_and_mismatched_password_are_rejected`,
  `test_failed_email_delivery_invalidates_the_token` (the last one checks the
  caller invalidates the token when delivery raises; the raise comes from the
  mock, not from this module).

No test was found that calls `send_with_retry`, `check_mail_rate_guard`,
`_send_with_channels`, `_refresh_gmail_token`, or the Gmail/SMTP channels
directly. Tests were read, not run; no test result is claimed here.
