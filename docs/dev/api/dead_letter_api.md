# Dead-letter API (`dead_letter_api.py`)

Source module: `apps/api/app/dead_letter_api.py` (38 lines, S33).
Base commit `9f75c92`; verified unchanged on current main
`8e3e5e4c94d3e37ae9bada51e2bb41c3cce29d25` — the module, its test file,
`apps/worker/worker/queue.py`, `apps/api/app/main.py` (register call and
retry route), and `apps/api/app/deps.py` are byte-identical at both commits,
so the line numbers below hold for both. All paths are under
`01_Projects/A30_AI_Executive/Implementation/AI-Platform/` unless noted.
`docs/dev/api/` did not exist on main before this page.

## What it does

Read-only view of tasks that exhausted retries, so failed work is visible
instead of vanishing (module docstring). `register_dead_letter` registers
exactly one route and nothing else; the module has no other public function.
It never re-runs, deletes, or modifies a dead task.

## Route

- `GET /api/v1/dead-letter/tasks` — handler `list_dead_letter`, defined
  inside `register_dead_letter` (`dead_letter_api.py`).
- Query parameter `limit`: default 50, minimum 1, maximum `MAX_LIMIT` = 200
  (`list_dead_letter`, `Query(default=50, ge=1, le=MAX_LIMIT)`).
- Auth: `require_perm("task:read")` (`deps.py:128`, `require_perm`) — a
  caller whose role lacks `task:read` gets 403 `POLICY_DENIED`; no session
  at all gets 401 (see Tests). The tenant comes from the session context:
  `get_current_context` (`deps.py:41`) builds the `TenantContext`, and
  `list_dead_letter` reads `ctx.tenant_id`.
- The route summary states the distinct path exists because
  `/tasks/{task_id}` is registered first; tag is `Tasks`.
- Response shape, via `ok_response` (`envelope.py:41`):
  `{"data": {"items": [...], "dlq_available": true|false}, "meta": {...}}`.
  When the queue backend is unreachable the endpoint still returns 200 with
  `{"items": [], "dlq_available": false}` instead of faking an empty list
  (`list_dead_letter`).

## What calls it

- `register_dead_letter(app)` is called once, from `apps/api/app/main.py:5197`
  (imported at `main.py:184`). That is the only caller in the API: the name
  occurs twice in `main.py` — the import and the call.
- At runtime the only caller of the route is an HTTP client holding a session
  with `task:read` permission.

## What it reads and writes

Reads (all through one call):

- `RedisTaskQueue().list_dlq(tenant_id=ctx.tenant_id, limit=limit)`
  (`list_dead_letter`). `list_dlq` (`apps/worker/worker/queue.py:114`)
  reads the Redis list `ai:dlq:{tenant}:tasks` with `lrange` over the last
  `limit` entries (clamped inside `list_dlq` to at most 500) and returns
  them newest-first (`reversed(raw)`). Each entry is a JSON object with
  `task_id`, `reason`, `payload`, `ts`; an entry that does not parse becomes
  `{"task_id": null, "reason": "unparseable_entry"}` (`list_dlq`).
  `list_dlq` returns `None` when Redis is unavailable (`_get_client`
  returns `None`, or the read raises), which is what makes
  `list_dead_letter` answer `dlq_available: false`.
- `RedisTaskQueue` is imported lazily inside `list_dead_letter`
  (`from worker.queue import RedisTaskQueue`) so the API still boots when
  the worker package is absent; on `ImportError` the queue is treated as
  unavailable and the endpoint answers `dlq_available: false`.

Writes: none. The module performs no database access, no Redis write, and
exposes no POST/PUT/DELETE route.

Who writes the queue this page reads (producers, for context):

- `push_dlq` (`apps/worker/worker/queue.py:100`) appends one JSON entry
  (`task_id`, `reason`, `payload`, `ts`) to `ai:dlq:{tenant}:tasks` with
  `rpush`, and increments the `queue.dlq` metric.
- `reclaim_expired_locks` (`apps/worker/worker/main.py:45`) calls
  `push_dlq` with reason `max_attempts_exceeded_after_lock_expiry` when a
  task whose lock expired has reached `max_attempts`.
- `_handle_task_failure` (`apps/worker/worker/main.py:613`) calls
  `push_dlq` with reason `str(error)[:500]` and payload `{"step_results":
  step_results}` when a task fails and `attempts >= max_attempts`.

Re-running a dead task is not this module's job: it goes through
`POST /api/v1/tasks/{task_id}/retry`, handler `retry_task`
(`apps/api/app/main.py:2721`).

## Tests

`tests/unit/test_wave7_dead_letter.py` (94 lines, class `TestDeadLetter`)
is the only test file that covers this endpoint — found by listing
`tests/unit/` on the repo tree and checking the `tests/integration/` and
`tests/security/` listings, which contain no dead-letter file. It exercises
the route through the real app (`from app.main import app`); it does not
import `dead_letter_api` by name. Its three tests, all using
`FakeRedis` patched over `worker.queue.RedisTaskQueue._get_client`:

- `test_lists_entries_newest_first` — two entries come back newest-first
  with `task_id` and `reason`, `dlq_available` true, status 200.
- `test_unavailable_queue_reported_not_faked` — backend `None` returns
  200 with `dlq_available` false and `items` empty.
- `test_unauthenticated_rejected` — no session returns 401.

No test covers the `ImportError` (worker package absent) branch or the
unparseable-entry branch of `list_dlq`. The tests were read, not run, for
this page; no test run is claimed here.
