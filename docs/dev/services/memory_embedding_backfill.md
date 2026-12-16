# memory_embedding_backfill — developer page

Source: `apps/api/app/services/memory_embedding_backfill.py` (47 lines), base commit `35575ad`.
One public function. No HTTP route, no scheduler wiring, no CLI entry point in the
files checked — it is a library function the caller invokes with a database
connection.

## What it does

`backfill_embeddings` embeds the memory rows of one tenant that have no vector
yet, or whose stored vector was made with a different model, and writes the new
vectors back. Module docstring: "E05 Embedding backfill job: embed active
memory rows that have no vector (or a stale model)."

## Entry point

`backfill_embeddings(conn, *, tenant_id, provider=None, model_name="", batch_limit=50)`
(`backfill_embeddings`), returning `dict[str, Any]`.

- `conn` is a `DBConnection` (`app.db`).
- `tenant_id` is required (keyword-only). All reads and writes are scoped to
  this tenant.
- `provider` defaults to `get_embedding_provider()` (`providers.embeddings`)
  when not passed; pass a provider to override it (the unit test does this).
- `model_name` is `""` by default. A non-empty value also selects rows whose
  `embedding_model` differs from it (stale-model re-embed); with `""` only
  rows with no vector are selected.
- `batch_limit` defaults to `50` and caps the rows handled in one call.

## What it reads

`backfill_embeddings` selects from `memory_items`:

```sql
SELECT id, content, embedding, embedding_model FROM memory_items
WHERE tenant_id = ? AND status IN ('active', 'candidate')
  AND (embedding IS NULL OR embedding = '' OR embedding = '[]'
       OR (? != '' AND embedding_model != ?))
ORDER BY created_at LIMIT ?
```

So a row is picked up when its status is `active` or `candidate` and it has no
embedding (`NULL`, empty string, or `'[]'`), or — only when `model_name` is
non-empty — its `embedding_model` differs from `model_name`. Rows are taken
oldest first (`ORDER BY created_at`), up to `batch_limit`.

## What it writes

For each selected row, `backfill_embeddings` calls
`provider.embed_text(str(r["content"]))` and takes `list(res.vector)` as the
new vector. It then runs:

```sql
UPDATE memory_items SET embedding = ?, embedding_model = ?, updated_at = ?
WHERE id = ? AND tenant_id = ?
```

- `embedding` is stored as `json.dumps(vec)`.
- `embedding_model` is stored as `model_name`, or — when `model_name` is
  empty — `res.model` (the `EmbeddingResult.model` from `providers.embeddings`),
  or `""` if that is empty too.
- `updated_at` is `utc_now()` (`app.helpers`).
- The `WHERE id = ? AND tenant_id = ?` clause keeps the write tenant-scoped.

The function never commits and never rolls back: the caller owns the
transaction on the passed connection.

## Failure handling

The embed step for one row is wrapped in `try`/`except Exception`
(`backfill_embeddings`): a row whose provider call raises, or whose vector is
empty (`raise ValueError("empty vector")`), is recorded as
`{"id": r["id"], "error": type(exc).__name__}` in the `failed` list and the
batch continues with the next row. A failed row is not written. One bad row
therefore cannot stop the batch.

## Return value

`backfill_embeddings` returns:

```python
{"scanned": len(rows), "embedded": done, "failed": failed}
```

- `scanned`: rows selected by the query.
- `embedded`: rows successfully embedded and written.
- `failed`: list of `{"id", "error"}` entries, one per row that failed (see
  above); empty when nothing failed.

## Callers

No production caller was found. `apps/api/app/main.py` (fetched at base
`35575ad`) contains no mention of `backfill` or `memory_embedding`;
`apps/worker/worker/main.py` contains neither; the sibling memory services
checked (`memory_retrieval_filter.py`, `memory_curation.py`,
`memory_provenance.py`) do not mention it. The only import found is the unit
test below. A repo-wide content search was not possible at this base (see
Review notes).

## Dependencies

- `providers.embeddings`: `EmbeddingProvider` (protocol with `embed_text`),
  `get_embedding_provider()`. The default provider is chosen from env:
  `EMBEDDING_PROVIDER` / `MODEL_PROVIDER` (`openai`, `gemini`, or `dev`),
  with `DeterministicDevEmbeddingProvider` in development and a hard error in
  staging/production without a real provider (`get_embedding_provider`).
- `app.db`: `DBConnection` (SQLite or PostgreSQL).
- `app.helpers`: `utc_now()` for the `updated_at` stamp.

## Tests

`tests/unit/test_memory_embedding_backfill_e05.py` (read, not run) imports
`backfill_embeddings` and covers it with two tests in `TestBackfill`:

- `test_fills_missing_only`: inserts rows `b1` (no embedding) and `b2`
  (embedding `"[0.1, 0.2]"`), runs `backfill_embeddings` with
  `DeterministicDevEmbeddingProvider()`, expects `embedded == 1`, `b1` to gain
  an embedding, and `b2` to keep `"[0.1, 0.2]"` unchanged.
- `test_provider_failure_is_reported_not_raised`: inserts row `b3`, runs
  `backfill_embeddings` with a `_Boom` provider whose `embed_text` raises
  `RuntimeError("down")`, expects `embedded == 0` and `failed[0]["id"] == "b3"`.

The test builds a temporary SQLite database (`init_db`, `get_connection`)
and inserts rows with its `_insert` helper. No test run was performed for
this page, so no pass/fail result is claimed.
