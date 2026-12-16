# budget_warnings — budget soft-warning notifications

Source: `apps/api/app/services/budget_warnings.py` (84 lines), base commit `35575ad`.
P19 feature: when a tenant's month-to-date spend crosses its warn threshold,
every member gets one in-app notification per calendar month. No email, no
cost. (Module docstring.)

## What it does

- `check_tenant_budget` reads the tenant's monthly limit and warn threshold
  from `tenant_budgets`, sums actual month-to-date spend from `usage_records`,
  and, when spend reaches the threshold, inserts one `budget_warning`
  notification per member into `notifications`.
- `run_budget_warnings` runs `check_tenant_budget` once per tenant and
  returns aggregate counts.
- `_month_bounds` computes the current calendar month: the month start as an
  ISO timestamp and the period as `YYYY-MM`.

## Entry points

- `check_tenant_budget(conn, tenant_id, *, now=None)` — per-tenant check.
  Returns a report dict with `tenant_id`, `spend_usd`, `limit_usd`, `pct`,
  `warn_pct`, and `warned` (members newly notified). Returns
  `{"tenant_id": ..., "skipped": "no_limit"}` when the tenant has no positive
  monthly limit. `now` is injectable (defaults to UTC now) so the month
  window is testable.
- `run_budget_warnings(*, now=None)` — one pass over all tenants. Returns
  `{"tenants": ..., "warned": ..., "over_threshold": ...}`.
- `_month_bounds(now)` — internal helper; returns `(month_start_iso, period)`.

## Threshold and defaults

- `check_tenant_budget` uses the tenant's `tenant_budgets.warn_threshold_pct`
  when a row exists; otherwise it falls back to `DEFAULT_WARN_PCT`.
- `DEFAULT_WARN_PCT` is read once at import from the `A30_BUDGET_WARN_PCT`
  environment variable, default `80`.
- A tenant with no `tenant_budgets` row is treated as limit `0.0` and skipped
  (`no_limit`); `check_tenant_budget` does not create a budget row. (Contrast
  `budget.get_or_create_budget`, which inserts a default row.)
- The warning fires when `pct >= warn_pct` (`check_tenant_budget` returns
  early only when `pct < warn_pct`).

## What it reads and writes

Reads (`check_tenant_budget`):

- `tenant_budgets` — `monthly_limit_usd`, `warn_threshold_pct` for the tenant.
- `usage_records` — `COALESCE(SUM(cost_usd), 0)` where `tenant_id` matches,
  `created_at >=` month start, and `is_actual` is true. The `is_actual`
  comparison is dialect-aware: `True` on PostgreSQL, `1` otherwise
  (`conn.dialect == "postgresql"`).
- `tenant_memberships` — `user_id` for every member of the tenant.
- `notifications` — existing `budget_warning` rows for the tenant/user whose
  payload contains `"period": "<YYYY-MM>"` (checked with `CAST(payload AS
  TEXT) LIKE`), to skip members already warned this month.

Writes (`check_tenant_budget`):

- `notifications` — one row per member not yet warned this month:
  `notification_type='budget_warning'`, title `Budget warning`, body
  `"This month's usage is at {pct:.0f}% of the ${limit:.2f} monthly budget
  (${spend:.2f} used)."`, payload `{"period", "pct", "spend_usd",
  "limit_usd"}`, `read_at=NULL`, `created_at` = now. The row `id` is a fresh
  `uuid4().hex`.

Reads (`run_budget_warnings`):

- `tenants` — all tenant ids, via a plain `db_session()` (no tenant scope).
  Each tenant is then checked in its own `db_session(tenant_id=tid)`; the
  module docstring notes `usage_records` is tenant-scoped (FORCE-RLS on
  PostgreSQL), hence the per-tenant scan.

Writes: none directly; all writes happen inside `check_tenant_budget`.
`db_session` (from `app.db`, confirmed at base `35575ad`) commits on clean
exit and rolls back on exception, so a failed tenant pass does not leave
partial notifications for that tenant.

## Idempotency

- `check_tenant_budget` is idempotent per period: the payload marker
  `"period": "<YYYY-MM>"` makes repeat runs no-ops for members already
  warned that month (the `existing` check skips the insert and `warned`
  stays 0 for them). New members added mid-month get warned on the next run.
- Note the dedup check is a `LIKE` match on the payload text, not a parsed
  JSON comparison.

## Callers

- None found in `apps/api/app/main.py` at base `35575ad`: the file contains
  no reference to `budget_warnings`, `run_budget_warnings`, or
  `check_tenant_budget`, and the `lifespan` startup function only calls
  `validate_security_config()` and `init_db()`. No scheduler, job, worker,
  cron, or task module was found at the checked paths
  (`apps/api/app/scheduler.py`, `jobs.py`, `tasks.py`, `cron.py`,
  `worker.py` — all 404 at base `35575ad`). As of this base,
  `run_budget_warnings` has no wired-in caller in the files checked; it is
  presumably invoked manually or from a caller outside the checked set (see
  Review notes).

## Related code

- `apps/api/app/services/budget.py` — `get_or_create_budget` (creates a
  default `tenant_budgets` row: daily limit 10.0, monthly limit 200.0, warn
  70, critical 90) and `check_budget_before_execution` (the hard pre-execution
  budget gate). `main.py` exposes these via `GET /api/v1/budgets` and `PUT
  /api/v1/budgets`; `budget_warnings.py` is the separate soft-warning
  notifier and is not called from either endpoint.
- `app.db.db_session` — session helper used by `run_budget_warnings`;
  signature `db_session(db_url=None, *, tenant_id=None, pooled=True)`.

## Tests

- No test file for this module was found at the paths checked:
  `apps/api/tests/test_budget_warnings.py`, `test_budget_warning.py`,
  `test_budgets.py`, `test_budget.py`, `test_usage.py`,
  `test_notifications.py`, `test_p19.py`, `tests/test_budget_warnings.py`,
  `tests/test_usage_budgets.py`, `apps/api/test_budget_warnings.py`,
  `apps/api/app/services/budget_warnings_test.py` — all 404 at base
  `35575ad`. The tests directory could not be listed (GitHub API rate
  limit, 403; web tree fetch for `apps/api/tests` returned 404), so a test
  file under a different name cannot be ruled out. No test was run for this
  page, and no test result is claimed.
