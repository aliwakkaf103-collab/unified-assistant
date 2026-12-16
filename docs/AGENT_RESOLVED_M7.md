# M7 slice 1: effective limits of a registry agent

`GET /api/v1/agents/definitions/{id}/resolved` (permission `agent:read`) returns what a definition may actually do: `allowed_tools`, `max_steps`, `max_cost_usd`, `timeout_seconds`, `can_handoff_to`, plus `clamped`, a list of every value that was lowered or dropped. Code: `resolve_effective_policy` in `apps/worker/worker/agents.py`, route in `apps/api/app/agent_registry.py`. Tests: `tests/unit/test_agent_resolved_m7.py`.

Rules: numbers above the platform ceilings (the maxima in `AGENT_CATALOG`: 6 steps, 2.0 USD, 60 s) are clamped, invalid or non-positive numbers fall back to safe defaults (3 steps, 0.5 USD, 30 s), tools no catalog agent has are dropped, handoff targets must be catalog agents. Nothing is widened.

Status: read-only report, unit-gated. The worker does NOT yet use registry definitions to run tasks (still the static catalog), and handoff messages are not written yet. NOT live-probed.

## Supervised handoff decision (slice 2)

`worker.agents.supervise_handoff` returns allowed/denied with reason (ok, unauthorized, loop, max_hops) and `escalate=true` on denial. Pure function, no model call. NOT wired into the worker loop: that needs a design decision (who gets the escalation notice, what the task does after a denial). Unit-tested only.

## Worker handoff gate (slice 3)

Flag `A30_SUPERVISED_HANDOFF=true` (off by default). A plan step with `handoff_to` is checked by `supervise_handoff` before the task runs. A denial marks the task `blocked` with `handoff_denied` in its error detail (the unblock sweep skips it, so no retry), writes an `agent.handoff_denied` audit event, an in-app notification, and a Telegram message to the owner's linked chat. Unit-tested only; planner does not emit `handoff_to` yet, so nothing triggers it in prod. NOT live-probed.

## Planner emits handoff_to (slice 4)

With `A30_SUPERVISED_HANDOFF=true`, the planner sets `handoff_to: "research"` on the execute step of a `general` intent (the coordinator hands open questions to the research agent). Other intents get no handoff. Preview it with `POST /api/v1/tasks/plan` (no task is created unless `auto_create_task` is true). The worker gate then checks the handoff before running the task.
