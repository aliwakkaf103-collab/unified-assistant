"""F06 Skill foundry draft flow: turn a plain description into a *draft* skill manifest and validate it.

A draft is never executable: it starts with the least permissions, read-only
tools only, and ``approval_status = draft``. Promotion needs human approval
elsewhere (existing skills approval flow).
"""

from __future__ import annotations

import re
from typing import Any

from worker.skill_sandbox import validate_skill_manifest

SAFE_TOOLS = {"knowledge_search", "document_reader", "calculator"}


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (name or "").strip().lower()).strip("-")
    return slug[:48] or "skill"


def draft_skill(name: str, description: str, *, wanted_tools: list[str] | None = None, timeout: int = 30) -> dict[str, Any]:
    wanted = list(dict.fromkeys(wanted_tools or ["knowledge_search"]))
    dropped = [t for t in wanted if t not in SAFE_TOOLS]
    tools = [t for t in wanted if t in SAFE_TOOLS] or ["knowledge_search"]
    manifest = {
        "skill_id": slugify(name),
        "name": (name or "").strip() or "Untitled skill",
        "version": "0.1.0",
        "description": (description or "").strip(),
        "inputs": {"type": "object", "properties": {"query": {"type": "string"}}},
        "outputs": {"type": "object"},
        "permissions": [],
        "allowed_tools": tools,
        "model_policy": {"complexity": "low"},
        "budget_limits": {"max_cost_usd": 0.1},
        "timeout": timeout,
        "execution_policy": {"allow_host_fs": False, "allow_docker_socket": False, "max_memory_mb": 128, "max_cpu": 0.5},
    }
    errors = validate_skill_manifest(manifest)
    return {
        "approval_status": "draft",
        "manifest": manifest,
        "validation_errors": errors,
        "dropped_tools": dropped,
        "needs_human_review": True,
    }


# --- Ops 1/2: coded validation errors, dry-run plan, version diff -------------------------------
# Pure helpers (no DB, no tool execution) so the API stays thin and the UI can localise by code.

_ERROR_RULES: list[tuple[str, str, str]] = [
    (r"^Manifest must be a JSON object", "NOT_OBJECT", "manifest"),
    (r"^Missing required manifest keys", "MISSING_KEYS", "manifest"),
    (r"^permissions must be a list", "PERMISSIONS_TYPE", "permissions"),
    (r"^Forbidden permissions", "FORBIDDEN_PERMISSIONS", "permissions"),
    (r"^allowed_tools must be a list", "TOOLS_TYPE", "allowed_tools"),
    (r"^Unregistered or forbidden tools", "UNKNOWN_TOOLS", "allowed_tools"),
    (r"^timeout must", "BAD_TIMEOUT", "timeout"),
    (r"^execution_policy must be an object", "EXEC_POLICY_TYPE", "execution_policy"),
    (r"allow_host_fs", "HOST_FS", "execution_policy.allow_host_fs"),
    (r"allow_docker_socket", "DOCKER_SOCKET", "execution_policy.allow_docker_socket"),
    (r"egress_allowlist", "BAD_EGRESS", "execution_policy.egress_allowlist"),
    (r"execution_policy\.steps", "BAD_STEPS", "execution_policy.steps"),
    (r"^budget_limits must be an object", "BUDGET_TYPE", "budget_limits"),
    (r"max_cost_usd", "BAD_COST", "budget_limits.max_cost_usd"),
]


def coded_errors(errors: list[str]) -> list[dict[str, Any]]:
    """Map validate_skill_manifest() messages to stable codes so the UI can show AR/EN text.

    ``message`` stays the English original; ``items`` carries the offending names when the
    message lists them (missing keys, forbidden permissions, unknown tools).
    """
    out: list[dict[str, Any]] = []
    for msg in errors:
        code, field = "UNKNOWN", "manifest"
        for pattern, c, f in _ERROR_RULES:
            if re.search(pattern, msg):
                code, field = c, f
                break
        items: list[str] = []
        if code in {"MISSING_KEYS", "FORBIDDEN_PERMISSIONS", "UNKNOWN_TOOLS"} and ":" in msg:
            items = [i.strip() for i in msg.split(":", 1)[1].split(",") if i.strip()]
        out.append({"code": code, "field": field, "message": msg, "items": items})
    return out


def dry_run_plan(manifest: dict[str, Any], inputs: dict[str, Any] | None, tools: list[dict[str, Any]], *, adapter_ready: bool) -> dict[str, Any]:
    """Describe what executing the skill WOULD do. Never calls a tool and never persists anything."""
    inputs = inputs or {}
    errors = validate_skill_manifest(manifest)
    policy = manifest.get("execution_policy") if isinstance(manifest.get("execution_policy"), dict) else {}
    if policy.get("reference_only") is True:
        return {
            "dry_run": True, "executed": False, "ok": False,
            "errors": coded_errors(errors), "steps": [], "blocked_tools": [],
            "egress": {"host": "", "allowed": False}, "budget_max_cost_usd": 0,
            "timeout_s": manifest.get("timeout"), "adapter_ready": False,
            "reference_only": True,
        }
    steps_cfg = policy.get("steps") if isinstance(policy.get("steps"), list) else []
    allowed = manifest.get("allowed_tools") if isinstance(manifest.get("allowed_tools"), list) else []
    known = {str(t.get("name")): t for t in tools}
    raw_steps = steps_cfg or [{"tool": (allowed[0] if allowed else "knowledge_search"), "payload": {"query": str(inputs.get("query", manifest.get("name", "")))}}]
    steps: list[dict[str, Any]] = []
    blocked: list[str] = []
    for i, st in enumerate(raw_steps[:MAX_PLAN_STEPS], start=1):
        name = str(st.get("tool", "")) if isinstance(st, dict) else ""
        meta = known.get(name)
        side_effect = None if meta is None else meta.get("side_effect")
        in_allowed = name in allowed
        status = "ok"
        if meta is None:
            status = "unknown_tool"
        elif not in_allowed:
            status = "not_in_allowed_tools"
        elif side_effect is not False:
            status = "side_effect_blocked"
        if status != "ok" and name not in blocked:
            blocked.append(name)
        steps.append({"index": i, "tool": name, "side_effect": side_effect, "status": status})
    if len(raw_steps) > MAX_PLAN_STEPS:
        errors = list(errors) + ["execution_policy.steps must be a list"]
    egress = policy.get("egress_allowlist") if isinstance(policy.get("egress_allowlist"), list) else []
    url = str(inputs.get("target_url", ""))
    host = (re.sub(r"^[a-z][a-z0-9+.-]*://", "", url, flags=re.I).split("/", 1)[0].split(":", 1)[0]) if url else ""
    egress_ok = (not host) or host in egress
    budget = manifest.get("budget_limits") if isinstance(manifest.get("budget_limits"), dict) else {}
    ok = not errors and not blocked and egress_ok
    return {
        "dry_run": True,
        "executed": False,
        "ok": ok,
        "errors": coded_errors(errors),
        "steps": steps,
        "blocked_tools": blocked,
        "egress": {"host": host, "allowed": egress_ok},
        "budget_max_cost_usd": budget.get("max_cost_usd", 0.5) if isinstance(budget.get("max_cost_usd", 0.5), (int, float)) else None,
        "timeout_s": manifest.get("timeout"),
        "adapter_ready": bool(adapter_ready),
    }


MAX_PLAN_STEPS = 10


def _flatten(value: Any, prefix: str = "") -> dict[str, Any]:
    if isinstance(value, dict) and value:
        out: dict[str, Any] = {}
        for k in sorted(value):
            out.update(_flatten(value[k], f"{prefix}.{k}" if prefix else str(k)))
        return out
    return {prefix or "$": value}


def diff_manifests(a: dict[str, Any] | None, b: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Path-level diff between two manifests: [{path, change: added|removed|changed, before, after}]."""
    fa, fb = _flatten(a or {}), _flatten(b or {})
    rows: list[dict[str, Any]] = []
    for path in sorted(set(fa) | set(fb)):
        if path in fa and path in fb:
            if fa[path] != fb[path]:
                rows.append({"path": path, "change": "changed", "before": fa[path], "after": fb[path]})
        elif path in fb:
            rows.append({"path": path, "change": "added", "before": None, "after": fb[path]})
        else:
            rows.append({"path": path, "change": "removed", "before": fa[path], "after": None})
    return rows
