"""Mail deliveries log: every transactional send attempt recorded for the owner.

Revision ID: 0015_mail_deliveries
Revises: 0014_invite_codes
"""
from __future__ import annotations

from alembic import op

revision = "0015_mail_deliveries"
down_revision = "0014_invite_codes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS mail_deliveries (
            id UUID PRIMARY KEY,
            recipient TEXT NOT NULL,
            kind TEXT NOT NULL,
            channel TEXT NOT NULL,
            status TEXT NOT NULL,
            error TEXT,
            created_at TIMESTAMPTZ NOT NULL
        );
        """
    )
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON mail_deliveries TO ai_app_user;")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS mail_deliveries;")
