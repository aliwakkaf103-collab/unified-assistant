# budget.py — tenant spend budgets and usage recording

Developer page for `apps/api/app/services/budget.py` at base commit `35575ad`.
Every claim below names the function it was checked against.

## What it does

`budget.py` is the per-tenant money guard for LLM usage. It keeps one budget
row per tenant (`get_or_create_budget`), totals actual spend for today and
this month (`get_spend_summary`), blocks work that would exceed a limit
(`check_budget_before_execution`), and records each real usage row
(`record_actual_usage`). All amounts are USD; all spend is read from
`usage_records` rows where `is_actual` is true.

## Functions

| Function | What it does |
| --- | --- |
| `get_or_create_budget(conn, tenant_id)` | Returns the tenant's row from `tenant_budgets`; if none exists, inserts one with the defaults below and returns it. |
| `get_spend_summary(conn, tenant_id)` | Sums `cost_usd` from `usage_records` for the current UTC day and month; returns `daily_spend_usd` and `monthly_spend_usd`, each rounded to 6 decimals. |
| `check_budget_before_execution(conn, *, tenant_id, estimated_cost_usd=0.0)` | Loads the budget (`get_or_create_budget`) and spend (`get_spend_summary`); raises `BudgetExceededError` when spend plus the estimate would pass a limit; otherwise returns spend, limits, remaining amounts, and an `alert` of `None`, `"warning"`, or `"critical"`. |
| `record_actual_usage(conn, *, tenant_id, user_id, project_id, task_id, agent_key, provider, model, tokens_in, tokens_out, cost_usd, is_actual=True)` | Inserts one row into `usage_records`, writes an audit event, bumps token metrics, and returns the new record id. |
| `BudgetExceededError` | `RuntimeError` subclass raised by `check_budget_before_execution` when a limit would be exceeded. |

## Defaults and thresholds

`get_or_create_budget` creates a missing row with `daily_limit_usd = 10.0`,
`monthly_limit_usd = 200.0`, `warn_threshold_pct = 70`,
`critical_threshold_pct = 90`. These match the column defaults in migration
`0005_p4_budget_and_quotas.py`, which also creates `tenant_budgets`
(`tenant_id` unique, references `tenants(id)`) with row-level security
(`tenant_isolation` policy on `tenant_id`).

`check_budget_before_execution` compares spend plus the estimate against the
limits with a strict `>` test, so spend exactly at a limit is still allowed.
It computes daily and monthly percentages, takes the higher of the two, and
checks the critical threshold first: `alert` is `"critical"` at or above
`critical_threshold_pct`, else `"warning"` at or above `warn_threshold_pct`,
else `None`. On an alert it calls `log_event("budget.threshold_alert", ...)`
and `metrics.inc("budget.alert_<level>")`; on a block it calls
`metrics.inc("budget.daily_exceeded")` or `metrics.inc("budget.monthly_exceeded")`
before raising.

## Reads and writes

| Function | Reads | Writes |
| --- | --- | --- |
| `get_or_create_budget` | `tenant_budgets` by `tenant_id` | Inserts into `tenant_budgets` only when no row exists. |
| `get_spend_summary` | `usage_records` (`cost_usd`, `created_at`) for the tenant where `is_actual` is true | Nothing. |
| `check_budget_before_execution` | Via `get_or_create_budget` and `get_spend_summary` (see above) | Nothing in the database; emits a `budget.threshold_alert` log event and a `budget.alert_*` / `budget.*_exceeded` metric. |
| `record_actual_usage` | Nothing | Inserts into `usage_records` (all columns: tenant, user, project, task, `agent_key`, provider, model, tokens in/out, `cost_usd`, `is_actual`, `created_at`); calls `record_audit_event` with action `"usage.recorded"`; calls `metrics.inc("usage.tokens_in")` and `metrics.inc("usage.tokens_out")`. |

Details worth knowing:

- `get_spend_summary` filters by string prefix on `created_at`: the
  `YYYY-MM-DD` prefix for today and the `YYYY-MM` prefix for this month, in
  UTC. It depends on `created_at` being stored in that ISO form.
- `get_spend_summary` and `record_actual_usage` both translate the
  `is_actual` boolean for the dialect: `True` on PostgreSQL, `1` otherwise
  (`conn.dialect == "postgresql"`).
- Estimated (not yet real) usage is never counted as spend:
  `get_spend_summary` only reads rows with `is_actual` true, so an estimate
  passed to `check_budget_before_execution` affects only that one check.
- `record_actual_usage` stores `is_actual` as given (default `True`); callers
  that pass `False` write an estimate row that later spend totals ignore.

## Entry points and callers

- `GET /api/v1/budgets` (`get_tenant_budget` in `apps/api/app/main.py`,
  requires `usage:read`) calls `get_or_create_budget` and
  `get_spend_summary` and returns the merged budget-plus-spend object.
- `PUT /api/v1/budgets` (`update_tenant_budget` in `apps/api/app/main.py`,
  requires `budget:write`) calls `get_or_create_budget` to ensure the row
  exists, updates `tenant_budgets` directly with the new limits and
  thresholds, writes a `budget.updated` audit event, then calls
  `get_or_create_budget` again to return the updated row. The daily/monthly
  and warn/critical validation lives in the `BudgetUpdateRequest` contract,
  not in `budget.py`.
- `record_voice_usage` in `apps/api/app/services/voice.py` calls
  `record_actual_usage` (imported lazily inside the function) to record voice
  transcription/TTS usage with `agent_key` set to `purpose:<purpose>`,
  provider `"gemini"`, `cost_usd=0.0`, and `is_actual` set from whether the
  token counts were estimated. It swallows all exceptions, so a recording
  failure never breaks the request.
- `check_budget_before_execution` is imported by `apps/api/app/main.py`
  (line 142) but no call site for it was found in `main.py` at this base
  commit; see Review notes.

## Related service (not this file)

`apps/api/app/services/budget_warnings.py` is a separate service. Its
`check_tenant_budget` reads `tenant_budgets` and `usage_records` directly and
sends a once-per-month in-app `budget_warning` notification; it does not
import `budget.py`. Do not confuse it with `check_budget_before_execution`.

## Tests that cover it

Tests were read, not run. No test result is claimed here.

| Test file | Covers |
| --- | --- |
| `tests/unit/test_budget_enforcement_boundaries_b6.py` | Directly imports all five names from `app.services.budget` (`BudgetExceededError`, `check_budget_before_execution`, `get_or_create_budget`, `get_spend_summary`, `record_actual_usage`): defaults created once; spend exactly at the limit allowed, over blocked; monthly limit blocks even with daily room; previous days count toward the month, not today; estimates not counted as spend; budgets are per-tenant; alert tiers use the higher of daily/monthly percent; already-over-budget blocks any positive estimate; `GET`/`PUT /api/v1/budgets` reflect spend and validate, and require auth. |
| `tests/unit/test_model_router_and_budget_p4.py` | Imports `BudgetExceededError`, `check_budget_before_execution`, `record_actual_usage`: records usage of $0.75, checks a $0.05 estimate yields `alert == "warning"`, and a $0.30 estimate raises `BudgetExceededError`; also exercises `GET`/`PUT /api/v1/budgets` through the API. |
| `tests/unit/test_budget_daily_within_monthly.py` | Exercises `PUT /api/v1/budgets` through the API (`update_tenant_budget` → `get_or_create_budget`): daily above monthly rejected (422), daily equal to or below monthly accepted. |
| `tests/unit/test_budget_write_permission_b6.py` | Exercises `PUT /api/v1/budgets` through the API: policy table and role matrix for the `budget:write` permission. |
| `tests/unit/test_budget_thresholds.py` | Covers the `BudgetUpdateRequest` contract used by `PUT /api/v1/budgets` (warn must be below critical; defaults 70/90); it does not import `budget.py` itself, but its docstring states the contract exists because `budget.py` checks critical first. |
| `tests/unit/test_budget_warning_actual_filter.py` | Covers `budget_warnings.check_tenant_budget` (estimated rows do not trigger a warning), not `budget.py` itself; listed here because it exercises the same `usage_records.is_actual` rule. |
