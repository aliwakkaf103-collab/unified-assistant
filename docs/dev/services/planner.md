# planner — execution-plan service

Developer page for `apps/api/app/services/planner.py` (209 lines at base commit
`35575ad`). The module turns a parsed intent into a small, fixed-shape
execution plan. It is pure in-memory logic: no database access, no file or
network I/O, and no LLM call of its own.

## What it does

`build_execution_plan()` takes a `ParsedIntent` (from `domain.intent`) and
returns an `ExecutionPlan`. The plan is one of four shapes, decided in order:

1. **Blocked intent** — if `parsed.blocked` is true, the plan is `blocked`
   with `block_reason` from the intent (or `"Prohibited action"`), zero
   steps, and zero estimated cost.
2. **Ambiguous intent** — if `parsed.is_ambiguous` is true, the plan carries
   `is_ambiguous` and the intent's `clarification_questions`, with zero steps
   and zero estimated cost.
3. **Policy denial** — otherwise `authorize_action()` (from `policies`) is
   called with `scope`, the allowed-action set, `action_type` =
   `parsed.intent_type`, the parsed risk level, the autonomy level, and
   `remaining_budget` (default `5.0`), with a fixed `estimated_cost` of
   `0.02` and `approval_valid=False`. A `DENY` decision produces a blocked
   plan whose `block_reason` is the policy decision's reason, with zero steps.
4. **Approved plan** — a `WAIT_FOR_APPROVAL` decision sets
   `requires_approval` on the plan; any other decision builds three steps
   (below).

The default allowed-action set, used when `allowed_actions` is `None`, is
`research`, `general`, `analysis`, `code`, `memory`, `schedule`,
`security_audit`, `device_action`, `communication`. The default autonomy level
is `AutonomyLevel.L2_INTERNAL`. Every plan gets a fresh `plan_id`
(`uuid4`) and `schema_version` `"1.0"`.

## Data types

- `PlanStep` — dataclass: `step_id`, `order`, `title`, `action_type`,
  `tool_name`, `depends_on` (default empty), `risk_level` (default
  `RiskLevel.LOW`), `requires_approval` (default `False`),
  `estimated_cost_usd` (default `0.005`), `status` (default `"pending"`).
- `ExecutionPlan` — dataclass: `plan_id`, `schema_version`, `intent_type`,
  `goal`, `risk_level`, `requires_approval`, `blocked`, `block_reason`,
  `is_ambiguous`, `clarification_questions`, `estimated_cost_usd`, `steps`.
  `ExecutionPlan.to_dict()` serializes the plan (and its steps) with
  `dataclasses.asdict`.

## The three steps

`build_execution_plan()` always builds the same three steps for an approved
plan; only step 2 varies with the intent:

| Step | `action_type` | `tool_name` | Depends on | Cost (USD) |
| --- | --- | --- | --- | --- |
| `step-1` | `context_check` | `knowledge_search` | — | 0.002 |
| `step-2` | the parsed intent type | primary tool (see below) | `step-1` | 0.015 |
| `step-3` | `verify` | `knowledge_search` | `step-2` | 0.003 |

Step 2's title is the intent goal truncated to 80 characters, and it carries
the parsed risk level and the plan's `requires_approval` flag. The primary
tool is chosen by a fixed map: `research` → `knowledge_search`,
`code` → `calculator`, `memory` → `knowledge_search`,
`general` → `knowledge_search`, `analysis` → `document_reader`; any other
intent type falls back to `knowledge_search`. The plan's
`estimated_cost_usd` is the sum of the three step costs (`0.02`). Step
titles are Arabic strings in the source.

## `replan_on_failure()`

`replan_on_failure(plan, failed_step_id, error_message)` adjusts a plan after
a step fails. It works on plain dicts, not on `ExecutionPlan` objects, and
returns a shallow copy of the input:

- The matching step gets `status` `"failed"` and an `error` field with the
  message.
- If a step was marked failed and no `recovery_fallback` step exists yet, one
  is appended: `step_id` is `"<failed_step_id>-recovery"`,
  `action_type` is `recovery_fallback`, `tool_name` is `knowledge_search`,
  cost `0.002`, `status` `"pending"`, and the plan gains
  `replanned: True`.
- If `failed_step_id` matches no step, the plan is returned unchanged (no
  `replanned` flag, no recovery step).

## Callers

- `apps/api/app/main.py`, `plan_from_prompt()` (`POST /api/v1/tasks/plan`,
  requires the `task:write` permission): parses the prompt with
  `parse_intent()`, then calls `build_execution_plan()` with
  `scope=body.project_id`, the requested autonomy level, and
  `remaining_budget=body.budget_max_usd`. A blocked plan becomes HTTP 403
  `POLICY_DENIED`; an ambiguous plan is returned with the intent and
  `task: None`. Otherwise, when `auto_create_task` is set, the plan is stored
  as `plan_json` (`plan.to_dict()`) on the new `tasks` row, a
  `task.planned.v1` outbox event is enqueued, subtasks are created from the
  plan by `create_subtasks_from_plan()`, and a plan gate may be created by
  `create_plan_gate()`. The endpoint returns the intent, the plan, and the
  created task.
- `replan_on_failure()` has no production caller in `apps/api/app/main.py`;
  the only other importer found is the test file below.

## What it reads and writes

- **Reads:** the fields of the supplied `ParsedIntent` (`blocked`,
  `is_ambiguous`, `clarification_questions`, `intent_type`, `goal`,
  `risk_level`, `block_reason`) and the decision returned by
  `authorize_action()`. It reads no database, file, or environment value.
- **Writes:** nothing persistent. It constructs and returns new objects (or,
  for `replan_on_failure()`, a modified copy of the input dict). Persistence
  of the plan is the caller's job (`plan_from_prompt()` stores
  `plan.to_dict()` as `plan_json`).

## Tests

`tests/unit/test_intent_and_planner_p2.py`, class `TestIntentAndPlannerP2`
(imports `build_execution_plan` and `replan_on_failure` from
`app.services.planner`). Four tests, read but not run:

- `test_arabic_and_english_intent_parsing_with_entities` — intent parsing
  only; does not call the planner.
- `test_prohibited_actions_are_blocked` — a blocked intent yields a blocked
  plan with no steps.
- `test_ambiguous_requests_trigger_clarification` — an ambiguous intent
  yields an ambiguous plan with no steps.
- `test_planner_dependencies_approval_and_replan_on_failure` — a normal
  intent yields a 3-step plan with `step-2` depending on `step-1` and
  `requires_approval` set; `replan_on_failure()` on `step-2` adds a
  `recovery_fallback` step; a call with `allowed_actions={"research"}`
  yields a blocked plan with `block_reason` `"policy_denied"`.

No test results are claimed here; the tests were read, not run.
