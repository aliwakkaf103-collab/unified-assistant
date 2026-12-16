"""Per-tenant daily web search counter for the research agent (M5).

Additive. One row per tenant and UTC day. RLS forced with the standard tenant policy.

Revision ID: 0044_web_search_usage
Revises: 0043_audit_hash_chain
"""
from __future__ import annotations

from alembic import op

revision = "0044_web_search_usage"
down_revision = "0043_audit_hash_chain"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS web_search_usage (
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
            day TEXT NOT NULL,
            count INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (tenant_id, day)
        );

        ALTER TABLE web_search_usage ENABLE ROW LEVEL SECURITY;
        ALTER TABLE web_search_usage FORCE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS tenant_isolation ON web_search_usage;
        CREATE POLICY tenant_isolation ON web_search_usage
            USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);

        GRANT SELECT, INSERT, UPDATE ON web_search_usage TO ai_app_user;
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS web_search_usage CASCADE;")
