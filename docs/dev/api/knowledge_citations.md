# knowledge_citations — document citations (P24)

Source module: `apps/api/app/knowledge_citations.py`
Verified against current `main` HEAD `8e3e5e4c94d3e37ae9bada51e2bb41c3cce29d25`
(base commit for this batch: `9f75c92`).

## What it does

Returns the full stored text of the document chunks that best match a
question, so the UI can show exactly what a passage came from — filename,
page, section — instead of a short snippet (`get_citations`, module
docstring). Retrieval only: no answer is generated here, and chunk text is
treated as untrusted data (`get_citations` sets `"untrusted_content": True`
on every item).

## Route / entry point

- `GET /api/v1/knowledge/citations?query=…&document_id=…&limit=…`
  (`register_knowledge_citations`).
- Registered on the app by `register_knowledge_citations`, which is called
  from `register_wave8` in `apps/api/app/wave8_routes.py`; `main.py` wires
  that in with `register_wave8(app)`. The module is kept out of `main.py` on
  purpose (module docstring).

## Handler — `get_citations`

- Permission: `require_perm("document:read")` (`app.deps.require_perm`).
- Parameters: `query` required, 1–500 chars, must not be blank
  (`ApiError(400, "VALIDATION_ERROR", "query must not be blank")`);
  `document_id` optional, validated as a UUID by `require_uuid`;
  `limit` default 5, range 1–10.
- Ranking: `get_citations` calls `hybrid_knowledge_search` from
  `app.services.knowledge` with `limit * 4`, keeps only hits whose
  `source_type` is `"document_chunk"`, and takes the first `limit`. This is
  the same hybrid search used by `/knowledge/search`
  (`search_knowledge` in `main.py`).
- Full chunk: for each hit, `get_citations` reads `content` and
  `chunk_index` from the `document_chunks` table
  (`SELECT content, chunk_index FROM document_chunks WHERE id = ? AND tenant_id = ?`);
  if the row is missing it falls back to the search hit's `snippet`.
- Response: `ok_response` with `{query, items}`; each item carries `n`,
  `chunk_id`, `document_id`, `filename`, `page_number`, `section_title`,
  `chunk_index`, `score`, `text`, `truncated`, `untrusted_content`.
  `text` is cut at `MAX_CHUNK_CHARS = 2000` and `truncated` is set when the
  stored chunk is longer.

## What calls it

- Web UI: `apps/web/src/wave8/Citations.tsx` calls
  `` apiFetch(`/knowledge/citations?query=${encodeURIComponent(query.trim())}`) ``.
- No other server-side caller: the only registration is
  `register_knowledge_citations` via `register_wave8`.

## What it reads and writes

- Reads: ranked hits from `hybrid_knowledge_search` (document chunks and
  memories, per that function's docstring in `app/services/knowledge.py`);
  `content` and `chunk_index` from the `document_chunks` table, scoped to
  the caller's tenant (`db_session(tenant_id=ctx.tenant_id)`).
- Writes: nothing. The module performs no INSERT, UPDATE or DELETE; the
  database session is used for reads only.

## Tests

No test covers this module. No test file in
`Implementation/AI-Platform/tests/` is named for citations, and none of the
knowledge-named test files
(`test_knowledge_ann_equivalence.py`, `test_knowledge_fetch_rows.py`,
`test_web_knowledge_input_labels.py`, `test_web_knowledge_result_keys.py`,
`test_web_knowledge_source_type_i18n.py`) nor the OpenAPI contract tests
(`test_openapi_contract.py`, `test_openapi_contract_check_j06.py`) mention
`citation`, `knowledge_citations` or `get_citations`. The smoke scripts
(`tools/android-smoke/smoke.mjs`, `scripts/postdeploy_smoke.py`,
`scripts/smoke_with_auth.py`) do not hit the endpoint either. (Repo-wide
content search was not possible: the GitHub code-search API requires
authentication.)

## Related docs

- The endpoint is documented in `openapi.yaml`
  (`/api/v1/knowledge/citations`, summary "Document passages for a
  question, with the full source chunk").
- `docs/API_REFERENCE.md` does not mention citations (checked on the same
  HEAD) — the endpoint is missing from the API reference.
