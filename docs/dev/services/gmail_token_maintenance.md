# Gmail token maintenance (`apps/api/app/services/gmail_token_maintenance.py`)

G01: the scheduled job that keeps the owner's `gmail.send` Google
connection alive and warns before it dies. One file, 174 lines. Verified
against main `0ac4617a` (2026-12-05).

## Why it exists

Google OAuth consent in "Testing" mode expires refresh tokens after 7
days (`_CONSENT_DAYS = 7`, `gmail_token_maintenance.py:29`), so the
Gmail-backed transactional mail path (sign-in codes, password resets)
silently falls over unless someone reconnects.

## What it does

`run_gmail_token_maintenance(warn_days=None)`
(`gmail_token_maintenance.py:90`) walks every live Google token whose
scopes include `gmail.send`:

1. `oauth_tokens` is FORCE-RLS, so the scan lists active tenants in a bare
   session, then reads tokens per tenant inside tenant-scoped sessions
   (`gmail_token_maintenance.py:100-119`); a bare session would see zero
   rows on Postgres.
2. An expired access token with a refresh token is refreshed immediately,
   reusing `transactional_mail._refresh_gmail_token`
   (`gmail_token_maintenance.py:137-142`).
3. A failed refresh, an expired token with no refresh token, or consent
   expiring within the warn window produces one inbox notification per
   day (`_notify_once_daily`, `gmail_token_maintenance.py:57`): deduped
   on `payload.kind` + today's date, skipped when the user disabled the
   `gmail_token_maintenance` notification type, and flagged `quiet`
   during quiet hours.

The warn window is `A30_GMAIL_EXPIRY_WARN_DAYS`, default 2 days
(`_warn_days`, `gmail_token_maintenance.py:32`). `_days_until`
(`gmail_token_maintenance.py:41`) parses both PG `datetime` values and
SQLite ISO text, returning `None` for anything unparseable (treated as
"no alert").

The function never raises — every per-tenant and per-row failure is
logged and skipped — and returns counters `{"scanned", "refreshed",
"refresh_failed", "expiry_alerts", "failure_alerts"}`.

## What calls it

- The worker loop: `run_gmail_maintenance_safely`
  (`apps/worker/worker/main.py:857`) every
  `A30_GMAIL_MAINTENANCE_INTERVAL_SECONDS` (default 21600). See
  [worker/main.md](../worker/main.md).
- `scripts/gmail_token_maintenance.py` for a manual/scheduled run
  outside the worker.
