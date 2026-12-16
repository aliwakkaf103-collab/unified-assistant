"""Contact book v1: per-user contacts for compose, invites and chat reference.

Revision ID: 0016_contacts
Revises: 0015_mail_deliveries
"""
from __future__ import annotations

from alembic import op

revision = "0016_contacts"
down_revision = "0015_mail_deliveries"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS contacts (
            id UUID PRIMARY KEY,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            email TEXT,
            phone TEXT,
            notes TEXT,
            created_at TIMESTAMPTZ NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_contacts_user ON contacts(user_id);
        """
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON contacts TO ai_app_user;")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS contacts;")
