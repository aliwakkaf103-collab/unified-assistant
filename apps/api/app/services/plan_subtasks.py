"""Multi-agent op 7: turn a generated plan into child tasks linked to the parent task.

Each plan step becomes a child task (tasks.parent_task_id = parent). A step's
depends_on becomes task_dependencies rows between the children; the worker's existing
"unblock when dependencies completed" pass then releases them in order. The parent
becomes a rollup: blocked until every child has completed, with a single cheap
rollup step in its plan_json so the worker does not execute the whole plan twice.
If a child fails, the parent stays blocked (visible in the task list) until the child
is retried or cancelled.
"""
from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

from policies.taint import apply_taint

ROLLUP_TITLE = "تجميع نتائج المهام الفرعية"  # MSA placeholder, owner to confirm


def _cap() -> int:
    # one cap for plan subtasks and POST /tasks/{id}/children (A30_MAX_CHILD_TASKS, default 8)
    from app.services.task_tree import max_children

    return max_children()


def create_subtasks_from_plan(
    conn: Any,
    *,
    tenant_id: str,
    project_id: str,
    user_id: str,
    parent_task_id: str,
    plan: dict[str, Any],
    task_type: str,
    task_input: dict[str, Any],
    budget_max_usd: float,
    now: str,
) -> list[dict[str, Any]]:
    steps = sorted(plan.get("steps") or [], key=lambda s: int(s.get("order", 0)))[:_cap()]
    if not steps:
        return []
    ids = {s["step_id"]: str(uuid4()) for s in steps}
    child_budget = round(max(budget_max_usd / len(steps), 0.01), 4)
    out: list[dict[str, Any]] = []
    for s in steps:
        child_id = ids[s["step_id"]]
        deps = [ids[d] for d in (s.get("depends_on") or []) if d in ids and d != s["step_id"]]
        status = "blocked" if deps else "pending"
        child_plan = {"steps": [{**s, "depends_on": [], "order": 1}], "parent_task_id": parent_task_id}
        conn.execute(
            """
            INSERT INTO tasks
                (id, tenant_id, project_id, parent_task_id, created_by, title, task_type, priority, status, input, plan_json, budget_max_usd, operation_id, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 2, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                child_id, tenant_id, project_id, parent_task_id, user_id,
                str(s.get("title") or "step")[:280], task_type, status,
                json.dumps({**apply_taint(task_input), "step_id": s["step_id"]}, ensure_ascii=False),
                json.dumps(child_plan, ensure_ascii=False),
                child_budget, str(uuid4()), now, now,
            ),
        )
        for dep in deps:
            conn.execute(
                "INSERT INTO task_dependencies (tenant_id, task_id, depends_on_task_id, created_at) VALUES (?, ?, ?, ?)",
                (tenant_id, child_id, dep, now),
            )
        out.append({"id": child_id, "step_id": s["step_id"], "title": s.get("title"), "status": status, "depends_on": deps})

    for c in out:  # parent rollup waits for every child
        conn.execute(
            "INSERT INTO task_dependencies (tenant_id, task_id, depends_on_task_id, created_at) VALUES (?, ?, ?, ?)",
            (tenant_id, parent_task_id, c["id"], now),
        )
    rollup = {
        **plan,
        "decomposed": True,
        "child_task_ids": [c["id"] for c in out],
        "steps": [{"step_id": "rollup", "order": 1, "title": ROLLUP_TITLE, "action_type": "verify",
                   "tool_name": "knowledge_search", "depends_on": [], "risk_level": "low",
                   "requires_approval": False, "estimated_cost_usd": 0.003, "status": "pending"}],
    }
    conn.execute(
        "UPDATE tasks SET status = 'blocked', plan_json = ?, updated_at = ? WHERE id = ? AND tenant_id = ?",
        (json.dumps(rollup, ensure_ascii=False), now, parent_task_id, tenant_id),
    )
    return out
