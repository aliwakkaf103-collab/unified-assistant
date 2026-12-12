# documents_tags — document tags and tag/text search

Source module: `apps/api/app/documents_tags.py` (107 lines).
Verified against current `main` HEAD `8e3e5e4c94d3e37ae9bada51e2bb41c3cce29d25`
("MUSE_TASKS: batch 13 (tasks 479-528)", 2026-12-05T10:52:11Z).
Base commit for this task was `9f75c92`; the module was re-fetched from current
`main` because `main` has advanced since then. Every claim below cites a
function name in the module.

## What the module does

`documents_tags.py` adds tagging to documents plus a filename/tag search
endpoint (P22). It is kept out of `main.py` on purpose: the documents routes
live under `/api/v1/documents/{document_id}`, which would shadow sibling
literals such as `/documents/tags`, so the list endpoints use their own
prefixes (module docstring). All three endpoints are tenant-scoped:
another tenant's document id is a 404, and deleted documents never show.

## Routes / entry points

Registered by `register_document_tags(app)` (called from `main.py:5211`),
which mounts all three handlers under the `Documents` tag:

| Route | Handler | Permission |
| --- | --- | --- |
| `GET /api/v1/document-search?q=&tag=&limit=` | `search_documents` | `document:read` |
| `GET /api/v1/document-tags` | `list_document_tags` | `document:read` |
| `PUT /api/v1/documents/{document_id}/tags` | `set_document_tags` | `document:write` |

- `search_documents` — searches the tenant's non-deleted documents by
  filename substring (`q`, matched case-insensitively with `like_pattern`)
  and/or exact tag (`tag`, normalized with `normalize_tag`). Both filters are
  optional; with neither, it lists the tenant's documents newest first.
  `limit` defaults to 100, range 1–100. Each returned row gets its tags
  attached via `_tags_for`. Response: `{"items": [...], "next_cursor": null}`.
- `list_document_tags` — returns the tenant's tags with counts
  (`{"tag": ..., "count": ...}`), most-used first, ties broken by tag name.
  Deleted documents' tags are excluded via a join on `documents`.
- `set_document_tags` — replaces a document's whole tag set. The body is
  `DocumentTagsBody` (`tags: list[str]`, at most 50 entries), normalized with
  `normalize_tags`. The path id is validated as a UUID by `require_uuid`
  (400 otherwise). A missing, other-tenant, or deleted document is a 404
  (`ApiError(404, "NOT_FOUND", ...)`). It deletes all existing rows for the
  document, inserts the new set, and records an audit event
  (`record_audit_event`, action `document.tags.update`, outcome `success`,
  metadata `{"tag_count": n}`), all inside one `db_session`. Returns
  `{"id": ..., "tags": sorted(tags)}`.
- `_tags_for(conn, tenant_id, doc_ids)` — internal helper: one query against
  `document_tags` for a list of document ids, returning `{document_id: [tag, ...]}`
  ordered by tag; empty input returns empty lists without querying.

## What calls it

- `app/main.py` — imports `register_document_tags` (`main.py:198`) and calls
  it at startup (`main.py:5211`). That is the only registration point: the
  handlers are plain functions wired to the FastAPI app by
  `register_document_tags`, not by decorators.
- HTTP clients: any authenticated client holding `document:read` (search and
  tag list) or `document:write` (tag replace). The web app's subscriber UI
  builds the search path (`apps/web/src/subscriber/documentsTags.test.tsx`
  checks `documentSearchPath` producing `/document-search?q=…&tag=…&limit=100`),
  but that test covers only the path helper, not the API. A repo-wide code
  search was not available unauthenticated, so no wider claim is made here
  about web callers.

## What it reads and writes

Reads (all through `db_session(tenant_id=ctx.tenant_id)`):

- `search_documents` reads `documents` (all columns, `status != 'deleted'`,
  tenant-scoped, ordered by `created_at DESC, id`) and `document_tags` via
  `_tags_for` and via `EXISTS` subqueries for the `tag` and `q` filters.
- `list_document_tags` reads `document_tags` joined to `documents`, grouped
  by tag with counts.
- `set_document_tags` reads `documents` to check the target exists, is the
  caller's tenant, and is not deleted.

Writes:

- `set_document_tags` only: `DELETE FROM document_tags` for the document,
  then one `INSERT INTO document_tags (document_id, tenant_id, tag, created_at)`
  per tag, plus one `record_audit_event` row (`document.tags.update`).
  `search_documents` and `list_document_tags` write nothing.
- The `document_tags` table itself is created by migration
  `migrations/versions/0028_document_tags.py` (revision `0028_document_tags`,
  primary key `(document_id, tag)`, RLS tenant-isolation policy, grants
  SELECT/INSERT/DELETE to `ai_app_user`).
- Tag normalization lives in `app/tag_utils.py`: `normalize_tag`,
  `normalize_tags`, `like_pattern` — imported by this module, not defined here.

## What tests cover it

`tests/unit/test_document_tags_p22.py` — class `TestDocumentTags`, exercised
through the real app via `TestClient(app)` (the test imports `app.main`, not
this module directly), against a throwaway SQLite database:

- `test_auth_required` — all three endpoints return 401 without a token.
- `test_tag_filter_search_and_counts` — `set_document_tags` via PUT, then
  `search_documents` by tag and by filename, and tag counts from
  `list_document_tags`; also verifies replacing a tag set with `[]` clears it.
- `test_validation` — over-50 tags rejected, missing body is 422,
  non-UUID id is 400, `limit=101` is 422.
- `test_tenant_isolation` — another tenant's document is 404 on PUT, the
  other tenant's tags do not appear in `list_document_tags`, unknown id is 404.
- `test_deleted_documents_are_hidden_and_not_taggable` — a deleted
  document's tags vanish from `list_document_tags` and its tags cannot be set.
- `test_audit_actor_type_and_existing_routes` — the PUT writes an
  `audit_events` row with `actor_type` user and action
  `document.tags.update`, and the pre-existing `GET /api/v1/documents/{id}`
  and `GET /api/v1/documents` routes still work.

No other test file names this module: there is no `tests` directory under
`apps/api/` at current `main`, and the repo-wide test list contains no other
file mentioning document tags. The web test
`apps/web/src/subscriber/documentsTags.test.tsx` covers only the
`documentSearchPath` URL helper, not this module.

## Open points

- The module was verified by reading the code only; the test suite was not
  run as part of this task, so no pass/fail claim is made here.
- `next_cursor` in `search_documents` is always `None` — pagination is
  limit-only, there is no cursor paging.
