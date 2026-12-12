"""F05 Tool gateway allowlist review: which agents can reach which tools, and where is that risky."""

from __future__ import annotations

from typing import Any

from worker.agents import AGENT_CATALOG


def review_allowlists(catalog: dict[str, Any] | None = None, tools: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    catalog = AGENT_CATALOG if catalog is None else catalog
    if tools is None:
        from providers.tool_gateway import ProductionToolGateway

        tools = ProductionToolGateway().list_tools()
    by_name = {t["name"]: t for t in tools}
    findings: list[dict[str, str]] = []
    usage: dict[str, list[str]] = {name: [] for name in by_name}
    for key, spec in catalog.items():
        for tool in sorted(spec.allowed_tools):
            info = by_name.get(tool)
            if info is None:
                findings.append({"level": "error", "agent": key, "tool": tool, "issue": "tool not registered"})
                continue
            usage[tool].append(key)
            if info["side_effect"]:
                findings.append({"level": "warn", "agent": key, "tool": tool,
                                 "issue": f"side-effect tool ({info['risk_level']} risk): must stay approval-gated"})
            if info["side_effect"] and info["risk_level"] in ("low",):
                findings.append({"level": "error", "agent": key, "tool": tool, "issue": "side-effect tool marked low risk"})
    unused = sorted(n for n, agents in usage.items() if not agents)
    for name in unused:
        findings.append({"level": "info", "agent": "-", "tool": name, "issue": "registered but not allowed for any agent"})
    return {"findings": findings, "usage": usage,
            "errors": sum(1 for f in findings if f["level"] == "error")}
