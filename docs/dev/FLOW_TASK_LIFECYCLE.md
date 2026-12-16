# Task lifecycle — states and transitions as coded

> Scope: this page describes only what the code does today (base `64bee44`).
> It is a developer reference for the `tasks.status` column, not a design
> proposal. Where the code was not read, or no writer for a state was found
> in the checked sources, the page says so instead of guessing.

## Sources checked (base `64bee44`)

| File | What it contributes |
| --- | --- |
| `packages/domain/domain/__init__.py` — `TaskStatus`, `ALLOWED_TASK_TRANSITIONS`, `validate_task_transition` | The state enum and the allowed-transition table. |
| `apps/api/app/main.py` — `create_task`, `list_tasks`, `get_task`, `cancel_task`, `retry_task`, `plan_from_prompt`, `decide_approval`, `_task_status_reply` | The API task endpoints and the approval decision. |
| `apps/api/app/services/plan_gate.py` — `create_gate`, `approve_plan`, `reject_plan`, `run_task_now` | The plan-approval gate (`pending_approval`) and the manual start (`/run`). |
| `apps/api/app/services/plan_subtasks.py` — `create_subtasks_from_plan` | Subtask creation status (`blocked` / `pending`). |
| `apps/worker/worker/main.py` — `process_pending_tasks`, `_claim_task_ids`, `reclaim_expired_locks`, `_handle_task_failure`, `_is_cancelled_or_timed_out` | The worker loop: claiming, running, retrying, failing, completing. |
| `apps/worker/worker/queue.py` — `RedisTaskQueue` (`enqueue_task`, `dequeue_task`, `push_dlq`, `list_dlq`, `publish_event`), `compute_backoff_seconds` | The Redis queue, dead-letter queue and event stream. |
| `apps/worker/worker/agents.py` — `resolve_agent_for_task`, `execute_agent_handoff`, `synthesize_with_agent`, `AGENT_CATALOG`, `TASK_TYPE_TO_AGENT` | Which agent runs a task's steps. |
| `apps/worker/worker/run_timeline.py` — `build_run_timeline` | Read-only timeline view of one task's history. |

## The states

`TaskStatus` (`packages/domain/domain/__init__.py`) has 13 values. The
Arabic labels in `_TASK_STATUS_LABELS` (`apps/api/app/main.py`,
`_task_status_reply`) are the user-facing wording for the same values.

| Status | Meaning as coded |
| --- | --- |
| `pending` | Created and eligible to be claimed by the worker. |
| `queued` | Explicitly started (see `/run` below) and waiting to be claimed. |
| `planning` | Declared in the enum; no code in the checked sources writes it (see "Not verified"). |
| `awaiting_approval` | The worker hit a policy gate and is waiting on a human approval decision. |
| `blocked` | Has unmet dependencies (or is a plan parent approved but not yet released). |
| `running` | Claimed by the worker and executing steps (or resumed after an approval). |
| `retrying` | A step failed, attempts remain; a `next_retry_at` backoff applies. |
| `verifying` | Declared in the enum; no code in the checked sources writes it (see "Not verified"). |
| `completed` | Terminal success: result stored, `completed_at` set. |
| `failed` | Terminal failure: attempts exhausted, policy denied, budget exceeded, or approval rejected / payload mismatch. |
| `cancelled` | Terminal: cancelled by the user (or by a plan-gate rejection). |
| `expired` | Terminal: deadline passed, or an approval request expired. |
| `pending_approval` | A plan parent created with `require_approval=true`; its subtasks are held until the plan is approved. |

Terminal states (no outgoing transitions in `ALLOWED_TASK_TRANSITIONS`):
`completed`, `cancelled`, `expired`. The API retry endpoint re-opens
`failed`, `expired` and `cancelled` tasks by resetting them to `pending`
(see below) — that is an explicit reset, not a transition in the table.

## Allowed transitions

The single source of truth is `ALLOWED_TASK_TRANSITIONS`
(`packages/domain/domain/__init__.py`). `validate_task_transition(current,
target)` returns whether `target` is in the set for `current`. Note: the
worker and API do **not** call `validate_task_transition` on every write —
most status updates are plain SQL `UPDATE`s. Only `cancel_task` in the API
checks it (see "Cancel").

| From | To |
| --- | --- |
| `pending` | `queued`, `blocked`, `cancelled`, `expired` |
| `blocked` | `queued`, `cancelled`, `expired` |
| `queued` | `planning`, `running`, `cancelled`, `expired` |
| `planning` | `awaiting_approval`, `running`, `failed`, `cancelled` |
| `awaiting_approval` | `running`, `cancelled`, `expired`, `failed` |
| `running` | `awaiting_approval`, `verifying`, `retrying`, `completed`, `failed`, `cancelled` |
| `retrying` | `running`, `failed`, `cancelled` |
| `verifying` | `completed`, `retrying`, `failed` |
| `pending_approval` | `blocked`, `cancelled` |
| `failed` | `queued` |
| `completed` | — (terminal) |
| `cancelled` | — (terminal) |
| `expired` | — (terminal) |

## Lifecycle, step by step

### 1. Creation — `pending` or `blocked`

`POST /api/v1/tasks` — `create_task` (`apps/api/app/main.py`):
inserts the task with `initial_status = TaskStatus.BLOCKED.value` when
`body.dependencies` is non-empty, otherwise `TaskStatus.PENDING.value`.
It also writes `task_dependencies` rows, a `task.created.v1` outbox event
(`enqueue_outbox_event`) and a `task.created` audit event
(`record_audit_event`). An `Idempotency-Key` header replays the cached
response instead of creating a second task.

`POST /api/v1/tasks/plan` — `plan_from_prompt` (`apps/api/app/main.py`):
parses the prompt (`parse_intent`, `build_execution_plan`) and, with
`auto_create_task`, inserts the parent task as `pending` in the database.
The **response** reports a different status than the row: `pending_approval`
when `require_approval` and subtasks were created, `blocked` when subtasks
were created without the approval gate, otherwise `pending`. The row itself
is moved to `pending_approval` by `create_gate`
(`apps/api/app/services/plan_gate.py`, `create_plan_gate`), which runs only
when `require_approval` and subtasks exist. Subtasks are created by
`create_subtasks_from_plan` (`apps/api/app/services/plan_subtasks.py`) with
status `blocked` when they have dependencies, otherwise `pending`.

### 2. Unblocking — `blocked` → `pending`

`process_pending_tasks` (`apps/worker/worker/main.py`), step 1: for each
`blocked` task whose dependencies are all `completed` (checked against
`task_dependencies`), the worker sets status `pending` and calls
`RedisTaskQueue.enqueue_task` (`apps/worker/worker/queue.py`) to put the
task id on the tenant's Redis sorted set (`ai:queue:{tenant_id}:tasks`).
A task whose parent is still `pending_approval` is skipped — the gate
holds the whole plan.

### 3. Claiming — `pending` / `queued` / `running` / `retrying`

`_claim_task_ids` (`apps/worker/worker/main.py`) selects tasks with status
in (`pending`, `queued`, `running`, `retrying`), unlocked or with an expired
lock, `next_retry_at` in the past, and no parent in `pending_approval`,
ordered by priority then creation time, and stamps a 60-second lease
(`locked_by`, `locked_at`, `lock_expires_at`). On PostgreSQL this uses
`FOR UPDATE SKIP LOCKED`; on SQLite a conditional `UPDATE`. Claiming sets
the lock only — it does **not** change `status`. The task is set to
`running` later, when the worker builds its plan (see step 5).

Note: the worker claims from the database, not from the Redis queue.
`RedisTaskQueue.dequeue_task` has no caller in the checked sources; the
Redis queue is currently written by the unblocking step only.

### 4. Approval gate — `running` → `awaiting_approval` → `running` / `failed` / `expired`

For each claimed task, `process_pending_tasks` calls `authorize_action`
(`policies`) with the task's risk level, autonomy level and remaining
budget.

- `DENY` → status `failed`, lock released, `error_detail` set to the
  policy reason, a failure notification is inserted
  (`_insert_task_notification`).
- `WAIT_FOR_APPROVAL` → if no `pending` approval request exists for the
  task, a new `approval_requests` row is inserted (`status='pending'`,
  24-hour expiry via `utc_after(24)`) and the task is set to
  `awaiting_approval` with its lock released; a `approval.requested.v1`
  outbox event is emitted. If a request already exists, the task is just
  unlocked and left `awaiting_approval`.
- Otherwise the task proceeds to planning/execution.

`POST /api/v1/approvals/{approval_id}/decision` — `decide_approval`
(`apps/api/app/main.py`):

- Rejects the decision (409) if the approval request is not `pending`, if
  the task is no longer `awaiting_approval` (the request is then marked
  `expired`), or if the task's input hash no longer matches the request's
  `payload_hash` (the request is marked `expired` **and the task is set to
  `failed`** with reason `approval_payload_mismatch`).
- If the request itself expired, the request is marked `expired` and the
  task is set to `expired`.
- On a valid decision: `approved` → task `running`; `rejected` → task
  `failed`. The update is conditional on the task still being
  `awaiting_approval` and not cancel-requested; otherwise the decision is
  rolled back with a 409.

The plan gate is separate from the per-task approval above. A plan parent
in `pending_approval` is released by `POST /api/v1/tasks/{task_id}/approve`
(`approve_plan`, `apps/api/app/services/plan_gate.py`): parent
`pending_approval` → `blocked` (its subtasks then unblock normally when
their dependencies complete). `POST .../reject` (`reject_plan`) cancels
the parent and every non-terminal subtask (`pending_approval` → `cancelled`).

### 5. Planning and execution — `→ running` → `completed` / `failed` / `retrying` / `cancelled` / `expired`

If the task has no plan yet, `process_pending_tasks` builds one
(`parse_intent` + `build_execution_plan`) and writes
`status = 'running'` with `started_at` (kept if already set). Steps run
one by one; before each step `_is_cancelled_or_timed_out` checks
`cancel_requested_at` and `deadline_at`:

- Cancel requested or already `cancelled` → task set to `cancelled`
  (partial step results stored in `result`).
- Deadline passed → task set to `expired`.

Each step resolves its agent with `resolve_agent_for_task(task_type)`
(`apps/worker/worker/agents.py`, via `TASK_TYPE_TO_AGENT`, default
`planning_coordination`) and executes the step's tool through
`ProductionToolGateway.execute`, limited to that agent's `allowed_tools`.
A successful tool call records a `tool.executed` audit event. Agent
handoff inside a run is guarded by `execute_agent_handoff`, which raises
on loops or on a handoff not listed in the source agent's `can_handoff_to`.

After all steps succeed, the worker checks the tenant budget
(`check_budget_before_execution`); exceeding it sets the task to `failed`.
Otherwise it synthesizes the final answer with
`synthesize_with_agent` (`apps/worker/worker/agents.py`) and sets the task
to `completed`, storing `result`, `cost_usd` and `completed_at`, and
emitting a `task.completed.v1` outbox event plus a `task.completed` audit
event. If the task was cancelled while synthesis ran, the guarded
`UPDATE` (…`AND status != 'cancelled'`) matches zero rows and the worker
instead writes `cancelled` with the partial results.

A step failure calls `_handle_task_failure`
(`apps/worker/worker/main.py`):

- Attempts remaining (`attempt_count + 1 < max_attempts`, default 3) →
  status `retrying`, `next_retry_at` set to now plus
  `compute_backoff_seconds(attempt)` (`apps/worker/worker/queue.py`:
  exponential backoff, base 2s, cap 120s, jitter). The claim loop picks it
  up again once `next_retry_at` passes.
- Attempts exhausted → status `failed`, `error_detail` set, the task is
  pushed to the dead-letter queue with `push_dlq`
  (`ai:dlq:{tenant_id}:tasks`, reason = the error, first 500 chars), a
  localized failure notification is inserted and a failure bubble is posted
  to the creator's chat (`_deliver_task_failure_to_chat`).

An unexpected exception anywhere in the per-task block is caught the same
way (rollback of that task's partial writes, then `_handle_task_failure`).

### 6. Lock recovery — `running` / `retrying` → `retrying` / `failed`

`reclaim_expired_locks` (`apps/worker/worker/main.py`) runs at the start of
each `process_pending_tasks` pass per tenant. Tasks in `running` or
`retrying` whose `lock_expires_at` has passed:

- Attempts remaining → `retrying` with a new `next_retry_at` backoff.
- Attempts exhausted → `failed` with reason
  `max_attempts_exceeded_after_lock_expiry`, and the task is pushed to the
  DLQ (`push_dlq`).

### 7. Cancel — `→ cancelled` (or cancel-requested)

`POST /api/v1/tasks/{task_id}/cancel` — `cancel_task`
(`apps/api/app/main.py`): the only endpoint that enforces the transition
table, via `validate_task_transition(current, TaskStatus.CANCELLED)` — a
409 otherwise. If the task is locked and currently `running` or
`retrying`, the worker is not interrupted: only `cancel_requested_at` (and
the reason in `error_detail`) is written and the status stays as-is; the
worker sees the flag at the next step check (step 5) or at completion and
writes `cancelled`. Otherwise the status is set to `cancelled` immediately.
A `task.cancelled` audit event is recorded either way.

### 8. Retry — `failed` / `expired` / `cancelled` → `pending`

`POST /api/v1/tasks/{task_id}/retry` — `retry_task`
(`apps/api/app/main.py`): allowed only from `failed`, `expired` or
`cancelled` (409 otherwise). It resets the task to `pending` and clears
`error_detail`, `result`, `next_retry_at`, the lock fields,
`cancel_requested_at`, `started_at` and `completed_at`, so the worker
claims it fresh. A `task.retried` audit event is recorded. Note this is a
reset, not a transition listed in `ALLOWED_TASK_TRANSITIONS` — the table
only allows `failed` → `queued`.

### 9. Manual start — `pending` / `queued` → `queued`

`POST /api/v1/tasks/{task_id}/run` — `run_task_now`
(`apps/api/app/services/plan_gate.py`): refuses (409) when the task or its
parent is in `pending_approval`, and refuses unless the task is `pending`
or `queued`; otherwise it sets status `queued`. This is the only writer of
`queued` for tasks found in the checked sources. (The `queued` value on
agent instances at `apps/api/app/main.py:2401` is a different table.)

## The Redis queue and the DLQ

`RedisTaskQueue` (`apps/worker/worker/queue.py`) is tenant-isolated:

- `enqueue_task` — deduplicates per task for one hour (`ai:dedup:{tenant}:{task_id}`,
  `SET NX EX 3600`); a duplicate returns success without re-queueing. The
  score is `priority * 1e12 + time.time()` in the sorted set
  `ai:queue:{tenant_id}:tasks`, so lower priority numbers sort first.
- `dequeue_task` — pops the lowest score and clears the dedup key. **Not
  verified as called anywhere in the checked sources** (see "Not verified").
- `push_dlq` — appends a JSON entry (`task_id`, `reason`, `payload`, `ts`)
  to `ai:dlq:{tenant_id}:tasks`.
- `list_dlq` — returns the newest-first DLQ entries (up to 100 by default,
  capped at 500); `None` when Redis is unavailable.
- `publish_event` — appends to the tenant event stream
  `ai:events:{tenant_id}` (max ~10,000 entries).
- `record_worker_heartbeat` — stamps `ai:worker:heartbeat` (1-hour TTL)
  for the API readiness probe.
- All methods fail soft: on Redis errors they log and return `False` /
  `None` instead of raising.

## Agents during a run

`apps/worker/worker/agents.py` does not change task status. It decides
**who** does the work once a task is `running`:

- `AGENT_CATALOG` defines seven agents (`research`, `coding`,
  `data_analysis`, `communication`, `knowledge`, `security_audit`,
  `planning_coordination`), each with allowed tools, `max_steps`,
  `max_cost_usd` and `timeout_seconds`.
- `TASK_TYPE_TO_AGENT` maps a task's `task_type` to an agent key
  (`research`→`research`, `code`→`coding`, `analysis`/`data_analysis`→
  `data_analysis`, `communication`→`communication`,
  `memory`/`knowledge`→`knowledge`, `security_audit`→`security_audit`,
  `general`/`schedule`/`device_action`→`planning_coordination`); unknown
  types fall back to `planning_coordination`.
- `resolve_agent_for_task(task_type)` returns the agent spec.
- `execute_agent_handoff(from_agent, to_agent, visited_agents)` returns
  the target spec, raising on a loop or an unauthorized handoff.
- `synthesize_with_agent(...)` runs the final bounded LLM synthesis with
  the agent's complexity, cost cap and timeout, treating all tool/document
  output as untrusted data.

## Timeline view

`build_run_timeline` (`apps/worker/worker/run_timeline.py`) is read-only:
it builds an ordered event list for one task from `created_at`,
`started_at`, `audit_events`, `approval_requests` and `completed_at`.
Its own header note says it has **no production caller yet**, and no
caller was found in the checked sources.

## Not verified

- **`planning` and `verifying` have no writers in the checked sources.**
  Both are declared in `TaskStatus` and in `ALLOWED_TASK_TRANSITIONS` and
  have Arabic labels in `_TASK_STATUS_LABELS`, but no `UPDATE` in
  `apps/api/app/main.py`, `apps/api/app/services/plan_gate.py`,
  `apps/api/app/services/plan_subtasks.py` or `apps/worker/worker/main.py`
  sets a task to either status. The worker goes from claim straight to
  `running` when it builds the plan.
- **`RedisTaskQueue.dequeue_task` has no caller in the checked sources.**
  The worker claims tasks from the database (`_claim_task_ids`); the Redis
  queue is only written (by the unblocking step) and never read there.
- **The transition table is not enforced on most writes.** Only
  `cancel_task` calls `validate_task_transition`. Worker SQL updates and
  the retry/gate endpoints write statuses directly, so a status can in
  principle move along a path the table does not list (e.g. retry resets
  `cancelled` → `pending`, which the table forbids).
- **`build_run_timeline` has no production caller** (stated in its own
  header note; confirmed by grep over the checked sources).
- **Approval timeout sweeping was not checked.** `decide_approval`
  expires requests lazily when a decision is attempted; whether a
  background job (`apps/worker/worker/approval_timeout.py`) also expires
  stale approvals was outside the sources listed for this task.
- **Migrations / the `tasks` table definition were not checked**, so
  column defaults (e.g. `max_attempts`) are reported only as the code
  reads them (`max_attempts or 3` in `_handle_task_failure`).
