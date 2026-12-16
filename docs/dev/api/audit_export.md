# Audit export (`audit_export.py`)

Owner-only export of the audit log as a CSV download, capped at 5,000 rows.
Source module: `apps/api/app/audit_export.py` (S26). All paths below are
relative to the platform root
(`01_Projects/A30_AI_Executive/Implementation/AI-Platform/`), and every
claim cites the function it was checked against. Verified against base
commit `9f75c92` and current main `8e3e5e4c` — the module is identical at
both commits.

## What it does

The module exports rows from the `audit_events` table as CSV for the
caller's active tenant only, newest first. It is read-only: it issues no
`INSERT`, `UPDATE`, or `DELETE`. The export is owner-only, enforced by two
independent checks (see "Access control" below).

## Entry point

- `GET /api/v1/admin/audit-export` — registered by
  `register_audit_export` (`apps/api/app/audit_export.py`, lines 41-42),
  tag `Admin`, summary "Export the audit log as CSV (owner only, capped)".
- Query parameters, in `admin_audit_export` (lines 43-48):
  - `limit` — default `1000`, minimum `1`, maximum `EXPORT_MAX_ROWS`
    (`5000`, line 21). A value above the cap fails FastAPI validation
    with 422.
  - `action` — optional exact-match filter on the `action` column; when
    absent, all actions are exported.
- Response, in `admin_audit_export` (lines 59-63): a `PlainTextResponse`
  with media type `text/csv; charset=utf-8` and header
  `Content-Disposition: attachment; filename=audit-export.csv`, so the
  browser downloads it as a file.
- The handler accepts a `request: Request` parameter but never uses it.

## Functions

- `_require_owner` (lines 25-30) — the explicit owner check: sets the
  database user context, reads the caller's email with
  `SELECT email FROM users WHERE id = ?`, and raises `ApiError(403,
  "POLICY_DENIED", "Owner account only")` unless the email is in
  `allowed_emails()`.
- `build_csv` (lines 32-38) — renders rows as CSV with `csv.writer`
  (`lineterminator="\n"`). The header is `COLUMNS` (line 22): `occurred_at`,
  `actor_type`, `actor_id`, `action`, `resource_type`, `resource_id`,
  `outcome`, `correlation_id`, `metadata`. `None` values become empty
  strings; all other values are stringified. Commas and quotes inside
  values are escaped by the `csv` module.
- `register_audit_export` (lines 41-63) — takes the FastAPI app and a
  `require_tier` callable, and registers the route above. Its inner
  handler `admin_audit_export` (lines 43-63) does the work.
- `EXPORT_MAX_ROWS = 5000` (line 21) is the hard row cap; `COLUMNS`
  (line 22) is the fixed nine-column output schema.

## Access control

Two layers, both must pass:

1. The route dependency `require_tier("super_admin")`
   (`apps/api/app/deps.py`, `require_tier`, lines 140-167) — requires at
   least the `super_admin` tier, with a fallback that treats an account
   whose email is on the platform owner allowlist as `super_admin`.
2. `_require_owner` (`apps/api/app/audit_export.py`, lines 25-30) —
   re-checks the caller's email against `allowed_emails()`
   (`apps/api/app/lockdown.py`, `allowed_emails`, lines 26-29), which
   reads the `A30_LOCKDOWN_ALLOWED_EMAILS` environment variable. A
   non-owner gets 403 `POLICY_DENIED` / "Owner account only"; an
   unauthenticated caller gets 401 (or 403, depending on the auth layer).

## What calls it

- `apps/api/app/main.py`, line 197, imports `register_audit_export`;
  line 5210 calls `register_audit_export(app, require_tier=require_tier)`
  at application setup. That is the only production caller: nothing else
  in the API imports the module. No web, worker, or scheduled code calls
  it; the route is reached only by an HTTP request to
  `/api/v1/admin/audit-export`.

## What it reads and writes

Reads (all through `db_session`, `apps/api/app/db.py`, lines 885-898,
opened with the caller's tenant id, so the session is tenant-scoped):

- `users.email` — in `_require_owner` (line 27), one row by the
  caller's user id, for the owner check.
- `audit_events` — in `admin_audit_export` (lines 51-58): the nine
  `COLUMNS` fields, `WHERE tenant_id = ?` (the caller's tenant only),
  plus `AND action = ?` when the `action` query parameter is given,
  `ORDER BY occurred_at DESC LIMIT ?` with the requested `limit`.

Writes: none. The module contains no `INSERT`, `UPDATE`, or `DELETE`;
`db_session` commits on exit, but there is nothing to commit. No file,
cache, queue, or external service is written.

## Tests

One test file covers this module:
`tests/unit/test_audit_export_s26.py`, class `TestAuditExport`
(114 lines). It builds a temporary SQLite database with `init_db`,
registers an owner and a non-owner, promotes the owner to `super_admin`,
sets `A30_LOCKDOWN_ALLOWED_EMAILS` to the owner, inserts three
`audit_events` rows, and drives the real app through `TestClient`. Its
six tests:

- `test_owner_gets_csv_with_header_and_rows` — the owner gets 200,
  `text/csv`, an `attachment` disposition, the nine-column header, and
  rows including `task.created`.
- `test_non_owner_gets_403` — a signed-in non-owner gets 403.
- `test_anonymous_gets_401` — an unauthenticated request gets 401 or 403.
- `test_limit_is_capped` — `limit=1` returns header + 1 row;
  `limit=99999` returns 422.
- `test_action_filter` — `action=no.such.action` returns the header only.
- `test_csv_escapes_commas_and_quotes` — calls `build_csv` directly and
  asserts commas and embedded quotes in values are CSV-escaped.

No other test file names the module or the route: the plausible
candidates checked (`tests/unit/test_admin_authz_matrix_b6.py`,
`tests/security/test_route_sweeps_b7.py`,
`tests/unit/test_audit_actor_type_values_m1.py`,
`tests/unit/test_audit_cursor_ties.py`,
`tests/unit/test_admin_health_p27.py`) contain no reference to
`audit_export` or `audit-export`. A full-tree grep was not possible
(GitHub code search requires sign-in), so that statement covers only the
files checked.

## Notes

- There is no pagination cursor — only the `limit` parameter, newest
  first. Re-exporting after new events arrive can repeat or skip rows
  if the caller pages by shrinking `limit`; the module does not promise
  stable paging.
- `metadata` is exported as its stored string value; the module does not
  parse or re-encode it.
