# Agent registry (`apps/api/app/agent_registry.py`)

M7 slice 1: evaluations, structured agent messages, and a supervisor scan.
Kept out of `main.py` on purpose. Source:
`apps/api/app/agent_registry.py` (229 lines), verified against current main
`8e3e5e4c94d3e37ae9bada51e2bb41c3cce29d25` ("MUSE_TASKS: batch 13
(tasks 479-528)"); the batch base commit was `9f75c92`.

## What the module does

Three features in one module:

1. **Evaluations** — evidence per definition version. A definition whose
   policies set `require_evaluation=true` cannot be approved until its
   latest evaluation passed (`check_evaluation_gate`, called from the
   approve handler in `main.py`). Definitions without that flag approve
   exactly as before.
2. **Structured agent messages** — messages carry `kind`, `task_id`,
   `correlation_id`, `payload`, and optional `confidence`
   (`post_message`, `list_messages`). Writing one needs `agent:write`
   and the task must belong to the caller's tenant.
3. **Supervisor scan** — reads tasks and messages and records at most one
   OPEN finding per (task, kind): `timeout`, `repeated_failure`,
   `low_confidence` (`supervisor_scan`). It only records; it never
   changes a task. Resolving is explicit (`resolve_finding`).

Constants: `LOW_CONFIDENCE = 0.5`; `MESSAGE_KINDS = ("request",
"result", "handoff", "escalation", "info")`; `FINDING_KINDS =
("timeout", "repeated_failure", "low_confidence")`.

## Routes (`register_agent_registry`)

All routes are registered by `register_agent_registry(app)`, under the
`Agents` tag. Permissions come from `require_perm` on each handler.

| Method | Path | Handler | Permission |
| --- | --- | --- | --- |
| POST | `/api/v1/agents/definitions/{definition_id}/evaluations` | `record_evaluation` | `agent:write` |
| GET | `/api/v1/agents/definitions/{definition_id}/evaluations` | `list_evaluations` | `agent:read` |
| POST | `/api/v1/agents/messages` | `post_message` | `agent:write` |
| GET | `/api/v1/agents/messages?task_id=...` | `list_messages` | `agent:read` |
| POST | `/api/v1/agents/supervisor/scan` | `run_scan` | `agent:write` |
| GET | `/api/v1/agents/supervisor/findings` | `list_findings` | `agent:read` |
| POST | `/api/v1/agents/supervisor/findings/{finding_id}/resolve` | `resolve_finding` | `agent:write` |

`record_evaluation` and `post_message` return 201. `list_findings`
takes `open_only` (default `True`); with it off it also returns resolved
findings.

## What calls it

- `main.py` calls `register_agent_registry(app)` at app setup (line 5205
  in the copy fetched for this page), which wires all seven routes above.
- `main.py` calls `check_evaluation_gate(conn, defn)` from the agent
  definition approve handler (line 2336), before setting
  `status = 'approved'`. It raises a 409 `ApiError` when
  `policies.require_evaluation` is `true` and the latest evaluation is
  missing or failed.
- The background worker calls `supervisor_scan` lazily from
  `run_supervisor_scan_safely` in `apps/worker/worker/main.py`
  (lines 929–946; the import is inside the function). It runs only when
  `A30_SUPERVISOR_SCAN_ENABLED` is set (`SUPERVISOR_SCAN_ENABLED`,
  line 925), loops over every active tenant, and never raises — failures
  are logged as `worker.supervisor_scan_failed`. The worker loop gates
  the call on the same flag plus an interval (lines 1018–1020).

## What it reads and writes

Every query is tenant-scoped (`tenant_id = ctx.tenant_id`).

Reads:

- `agent_definitions` — `_load_definition` (404 if missing or another
  tenant's) and `check_evaluation_gate` (reads the definition's
  `policies` JSON).
- `agent_evaluations` — `check_evaluation_gate` reads the latest row
  (`ORDER BY created_at DESC LIMIT 1`); `list_evaluations` reads up to
  100 rows, newest first.
- `tasks` — `post_message` checks the task exists in the caller's
  tenant (404 otherwise); `supervisor_scan` reads running/retrying
  tasks with a `deadline_at`, and failed tasks with `attempt_count` /
  `max_attempts`.
- `agent_messages` — `list_messages` reads up to 200 rows for a task,
  oldest first; `supervisor_scan` reads `result` messages with a
  non-null `confidence` below the threshold.
- `supervisor_findings` — `_open_finding` checks for an existing OPEN
  row before inserting; `list_findings` reads up to 200 rows, newest
  first; `resolve_finding` reads the row (404 if missing or another
  tenant's).

Writes:

- `agent_evaluations` — `record_evaluation` inserts one row per call,
  stamped with the definition's current `version` as
  `definition_version`, plus an `audit_events` row via
  `record_audit_event` (`action="agent_evaluation.recorded"`).
- `agent_messages` — `post_message` inserts one row per call.
  Unlike `record_evaluation`, it records no audit event.
- `supervisor_findings` — `_open_finding` inserts one row per new
  finding (detail truncated to 500 characters); `resolve_finding`
  sets `resolved_at`. Resolving is idempotent: it returns
  `{"resolved": true}` even if the finding was already resolved.

Validation, in the handlers: `EvaluationBody` requires `suite` (1–100
characters), `score` 0–1, and `passed`; `MessageBody` requires a `kind`
in `MESSAGE_KINDS` (anything else is a 400) and `correlation_id`
(1–200 characters); path and query ids go through `require_uuid`.
Note `list_messages` does not check that the task exists — it only
filters by tenant and `task_id`, so an unknown task returns an empty
list rather than a 404.

Tables are created by migration `0037_agent_registry_m7`
(`migrations/versions/0037_agent_registry_m7.py`):
`agent_evaluations`, `agent_messages`, `supervisor_findings`.

## Supervisor scan rules (`supervisor_scan`)

- `timeout` — a `running` or `retrying` task whose `deadline_at` is in
  the past. Dates are parsed by `_as_dt` (ISO 8601, `Z` accepted).
- `repeated_failure` — a `failed` task with
  `attempt_count >= max_attempts`.
- `low_confidence` — a `result` message with
  `confidence < LOW_CONFIDENCE` (0.5).
- `_open_finding` enforces at most one OPEN finding per
  (task, kind): if one already exists, no new row is written.
- `supervisor_scan` returns only the findings opened by that call;
  `run_scan` wraps that as `{"opened": [...], "count": n}`.

## Tests

- `tests/unit/test_agent_registry_m7.py` (`TestM7`) — imports
  `supervisor_scan` directly and exercises the routes through
  `TestClient` against the real app: auth required
  (`test_requires_auth`); evaluation record/list plus tenant isolation
  (`test_evaluation_record_list_and_isolation`); the approval gate
  only when the policy requires it
  (`test_approval_gate_only_when_policy_requires_it`); structured
  messages and tenant scoping
  (`test_messages_structured_and_tenant_scoped`); scan finds, dedupes
  and resolves (`test_supervisor_scan_finds_dedupes_and_resolves`);
  scan respects an injected `now`
  (`test_scan_function_respects_injected_now`).
- `tests/unit/test_supervisor_worker_m7.py` — the worker wiring of
  `supervisor_scan`: the scan is off by default
  (`test_flag_defaults_off`); when enabled it records findings once
  and never touches the task
  (`test_enabled_records_findings_once_and_never_touches_the_task`);
  it never raises (`test_never_raises`); the loop wiring is gated
  (`test_loop_wiring_is_gated`).
- `tests/unit/test_migration_0037_agent_registry.py` — migration
  `0037_agent_registry_m7`: revision chain, upgrade is additive-only,
  downgrade drops exactly the three tables above, RLS is tenant-scoped
  with a check.

No other test file names this module. The tests were not run as part of
this docs-only page; the claims above are checked against the source
and the test files as read, not against a test run.
