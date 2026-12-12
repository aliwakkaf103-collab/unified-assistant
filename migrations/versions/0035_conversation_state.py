"""S25/W24: conversations.deleted_at (soft-delete retention) + conversations.pinned.

Additive and idempotent; existing rows get pinned = FALSE and deleted_at = NULL
(visible, unpinned - current behavior preserved).

Revision ID: 0035_conversation_state
Revises: 0034_task_collab
"""
from __future__ import annotations

from alembic import op

revision = "0035_conversation_state"
down_revision = "0034_task_collab"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE conversations ADD COLUMN IF NOT EXISTS pinned BOOLEAN NOT NULL DEFAULT FALSE;")
    op.execute("ALTER TABLE conversations ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMPTZ;")


def downgrade() -> None:
    # Additive and harmless; keep the columns on rollback, like 0011 and 0033.
    pass
