# Memory bulk API — `memory_bulk_api.py`

Bulk approve/reject for memory items (W27), as the code works today
(base `9f75c92`; verified against current main `8e3e5e4c`).

Source module: `apps/api/app/memory_bulk_api.py` (62 lines).

## What it does

The Memory screen reviewed items one at a time, which does not scale past a
handful of pending items. This module applies one decision — `active`
(approve) or `rejected` — to up to 100 ids in one call
(`register_memory_bulk`, module docstring). Supersede is deliberately
excluded: it needs a per-item target. Items that are missing, deleted, or
already in the requested state are reported as skipped, never as errors, so
a bulk action is safe to retry after a partial network failure
(`register_memory_bulk`, `bulk_decide`).

## Entry point

`register_memory_bulk(app)` registers a single route:

- `POST /api/v1/memory/items/bulk-decide` — summary "Bulk approve/reject
  memory items (W27)", tag `Memory` (`register_memory_bulk`).

The handler is the nested `bulk_decide` (`register_memory_bulk`). Its
guards, in order:

- Scope: the route requires the `memory_own` chat-user scope
  (`require_chat_user_scope("memory_own")`, `register_memory_bulk`).
- Permission: the handler requires `memory:approve`
  (`require_perm("memory:approve")`, `bulk_decide`).
- Body: `MemoryBulkDecideRequest` — `ids`, a list of 1 to 100 strings
  (`MAX_IDS = 100`, `Field(min_length=1, max_length=MAX_IDS)`), and
  `decision`, which must match `^(active|rejected)$`
  (`MemoryBulkDecideRequest`). Anything else — including `superseded` —
  is rejected by pydantic validation before any database work
  (`MemoryBulkDecideRequest`, `bulk_decide`).

## What calls it

- `apps/api/app/main.py` imports `register_memory_bulk` from
  `app.memory_bulk_api` and calls `register_memory_bulk(app)` at
  application startup (`main.py`, `register_memory_bulk`).
- The web Memory screen's bulk bar,
  `apps/web/src/screens/MemoryBulkDecideBar.tsx`, posts the selected ids
  and decision with `apiFetch("/memory/items/bulk-decide", { method: "POST",
  ... })` (`MemoryBulkDecideBar.tsx`).

Nothing else in the API calls this module: it has no other entry point and
no background or worker caller.

## What it reads and writes

All database work runs inside one `db_session(tenant_id=ctx.tenant_id)`
(`bulk_decide`). Per id, in order:

1. Validate the id with `require_uuid(raw_id, "ids[]")`; on failure the id
   is skipped with reason `invalid_id` (`bulk_decide`).
2. Read: `SELECT id, status FROM memory_items WHERE id = ? AND tenant_id = ?
   AND status != 'deleted'` (`bulk_decide`). A missing or deleted row is
   skipped with reason `not_found` (`bulk_decide`). The tenant filter means
   another tenant's item is indistinguishable from a missing one
   (`bulk_decide`).
3. If the item's current status already equals the requested decision, it
   is skipped with reason `already_decided` (`bulk_decide`).
4. Write: `UPDATE memory_items SET status = ?, reviewed_by = ?,
   reviewed_at = ?, updated_at = ? WHERE id = ? AND tenant_id = ?`, with
   `reviewed_by` set to the caller's user id and both timestamps set to the
   same `utc_now()` value (`bulk_decide`).
5. Audit: `record_audit_event(...)` with `action=f"memory.{body.decision}"`,
   `resource_type="memory_item"`, `outcome="success"`, and
   `metadata={"bulk": True}` (`bulk_decide`).

The response is `ok_response(request, {"decision": ..., "decided": [...],
"skipped": [...], "reviewed_at": ...})`, where `decided` lists the ids whose
status changed and `skipped` lists `{id, reason}` objects
(`bulk_decide`). No other table is read or written.

## Tests

No test file imports `memory_bulk_api` by name. Coverage is through the
route, via the full app:

- `tests/unit/test_wave7_memory_bulk.py` — `TestMemoryBulkDecide` builds a
  `TestClient` on `app` from `app.main` against a temporary SQLite database
  (`init_db`) and exercises the endpoint directly
  (`TestMemoryBulkDecide.setUpClass`). It covers: mixed outcomes in one
  call (decided plus `not_found` and `invalid_id` skips),
  `test_bulk_approve_mixed_outcomes`; retry safety (a second identical call
  reports `already_decided`); cross-tenant rejection (another tenant's item
  is `not_found`); 422 for decision `superseded`, empty `ids`, and 101 ids;
  and 401 with no auth token (`test_wave7_memory_bulk.py`).
- `apps/web/tests/unit/memory-bulk-decide-bar.test.tsx` — asserts the web
  bar calls `apiFetch` with `"/memory/items/bulk-decide"` and the chosen
  ids and decision (`memory-bulk-decide-bar.test.tsx`).
- `tools/probes/w27-bulk-bar.mjs` — a browser probe that drives the bulk bar
  on the Memory screen end to end (seeds two items, decides them, deletes
  them); it is a probe, not a unit test (`w27-bulk-bar.mjs`).

## Limits

- At most 100 ids per call (`MAX_IDS = 100`, `MemoryBulkDecideRequest`).
- Only `active` and `rejected`; supersede needs a per-item target and is
  not offered here (module docstring, `MemoryBulkDecideRequest`).
- Deleted items are never touched: the read excludes `status = 'deleted'`
  and reports them as `not_found` (`bulk_decide`).
