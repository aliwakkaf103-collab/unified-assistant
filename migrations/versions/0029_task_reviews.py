"""Reviewer step (op 10): one row per review of a child task. Additive only.

Revision ID: 0029_task_reviews
Revises: 0028_document_tags
"""
from __future__ import annotations

from alembic import op

revision = "0029_task_reviews"
down_revision = "0028_document_tags"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS task_reviews (
            id UUID PRIMARY KEY,
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            task_id UUID NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
            parent_task_id UUID NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
            attempt INTEGER NOT NULL,
            score INTEGER NOT NULL CHECK (score BETWEEN 0 AND 100),
            verdict TEXT NOT NULL CHECK (verdict IN ('pass', 'fail')),
            reasons TEXT NOT NULL DEFAULT '[]',
            heuristic BOOLEAN NOT NULL DEFAULT FALSE,
            retried BOOLEAN NOT NULL DEFAULT FALSE,
            final_state TEXT NOT NULL CHECK (final_state IN ('passed', 'retry_queued', 'review_failed')),
            result_excerpt TEXT NOT NULL DEFAULT '',
            created_by UUID NOT NULL REFERENCES users(id),
            created_at TIMESTAMPTZ NOT NULL,
            UNIQUE (task_id, attempt)
        );
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS idx_task_reviews_task ON task_reviews (tenant_id, task_id, attempt);")
    op.execute("GRANT SELECT, INSERT ON task_reviews TO ai_app_user;")
    op.execute(
        """
        ALTER TABLE task_reviews ENABLE ROW LEVEL SECURITY;
        ALTER TABLE task_reviews FORCE ROW LEVEL SECURITY;
        DROP POLICY IF EXISTS tenant_isolation ON task_reviews;
        CREATE POLICY tenant_isolation ON task_reviews
            USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS task_reviews;")
