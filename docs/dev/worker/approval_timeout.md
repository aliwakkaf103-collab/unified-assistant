# Approval timeout (worker)

Developer page for `apps/worker/worker/approval_timeout.py` (41 lines, feature tag
F07), read at base commit `64bee44`. The module expires approval requests that
have passed their deadline and releases the task that was waiting on them.

## What it does

The module has one function, `expire_pending_approvals(conn, *, tenant_id)`
(`approval_timeout.py:13`). For one tenant it:

1. Selects pending approval requests: `SELECT id, task_id, expires_at FROM
   approval_requests WHERE tenant_id = ? AND status = 'pending'`
   (`approval_timeout.py:14-17`).
2. Skips every row whose `expires_at` is not yet past, using `is_past` from
   `app.helpers` (`approval_timeout.py:22`).
3. Expires the rest with a conditional update, so a decision that landed first
   is never overwritten (`approval_timeout.py:24-31`):
   `UPDATE approval_requests SET status = 'expired', decision_reason =
   'approval timed out', decided_at = ? WHERE id = ? AND tenant_id = ? AND
   status = 'pending'`. When the update touches zero rows (`rowcount == 0`)
   the request is skipped.
4. For each expired request that has a `task_id`, it reads the task's status
   (`approval_timeout.py:34`) and only expires the task when the transition is
   allowed: `validate_task_transition(TaskStatus(task["status"]),
   TaskStatus.EXPIRED)` from `domain` (`approval_timeout.py:35`). The update
   is `UPDATE tasks SET status = 'expired', error_detail = 'approval timed
   out', updated_at = ? WHERE id = ? AND tenant_id = ?`
   (`approval_timeout.py:36-39`).
5. Returns `{"expired_approvals": [...], "expired_tasks": [...]}` — the ids it
   expired (`approval_timeout.py:41`).

The function itself emits no log line, no metric, and no outbox event; the
return value is the only report. All reads and writes are scoped to the
`tenant_id` passed in.

## Entry points

- `expire_pending_approvals(conn, *, tenant_id)` is the only entry point.
  There is no `__main__` block, no CLI, no HTTP route, and no interval or
  schedule constant in the module. The caller must supply a `DBConnection`
  (from `app.db`) and call it once per tenant — the module does not loop over
  tenants itself.
- Imports: `DBConnection` from `app.db`, `is_past` and `utc_now` from
  `app.helpers`, `TaskStatus` and `validate_task_transition` from `domain`
  (`approval_timeout.py:8-10`).

## What calls it

Nothing found. Every file in `apps/worker/worker/` at base `64bee44` was
checked (`agents.py`, `approval_timeout.py`, `catalog_validation.py`,
`cost_attribution.py`, `documents.py`, `gateway_allowlist_review.py`,
`heartbeat_feed.py`, `main.py`, `queue.py`, `run_timeline.py`,
`sandbox_limits_audit.py`, `skill_foundry.py`, `skill_sandbox.py`,
`soc_agent.py`, `stale_recovery.py`): only `approval_timeout.py` itself
mentions `expire_pending_approvals` or `approval_timeout`.

In particular, the worker loop `run_forever()` (`main.py:984-1050`) does not
call it. The loop runs the retention sweep
(`run_retention_sweep_safely`, `main.py:1009-1011`), the credential sweep
(`run_credential_sweep_safely`, `main.py:1012-1014`), and the stale-agent
heartbeat check (`check_stale_agent_heartbeats`, `main.py:1030`), but has no
approval-timeout sweep. This matches the note at the top of the module
(`approval_timeout.py:2`): "no production caller yet".

Related code that is **not** a caller: `process_pending_tasks()` in `main.py`
creates the requests this function would expire. On a `WAIT_FOR_APPROVAL`
decision it inserts a row into `approval_requests` with status `'pending'` and
an `expires_at` set at insert time (`main.py:284-311`, `expires_at` value
`utc_after(24)`), sets the task to `'awaiting_approval'` (`main.py:312`), and
emits an `approval.requested.v1` outbox event (`main.py:315-324`). It also
checks for approved (`main.py:251`) and pending (`main.py:286`) requests when
deciding whether a blocked task may proceed. None of that code expires
anything.

## What it reads and writes

| Table | Read | Written |
|---|---|---|
| `approval_requests` | `id`, `task_id`, `expires_at` for rows with `status = 'pending'` and the given `tenant_id` | `status` to `'expired'`, `decision_reason` to `'approval timed out'`, `decided_at` to the current time |
| `tasks` | `status` for the task linked to an expired request | `status` to `'expired'`, `error_detail` to `'approval timed out'`, `updated_at` to the current time — only when `validate_task_transition` allows the current status to become `EXPIRED` |

No other table is touched, and nothing is sent to the outbox, so expiry is
currently silent: no event and no notification are produced for the user or
the task owner.

Known limitation, stated in the module itself (`approval_timeout.py:2`):
"row handling here is not PG-type-safe (datetimes/UUIDs flow out raw) -
normalize before wiring up." Do not wire this function into the worker loop
as-is; the row handling needs normalising first.

## Is it active in production?

No — not as far as checked:

- The module says so itself: "no production caller yet"
  (`approval_timeout.py:2`).
- No caller exists in `apps/worker/worker/`, and `run_forever()` never
  invokes it.
- `render.yaml` at the platform root defines no worker service and no cron
  job — only the static web site, the `a30-ai-platform-api` Docker service,
  Redis, and Postgres. How the worker process itself is run in production was
  not verified (see below).

Consequence: a task whose approval request passes `expires_at` is not expired
by any code checked here; it stays in `'awaiting_approval'` (set by
`main.py:312`) until something else acts on it.

## Not verified

- Callers outside `apps/worker/worker/` (for example in `apps/api` or
  `packages/*`): not searched; no repo-wide search was done.
- Whether the `approval_requests` / `tasks` tables and the `expires_at`
  column exist in production: migration files were not read.
- How the worker process is deployed and run in production: `render.yaml`
  has no worker entry.
- The unit of `utc_after(24)` used for `expires_at` at insert time
  (`main.py:306`): the `app.helpers` code was not read.
- Whether `validate_task_transition` permits the `awaiting_approval` to
  `expired` transition: the `domain` code was not read.
- Whether `is_past` handles the stored `expires_at` format: the
  `app.helpers` code was not read.
- Whether any other code expires `approval_requests` rows (for example inline
  SQL in the API): not checked outside the worker package.
