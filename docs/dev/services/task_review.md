# task_review.py — multi-agent op 10 reviewer step

Source: `apps/api/app/services/task_review.py` (base `35575ad`).
Every claim below cites a function name from that file.

## What it does

`review_task` scores a finished child task's result 0–100 and records a
verdict of `pass` or `fail`. The pass threshold is `PASS_THRESHOLD` (60).
A fail triggers at most one bounded retry: the child goes back to `pending`
and can be re-run; a second fail ends in `review_failed` and the task can
not be reviewed again (`review_task`, `decide`).

Scoring tries the LLM first and falls back to a deterministic heuristic:

- `llm_review` makes at most one free-tier Gemini call per review, using
  the op 6 reviewer preset instructions from `preset_definition_fields`
  (`"reviewer"`). The goal and result are sent as untrusted data wrapped in
  `<<<GOAL ... GOAL>>>` / `<<<RESULT ... RESULT>>>` markers, never as
  instructions. The reply must be JSON `{"score": 0–100, "reasons": [...]}`,
  parsed by `_parse_llm`.
- When no free model is available, the call fails, or the answer cannot be
  parsed, `llm_review` returns `None` and `review_task` falls back to
  `heuristic_review`, flagging the review `heuristic: true`. An empty
  result always scores 0 in `heuristic_review` and skips the model call
  entirely (`review_task`).

`list_task_reviews` returns the review history of a task (latest 10
attempts, oldest first). Nothing in this module loops or schedules work;
the retry only resets the child task to `pending` for the normal task
runner to pick up again.

## Entry points

| Function | What it does |
| --- | --- |
| `review_task` | `POST /api/v1/tasks/{task_id}/review`. Requires `task:write` (`require_perm`). Scores the result, inserts a `task_reviews` row, audits `task.reviewed`, and on a retry also resets the task and audits `task.retried`. Returns the review id, score, verdict, `heuristic`, `retried`, `retry_count`, `final_state`, `task_status`, and `duration_ms`. |
| `list_task_reviews` | `GET /api/v1/tasks/{task_id}/reviews`. Requires `task:read` (`require_perm`). Returns `items` (up to 10, by attempt) and `latest`. |
| `register_task_review_routes` | Registers both routes above on the FastAPI app. |
| `heuristic_review(goal, result)` | Pure deterministic scorer: 40 base for a non-empty result, +20 for ≥40 chars, +10 for ≥200 chars, +20/+10 for goal-word overlap ≥50% / >0, −30 for error markers (`traceback`, `exception`, `error:`, `failed to`, `cannot `, `could not`); clamped to 0–100. Empty result is always 0 (`fail`). |
| `llm_review(goal, result)` | One free-tier call via `tracked_generate` (`task_type="task_review"`, 30 s timeout). Returns `None` on any problem so the caller falls back to the heuristic. |
| `_parse_llm(content)` | Extracts the first `{...}` JSON object and returns `(score, reasons)` clamped to 0–100, or `None` if there is no JSON or no numeric score. |
| `decide(attempt_retries, verdict, retry_allowed)` | Pure: `pass` → `("passed", False)`; `fail` with retries left and retry allowed → `("retry_queued", True)`; otherwise `("review_failed", False)`. At most `MAX_RETRIES` (1) retry per task. |
| `result_text(raw)` | Normalises a task result to text (JSON-dumps dicts/lists, `str` otherwise, `""` for `None`). |
| `_goal_text(task)` | Builds the goal text from the task title plus the first string found under `goal` / `input` / `text` / `query` / `prompt` in the task input (JSON-parsed if it is a string). |
| `_prior(conn, task_id, tenant_id)` | Returns `(attempt_count, retry_count, last_final_state)` from `task_reviews`, ordered by attempt. |
| `_load_reviewable(conn, task_id, tenant_id, *, lock)` | Loads the task or raises 404 `NOT_FOUND`; 409 `CONFLICT` if it has no `parent_task_id`; 409 `NO_RESULT` if `result` is `None` or `status` is not in `REVIEWABLE_STATUSES` (`"completed"`, `"failed"`). With `lock=True` adds `FOR UPDATE` on PostgreSQL. |
| `_get_router()` | Lazily imports `app.main` and returns the chat router, used by `llm_review` to build the free-only router. |

Constants: `PASS_THRESHOLD = 60`, `MAX_RETRIES = 1`,
`RESULT_EXCERPT_CHARS = 2000`, `LLM_RESULT_CHARS = 3000`,
`LLM_GOAL_CHARS = 1000`, `REVIEWABLE_STATUSES = ("completed", "failed")`.

## Callers

- `apps/api/app/main.py` is the only production caller found: it imports
  `register_task_review_routes` from `app.services.task_review` and calls
  it during app setup (with `register_task_tree_routes` and
  `register_plan_gate_routes`). The endpoints are otherwise called over
  HTTP by clients holding `task:write` (review) or `task:read` (history).
- No other module imports `task_review`: the only `task_review` matches
  in `apps/api/app/main.py` are the import and the registration call.

## What it reads and writes

Reads:

- `tasks` — `_load_reviewable` selects the task by id and tenant; the
  second, locked load inside `review_task` re-checks it before writing.
- `task_reviews` — `_prior` counts prior attempts/retries and reads the
  last `final_state` (used to reject an already-exhausted review with
  409 `REVIEW_EXHAUSTED` and to detect a concurrent review).
- Reviewer preset instructions — `llm_review` reads them via
  `preset_definition_fields("reviewer")` from `app.services.agent_presets`.

Writes (all inside `db_session(tenant_id=...)`, tenant-scoped):

- `task_reviews` — `review_task` inserts one row per attempt: id, tenant,
  task, parent task, attempt, score, verdict, reasons (JSON), `heuristic`,
  `retried`, `final_state`, result excerpt (first 2000 chars), creator,
  timestamp. The table is created by `migrations/versions/0029_task_reviews.py`
  with row-level security (`FORCE ROW LEVEL SECURITY`, tenant policy) and
  `GRANT SELECT, INSERT ON task_reviews TO ai_app_user`.
- `tasks` — only on a retry: `review_task` resets the child to `pending`
  and clears `result`, `error_detail`, lock fields, and timestamps.
- Audit events — `record_audit_event` writes `task.reviewed` (actor
  `user`, outcome `success` on pass / `denied` on fail) and, on a retry,
  `task.retried` (actor `system`, `source: "review"`).
- Usage — `review_task` calls `start_buffer()` before the model call and
  `flush_usage(...)` after the write; a failed retry blocked by budget is
  checked first via `check_budget_before_execution` (raises
  `BudgetExceededError` → `retry_allowed = False`, reason
  `retry_blocked_by_budget`).

## Tests that cover it

`tests/unit/test_task_review_m1.py` (read, not run — no test result is
claimed). It imports `ApiCase` from `test_task_tree_handoff_m1` and the
module as `tr`.

| Test | Covers |
| --- | --- |
| `TestPure.test_heuristic` | `heuristic_review`: empty/`{}` → 0; a good result ≥ `PASS_THRESHOLD`; an error-marker result < `PASS_THRESHOLD`. |
| `TestPure.test_decide_is_bounded` | `decide`: fail at 0 retries → retry; fail at 1 retry, or retry not allowed → `review_failed`; pass → `passed`. |
| `TestPure.test_parse_llm` | `_parse_llm`: score clamped to 100; no JSON → `None`; non-numeric score → `None`. |
| `TestReviewApi.test_pass_with_llm_one_call` | `review_task`: fake Gemini score 88 → pass, `heuristic` false, exactly 1 model call, task stays `completed`, one `task.reviewed` audit event (actor `user`). |
| `TestReviewApi.test_not_free_or_broken_llm_falls_back_to_heuristic` | `review_task`: non-free router and unparsable LLM output both fall back to `heuristic: true` and still pass. |
| `TestReviewApi.test_fail_retries_once_then_review_failed` | `review_task` + `decide`: empty result scores 0 with no model call, first fail retries the child to `pending`; re-review while pending → 409; second fail → `review_failed`, no further retry (409 `REVIEW_EXHAUSTED`); history via `list_task_reviews` shows `retry_queued` then `review_failed`; sibling and parent unaffected. |
| `TestReviewApi.test_guards_and_isolation` | `review_task` / `list_task_reviews`: parent (not a child) → 409; child with no result → 409; other tenant → 404; non-UUID id → 400. |
| `TestMigration.test_migration_shape` | `migrations/versions/0029_task_reviews.py`: `down_revision = "0028_document_tags"`, `FORCE ROW LEVEL SECURITY`, `GRANT SELECT, INSERT ON task_reviews`, and `task_reviews` referenced in `apps/api/app/db.py`. |
