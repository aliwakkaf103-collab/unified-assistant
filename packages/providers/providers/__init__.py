from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Protocol


class SecretManager(Protocol):
    def resolve(self, credential_ref: str) -> str | None: ...


class EnvSecretManager:
    """Resolves env://VAR_NAME references without storing raw secrets in the database."""

    def resolve(self, credential_ref: str) -> str | None:
        if credential_ref.startswith("env://"):
            var_name = credential_ref.removeprefix("env://")
            return os.getenv(var_name)
        return None


@dataclass
class ModelResponse:
    content: str
    model: str
    tokens_used: int
    cost_usd: float


class ModelProvider(Protocol):
    def generate(self, *, prompt: str, model: str = "default", context: dict[str, Any] | None = None) -> ModelResponse: ...


class MockModelProvider:
    """Deterministic local/dev provider for zero-cost testing."""

    def generate(self, *, prompt: str, model: str = "mock-v1", context: dict[str, Any] | None = None) -> ModelResponse:
        summary = prompt[:160].strip()
        return ModelResponse(
            content=f"[MockModel:{model}] Completed analysis for: {summary}",
            model=model,
            tokens_used=128,
            cost_usd=0.0012,
        )


@dataclass
class ToolResult:
    tool_name: str
    ok: bool
    output: dict[str, Any]
    error: str | None = None


class ToolGateway:
    """Enforces allowlist and sandbox boundaries for every tool invocation."""

    def __init__(self, allowlist: set[str] | None = None) -> None:
        self.allowlist = allowlist or {"document_reader", "knowledge_search", "calculator"}

    def execute(self, tool_name: str, payload: dict[str, Any], allowed_tools: set[str] | None = None) -> ToolResult:
        effective_allowlist = allowed_tools if allowed_tools is not None else self.allowlist
        if tool_name not in effective_allowlist:
            return ToolResult(tool_name=tool_name, ok=False, output={}, error=f"Tool '{tool_name}' is not in allowlist")
        if tool_name == "document_reader":
            return ToolResult(tool_name=tool_name, ok=True, output={"extracted": str(payload.get("document_ref", "empty"))})
        if tool_name == "knowledge_search":
            return ToolResult(tool_name=tool_name, ok=True, output={"matches": [], "query": payload.get("query", "")})
        if tool_name == "calculator":
            return ToolResult(tool_name=tool_name, ok=True, output={"status": "evaluated"})
        return ToolResult(tool_name=tool_name, ok=False, output={}, error="Unsupported tool")
