"""ADR-0002 access tiers: the one place that changes users.access_tier (S16).

Every change writes a tier.granted (rank goes up) or tier.revoked (rank goes
down) audit event. actor_type is always "user" (audit_events allows only
user, agent, system). Nothing here backfills existing accounts.
"""
from __future__ import annotations

from typing import Any

from app.helpers import record_audit_event
from domain import AccessTier

TIER_RANK = {"chat_user": 0, "subscriber": 1, "super_admin": 2}


def set_access_tier(
    conn: Any,
    *,
    tenant_id: str,
    actor_user_id: str,
    target_user_id: str,
    new_tier: str,
    source: str,
    correlation_id: str | None = None,
    trace_id: str | None = None,
) -> str | None:
    """Set the tier and audit it. Returns the audit event id, or None if the tier did not change."""
    new_tier = AccessTier(new_tier).value  # ValueError on an unknown tier
    row = conn.execute("SELECT access_tier FROM users WHERE id = ?", (target_user_id,)).fetchone()
    if row is None:
        raise LookupError("target user not found")
    old_tier = str(row["access_tier"] or "chat_user")
    if old_tier == new_tier:
        return None
    conn.execute("UPDATE users SET access_tier = ? WHERE id = ?", (new_tier, target_user_id))
    action = "tier.granted" if TIER_RANK[new_tier] > TIER_RANK.get(old_tier, 0) else "tier.revoked"
    if action == "tier.revoked":
        # S08 (the owner, 2026-12-04): a lowered tier takes effect at once. Bumping token_version
        # makes every access token issued under the old tier fail "ver"; refresh then mints
        # a token with the lower tier. Grants keep sessions as they are.
        conn.execute("UPDATE users SET token_version = token_version + 1 WHERE id = ?", (target_user_id,))
    return record_audit_event(
        conn,
        tenant_id=tenant_id,
        actor_type="user",
        actor_id=actor_user_id,
        action=action,
        resource_type="user",
        resource_id=target_user_id,
        outcome="success",
        correlation_id=correlation_id,
        trace_id=trace_id,
        metadata={"old_tier": old_tier, "new_tier": new_tier, "target_user_id": str(target_user_id), "source": source},
    )
