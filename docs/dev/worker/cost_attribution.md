# Worker: Cost Attribution (`cost_attribution.py`)

Developer page for `apps/worker/worker/cost_attribution.py` (base `64bee44`).
The module's own docstring: "F09 Agent cost attribution: spend per agent key
(and per task) from `usage_records`."

## What it does

The module has a single public function, `attribute_costs`, which reads cost
rows for one tenant out of the `usage_records` table and aggregates them into
spend per agent key and spend per task. It writes nothing: no `INSERT`,
`UPDATE` or `DELETE`, no HTTP call, no metric. It is a pure read-and-compute
helper — the whole file is one function, and it returns a plain `dict`.

`attribute_costs(conn: DBConnection, *, tenant_id: str, since: str | None = None) -> dict[str, Any]`

- `conn` is a `DBConnection` from `app.db`; the query runs through
  `conn.execute(sql, params).fetchall()`.
- `tenant_id` scopes every row read. `since`, when given, is passed straight
  into the SQL as `AND created_at >= ?` (a string comparison, not a parsed
  date — see the caveats below).

### The read

```sql
SELECT agent_key, task_id, tokens_in, tokens_out, cost_usd, is_actual
FROM usage_records WHERE tenant_id = ?
-- plus " AND created_at >= ?" when `since` is given
```

### The aggregation

For each row, grouped by `agent_key` (a missing/empty key is reported as
`"general"`):

- `calls`: number of rows for that agent key.
- `tokens_in` / `tokens_out`: summed, with missing values treated as `0`.
- `cost_usd`: summed, with missing values treated as `0.0`, rounded to 6
  decimal places in the output.
- `estimated_calls`: rows where `is_actual` is falsy — i.e. estimated rather
  than actual spend.
- `share_pct`: that agent's share of the tenant total, rounded to 1 decimal
  place (`0.0` when the total is `0`).

Separately, cost is summed per `task_id` (rows with no `task_id` are skipped
for this part).

### The return value

```python
{
    "total_usd": <sum of all agents' cost_usd, rounded to 6 dp>,
    "agents": [
        {"agent_key": ..., "calls": ..., "tokens_in": ..., "tokens_out": ...,
         "cost_usd": ..., "estimated_calls": ..., "share_pct": ...},
        # ... sorted by cost_usd descending
    ],
    "top_tasks": [
        {"task_id": ..., "cost_usd": ...},
        # ... top 10 by cost_usd descending
    ],
}
```

## Entry points

There is exactly one: `attribute_costs`. It is not a CLI, not a route, and
not a scheduled job — it only runs if some other code imports it and calls it
with an open `DBConnection` and a `tenant_id`.

## What calls it

Nothing, as far as checked. The file's own header note (2026-12 audit) says
"no production caller yet", and a text search for `cost_attribution` and
`attribute_costs` found zero references in:

- every file in `apps/worker/worker/` at base `64bee44` (`agents.py`,
  `approval_timeout.py`, `catalog_validation.py`, `documents.py`,
  `gateway_allowlist_review.py`, `heartbeat_feed.py`, `main.py`, `queue.py`,
  `run_timeline.py`, `sandbox_limits_audit.py`, `skill_foundry.py`,
  `skill_sandbox.py`, `soc_agent.py`, `stale_recovery.py`, plus this file);
- `apps/api/app/cost_forecast.py`, `apps/api/app/main.py`,
  `apps/api/app/services/budget.py`, `apps/api/app/db.py`.

In particular the worker's own loop does not call it: `worker.main.run_forever`
loops over `process_pending_tasks`, `dispatch_outbox_events`,
`check_stale_agent_heartbeats` and the maintenance sweeps
(`run_gmail_maintenance_safely`, `run_retention_sweep_safely`,
`run_credential_sweep_safely`, `run_budget_warnings_safely`,
`run_supervisor_scan_safely`, `run_monitors_safely`) — `attribute_costs` is
not among them, and `worker.main` does not import this module.

## What it reads and writes

Reads (only):

- `usage_records`, columns `agent_key`, `task_id`, `tokens_in`,
  `tokens_out`, `cost_usd`, `is_actual`, filtered by `tenant_id` and
  optionally by `created_at >= since`. The table itself is created in
  `apps/api/app/db.py` (`CREATE TABLE IF NOT EXISTS usage_records`).

Writes: none.

Related code that touches the same table but does **not** call this module:

- `record_actual_usage` in `apps/api/app/services/budget.py` — the writer:
  it `INSERT`s one row per usage event (with `agent_key`, `task_id`,
  `tokens_in`, `tokens_out`, `cost_usd`, `is_actual`, plus `provider`,
  `model`, `user_id`, `project_id`) and records an audit event
  (`usage.recorded`).
- `get_spend_summary` in `apps/api/app/services/budget.py` — reads spend
  from `usage_records` directly.
- `GET /api/v1/usage` (`list_usage`) and `GET /api/v1/usage/series`
  (`usage_series`, "P18") in `apps/api/app/main.py` — read `usage_records`
  directly for the raw listing and for daily/monthly actual-spend series.
- `compute_outlook` / `register_cost_forecast` in
  `apps/api/app/cost_forecast.py` — forecast from `usage_records` directly.

So the live cost surfaces (usage listing, usage series, forecast, budget
summary) all query `usage_records` themselves; none of them goes through
`attribute_costs`.

## Is it active in production?

No — not verified as running anywhere. Three checked facts point the same
way:

1. The module's own header note says there is "no production caller yet".
2. No caller was found in the worker package or in the four API files
   checked (see "What calls it").
3. `render.yaml` at the platform root defines no worker service at all —
   only the `AI-Platform` static web service, the `a30-ai-platform-api`
   Docker web service, the `a30-ai-platform-redis` key-value store and the
   `a30-ai-platform-db` database. The worker process that does run in
   production is spawned as a background subprocess by
   `apps/api/render_entrypoint.py` (`python -m worker.main`), and that
   process's loop never calls `attribute_costs` (see above).

## Caveats before wiring it up

These come from the module's own header note and from reading the code; they
are warnings, not bugs observed in production (the function has no caller, so
nothing has run it):

- The header note (2026-12 audit) says "row handling here is not
  PG-type-safe (datetimes/UUIDs flow out raw) — normalize before wiring up."
  The rows are consumed through `conn.execute(...).fetchall()` and the
  `created_at` values are never converted, so a caller must not assume
  normalized types.
- `since` is compared as a raw string against `created_at`; callers must pass
  a value in the same format the column stores, or the filter will silently
  match the wrong rows.
- `share_pct` divides by the tenant total; a tenant with zero total spend
  gets `0.0` for every agent rather than an error.
- `cost_usd` is rounded to 6 decimal places and `share_pct` to 1 decimal
  place, so the returned per-agent figures need not sum exactly to
  `total_usd` / `100.0`.
