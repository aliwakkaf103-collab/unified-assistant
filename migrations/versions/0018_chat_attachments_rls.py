"""Row level security for chat_attachments (tenant isolation, same policy as other tenant tables).

Revision ID: 0018_chat_attachments_rls
Revises: 0017_chat_attachments
"""
from __future__ import annotations

from alembic import op

revision = "0018_chat_attachments_rls"
down_revision = "0017_chat_attachments"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE chat_attachments ENABLE ROW LEVEL SECURITY;
        ALTER TABLE chat_attachments FORCE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS tenant_isolation ON chat_attachments;
        CREATE POLICY tenant_isolation ON chat_attachments
            USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON chat_attachments;")
    op.execute("ALTER TABLE chat_attachments NO FORCE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE chat_attachments DISABLE ROW LEVEL SECURITY;")
