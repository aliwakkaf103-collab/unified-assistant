"""Task templates (P05): saved task inputs, tenant RLS, name unique per tenant. Additive only.

Revision ID: 0031_task_templates
Revises: 0030_plan_gate
"""
from __future__ import annotations

from alembic import op

revision = "0031_task_templates"
down_revision = "0030_plan_gate"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS task_templates (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            created_by UUID NOT NULL REFERENCES users(id),
            name TEXT NOT NULL,
            title TEXT NOT NULL,
            task_type TEXT NOT NULL DEFAULT 'general',
            priority INTEGER NOT NULL DEFAULT 3 CHECK (priority BETWEEN 1 AND 5),
            input TEXT NOT NULL DEFAULT '{}',
            created_at TIMESTAMPTZ NOT NULL,
            UNIQUE (tenant_id, name)
        );
        """
    )
    # No UPDATE: templates are created and deleted, never edited in place.
    op.execute("GRANT SELECT, INSERT, DELETE ON task_templates TO ai_app_user;")
    op.execute(
        """
        ALTER TABLE task_templates ENABLE ROW LEVEL SECURITY;
        ALTER TABLE task_templates FORCE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS tenant_isolation ON task_templates;
        CREATE POLICY tenant_isolation ON task_templates
            USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS task_templates;")
