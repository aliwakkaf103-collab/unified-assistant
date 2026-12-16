"""M8: per-tenant authorized site monitors. Additive.

Revision ID: 0045_monitors
Revises: 0044_web_search_usage
"""
from __future__ import annotations

from alembic import op

revision = "0045_monitors"
down_revision = "0044_web_search_usage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS monitors (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            kind TEXT NOT NULL,
            target TEXT NOT NULL,
            interval_minutes INTEGER NOT NULL,
            enabled BOOLEAN NOT NULL DEFAULT TRUE,
            created_by UUID NOT NULL REFERENCES users(id),
            created_at TIMESTAMPTZ NOT NULL,
            last_run_at TIMESTAMPTZ,
            last_status INTEGER
        );
        CREATE INDEX IF NOT EXISTS idx_monitors_tenant ON monitors (tenant_id, enabled);
        GRANT SELECT, INSERT, UPDATE, DELETE ON monitors TO ai_app_user;
        ALTER TABLE monitors ENABLE ROW LEVEL SECURITY;
        ALTER TABLE monitors FORCE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS tenant_isolation ON monitors;
        CREATE POLICY tenant_isolation ON monitors
            USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS monitors CASCADE;")
