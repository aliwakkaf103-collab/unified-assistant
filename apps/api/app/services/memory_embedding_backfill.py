"""E05 Embedding backfill job: embed active memory rows that have no vector (or a stale model)."""

from __future__ import annotations

import json
from typing import Any

from app.db import DBConnection
from app.helpers import utc_now
from providers.embeddings import EmbeddingProvider, get_embedding_provider


def backfill_embeddings(
    conn: DBConnection,
    *,
    tenant_id: str,
    provider: EmbeddingProvider | None = None,
    model_name: str = "",
    batch_limit: int = 50,
) -> dict[str, Any]:
    provider = provider or get_embedding_provider()
    if conn.dialect == "postgresql":
        # vector columns cannot be compared to '' / '[]' text on PG.
        missing = "embedding IS NULL"
    else:
        missing = "(embedding IS NULL OR embedding = '' OR embedding = '[]')"
    rows = conn.execute(
        f"""
        SELECT id, content, embedding, embedding_model FROM memory_items
        WHERE tenant_id = ? AND status IN ('active', 'candidate')
          AND ({missing}
               OR (? != '' AND embedding_model != ?))
        ORDER BY created_at LIMIT ?
        """,  # nosec B608 - `missing` is one of two fixed literals above; values stay bound
        (tenant_id, model_name, model_name, int(batch_limit)),
    ).fetchall()
    done, failed = 0, []
    for r in rows:
        try:
            res = provider.embed_text(str(r["content"]))
            vec = list(res.vector)
            if not vec:
                raise ValueError("empty vector")
        except Exception as exc:  # one bad row must not stop the batch
            failed.append({"id": r["id"], "error": type(exc).__name__})
            continue
        conn.execute(
            "UPDATE memory_items SET embedding = ?, embedding_model = ?, updated_at = ? WHERE id = ? AND tenant_id = ?",
            (json.dumps(vec), model_name or getattr(res, "model", "") or "", utc_now(), r["id"], tenant_id),
        )
        done += 1
    return {"scanned": len(rows), "embedded": done, "failed": failed}
