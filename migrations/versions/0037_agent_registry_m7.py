"""M7 slice 1: agent evaluations, structured agent messages, supervisor findings. Additive only.

Registry rows, versions and approval already exist (agent_definitions, 0001). New tables:
- agent_evaluations: evidence per definition version (suite, score, passed). Approval can require a pass.
- agent_messages: structured agent-to-agent messages carrying task and correlation IDs.
- supervisor_findings: timeouts, repeated failures and low confidence the supervisor scan found.

Revision ID: 0037_agent_registry_m7
Revises: 0036_contacts_rls
"""
from __future__ import annotations

from alembic import op

revision = "0037_agent_registry_m7"
down_revision = "0036_contacts_rls"
branch_labels = None
depends_on = None

_TABLES = ("agent_evaluations", "agent_messages", "supervisor_findings")


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS agent_evaluations (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            definition_id UUID NOT NULL REFERENCES agent_definitions(id) ON DELETE CASCADE,
            definition_version INTEGER NOT NULL,
            suite TEXT NOT NULL,
            score DOUBLE PRECISION NOT NULL,
            passed BOOLEAN NOT NULL,
            evidence JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_by UUID NOT NULL REFERENCES users(id),
            created_at TIMESTAMPTZ NOT NULL
        );
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS idx_agent_evaluations_def ON agent_evaluations (tenant_id, definition_id, created_at);")
    op.execute("GRANT SELECT, INSERT ON agent_evaluations TO ai_app_user;")
    op.execute(
        """
        ALTER TABLE agent_evaluations ENABLE ROW LEVEL SECURITY;
        ALTER TABLE agent_evaluations FORCE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS tenant_isolation ON agent_evaluations;
        CREATE POLICY tenant_isolation ON agent_evaluations
            USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS agent_messages (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            task_id UUID NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
            correlation_id TEXT NOT NULL,
            sender_instance_id UUID,
            recipient_instance_id UUID,
            kind TEXT NOT NULL,
            payload JSONB NOT NULL DEFAULT '{}'::jsonb,
            confidence DOUBLE PRECISION,
            created_at TIMESTAMPTZ NOT NULL
        );
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS idx_agent_messages_task ON agent_messages (tenant_id, task_id, created_at);")
    op.execute("GRANT SELECT, INSERT ON agent_messages TO ai_app_user;")
    op.execute(
        """
        ALTER TABLE agent_messages ENABLE ROW LEVEL SECURITY;
        ALTER TABLE agent_messages FORCE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS tenant_isolation ON agent_messages;
        CREATE POLICY tenant_isolation ON agent_messages
            USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS supervisor_findings (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            task_id UUID NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
            kind TEXT NOT NULL,
            detail TEXT NOT NULL DEFAULT '',
            created_at TIMESTAMPTZ NOT NULL,
            resolved_at TIMESTAMPTZ
        );
        """
    )
    op.execute("CREATE UNIQUE INDEX IF NOT EXISTS uq_supervisor_open ON supervisor_findings (task_id, kind) WHERE resolved_at IS NULL;")
    op.execute("GRANT SELECT, INSERT, UPDATE ON supervisor_findings TO ai_app_user;")
    op.execute(
        """
        ALTER TABLE supervisor_findings ENABLE ROW LEVEL SECURITY;
        ALTER TABLE supervisor_findings FORCE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS tenant_isolation ON supervisor_findings;
        CREATE POLICY tenant_isolation ON supervisor_findings
            USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
        """
    )


def downgrade() -> None:
    for t in reversed(_TABLES):
        op.execute(f"DROP TABLE IF EXISTS {t};")
