"""Wave 7 collab + preferences: task_comments (P06) and user_settings (W29/P14).

task_comments: tenant-scoped comments on tasks; insert + delete only (no edits).
user_settings: server-persisted per-user preferences (language, theme, persona
tone slider value). Free-form keys so later settings need no migration; values
are validated in the API layer, not by CHECK constraints (SQLite parity).

Revision ID: 0034_task_collab
Revises: 0033_memory_pin
"""
from __future__ import annotations

from alembic import op

revision = "0034_task_collab"
down_revision = "0033_memory_pin"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS task_comments (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            task_id UUID NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
            author_id UUID NOT NULL REFERENCES users(id),
            body TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL
        );
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS idx_task_comments_task ON task_comments (tenant_id, task_id, created_at);")
    op.execute("GRANT SELECT, INSERT, DELETE ON task_comments TO ai_app_user;")
    op.execute(
        """
        ALTER TABLE task_comments ENABLE ROW LEVEL SECURITY;
        ALTER TABLE task_comments FORCE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS tenant_isolation ON task_comments;
        CREATE POLICY tenant_isolation ON task_comments
            USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS user_settings (
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            key TEXT NOT NULL,
            value TEXT NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (user_id, key)
        );
        """
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON user_settings TO ai_app_user;")
    op.execute(
        """
        ALTER TABLE user_settings ENABLE ROW LEVEL SECURITY;
        ALTER TABLE user_settings FORCE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS tenant_isolation ON user_settings;
        CREATE POLICY tenant_isolation ON user_settings
            USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS task_comments;")
    op.execute("DROP TABLE IF EXISTS user_settings;")
