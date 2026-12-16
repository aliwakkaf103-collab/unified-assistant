# memory_correction — developer page

Source: `apps/api/app/services/memory_correction.py` (71 lines), base commit `35575ad`.
E02 memory correction API, service layer.

## What it does

`correct_memory()` corrects a stored fact instead of deleting it. The old
`memory_items` row becomes `superseded` (kept for history) and a new `active`
row points back to it through `supersedes_id`. Both rows stay in the caller's
tenant only (`correct_memory()` docstring; `correct_memory()`).

## Entry points

- `correct_memory(conn, *, tenant_id, item_id, new_content, corrected_by, reason="")`
  — the only function in the module (`correct_memory()`).
- `MemoryCorrectionError(ValueError)` — raised for every validation failure
  (`MemoryCorrectionError`).
- `MAX_CONTENT_CHARS = 4000` — the content length cap (`MAX_CONTENT_CHARS`).

## Behaviour of `correct_memory()`

1. Strips `new_content`; raises `MemoryCorrectionError("new_content must not be
   empty")` if empty (`correct_memory()`).
2. Raises `MemoryCorrectionError` if the stripped content exceeds
   `MAX_CONTENT_CHARS` (4000) (`correct_memory()`).
3. Loads the old row with `SELECT * FROM memory_items WHERE id = ? AND
   tenant_id = ?`; raises `MemoryCorrectionError("memory item not found")` if
   there is no row for that tenant (`correct_memory()`).
4. Raises `MemoryCorrectionError` if the old row's `status` is not `active`
   or `candidate` (`correct_memory()`).
5. Builds the new row's provenance from the old row's `provenance` (parsed by
   `parse_json_field()` from `app.helpers`, see `parse_json_field()` in
   `apps/api/app/helpers.py`) plus a `correction` entry
   `{"of": item_id, "by": corrected_by, "reason": reason, "at": now}`, where
   `now` comes from `utc_now()` (`correct_memory()`).
6. Marks the old row `superseded` with `updated_at = now`
   (`correct_memory()`).
7. Inserts the new row with a fresh `uuid4()` id, status `active`,
   `supersedes_id` set to the old `item_id`, and the old row's `project_id`,
   `subject`, `memory_type`, `sensitivity`, `owner_user_id`, and `category`
   copied over; `confidence` is `1.0`, `source` is `'user-correction'`,
   `embedding` is `NULL`, `embedding_model` is `''`, `reviewed_by` is
   `corrected_by`, and `reviewed_at`/`created_at`/`updated_at` are `now`
   (`correct_memory()`).
8. Returns `{"id": new_id, "supersedes_id": item_id, "status": "active",
   "content": content}` (`correct_memory()`).

Notes on what it does not do:

- It does not compute an embedding for the new content: the inserted row has
  `embedding` `NULL` and `embedding_model` `''` (`correct_memory()`). The
  in-place PATCH endpoint in `main.py` does embed (`update_memory_item()` in
  `apps/api/app/main.py`).
- It does not write an audit event and does not check for secrets in the new
  content (`correct_memory()`). The PATCH endpoint does both
  (`update_memory_item()`).
- It does not commit: the caller owns the transaction, as with the other
  services (`correct_memory()`).

## Callers

None found at base `35575ad`:

- `apps/api/app/main.py` (5,828 lines) contains no reference to
  `memory_correction` or `correct_memory` (0 matches), and does not import
  the module — unlike the sibling services it does import
  (`memory_curation`, `memory_export`, `knowledge`, `budget`,
  `crypto_vault`). The memory endpoints in `main.py` (`search_memory()`,
  `create_memory_item()`, `approve_memory_item()`, `delete_memory_item()`,
  `update_memory_item()`) do their own `memory_items` SQL and do not call
  this service.
- No HTTP route exposes a correction endpoint: `openapi.yaml` was not found
  at `apps/api/openapi.yaml` at this base, and no `/correct` memory route
  exists in `main.py`.
- The service therefore appears unwired at this base: written, but with no
  caller. Do not assume it is reachable from the API until a caller is
  added and verified.

## What it reads and writes

Reads:

- `memory_items` — one row by `id` + `tenant_id` (`correct_memory()`).
- The old row's `provenance` JSON, parsed by `parse_json_field()`
  (`correct_memory()`).

Writes (same table, same tenant):

- `UPDATE memory_items SET status = 'superseded', updated_at = ? WHERE id = ?
  AND tenant_id = ?` (`correct_memory()`).
- `INSERT INTO memory_items (...)` — the new `active` row described above
  (`correct_memory()`).

Imports: `app.db.DBConnection`, `app.helpers.parse_json_field`,
`app.helpers.utc_now` (`memory_correction.py` imports).

## Tests that cover it

None found at base `35575ad`. These paths all returned 404:

- `apps/api/tests/test_memory_correction.py`
- `apps/api/app/tests/test_memory_correction.py`
- `apps/api/tests/test_memory.py`
- `apps/api/test_memory_correction.py`
- `apps/api/app/test_memory_correction.py`
- `tests/test_memory_correction.py`

No test file for this service was found; no test was run for this page, and
no test result is claimed. The service is untested as far as this check
could establish.
