"""Add Defensive SOC tables (authorized_assets, security_events, detection_rules, security_incidents, incident_responses) with FORCE RLS

Revision ID: 0007_p8_defensive_soc
Revises: 0006_p7_skills_sandbox_oauth
Create Date: 2026-11-23
"""
from alembic import op

revision = "0007_p8_defensive_soc"
down_revision = "0006_p7_skills_sandbox_oauth"
branch_labels = None
depends_on = None

SOC_TABLES = [
    "authorized_assets",
    "security_events",
    "detection_rules",
    "security_incidents",
    "incident_responses",
]


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS authorized_assets (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
            asset_type TEXT NOT NULL CHECK (asset_type IN ('domain', 'ip', 'server', 'application', 'cloud_resource', 'endpoint')),
            identifier TEXT NOT NULL,
            display_name TEXT NOT NULL,
            owner_id UUID NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
            authorization_proof TEXT NOT NULL,
            scope_notes TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'expired', 'revoked')),
            authorized_until TIMESTAMPTZ NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (tenant_id, asset_type, identifier)
        );

        CREATE TABLE IF NOT EXISTS detection_rules (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
            rule_key TEXT NOT NULL,
            name TEXT NOT NULL,
            version INTEGER NOT NULL DEFAULT 1,
            severity TEXT NOT NULL CHECK (severity IN ('low', 'medium', 'high', 'critical')),
            mitre_tactic TEXT NOT NULL DEFAULT '',
            mitre_technique TEXT NOT NULL DEFAULT '',
            condition_json JSONB NOT NULL DEFAULT '{}'::jsonb,
            enabled BOOLEAN NOT NULL DEFAULT TRUE,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (tenant_id, rule_key, version)
        );

        CREATE TABLE IF NOT EXISTS security_events (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
            asset_id UUID NOT NULL REFERENCES authorized_assets(id) ON DELETE CASCADE,
            user_id UUID,
            session_id TEXT,
            source TEXT NOT NULL,
            event_type TEXT NOT NULL,
            severity TEXT NOT NULL CHECK (severity IN ('low', 'medium', 'high', 'critical')),
            mitre_tactic TEXT NOT NULL DEFAULT '',
            mitre_technique TEXT NOT NULL DEFAULT '',
            raw_summary TEXT NOT NULL,
            normalized_json JSONB NOT NULL DEFAULT '{}'::jsonb,
            occurred_at TIMESTAMPTZ NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE IF NOT EXISTS security_incidents (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
            asset_id UUID NOT NULL REFERENCES authorized_assets(id) ON DELETE CASCADE,
            title TEXT NOT NULL,
            severity TEXT NOT NULL CHECK (severity IN ('low', 'medium', 'high', 'critical')),
            status TEXT NOT NULL DEFAULT 'detected' CHECK (status IN ('detected', 'triaged', 'investigating', 'contained', 'resolved', 'closed')),
            summary TEXT NOT NULL,
            evidence_event_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
            timeline_json JSONB NOT NULL DEFAULT '[]'::jsonb,
            response_plan_json JSONB NOT NULL DEFAULT '[]'::jsonb,
            executive_brief TEXT NOT NULL DEFAULT '',
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );

        CREATE TABLE IF NOT EXISTS incident_responses (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE RESTRICT,
            incident_id UUID NOT NULL REFERENCES security_incidents(id) ON DELETE CASCADE,
            action_type TEXT NOT NULL CHECK (action_type IN ('preserve_evidence', 'revoke_sessions', 'disable_account', 'isolate_device', 'rotate_secret')),
            target_ref TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending_approval' CHECK (status IN ('pending_approval', 'executed', 'rejected')),
            approval_id UUID REFERENCES approval_requests(id) ON DELETE SET NULL,
            executed_by UUID REFERENCES users(id) ON DELETE RESTRICT,
            executed_at TIMESTAMPTZ,
            result_json JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
        );
        """
    )

    for tbl in SOC_TABLES:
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
    for tbl in reversed(SOC_TABLES):
        op.execute(f"DROP TABLE IF EXISTS {tbl} CASCADE;")
