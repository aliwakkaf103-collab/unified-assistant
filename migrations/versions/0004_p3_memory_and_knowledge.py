"""Add pgvector HNSW/GIN indexes, document progress/pages, and memory classification/conflict columns

Revision ID: 0004_p3_memory_and_knowledge
Revises: 0003_p2_orchestration_locks
Create Date: 2026-11-23
"""
from alembic import op

revision = "0004_p3_memory_and_knowledge"
down_revision = "0003_p2_orchestration_locks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE documents
            ADD COLUMN IF NOT EXISTS progress_pct INTEGER NOT NULL DEFAULT 0 CHECK (progress_pct BETWEEN 0 AND 100),
            ADD COLUMN IF NOT EXISTS page_count INTEGER NOT NULL DEFAULT 0 CHECK (page_count >= 0),
            ADD COLUMN IF NOT EXISTS error_detail JSONB,
            ADD COLUMN IF NOT EXISTS retention_until TIMESTAMPTZ;

        ALTER TABLE document_chunks
            ADD COLUMN IF NOT EXISTS page_number INTEGER,
            ADD COLUMN IF NOT EXISTS section_title TEXT,
            ADD COLUMN IF NOT EXISTS embedding_model TEXT NOT NULL DEFAULT '',
            ADD COLUMN IF NOT EXISTS embedding_dim INTEGER NOT NULL DEFAULT 1536,
            ADD COLUMN IF NOT EXISTS tsv TSVECTOR GENERATED ALWAYS AS (to_tsvector('simple', content)) STORED;

        ALTER TABLE memory_items
            ADD COLUMN IF NOT EXISTS owner_user_id UUID REFERENCES users(id) ON DELETE RESTRICT,
            ADD COLUMN IF NOT EXISTS category TEXT NOT NULL DEFAULT 'fact' CHECK (category IN ('preference', 'fact', 'project_context', 'instruction', 'reference')),
            ADD COLUMN IF NOT EXISTS embedding vector(1536),
            ADD COLUMN IF NOT EXISTS embedding_model TEXT NOT NULL DEFAULT '',
            ADD COLUMN IF NOT EXISTS conflict_with_id UUID REFERENCES memory_items(id) ON DELETE SET NULL;

        CREATE INDEX IF NOT EXISTS idx_doc_chunks_tsv ON document_chunks USING GIN (tsv);
        CREATE INDEX IF NOT EXISTS idx_doc_chunks_hnsw ON document_chunks USING hnsw (embedding vector_cosine_ops);
        CREATE INDEX IF NOT EXISTS idx_memory_items_hnsw ON memory_items USING hnsw (embedding vector_cosine_ops);
        CREATE INDEX IF NOT EXISTS idx_memory_owner_cat ON memory_items (tenant_id, owner_user_id, category, status);
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP INDEX IF EXISTS idx_memory_owner_cat;
        DROP INDEX IF EXISTS idx_memory_items_hnsw;
        DROP INDEX IF EXISTS idx_doc_chunks_hnsw;
        DROP INDEX IF EXISTS idx_doc_chunks_tsv;
        ALTER TABLE memory_items
            DROP COLUMN IF EXISTS conflict_with_id,
            DROP COLUMN IF EXISTS embedding_model,
            DROP COLUMN IF EXISTS embedding,
            DROP COLUMN IF EXISTS category,
            DROP COLUMN IF EXISTS owner_user_id;
        ALTER TABLE document_chunks
            DROP COLUMN IF EXISTS tsv,
            DROP COLUMN IF EXISTS embedding_dim,
            DROP COLUMN IF EXISTS embedding_model,
            DROP COLUMN IF EXISTS section_title,
            DROP COLUMN IF EXISTS page_number;
        ALTER TABLE documents
            DROP COLUMN IF EXISTS retention_until,
            DROP COLUMN IF EXISTS error_detail,
            DROP COLUMN IF EXISTS page_count,
            DROP COLUMN IF EXISTS progress_pct;
        """
    )
