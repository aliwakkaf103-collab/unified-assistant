# API: agent definition ops (clone / disable / enable)

Clone, disable and enable agent definitions. Source module
`apps/api/app/agent_definition_ops.py` (P15); verified against current
`main` at `8e3e5e4` ("MUSE_TASKS: batch 13 (tasks 479-528)"). The module is
kept out of `main.py` on purpose (module docstring). It only manages the
lifecycle of existing definitions — it does not create, approve or delete
them: creation is `create_agent_definition` and approval is
`approve_agent_definition`, both in `apps/api/app/main.py`).

## Routes

All three routes are registered by `register_agent_definition_ops`
(`apps/api/app/agent_definition_ops.py`), called from `main.py:5204`
(imported at `main.py:191`). All return the standard envelope via
`ok_response` (`app.envelope`).

| Route | Handler | Permission | Notes |
| --- | --- | --- | --- |
| `POST /api/v1/agents/definitions/{definition_id}/clone` | `clone_definition` | `agent:write` | 201 on success |
| `POST /api/v1/agents/definitions/{definition_id}/disable` | `disable_definition` | `agent:write` | 200 |
| `POST /api/v1/agents/definitions/{definition_id}/enable` | `enable_definition` | `agent:approve` | 200 |

Every handler validates `definition_id` with `require_uuid`
(`app.helpers`, raises 400 on a malformed id) and loads the definition
with `_load`, which raises 404 (`ApiError`, `app.deps`) when the id does
not exist in the caller's tenant.

## What each operation does

- `clone_definition` — copies one definition into a new row. The clone
  always starts as a `draft`: approval is never copied. The new key
  defaults to `{source key}-copy` (truncated to 64 chars) and the name to
  `{source name} (copy)` (truncated to 200 chars); both can be overridden
  with `CloneBody` (`key`, 2–64 chars; `name`, 1–200 chars). The version
  is `MAX(version) + 1` for the same tenant, project and key. Profile,
  capabilities, policies and `max_autonomy_level` are copied verbatim;
  `profile`/`capabilities`/`policies` are re-serialised with `json_param`
  (`app.helpers`) because Postgres returns JSONB already parsed.
  Returns 201 with the new `id`, `source_id`, `key`, `name`, `version`,
  `status: draft` and `created_at`.
- `disable_definition` — sets `status` to `deprecated`. Disable uses
  `deprecated` (not a new value) because the Postgres `CHECK` on
  `agent_definitions.status` allows only
  `draft`/`approved`/`deprecated`/`archived` (module docstring). A
  definition that is already `deprecated` returns `changed: false`
  without writing; an `archived` definition is rejected with 409.
  Already-running instances are not touched (module docstring).
- `enable_definition` — restores a disabled definition. Only a
  `deprecated` definition can be enabled; anything else is rejected
  with 409. The restored status is `approved` when the definition was
  approved before (`approved_at` is set), otherwise `draft`.

## What calls it

- HTTP clients holding `agent:write` (clone, disable) or `agent:approve`
  (enable). No in-process caller exists: the only registration is
  `register_agent_definition_ops(app)` in `main.py:5204`.
- The lifecycle matters to instance launch: `create_agent_instance`
  (`apps/api/app/main.py:2363`) rejects any definition whose status is
  not `approved` with 409, so a `deprecated` definition cannot launch
  new instances (while already-running instances keep running).

## What it reads and writes

Reads (all scoped to the caller's tenant via `db_session`,
`app.db`, and `ctx.tenant_id`):

- `_load` — `SELECT * FROM agent_definitions WHERE id = ? AND tenant_id = ?`.
- `clone_definition` — `SELECT COALESCE(MAX(version), 0)` from
  `agent_definitions` for the same tenant, project and key.
- `enable_definition` — reads `approved_at` on the loaded row to decide
  between `approved` and `draft`.

Writes (all inside one `db_session` per request, timestamped with
`utc_now`, `app.db`):

- `clone_definition` — `INSERT INTO agent_definitions` (new `uuid4` id,
  status `'draft'`) plus an audit event.
- `disable_definition` — `UPDATE agent_definitions SET status =
  'deprecated'` plus an audit event.
- `enable_definition` — `UPDATE agent_definitions SET status = ?`
  (`approved` or `draft`) plus an audit event.
- Each handler records one audit event with `record_audit_event`
  (`app.helpers`), which inserts into `audit_events`: actions
  `agent_definition.cloned` (with `source_id` in metadata),
  `agent_definition.disabled` (with `previous_status` in metadata) and
  `agent_definition.enabled`.

## Tests

`tests/unit/test_agent_definition_clone_disable_p15.py`, class `TestP15`.
It exercises the routes over HTTP with `TestClient(app)` (so it goes
through the `main.py` registration), against a throwaway SQLite database
(`make_db`, `init_db`):

- `test_clone_copies_settings_as_new_draft_never_approved` — clone of an
  approved definition is a draft (`clone_definition`).
- `test_clone_with_same_key_bumps_version_and_custom_name` — same-key
  clone bumps the version and honours a custom key/name
  (`clone_definition`).
- `test_disable_blocks_launch_enable_restores` — disable blocks launch,
  a second disable reports `changed: false`, enable restores `approved`
  (`disable_definition`, `enable_definition`, `create_agent_instance`).
- `test_enable_of_never_approved_goes_back_to_draft` — enable of a
  never-approved definition restores `draft` (`enable_definition`).
- `test_only_allowed_statuses_for_postgres_check` — statuses stay within
  the Postgres `CHECK` values (module docstring).
- `test_tenant_isolation_and_bad_ids` — a second tenant's calls and
  malformed ids are rejected; unauthenticated disable returns 401
  (`_load`, `require_uuid`).

Note: the tests were read, not run, for this page — no test run is
claimed here.
