# Document upload flow — from upload to searchable document

Scope: what happens when a user uploads a document in the A30 web app until
that document can be found by search. Describes only what the code does
today, at base commit `64bee44`. No live run was performed; nothing here is
a claim about tested behaviour.

Related pages: `docs/PERSONAL_KNOWLEDGE_FLOW.md` (personal knowledge),
`apps/api/app/documents_reindex.py` (re-indexing).

## Overview

```
Web UI (KnowledgeScreen)
  -> POST /api/v1/documents/upload   (JSON, base64 file body)
  -> upload_document                 (apps/api/app/main.py)
  -> validate + register row          (documents.status = 'pending')
  -> process_document_bytes           (apps/worker/worker/documents.py)
       extract -> chunk -> embed -> store chunks
  -> documents.status = 'indexed'
  -> GET /api/v1/knowledge/search    (hybrid_knowledge_search)
```

There is no background queue in this flow. Although the processing code
lives under `apps/worker/`, `upload_document` calls
`process_document_bytes` synchronously inside the HTTP request handler
(`apps/api/app/main.py:4825`). The upload request only returns once
extraction, embedding and chunk storage have finished or failed.

## Step by step

### 1. Web UI: pick a file — `apps/web/src/screens/KnowledgeScreen.tsx`

- `KnowledgeScreen` renders the Documents screen (lazy-loaded from
  `apps/web/src/App.tsx:36`, rendered at `App.tsx:553` with
  `projectId`, `documents` and `onReload={loadAll}`).
- The file input (`accept={ATTACH_ACCEPT}`) fires
  `handleFileUpload`, which calls `uploadFile(file)`.
- `uploadFile` pre-checks the file client-side before anything is sent:
  - `resolveDocMime(file)` (`apps/web/src/attachments/attachmentsApi.ts`)
    resolves the MIME type, falling back to the file extension when the
    browser reports an empty or generic type (`.md`, `.csv`).
  - `precheckFile(file, "document")` rejects empty files and files over
    20 MB (`MAX_DOC_BYTES = 20 * 1024 * 1024`).
  - Unsupported types and oversize/empty files show a localised error and
    are never sent.
- `uploadFile` then calls `uploadDocumentWithProgress(projectId, file, mime,
  onProgress)` (`apps/web/src/attachments/uploadWithProgress.ts`).
  It uses `XMLHttpRequest` (not `fetch`) so it can report real upload
  progress and be cancelled (`xhr.abort()` → `UploadCancelledError`).
- `fileToBase64(file)` (`attachmentsApi.ts`) reads the file and base64-encodes
  it. The request body is JSON, not multipart form data:

```json
{
  "project_id": "<project id>",
  "filename": "<original file name>",
  "mime_type": "<resolved MIME type>",
  "content_base64": "<base64 file bytes>"
}
```

- On success `uploadFile` calls `onReload()`, which reloads the document
  list from `GET /api/v1/documents` (`App.tsx:98`, `path: "/documents"`).
  The list shows each document's `filename`, `status` and `progress_pct`.
- The same screen's search box calls `runSearch`, which calls
  `GET /knowledge/search?query=...&project_id=...` (see step 8).
- Deleting a document calls `DELETE /documents/{document_id}` (see
  "Delete" below).

Accepted types (client `DOC_MIME_TYPES` in `attachmentsApi.ts`, mirrored
server-side): PDF, DOCX, XLSX, plain text, Markdown, CSV.

### 2. API: receive and decode — `upload_document`, `apps/api/app/main.py:4764`

- Route: `POST /api/v1/documents/upload`, status 201, permission
  `document:write` (`require_perm("document:write")`).
- Request body: `DocumentUploadRequest`
  (`packages/contracts/contracts/__init__.py:427`):
  - `project_id: str | None` (optional; see step 3)
  - `filename: str` (1–255 chars)
  - `mime_type: str` (1–128 chars)
  - `content_base64: str` (1–28,000,000 chars; the cap matches the 20 MB
    server limit after base64 inflation)
  - `chunk_size: int` (default 800, 100–4000)
  - `chunk_overlap: int` (default 150, 0–1000)
- `upload_document` base64-decodes `content_base64` with strict validation;
  invalid base64 → `400 VALIDATION_ERROR`.

### 3. API: validate, register, audit — `upload_document` (continued)

- `validate_uploaded_bytes(raw_bytes, mime_type, filename)`
  (`apps/worker/worker/documents.py`) runs first; any
  `DocumentSecurityError` → `400 VALIDATION_ERROR`. Checks:
  - non-empty, at most 20 MB (`MAX_FILE_BYTES`);
  - `mime_type` in `ALLOWED_MIME_TYPES` (the six types above);
  - no executable magic bytes (`MZ`, ELF, Mach-O, `#!` shebang);
  - no `<script` / `javascript:` in the first 512 bytes;
  - PDF must start with `%PDF-`; DOCX/XLSX must be a valid OOXML ZIP
    containing `word/document.xml` / `xl/` entries, with caps against zip
    bombs (max 5,000 entries, 64 MB per entry, 128 MB total decompressed);
  - text types must be valid UTF-8 with no NUL bytes, and must not start
    with a binary signature (PDF/ZIP/image/archive magic).
- `sanitize_upload_filename(body.filename)` strips path segments and
  control characters and caps the name at 255 chars (Unicode, e.g. Arabic
  filenames, is preserved).
- `storage_key` is built as
  `tenants/{tenant_id}/documents/{doc_id}/{filename}` and a SHA-256
  `checksum` of the bytes is computed.
- If `project_id` was supplied, it must name an `active` project owned by
  the same tenant, otherwise `404 NOT_FOUND`. This stops a document being
  anchored to another tenant's project.
- A row is inserted into `documents` with `status = 'pending'`,
  `progress_pct = 0`, plus `tenant_id`, `project_id`, `owner_id`,
  `filename`, `storage_key`, `mime_type`, `size_bytes`, `checksum`.
- An audit event `document.uploaded` is recorded (`record_audit_event`).
- Note: no object-store write was found in this path. The `storage_key`
  is recorded as a logical key only; the raw bytes are held in memory and
  processed synchronously in the next step. The original file bytes are
  not stored anywhere, which is why re-indexing (see below) works from
  stored chunks, not from the original file.

### 4. Processing: extract text — `process_document_bytes`, `apps/worker/worker/documents.py`

- `upload_document` calls `process_document_bytes(tenant_id, document_id,
  raw_bytes, mime_type, filename, chunk_size, chunk_overlap)` inline.
- It first marks the row `status = 'processing'`, `progress_pct = 10`.
- `extract_segments(raw_bytes, mime_type)` extracts text per format and
  returns segments (`ExtractedSegment`: `text`, `page_number`,
  `section_title`) plus a page count:
  - PDF: `pypdf.PdfReader`, one segment per non-empty page
    (`section_title = "Page {n}"`); max 500 pages (`MAX_PDF_PAGES`).
    A malformed PDF is a client error (`DocumentSecurityError` → 400).
  - DOCX: reads `word/document.xml` from the ZIP and joins paragraph
    text (`w:t` nodes) into one segment, `section_title = "Document Body"`.
  - XLSX: `openpyxl.load_workbook(read_only=True, data_only=True)`, one
    segment per sheet, rows joined as `value | value`; max 100,000 rows
    (`MAX_XLSX_ROWS`). If `openpyxl` is not installed, a single
    placeholder segment `"[XLSX extracted without openpyxl]"` is returned.
  - TXT / MD / CSV: UTF-8 decode; CSV rows are joined with `" | "`.
- `_enforce_text_cap` rejects extracted text over 2,000,000 chars
  (`MAX_TEXT_CHARS`).

### 5. Processing: chunk — `chunk_segments`, `apps/worker/worker/documents.py`

- `chunk_segments(segments, chunk_size=800, chunk_overlap=150)` slices
  each segment into overlapping character windows (step = 650 chars).
- Every chunk carries `page_number`, `section_title` and
  `untrusted_content: True` — document text is treated as untrusted
  content so it cannot inject instructions into prompts.

### 6. Processing: embed — `providers/embeddings.py`

- `process_document_bytes` picks the provider with
  `get_embedding_provider()` unless one was injected:
  - `EMBEDDING_PROVIDER=openai` → `OpenAIEmbeddingProvider`
    (`text-embedding-3-small`, 1536 dims, `embed_text` per chunk).
  - `EMBEDDING_PROVIDER=gemini` → `GeminiEmbeddingProvider`
    (`gemini-embedding-001`, 1536 dims). It implements `embed_texts`,
    which calls `batchEmbedContents` with up to 100 texts per request,
    so a whole document costs a few requests instead of one per chunk.
  - Anything else in development → `DeterministicDevEmbeddingProvider`
    (local hash-based vectors, 64 dims, dev/test only).
  - In `production` or `staging`, a real provider is mandatory; otherwise
    `get_embedding_provider` raises.
- Embedding runs outside the DB session. If the provider supports
  `embed_texts` it is used; otherwise one `embed_text` call per chunk.
  A vector-count mismatch raises `RuntimeError`.
- Embedding failures surface as `EmbeddingProviderError`, whose message
  never contains URLs, API keys or raw response bodies (`scrub_secrets`).

### 7. Processing: store chunks, mark indexed — `process_document_bytes` (continued)

- Inside a DB session, in order:
  1. `DELETE FROM document_chunks WHERE tenant_id = ? AND document_id = ?`
     — idempotent cleanup, so a retry does not duplicate chunks.
  2. `UPDATE documents SET progress_pct = 60, page_count = ? ...`
  3. One `INSERT INTO document_chunks` per chunk: `chunk_index`,
     `content`, `embedding` (vector as JSON), `metadata` (JSON:
     `filename`, `untrusted_content: true`, `page_number`,
     `section_title`), `page_number`, `section_title`,
     `embedding_model`, `embedding_dim`.
  4. `UPDATE documents SET status = 'indexed', progress_pct = 100,
     error_detail = NULL ...`
- Returns `{document_id, status: "indexed", page_count, chunks_count}`,
  which `upload_document` returns as the 201 response body.
- On any exception, the row is set to `status = 'failed'` with
  `error_detail` holding the scrubbed error message
  (`scrub_secrets(str(exc))`), and the exception is re-raised. A
  `DocumentSecurityError` raised during processing becomes a 400 from
  `upload_document`; other failures propagate as server errors.

### 8. Searchable: hybrid search — `search_knowledge`, `apps/api/app/main.py:4877`

- Route: `GET /api/v1/knowledge/search`, permission `memory:read`.
  It calls `hybrid_knowledge_search` (`apps/api/app/services/knowledge.py`).
- `hybrid_knowledge_search` embeds the query with the same provider
  (`get_embedding_provider`), then:
  - reads `document_chunks` joined to `documents`, restricted to the
    tenant and to `documents.status = 'indexed'` — only indexed
    documents are searchable, optionally filtered by `project_id`,
    `document_id` or owner;
  - scores each chunk `0.65 * vector + 0.35 * keyword`, where vector is
    `cosine_similarity` (`providers/embeddings.py`) between the query
    vector and the stored chunk vector, and keyword is the fraction of
    query terms found in the chunk text;
  - keeps a chunk when the query is empty, a keyword hits, or vector
    similarity is above 0.15;
  - returns up to `limit` results (default 20, max 100), sorted by score
    descending, each with `source_type: "document_chunk"`, `document_id`,
    `filename`, `page_number`, `section_title`, a 320-char `snippet`,
    `score`, and `untrusted_content: true`.
  - The same call also searches active memory items (`status = 'active'`,
    scored `0.6 * vector + 0.4 * keyword`); document results and memory
    results are merged and sorted together.
- Scale guard: above `KNOWLEDGE_FULL_SCAN_MAX` rows (default 2000) on
  PostgreSQL with a 1536-d query vector, `_fetch_rows` scores only
  candidates — the nearest vectors via pgvector HNSW
  (`<=>`, `KNOWLEDGE_ANN_CANDIDATES` = 200) plus rows containing a query
  term — instead of scanning every chunk. On failure it falls back to the
  full scan.
- Chat grounding reuses the same search: the chat reply path
  (`apps/api/app/main.py`, around line 3190) calls
  `hybrid_knowledge_search(..., limit=6)` and takes the top 2
  `document_chunk` hits to ground the assistant reply.

### 9. Status, list, delete

- `GET /api/v1/documents` (`list_documents`, `main.py:4300`) lists the
  tenant's non-deleted documents, newest first; this is what the UI
  reloads after an upload.
- `GET /api/v1/documents/{document_id}` (`get_document`, `main.py:4326`)
  returns one document's status and progress.
- `DELETE /api/v1/documents/{document_id}` (`delete_document`,
  `main.py:4840`) deletes the document's chunks and tags, then sets
  `status = 'deleted'`, `progress_pct = 0`, and records
  `document.deleted`.

## Document status lifecycle

| Status | Meaning |
| --- | --- |
| `pending` | Row registered, processing not yet started (progress 0). |
| `processing` | Extraction / embedding / storing in progress (progress 10, then 60). |
| `indexed` | Chunks stored with embeddings; searchable (progress 100). |
| `failed` | Processing failed; `error_detail` holds the scrubbed error. |
| `deleted` | Chunks and tags removed; row kept with status `deleted`. |

## Limits (as written in the code)

| Limit | Value | Where |
| --- | --- | --- |
| Max file size | 20 MB | `MAX_FILE_BYTES`, `worker/documents.py`; `MAX_DOC_BYTES`, web |
| Max base64 request field | 28,000,000 chars | `DocumentUploadRequest`, `contracts` |
| Max PDF pages | 500 | `MAX_PDF_PAGES`, `worker/documents.py` |
| Max extracted text | 2,000,000 chars | `MAX_TEXT_CHARS`, `worker/documents.py` |
| Max XLSX rows | 100,000 | `MAX_XLSX_ROWS`, `worker/documents.py` |
| OOXML decompressed caps | 64 MB per entry, 128 MB total, 5,000 entries | `worker/documents.py` |
| Chunk size / overlap | 800 / 150 chars (client-adjustable 100–4000 / 0–1000) | `chunk_segments`; `DocumentUploadRequest` |
| Embedding batch | 100 texts per request (Gemini only) | `GeminiEmbeddingProvider.embed_texts` |
| Search results | 20 default, 100 max | `search_knowledge`, `main.py` |
| Full-scan threshold | 2000 rows before ANN candidate mode | `FULL_SCAN_MAX_ROWS`, `services/knowledge.py` |

## Re-indexing (related, not part of upload)

- `POST /api/v1/documents/{document_id}/reindex`
  (`reindex_document`, `apps/api/app/documents_reindex.py`): re-embeds
  the already-stored chunks with the current provider, up to 500 chunks.
  The original upload bytes are not stored, so a document with no stored
  chunks cannot be re-indexed and must be uploaded again. A failed run
  restores the previous status and keeps the old vectors.

## Not verified

- No end-to-end live upload was run; the flow above is traced from the
  source at base `64bee44` only.
- Whether `pypdf` and `openpyxl` are installed in the deployed API
  environment (both are imported lazily inside `extract_segments`).
- Whether the recorded `storage_key` is ever resolved to a real object
  store by any other code path; no object-store write was found in the
  upload path checked here.
- The exact loader that fills the `documents` prop in `App.tsx` beyond
  the `path: "/documents"` entry seen at `App.tsx:98`.
