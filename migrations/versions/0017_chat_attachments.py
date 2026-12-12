"""Chat attachments: images sent in chat (stored as base64 text, tenant-scoped).

Revision ID: 0017_chat_attachments
Revises: 0016_contacts
"""
from __future__ import annotations

from alembic import op

revision = "0017_chat_attachments"
down_revision = "0016_contacts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS chat_attachments (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            filename TEXT NOT NULL,
            mime_type TEXT NOT NULL,
            size_bytes INTEGER NOT NULL,
            data_base64 TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_chat_attachments_tenant ON chat_attachments(tenant_id);
        """
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON chat_attachments TO ai_app_user;")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS chat_attachments;")
