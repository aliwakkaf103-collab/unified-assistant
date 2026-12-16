"""Add skill_runs, oauth_states, oauth_tokens with FORCE RLS and extend skills lifecycle

Revision ID: 0006_p7_skills_sandbox_oauth
Revises: 0005_p4_budget_and_quotas
Create Date: 2026-11-23
"""
from alembic import op

revision = "0006_p7_skills_sandbox_oauth"
down_revision = "0005_p4_budget_and_quotas"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE skills
            ADD COLUMN IF NOT EXISTS owner_user_id UUID REFERENCES users(id) ON DELETE RESTRICT,
            ADD COLUMN IF NOT EXISTS category TEXT NOT NULL DEFAULT 'general',
            ADD COLUMN IF NOT EXISTS visibility TEXT NOT NULL DEFAULT 'private' CHECK (visibility IN ('private', 'tenant')),
            ADD COLUMN IF NOT EXISTS changelog TEXT NOT NULL DEFAULT '',
            ADD COLUMN IF NOT EXISTS last_test_report JSONB NOT NULL DEFAULT '{}'::jsonb;

        ALTER TABLE skills DROP CONSTRAINT IF EXISTS skills_approval_status_check;
        ALTER TABLE skills ADD CONSTRAINT skills_approval_status_check
            CHECK (approval_status IN ('draft', 'testing', 'tested', 'review', 'approved', 'published', 'disabled', 'rejected', 'deprecated'));

        CREATE TABLE IF NOT EXISTS skill_runs (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
            skill_id UUID NOT NULL REFERENCES skills(id) ON DELETE CASCADE,
            version TEXT NOT NULL,
            triggered_by UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            status TEXT NOT NULL CHECK (status IN ('running', 'completed', 'failed', 'denied', 'cancelled')),
            input_json JSONB NOT NULL DEFAULT '{}'::jsonb,
            output_json JSONB NOT NULL DEFAULT '{}'::jsonb,
            error_detail TEXT,
            duration_ms INTEGER NOT NULL DEFAULT 0,
            cost_usd NUMERIC(12, 6) NOT NULL DEFAULT 0.000000,
            sandbox_runtime TEXT NOT NULL DEFAULT 'rootless-ephemeral',
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE IF NOT EXISTS oauth_states (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            provider TEXT NOT NULL,
            state_hash TEXT NOT NULL UNIQUE,
            code_verifier_enc TEXT NOT NULL,
            nonce TEXT NOT NULL,
            redirect_uri TEXT NOT NULL,
            scopes JSONB NOT NULL DEFAULT '[]'::jsonb,
            expires_at TIMESTAMPTZ NOT NULL,
            used_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE IF NOT EXISTS oauth_tokens (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            connection_id UUID NOT NULL REFERENCES tool_connections(id) ON DELETE CASCADE,
            provider TEXT NOT NULL,
            access_token_enc TEXT NOT NULL,
            refresh_token_enc TEXT,
            scopes JSONB NOT NULL DEFAULT '[]'::jsonb,
            expires_at TIMESTAMPTZ,
            rotated_at TIMESTAMPTZ,
            revoked_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        """
    )

    for tbl in ("skill_runs", "oauth_states", "oauth_tokens"):
        op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY;")
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {tbl};")
        op.execute(
            f"""
            CREATE POLICY tenant_isolation ON {tbl}
                USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
                WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
            """
        )
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {tbl} TO ai_app_user;")


def downgrade() -> None:
    for tbl in ("oauth_tokens", "oauth_states", "skill_runs"):
        op.execute(f"DROP TABLE IF EXISTS {tbl} CASCADE;")
