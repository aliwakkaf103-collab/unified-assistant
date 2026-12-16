"""Per-user conversation read markers (unread badges). Additive only.

Revision ID: 0019_conversation_reads
Revises: 0018_chat_attachments_rls
"""
from __future__ import annotations

from alembic import op

revision = "0019_conversation_reads"
down_revision = "0018_chat_attachments_rls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS conversation_reads (
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            conversation_id UUID NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
            last_read_at TIMESTAMPTZ NOT NULL,
            PRIMARY KEY (tenant_id, user_id, conversation_id)
        );
        """
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON conversation_reads TO ai_app_user;")
    op.execute(
        """
        ALTER TABLE conversation_reads ENABLE ROW LEVEL SECURITY;
        ALTER TABLE conversation_reads FORCE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS tenant_isolation ON conversation_reads;
        CREATE POLICY tenant_isolation ON conversation_reads
            USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS conversation_reads;")
