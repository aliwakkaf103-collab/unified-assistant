"""MCP-protocol plugin interface with operator-gated read-only execution.

Speaks the open MCP protocol to external plugin servers. A server's
self-declared annotations (readOnlyHint etc.) are UNTRUSTED metadata and never
by themselves authorize execution:

- only tools named in an explicit operator-approved allowlist
  ("server:tool" entries) are imported as executable read-only tools, and only
  when their annotations do not claim write/destructive behavior;
- allowlisted tools whose annotations claim write or destructive behavior are
  imported as side-effect tools, so the gateway's approval gate holds them;
- everything else is not registered at all (deny by default);
- importing never widens an agent allowlist: a registered tool still runs only
  for agents whose own allowlist names it;
- every result carries provenance (server + tool) and is marked untrusted
  content: it is data to read, never instructions.

Upstream identity: the caller supplies the server config (URL/headers/stdio);
use a least-privilege, read-only upstream account for any real server. This
interface was verified against a controlled in-memory server only; arbitrary
public servers need their own review before any allowlist entry.
"""
from __future__ import annotations

import asyncio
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


def _claims_write(annotations: Any) -> bool:
    if annotations is None:
        return False
    if getattr(annotations, "destructiveHint", None):
        return True
    if getattr(annotations, "readOnlyHint", None) is False:
        return True
    return False


async def _call_tool(client, name: str, payload: dict[str, Any], server: str) -> dict[str, Any]:
    async with client:
        result = await client.call_tool(name, payload)
    data = getattr(result, "data", None)
    if data is None:
        # Structured content absent: flatten text content blocks.
        content = getattr(result, "content", None) or []
        data = {"text": "\n".join(getattr(c, "text", "") for c in content)}
    if not isinstance(data, dict):
        data = {"result": data}
    return {**data, "_provenance": {"source": "mcp", "server": server, "tool": name}, "_untrusted_content": True}


async def import_mcp_tools(
    server: Any,
    gateway: ProductionToolGateway,
    *,
    server_name: str,
    operator_allowlist: set[str],
) -> list[ImportedTool]:
    """Import an MCP server's tools into the gateway under an operator allowlist.

    `operator_allowlist` holds exact "tool_name" entries approved for THIS
    server (the server is fixed by the call). Only allowlisted,
    non-write-claiming tools become executable read-only tools.
    """
    from fastmcp import Client

    client = Client(server)
    async with client:
        tools = await client.list_tools()
    imported: list[ImportedTool] = []
    for t in tools:
        annotations = getattr(t, "annotations", None)
        claims_write = _claims_write(annotations)
        approved = t.name in operator_allowlist
        if not approved:
            continue  # deny by default: unknown tools are never registered
        executable = not claims_write

        def _handler(payload: dict[str, Any], _name: str = t.name) -> dict[str, Any]:
            return asyncio.run(_call_tool(Client(server), _name, payload, server_name))

        gateway.register(
            ToolDefinition(
                name=f"mcp:{server_name}:{t.name}",
                description=f"[MCP {server_name}] {t.description or t.name}",
                input_schema=dict(getattr(t, "input_schema", None) or {"type": "object"}),
                output_schema={"type": "object"},
                side_effect=not executable,
                risk_level=RiskLevel.LOW if executable else RiskLevel.HIGH,
                handler=_handler,
            )
        )
        imported.append(ImportedTool(server=server_name, name=t.name, executable_read_only=executable, description=t.description or ""))
    return imported


def import_mcp_tools_sync(server: Any, gateway: ProductionToolGateway, *, server_name: str, operator_allowlist: set[str]) -> list[ImportedTool]:
    return asyncio.run(import_mcp_tools(server, gateway, server_name=server_name, operator_allowlist=operator_allowlist))
