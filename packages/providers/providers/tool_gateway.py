from __future__ import annotations

import os

import ast
import operator
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Any, Callable

from domain import AutonomyLevel, RiskLevel
from policies import authorize_action, contains_secret

SAFE_OPS: dict[type, Any] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
}


def _safe_eval_math(expr: str) -> float:
    node = ast.parse(expr, mode="eval").body

    def _eval(n: ast.AST) -> float:
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return float(n.value)
        if isinstance(n, ast.BinOp) and type(n.op) in SAFE_OPS:
            return float(SAFE_OPS[type(n.op)](_eval(n.left), _eval(n.right)))
        if isinstance(n, ast.UnaryOp) and type(n.op) in SAFE_OPS:
            return float(SAFE_OPS[type(n.op)](_eval(n.operand)))
        raise ValueError("Unsupported math expression")

    return _eval(node)


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    side_effect: bool
    risk_level: RiskLevel
    timeout_seconds: float = 10.0
    rate_limit_per_min: int = 30
    handler: Callable[[dict[str, Any]], dict[str, Any]] = field(repr=False, default=lambda _: {})


@dataclass(frozen=True)
class ToolExecutionOutcome:
    tool_name: str
    ok: bool
    output: dict[str, Any]
    error: str | None = None
    requires_approval: bool = False


def validate_json_schema(payload: dict[str, Any], schema: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if not isinstance(payload, dict):
        return ["Payload must be a JSON object"]
    props = schema.get("properties", {})
    required = schema.get("required", [])
    for req in required:
        if req not in payload:
            errors.append(f"Missing required field: {req}")
    if schema.get("additionalProperties", True) is False:
        extra = set(payload.keys()) - set(props.keys())
        if extra:
            errors.append(f"Unexpected fields: {sorted(extra)}")
    type_map = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "object": dict, "array": list}
    for k, val in payload.items():
        if k in props:
            expected = props[k].get("type")
            # bool is a subclass of int in Python: True must not satisfy integer/number (JSON Schema keeps them distinct).
            if expected in type_map and (
                not isinstance(val, type_map[expected]) or (expected in ("integer", "number") and isinstance(val, bool))
            ):
                errors.append(f"Field '{k}' must be of type {expected}")
            if expected == "string" and isinstance(val, str):
                max_len = props[k].get("maxLength")
                if max_len is not None and len(val) > max_len:
                    errors.append(f"Field '{k}' exceeds maxLength {max_len}")
    return errors


def _payload_strings(payload: Any, *, _depth: int = 0):
    """Yield every string in a nested payload (dicts, lists) for the secret scan.

    The previous guard only inspected top-level values, so a secret nested one
    level down ({"opts": {"authorization": "Bearer ..."}}) sailed through.
    Bounded to depth 8 and 10k leaves so a hostile payload cannot stall the
    gateway itself.
    """
    if _depth > 8:
        return
    if isinstance(payload, str):
        yield payload
    elif isinstance(payload, dict):
        for k, v in payload.items():
            if isinstance(k, str):
                yield k
            yield from _payload_strings(v, _depth=_depth + 1)
    elif isinstance(payload, (list, tuple)):
        for item in payload[:10_000]:
            yield from _payload_strings(item, _depth=_depth + 1)


def _web_search_handler(p: dict[str, Any]) -> dict[str, Any]:
    from providers.search import SearchUnavailable, get_provider, provider_name, safe_error

    try:
        results = get_provider().search(str(p["query"]), int(p.get("limit") or 5))
    except SearchUnavailable as exc:
        raise RuntimeError("SEARCH_UNAVAILABLE: web search is off") from exc
    except Exception as exc:  # provider or network failure: never leak the key
        raise RuntimeError("SEARCH_UNAVAILABLE: " + safe_error(exc)) from None
    name = provider_name()
    return {
        "query": p["query"], "provider": name,
        "coverage": "instant_answers_only" if name == "ddg" else "web_search",
        "results": [r.as_dict() for r in results],
    }


def _web_fetch_handler(p: dict[str, Any]) -> dict[str, Any]:
    from datetime import datetime, timezone

    from app.services.safe_fetch import UnsafeUrlError, fetch_text
    from providers.web_text import html_to_text

    try:
        max_bytes = max(1024, int(os.getenv("A30_FETCH_MAX_BYTES", "1000000")))
    except ValueError:
        max_bytes = 1_000_000
    try:
        timeout = min(60.0, max(1.0, float(os.getenv("A30_FETCH_TIMEOUT_SECONDS", "10"))))
    except ValueError:
        timeout = 10.0
    try:
        got = fetch_text(str(p["url"]), max_bytes=max_bytes, timeout=timeout)
    except UnsafeUrlError as exc:
        raise RuntimeError(f"FETCH_BLOCKED: {exc}") from None
    ctype = str(got.get("content_type") or "").lower()
    if "html" in ctype:
        text, title, clipped = html_to_text(got["text"])
    else:
        text, title, clipped = got["text"][:20000], "", len(got["text"]) > 20000
    return {
        "url": p["url"],
        "final_url": got["url"],
        "status": got["status"],
        "title": title,
        "fetched_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "text": text,
        "truncated": bool(got.get("truncated")) or clipped,
        "untrusted_content": True,
    }


class ProductionToolGateway:
    """Secure Tool Registry & Gateway with JSON Schema validation, allowlist, rate limit, and approval gate."""

    FORBIDDEN_TOOL_NAMES = {"shell", "bash", "exec", "eval", "system", "subprocess"}

    def __init__(self) -> None:
        self._registry: dict[str, ToolDefinition] = {}
        self._rate_buckets: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._register_defaults()

    def _register_defaults(self) -> None:
        self.register(
            ToolDefinition(
                name="knowledge_search",
                description="Read-only search over tenant knowledge base and memory",
                input_schema={
                    "type": "object",
                    "required": ["query"],
                    "additionalProperties": False,
                    "properties": {"query": {"type": "string", "maxLength": 500}, "step_id": {"type": "string"}},
                },
                output_schema={"type": "object"},
                side_effect=False,
                risk_level=RiskLevel.LOW,
                handler=lambda p: {"query": p["query"], "matches": []},
            )
        )
        self.register(
            ToolDefinition(
                name="calculator",
                description="Read-only safe arithmetic evaluator (no exec/eval)",
                input_schema={
                    "type": "object",
                    "required": ["expression"],
                    "additionalProperties": False,
                    "properties": {"expression": {"type": "string", "maxLength": 200}, "step_id": {"type": "string"}},
                },
                output_schema={"type": "object"},
                side_effect=False,
                risk_level=RiskLevel.LOW,
                handler=lambda p: {"result": _safe_eval_math(p["expression"])},
            )
        )
        self.register(
            ToolDefinition(
                name="document_reader",
                description="Read-only metadata/excerpt lookup for an authorized document",
                input_schema={
                    "type": "object",
                    "required": ["document_ref"],
                    "additionalProperties": False,
                    "properties": {"document_ref": {"type": "string", "maxLength": 255}, "step_id": {"type": "string"}},
                },
                output_schema={"type": "object"},
                side_effect=False,
                risk_level=RiskLevel.LOW,
                handler=lambda p: {"document_ref": p["document_ref"], "untrusted_content": True},
            )
        )
        self.register(
            ToolDefinition(
                name="web_search",
                description="Read-only public web search (provider selected by A30_SEARCH_PROVIDER; off by default)",
                input_schema={
                    "type": "object",
                    "required": ["query"],
                    "additionalProperties": False,
                    "properties": {
                        "query": {"type": "string", "maxLength": 300},
                        "limit": {"type": "integer", "minimum": 1, "maximum": 8},
                        "step_id": {"type": "string"},
                    },
                },
                output_schema={"type": "object"},
                side_effect=False,
                risk_level=RiskLevel.LOW,
                handler=_web_search_handler,
                rate_limit_per_min=10,
            )
        )
        self.register(
            ToolDefinition(
                name="web_fetch",
                description="Read-only fetch of one public web page as plain text (SSRF-safe, size capped)",
                input_schema={
                    "type": "object",
                    "required": ["url"],
                    "additionalProperties": False,
                    "properties": {"url": {"type": "string", "maxLength": 2000}, "step_id": {"type": "string"}},
                },
                output_schema={"type": "object"},
                side_effect=False,
                risk_level=RiskLevel.LOW,
                handler=_web_fetch_handler,
                rate_limit_per_min=20,
            )
        )
        self.register(
            ToolDefinition(
                name="external_notify",
                description="Side-effecting external notification (requires approval)",
                input_schema={
                    "type": "object",
                    "required": ["recipient", "message"],
                    "additionalProperties": False,
                    "properties": {
                        "recipient": {"type": "string", "maxLength": 200},
                        "message": {"type": "string", "maxLength": 1000},
                    },
                },
                output_schema={"type": "object"},
                side_effect=True,
                risk_level=RiskLevel.HIGH,
                handler=lambda p: {"queued_for": p["recipient"]},
            )
        )

    def register(self, tool: ToolDefinition) -> None:
        if tool.name.lower() in self.FORBIDDEN_TOOL_NAMES:
            raise ValueError(f"Tool name '{tool.name}' is strictly forbidden")
        self._registry[tool.name] = tool

    def list_tools(self) -> list[dict[str, Any]]:
        return [
            {
                "name": t.name,
                "description": t.description,
                "side_effect": t.side_effect,
                "risk_level": t.risk_level.value,
                "timeout_seconds": t.timeout_seconds,
                "rate_limit_per_min": t.rate_limit_per_min,
                "input_schema": t.input_schema,
            }
            for t in self._registry.values()
        ]

    def execute(
        self,
        tool_name: str,
        payload: dict[str, Any],
        *,
        tenant_id: str,
        allowed_tools: set[str],
        autonomy_level: AutonomyLevel = AutonomyLevel.L2_INTERNAL,
        remaining_budget_usd: float = 5.0,
        approval_valid: bool = False,
        tainted: bool = False,
    ) -> ToolExecutionOutcome:
        if tool_name.lower() in self.FORBIDDEN_TOOL_NAMES or tool_name not in self._registry:
            return ToolExecutionOutcome(tool_name=tool_name, ok=False, output={}, error=f"Tool '{tool_name}' is not registered")

        if tool_name not in allowed_tools:
            return ToolExecutionOutcome(tool_name=tool_name, ok=False, output={}, error=f"Tool '{tool_name}' is not in agent allowlist")

        tool = self._registry[tool_name]

        # Rate limit check per (tenant_id, tool_name)
        now = time.monotonic()
        bucket = self._rate_buckets[(tenant_id, tool_name)]
        while bucket and now - bucket[0] > 60.0:
            bucket.popleft()
        if len(bucket) >= tool.rate_limit_per_min:
            return ToolExecutionOutcome(tool_name=tool_name, ok=False, output={}, error="Tool rate limit exceeded")
        bucket.append(now)

        # JSON Schema validation
        schema_errors = validate_json_schema(payload, tool.input_schema)
        if schema_errors:
            return ToolExecutionOutcome(tool_name=tool_name, ok=False, output={}, error="; ".join(schema_errors))

        # Secret guard (recursive: nested dicts/lists are scanned too)
        if any(contains_secret(s) for s in _payload_strings(payload)):
            return ToolExecutionOutcome(tool_name=tool_name, ok=False, output={}, error="Payload contains sensitive secret pattern")

        # Policy & Approval gate (side-effect tools require explicit approval)
        decision = authorize_action(
            scope=tenant_id,
            allowed_actions=allowed_tools,
            action_type=tool_name,
            risk_level=tool.risk_level,
            autonomy_level=autonomy_level,
            remaining_budget=remaining_budget_usd,
            estimated_cost=0.001,
            approval_valid=approval_valid,
            tainted=tainted,
        )
        if decision.decision == "DENY":
            return ToolExecutionOutcome(tool_name=tool_name, ok=False, output={}, error=decision.reason)
        if decision.decision == "WAIT_FOR_APPROVAL" or (tool.side_effect and not approval_valid):
            return ToolExecutionOutcome(
                tool_name=tool_name,
                ok=False,
                output={},
                error="Explicit user approval required for side-effect tool",
                requires_approval=True,
            )

        try:
            out = tool.handler(payload)
            return ToolExecutionOutcome(tool_name=tool_name, ok=True, output=out)
        except Exception as exc:
            return ToolExecutionOutcome(tool_name=tool_name, ok=False, output={}, error=str(exc))
