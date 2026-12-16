"""MCP foundation for independently reviewed in-process connectors.

Registry rows are reference-only. This registrar accepts server objects from
application code, not URLs, registry descriptors, or package launch recipes.
Write-capable or ambiguous tools are never invoked by this foundation.
"""
from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass
from typing import Any

from domain import RiskLevel
from providers.tool_gateway import ProductionToolGateway, ToolDefinition


@dataclass(frozen=True)
class ImportedTool:
    server: str
    name: str
    executable_read_only: bool
    description: str


_NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z')


def _read_hint(annotations: Any) -> bool:
    if annotations is None:
        return False
    return (getattr(annotations, 'read_only_hint', None) is True
            and getattr(annotations, 'destructive_hint', None) is False)


async def _call_tool(client, name: str, payload: dict[str, Any], server: str) -> dict[str, Any]:
    async with client:
        result = await asyncio.wait_for(client.call_tool(name, payload), timeout=6)
    data = getattr(result, "data", None)
    if data is None:
        # Structured content absent: flatten text content blocks.
        content = getattr(result, "content", None) or []
        data = {"text": "\n".join(getattr(c, "text", "") for c in content)}
    if not isinstance(data, dict):
        data = {"result": data}
    if len(json.dumps(data, ensure_ascii=False, allow_nan=False).encode()) > 32_768:
        raise ValueError("MCP result exceeds output limit")
    return {**data, "_provenance": {"source": "mcp", "server": server, "tool": name}, "_untrusted_content": True}


async def import_mcp_tools(
    server: Any,
    gateway: ProductionToolGateway,
    *,
    server_name: str,
    operator_allowlist: set[str],
    reviewed_read_only: frozenset[str] = frozenset(),
) -> list[ImportedTool]:
    from fastmcp import Client, FastMCP

    if not isinstance(server, FastMCP):
        raise ValueError("Only reviewed in-process server objects are supported")
    if (not _NAME.fullmatch(server_name) or len(operator_allowlist) > 64
            or not reviewed_read_only <= operator_allowlist
            or not all(isinstance(tool, str) and _NAME.fullmatch(tool) for tool in operator_allowlist)):
        raise ValueError("Invalid local MCP connector review configuration")
    client = Client(server)
    async with client:
        tools = await asyncio.wait_for(client.list_tools(), timeout=6)
    existing = {t['name'] for t in gateway.list_tools()}
    selected = [t for t in tools if isinstance(t.name, str) and t.name in operator_allowlist]
    qualified = [f"mcp:{server_name}:{t.name}" for t in selected]
    if len(set(qualified)) != len(qualified) or existing.intersection(qualified):
        raise ValueError("Duplicate MCP connector registration")
    imported: list[ImportedTool] = []
    for t in selected:
        executable = t.name in reviewed_read_only and _read_hint(getattr(t, "annotations", None))

        def _handler(payload: dict[str, Any], _name: str = t.name, _ready: bool = executable) -> dict[str, Any]:
            if not _ready:
                raise ValueError("MCP action execution is not enabled")
            if len(json.dumps(payload, ensure_ascii=False, allow_nan=False).encode()) > 8192:
                raise ValueError("MCP request exceeds input limit")
            return asyncio.run(_call_tool(Client(server), _name, payload, server_name))

        title = f"Reviewed local MCP tool: {t.name}" if executable else f"Inactive local MCP tool: {t.name}"
        gateway.register(ToolDefinition(
            name=f"mcp:{server_name}:{t.name}", description=title,
            input_schema=dict(getattr(t, "input_schema", None) or {"type": "object"}),
            output_schema={"type": "object"}, side_effect=not executable,
            risk_level=RiskLevel.LOW if executable else RiskLevel.HIGH,
            handler=_handler,
        ))
        imported.append(ImportedTool(server=server_name, name=t.name, executable_read_only=executable, description=title))
    return imported


def import_mcp_tools_sync(server: Any, gateway: ProductionToolGateway, *, server_name: str,
                          operator_allowlist: set[str], reviewed_read_only: frozenset[str] = frozenset()) -> list[ImportedTool]:
    return asyncio.run(import_mcp_tools(server, gateway, server_name=server_name,
                                       operator_allowlist=operator_allowlist, reviewed_read_only=reviewed_read_only))
