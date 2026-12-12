"""Drop two indexes that duplicate a UNIQUE constraint index (same columns, same order).

messages (tenant_id, conversation_id, sequence_no) and idempotency_records (tenant_id,
idempotency_key) already have a UNIQUE index from the table definition. The extra plain
indexes only add write cost and storage (Neon Free has 1 GB per project).

Revision ID: 0038_drop_duplicate_indexes
Revises: 0037_agent_registry_m7
"""
from __future__ import annotations

from alembic import op

revision = "0038_drop_duplicate_indexes"
down_revision = "0037_agent_registry_m7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DROP INDEX IF EXISTS idx_messages_tenant_conv_seq;")
    op.execute("DROP INDEX IF EXISTS idx_idempotency_tenant_key;")


def downgrade() -> None:
    op.execute("CREATE INDEX IF NOT EXISTS idx_messages_tenant_conv_seq ON messages (tenant_id, conversation_id, sequence_no);")
    op.execute("CREATE INDEX IF NOT EXISTS idx_idempotency_tenant_key ON idempotency_records (tenant_id, idempotency_key);")
