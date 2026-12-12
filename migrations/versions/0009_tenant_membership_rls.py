"""Enforce tenant isolation on tenant_memberships for existing installations.

Revision ID: 0009_tenant_membership_rls
Revises: 0008_runtime_role_login
"""
from __future__ import annotations

from alembic import op

revision = "0009_tenant_membership_rls"
down_revision = "0008_runtime_role_login"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE tenant_memberships ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE tenant_memberships FORCE ROW LEVEL SECURITY;")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON tenant_memberships;")
    op.execute(
        """
        CREATE POLICY tenant_isolation ON tenant_memberships
            USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
        """
    )
    op.execute("DROP POLICY IF EXISTS membership_self_read ON tenant_memberships;")
    op.execute(
        """
        CREATE POLICY membership_self_read ON tenant_memberships
            FOR SELECT
            USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);
        """
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON tenant_memberships TO ai_app_user;")


def downgrade() -> None:
    # Keep FORCE RLS and both policies in place during rollback. Disabling RLS here
    # would silently expose membership rows across tenants after a downgrade.
    op.execute("ALTER TABLE tenant_memberships ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE tenant_memberships FORCE ROW LEVEL SECURITY;")
