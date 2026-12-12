# Worker module: `documents.py`

Developer page for `apps/worker/worker/documents.py` — the document upload,
validation, extraction, chunking and indexing pipeline. Base commit `64bee44`.

> Scope note: despite living under `apps/worker/`, this module is **not** run by
> the background worker process. It is imported and called by the API service,
> synchronously inside the document-upload request. See
> [Who calls it](#who-calls-it) and [Is it active in production](#is-it-active-in-production).

## What it does

`documents.py` takes the raw bytes of one uploaded document and turns them
into searchable, embedded chunks:

1. **Validates** the upload (`validate_uploaded_bytes`): size, MIME type,
   executable/script magic bytes, script content, per-format signatures and
   container integrity. Anything that fails raises `DocumentSecurityError`
   (a `ValueError` subclass), which the API maps to HTTP 400.
2. **Extracts text** (`extract_segments`) per format: PDF via `pypdf`
   (one segment per page), DOCX via `defusedxml` over `word/document.xml`,
   XLSX via `openpyxl` (one segment per sheet, rows joined with ` | `),
   and TXT / MD / CSV decoded as UTF-8 (CSV rows joined with ` | `).
3. **Chunks** the text (`chunk_segments`): default 800 characters with
   150 characters of overlap; each chunk carries `chunk_index`, `content`,
   `page_number`, `section_title`, and `untrusted_content: True` (a guard
   against prompt injection from document content).
4. **Embeds** the chunks with the configured embedding provider
   (`get_embedding_provider`; batched via `embed_texts` when the provider
   supports it, otherwise one `embed_text` call per chunk) and writes them
   to the database.
5. **Tracks progress** in the `documents` row: `processing` / 10% at the
   start, 60% with `page_count` after extraction, `indexed` / 100% on
   success, or `failed` with a scrubbed `error_detail` on any exception
   (`scrub_secrets` is applied to the error text before it is stored).

`process_document_bytes` is the single orchestrating entry point; it runs
steps 1–5 in that order and returns
`{"document_id", "status": "indexed", "page_count", "chunks_count"}`.
On retry it first deletes the document's existing rows in
`document_chunks`, so re-indexing does not duplicate chunks.

## Functions

| Function | What it does |
| --- | --- |
| `sanitize_upload_filename(filename, *, fallback="document")` | Normalises a client-supplied filename: strips whitespace, takes the basename over both `/` and `\`, drops ASCII control characters, falls back for empty / `.` / `..`, caps at 255 chars (`MAX_FILENAME_CHARS`). Unicode letters (e.g. Arabic filenames) are preserved. |
| `validate_uploaded_bytes(raw, *, mime_type, filename)` | Rejects empty files, files over `MAX_FILE_BYTES`, MIME types outside `ALLOWED_MIME_TYPES`, executables/scripts (PE, ELF, Mach-O, shebang), `<script` / `javascript:` in the first 512 bytes, bad PDF/OOXML signatures, corrupt DOCX/XLSX containers, binary content declared as text, NUL bytes and non-UTF-8 text. Raises `DocumentSecurityError`. |
| `extract_segments(raw, *, mime_type)` | Returns `(list[ExtractedSegment], page_count)`. PDF: one segment per non-empty page, titled `Page {n}`. DOCX: a single segment, `page_number=1`, titled `Document Body`. XLSX: one segment per non-empty sheet, titled with the sheet name; without `openpyxl` it returns a single placeholder segment `[XLSX extracted without openpyxl]`. TXT/MD/CSV: a single segment titled `Text` (or `CSV Table`). |
| `_enforce_text_cap(segments)` | Raises `DocumentSecurityError` if total extracted text exceeds `MAX_TEXT_CHARS`. Applied to every format. |
| `chunk_segments(segments, *, chunk_size=800, chunk_overlap=150)` | Sliding-window chunking; raises `ValueError` if `chunk_overlap >= chunk_size`. Skips empty segments. |
| `process_document_bytes(*, tenant_id, document_id, raw_bytes, mime_type, filename, chunk_size=800, chunk_overlap=150, embedding_provider=None)` | Full pipeline: marks the document `processing`, validates, extracts, chunks, embeds, writes chunks and marks it `indexed`; on failure marks it `failed` and re-raises. |
| `DocumentSecurityError` | `ValueError` subclass for client-caused rejections (400s). |
| `ExtractedSegment` | Dataclass: `text`, optional `page_number`, optional `section_title`. |

## Limits

All constants are defined at the top of `documents.py`:

| Constant | Value |
| --- | --- |
| `MAX_FILE_BYTES` | 20 MB |
| `MAX_TEXT_CHARS` | 2,000,000 |
| `MAX_PDF_PAGES` | 500 |
| `MAX_OOXML_DECOMPRESSED_BYTES` | 64 MB per entry |
| `MAX_OOXML_TOTAL_DECOMPRESSED_BYTES` | 128 MB per container (declared sizes, checked before reading) |
| `MAX_OOXML_ENTRIES` | 5,000 |
| `MAX_XLSX_ROWS` | 100,000 |
| `MAX_FILENAME_CHARS` | 255 |

Accepted MIME types (`ALLOWED_MIME_TYPES`): `application/pdf`,
`application/vnd.openxmlformats-officedocument.wordprocessingml.document`
(DOCX),
`application/vnd.openxmlformats-officedocument.spreadsheetml.sheet` (XLSX),
`text/plain`, `text/markdown`, `text/csv`. There is no legacy-OLE
(`.doc` / `.xls`) extractor — those bytes are rejected by the binary-sniff
signatures when declared as text.

## Who calls it

The only caller in the codebase at base `64bee44` is the API service,
`apps/api/app/main.py`:

- Import (line 213):
  `from worker.documents import DocumentSecurityError, process_document_bytes, sanitize_upload_filename, validate_uploaded_bytes`
  — the import works because the API adds `apps/worker` to `sys.path`
  (lines 28–31) and `Dockerfile.api` sets
  `PYTHONPATH=...:/app/apps/worker:...`.
- Call site (line 4825), inside `upload_document`, the handler for
  `POST /api/v1/documents/upload` (permission `document:write`): it first
  calls `validate_uploaded_bytes` (line 4779) and
  `sanitize_upload_filename` (line 4788), inserts a `documents` row with
  status `pending`, then calls `process_document_bytes` synchronously and
  returns its result with HTTP 201.

Nothing else in `apps/api/` or `apps/worker/` (all 109 Python files checked)
imports from `worker.documents` or calls `process_document_bytes`,
`extract_segments`, `chunk_segments`, `validate_uploaded_bytes` or
`sanitize_upload_filename`.

Notably **not** callers:

- `apps/worker/worker/main.py` (the background worker) never imports this
  module — document processing does not go through the task queue.
- `apps/api/app/documents_reindex.py` (`POST /api/v1/documents/{id}/reindex`)
  does not use this module: it re-embeds the chunks already stored in
  `document_chunks` with the current provider, because the original upload
  bytes are not stored.

## What it reads and writes

Reads:

- The uploaded bytes, passed in memory as `raw_bytes` by the API handler —
  this module never reads from disk or from object storage itself.
- The embedding provider, via `get_embedding_provider()` from
  `providers.embeddings` (or an injected `embedding_provider`).
- The database, via `db_session(tenant_id=...)` from `app.db`, only to
  update the `documents` row it is processing.

Writes (all through `db_session`, tenant-scoped):

- `documents`: `status` (`processing` → `indexed` or `failed`),
  `progress_pct` (10 → 60 → 100), `page_count`, `error_detail`
  (scrubbed JSON), `updated_at`.
- `document_chunks`: one row per chunk on success (after deleting any prior
  rows for the document): `id`, `tenant_id`, `document_id`,
  `chunk_index`, `content`, `embedding` (JSON vector), `metadata`
  (`filename`, `untrusted_content: True`, `page_number`, `section_title`),
  `page_number`, `section_title`, `embedding_model`, `embedding_dim`,
  `created_at`.

It does not write files, object-storage objects, or queue messages, and it
does not call the LLM. Whether the API handler persists the raw upload bytes
under the computed `storage_key`
(`tenants/<tenant_id>/documents/<id>/<filename>`) is not verified — no
object-storage write was found in the upload handler code read for this
page.

## Is it active in production

Yes, as part of the API service — with a caveat about how it runs:

- `render.yaml` (platform root) defines one API service,
  `a30-ai-platform-api` (Docker, `infra/containers/Dockerfile.api`,
  entrypoint `python /app/apps/api/render_entrypoint.py`). That entrypoint
  starts the API and also starts the background worker as a subprocess
  (`python -m worker.main`, restarted if it exits, skipped in maintenance
  mode).
- The document pipeline itself runs **inside the API process, synchronously
  in the upload request** — not in the background worker and not via the
  Redis queue. A large upload therefore occupies the request until
  extraction and embedding finish; no background/queued path for documents
  exists in the code at this base.
- `render.yaml` defines **no separate worker service**. A standalone
  `infra/containers/Dockerfile.worker` exists in the repo, but it is
  referenced by neither `render.yaml` nor any workflow under
  `.github/workflows/` at this base — not verified whether it is used
  anywhere else.
- The live behaviour of the upload endpoint (whether uploads currently
  succeed end-to-end in production) was **not verified** — no live probe of
  `POST /api/v1/documents/upload` was made for this page.
