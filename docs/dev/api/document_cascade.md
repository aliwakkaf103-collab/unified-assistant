# API module: `document_cascade.py`

Developer page for `apps/api/app/document_cascade.py` — the orphan check for
document deletes (S24). Base commit `9f75c92`; verified against current main
`8e3e5e4c94d3e37ae9bada51e2bb41c3cce29d25` — the module and its test file are
byte-identical at both commits.

## What it does

Deleting a document must leave no derived rows behind: embeddings live on
`document_chunks` rows and tags on `document_tags` rows. This module does
**not** perform the delete — it only verifies the result. Its single function,
`orphan_counts`, counts derived rows whose document is gone or already
soft-deleted, so a caller can assert zero orphans (`orphan_counts`).

An "orphan" is a `document_chunks` or `document_tags` row whose `document_id`
either has no matching row in `documents` at all, or matches a `documents`
row with `status = 'deleted'` (`orphan_counts`). The count is always scoped
to one tenant (`tenant_id` is a required parameter), and an optional
`document_id` narrows the check to a single document (`orphan_counts`).

## Functions

| Function | What it does |
| --- | --- |
| `orphan_counts(conn, tenant_id, document_id=None)` | Runs two `SELECT COUNT(*)` queries — one over `document_chunks`, one over `document_tags` — and returns `{"orphan_chunks": <n>, "orphan_tags": <n>}`. With `document_id` given, both queries are restricted to that document; without it, they cover the whole tenant. |

## Routes / entry points

None. The module defines no FastAPI route, no router, and is not imported by
`main.py` (`main.py` contains no reference to `document_cascade` or
`orphan_counts`). It is a plain helper: the caller passes in an open database
connection (`conn`) and gets back counts.

## What calls it

No production code calls it. The files checked — `apps/api/app/main.py`,
`apps/api/app/documents_tags.py`, `apps/api/app/documents_reindex.py`,
`apps/worker/worker/documents.py`, `apps/api/app/services/admin_purge.py` —
contain no import of `document_cascade` and no reference to `orphan_counts`.
(The GitHub code-search API requires authentication, so this is a check of
the document-related modules and the obvious purge path, not a repo-wide
grep; see [Open questions](#open-questions).)

The only known caller is the test file
`tests/unit/test_document_delete_cascade_s24.py`, which imports
`orphan_counts` directly (`from app.document_cascade import orphan_counts`).
The module docstring anticipates a future use — "tests (and any future admin
sweep) can assert zero orphans" — but no admin sweep calling it exists in
the files checked.

## What it reads and writes

Reads only; writes nothing.

- **Reads:** `document_chunks` (`tenant_id`, `document_id`), `document_tags`
  (`tenant_id`, `document_id`), and `documents` (`id`, `status`) — all via
  `SELECT COUNT(*)` with bound parameters (`orphan_counts`). The queries use
  `NOT EXISTS` (document row missing) or `EXISTS ... status = 'deleted'`
  (document soft-deleted) to decide orphanhood.
- **Writes:** none. `orphan_counts` issues no `INSERT`, `UPDATE`, or
  `DELETE`.

The actual cascade delete lives elsewhere: `delete_document` in
`apps/api/app/main.py` (`DELETE /api/v1/documents/{document_id}`) deletes the
document's rows from `document_chunks` and from `document_tags`, then marks
the document itself `status = 'deleted'` and records an audit event
(`document.deleted`). `orphan_counts` is the check that this delete left
nothing behind — it is not the delete itself.

## Tests

Covered by `tests/unit/test_document_delete_cascade_s24.py` (S24):

| Test | What it checks |
| --- | --- |
| `test_delete_removes_chunks_embeddings_and_tags` | Exercises the delete endpoint (`DELETE /api/v1/documents/{id}`): after the delete, `document_chunks` and `document_tags` for the document are empty, the document `status` is `deleted`, and an audit event `document.deleted` exists. It does not call `orphan_counts` itself — it checks the same end state `orphan_counts` is meant to verify. |
| `test_orphan_counts_zero_after_delete` | Calls `orphan_counts(conn, tid)` and `orphan_counts(conn, tid, did)` after a delete and expects `{"orphan_chunks": 0, "orphan_tags": 0}` in both cases. |
| `test_orphan_counts_detects_a_fabricated_orphan` | Soft-deletes a document without removing its derivatives (3 chunks, 1 tag) and expects `orphan_counts(conn, tid, did)` to return `{"orphan_chunks": 3, "orphan_tags": 1}`; it then cleans the fabricated rows up. |

No other test file references the module: `test_documents_api_b6.py`,
`test_documents_and_embeddings_p3.py`, and `test_document_tags_p22.py`
contain no mention of `orphan_counts` or `document_cascade`.

The tests were not run as part of writing this page; the claims above are
from reading the module and the test file, not from a test run.

## Open questions

- **No production caller yet.** `orphan_counts` is currently test-only. If
  the planned admin sweep (named in the module docstring) is built, it
  should call this function rather than re-implementing the orphan queries,
  and this page should be updated with the new caller.
- **Caller check is not repo-wide.** GitHub code search needs
  authentication, which this task did not have. A repo-wide grep for
  `orphan_counts` / `document_cascade` is still worth doing before claiming
  no production caller exists anywhere.
