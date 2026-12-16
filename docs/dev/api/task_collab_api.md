# task_collab_api — Task Comments and Task Timeline

Source module: `apps/api/app/task_collab_api.py` (152 lines).
Verified against current `main` HEAD `8e3e5e4c94d3e37ae9bada51e2bb41c3cce29d25`
("MUSE_TASKS: batch 13 (tasks 479-528)"); the assigned base commit was
`9f75c92`, but `main` has since advanced, so every claim below was checked
against the file as fetched from current `main`. All function and route names
below are from that file.

## What the module does

Wave 7 task collaboration, in two parts (module docstring):

- **P06 — task comments.** Comments on a task, scoped to the caller's tenant.
  Comments are created and deleted, never edited in place, so the record stays
  trustworthy. Deleting a comment is limited to the comment's author.
- **P07 — task timeline.** A task's cancel reason was already stored elsewhere
  (`TaskCancelRequest.reason` -> `tasks.error_detail` + audit metadata). This
  module adds the read side: a timeline of the task's audit events, so the
  cancel reason shows up in the task view instead of only in the audit log.

The single entry point is `register_task_collab(app)`, which registers all
four routes on the FastAPI app. There is no update/edit endpoint for comments.

## Routes

All routes are registered inside `register_task_collab` and tagged `Tasks`.
Every handler first validates the path id with `require_uuid` and scopes all
queries to `ctx.tenant_id`; a task from another tenant reads as not found.

| Method and path | Handler | Permission | Behaviour |
| --- | --- | --- | --- |
| `GET /api/v1/tasks/{task_id}/comments` | `list_comments` | `task:read` | 404 `NOT_FOUND` if the task is not in the caller's tenant; otherwise the task's comments oldest-first (`ORDER BY created_at ASC, id ASC`), each with `id`, `body`, `author_id`, `author_name`, `created_at`. `limit` defaults to 50, range 1–200 (`MAX_LIMIT`). |
| `POST /api/v1/tasks/{task_id}/comments` | `create_comment` | `task:write` | 201. Body is `TaskCommentCreate` (`body`: 1–2000 chars, `MAX_BODY`); a body that is blank after stripping is rejected with 400 `VALIDATION_ERROR`. 404 `NOT_FOUND` if the task is not in the caller's tenant. |
| `DELETE /api/v1/tasks/{task_id}/comments/{comment_id}` | `delete_comment` | `task:write` | 404 `NOT_FOUND` if the comment is not found for that task and tenant; 403 `POLICY_DENIED` ("Only the comment author can delete it") if the caller is not the comment's author. Returns `{"id": ..., "deleted": true}`. |
| `GET /api/v1/tasks/{task_id}/timeline` | `task_timeline` | `task:read` | 404 `NOT_FOUND` if the task is not in the caller's tenant; otherwise `task_id`, `status`, `cancel_reason`, and `events` (newest-first). `limit` defaults to 50, range 1–200 (`MAX_LIMIT`). |

Responses are wrapped with `ok_response` (`app/envelope.py`).

## What calls it

- `apps/api/app/main.py` imports `register_task_collab` (line 186) and calls
  `register_task_collab(app)` (line 5199) during app setup, alongside the other
  route registrars. That is the only in-repo caller verified.
- At runtime the four routes are called over HTTP by authenticated API clients
  holding `task:read` / `task:write`. No specific web-UI caller was verified:
  GitHub code search requires authentication, so no call-site search across
  the web app was possible from here.

## What it reads and writes

Reads (all inside `db_session(tenant_id=ctx.tenant_id)`, `app/db.py`):

- `list_comments` — `tasks` (existence check for the id + tenant), then
  `task_comments` joined to `users` (`users.display_name` as `author_name`)
  for the task's comments.
- `create_comment` — `tasks` (existence check).
- `delete_comment` — `task_comments` (`id`, `author_id`) for the comment.
- `task_timeline` — `tasks` (`status`, `error_detail`) and `audit_events`
  (`action`, `actor_type`, `outcome`, `metadata`, `occurred_at`) where
  `resource_type = 'task'` and `resource_id` is the task, newest-first.
  The cancel reason is taken from `tasks.error_detail` (JSON object, key
  `reason`); each event's `reason` is taken from its audit `metadata`
  (JSON object, key `reason`). Both JSON fields are parsed defensively: a
  non-JSON string yields an empty object rather than an error.

Writes:

- `create_comment` — `INSERT INTO task_comments` (`id` a fresh `uuid4`,
  `tenant_id`, `task_id`, `author_id` = caller, `body`, `created_at` from
  `utc_now()`), plus an audit event via `record_audit_event`
  (`app/helpers.py`) with action `task_comment.created`, `resource_type`
  `"task"`, `resource_id` the task, and metadata `{"comment_id": ...}`.
- `delete_comment` — `DELETE FROM task_comments` for the comment id + tenant,
  plus an audit event via `record_audit_event` with action
  `task_comment.deleted` and the same metadata shape.
- `list_comments` and `task_timeline` write nothing.

Limits and validation, all in the module: `MAX_BODY = 2000`,
`MAX_LIMIT = 200`, default `limit` 50 on both list endpoints. There is no
pagination cursor; `limit` is the only paging control.

## Helpers it depends on

- `app.db.db_session` (`app/db.py`, line 885) — tenant-scoped DB session.
- `app.deps.require_perm`, `app.deps.ApiError`, `app.deps.TenantContext`
  (`app/deps.py`; `TenantContext` itself is imported there from `domain`) —
  permission gate and error type.
- `app.envelope.ok_response` (`app/envelope.py`, line 41) — response envelope.
- `app.helpers.record_audit_event`, `app.helpers.require_uuid`,
  `app.helpers.utc_now` (`app/helpers.py`, lines 84, 225, 13) — audit writes,
  UUID validation, timestamps.

## Tests

Three test files in `tests/unit/` exercise these routes over HTTP (test
client against the app); the tests themselves were read, not run, so no
pass/fail claim is made here:

- `tests/unit/test_task_collab_p06_p07.py` (147 lines) — names the module
  ("P06 task comments + P07 task timeline (task_collab_api) - coverage
  backfill"): `test_create_and_list_comment_with_author_name`,
  `test_blank_and_oversized_body_rejected`,
  `test_comment_on_missing_or_malformed_task`,
  `test_cross_tenant_isolation`, `test_delete_is_author_only`,
  `test_member_of_same_tenant_can_comment`,
  `test_timeline_shows_cancel_reason_and_comment_events`,
  `test_timeline_missing_task`.
- `tests/unit/test_wave7_task_comments.py` (95 lines):
  `test_create_list_delete_cycle`, `test_blank_body_rejected`,
  `test_unauthenticated_rejected`.
- `tests/unit/test_wave7_task_timeline.py` (85 lines):
  `test_cancel_reason_visible_in_timeline`, `test_unknown_task_404`.

No other test file names the module or its routes (checked by listing the
`tests/unit/`, `tests/integration/`, `tests/security/`, and `tests/load/`
directories on current `main`).

## Open points

- The assigned base commit was `9f75c92`; the module was verified against
  current `main` HEAD `8e3e5e4c94d3e37ae9bada51e2bb41c3cce29d25`. If the lead
  applies this page to a different base, re-check the file: the route set
  and handler names are the parts most likely to drift.
- No web-UI caller was verified (see "What calls it").
- The migration that creates the `task_comments` table was not verified; the
  table name above comes only from the module's own SQL.
