# catalog_validation.py — agent catalog validation

Developer page for `apps/worker/worker/catalog_validation.py` (base commit
`64bee44`).

## What it does

`catalog_validation.py` is a small, pure validation module for the F01 agent
catalog. Its module docstring reads: "F01 Agent catalog manifests validation:
structural checks over `AGENT_CATALOG`."

It contains one public function, `validate_catalog()`, which runs structural
checks over the agent catalog and the task-type map and returns a list of
error strings. An empty list means the catalog passed every check; a
non-empty list means at least one entry is malformed. It raises nothing
itself and writes nothing — it only returns the list.

## Entry points

| Function | Signature | Behaviour |
| --- | --- | --- |
| `validate_catalog` | `validate_catalog(catalog=None, task_map=None, registered_tools=None) -> list[str]` | Runs all checks below and returns the error strings. |

All three parameters are optional overrides, intended for tests:

- `catalog` defaults to `AGENT_CATALOG` from `worker.agents`.
- `task_map` defaults to `TASK_TYPE_TO_AGENT` from `worker.agents`.
- `registered_tools` defaults to the set of tool names returned by
  `ProductionToolGateway().list_tools()` from `providers.tool_gateway`
  (imported lazily inside the function, only when the argument is `None`).

The module also defines one constant:

- `VALID_COMPLEXITY = {"low", "medium", "high"}` — the only accepted values
  for an agent's `default_complexity`.

## Checks performed

For every entry `key -> spec` in the catalog (`spec` is a
`SpecializedAgentSpec` from `worker.agents`, fields `agent_key`, `name_ar`,
`responsibility`, `allowed_tools`, `default_complexity`, `max_steps`,
`max_cost_usd`, `timeout_seconds`, `can_handoff_to`):

1. `spec.agent_key` must equal its catalog key.
2. `name_ar` and `responsibility` must be non-blank after stripping.
3. Every tool in `spec.allowed_tools` must be registered in the tool
   gateway (`registered_tools`); unknown tools are reported by name.
4. Every target in `spec.can_handoff_to` must exist in the catalog, and an
   agent may not hand off to itself.
5. `spec.default_complexity` must be one of `VALID_COMPLEXITY`.
6. `spec.max_steps` must be at least 1, and `spec.max_cost_usd` and
   `spec.timeout_seconds` must be greater than 0.

Then, for every `task_type -> target` in the task map, `target` must be an
agent present in the catalog.

At base `64bee44` the shipped catalog has 7 agents
(`research`, `coding`, `data_analysis`, `communication`, `knowledge`,
`security_audit`, `planning_coordination` — the keys of `AGENT_CATALOG` in
`worker/agents.py`) and `TASK_TYPE_TO_AGENT` has 11 task-type mappings.

## What calls it

Only the unit test calls it:

- `tests/unit/test_agent_catalog_validation_f01.py` imports
  `validate_catalog` from `worker.catalog_validation` and exercises it in
  three tests: `test_shipped_catalog_is_valid` (asserts
  `validate_catalog() == []` on the shipped catalog),
  `test_detects_problems` (a deliberately broken catalog plus an unknown
  task-type target), and `test_key_mismatch` (a catalog key that does not
  match `agent_key`).

No production code calls it. All 15 files in `apps/worker/worker/` were
checked at base `64bee44` (`agents.py`, `approval_timeout.py`,
`catalog_validation.py`, `cost_attribution.py`, `documents.py`,
`gateway_allowlist_review.py`, `heartbeat_feed.py`, `main.py`, `queue.py`,
`run_timeline.py`, `sandbox_limits_audit.py`, `skill_foundry.py`,
`skill_sandbox.py`, `soc_agent.py`, `stale_recovery.py`); none of them
references `validate_catalog` or `catalog_validation`. In particular
`worker/main.py` (the worker entry point) does not import it, so the catalog
is not validated at worker startup.

Related code that consumes the same catalog without calling this module:
`worker/agents.py` defines `resolve_agent_for_task()` (maps a task type to
an agent via `TASK_TYPE_TO_AGENT`, defaulting to `planning_coordination`),
`execute_agent_handoff()` (enforces `can_handoff_to` at runtime), and
`synthesize_with_agent()`.

## What it reads and writes

Reads:

- `AGENT_CATALOG` and `TASK_TYPE_TO_AGENT` from `worker.agents` (when the
  caller does not pass overrides).
- The tool registry, via `ProductionToolGateway().list_tools()` from
  `providers/tool_gateway` (only when `registered_tools` is not passed).
  The gateway lives at `packages/providers/providers/tool_gateway.py`.

Writes: nothing. `validate_catalog()` has no file, database, network, or
logging side effects; it only builds and returns the error list.

## Is it active in production?

Not verified as running in production, and the evidence points the other
way for the validation itself:

- `render.yaml` at the platform root defines no worker service at all — only
  the static web service (`AI-Platform`), the API service
  (`a30-ai-platform-api`), the Redis key-value store
  (`a30-ai-platform-redis`), and the Postgres database
  (`a30-ai-platform-db`). How the worker (`worker/main.py`) is run in
  production is not verified from this file.
- `validate_catalog()` is only invoked from the unit test above, so even
  when the worker runs, the catalog is not validated at startup.

What is verified: the test asserts the shipped catalog passes validation at
base `64bee44`. Whether CI runs that test is not verified (workflows were
not checked).
