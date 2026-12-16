from __future__ import annotations

from app.envutil import env_int
import json
import os
from typing import Any

from app.db import DBConnection
from app.helpers import is_past, iso_ts, parse_json_field
from providers.embeddings import EmbeddingProvider, cosine_similarity, get_embedding_provider


# Large tenants: scoring every chunk in Python needs about 40 KB of RAM per 1536-d chunk (measured), which
# does not fit Render Free (512 MB) past roughly 10k chunks. Above this many eligible rows, score only
# candidates: the nearest vectors (pgvector HNSW) plus rows containing a query term. At or below it the
# original full scan runs unchanged, so small tenants see identical results.
FULL_SCAN_MAX_ROWS = env_int("KNOWLEDGE_FULL_SCAN_MAX", 2000)
ANN_CANDIDATES = env_int("KNOWLEDGE_ANN_CANDIDATES", 200)
EMBEDDING_COLUMN_DIM = 1536


def _like_escape(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _fetch_rows(
    conn: DBConnection,
    sql: str,
    params: list[Any],
    *,
    q_vec: list[float],
    q_terms: list[str],
    vec_col: str,
    text_exprs: list[str],
    order_col: str,
) -> list[Any]:
    """Rows to score. Full scan unless PostgreSQL, a 1536-d query vector and more than FULL_SCAN_MAX_ROWS rows."""
    dialect = getattr(conn, "dialect", "sqlite")
    if dialect != "postgresql" or len(q_vec) != EMBEDDING_COLUMN_DIM or FULL_SCAN_MAX_ROWS <= 0:
        return conn.execute(sql, params).fetchall()
    conn.execute("SAVEPOINT knowledge_ann")
    try:
        n = conn.execute(f"SELECT COUNT(*) AS n FROM ({sql} LIMIT {FULL_SCAN_MAX_ROWS + 1}) x", params).fetchone()["n"]  # nosec B608 - only fixed fragments, placeholders or schema identifiers are interpolated; all values are bound parameters
        if n <= FULL_SCAN_MAX_ROWS:
            conn.execute("RELEASE SAVEPOINT knowledge_ann")
            return conn.execute(sql, params).fetchall()
        vec = "[" + ",".join(repr(float(x)) for x in q_vec) + "]"
        rows = list(
            conn.execute(
                f"{sql} AND {vec_col} IS NOT NULL ORDER BY {vec_col} <=> ?::vector LIMIT {ANN_CANDIDATES}", [*params, vec]
            ).fetchall()
        )
        terms = [t for t in q_terms if t][:8]
        if terms:
            cond = " OR ".join(f"LOWER({e}) LIKE ? ESCAPE '\\'" for e in text_exprs for _ in terms)
            like = [f"%{_like_escape(t)}%" for _ in text_exprs for t in terms]
            rows += conn.execute(
                f"{sql} AND ({cond}) ORDER BY {order_col} DESC LIMIT {ANN_CANDIDATES}", [*params, *like]
            ).fetchall()
        seen: set[str] = set()
        out = []
        for r in rows:
            k = str(r["id"])
            if k not in seen:
                seen.add(k)
                out.append(r)
        conn.execute("RELEASE SAVEPOINT knowledge_ann")
        return out
    except Exception:
        # pgvector missing or the column is not vector(1536): behave exactly as before.
        # A savepoint keeps the transaction (and its tenant/role settings) alive after the failed statement.
        conn.execute("ROLLBACK TO SAVEPOINT knowledge_ann")
        return conn.execute(sql, params).fetchall()


def hybrid_knowledge_search(
    conn: DBConnection,
    *,
    tenant_id: str,
    query: str,
    project_id: str | None = None,
    document_id: str | None = None,
    category: str | None = None,
    owner_user_id: str | None = None,
    limit: int = 20,
    embedding_provider: EmbeddingProvider | None = None,
) -> list[dict[str, Any]]:
    """Hybrid semantic (vector) + keyword search across documents and active memories."""
    provider = embedding_provider or get_embedding_provider()
    q_vec = provider.embed_text(query).vector if query.strip() else []
    q_terms = [t.lower() for t in query.split() if t.strip()]

    results: list[dict[str, Any]] = []

    # 1. Search indexed document chunks (exclude deleted documents)
    doc_sql = """
        SELECT dc.id, dc.document_id, dc.chunk_index, dc.content, dc.embedding, dc.page_number, dc.section_title,
               d.filename, d.project_id, d.created_at
        FROM document_chunks dc
        JOIN documents d ON d.id = dc.document_id
        WHERE dc.tenant_id = ? AND d.status = 'indexed'
    """
    doc_params: list[Any] = [tenant_id]
    if project_id:
        doc_sql += " AND d.project_id = ?"
        doc_params.append(project_id)
    if document_id:
        doc_sql += " AND dc.document_id = ?"
        doc_params.append(document_id)
    if owner_user_id:
        doc_sql += " AND d.owner_id = ?"
        doc_params.append(owner_user_id)

    for row in _fetch_rows(conn, doc_sql, doc_params, q_vec=q_vec, q_terms=q_terms, vec_col="dc.embedding", text_exprs=["dc.content"], order_col="d.created_at"):
        content = str(row["content"])
        kw_hits = sum(1 for t in q_terms if t in content.lower())
        kw_score = (kw_hits / len(q_terms)) if q_terms else 0.0

        emb_raw = row["embedding"]
        vec = parse_json_field(emb_raw, default=[]) if isinstance(emb_raw, str) else (list(emb_raw) if emb_raw else [])
        vec_score = max(0.0, cosine_similarity(q_vec, vec)) if q_vec and vec else 0.0

        score = round(0.65 * vec_score + 0.35 * kw_score, 4)
        if not query.strip() or kw_hits > 0 or vec_score > 0.15:
            results.append(
                {
                    "source_type": "document_chunk",
                    "id": str(row["id"]),
                    "document_id": str(row["document_id"]),
                    "filename": row["filename"],
                    "page_number": row["page_number"],
                    "section_title": row["section_title"],
                    "snippet": content[:320],
                    "score": score,
                    "untrusted_content": True,
                    "created_at": iso_ts(row["created_at"]),
                }
            )

    # 2. Search active memories (never return deleted/rejected/superseded)
    if not document_id:
        mem_sql = """
            SELECT id, project_id, owner_user_id, subject, memory_type, category, content, source, confidence, embedding, created_at
            FROM memory_items
            WHERE tenant_id = ? AND status = 'active'
        """
        mem_params: list[Any] = [tenant_id]
        if project_id:
            mem_sql += " AND project_id = ?"
            mem_params.append(project_id)
        if category:
            mem_sql += " AND category = ?"
            mem_params.append(category)
        if owner_user_id:
            mem_sql += " AND (owner_user_id = ? OR owner_user_id IS NULL)"
            mem_params.append(owner_user_id)

        for row in _fetch_rows(conn, mem_sql, mem_params, q_vec=q_vec, q_terms=q_terms, vec_col="embedding", text_exprs=["content", "subject"], order_col="created_at"):
            content = str(row["content"])
            kw_hits = sum(1 for t in q_terms if t in content.lower() or t in str(row["subject"]).lower())
            kw_score = (kw_hits / len(q_terms)) if q_terms else 0.0

            emb_raw = row["embedding"]
            vec = parse_json_field(emb_raw, default=[]) if isinstance(emb_raw, str) else (list(emb_raw) if emb_raw else [])
            vec_score = max(0.0, cosine_similarity(q_vec, vec)) if q_vec and vec else 0.0

            score = round(0.6 * vec_score + 0.4 * kw_score, 4)
            if not query.strip() or kw_hits > 0 or vec_score > 0.15:
                results.append(
                    {
                        "source_type": "memory",
                        "id": str(row["id"]),
                        "subject": row["subject"],
                        "category": row["category"],
                        "source": row["source"],
                        "confidence": float(row["confidence"]),
                        "snippet": content[:320],
                        "score": score,
                        "created_at": iso_ts(row["created_at"]),
                    }
                )

    results.sort(key=lambda r: r["score"], reverse=True)
    return results[:limit]


def recall_memories(
    conn: DBConnection,
    *,
    tenant_id: str,
    query: str,
    limit: int = 5,
    embedding_provider: EmbeddingProvider | None = None,
) -> list[dict[str, Any]]:
    """Memory-only hybrid recall: the owner-approved facts A30 grounds its chat replies in.

    Same scoring as hybrid_knowledge_search's memory section (0.6 vector + 0.4
    keyword, min vector similarity 0.15), but never touches document chunks:
    only status='active' memory items are eligible, so nothing unapproved or
    untrusted reaches the chat system prompt.
    """
    provider = embedding_provider or get_embedding_provider()
    q_vec = provider.embed_text(query).vector if query.strip() else []
    q_terms = [t.lower() for t in query.split() if t.strip()]

    rows = _fetch_rows(
        conn,
        """
        SELECT id, subject, memory_type, category, content, confidence, embedding, expires_at
        FROM memory_items
        WHERE tenant_id = ? AND status = 'active'
        """,
        [tenant_id],
        q_vec=q_vec,
        q_terms=q_terms,
        vec_col="embedding",
        text_exprs=["content", "subject"],
        order_col="created_at",
    )

    results: list[dict[str, Any]] = []
    for row in rows:
        if row["expires_at"] and is_past(row["expires_at"]):
            continue  # P13: an expired memory never grounds a reply, even before a retention sweep
        content = str(row["content"])
        kw_hits = sum(1 for t in q_terms if t in content.lower() or t in str(row["subject"]).lower())
        kw_score = (kw_hits / len(q_terms)) if q_terms else 0.0

        emb_raw = row["embedding"]
        vec = parse_json_field(emb_raw, default=[]) if isinstance(emb_raw, str) else (list(emb_raw) if emb_raw else [])
        vec_score = max(0.0, cosine_similarity(q_vec, vec)) if q_vec and vec else 0.0

        score = round(0.6 * vec_score + 0.4 * kw_score, 4)
        if not query.strip() or kw_hits > 0 or vec_score > 0.15:
            results.append(
                {
                    "id": str(row["id"]),
                    "subject": row["subject"],
                    "category": row["category"],
                    "confidence": float(row["confidence"]),
                    "snippet": content[:320],
                    "score": score,
                }
            )

    results.sort(key=lambda r: r["score"], reverse=True)
    top = results[:limit]
    # P10: pinned items are always in context, ahead of the recalled ones, without duplicates.
    from app.memory_pins import load_pinned

    pinned = load_pinned(conn, tenant_id)
    pinned_ids = {p["id"] for p in pinned}
    return pinned + [r for r in top if r["id"] not in pinned_ids]
