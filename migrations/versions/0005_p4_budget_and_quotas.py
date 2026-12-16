"""Add tenant_budgets table with FORCE RLS and agent_key/is_actual on usage_records

Revision ID: 0005_p4_budget_and_quotas
Revises: 0004_p3_memory_and_knowledge
Create Date: 2026-11-23
"""
from alembic import op

revision = "0005_p4_budget_and_quotas"
down_revision = "0004_p3_memory_and_knowledge"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE usage_records
            ADD COLUMN IF NOT EXISTS agent_key TEXT NOT NULL DEFAULT 'general',
            ADD COLUMN IF NOT EXISTS is_actual BOOLEAN NOT NULL DEFAULT TRUE;

        CREATE TABLE IF NOT EXISTS tenant_budgets (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL UNIQUE REFERENCES tenants(id) ON DELETE RESTRICT,
            daily_limit_usd NUMERIC(12, 4) NOT NULL DEFAULT 10.0000 CHECK (daily_limit_usd > 0),
            monthly_limit_usd NUMERIC(12, 4) NOT NULL DEFAULT 200.0000 CHECK (monthly_limit_usd > 0),
            warn_threshold_pct INTEGER NOT NULL DEFAULT 70 CHECK (warn_threshold_pct BETWEEN 1 AND 99),
            critical_threshold_pct INTEGER NOT NULL DEFAULT 90 CHECK (critical_threshold_pct BETWEEN 1 AND 100),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        ALTER TABLE tenant_budgets ENABLE ROW LEVEL SECURITY;
        ALTER TABLE tenant_budgets FORCE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS tenant_isolation ON tenant_budgets;
        CREATE POLICY tenant_isolation ON tenant_budgets
            USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);

        GRANT SELECT, INSERT, UPDATE, DELETE ON tenant_budgets TO ai_app_user;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS tenant_budgets CASCADE;
        ALTER TABLE usage_records
            DROP COLUMN IF EXISTS is_actual,
            DROP COLUMN IF EXISTS agent_key;
        """
    )
