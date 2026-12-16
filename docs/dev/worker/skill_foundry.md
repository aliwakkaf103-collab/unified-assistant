# Skill foundry — `apps/worker/worker/skill_foundry.py`

Developer page for the worker-side skill-foundry helpers (F06 draft flow).
Base commit `64bee44`. All claims below were checked against the source file
at that commit unless marked "not verified".

## What it does

`skill_foundry.py` turns a plain-language description into a **draft** skill
manifest and validates it. It is pure logic: no database access, no file
I/O, no tool execution, no network calls. A draft is never executable — the
module docstring states it "starts with the least permissions, read-only
tools only, and `approval_status = draft`", and promotion needs human
approval through the existing skills approval flow.

The module's only import from the rest of the worker is
`validate_skill_manifest` from `worker.skill_sandbox`
(`skill_sandbox.py:143`).

## Entry points (functions)

All functions are in `apps/worker/worker/skill_foundry.py` (164 lines at base
`64bee44`).

### `slugify(name)` — line 18

Lower-cases the name, replaces runs of non-`[a-z0-9]` with `-`, trims leading
and trailing `-`, truncates to 48 characters, and falls back to `"skill"` for
an empty result. Used as the draft's `skill_id`.

### `draft_skill(name, description, *, wanted_tools=None, timeout=30)` — line 23

Builds the draft manifest dict and validates it. Behaviour checked in the
code:

- `SAFE_TOOLS = {"knowledge_search", "document_reader", "calculator"}` (line
  17). Any requested tool outside this set is dropped and listed in the
  returned `dropped_tools`. If nothing survives, `["knowledge_search"]` is
  used. Default `wanted_tools` is `["knowledge_search"]`.
- The manifest it builds: `skill_id` from `slugify(name)`, `name` (or
  `"Untitled skill"`), `version` `"0.1.0"`, `description`, a fixed `inputs`
  schema with a single `query` string property, empty `outputs` schema,
  `permissions: []`, `allowed_tools` as above, `model_policy`
  `{"complexity": "low"}`, `budget_limits` `{"max_cost_usd": 0.1}`,
  `timeout` (default 30), and `execution_policy`
  `{"allow_host_fs": False, "allow_docker_socket": False,
  "max_memory_mb": 128, "max_cpu": 0.5}`.
- It calls `validate_skill_manifest(manifest)` and returns a dict with
  `approval_status: "draft"`, `manifest`, `validation_errors` (raw string
  list), `dropped_tools`, and `needs_human_review: True`.
- It does **not** save anything: the draft is returned to the caller, and
  persistence (if any) happens in the caller.

### `coded_errors(errors)` — line 72

Maps the English strings returned by `validate_skill_manifest()` to stable
`{code, field, message, items}` dicts so the UI can localise by code
(`_ERROR_RULES`, lines 54–69). Codes: `NOT_OBJECT`, `MISSING_KEYS`,
`PERMISSIONS_TYPE`, `FORBIDDEN_PERMISSIONS`, `TOOLS_TYPE`,
`UNKNOWN_TOOLS`, `BAD_TIMEOUT`, `EXEC_POLICY_TYPE`, `HOST_FS`,
`DOCKER_SOCKET`, `BAD_EGRESS`, `BAD_STEPS`, `BUDGET_TYPE`, `BAD_COST`;
anything unmatched becomes `UNKNOWN` with field `manifest`. `items` carries
the offending names only for `MISSING_KEYS`, `FORBIDDEN_PERMISSIONS`, and
`UNKNOWN_TOOLS`.

### `dry_run_plan(manifest, inputs, tools, *, adapter_ready)` — line 92

Describes what executing the skill **would** do. It never calls a tool and
never persists anything (docstring, line 93). Checked behaviour:

- Validates the manifest with `validate_skill_manifest(manifest)`.
- Builds up to `MAX_PLAN_STEPS = 10` steps (line 140) from
  `execution_policy.steps`, or a single default step using the first allowed
  tool (falling back to `"knowledge_search"`) with the input `query`.
- Each step is marked `ok`, `unknown_tool` (tool not in the `tools` list
  passed in), `not_in_allowed_tools`, or `side_effect_blocked` (the tool's
  gateway metadata does not say `side_effect is False`). Blocked tools are
  collected in `blocked_tools`.
- Checks the egress allowlist: the host of `inputs["target_url"]` must be in
  `execution_policy.egress_allowlist` (an empty host passes).
- Returns `{"dry_run": True, "executed": False, "ok": ..., "errors":
  coded_errors(...), "steps": [...], "blocked_tools": [...], "egress":
  {...}, "budget_max_cost_usd": ..., "timeout_s": ..., "adapter_ready":
  bool(adapter_ready)}`. `ok` is true only when there are no validation
  errors, no blocked tools, and the egress check passes.
- If more than 10 steps are declared, an extra
  `"execution_policy.steps must be a list"` error is appended (line 119).

### `diff_manifests(a, b)` — line 152

Path-level diff between two manifests, using the `_flatten` helper (line
115) to expand nested dicts into dotted paths. Returns a list of
`{path, change: added|removed|changed, before, after}` rows, sorted by path.

## What calls it

| Caller | What it uses | How it is reached |
|---|---|---|
| `apps/api/app/skill_versions.py:20` | `coded_errors`, `diff_manifests`, `draft_skill`, `dry_run_plan` (module import) | Registered on the API app by `register_skill_versions(app)` (`apps/api/app/main.py:5188`) |
| `apps/api/app/skill_foundry_api.py:515` | `coded_errors` (lazy import inside `skill_from_conversation`) | Registered by `register_skill_foundry(app)` (`apps/api/app/main.py:252`) |
| `apps/api/app/main.py:200,4353,4979,5069` | `coded_errors` (module import) for skill create/update/publish error responses | API app itself |
| `tests/unit/test_skill_foundry_f06.py:14` | `draft_skill`, `slugify` | Unit tests only |

The API routes in `skill_versions.py` that use these helpers:

- `POST /api/v1/skills/validate` — `validate_manifest` (line 87):
  `validate_skill_manifest` + `coded_errors`; nothing saved.
- `POST /api/v1/skills/draft` — `guided_draft` (line 93): calls
  `draft_skill`, re-codes the errors, adds a SHA-256 `checksum` of the
  manifest and `available_tools` (read-only tools from
  `ProductionToolGateway().list_tools()`); not saved.
- `POST /api/v1/skills/{skill_id}/dry-run` — `dry_run` (line 103): loads the
  stored skill row, refuses disabled skills (409), calls `dry_run_plan`
  with the stored manifest, the request inputs, the gateway tool list, and
  `adapter_ready=_free_adapter_ready()`; nothing executed or saved.
- Version diff/rollback — `diff` (line 143) uses `diff_manifests` on the two
  stored versions; `rollback` (line 167) re-validates with `coded_errors`
  before restoring.
- `POST /api/v1/skills/from-conversation` in `skill_foundry_api.py:465`
  calls `guided_draft` (hence `draft_skill`) after an LLM or fallback
  parse of a conversation, and re-validates with `coded_errors` in the
  fallback path.

The worker process itself (`apps/worker/worker/main.py`) does **not** import
or call this module — a grep of `main.py` at base `64bee44` finds no
`skill_foundry` reference. The module lives under `apps/worker/worker/` and
is imported by the API process through the shared `PYTHONPATH`
(`infra/containers/Dockerfile.worker` sets
`PYTHONPATH=/app/apps/api:/app/apps/worker:...`, and the API image uses the
same layout).

## What it reads and writes

- **Reads:** only its function arguments, plus the validation rules inside
  `worker.skill_sandbox.validate_skill_manifest`. It reads no files, no
  environment variables, and no database tables itself. Its callers supply
  the tool list (`ProductionToolGateway().list_tools()`) and, for dry-run,
  the stored skill manifest from the `skills` table and the version history
  from `skill_versions` (`skill_versions.py:68-77`, `snapshot_skill`).
- **Writes:** nothing. It returns plain dicts/lists. All persistence is done
  by callers: `snapshot_skill` inserts into `skill_versions`, and the API
  skill routes write to `skills`. The module has no logging, no cache, and
  no side effects of its own.

## Is it active in production?

The **drafting, validation, and dry-run helpers are live** through the API
routes above (they are registered in `apps/api/app/main.py` and the API
service is deployed on Render — see `render.yaml`, service
`a30-ai-platform-api`).

**Skill execution is switched off in production.** Per
`docs/status/SKILL_EXECUTION_STATUS.md` (status date 2026-12-05), execution
is refused unless the opt-in free adapter is enabled, neither
`SKILL_EXEC_ADAPTER` nor `SKILL_EXEC_ACK_WEAKER_ISOLATION` is set in
`render.yaml`, and the project status page states "Skill execution, monitors
and any unattended model work are switched off in production". This module
is unaffected by that switch in the sense that it never executes a skill —
but `dry_run_plan`'s `adapter_ready` flag will be false in production, and
any dry-run `ok: true` still only describes a hypothetical run.

The worker process: `render.yaml` at base `64bee44` defines **no worker
service** (only the static web site, the API service, Redis, and Postgres),
even though `infra/containers/Dockerfile.worker` exists with
`CMD ["python", "-m", "worker.main"]`. Whether the worker image is deployed
anywhere else is **not verified**.
