# plan_subtasks — plan steps to child tasks

Developer page for `apps/api/app/services/plan_subtasks.py` (multi-agent op 7).
Base commit: `35575ad`. The module is 89 lines and has one public function.

## What it does

`create_subtasks_from_plan()` turns a generated plan into child tasks linked
to the parent task: each plan step becomes one row in `tasks` with
`parent_task_id` set to the parent, and each step's `depends_on` becomes rows
in `task_dependencies` between the children. The parent then becomes a rollup:
it is blocked until every child has completed, and its `plan_json` is replaced
with a single cheap rollup step so the worker does not execute the whole plan
twice. If a child fails, the parent stays `blocked` until the child is retried
or cancelled (module docstring).

## Entry points

| Function | What it does |
| --- | --- |
| `create_subtasks_from_plan(conn, *, tenant_id, project_id, user_id, parent_task_id, plan, task_type, task_input, budget_max_usd, now)` | The only public entry point. Builds the children, their dependencies, and the parent rollup; returns a list of dicts (`id`, `step_id`, `title`, `status`, `depends_on`). |
| `_cap()` | Returns the child cap by calling `max_children()` from `app.services.task_tree` (one cap shared with `POST /tasks/{id}/children`). |
| `ROLLUP_TITLE` | Constant: `"تجميع نتائج المهام الفرعية"` — an MSA placeholder, owner to confirm (comment in the source). |

## Behaviour of `create_subtasks_from_plan()`

- Steps are sorted by `order` and truncated to `_cap()`; with no steps it
  returns `[]` and writes nothing.
- Each step gets a fresh `uuid4()` id, mapped from its `step_id`.
- Child budget is split evenly: `round(max(budget_max_usd / len(steps), 0.01), 4)`.
- A child is `blocked` when it has dependencies, otherwise `pending`.
  Dependencies naming an unknown step, or the step itself, are dropped.
- Each child is inserted into `tasks` with priority `2`, title truncated to
  280 characters (`"step"` when the step has no title), `input` =
  `task_input` plus `step_id`, and `plan_json` holding a single step — the
  step itself with `depends_on: []` and `order: 1` — plus `parent_task_id`.
- One `task_dependencies` row is inserted per child dependency.
- Parent rollup: a `task_dependencies` row is inserted from the parent to
  every child, then the parent row is updated to `status = 'blocked'` with a
  `plan_json` that keeps the original plan, adds `"decomposed": true` and
  `child_task_ids`, and replaces `steps` with a single `"rollup"` step
  (`action_type: "verify"`, `tool_name: "knowledge_search"`,
  `risk_level: "low"`, `requires_approval: false`,
  `estimated_cost_usd: 0.003`, title `ROLLUP_TITLE`).

## Cap

`_cap()` → `max_children()` in `app/services/task_tree.py`: the
`A30_MAX_CHILD_TASKS` environment variable, default `8`
(`DEFAULT_MAX_CHILDREN`), clamped to 1–50; an unparseable value falls back to
the default.

## Callers

One call site, in `plan_from_prompt()` in `apps/api/app/main.py`
(`POST /api/v1/tasks/plan`, permission `task:write`):

- It runs only when the request body has `auto_create_task` and
  `create_subtasks` set. `create_subtasks` defaults to `False`
  (`PlanExecuteRequest` in `packages/contracts/contracts/__init__.py`).
- The parent task is inserted first (project existence checked by the caller),
  then `create_subtasks_from_plan()` is called with `plan.to_dict()`,
  `task_type` from the parsed intent, and `task_input` holding `risk_level`
  and `autonomy_level`.
- If `require_approval` is set with subtasks, `create_plan_gate()` (from
  `app.services.plan_gate`) is called afterwards; `require_approval` without
  both `auto_create_task` and `create_subtasks` is rejected with 422.
- The response task status is `pending_approval` (approval + subtasks),
  `blocked` (subtasks, no approval), or `pending` (no subtasks); the
  returned subtask list is included as `subtasks` when requested.

## What it reads and writes

Reads:

- The `plan` dict passed in: `steps[]` with `step_id`, `order`, `title`,
  `depends_on`.
- The `A30_MAX_CHILD_TASKS` environment variable, via `_cap()` /
  `max_children()`.
- No database reads: the function itself never `SELECT`s. The caller checks
  the project exists before calling it.

Writes (all through the `conn` passed in, same transaction as the caller):

- `INSERT INTO tasks` — one row per child (up to the cap).
- `INSERT INTO task_dependencies` — one row per child dependency, plus one
  row from the parent to each child.
- `UPDATE tasks SET status = 'blocked', plan_json = ?` — the parent rollup.

## Tests that cover it

`tests/unit/test_agent_presets_and_plan_subtasks_m1.py` (op 7 tests; read,
not run):

- `test_default_plan_unchanged_no_children` — plan without `create_subtasks`
  leaves the task `pending` with no `subtasks` key.
- `test_subtasks_linked_with_dependencies` — `create_subtasks=True` makes the
  parent `blocked`, children `pending`/`blocked`/`blocked` in order with the
  expected `depends_on` chains, `parent_task_id` links, and a parent
  `plan_json` containing `decomposed`.
- `test_worker_runs_children_in_order_then_parent` — drives
  `process_pending_tasks()` from the worker and expects children then parent
  to reach `completed`.
- `test_subtasks_not_created_without_task` — `create_subtasks=True` with
  `auto_create_task=False` returns no task.
- `test_blocked_prompt_creates_nothing` — a blocked prompt with
  `create_subtasks=True` does not return a 500.
