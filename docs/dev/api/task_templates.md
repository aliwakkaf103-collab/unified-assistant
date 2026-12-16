# Task templates — `apps/api/app/task_templates.py`

> Source module: `apps/api/app/task_templates.py`
> Base commit: `9f75c92` (batch 12 base). Verified against current main
> HEAD `8e3e5e4` ("MUSE_TASKS: batch 13 (tasks 479-528)", 2026-12-05).
> Every claim below names the function it comes from.

## What it does

P05: task templates — save a task input once and reuse it later. A template
stores a name, title, task type, priority and an arbitrary JSON `input`
payload, all scoped to one tenant (`TaskTemplateCreate`, `create_template`).
The module is kept out of `main.py` on purpose (module docstring). There is
no update route: templates are created and deleted, never edited in place
(migration `0031_task_templates.py`, `upgrade`).

"Use template" is client-side only: the web form prefills `POST /tasks`
from a listed template; no server endpoint applies a template to a task
(module docstring).

## Routes / entry points

`register_task_templates(app)` registers all three routes on the FastAPI app:

| Method | Path | Handler | Permission |
| --- | --- | --- | --- |
| GET | `/api/v1/task-templates` | `list_templates` | `task:read` |
| POST | `/api/v1/task-templates` | `create_template` | `task:write` |
| DELETE | `/api/v1/task-templates/{template_id}` | `delete_template` | `task:write` |

- `list_templates` — returns the tenant's templates newest first,
  `ORDER BY created_at DESC, id DESC`, capped at
  `MAX_TEMPLATES_PER_TENANT` (50); the response includes `"max": 50`.
- `create_template` — validates the body with `TaskTemplateCreate`, then
  inserts one row and returns it with status 201. Name is unique per tenant
  (duplicate name → 409 `CONFLICT`, "A template with this name already
  exists"); at 50 templates per tenant it refuses with 409 `CONFLICT`
  ("Template limit reached (50)").
- `delete_template` — validates the id with `require_uuid` (non-UUID → 400),
  deletes the row, returns `{"id": ..., "deleted": true}`; unknown id or
  another tenant's id → 404 `NOT_FOUND`.

Validation in `TaskTemplateCreate`: `name` 1–100 chars, `title` 1–300 chars
(both stripped, blank rejected by `_strip`); `task_type` defaults to
`"general"`, 1–64 chars; `priority` defaults to 3, range 1–5; `input`
defaults to `{}` and is rejected by `_input_bounded` when its JSON
serialisation exceeds 64 KB.

## What calls it

- `app/main.py` (line 5195): `register_task_templates(app)` — the only
  server-side caller; it wires the three routes at app startup.
- Web UI: `apps/web/src/screens/CoreScreens.tsx` calls
  `"/task-templates"` (list/create) and `"/task-templates/${id}"` (delete),
  and uses the `templateUse` / `templateNone` / `templateSave` /
  `templateDelete` i18n keys — asserted by
  `tests/unit/test_web_task_templates_p05.py::test_wiring_and_keys`.

## What it reads and writes

Table `task_templates`, created by migration
`migrations/versions/0031_task_templates.py` (`upgrade`, revises
`0030_plan_gate`): `id` UUID PK, `tenant_id` (FK to `tenants`, cascade
delete), `created_by` (FK to `users`), `name`, `title`, `task_type`
(default `'general'`), `priority` (default 3, `CHECK` 1–5), `input` TEXT
(JSON, default `'{}'`), `created_at`; `UNIQUE (tenant_id, name)`; row-level
security enabled and forced with a `tenant_isolation` policy on
`app.tenant_id`; grants `SELECT, INSERT, DELETE` to `ai_app_user` only
(no `UPDATE` grant — matching the no-edit design).

- `list_templates` reads `SELECT * FROM task_templates WHERE tenant_id = ?`
  via `db_session(tenant_id=ctx.tenant_id)`.
- `create_template` reads the per-tenant `COUNT(*)` and a duplicate-name
  lookup, then `INSERT`s one row (id from `uuid4()`, `created_at` from
  `utc_now()`, `input` stored as JSON text), and re-reads the row for the
  response. It also writes one audit event with `record_audit_event`:
  action `task_template.created`, outcome `success`.
- `delete_template` reads the row by id + tenant, `DELETE`s it, and writes
  one audit event with `record_audit_event`: action
  `task_template.deleted`, outcome `success`.
- `_row` serialises a row for the response, parsing the stored JSON `input`
  (unparseable or non-dict input becomes `{}`).

## Tests that cover it

- `tests/unit/test_task_templates_p05.py` — `TestTaskTemplates`, live API
  tests against the app with a temp SQLite DB:
  - `test_create_list_delete_and_isolation` — create (201, fields echoed),
    list contains the id, `max` is 50, duplicate name → 409, same name
    allowed for another tenant, other tenant cannot see or delete it (404),
    delete → 200 then 404.
  - `test_validation_and_auth` — non-UUID id → 400, blank name / priority 9
    / name over 100 chars / input over ~64 KB → 422, unauthenticated
    list → 401/403.
  - `test_limit_of_50_per_tenant` — 50 creates succeed, the 51st → 409,
    list holds exactly 50.
  - `test_migration_shape` — asserts the migration text contains
    `down_revision = "0030_plan_gate"`, `id UUID PRIMARY KEY`,
    `ENABLE ROW LEVEL SECURITY`, `FORCE ROW LEVEL SECURITY`, the
    `ai_app_user` grant and `UNIQUE (tenant_id, name)`.
- `tests/unit/test_web_task_templates_p05.py` — static guards on the web
  side: `test_wiring_and_keys` (screen hits `/task-templates` and
  `/task-templates/${id}`; the four template i18n keys exist in both
  locales and are used) and
  `test_delete_goes_through_confirm_and_create_uses_template_fields`
  (delete goes through a confirm dialog; create sends
  `task_type`, `priority`, `input`).

No test runs the module in isolation from `main.py`: the API tests import
`app.main.app`, so the routes are covered through the registered app.
