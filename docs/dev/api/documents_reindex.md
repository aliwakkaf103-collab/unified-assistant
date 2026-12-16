# Document re-index — `apps/api/app/documents_reindex.py`

Scope: what the re-index module does, its route, what calls it, what it
reads and writes, and which tests cover it. Describes only what the code
does today, at task base commit `9f75c92`, verified against current main
`8e3e5e4c94d3e37ae9bada51e2bb41c3cce29d25` (read from the repo, no live run
was performed; nothing here is a claim about tested behaviour).

Related pages: `docs/dev/FLOW_DOCUMENT_UPLOAD.md` (how documents get their
first index), `docs/dev/worker/documents.md` (worker-side document
processing).

## What it does

`documents_reindex.py` (P23) re-indexes one document from its stored
chunks. The original upload bytes are not stored, so a re-index re-embeds
the chunk text already saved in the database — same text, same order —
with the embedding provider that is current now. Use it after the
embedding model or key changed, or when a document shows `failed` but
still has chunks. The module docstring states this; the code does it in
`reindex_document`.

The document stays searchable while the run executes: its status flips
to `processing` only for the compare-and-swap claim inside
`reindex_document`, and a failed run restores the previous status and
keeps the old vectors. A run is bounded to `MAX_CHUNKS = 500` chunks.

## Route and entry points

- `register_document_reindex(app)` registers one route:
  `POST /api/v1/documents/{document_id}/reindex` (tag `Documents`,
  summary "Re-index a document from its stored chunks").
- `register_document_reindex` is called by `register_wave8` in
  `apps/api/app/wave8_routes.py`, which `main.py` calls as
  `register_wave8(app)`. The module is not imported by `main.py`
  directly.
- The handler is `reindex_document(request, document_id, ctx)`, guarded
  by `Depends(require_perm("document:write"))` — the caller needs the
  `document:write` permission in its tenant.

## What calls it

- Web UI: `reindex(id)` in `apps/web/src/wave8/DocsReindex.tsx` posts
  to `` `/documents/${id}/reindex` `` via `apiFetch` and reloads the
  document list afterwards. `DocsReindex` renders one re-index button
  per document on the documents screen.
- Any HTTP client holding a token with `document:write` can call the
  route directly. Nothing else in the API or worker calls
  `reindex_document`; it is only reachable through the route above.

## What `reindex_document` does, step by step

1. `require_uuid(document_id, "document_id")` rejects a non-UUID id
   (400).
2. Opens `db_session(tenant_id=ctx.tenant_id)` and reads the
   `documents` row (`id, status, updated_at`) for this tenant where
   `status != 'deleted'`. No row — including a document belonging to
   another tenant — raises `ApiError(404, "NOT_FOUND", ...)`.
3. If the previous status is `processing`, `_as_utc` parses
   `updated_at`; a fresh `processing` row (updated less than
   `STALE_PROCESSING`, 10 minutes, ago) raises `ApiError(409,
   "CONFLICT", "This document is already being processed")`. A stale
   `processing` row (older than 10 minutes, e.g. a crashed run) is
   allowed through.
4. Reads `document_chunks` (`id, content`) for this tenant and
   document, `ORDER BY chunk_index`, `LIMIT MAX_CHUNKS + 1`. No chunks
   raises 409 ("no stored chunks to re-index; upload it again"); more
   than 500 chunks raises `ApiError(413, "PAYLOAD_TOO_LARGE", ...)`.
5. Claims the document: `UPDATE documents SET status = 'processing',
   progress_pct = 10, ... WHERE ... AND status = ?` with the previously
   read status. If the update touches anything other than exactly one
   row, it raises 409 ("changed while starting the re-index").
6. Embeds outside the DB session (a network call): `_embed_all(
   get_embedding_provider(), [text for _, text in rows])`.
   `_embed_all` uses the provider's `embed_texts` batch call when it
   exists, otherwise calls `provider.embed_text` per chunk, and raises
   `RuntimeError("embedding count mismatch")` if the counts differ.
   An empty vector (`not list(r.vector)`) also raises `RuntimeError`.
7. On any embedding failure, `reindex_document` restores the previous
   status — the old status if it was `indexed`, `failed` or `pending`,
   otherwise `failed` — and raises `ApiError(502, "UPSTREAM_ERROR",
   "Embedding failed; the previous index was kept")`. The old chunk
   vectors are untouched, so the previous index is kept.
8. On success, inside a new `db_session`, for each chunk it runs
   `UPDATE document_chunks SET embedding = ?, embedding_model = ?,
   embedding_dim = ? WHERE id = ? AND tenant_id = ?`, then `UPDATE
   documents SET status = 'indexed', progress_pct = 100, error_detail
   = NULL, ...`, then `record_audit_event(...)` with action
   `"document.reindexed"`, `resource_type="document"`, `outcome=
   "success"` and metadata `{"chunks": len(rows), "previous_status":
   previous}`.
9. Returns `ok_response(request, {"id": document_id, "status":
   "indexed", "progress_pct": 100, "chunks_count": len(rows),
   "previous_status": previous})`.

## Reads and writes

Reads:

- `documents` — one row (`id, status, updated_at`), tenant-scoped,
  excluding `deleted` (`reindex_document`).
- `document_chunks` — `id, content`, tenant-scoped, ordered by
  `chunk_index` (`reindex_document`).
- Embedding provider — `get_embedding_provider()` from
  `providers.embeddings`, used by `_embed_all` via `embed_texts` or
  `embed_text`.

Writes:

- `documents` — claim (`status='processing'`, `progress_pct=10`),
  restore on failure (previous status or `failed`), final
  (`status='indexed'`, `progress_pct=100`, `error_detail=NULL`)
  (`reindex_document`).
- `document_chunks` — new `embedding`, `embedding_model`,
  `embedding_dim` per chunk (`reindex_document`).
- `audit_events` — one `document.reindexed` row via `record_audit_event`
  from `app.helpers` (`reindex_document`).

It reads no files and no object storage: the original upload bytes are
not stored, and only the stored chunk text is re-embedded. All SQL is
tenant-scoped through `db_session(tenant_id=ctx.tenant_id)` from
`app.db` and the `TenantContext` from `app.deps`.

Helpers in this module: `_as_utc` (parses a stored timestamp into an
aware UTC datetime, `None` when unparseable) and `_embed_all` (batch or
per-chunk embedding with a count check).

## Tests

Covered by `tests/unit/test_wave8_api.py`, class `TestWave8Api`
(three tests, all in the P23 section; the file imports the real app
from `app.main` and drives it with `TestClient` against a temporary
SQLite database):

- `test_reindex_reembeds_and_audits` — uploads a document, posts to
  `/documents/{doc}/reindex`, expects 200 with `status="indexed"`,
  `progress_pct=100`, `previous_status="indexed"` and at least 2
  chunks, and asserts exactly one `audit_events` row with action
  `document.reindexed` for the document.
- `test_reindex_failure_keeps_status_and_other_tenant_is_404` — patches
  `app.documents_reindex.get_embedding_provider` to raise, expects
  502, asserts the provider error text is not leaked in the response,
  the document status stays `indexed`, another tenant gets 404, and a
  non-UUID id gets 400.
- `test_reindex_busy_and_no_chunks` — a freshly `processing` document
  gets 409; the same document with a stale `updated_at` re-indexes
  successfully with `previous_status="processing"`; after deleting its
  chunks it gets 409.

No test file is named after this module, and no other test file names
it: the document-related tests `test_documents_api_b6.py`,
`test_documents_and_embeddings_p3.py`, `test_document_upload_cap.py`
and `test_document_tags_p22.py` contain no mention of `reindex`. The
tests were read, not run, for this page — no claim is made here that
they pass.
