# Memory versions — `apps/api/app/memory_versions.py`

Developer page for the API module that edits a memory item by creating a
superseding version and reads back the version history (P09). Base commit
`9f75c92`; source verified against current main at
`8e3e5e4c94d3e37ae9bada51e2bb41c3cce29d25` ("MUSE_TASKS: batch 13 (tasks
479-528)"). All paths are relative to the platform root
(`01_Projects/A30_AI_Executive/Implementation/AI-Platform/`), and all claims
below were checked against the source file at that HEAD unless marked
otherwise. The module is 179 lines; the `docs/dev/api/` directory did not
exist at that HEAD, so this page is a new file in a new directory.

## What it does

`memory_versions.py` implements memory-item edit with version history. It
creates no new table: the module docstring states it uses the existing
`memory_items.supersedes_id` / `status='superseded'` mechanism. Revising an
item inserts a new row that supersedes the old one and marks the old row
`superseded`; the history route returns the whole supersede chain, oldest
first, read-only. The module is deliberately kept out of `main.py` (module
docstring, line 1).

Two module-level constants govern behaviour:

- `MAX_CHAIN = 50` (line 24) — the history walk in `memory_item_history`
  stops after 50 versions in either direction.
- `REVISABLE = ("active", "candidate")` (line 25) — only items in these
  statuses can be revised; revising a superseded (or other) version is a
  409 (see `revise_memory_item`).

## Routes / entry points

`register_memory_versions` (line 177) mounts both routes on the FastAPI app.
It is imported in `main.py:181` and called in `main.py:5194` as
`register_memory_versions(app)`, so the routes are live whenever the API
app starts.

| Route | Handler | Auth |
| --- | --- | --- |
| `POST /api/v1/memory/items/{item_id}/revise` (201) | `revise_memory_item` (line 62) | `require_perm("memory:write")` plus `require_chat_user_scope("memory_own")` |
| `GET /api/v1/memory/items/{item_id}/history` | `memory_item_history` (line 127) | `require_perm("memory:read")` plus `require_chat_user_scope("memory_own")` |

### `revise_memory_item` (line 62)

Request body is `MemoryReviseRequest` (line 28): `content` (required, 1–
32768 chars), optional `category` (one of `preference`, `fact`,
`project_context`, `instruction`, `reference`), optional `confidence`
(0.0–1.0). Behaviour, in order:

1. `require_uuid` validates `item_id`; `contains_secret` (from `policies`)
   rejects content holding a secret with 400 `VALIDATION_ERROR`.
2. `_load` (line 39) fetches the row from `memory_items` for this tenant
   where `status != 'deleted'`; missing row is 404 `NOT_FOUND`.
3. `_can_touch` (line 34) allows the edit only if the item has no owner,
   the owner is the caller, or the caller role is `owner`/`admin`;
   otherwise 403 `POLICY_DENIED`.
4. If the old row's status is not in `REVISABLE`, 409 `CONFLICT` ("Only
   the current version of a memory item can be edited").
5. If the new content equals the old content and neither `category` nor
   `confidence` changes, 400 `VALIDATION_ERROR` ("No change to save").
6. A fresh embedding is computed with
   `get_embedding_provider().embed_text(f"{old['subject']}: {body.content}")`.
7. The old row is updated first (`status = 'superseded'`) — the code
   comment notes this frees the `(subject, category)` `active` slot for
   the new row — then a new row is inserted copying `project_id`,
   `owner_user_id` (or the caller), `subject`, `memory_type`, `sensitivity`
   and `source` from the old row, with the new `content`/`category`/
   `confidence`, the new embedding and model, `conflict_with_id = NULL`,
   `supersedes_id` set to the old id, and `provenance` extended with
   `revised_from`, `revised_at` and `actor_id`. The new row keeps the old
   row's `status`.
8. `record_audit_event` writes an audit event (`action="memory.revised"`,
   `resource_type="memory_item"`, `resource_id` = new id).
9. Returns 201 with `{"id", "supersedes_id", "status", "category",
   "confidence", "created_at"}` via `ok_response`.

### `memory_item_history` (line 127)

Loads the requested item with `_load` (404 if missing or deleted), checks
`_can_touch` (403 otherwise), then walks the chain: backwards through
`supersedes_id` to the oldest version, then forwards through child rows
(`supersedes_id = current id`, newest first) to the newest version,
capped at `MAX_CHAIN` (50) versions and guarded against cycles with a
`seen` set. Returns `{"items", "current_id"}` where each item carries
`id`, `content`, `category`, `confidence`, `status`, `created_at`,
`updated_at` and `is_current` (true only for the newest row). The route is
read-only: it performs no writes.

### `chain_ids` (line 45)

Returns every revision id linked to a given item through `supersedes_id`,
in both directions (deleted rows included), capped at 500 ids. It is a
helper, not a route: its only caller outside this module is
`delete_memory_item` in `main.py` (line 4042; the import and loop are at
lines 4050–4052), which deletes **every** revision of an item — each row
is set to `status = 'deleted'` with `content = ''` and `embedding = NULL`.
The code comment there states the reason: deleting one item removes every
revision of it, because P09 history would otherwise keep superseded text.

## What calls it

- **API startup:** `main.py:5194` calls `register_memory_versions(app)`
  (imported at `main.py:181`).
- **Delete flow:** `main.py:4050–4052` (`delete_memory_item`) imports
  `chain_ids` and loops over it to wipe the whole chain.
- **Web UI:** `apps/web/src/screens/KnowledgeAndGovernanceScreens.tsx`
  calls both routes — `loadHistory` fetches
  `` `/memory/items/${id}/history` `` (line 138) and `saveEdit` posts to
  `` `/memory/items/${editId}/revise` `` (line 150). The history region
  renders text only (see the web test below).

## What it reads and writes

Reads (all tenant-scoped, via `db_session` from `app.db`):

- `memory_items` rows by `id` + `tenant_id` (`_load`, `chain_ids`,
  `memory_item_history`), including `supersedes_id` parent/child lookups
  in `chain_ids` and the forward walk in `memory_item_history`.

Writes (same session/tenant):

- `memory_items`: `UPDATE` old row to `status = 'superseded'`, `INSERT`
  new superseding row (`revise_memory_item`); no writes in
  `memory_item_history` or `chain_ids`.
- Audit log: one `memory.revised` event per revise, via
  `record_audit_event` from `app.helpers`.
- Embedding provider: `get_embedding_provider().embed_text(...)` from
  `providers.embeddings` is called on every revise (a new embedding for
  the new content); the resulting vector and model are stored on the new
  row.

Imports from the rest of the codebase: `db_session`, `utc_now` from
`app.db`; `ApiError`, `TenantContext`, `require_chat_user_scope`,
`require_perm` from `app.deps`; `ok_response` from `app.envelope`;
`record_audit_event`, `require_uuid` from `app.helpers`; `contains_secret`
from `policies`; `get_embedding_provider` from `providers.embeddings`.
There is no new table and no migration in this module.

## Tests

Two test files cover this module; neither was run for this page — the
claims below are about what the files contain, checked by reading them,
not about a test run.

- `tests/unit/test_memory_versions_p09.py` (127 lines) —
  `TestMemoryVersions`, API tests against a temporary SQLite database
  through `TestClient(app)`:
  - `test_revise_builds_chain_and_blocks_old_versions` — revise v1 → v2
    → v3, history from any chain member returns `[v1, v2, v3]` oldest
    first with statuses `["superseded", "superseded", "active"]` and
    `is_current` only on v3; revising the old v1 is 409; a no-op revise
    is 400.
  - `test_delete_removes_every_revision` — deleting from the middle of
    the chain removes all three revisions (history then 404s for each);
    the rows stay in the table with `status = 'deleted'`, empty content
    and `NULL` embedding.
  - `test_validation_secret_and_isolation` — non-UUID id is 400,
    unknown UUID is 404, secret-bearing content is 400, another tenant
    gets 404 on both routes, unauthenticated history is 401/403.
- `tests/unit/test_web_memory_versions_p09.py` (21 lines) — static guard
  over the web screen:
  - `test_routes_and_keys` — the screen source contains `/revise` and
    `/history`, and the i18n keys `memoryEdit`, `memoryHistory`,
    `memoryHideHistory`, `memoryHistoryTitle`, `memoryVersionCurrent`,
    `memoryVersionOld`, `memoryEditHint` exist in both locales and are
    used in the screen.
  - `test_history_is_read_only` — no `<input>` or `<textarea>` inside
    the history region of the screen.

No other test file names this module: the recursive tree listing of main
at the verified HEAD shows these two as the only test paths mentioning
`memory_versions` (the API tree has no `tests/` directory under
`apps/api/`; API tests live under the platform-root `tests/unit/`).

## Open points

- The tests were read, not executed, for this page; a passing run is not
  claimed here.
- `chain_ids` caps its walk at 500 ids while `memory_item_history` caps
  at `MAX_CHAIN` (50); a chain longer than 50 versions is therefore
  truncated in history output but fully covered by delete.
