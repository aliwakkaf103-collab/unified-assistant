"""Skill version snapshots (publish creates version N; rollback restores N-1). Additive only.

Revision ID: 0025_skill_versions
Revises: 0024_device_command_policy
"""
from __future__ import annotations

from alembic import op

revision = "0025_skill_versions"
down_revision = "0024_device_command_policy"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS skill_versions (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            skill_id UUID NOT NULL REFERENCES skills(id) ON DELETE CASCADE,
            version_no INTEGER NOT NULL,
            manifest TEXT NOT NULL DEFAULT '{}',
            description TEXT NOT NULL DEFAULT '',
            note TEXT NOT NULL DEFAULT '',
            created_by UUID NOT NULL REFERENCES users(id),
            created_at TIMESTAMPTZ NOT NULL,
            UNIQUE (skill_id, version_no)
        );
        """
    )
    op.execute("GRANT SELECT, INSERT ON skill_versions TO ai_app_user;")
    op.execute(
        """
        ALTER TABLE skill_versions ENABLE ROW LEVEL SECURITY;
        ALTER TABLE skill_versions FORCE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS tenant_isolation ON skill_versions;
        CREATE POLICY tenant_isolation ON skill_versions
            USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS skill_versions;")
