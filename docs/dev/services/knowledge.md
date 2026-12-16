# knowledge service

Developer page for `apps/api/app/services/knowledge.py` — the hybrid
semantic + keyword search over indexed documents and active memories.
Base commit: `35575ad`. Every claim below names the function it comes
from; nothing here was run, only read.

## What it does

`knowledge.py` answers one question: given a query string, which
document chunks and which memories are relevant, and how relevant is
each? It never writes to the database — it only reads (`SELECT`) and
returns ranked result dicts. It has two public entry points:

- `hybrid_knowledge_search` — documents + memories, used by the
  search API and by chat grounding.
- `recall_memories` — memories only, used to ground chat replies in
  owner-approved facts.

Both embed the query through the embedding provider
(`get_embedding_provider`, `providers.embeddings`) and score each row
as a mix of vector similarity (`cosine_similarity`) and keyword hits.
Rows with neither a keyword hit nor a vector score above `0.15` are
dropped, unless the query is empty (empty query returns everything
that matches the filters).

## Entry points

### `hybrid_knowledge_search(conn, *, tenant_id, query, project_id=None, document_id=None, category=None, owner_user_id=None, limit=20, embedding_provider=None)`

Searches two sources and merges the results, sorted by `score`
descending, truncated to `limit`:

1. **Document chunks** — `document_chunks` joined to `documents`
   (`d.status = 'indexed'`, deleted documents excluded). Optional
   filters: `project_id`, `document_id`, `owner_user_id`. Scoring:
   `round(0.65 * vec_score + 0.35 * kw_score, 4)`. Each hit carries
   `source_type="document_chunk"`, `document_id`, `filename`,
   `page_number`, `section_title`, a 320-character `snippet`, and
   `"untrusted_content": True` — document text is treated as
   untrusted content.
2. **Active memories** — `memory_items` with `status = 'active'` only
   (deleted / rejected / superseded are never returned). Skipped
   entirely when `document_id` is given. Optional filters:
   `project_id`, `category`, `owner_user_id` (matches the owner or
   `NULL` owner). Scoring: `round(0.6 * vec_score + 0.4 * kw_score, 4)`.
   Each hit carries `source_type="memory"`, `subject`, `category`,
   `source`, `confidence`, a 320-character `snippet`, and `score`.

Keyword score is the fraction of query terms found in the row's
content (memories also match against `subject`). Vector score is
`max(0.0, cosine_similarity(q_vec, vec))`; embeddings stored as JSON
strings are parsed with `parse_json_field` (`app.helpers`).

### `recall_memories(conn, *, tenant_id, query, limit=5, embedding_provider=None)`

Memory-only hybrid recall: the owner-approved facts A30 grounds its
chat replies in. Same memory scoring as above (`0.6` vector +
`0.4` keyword, minimum vector similarity `0.15`), but it never
touches document chunks, so nothing unapproved or untrusted reaches
the chat system prompt. Two extra rules:

- Expired memories are skipped: a row whose `expires_at` is past
  (`is_past`, `app.helpers`) never grounds a reply, even before a
  retention sweep.
- Pinned items are always in context: `load_pinned`
  (`app.memory_pins`) results are prepended ahead of the recalled
  ones, without duplicates.

## Row selection: `_fetch_rows` and the ANN candidate path

`_fetch_rows(conn, sql, params, *, q_vec, q_terms, vec_col, text_exprs, order_col)`
decides which rows get scored. By default it runs the full scan
(`conn.execute(sql, params).fetchall()`). Above a size threshold it
switches to a candidate path, because scoring every chunk in Python
needs about 40 KB of RAM per 1536-d chunk and does not fit Render
Free (512 MB) past roughly 10k chunks (comment at the top of the
module):

- Full scan unless **all** of: dialect is `postgresql`, the query
  vector is 1536-d (`EMBEDDING_COLUMN_DIM = 1536`), and the row count
  exceeds `FULL_SCAN_MAX_ROWS`.
- `FULL_SCAN_MAX_ROWS` defaults to `2000` (env
  `KNOWLEDGE_FULL_SCAN_MAX`); `ANN_CANDIDATES` defaults to `200`
  (env `KNOWLEDGE_ANN_CANDIDATES`).
- Candidate path: the nearest `ANN_CANDIDATES` vectors via pgvector
  HNSW (`<=> ?::vector`), plus up to `ANN_CANDIDATES` rows matching
  any of the first 8 query terms (`LOWER(...) LIKE ? ESCAPE '\'`,
  terms escaped by `_like_escape`). Results are deduplicated by `id`.
- The candidate attempt runs inside `SAVEPOINT knowledge_ann`; on
  any failure (pgvector missing, column not `vector(1536)`) it rolls
  back to the savepoint and behaves exactly as before — the full scan.
  The savepoint also keeps the transaction (and its tenant/role
  settings) alive after the failed statement.

At or below the threshold the original full scan runs unchanged, so
small tenants see identical results.

## Callers

`apps/api/app/main.py` imports both functions at line 144
(`from app.services.knowledge import hybrid_knowledge_search, recall_memories`).
No other caller was found in the files read for this page.

- `GET /api/v1/knowledge/search` — `search_knowledge` in `main.py`
  (requires the `memory:read` permission). Passes `query`,
  `project_id`, `document_id`, `category`, and `limit` (default 20,
  `1..100`) straight through to `hybrid_knowledge_search` and
  returns `{"items": items, "next_cursor": None}`.
- Chat reply grounding — `_generate_chat_reply` in `main.py`
  (line 3176) calls `recall_memories(conn, tenant_id=..., query=latest_user_message, limit=5)`
  and `hybrid_knowledge_search(conn, tenant_id=..., query=latest_user_message, limit=6)`,
  keeping only the top 2 `document_chunk` hits. Both calls are wrapped
  in `try/except` so a recall or grounding failure never breaks chat
  (failures fall back to empty lists). The recalled memories are
  formatted as facts into the system prompt; the document hits are
  listed as grounding sources.

## What it reads and writes

Reads:

- `document_chunks` joined to `documents` — chunk content, embedding,
  `page_number`, `section_title`, `filename`, `project_id`,
  `created_at` (`hybrid_knowledge_search`).
- `memory_items` — `subject`, `memory_type`, `category`, `content`,
  `source`, `confidence`, `embedding`, `created_at`, `expires_at`
  (`hybrid_knowledge_search`, `recall_memories`).
- Pinned memories via `load_pinned` (`app.memory_pins`)
  (`recall_memories`).
- The embedding provider (`get_embedding_provider`,
  `providers.embeddings`) for the query vector.

Writes: none. The module contains no `INSERT`, `UPDATE`, or `DELETE`;
it only reads rows and returns ranked dicts. (The `SAVEPOINT` /
`RELEASE SAVEPOINT` / `ROLLBACK TO SAVEPOINT` statements in
`_fetch_rows` are transaction control for the candidate path, not
data writes.)

Tenant isolation is by `tenant_id = ?` in every query; the module
itself does not enforce roles — callers do (the search endpoint
requires `memory:read`).

## Tests that cover it

Tests were read, never run; no test result is claimed here.

- `tests/integration/test_knowledge_ann_equivalence.py` —
  `test_candidate_path_finds_same_top_results_as_full_scan` calls
  `k.hybrid_knowledge_search` against live Postgres and compares the
  ANN candidate path with the full scan. Skipped unless
  `TEST_POSTGRES_URL` is set.
- `tests/integration/test_pgvector_hybrid_p3.py` —
  `test_pgvector_hnsw_and_tsv_indexes_exist` checks the
  `idx_doc_chunks_hnsw`, `idx_doc_chunks_tsv`, and
  `idx_memory_items_hnsw` indexes exist on `document_chunks` /
  `memory_items`. It does not call the module's functions. Skipped
  unless `TEST_POSTGRES_URL` is set.
- `tests/unit/test_documents_and_embeddings_p3.py` —
  `test_04_upload_hybrid_search_and_cascade_delete` exercises
  `hybrid_knowledge_search` end to end through
  `GET /api/v1/knowledge/search`: it uploads a document, asserts the
  search finds it with `untrusted_content=True`, deletes the
  document, and asserts the search no longer returns it.

No test file found by name in `tests/unit` or `tests/integration`
names `recall_memories` directly; chat-reply tests exercise the chat
path that calls it (see Review notes).
