from __future__ import annotations

import os

from dataclasses import asdict, dataclass, field
from typing import Any
from uuid import uuid4

from domain import AutonomyLevel, RiskLevel
from domain.intent import ParsedIntent
from policies import authorize_action


@dataclass
class PlanStep:
    step_id: str
    order: int
    title: str
    action_type: str
    tool_name: str
    depends_on: list[str] = field(default_factory=list)
    risk_level: str = RiskLevel.LOW.value
    requires_approval: bool = False
    estimated_cost_usd: float = 0.005
    status: str = "pending"
    handoff_to: str | None = None


@dataclass
class ExecutionPlan:
    plan_id: str
    schema_version: str
    intent_type: str
    goal: str
    risk_level: str
    requires_approval: bool
    blocked: bool
    block_reason: str | None
    is_ambiguous: bool
    clarification_questions: list[str]
    estimated_cost_usd: float
    steps: list[PlanStep]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def build_execution_plan(
    parsed: ParsedIntent,
    *,
    scope: str,
    autonomy_level: AutonomyLevel = AutonomyLevel.L2_INTERNAL,
    allowed_actions: set[str] | None = None,
    remaining_budget: float = 5.0,
) -> ExecutionPlan:
    plan_id = str(uuid4())
    effective_allowed = allowed_actions or {
        "research", "general", "analysis", "code", "memory", "schedule", "security_audit", "device_action", "communication"
    }

    if parsed.blocked:
        return ExecutionPlan(
            plan_id=plan_id,
            schema_version="1.0",
            intent_type=parsed.intent_type,
            goal=parsed.goal,
            risk_level=parsed.risk_level,
            requires_approval=False,
            blocked=True,
            block_reason=parsed.block_reason or "Prohibited action",
            is_ambiguous=False,
            clarification_questions=[],
            estimated_cost_usd=0.0,
            steps=[],
        )

    if parsed.is_ambiguous:
        return ExecutionPlan(
            plan_id=plan_id,
            schema_version="1.0",
            intent_type=parsed.intent_type,
            goal=parsed.goal,
            risk_level=parsed.risk_level,
            requires_approval=False,
            blocked=False,
            block_reason=None,
            is_ambiguous=True,
            clarification_questions=parsed.clarification_questions,
            estimated_cost_usd=0.0,
            steps=[],
        )

    risk = RiskLevel(parsed.risk_level)
    decision = authorize_action(
        scope=scope,
        allowed_actions=effective_allowed,
        action_type=parsed.intent_type,
        risk_level=risk,
        autonomy_level=autonomy_level,
        remaining_budget=remaining_budget,
        estimated_cost=0.02,
        approval_valid=False,
    )

    if decision.decision == "DENY":
        return ExecutionPlan(
            plan_id=plan_id,
            schema_version="1.0",
            intent_type=parsed.intent_type,
            goal=parsed.goal,
            risk_level=parsed.risk_level,
            requires_approval=False,
            blocked=True,
            block_reason=decision.reason,
            is_ambiguous=False,
            clarification_questions=[],
            estimated_cost_usd=0.0,
            steps=[],
        )

    needs_approval = decision.decision == "WAIT_FOR_APPROVAL"
    s1_id = "step-1"
    s2_id = "step-2"
    s3_id = "step-3"

    tool_map = {
        "research": "knowledge_search",
        "code": "calculator",
        "memory": "knowledge_search",
        "general": "knowledge_search",
        "analysis": "document_reader",
    }
    primary_tool = tool_map.get(parsed.intent_type, "knowledge_search")

    # M7: with A30_SUPERVISED_HANDOFF on, a coordinator-type goal (intent "general") is handed to the
    # research agent. The worker checks that handoff before running (worker/handoff_gate.py).
    handoff_target = "research" if (os.environ.get("A30_SUPERVISED_HANDOFF", "").strip().lower() in {"1", "true", "yes"} and parsed.intent_type == "general") else None

    steps = [
        PlanStep(
            step_id=s1_id,
            order=1,
            title="جمع السياق والتحقق من الصلاحيات",
            action_type="context_check",
            tool_name="knowledge_search",
            depends_on=[],
            risk_level=RiskLevel.LOW.value,
            requires_approval=False,
            estimated_cost_usd=0.002,
        ),
        PlanStep(
            step_id=s2_id,
            order=2,
            title=f"تنفيذ الهدف: {parsed.goal[:80]}",
            action_type=parsed.intent_type,
            tool_name=primary_tool,
            depends_on=[s1_id],
            risk_level=parsed.risk_level,
            requires_approval=needs_approval,
            estimated_cost_usd=0.015,
            handoff_to=handoff_target,
        ),
        PlanStep(
            step_id=s3_id,
            order=3,
            title="التحقق من النتيجة وتوليد التقرير",
            action_type="verify",
            tool_name="knowledge_search",
            depends_on=[s2_id],
            risk_level=RiskLevel.LOW.value,
            requires_approval=False,
            estimated_cost_usd=0.003,
        ),
    ]

    return ExecutionPlan(
        plan_id=plan_id,
        schema_version="1.0",
        intent_type=parsed.intent_type,
        goal=parsed.goal,
        risk_level=parsed.risk_level,
        requires_approval=needs_approval,
        blocked=False,
        block_reason=None,
        is_ambiguous=False,
        clarification_questions=[],
        estimated_cost_usd=sum(s.estimated_cost_usd for s in steps),
        steps=steps,
    )


def replan_on_failure(plan: dict[str, Any], failed_step_id: str, error_message: str) -> dict[str, Any]:
    """Adjust an execution plan when a step fails by adding a fallback recovery step."""
    updated = {**plan, "steps": [dict(s) for s in plan.get("steps", [])]}
    replanned = False
    for step in updated["steps"]:
        if step["step_id"] == failed_step_id:
            step["status"] = "failed"
            step["error"] = error_message
            replanned = True

    if replanned and not any(s.get("action_type") == "recovery_fallback" for s in updated["steps"]):
        recovery_step = {
            "step_id": f"{failed_step_id}-recovery",
            "order": len(updated["steps"]) + 1,
            "title": f"استعادة آمنة بعد فشل {failed_step_id}",
            "action_type": "recovery_fallback",
            "tool_name": "knowledge_search",
            "depends_on": [],
            "risk_level": RiskLevel.LOW.value,
            "requires_approval": False,
            "estimated_cost_usd": 0.002,
            "status": "pending",
        }
        updated["steps"].append(recovery_step)
        updated["replanned"] = True
    return updated
