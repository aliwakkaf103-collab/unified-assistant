"""F01 Agent catalog manifests validation: structural checks over AGENT_CATALOG."""

from __future__ import annotations

from typing import Any

from worker.agents import AGENT_CATALOG, TASK_TYPE_TO_AGENT

VALID_COMPLEXITY = {"low", "medium", "high"}


def validate_catalog(
    catalog: dict[str, Any] | None = None,
    task_map: dict[str, str] | None = None,
    registered_tools: set[str] | None = None,
) -> list[str]:
    catalog = AGENT_CATALOG if catalog is None else catalog
    task_map = TASK_TYPE_TO_AGENT if task_map is None else task_map
    if registered_tools is None:
        from providers.tool_gateway import ProductionToolGateway

        registered_tools = {t["name"] for t in ProductionToolGateway().list_tools()}
    errors: list[str] = []
    for key, spec in catalog.items():
        if spec.agent_key != key:
            errors.append(f"{key}: agent_key '{spec.agent_key}' does not match its catalog key")
        if not spec.name_ar.strip() or not spec.responsibility.strip():
            errors.append(f"{key}: name_ar and responsibility are required")
        unknown = sorted(set(spec.allowed_tools) - registered_tools)
        if unknown:
            errors.append(f"{key}: allowed_tools not registered in gateway: {', '.join(unknown)}")
        for target in sorted(spec.can_handoff_to):
            if target == key:
                errors.append(f"{key}: cannot hand off to itself")
            elif target not in catalog:
                errors.append(f"{key}: handoff target '{target}' is not in the catalog")
        if spec.default_complexity not in VALID_COMPLEXITY:
            errors.append(f"{key}: default_complexity must be one of {sorted(VALID_COMPLEXITY)}")
        if spec.max_steps < 1 or spec.max_cost_usd <= 0 or spec.timeout_seconds <= 0:
            errors.append(f"{key}: max_steps, max_cost_usd and timeout_seconds must be positive")
    for task_type, target in task_map.items():
        if target not in catalog:
            errors.append(f"task type '{task_type}' maps to unknown agent '{target}'")
    return errors
