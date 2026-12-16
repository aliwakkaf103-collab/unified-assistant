# cost_forecast — advisory month-end cost projection

Source module: `apps/api/app/cost_forecast.py` (144 lines), read from current
`main` at HEAD `8e3e5e4c94d3e37ae9bada51e2bb41c3cce29d25` (task base `9f75c92`).
Every claim below cites a function in that file. `docs/dev/api/` does not exist
yet on `main`; this is its first page.

## What it does

Advisory, read-only cost projections. It never writes to the database and never
changes a budget — the module docstring says so, and the code contains no
`INSERT`, `UPDATE`, or `DELETE`.

- `compute_forecast(daily, today, monthly_limit_usd)` — plain 7-day moving
  average (`WINDOW_DAYS = 7`) over actual daily spend. Returns the month
  (`month`), month-to-date spend (`month_to_date_usd`), the 7-day average
  (`avg_daily_usd`), the projected month-end total
  (`projected_month_end_usd` = month-to-date + average × remaining days), the
  limit (`monthly_limit_usd`), `projected_pct_of_limit`,
  `would_exceed_limit`, and `limit_reached_on` (the date the limit is reached,
  capped inside the current month, only when the projection crosses it).
  Missing days count as zero. Spend from a previous month is excluded from the
  month-to-date sum.
- `compute_outlook(rows, today)` — the same moving average per
  provider/model group. Groups are sorted by projected month-end spend; the
  top `OUTLOOK_TOP_N = 6` are listed and the rest are folded into one
  `"other"` row with a `groups` count. Each row carries a `share_pct` of the
  projected total (`projected_total_usd`).
- `_confidence(days_with_spend)` — `"medium"` when at least 5 of the last 7
  days had spend, otherwise `"low"`. Both result dicts carry a `basis` block
  (`method: "moving_average"`, `window_days`, `days_with_spend`,
  `remaining_days_in_month`, `confidence`, `advisory: True`) so every number
  ships with the basis it was computed from.
- `DEFAULT_MONTHLY_LIMIT_USD = 200.0` — the limit used when the tenant has no
  budget row.

## Routes / entry points

Registered by `register_cost_forecast(app)`, called from `apps/api/app/main.py`
(line 5203; imported at line 190). No other module calls into this one.

| Route | Handler | Permission |
| --- | --- | --- |
| `GET /api/v1/usage/forecast` | `usage_forecast` | `usage:read` (`require_perm`) |
| `GET /api/v1/usage/outlook` | `usage_outlook` | `usage:read` (`require_perm`) |

Both handlers take `today` as the current UTC date and answer through
`ok_response` (the standard envelope). Unauthenticated requests are rejected
(401/403); see the tests below.

## What it reads and writes

Reads only, always scoped to the caller's tenant (`ctx.tenant_id`, from
`TenantContext`):

- `usage_forecast` reads `usage_records` (`cost_usd`, `created_at`) where
  `tenant_id` matches and `is_actual` is true, from the later of the month
  start and 7 days ago. It also reads one row from `tenant_budgets`
  (`monthly_limit_usd`) for the same tenant, falling back to
  `DEFAULT_MONTHLY_LIMIT_USD` when there is no budget row. Estimated rows
  (`is_actual` false) are excluded.
- `usage_outlook` reads `usage_records` (`provider`, `model`, `cost_usd`,
  `created_at`) with the same tenant, `is_actual`, and date filters, and
  passes the rows to `compute_outlook`.

Both use `db_session(tenant_id=ctx.tenant_id)` from `app.db`. The SQL adapts
to the dialect: `is_actual` is compared to `True` on PostgreSQL and to `1`
otherwise. Writes: none.

## Tests

`tests/unit/test_cost_forecast_m11.py` is the only test file that names this
module (checked against the `tests/unit`, `tests/integration`,
`tests/security`, and `tests/load` listings on current `main`). It imports
`compute_forecast` and `compute_outlook` directly and exercises the routes
through `TestClient(app)` against a temporary SQLite database. Coverage,
by class:

- `TestForecastMath` (5 tests) — flat-spend projection, empty input (zero
  projection, `"low"` confidence), a projection that crosses the limit
  (expects `limit_reached_on` inside the month), previous-month spend excluded
  from month-to-date, and a zero limit (no percentage, no exceed flag).
- `TestOutlookMath` (3 tests) — groups sorted with shares, the tail folding
  into `"other"` once there are more than 6 groups, and empty input.
- `TestForecastRoute` (4 tests) — the forecast route returns only the
  tenant's own actual rows (an estimate row and another tenant's rows are
  excluded) and shows the basis; the outlook route groups by provider/model,
  tenant-scoped, estimates excluded; both routes require auth.

Test run status: not run here — this page was produced git-free from fetched
sources, so no pass/fail claim is made. Run
`python -m pytest tests/unit/test_cost_forecast_m11.py` to check it.
