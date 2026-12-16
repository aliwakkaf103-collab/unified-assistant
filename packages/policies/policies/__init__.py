from __future__ import annotations

import re
from dataclasses import dataclass

from domain import AutonomyLevel, RiskLevel, Role

ROLE_PERMISSIONS: dict[Role, set[str]] = {
    Role.OWNER: {"*"},
    Role.ADMIN: {
        "project:read", "project:write",
        "agent:read", "agent:write", "agent:approve",
        "task:read", "task:write",
        "memory:read", "memory:write", "memory:approve", "memory:delete",
        "approval:decide", "audit:read", "soc:read", "soc:write", "soc:respond",
        "conversation:read", "conversation:write",
        "device:read", "device:write",
        "document:read", "document:write",
        "skill:read", "skill:write", "skill:approve",
        "integration:read", "integration:write",
        "usage:read", "budget:write", "automation:control", "soc:read", "notification:read", "notification:write",
    },
    Role.OPERATOR: {
        "project:read", "agent:read", "agent:write", "task:read", "task:write",
        "memory:read", "memory:write", "approval:decide",
        "conversation:read", "conversation:write",
        "device:read", "device:write", "document:read", "document:write",
        "skill:read", "integration:read", "usage:read",
        "notification:read", "notification:write",
    },
    Role.DEVELOPER: {
        "project:read", "project:write", "agent:read", "agent:write", "task:read", "task:write",
        "memory:read", "memory:write", "conversation:read", "conversation:write",
        "device:read", "document:read", "document:write",
        "skill:read", "skill:write", "integration:read", "usage:read",
        "notification:read", "notification:write",
    },
    Role.REVIEWER: {
        "project:read", "agent:read", "task:read", "memory:read", "memory:approve",
        "approval:decide", "audit:read", "soc:read", "soc:write", "soc:respond", "conversation:read",
        "skill:read", "skill:approve", "usage:read", "soc:read", "notification:read",
    },
    # M10: independent read-only auditor. No write, no approve, no respond.
    Role.AUDITOR: {
        "project:read", "task:read", "audit:read", "soc:read", "usage:read", "notification:read",
    },
    Role.MEMBER: {
        "project:read", "agent:read", "task:read", "task:write",
        "memory:read", "conversation:read", "conversation:write",
        "device:read", "device:write", "document:read", "document:write",
        "skill:read", "notification:read", "notification:write",
    },
}

SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9]{20,}"),
    # Current OpenAI/Anthropic keys carry hyphens/underscores (sk-proj-..., sk-ant-...); the lookbehind avoids "task-...".
    re.compile(r"(?<![A-Za-z0-9])sk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"\bgh[ousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{35}"),  # Google API key
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),  # AWS access key id
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{16,}"),  # "Authorization: Bearer <token>"
    re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"),  # JWT
    re.compile(r"(?i)(password|api_key|secret_key|bearer)\s*[:=]\s*\S+"),
    # PEM/OpenSSH/PGP private key blocks (the header alone is enough to refuse).
    re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----"),
]


@dataclass(frozen=True)
class PolicyDecision:
    decision: str  # ALLOW | DENY | WAIT_FOR_APPROVAL
    reason: str


def has_permission(role: Role, permission: str) -> bool:
    perms = ROLE_PERMISSIONS.get(role, set())
    return "*" in perms or permission in perms


def requires_human_approval(autonomy_level: AutonomyLevel, risk_level: RiskLevel) -> bool:
    if risk_level == RiskLevel.CRITICAL:
        return True
    if autonomy_level == AutonomyLevel.L1_SUGGEST:
        return True
    if autonomy_level == AutonomyLevel.L2_INTERNAL:
        return risk_level in {RiskLevel.MEDIUM, RiskLevel.HIGH, RiskLevel.CRITICAL}
    if autonomy_level == AutonomyLevel.L3_LIMITED:
        return risk_level in {RiskLevel.MEDIUM, RiskLevel.HIGH, RiskLevel.CRITICAL}
    if autonomy_level in {AutonomyLevel.L4_DELEGATED, AutonomyLevel.L5_BOUNDED_AUTO}:
        return risk_level in {RiskLevel.HIGH, RiskLevel.CRITICAL}
    return True


def authorize_action(
    *,
    scope: str | None,
    allowed_actions: set[str],
    action_type: str,
    risk_level: RiskLevel,
    autonomy_level: AutonomyLevel,
    remaining_budget: float,
    estimated_cost: float,
    approval_valid: bool = False,
    tainted: bool = False,
) -> PolicyDecision:
    if not scope:
        return PolicyDecision("DENY", "missing_scope")
    if "*" not in allowed_actions and action_type not in allowed_actions:
        return PolicyDecision("DENY", "policy_denied")
    if estimated_cost > remaining_budget:
        return PolicyDecision("DENY", "budget_exceeded")
    if tainted and risk_level != RiskLevel.LOW and not approval_valid:
        # Untrusted-source content can never auto-approve above read-only, whatever the autonomy level.
        return PolicyDecision("WAIT_FOR_APPROVAL", "tainted_requires_approval")
    if requires_human_approval(autonomy_level, risk_level) and not approval_valid:
        return PolicyDecision("WAIT_FOR_APPROVAL", "approval_required")
    return PolicyDecision("ALLOW", "within_policy")


def contains_secret(text: str) -> bool:
    return any(pattern.search(text) for pattern in SECRET_PATTERNS)
