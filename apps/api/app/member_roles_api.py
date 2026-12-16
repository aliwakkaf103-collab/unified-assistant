"""S08: PATCH /api/v1/tenants/{tenant_id}/members/{user_id}/role — platform-owner role changes.

Design: docs/design-s08-role-change-route.md. Guard stack matches the strictest
admin routes: require_tier("super_admin") at the dependency level plus the
lockdown allowlist in-handler (_require_owner_allowlist), so role management is
platform-owner-only until the owner answers open question 1 (tenant-owner or admin
delegation).

Behavior (design doc defaults):
- tenant_id must be the caller's active tenant; cross-tenant management does not exist.
- No self-change (403), last-active-owner demotion refused (403), target must be an
  active member (404), unknown role (400/422).
- set_membership_role bumps users.token_version in the same transaction, so the
  target's access tokens die on their next request.
- On DEMOTION (rank goes down) the target's refresh families are also revoked in the
  SAME transaction (sessions_api.revoke_all_for_user_conn), forcing a fresh login: a
  demotion is a trust event, and a revoke failure rolls the role change back too.
  Promotion leaves sessions alone.
- Same role is a no-op: changed=false, no ver bump, no audit row.
"""

from __future__ import annotations

from fastapi import Depends, Request

from app.db import db_session
from app.deps import ApiError, require_tier
from app.envelope import ok_response
from app.roles import set_membership_role
from app.sessions_api import revoke_all_for_user_conn
from contracts import MembershipRoleChangeRequest
from domain import Role, TenantContext

# Rank order for demotion detection (higher = more privilege).
_ROLE_RANK = {
    Role.OWNER.value: 5,
    Role.ADMIN.value: 4,
    Role.OPERATOR.value: 3,
    Role.DEVELOPER.value: 2,
    Role.REVIEWER.value: 1,
    Role.AUDITOR.value: 1,
    Role.MEMBER.value: 0,
}


def register_member_roles(app) -> None:
    from app.admin_api import _require_owner_allowlist  # late import: main imports this module

    @app.patch(
        "/api/v1/tenants/{tenant_id}/members/{user_id}/role",
        summary="Change a member's role (platform owner only; instant token revocation)",
        tags=["Admin"],
    )
    def change_member_role(
        request: Request,
        tenant_id: str,
        user_id: str,
        body: MembershipRoleChangeRequest,
        ctx: TenantContext = Depends(require_tier("super_admin")),
    ):
        from app.helpers import require_uuid

        tenant_id = require_uuid(tenant_id, "tenant_id")
        user_id = require_uuid(user_id, "user_id")
        if tenant_id != ctx.tenant_id:
            raise ApiError(403, "POLICY_DENIED", "Role changes apply to your active tenant only")
        try:
            new_role = Role(body.role).value
        except ValueError:
            raise ApiError(400, "VALIDATION_ERROR", "Unknown role")
        if user_id == ctx.user_id:
            raise ApiError(403, "POLICY_DENIED", "You cannot change your own role; ask another owner")

        with db_session(tenant_id=ctx.tenant_id) as conn:
            _require_owner_allowlist(conn, ctx.user_id)
            if new_role != Role.OWNER.value:
                # Lock the owner rows on PG so two concurrent demotions cannot both
                # pass the last-owner check. SQLite serializes writes already.
                owner_rows = conn.execute(
                    "SELECT user_id FROM tenant_memberships WHERE tenant_id = ? AND role = 'owner' AND status = 'active'"  # nosec B608 - only fixed fragments, placeholders or schema identifiers are interpolated; all values are bound parameters
                    + (" FOR UPDATE" if conn.dialect == "postgresql" else ""),
                    (ctx.tenant_id,),
                ).fetchall()
                target = conn.execute(
                    "SELECT role FROM tenant_memberships WHERE tenant_id = ? AND user_id = ? AND status = 'active'",
                    (ctx.tenant_id, user_id),
                ).fetchone()
                if target and str(target["role"]) == Role.OWNER.value and len(owner_rows) <= 1:
                    raise ApiError(403, "POLICY_DENIED", "Cannot demote the last active owner of the tenant")
            old_role_row = conn.execute(
                "SELECT role FROM tenant_memberships WHERE tenant_id = ? AND user_id = ? AND status = 'active'",
                (ctx.tenant_id, user_id),
            ).fetchone()
            old_role = str(old_role_row["role"]) if old_role_row else None
            try:
                audit_id = set_membership_role(
                    conn,
                    tenant_id=ctx.tenant_id,
                    actor_user_id=ctx.user_id,
                    target_user_id=user_id,
                    new_role=new_role,
                    correlation_id=ctx.correlation_id,
                )
            except LookupError:
                raise ApiError(404, "NOT_FOUND", "No active membership for this user in your tenant")
            except ValueError:
                raise ApiError(400, "VALIDATION_ERROR", "Unknown role")
            demoted = audit_id is not None and old_role is not None and _ROLE_RANK.get(new_role, 0) < _ROLE_RANK.get(old_role, 0)
            sessions_revoked = 0
            if demoted:
                # Trust event: force a fresh login. Same transaction as the role change,
                # so a revoke failure rolls the role change back too (retry-safe).
                sessions_revoked = revoke_all_for_user_conn(
                    conn,
                    user_id,
                    actor_id=ctx.user_id,
                    action="member.role_changed.demotion_revoke",
                )

        if audit_id is None:
            return ok_response(
                request,
                {"user_id": user_id, "tenant_id": ctx.tenant_id, "old_role": new_role, "new_role": new_role, "changed": False},
            )
        return ok_response(
            request,
            {
                "user_id": user_id,
                "tenant_id": ctx.tenant_id,
                "old_role": old_role,
                "new_role": new_role,
                "changed": True,
                "audit_event_id": audit_id,
                "demoted": demoted,
                "sessions_revoked": sessions_revoked,
            },
        )
