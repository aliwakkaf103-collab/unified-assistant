"""S08: the one place that changes a tenant membership role.

A role change bumps users.token_version in the same transaction, so every access token issued
under the old role is rejected immediately (deps.get_current_context compares "ver"); the refresh
flow then issues a token with the new role. Refresh tokens stay valid. Audited as member.role_changed.
"""
from __future__ import annotations

from typing import Any

from app.helpers import record_audit_event
from domain import Role


def set_membership_role(
    conn: Any,
    *,
    tenant_id: str,
    actor_user_id: str,
    target_user_id: str,
    new_role: str,
    correlation_id: str | None = None,
) -> str | None:
    """Returns the audit event id, or None when the role did not change. ValueError on an unknown role,
    LookupError when there is no active membership."""
    new_role = Role(new_role).value
    row = conn.execute(
        "SELECT role FROM tenant_memberships WHERE tenant_id = ? AND user_id = ? AND status = 'active'",
        (tenant_id, target_user_id),
    ).fetchone()
    if row is None:
        raise LookupError("active membership not found")
    old_role = str(row["role"])
    if old_role == new_role:
        return None
    conn.execute(
        "UPDATE tenant_memberships SET role = ? WHERE tenant_id = ? AND user_id = ? AND status = 'active'",
        (new_role, tenant_id, target_user_id),
    )
    conn.execute("UPDATE users SET token_version = token_version + 1 WHERE id = ?", (target_user_id,))
    return record_audit_event(
        conn,
        tenant_id=tenant_id,
        actor_type="user",
        actor_id=actor_user_id,
        action="member.role_changed",
        resource_type="user",
        resource_id=target_user_id,
        outcome="success",
        correlation_id=correlation_id,
        metadata={"old_role": old_role, "new_role": new_role, "target_user_id": str(target_user_id)},
    )
