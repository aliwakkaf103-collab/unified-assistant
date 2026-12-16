"""M11: saved opportunity scoring sheets. Additive: one new table with tenant RLS.

Revision ID: 0050_opportunity_sheets
Revises: 0049_auditor_role_check
"""
from __future__ import annotations

from alembic import op

revision = "0050_opportunity_sheets"
down_revision = "0049_auditor_role_check"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS opportunity_sheets (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            user_id UUID NOT NULL REFERENCES users(id),
            title TEXT NOT NULL,
            total DOUBLE PRECISION NOT NULL,
            result_json TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_opportunity_sheets_tenant ON opportunity_sheets (tenant_id, created_at DESC);

        GRANT SELECT, INSERT, UPDATE, DELETE ON opportunity_sheets TO ai_app_user;
        ALTER TABLE opportunity_sheets ENABLE ROW LEVEL SECURITY;
        ALTER TABLE opportunity_sheets FORCE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS tenant_isolation ON opportunity_sheets;
        CREATE POLICY tenant_isolation ON opportunity_sheets
            USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS opportunity_sheets CASCADE;")
