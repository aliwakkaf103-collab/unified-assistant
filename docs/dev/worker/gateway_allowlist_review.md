# Gateway allowlist review — `worker/gateway_allowlist_review.py`

Developer page for `apps/worker/worker/gateway_allowlist_review.py` (F05 tool gateway
allowlist review). Base commit `64bee44`.

## What it does

`review_allowlists()` cross-checks the agent allowlists against the tools actually
registered in the production tool gateway, and reports where that pairing is risky.
It answers two questions:

1. Can every agent reach only tools that exist, and is every registered tool
   actually allowed for at least one agent?
2. Is any side-effect tool reachable without the approval gate, or mislabelled
   as low risk?

It is a pure, read-only audit: it computes findings and returns them. It does not
register, unregister, allow, deny, or execute any tool, and it writes nothing —
no files, no database rows, no queue entries.

## Entry points

The module has a single public function (35 lines total, one function):

- `review_allowlists(catalog=None, tools=None) -> dict[str, Any]`

Both arguments are optional and exist so tests can inject a fake catalog or tool
list:

- `catalog` defaults to `AGENT_CATALOG` from `worker.agents`
  (`apps/worker/worker/agents.py`).
- `tools` defaults to `ProductionToolGateway().list_tools()`, where
  `ProductionToolGateway` is imported lazily from `providers.tool_gateway`
  (the package lives at `packages/providers/providers/tool_gateway.py`).

There is no `__main__` block, no CLI, and no HTTP endpoint in this module.

## What it reads

- `AGENT_CATALOG` (`worker.agents`): seven agents — `research`, `coding`,
  `data_analysis`, `communication`, `knowledge`, `security_audit`,
  `planning_coordination` — each a `SpecializedAgentSpec` with an
  `allowed_tools: set[str]`.
- The registered tool list from `ProductionToolGateway().list_tools()`
  (`packages/providers/providers/tool_gateway.py`). The gateway registers four
  tools by default: `knowledge_search`, `calculator`, `document_reader`, and
  `external_notify`. Each entry carries `name`, `side_effect`, and
  `risk_level` (see `ToolDefinition` and `list_tools()` in that file).
  `external_notify` is the only default tool with `side_effect=True`
  (`risk_level=HIGH`).

## What it returns

A dict with three keys:

- `findings`: a list of `{level, agent, tool, issue}` dicts.
- `usage`: a map of tool name → list of agent keys allowed to use it.
- `errors`: the count of findings at level `error`.

Finding rules, in the order the code applies them, per agent and per allowed
tool (tools sorted alphabetically):

| Level | Condition | Issue text |
|-------|-----------|------------|
| `error` | Allowed tool is not in the gateway's registered list | `tool not registered` |
| `warn` | Tool has a side effect | `side-effect tool (<risk> risk): must stay approval-gated` |
| `error` | Tool has a side effect but `risk_level` is `low` | `side-effect tool marked low risk` |
| `info` | Registered tool is not allowed for any agent | `registered but not allowed for any agent` |

## What calls it

Only the unit test, as far as was checked:

- `tests/unit/test_gateway_allowlist_review_f05.py` — `TestReview` calls
  `review_allowlists()` directly in three tests:
  `test_shipped_state_has_no_errors_and_flags_notify`,
  `test_unregistered_tool_is_error`, and `test_low_risk_side_effect_is_error`.

No production caller was found: the other worker modules checked
(`main.py`, `agents.py`, `catalog_validation.py`, `run_timeline.py`,
`approval_timeout.py`, `cost_attribution.py`, `documents.py`,
`heartbeat_feed.py`, `queue.py`, `sandbox_limits_audit.py`,
`skill_foundry.py`, `skill_sandbox.py`, `soc_agent.py`,
`stale_recovery.py`) contain no reference to `gateway_allowlist_review` or
`review_allowlists`. `catalog_validation.py` does a related but separate
check — it builds the registered-tool name set from
`ProductionToolGateway().list_tools()` itself and does not call this module.

## Is it active in production?

Not verified as running in production. What the code shows:

- Nothing in the worker loop (`apps/worker/worker/main.py`) calls it, and no
  other production module calls it — only the test does.
- `render.yaml` at the platform root defines no worker service at all: it
  defines a static web service (`AI-Platform`), a Docker API service
  (`a30-ai-platform-api`), a Redis key-value store, and a Postgres database.
  So this module is not deployed as a Render worker service via `render.yaml`.
- Whether the worker process itself runs anywhere else (another host, another
  deploy config) was not verified, and whether the review is run as a manual
  or CI check was not verified.

The shipped state the test pins down: `review_allowlists()` on the default
catalog and gateway returns 0 errors and exactly one warning —
`("communication", "external_notify")` — and `research` is listed in
`usage["knowledge_search"]`.

## Related code

- `apps/worker/worker/agents.py` — `AGENT_CATALOG`,
  `SpecializedAgentSpec.allowed_tools`, `resolve_agent_for_task`,
  `synthesize_with_agent`.
- `packages/providers/providers/tool_gateway.py` — `ProductionToolGateway`,
  `list_tools()`, `execute()`, `ToolDefinition` (`side_effect`, `risk_level`).
  `execute()` is where the approval gate actually lives
  (`WAIT_FOR_APPROVAL`, side-effect tools require a valid approval); this
  review module only reports on the allowlist, it does not enforce anything.
- `apps/worker/worker/catalog_validation.py` — a separate catalog validation
  that also reads the registered tools from `ProductionToolGateway`.
- `apps/worker/worker/main.py` — the worker loop; uses `ProductionToolGateway`
  directly (`tool_gateway.execute(...)`) but never calls this review module.
