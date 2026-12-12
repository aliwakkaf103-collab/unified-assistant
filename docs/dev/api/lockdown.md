# lockdown — temporary access lockdown

Source module: `apps/api/app/lockdown.py` (3 functions, no routes, no
database or file access). Verified against current `main`
(`8e3e5e4c94d3e37ae9bada51e2bb41c3cce29d25`); task base is `9f75c92`.

## What it does

A temporary access lockdown: while it is on, only accounts on the
allowlist may register, log in, or use authenticated endpoints. Its
stated purpose is to hold multi-user access closed while multi-user
isolation and admin scoping are verified. There is no in-app toggle and
no dashboard switch; it is controlled only by environment variables.

Source: `lockdown.py` module docstring.

## Functions

All three functions read environment variables only; none of them reads
or writes the database, the filesystem, or any other state.

- `lockdown_enabled()` — returns `True` when the lockdown is on. If
  `A30_LOCKDOWN` is set, it is on exactly when the value (stripped,
  lowercased) is `1`, `true`, or `yes`. If `A30_LOCKDOWN` is unset, it
  is on exactly when `APP_ENV` (default `development`) is `production`
  or `staging`, so it defaults ON in production/staging and OFF in
  development/tests.
- `allowed_emails()` — returns the allowlist as a set of lowercased,
  stripped addresses, parsed from `A30_LOCKDOWN_ALLOWED_EMAILS`
  (comma-separated). The module default is empty (`_DEFAULT_ALLOWED =
  ""`): with the lockdown on and the variable unset, nobody is allowed
  (fail closed). There is no built-in owner address.
- `email_allowed(email)` — returns `True` when the lockdown is off
  (`lockdown_enabled()` is `False`); otherwise returns `True` only when
  the stripped, lowercased address is in `allowed_emails()`.

## Routes and entry points

The module defines no routes. It is a helper used by the routes and
guards below; every claim in this section names the calling function.

### Public status

- `GET /api/v1/public/status` — `public_status()` in `main.py` returns
  `{"frozen": bool(lockdown_enabled())}`. Unauthenticated; it is the
  only place `lockdown_enabled()` is called directly, and the only
  endpoint that exposes the lockdown state.

### Registration and login (`email_allowed()`)

`main.py` calls `email_allowed()` in these handlers:

- `POST /api/v1/auth/register/code` — `request_registration_code()`:
  when `email_allowed(email)` is true, registration is open for that
  address and no invite code is needed.
- `POST /api/v1/auth/register` — `register_account()`: when
  `email_allowed(email)` is false and no valid invite code is supplied,
  raises `403 REGISTRATION_CLOSED` ("Registration is temporarily
  closed").
- `POST /api/v1/auth/session` — `create_session()`: when
  `email_allowed(user["email"])` is false and the user was not invited,
  raises `403 ACCESS_LOCKED` ("Access is temporarily restricted").
- `POST /api/v1/auth/email-code/request` — `request_email_code()`:
  allows the code to be issued when `email_allowed(...)` is true or the
  user was invited.
- `POST /api/v1/auth/email-code/verify` — `verify_email_code()`:
  raises `403 ACCESS_LOCKED` when the user is not allowlisted and not
  invited.
- `GET /api/v1/auth/google/callback` — `google_signin_redirect()`:
  redirects back with `google_error="locked"` (existing user, not
  allowlisted, not invited) or `google_error="closed"` (new user, not
  allowlisted).
- `POST /api/v1/auth/google/callback` — `google_signin_callback()`:
  raises `403 REGISTRATION_CLOSED` for an unknown Google identity and
  `403 ACCESS_LOCKED` for a known non-allowlisted, non-invited user.

Note the invited-user bypass: in the login flows above, a user whose
`invited` flag is set passes the check even when not allowlisted
(`email_allowed(...) and not user["invited"]` pattern). Registration
still requires a valid invite code when not allowlisted.

### Authenticated-endpoint guard

- `get_current_context()` in `deps.py` — the dependency behind
  authenticated endpoints — raises `403 ACCESS_LOCKED` when
  `email_allowed(...)` is false and the user was not invited. This is
  how the lockdown closes authenticated endpoints, not only login.

### Owner allowlist (`allowed_emails()`), independent of the switch

`allowed_emails()` is also used as a platform-owner gate that stays
owner-only even after the lockdown is lifted, because it checks the
allowlist directly instead of `lockdown_enabled()`:

- `_require_owner_allowlist()` in `main.py` — raises `403
  POLICY_DENIED` ("Owner account only") unless the caller's email is in
  `allowed_emails()`. Called by `create_invite()` (`POST
  /api/v1/admin/invites`), `list_invites()` (`GET /api/v1/admin/invites`),
  and `revoke_invite()` (`POST
  /api/v1/admin/invites/{invite_id}/revoke`).
- `GET /api/v1/admin/accounts` — `list_accounts()` in `main.py`: same
  direct allowlist check.
- `GET /api/v1/admin/health` — `admin_health()` in `main.py`: same
  direct allowlist check.
- `DELETE /api/v1/admin/accounts/{user_id}` —
  `admin_delete_account()` in `main.py`: same check for the caller, and
  refuses with `409 CONFLICT` ("Cannot delete an owner-allowlisted
  account") when the target account is itself allowlisted.
- `POST /api/v1/admin/gmail/send` — `admin_gmail_send()` in `main.py`:
  same direct allowlist check in its own handler.
- `GET /api/v1/admin/email-log` and `POST
  /api/v1/admin/email-log/retry-failed` — `admin_email_log()` and
  `admin_email_retry_failed()` in `main.py` via `_require_owner_conn()`:
  same direct allowlist check.
- `GET /api/v1/admin/audit-export` — `_require_owner()` in
  `audit_export.py` (registered by `register_audit_export()`): same
  direct allowlist check.
- `require_tier()` in `deps.py` — an account on the allowlist counts as
  `super_admin` even if its `users.access_tier` was never promoted.
- `init_db()` in `db.py` — on SQLite only, when adding the
  `access_tier` column, promotes every allowlisted address to
  `super_admin` (`UPDATE users SET access_tier = 'super_admin' WHERE
  lower(email) = ?`).
- `PATCH /api/v1/tenants/{tenant_id}/members/{user_id}/role` —
  `member_roles_api.py` does not import this module; it reaches the
  allowlist indirectly through `main._require_owner_allowlist()` (late
  import in that module).
- `GET /api/v1/conversations/{conversation_id}/export` —
  `_persona_for_user()` in `main.py` uses `allowed_emails()` only to
  decide whether the chat user gets the owner persona, not to gate
  access.

## What it reads and writes

- Reads: environment variables `A30_LOCKDOWN`, `APP_ENV`, and
  `A30_LOCKDOWN_ALLOWED_EMAILS` (via `lockdown_enabled()` and
  `allowed_emails()`). Nothing else.
- Writes: nothing. The module has no database, file, network, or cache
  writes; all writes attributed to the lockdown (the `access_tier`
  promotion) happen in `db.py` `init_db()`, not here.
- No other module is imported: the only import is `os`
  (`lockdown.py`).

## Tests

No Python test file imports `app.lockdown` or calls
`lockdown_enabled()`, `email_allowed()`, or `allowed_emails()` directly.
Checked: the two lockdown-named test files, five auth/security test
files (`test_admin_authz_matrix_b6.py`,
`test_wave678_authz_gaps.py`,
`test_auth_and_security_p1_2.py`, `test_smoke_with_auth_h01.py`,
`test_web_auth_register_success.py`), and 14 further test files whose
names mention register, session, login, frozen, owner, or allowlist —
no hits in any of them. The full test suite was not grepped file by
file, so a direct test elsewhere cannot be ruled out from this check
alone.

Indirect coverage only:

- `tests/unit/test_web_lockdown_panel.py` —
  `test_lockdown_panel_exists_and_reads_public_status()` asserts the
  web panel reads `GET /api/v1/public/status` and the `frozen` field,
  which is the output of `lockdown_enabled()` via `public_status()`.
  The other tests in that file cover the panel's read-only design and
  translations, not this module.
- `tests/unit/test_web_alert_lockdown.py` — asserts alert markup in the
  web `LockdownStatusPanel.tsx` component; it does not exercise this
  module.

Related, not this module: the web status panel
(`apps/web/src/admin/security/LockdownStatusPanel.tsx`) and the operator
quick card (`docs/handover/LOCKDOWN_QUICK_CARD.md`).

## Pitfalls for readers

- The allowlist and the switch are independent: `email_allowed()`
  enforces the switch, while the admin routes above enforce the
  allowlist even when the switch is off.
- Two locals in `main.py` are also named `email_allowed` but are not
  this module's function: the rate-limiter results in
  `request_email_code()` and `request_password_reset()`. Do not confuse
  them with the imported `email_allowed()` from `app.lockdown`.
- Empty allowlist + lockdown on means nobody can register or log in
  (fail closed), including the owner, until `A30_LOCKDOWN_ALLOWED_EMAILS`
  is set.
