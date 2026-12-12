# Service: memory retention (E04)

The memory retention policy job: retires expired memory items and rejects
stale unreviewed candidates. All file and function names are from the code at
base commit `35575ad`.

Platform root in the repo:
`01_Projects/A30_AI_Executive/Implementation/AI-Platform/`

Source: `apps/api/app/services/memory_retention.py` (48 lines, two functions:
`_iso`, `run_retention`).

## What it does

`run_retention` applies the E04 retention policy to one tenant's rows in
`memory_items`, in two passes over the same query result:

1. **Expired items retire.** A row whose `expires_at` is set and in the past
   moves to status `superseded`.
2. **Stale candidates are rejected.** A row with status `candidate` whose
   `created_at` is older than `candidate_ttl_days` (default 30) moves to
   status `rejected`.

Nothing is deleted: both passes only change `status` (and `updated_at`).
A row that is both expired and a stale candidate is counted as expired only
(the candidate check is an `elif`).

The job is **dry-run by default** (`dry_run=True`): it returns the lists of
affected ids without writing anything, so an operator can preview the effect
before applying it.

## Entry point

`run_retention(conn, *, tenant_id, candidate_ttl_days=30, dry_run=True, now=None)`

- `conn` — a `DBConnection` from `app.db` (`DBConnection.execute` runs the
  SQL).
- `tenant_id` — required, keyword-only. Every read and write is scoped to
  this tenant: the `SELECT` filters `WHERE tenant_id = ?`, and each `UPDATE`
  adds `AND tenant_id = ?`.
- `candidate_ttl_days` — default 30. The staleness cutoff is
  `now - timedelta(days=candidate_ttl_days)`, formatted with `_iso`.
- `dry_run` — default `True`. When `False`, the updates run.
- `now` — optional `datetime`; defaults to `datetime.now(timezone.utc)`.
  Passing it in makes the cutoff deterministic for tests.

Return value: `{"dry_run": dry_run, "expired": [...ids...],
"stale_candidates": [...ids...]}` — the id lists in row order.

## What it reads and writes

Reads (one query, `run_retention`):

```sql
SELECT id, status, expires_at, created_at FROM memory_items
WHERE tenant_id = ? AND status IN ('active', 'candidate')
```

Only `active` and `candidate` rows are considered; rows in any other status
are never touched.

Writes (only when `dry_run=False`, `run_retention`):

- `UPDATE memory_items SET status = 'superseded', updated_at = ? WHERE id = ?
  AND tenant_id = ?` — one statement per expired id.
- `UPDATE memory_items SET status = 'rejected', updated_at = ? WHERE id = ?
  AND tenant_id = ?` — one statement per stale candidate id.

The `updated_at` stamp comes from `utc_now()` in `app.helpers`. The
expired check uses two helpers from `app.helpers`: `is_past` (true when a
timestamp is in the past; accepts a `datetime` or ISO text) and `_iso`,
a local helper that renders a `datetime` as ISO 8601 with a `Z` suffix
(`dt.isoformat().replace("+00:00", "Z")`).

The `memory_items` columns involved are `id`, `status`, `expires_at`,
`created_at`, `updated_at` (see `docs/dev/DB_TABLES_OVERVIEW.md` for the
full table: `tenant_id`, `subject`, `memory_type`, `content`,
`sensitivity`, `confidence`, `source`, and the rest).

## Callers

**None in production.** The module docstring says so directly: "NOTE (2026-12
audit): no production caller yet". `apps/api/app/main.py` at this base
contains no reference to `memory_retention` or `run_retention`, and the
service is not registered on the FastAPI app. It is only called from its
test (see below).

Do not confuse this with `apps/api/app/services/conversation_retention.py`,
which is a different service and *is* wired up: `main.py` imports
`register_conversation_retention` and calls it to register the admin
retention sweep.

## Known limitation (from the source)

The module docstring warns that "row handling here is not PG-type-safe
(datetimes/UUIDs flow out raw) - normalize before wiring up." The expired
check compares `str(r["expires_at"])` against the ISO string from `_iso(now)`
as a second condition alongside `is_past`, so on Postgres the raw
`datetime`/`UUID` values need normalizing before this job is connected to a
real caller.

## Tests that cover it

File: `tests/unit/test_memory_retention_e04.py` (read, not run — no test
result is claimed here). It builds a temporary SQLite database
(`init_db` / `get_connection` from `app.db`) and inserts rows with a local
`_insert` helper.

- `TestRetention.test_dry_run_then_apply` — inserts four rows (`r1` expired
  2020, `r2` expiring 2999, `r3` an old candidate, `r4` a fresh candidate),
  calls `run_retention` with defaults and asserts `dry_run` is true,
  `expired == ["r1"]`, `stale_candidates == ["r3"]`, and that `r1` is still
  `active` afterwards; then calls it with `dry_run=False` and asserts the
  final statuses are `r1` `superseded`, `r2` `active`, `r3` `rejected`,
  `r4` `candidate`.
- `TestRetention.test_other_tenant_untouched` — inserts an expired row for
  the test tenant, runs `run_retention` with `tenant_id="nobody"` and
  `dry_run=False`, and asserts the row stays `active`.

No other test file found references `run_retention`: `tests/test_platform.py`
does not mention it.
