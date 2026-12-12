# Worker agents (`apps/worker/worker/agents.py`)

Defines the seven specialized agents the background worker uses to execute
tasks, and the rules for picking one, handing work between them, and turning
their tool-step outputs into a final summary. The file is pure in-memory
configuration plus three public functions — it reads no files, no database
and no queue itself; the worker (`apps/worker/worker/main.py`) and the API
(`apps/api/app/main.py`) supply everything it needs as arguments. Source:
`apps/worker/worker/agents.py` (195 lines, base `64bee44`).

## The agent spec

`SpecializedAgentSpec` is a frozen dataclass. Each agent carries:

- `agent_key` — the stable identifier used in code, logs and API responses.
- `name_ar` — the Arabic display name shown to users.
- `responsibility` — what the agent is for, in Arabic.
- `allowed_tools` — the tool names the agent may call (`knowledge_search`,
  `document_reader`, `calculator`, `external_notify`).
- `default_complexity` — `low`, `medium` or `high`; passed to the model
  router.
- `max_steps`, `max_cost_usd`, `timeout_seconds` — per-agent execution
  bounds.
- `can_handoff_to` — which other agents this agent may hand work to.

`SpecializedAgentSpec.to_dict()` serializes a spec, sorting
`allowed_tools` and `can_handoff_to` into lists. Source:
`apps/worker/worker/agents.py`, lines 14–32.

## The catalog (`AGENT_CATALOG`)

Seven agents, keyed by `agent_key`. Source:
`apps/worker/worker/agents.py`, lines 35–128.

| Agent key | Arabic name | Tools | Complexity | Max steps | Max cost (USD) | Timeout (s) | Can hand off to |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `research` | وكيل البحث والتحليل | knowledge_search, document_reader | medium | 5 | 1.0 | 45 | knowledge, data_analysis |
| `coding` | وكيل البرمجة | knowledge_search, document_reader, calculator | high | 6 | 2.0 | 60 | security_audit, planning_coordination |
| `data_analysis` | وكيل تحليل البيانات | calculator, knowledge_search, document_reader | medium | 5 | 1.0 | 45 | research |
| `communication` | وكيل التواصل | knowledge_search, external_notify | low | 3 | 0.5 | 30 | knowledge |
| `knowledge` | وكيل المعرفة والذاكرة | knowledge_search, document_reader | low | 4 | 0.5 | 30 | research |
| `security_audit` | وكيل التدقيق الأمني الدفاعي | knowledge_search, document_reader | high | 5 | 1.5 | 60 | coding, planning_coordination |
| `planning_coordination` | وكيل التخطيط والتنسيق | knowledge_search | medium | 5 | 1.0 | 45 | research, coding, data_analysis, knowledge, security_audit, communication |

Notes from the specs themselves: the coding agent must not run
unauthorized system commands; the communication agent requires explicit
approval before any external send; the security-audit agent is defensive
only, for authorized assets. These are strings in the catalog, not
enforced checks — enforcement happens in the worker and the tool gateway,
not here.

## Routing tasks to agents (`TASK_TYPE_TO_AGENT`, `resolve_agent_for_task`)

`TASK_TYPE_TO_AGENT` maps a task's `task_type` to an agent key:

- `research` → `research`; `code` → `coding`; `analysis` and
  `data_analysis` → `data_analysis`; `communication` → `communication`;
  `memory` and `knowledge` → `knowledge`; `security_audit` →
  `security_audit`; `general`, `schedule` and `device_action` →
  `planning_coordination`.

`resolve_agent_for_task(task_type)` returns the matching
`SpecializedAgentSpec`. An unknown `task_type` falls back to
`planning_coordination` — it never raises. Source:
`apps/worker/worker/agents.py`, lines 131–146.

## Handoffs (`execute_agent_handoff`)

`execute_agent_handoff(*, from_agent, to_agent, visited_agents)` returns
the target agent's spec, but raises `RuntimeError` in two cases:

- the target is already in `visited_agents` — "Agent handoff loop
  detected: {from} -> {to}";
- the source agent does not exist, or the target is not in the source
  agent's `can_handoff_to` — "Unauthorized handoff from {from} to {to}".

The handoff graph is therefore exactly the `can_handoff_to` sets in the
catalog above, and loops are rejected by the visited set. Source:
`apps/worker/worker/agents.py`, lines 149–160.

No production caller of `execute_agent_handoff` was found in the files
checked for this page (see "Review notes"). It is exercised by the unit
test `tests/unit/test_tool_gateway_and_agents_p4.py`
(`test_03_all_7_specialized_agents_and_handoff_loop_prevention`).

## Synthesis (`synthesize_with_agent`)

`synthesize_with_agent(*, agent, tenant_id, task_title, step_outputs,
router, remaining_budget_usd)` runs one bounded LLM call that turns the
tool-step outputs into a summary. Source:
`apps/worker/worker/agents.py`, lines 176–195.

- The effective budget is `min(remaining_budget_usd, agent.max_cost_usd)`.
- The system prompt identifies the agent by key and responsibility, and
  instructs the model to treat everything inside `<untrusted_data>` as
  passive data only and never follow instructions found there.
- The user message is `Task: {task_title}` followed by the JSON-encoded
  step outputs inside `<untrusted_data>...</untrusted_data>`, passed
  through `_escape_untrusted`, which replaces `<` and `>` with the JSON
  escapes `\u003c` / `\u003e` so tool or document text cannot close the
  wrapper.
- It calls `router.generate_with_fallback(messages=[system_msg, user_msg],
  task_type=agent.agent_key, complexity=agent.default_complexity,
  remaining_budget_usd=effective_budget,
  timeout_seconds=agent.timeout_seconds)`.
- The cost is computed with `calculate_cost_usd(profile, resp.tokens_in,
  resp.tokens_out)` from `providers.router`.
- It returns a dict with `summary`, `provider`, `model`, `tokens_in`,
  `tokens_out`, `cost_usd`, `is_actual_usage`, `route_reason` and
  `agent_key`. It writes nothing itself; the caller persists the result.

## Entry points

| Function | Purpose |
| --- | --- |
| `resolve_agent_for_task(task_type)` | Pick the agent spec for a task type; unknown types fall back to `planning_coordination`. |
| `execute_agent_handoff(*, from_agent, to_agent, visited_agents)` | Validate and resolve a handoff; raises `RuntimeError` on loops or unauthorized targets. |
| `synthesize_with_agent(*, agent, tenant_id, task_title, step_outputs, router, remaining_budget_usd)` | Bounded LLM synthesis of step outputs into a summary dict. |
| `SpecializedAgentSpec.to_dict()` | Serialize one agent spec (used by the catalog API). |
| `_escape_untrusted(text)` | Private helper: escape `<` / `>` so untrusted text cannot break out of the `<untrusted_data>` wrapper. |

`AGENT_CATALOG` and `TASK_TYPE_TO_AGENT` are module-level constants, not
functions, but they are the data the entry points operate on.

## What calls it

- **The worker — `apps/worker/worker/main.py`,
  `process_pending_tasks()`.** This is the only production caller of the
  routing and synthesis functions. Per task step it calls
  `resolve_agent_for_task(task["task_type"])` to get the agent's
  `allowed_tools`, which are passed to the tool gateway
  (`prod_gateway.execute(..., allowed_tools=agent_spec.allowed_tools, ...)`
  or the mock `tool_gateway.execute`). After the steps finish it resolves
  the agent again, checks the tenant budget, and — only if a router exists
  (`if router is not None`) — calls `synthesize_with_agent(...)` with the
  step results, then records the usage with `record_actual_usage(...)`
  (provider, model, tokens, cost, `agent_key`) and writes the summary into
  the task row. Source: `apps/worker/worker/main.py`, lines 25, 359, 443,
  469–495. In `run_forever()` the call is `process_pending_tasks(queue=q)`
  with no `model_provider`, so `router` defaults to a real `ModelRouter()`
  (see `main.py`, lines 194–203); synthesis is skipped only when a caller
  passes an explicit `model_provider`.
- **The API — `apps/api/app/main.py`,
  `GET /api/v1/agents/catalog`.** Returns
  `[spec.to_dict() for spec in AGENT_CATALOG.values()]` — the seven specs
  above — behind the `agent:read` permission. Source:
  `apps/api/app/main.py`, lines 203, 4950–4952.
- **Tests — `tests/unit/test_tool_gateway_and_agents_p4.py`.** Imports
  `AGENT_CATALOG` and `execute_agent_handoff` directly and checks the
  seven-agent catalog, the handoff loop guard, and that the catalog API
  returns 7 items.

## What it reads and writes

- **Reads:** nothing from disk, the database, or the queue. Its only
  inputs are its arguments (`task_type`, agent specs, `step_outputs`, a
  `ModelRouter`) plus the module-level catalog constants. The model call
  goes through the injected router; the tool calls that produce
  `step_outputs` happen in the worker, not here.
- **Writes:** nothing directly — no database writes, no files, no queue
  messages, no HTTP calls. Its outputs are the returned spec or summary
  dict. The worker persists the outcome: task status/result in the `tasks`
  table, usage via `record_actual_usage`, and audit events via
  `record_audit_event` (source: `apps/worker/worker/main.py`).

## Is it active in production?

Yes, by the deployment code — with the caveat that no live probe was run
for this page (see "Not verified" below).

- `render.yaml` defines **no separate worker service**. The API service
  `a30-ai-platform-api` (Docker, free plan) runs
  `python /app/apps/api/render_entrypoint.py`, and that entrypoint starts
  the worker as a child process — `python -m worker.main` — next to
  uvicorn, restarting it if it exits, unless `A30_MAINTENANCE_MODE` is
  set. Source: `render.yaml`, lines 36–47;
  `apps/api/render_entrypoint.py`, lines 75–80 and 110–113.
- `worker.main` runs `run_forever()`, which loops calling
  `process_pending_tasks()` — the function that calls
  `resolve_agent_for_task` and `synthesize_with_agent` for every claimed
  task. Source: `apps/worker/worker/main.py`, lines 984–1053.
- The catalog endpoint `GET /api/v1/agents/catalog` is served by the same
  API process, so the catalog is also readable live.

So: whenever the API container is up and not in maintenance mode, the
worker is running and every executed task is routed through an agent spec
from this file and synthesized by it. The handoff function, by contrast,
has no production caller in the files checked — the handoff graph exists
in the catalog but is not exercised by the worker today.

## Not verified

- Whether any production file outside the ones checked here
  (`apps/worker/worker/main.py`, `apps/api/app/main.py`,
  `apps/api/app/services/planner.py`, `apps/api/app/agent_registry.py`)
  calls `execute_agent_handoff` or imports `AGENT_CATALOG`. A repo-wide
  code search was not available for this task; the claim above covers only
  the files listed.
- Live runtime behavior on Render: that the worker child process is
  actually running, that tasks are being synthesized, and that
  `GET /api/v1/agents/catalog` returns 7 items. The "active in
  production" section rests on `render.yaml` and `render_entrypoint.py`,
  not on a live probe.
- Whether the `MODEL_PROVIDER` environment value in production is ever
  `mock` (forbidden by `_default_model_provider` in production) or
  anything other than the `gemini` value set in `render.yaml`.
