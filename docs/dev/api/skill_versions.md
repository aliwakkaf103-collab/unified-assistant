# skill_versions — skill foundry ops 1+2 and version history

Source module: `apps/api/app/skill_versions.py`
Verified against current `main` HEAD `8e3e5e4c94d3e37ae9bada51e2bb41c3cce29d25`
(`MUSE_TASKS: batch 13 (tasks 479-528)`). Base commit for this task was
`9f75c92`; main has since advanced, so every claim below was checked against
the current-main copy of the module.

## What it does

`skill_versions.py` holds the skill-foundry API surface that was kept out of
`main.py` on purpose (module docstring): guided draft / validate / dry-run
("ops 1+2") plus the published version history for a skill — publish creates
version N, rollback restores an earlier version as a new version, diff
compares two versions. Nothing here executes a tool: `dry_run` builds a plan,
not a run (module docstring).

## Routes / entry points

Routes are collected by the `_route` decorator into `_ROUTES` and attached to
the app by `register` (not an `APIRouter`, so `app.routes` and the OpenAPI
contract stay in step — `register` docstring). All paths are prefixed with
`/api/v1/skills`. Permissions are enforced with `require_perm` on every route.

| Method + path | Handler | Permission |
| --- | --- | --- |
| `POST /api/v1/skills/validate` | `validate_manifest` | `skill:write` |
| `POST /api/v1/skills/draft` | `guided_draft` | `skill:write` |
| `POST /api/v1/skills/{skill_id}/dry-run` | `dry_run` | `skill:write` |
| `GET /api/v1/skills/{skill_id}/history` | `history` | `skill:read` |
| `GET /api/v1/skills/{skill_id}/diff` | `diff` | `skill:read` |
| `POST /api/v1/skills/{skill_id}/rollback` | `rollback` | `skill:approve` |

What each handler does:

- `validate_manifest` — runs `validate_skill_manifest` (from
  `worker.skill_sandbox`) on the posted manifest and returns
  `{"valid": ..., "errors": ...}` with errors mapped through `coded_errors`
  (from `worker.skill_foundry`). Nothing is saved.
- `guided_draft` — builds a draft manifest from a name/description/wanted
  tools via `draft_skill` (from `worker.skill_foundry`), adds a SHA-256
  `checksum` of the manifest and the `available_tools` list (side-effect-free
  tools only, from `ProductionToolGateway().list_tools()`). The draft is
  **not** saved.
- `dry_run` — loads the skill with `_skill_row`, refuses disabled skills
  (409), then calls `dry_run_plan` (from `worker.skill_foundry`) with the
  skill manifest, the posted inputs, `ProductionToolGateway().list_tools()`,
  and `adapter_ready=_free_adapter_ready()` (from `worker.skill_sandbox`).
  Writes nothing; the plan is returned with the skill's `approval_status`.
- `history` — returns the newest 100 rows from `skill_versions` for the
  skill (version number, note, author, timestamp, newest first) plus the
  current version number.
- `diff` — compares two sides loaded by `_load_side`: each side is either a
  published version number or the string `draft` (the skill's current working
  manifest). Defaults: `to` is the latest published version, `from` the one
  before it. Manifest differences come from `diff_manifests` (from
  `worker.skill_foundry`); a description change is prepended as a
  `description` change. Returns `{"from", "to", "changes", "identical"}`.
- `rollback` — restores a previous published version (default: N-1, or
  `to_version` from `SkillRollbackBody`). Refuses disabled skills (409) and
  missing targets (404). Re-validates the old manifest with
  `validate_skill_manifest` and refuses (409) if it no longer passes current
  rules. Then updates the `skills` row to the restored manifest with
  `approval_status='published'` and changelog `rollback to v{target}`,
  appends the restored content as a **new** version via `snapshot_skill`,
  and records an audit event (`skill.rolled_back`) via `record_audit_event`.
- `snapshot_skill` (helper, not a route) — appends the skill's current
  content as the next version in `skill_versions` (version = MAX + 1) and
  returns the new version number. Runs inside the caller's transaction.

Not in this module: `GET /api/v1/skills/{skill_id}/versions`
(`list_skill_versions` in `main.py`) lists `skills` rows sharing a name — it
does not read `skill_versions`.

## What calls it

- `main.py` imports `register` (as `register_skill_versions`) and
  `snapshot_skill` (line 175) and calls `register_skill_versions(app)` at
  line 5188, which mounts all six routes above.
- `publish_skill` in `main.py` (line 5083) calls `snapshot_skill` with
  `note="publish"` after checking the skill is `tested` or `approved`; that
  is what creates version N on publish.
- Inside this module, `rollback` calls `snapshot_skill` to record the
  restored content as a new version.
- No other caller was found: the worker modules this file imports
  (`worker.skill_foundry`, `worker.skill_sandbox`) do not import it back.

## What it reads and writes

Reads (all scoped to the caller's tenant via `db_session(tenant_id=...)` and
`_skill_row`, which raises 404 when the skill is not found in the tenant):

- `skills` — `SELECT *` by id + tenant in `_skill_row`, used by `dry_run`,
  `history`, `diff`, and `rollback` (manifest, description,
  `approval_status`).
- `skill_versions` — `SELECT MAX(version_no)` in `snapshot_skill`, `history`
  (newest 100), `diff` (latest version, via `top`), and `rollback`; single
  version rows (`manifest`, `description`) in `_load_side` and `rollback`.
- `ProductionToolGateway().list_tools()` in `guided_draft` and `dry_run`;
  `_free_adapter_ready()` in `dry_run`.

Writes:

- `skill_versions` — `INSERT` in `snapshot_skill` (id, tenant, skill id,
  version number, manifest JSON, description, note truncated to 200 chars,
  created-by user, timestamp). The `skill_versions` table is created by
  migration `0025_skill_versions` (`UNIQUE (skill_id, version_no)`, tenant
  RLS policy `tenant_isolation`).
- `skills` — `UPDATE` (description, manifest, `approval_status='published'`,
  approver, changelog, timestamp) in `rollback` only.
- Audit events — `record_audit_event` with action `skill.rolled_back` in
  `rollback` (publish records `skill.published` from `publish_skill` in
  `main.py`).
- `validate_manifest`, `guided_draft`, `dry_run`, `history`, and `diff` write
  nothing.

## Tests

`tests/unit/test_skill_versions_ops.py` (202 lines) exercises the module's
routes end-to-end through a `TestClient` on the app from `app.main` (which
includes `register`), against a throwaway database. It does not import
`app.skill_versions` directly. Coverage, as read from the file:

- `test_guided_draft_validate_and_coded_errors` — `guided_draft` (name
  slugified, unsafe tool dropped, 64-char checksum) and `validate_manifest`
  (bad permissions rejected with code `FORBIDDEN_PERMISSIONS`).
- `test_dry_run_persists_nothing` — `dry_run` returns a plan with
  `dry_run` true / `executed` false and no `skill_runs` row is created;
  cross-tenant dry-run is 404.
- `test_publish_creates_versions_edit_resets_rollback_and_diff` —
  `publish_skill` (via `snapshot_skill`) creates v1, edit resets the skill to
  draft, republish creates v2, `history` lists `[2, 1]`, `diff` between v1
  and v2 and between v1 and `draft`, `rollback` restores v1 as v3.
- `test_rollback_guards_and_isolation` — `rollback` guards: 409 with no
  earlier version, 409 on a disabled skill, 404 for a missing version,
  400 for a non-numeric version in `diff`, cross-tenant 404s.
- Unit tests for the imported helpers `coded_errors`, `diff_manifests`, and
  `dry_run_plan` (from `worker.skill_foundry`).

The test run itself was not executed here (no repo checkout in this task),
so no pass/fail claim is made — the list above is what the test file
contains.

## Notes / open points

- The skill-foundry execution path is deliberately out of scope here: the
  module docstring states nothing in this file executes a tool, and
  `dry_run` is a plan, not a run.
- `history` caps at 100 versions; older versions are still stored but not
  listed by this endpoint.
- `rollback` re-validates the target version against current rules, so a
  version published under older, looser rules can be refused.
