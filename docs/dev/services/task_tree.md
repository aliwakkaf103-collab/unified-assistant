# `task_tree` — parent/child tasks and handoff (`app/services/task_tree.py`)

> Scope: this page describes only what the code does today (base `35575ad`).
> It is a developer reference for `apps/api/app/services/task_tree.py`
> (multi-agent ops 8 and 9), not a design proposal. Where the code was not
> read, the page says so instead of guessing.

## Sources checked (base `35575ad`)

| File | What it contributes |
| --- | --- |
| `apps/api/app/services/task_tree.py` — `max_children`, `ChildTaskRequest`, `HandoffRequest`, `_get_task`, `check_child_allowed`, `bound_text`, `_result_text`, `create_child_task`, `get_task_tree`, `handoff_task_result`, `register_task_tree_routes` | Everything on this page. |
| `apps/api/app/main.py` — `register_task_tree_routes` (import line 207, call line 249) | The only caller found in the checked sources. |
| `tests/unit/test_task_tree_handoff_m1.py` — `TestTaskTree` (7 tests) | The tests that cover this module. |

## What it does

The module implements two multi-agent operations (module docstring,
`task_tree.py`):

- **Op 8 — parent/child tasks.** A parent task can own at most
  `MAX_CHILD_TASKS` direct children, one level only, and the sum of the
  children's `budget_max_usd` can never exceed the parent's
  `budget_max_usd`. The tenant daily/monthly budget guard is applied too
  (`create_child_task`, `check_child_allowed`).
- **Op 9 — handoff.** A completed task's result is copied, bounded, into
  another task's input under `"handoff"`, with an audit event. Handed-off
  text is untrusted data and is flagged so (`handoff_task_result`).

Limits coded in the module (`task_tree.py`): `DEFAULT_MAX_CHILDREN = 8`,
`HANDOFF_MAX_CHARS = 4000`, `HANDOFF_MAX_PER_TASK = 5`,
`INPUT_MAX_CHARS = 65536`, `HANDOFF_OPEN_STATUSES = ("pending", "blocked",
"queued")`.

`max_children()` reads the cap from the `A30_MAX_CHILD_TASKS` environment
variable, clamped to 1–50; an unparseable value falls back to
`DEFAULT_MAX_CHILDREN` (8).

## Entry points

All three routes live on the module's own `APIRouter` (tag `Tasks`) and are
mounted directly on the app by `register_task_tree_routes(app)`, which adds
each router route with `app.add_api_route` — the same plain-`APIRoute`
pattern the other route modules in `main.py` use. The only caller found in
the checked sources is `main.py` (import line 207, `register_task_tree_routes(app)`
line 249); no other Python caller was checked (see "Review notes").

| Route | Function | Permission | Result |
| --- | --- | --- | --- |
| `POST /api/v1/tasks/{parent_id}/children` (202) | `create_child_task` | `task:write` | New child task, status `pending`. |
| `GET /api/v1/tasks/{task_id}/tree` | `get_task_tree` | `task:read` | Parent, children (max 100 rows), budget rollup. |
| `POST /api/v1/tasks/{task_id}/handoff` | `handoff_task_result` | `task:write` | Handoff entry appended to the target's input. |

### `create_child_task` — `POST /api/v1/tasks/{parent_id}/children`

Request body is `ChildTaskRequest`: `title` (1–300 chars, required),
`task_type` (default `"general"`, 1–64 chars), `priority` (1–5, default 3),
`input` (object, default `{}`), `budget_max_usd` (greater than 0, at most
10,000, default 0.5). `parent_id` must be a UUID (`require_uuid`).

Steps, in order (`create_child_task`):

1. Rejects an `input` whose JSON serialisation exceeds `INPUT_MAX_CHARS`
   (64 KB) with 422 `VALIDATION_ERROR`.
2. Loads the parent with `_get_task(..., lock=True)` — 404 `NOT_FOUND` if
   absent in this tenant — and its siblings (`SELECT id, status,
   budget_max_usd FROM tasks WHERE parent_task_id = ? AND tenant_id = ?`).
3. Runs the pure guard `check_child_allowed` (below) and the tenant guard
   `check_budget_before_execution` (imported from `app.services.budget`).
   On either failure it writes a `task.child_rejected` audit event with
   outcome `denied`, commits so the denial row survives the raise, then
   re-raises — a `BudgetExceededError` becomes 409
   `TENANT_BUDGET_EXCEEDED`.
4. Inserts the child into `tasks` with status `'pending'`, `project_id`
   copied from the parent, `created_by` the caller, a fresh `operation_id`,
   and the supplied title, type, priority, input and budget.
5. Enqueues an outbox event `task.created.v1` (source `ai.tasks`) with the
   child id, project id, priority and `parent_task_id`
   (`enqueue_outbox_event`).
6. Writes a `task.child_created` audit event with outcome `success` and
   metadata `parent_task_id`, `budget_max_usd`, `cap`
   (`record_audit_event`).
7. Returns 202 with `{id, parent_task_id, status: "pending", created_at}`.

`check_child_allowed(parent, siblings, new_budget, cap)` raises 409 when:

- the parent is itself a child (`parent_task_id` set) — "A child task
  cannot have children (one level only)";
- the parent is terminal (`completed`, `failed`, `cancelled`, `expired`);
- the live siblings (status other than `cancelled`) already reach `cap` —
  `CHILD_CAP_REACHED`, with `cap` and `children` in the error detail;
- the live siblings' allocated budget plus `new_budget` exceeds the
  parent's `budget_max_usd` — `PLAN_BUDGET_EXCEEDED`, with
  `parent_budget_usd`, `allocated_usd` and `requested_usd` in the detail.

Cancelled siblings free both a slot and their budget, because the guard
counts only non-cancelled siblings.

### `get_task_tree` — `GET /api/v1/tasks/{task_id}/tree`

`get_task_tree` loads the task with `_get_task` (404 if absent in this
tenant). If the task has a `parent_task_id`, the root of the returned tree
is that parent, not the requested task. Children are read with `SELECT id,
title, task_type, status, budget_max_usd, cost_usd, created_at,
completed_at, error_detail FROM tasks WHERE parent_task_id = ? AND
tenant_id = ? ORDER BY created_at ASC, id ASC LIMIT 100`. The cap is at
most 50 (`max_children`), so the 100-row limit cannot truncate a real
tree.

Response (`ok_response`): the `parent` object exposes only `id`, `title`,
`task_type`, `status`, `budget_max_usd`, `cost_usd`, `created_at`; `children`
is the raw row list; `rollup` is:

- `child_count` — live (non-cancelled) children; `child_cap` from
  `max_children()`; `slots_left` (never negative);
- `by_status` — counts per status over all children, cancelled included;
- `budget_usd` (parent budget), `allocated_usd` (live children's budgets),
  `unallocated_usd` (never negative), `spent_usd` (all children's
  `cost_usd`), `over_budget` (`spent_usd` above the parent budget).

This endpoint only reads; it writes nothing and takes no lock
(`get_task_tree`).

### `handoff_task_result` — `POST /api/v1/tasks/{task_id}/handoff`

Request body is `HandoffRequest`: `from_task_id` (1–64 chars, required),
`max_chars` (1–4000, default `HANDOFF_MAX_CHARS` = 4000). Both ids must be
UUIDs (`require_uuid`); handing a task off to itself is 422
`VALIDATION_ERROR`.

Checks, in order (`handoff_task_result`):

1. Target loaded with `_get_task(..., lock=True)`, source with `_get_task`
   (no lock). Either absent in this tenant is 404, so a cross-tenant
   source is a 404, not a 409.
2. Source and target must be in the same project, else 409 `CONFLICT`.
3. Source status must be `completed`, else 409.
4. Target status must be in `HANDOFF_OPEN_STATUSES` (`pending`,
   `blocked`, `queued`), else 409.
5. The target's `input` JSON is parsed (unparseable input is treated as
   `{}`); its `handoff` list must hold fewer than `HANDOFF_MAX_PER_TASK`
   (5) entries, else 409 `HANDOFF_CAP_REACHED`.
6. The same `from_task_id` must not already be in the target's `handoff`
   list, else 409.
7. The source result must be non-empty after `_result_text` (which renders
   `None` as `""`, a dict/list as JSON, anything else with `str`), else
   409.

The result text is cut to `max_chars` by `bound_text`, which returns the
text and whether it was truncated. The appended entry is
`{from_task_id, from_title}` (title cut to 120 chars), `text`, `truncated`,
`original_chars`, `untrusted: True`, `at` (current UTC time). If the
re-encoded input would exceed `INPUT_MAX_CHARS` (64 KB), the handoff is
rejected with 409. The target row is updated with
`UPDATE tasks SET input = ?, updated_at = ?`, a `task.handoff` audit event
is written with `from_task_id`, `chars`, `original_chars` and `truncated`,
and the response is `{task_id, from_task_id, chars, original_chars,
truncated, handoff_count}`.

The `untrusted: True` flag is the module's own warning (module docstring):
handed-off text is data from another task's result, not an instruction —
consumers must not treat it as trusted.

## What it reads and writes

| Store | Read by | Written by |
| --- | --- | --- |
| `tasks` table | `_get_task` (`SELECT * FROM tasks WHERE id = ? AND tenant_id = ?`, with `FOR UPDATE` on PostgreSQL only — `_lock_suffix`); sibling/children selects in `create_child_task` and `get_task_tree` | `create_child_task` (`INSERT INTO tasks`, status `'pending'`); `handoff_task_result` (`UPDATE tasks SET input = ?, updated_at = ?`) |
| `audit_events` (via `record_audit_event` from `app.helpers`) | — | `create_child_task` (`task.child_created` on success, `task.child_rejected` on denial); `handoff_task_result` (`task.handoff`) |
| Outbox (via `enqueue_outbox_event` from `app.helpers`) | — | `create_child_task` (`task.created.v1`) |

Helpers imported from elsewhere: `db_session` / `DBConnection`
(`app.db`), `ApiError` / `require_perm` (`app.deps`), `TenantContext`
(`domain`), `ok_response` (`app.envelope`), `enqueue_outbox_event` /
`record_audit_event` / `require_uuid` / `utc_now` (`app.helpers`),
`BudgetExceededError` / `check_budget_before_execution`
(`app.services.budget`). No other module in the checked sources imports
from `task_tree` — the routes are the only surface, reached over HTTP
after `register_task_tree_routes` in `main.py`.

What this module does **not** do: it never touches the worker queue or
Redis, and it never changes a task's status — the child is created
`pending` and the handoff only rewrites the target's `input`. Claiming and
running a pending child happen elsewhere (outside this module's scope).

## Tests that cover it

`tests/unit/test_task_tree_handoff_m1.py` — `TestTaskTree`, 7 tests, run
against the real app with `TestClient(app)` on a temporary SQLite database
and two tenants (`alpha`, `beta`). Tests were read, not run; no test
result is claimed here.

| Test | What it checks (as written) |
| --- | --- |
| `test_child_cap_enforced` | 8 children succeed at cap 8, the 9th is 409 `CHILD_CAP_REACHED`; the tree rollup then shows `child_count` 8, `slots_left` 0, 8 children. |
| `test_cancelled_child_frees_a_slot_and_budget` | A cancelled child frees its slot and its budget for a new child. |
| `test_parent_budget_guard` | A child that would push allocated budget over the parent's is 409 `PLAN_BUDGET_EXCEEDED`; rollup `allocated_usd` / `unallocated_usd` match. |
| `test_no_grandchildren_and_tenant_isolation` | A child cannot have children (409); the other tenant gets 404 on the tree and on child creation; a non-UUID id is 400; the tree of a child resolves to its parent. |
| `test_denial_is_audited` | A rejected child creation leaves a `task.child_rejected` row in `audit_events`. |
| `test_handoff_bounded_and_audited` | A 9,000-char result handed off with default `max_chars` is truncated to 4,000 chars (`truncated` true), stored with `untrusted` true, audited as `task.handoff`; repeating the same handoff is 409. |
| `test_handoff_rejections` | Source not completed (409), self-handoff (422), completed target (409), other tenant (404), `max_chars` 4001 (422), `max_chars` 1 (200). |

No other test file for this module was found in the checked sources: the
only filename containing `task_tree` under `tests/` at base `35575ad` is
`test_task_tree_handoff_m1.py` (see "Review notes").
