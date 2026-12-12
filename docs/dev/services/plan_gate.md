# plan_gate — plan approval gate and atomic plan cancel

Source: `apps/api/app/services/plan_gate.py` (197 lines) at base commit `35575ad`.
Every claim below names the function it was checked against.

## What it does

`plan_gate.py` implements multi-agent op 11: the first-run approval gate for
plans, plus cancelling a whole plan atomically (module docstring).

- A plan created with `require_approval=true` parks its parent task in
  `pending_approval` (`GATE_PENDING = "pending_approval"`) and the worker is
  expected to skip its children until the plan is approved (module docstring;
  the worker-side skip was not verified in this task — see Review notes).
- `cancel_plan_rows` cancels every non-terminal child in one `UPDATE`
  (running children too, so there is no further handoff) and then the parent;
  it is idempotent — a second call finds nothing live to cancel.
- Terminal states are `TERMINAL = ("completed", "failed", "cancelled",
  "expired")`; terminal children are never touched by `cancel_plan_rows`.

## Entry points (HTTP routes)

All four routes are registered on the app by `register_plan_gate_routes`
(called from `main.py:251`); each re-registers the module `router`'s routes
with its own summary and tags. All responses go through `ok_response`.

| Route | Function | Permission | Behaviour |
|---|---|---|---|
| `POST /api/v1/tasks/{parent_id}/cancel-plan` | `cancel_plan` | `task:write` | Cancels the plan via `cancel_plan_rows`; audits `plan.cancelled` only if something actually changed; returns `parent_id`, `parent_status`, `cancelled_count`, `cancelled_ids`. |
| `POST /api/v1/tasks/{parent_id}/approve-plan` | `approve_plan` | `approval:decide` | Requires the parent to be `pending_approval`, else 409 `PLAN_NOT_PENDING`; sets the parent to `blocked`, records the decision with `_decide_gate` (`state="approved"`), audits `plan.approved`; returns `parent_status: "blocked"`, `approved: true`. |
| `POST /api/v1/tasks/{parent_id}/reject-plan` | `reject_plan` | `approval:decide` | Same 409 check as `approve_plan`; cancels the plan via `cancel_plan_rows` (default reason `"plan rejected"`), records `_decide_gate` (`state="rejected"`), audits `plan.rejected`; returns `parent_status: "cancelled"`, `rejected: true`, `cancelled_count`. |
| `POST /api/v1/tasks/{task_id}/run` | `run_task` | `task:write` | Returns 202. Refuses with 409 `PLAN_APPROVAL_REQUIRED` if the task itself or its parent is `pending_approval`; refuses with 409 `CONFLICT` unless the task is `pending` or `queued`; otherwise sets the task to `queued` and returns `id`, `status: "queued"`. |

Request body for the three plan-decision routes is `PlanDecisionRequest`
(`reason: str`, default `""`, max 500 chars); it is optional and may be
omitted. All `{parent_id}` / `{task_id}` path values are validated with
`require_uuid`.

## Callers

- `main.py:209` imports `create_gate as create_plan_gate` and
  `register_plan_gate_routes`; `main.py:251` calls `register_plan_gate_routes(app)`.
- `plan_from_prompt` (`POST /api/v1/tasks/plan`, `main.py:4686`) is the only
  production caller of `create_gate` found at base: when
  `body.require_approval` is set and subtasks were created
  (`main.py:4764-4765`), it calls `create_gate` and the created task is
  reported with status `pending_approval` (`main.py:4766`). If
  `require_approval` is set without `auto_create_task` and `create_subtasks`,
  `plan_from_prompt` rejects the request with 422 `VALIDATION_ERROR`
  (`main.py:4692-4693`).

## Helpers

- `create_gate` — parks the parent in `pending_approval` and inserts the
  gate row (see Reads and writes). Called only by `plan_from_prompt`.
- `cancel_plan_rows` — the shared cancel implementation used by `cancel_plan`
  and `reject_plan`. Selects children (`parent_task_id = parent`, tenant
  scoped, `FOR UPDATE` on PostgreSQL via `_lock_suffix`), cancels the
  non-terminal ones in a single `UPDATE` (sets `status = 'cancelled'`,
  `cancel_requested_at`, clears `locked_by` / `lock_expires_at`, writes
  `error_detail` as JSON `{"reason": ..., "cancelled_with_plan": <parent id>}`),
  then cancels the parent if it is non-terminal. Returns
  `(cancelled child ids, parent_changed)`.
- `_plan_parent` — loads the parent with `_get_task(..., lock=True)`; 404
  `NOT_FOUND` if missing, 409 `CONFLICT` (`"This task is a child; use its
  plan parent"`) if the id belongs to a child task.
- `_decide_gate` — `UPDATE plan_gates SET state, decided_by, decided_at,
  reason, updated_at` for the parent's gate row.
- `_get_task` — `SELECT * FROM tasks WHERE id = ? AND tenant_id = ?`,
  with `FOR UPDATE` appended on PostgreSQL when `lock=True`
  (`_lock_suffix`); 404 `NOT_FOUND` if no row.
- `_audit` — writes one audit event via `record_audit_event`
  (`actor_type="user"`, `resource_type="task"`, `outcome="success"`) for
  `plan.approved`, `plan.rejected`, or `plan.cancelled`.
- `_placeholders` — builds the `?, ?, ...` list for the `IN (...)` clause in
  `cancel_plan_rows`.

## What it reads and writes

- Reads `tasks` (`_get_task`, `_plan_parent`, `cancel_plan_rows`).
- Writes `tasks`: status transitions to `pending_approval` (`create_gate`),
  `blocked` (`approve_plan`), `cancelled` (`cancel_plan_rows`), `queued`
  (`run_task`); `cancel_plan_rows` also writes `cancel_requested_at`,
  `locked_by`, `lock_expires_at`, `error_detail`, `updated_at`.
- Writes `plan_gates`: `create_gate` inserts one row (`state='pending'`,
  `requested_by`, `created_at`, `updated_at`); `_decide_gate` updates
  `state`, `decided_by`, `decided_at`, `reason`, `updated_at`.
- The `plan_gates` table is defined in `app/db.py:525-537`
  (`id`, `tenant_id` FK `tenants`, `parent_task_id` FK `tasks`
  `ON DELETE CASCADE`, `state` default `'pending'`, `requested_by` FK
  `users`, `decided_by`, `decided_at`, `reason` default `''`,
  `created_at`, `updated_at`, `UNIQUE (parent_task_id)`).
- Writes audit events through `record_audit_event` (`_audit`).
- All SQL is tenant-scoped (`tenant_id = ?` on every statement) and uses
  bound parameters; the only interpolated fragments are the fixed
  `FOR UPDATE` suffix and the `?` placeholder list (`_lock_suffix`,
  `_placeholders`).

## Tests that cover it

None found at base commit `35575ad`. No file under `tests/` references
`plan_gate`, `create_gate`, `plan_gates`, `approve-plan`, `cancel-plan`, or
`reject-plan`: the `tests/unit` listing contains no plan-gate file, and the
approval-adjacent files checked
(`test_approval_decision_edge_cases_b6.py`,
`test_approval_timeout_f07.py`, `test_approval_timeout_str_ids.py`,
`test_approvals_status_filter.py`, `test_completion_respects_cancel.py`,
`test_agent_presets_and_plan_subtasks_m1.py`, `tests/test_platform.py`)
contain none of those strings, and `docs/dev/TEST_SUITE_MAP.md` does not
mention the module either. Note `test_approval_timeout_f07.py` covers a
different approval system (`worker.approval_timeout.expire_pending_approvals`),
not this module. No test in this task was run, so no test result is claimed.
