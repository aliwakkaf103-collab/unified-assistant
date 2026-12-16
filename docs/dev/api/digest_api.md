# Daily digest API

Developer page for `apps/api/app/digest_api.py` (P03 daily digest as an
in-app notification). Base commit `9f75c92`; source verified against current
main `8e3e5e4c94d3e37ae9bada51e2bb41c3cce29d25`.

## What it does

`register_digest()` registers one route that creates at most one digest
notification per user per UTC day: the number of tasks completed today plus
the number of approvals still pending. A repeat call the same day returns
the existing digest instead of duplicating it, and users who disabled the
`daily_digest` type in notification prefs get `created=false` and nothing
is written. In-app only — no email, no push. Source: module docstring and
`register_digest()` / `daily_digest()` in `apps/api/app/digest_api.py`.

## Routes

| Method and path | Handler | Permission |
| --- | --- | --- |
| `POST /api/v1/digest/daily` | `daily_digest()` (defined inside `register_digest()`) | `notification:read` via `require_perm()` |

Route summary: "Create (or return) today's digest notification (P03)",
tag `Notifications`. Source: `register_digest()`.

## Entry points

| Function | What it does |
| --- | --- |
| `register_digest(app)` | The only public entry point. Registers `POST /api/v1/digest/daily` on the FastAPI app. Called once from `app/main.py` (`register_digest(app)`). |
| `daily_digest(request, ctx)` | The route handler. Resolves the caller's tenant/user from `TenantContext` (via `require_perm("notification:read")`), then runs the create-or-return flow below. |

`daily_digest()` flow, in order:

1. `today = utc_now()[:10]` — the UTC date. A per-user local day is not
   used: the code comment notes a stored timezone would be needed and "we
   do not have yet".
2. Read `notification_prefs` for this tenant/user and type
   `daily_digest`. If a row exists with `enabled` false, return
   `{"created": false, "reason": "disabled", "digest_date": today}` and
   write nothing.
3. Read `notifications` for an existing `daily_digest` row for this
   tenant/user whose payload contains `"digest_date": "<today>"`. If one
   exists, return `{"created": false, "reason": "already_sent", ...}` with
   the existing notification's id, title, body and `created_at`.
4. Count today's completed tasks and pending approvals (see Reads below).
5. Read `pref_lang` from `user_settings` (default `"en"`), pick the copy
   from `_DIGEST_STRINGS`, and insert one `daily_digest` row into
   `notifications`.
6. Return HTTP 201 with `{"created": true, "digest_date": today,
   "tasks_completed": ..., "approvals_pending": ..., "notification": {...}}`.

All responses go through `ok_response()` (`app/envelope.py`).
Source: `daily_digest()`.

## What calls it

- `app/main.py` imports `register_digest` from `app.digest_api` and calls
  `register_digest(app)` at startup, so the route is part of the main API
  app.
- The HTTP caller is the app: per the module docstring, "the app calls it
  on first open of the day". No web-app call site was verified in code for
  this page — the docstring is the only source for that claim.

## Reads and writes

Reads (all via `db_session(tenant_id=ctx.tenant_id)` from `app/db.py`,
inside `daily_digest()`):

| Table | Query | Purpose |
| --- | --- | --- |
| `notification_prefs` | `enabled` where `notification_type = 'daily_digest'` | Step 2: honour an opt-out. |
| `notifications` | Existing `daily_digest` row whose payload contains today's `digest_date` | Step 3: one digest per user per UTC day. |
| `tasks` | `count(*)` where `status = 'completed'` and `updated_at >= today` | Tasks completed today. |
| `approval_requests` | `count(*)` where `status = 'pending'` | Approvals still pending. |
| `user_settings` | `value` where `key = 'pref_lang'` | Digest language; `"en"` when unset. |

Writes (inside `daily_digest()`):

| Table | What is written |
| --- | --- |
| `notifications` | One row per new digest: new `uuid4()` id, `notification_type = 'daily_digest'`, title/body from `_DIGEST_STRINGS`, payload `{"digest_date": today, "tasks_completed": ..., "approvals_pending": ...}` (via `json_param()`), `read_at = NULL`, `created_at = utc_now()`. No other table is written. |

## Copy and language

`_DIGEST_STRINGS` holds the title/body for `"en"` and `"ar"`. English is
the default and, per the module comment, byte-identical to the pre-i18n
strings; the Arabic wording is a Levantine-voice placeholder pending the owner's
review (`docs/AR_WAVE678_WORDING.md`). An unknown `pref_lang` value falls
back to English (`_DIGEST_STRINGS.get(lang, _DIGEST_STRINGS["en"])`).
Source: `_DIGEST_STRINGS` and `daily_digest()`.

## Tests

Covered by three unit-test files, all exercising the route through
`TestClient(app)` with `app` imported from `app.main` (they do not import
`digest_api` directly):

| File | Tests |
| --- | --- |
| `tests/unit/test_wave7_daily_digest.py` | `test_creates_once_per_day_with_counts`, `test_disabled_pref_suppresses`, `test_unauthenticated_rejected` |
| `tests/unit/test_wave7_daily_digest_i18n.py` | `test_arabic_pref_gets_arabic_digest`, `test_default_and_explicit_en_stay_english` |
| `tests/unit/test_wave7_daily_digest_isolation.py` | `test_digests_are_isolated_per_user_and_tenant` |

`tests/unit/test_security_digest.py` is about
`apps/api/app/services/security_digest.py`, not this module. No other test
file in `tests/` names this module. The tests were read, not run, for this
page — no pass/fail claim is made here.

## Open points

- The "app calls it on first open of the day" caller is stated only in the
  module docstring; no web-app call site was verified in code.
- The digest day is UTC, not the user's local day (stored timezone not
  available yet — code comment in `daily_digest()`).
- The Arabic copy is a placeholder pending the owner's review (module comment).
