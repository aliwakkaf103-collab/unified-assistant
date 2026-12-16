"""S24: orphan verification for document deletes.

Embeddings live on document_chunks rows, and tags on document_tags. Deleting a
document must leave none of either behind. orphan_counts() is the reusable
check: it reports derived rows whose document is gone or already soft-deleted,
so tests (and any future admin sweep) can assert zero orphans.
"""
from __future__ import annotations

from typing import Any


def orphan_counts(conn: Any, tenant_id: str, document_id: str | None = None) -> dict[str, int]:
    """Count derived rows (chunks, tags) whose document is missing or soft-deleted."""
    scope = " AND d2.id = ?" if document_id else ""
    params: list[Any] = [tenant_id] + ([document_id] if document_id else [])
    chunks = conn.execute(
        "SELECT COUNT(*) AS n FROM document_chunks c WHERE c.tenant_id = ? AND ("  # nosec B608 - only fixed fragments, placeholders or schema identifiers are interpolated; all values are bound parameters
        "  NOT EXISTS (SELECT 1 FROM documents d WHERE d.id = c.document_id)"
        + (" OR EXISTS (SELECT 1 FROM documents d2 WHERE d2.id = c.document_id AND d2.status = 'deleted'" + scope + ")" if document_id else  # nosec B608 - only fixed fragments, placeholders or schema identifiers are interpolated; all values are bound parameters
           " OR EXISTS (SELECT 1 FROM documents d2 WHERE d2.id = c.document_id AND d2.status = 'deleted')")
        + ")",
        params,
    ).fetchone()
    tags = conn.execute(
        "SELECT COUNT(*) AS n FROM document_tags t WHERE t.tenant_id = ? AND ("  # nosec B608 - only fixed fragments, placeholders or schema identifiers are interpolated; all values are bound parameters
        "  NOT EXISTS (SELECT 1 FROM documents d WHERE d.id = t.document_id)"
        + (" OR EXISTS (SELECT 1 FROM documents d2 WHERE d2.id = t.document_id AND d2.status = 'deleted'" + scope + ")" if document_id else  # nosec B608 - only fixed fragments, placeholders or schema identifiers are interpolated; all values are bound parameters
           " OR EXISTS (SELECT 1 FROM documents d2 WHERE d2.id = t.document_id AND d2.status = 'deleted')")
        + ")",
        params,
    ).fetchone()
    return {"orphan_chunks": int(chunks["n"]), "orphan_tags": int(tags["n"])}
