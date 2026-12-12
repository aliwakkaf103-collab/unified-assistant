# admin_purge — owner-only account purge (PostgreSQL)

Source: `apps/api/app/services/admin_purge.py` (147 lines) at base commit `35575ad`.
All claims below are checked against that file; each section names the function it describes.

## What it does

`admin_purge.py` hard-deletes a user account and every tenant that user alone
belongs to. Shared tenants are left in place; the user's references inside them
are detached instead. The module docstring states the two design constraints
that shape the code: FORCE-RLS tables hide other tenants' rows, so each tenant
is purged inside a tenant-scoped context, and tables are discovered from
`information_schema` and deleted with savepoints in repeated passes so
foreign-key order never matters.

There is no self-service delete here: the module exposes no route and no
`DELETE /me` handler. Its only entry point from the API is the owner-only
admin endpoint described below.

## Functions

| Function | What it does |
| --- | --- |
| `_tables_with_column(conn, column)` | Returns the sorted names of `public` base tables having the given column, from `information_schema.columns` joined to `information_schema.tables`. |
| `_delete_where(conn, tables, column, value)` | Deletes rows matching `column = value` from each table, one savepoint (`purge_sp`) per table; a table whose delete fails is rolled back to its savepoint and returned in the pending list for a later pass. |
| `user_reference_columns(conn)` | Returns every single-column foreign key pointing at `users(id)` — table, column, nullability — from the live `pg_catalog` (`pg_constraint` / `pg_class` / `pg_attribute`), sorted by table then column. |
| `detach_user_references(conn, user_id)` | Inside the current tenant context, detaches the user's references in shared tenants: deletes rows for `_OWNED_ROWS` (`memory_items.owner_user_id`) and for NOT NULL columns, and sets nullable columns to `NULL`. Columns in `_DELETED_BY_VALUE` (`user_id`, `owner_id`, `created_by`) are skipped — `purge_user` deletes those by value. A failure on one table is rolled back to its savepoint (`detach_sp`), logged with `logger.warning`, and skipped. |
| `purge_tenant(conn, tenant_id)` | Sets the tenant context, then deletes every `tenant_id` table except `tenants` and `audit_events` via `_delete_where` in up to `MAX_PASSES` (8) passes; raises `RuntimeError` if any table still cannot be purged. `audit_events` is append-only (the app role has no DELETE and a trigger forbids it), so it is never purged: if audit rows exist for the tenant, the tenant row is tombstoned (`name`/`slug` become `deleted-<first 12 hex chars of the id>`, `status = 'deleted'`) instead of deleted; otherwise the tenant row is deleted. |
| `purge_user(conn, user_id, email)` | Deletes the user's solo tenants and the user row; shared tenants are left. See "Flow" below. |

## Flow — `purge_user`

1. Lists all tenant ids (`SELECT id FROM tenants`), then probes each one with
   `set_tenant_context` (FORCE RLS hides memberships without a tenant context)
   to find the user's memberships and whether each tenant is solo (at most one
   member).
2. For every membership: sets the tenant context; if the tenant is shared,
   calls `detach_user_references`; then deletes the membership row from
   `tenant_memberships`.
3. For every solo tenant, calls `purge_tenant`, re-setting the user context
   (`set_user_context`) after each one.
4. Deletes `email_login_codes` for the user's email and `mail_deliveries`
   whose recipient matches the email case-insensitively (the module comment
   notes `mail_deliveries` has no user or tenant key, only the recipient
   address, and that an error text can echo it).
5. Deletes the user's rows by value for each of `user_id`, `owner_id`,
   `created_by` across all tables having those columns (except `users`
   itself), again in up to 8 passes per column via `_delete_where`.
6. Deletes the user row (`DELETE FROM users WHERE id = ?`).

Note the ordering: step 5 runs after the solo tenants are purged, and the
`users` row itself is deleted last, so foreign keys into `users(id)` are
cleared before the final delete.

## Entry points and callers

- The only caller found is `admin_delete_account` in `apps/api/app/main.py`
  (`DELETE /api/v1/admin/accounts/{user_id}`), which imports `purge_user`
  lazily (`from app.services.admin_purge import purge_user`) and calls it only
  when the connection dialect is `postgresql`. `purge_tenant` and
  `detach_user_references` are called only from inside this module
  (`purge_user` calls both; `detach_user_references` calls
  `user_reference_columns`).
- The endpoint is owner-only: the caller must be on the lockdown allowlist
  (`allowed_emails()`), the target must exist (404 otherwise), and an
  allowlisted target is refused with 409 so the owner can never lock
  themselves out.
- On any exception from `purge_user`, the endpoint falls back to disabling
  the account instead of deleting it: `UPDATE users SET status = 'disabled'`,
  plus deleting the user's `refresh_tokens` and `email_login_codes`, and
  returns `{"deleted": false, "disabled": true}`. The endpoint comment notes
  the reason: audit rows are immutable, so a tenant with audit history cannot
  be hard-deleted. (In practice `purge_tenant` tombstones such tenants rather
  than raising, so the fallback is reached only when some other table still
  cannot be purged after 8 passes and `purge_tenant` raises `RuntimeError`.)
- The non-PostgreSQL branch of the endpoint does its own inline deletes
  (`tenant_memberships`, `notifications`, `email_login_codes`,
  `refresh_tokens`, `users`) inside a savepoint, with the same disable
  fallback; it does not call this module.

## What it reads and writes

Reads (all via the passed connection `conn`):

- `information_schema.columns` / `information_schema.tables`
  (`_tables_with_column`); `pg_constraint` / `pg_class` / `pg_namespace` /
  `pg_attribute` (`user_reference_columns`).
- `tenants` (all ids, then the row itself in `purge_tenant`),
  `tenant_memberships` (membership probe and per-tenant member count),
  `audit_events` (row count per tenant in `purge_tenant`).

Writes (deletes unless noted):

- Per-tenant: every table with a `tenant_id` column except `tenants` and
  `audit_events`; `tenants` row deleted, or tombstoned (update) when audit
  rows exist.
- Per-user in shared tenants: `detach_user_references` deletes
  `memory_items` rows owned by the user and rows whose NOT NULL author column
  is the user, and NULLs nullable reviewer/approver columns.
- Account-wide: `tenant_memberships`, `email_login_codes`,
  `mail_deliveries` (by recipient email), every table with `user_id` /
  `owner_id` / `created_by` columns except `users`, and finally the `users`
  row.
- Never written: `audit_events` (append-only; see `purge_tenant`).

No audit event is recorded by this module itself, and the calling endpoint
`admin_delete_account` records none either — a purge leaves no audit trail
beyond the surviving `audit_events` rows that forced a tombstone.

## Tests that cover it

No test file for this module was found at base `35575ad`: `apps/api/tests/test_admin_purge.py`
returns 404, as do `test_purge.py`, `test_admin.py`, `test_account_purge.py`,
`test_delete_me.py`, `test_admin_delete_account.py`,
`test_admin_accounts.py`, `test_admin_delete.py`, `test_purge_user.py`,
`test_services_admin_purge.py` and `test_admin_purge_user.py`. A directory
listing of `apps/api/tests/` could not be obtained because the GitHub API
returned a rate-limit error, so coverage by a differently named test file
cannot be ruled out from the fetched sources. No test was run for this page;
no test result is claimed.
