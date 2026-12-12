# memory_pins

Source module: `apps/api/app/memory_pins.py` — P10 pin and P13 expiry helpers for memory items, kept out of `main.py` on purpose (module docstring). This module has no routes of its own; it is a helper library used by the memory update route and by memory recall. Verified against current `main` (see footer).

## What it does

It implements two rules from the memory design:

- **P10 — pins:** pinned active items are always added to the chat context, at most `pin_limit()` of them, newest first (module docstring; `load_pinned()`).
- **P13 — expiry:** expired items never reach a prompt, even before any retention sweep retires them (module docstring; `load_pinned()`, `count_pinned()`).

## Functions

- `pin_limit()` — reads `MEMORY_PIN_LIMIT` (default `DEFAULT_PIN_LIMIT = 10`), clamps it to 1–50, and falls back to 10 on a non-numeric value.
- `is_pinned(value)` — `True` for boolean `True`, or for any non-boolean value whose `int()` is non-zero. This is how the SQLite `INTEGER 0/1` column is read back as a boolean.
- `parse_expiry(raw)` — accepts an ISO date or datetime (`Z` or offset), requires it to be in the future, and returns it normalized to UTC `YYYY-MM-DDTHH:MM:SSZ`. Anything else raises `ApiError(422, "VALIDATION_ERROR", ...)` (past date and unparseable text both fail).
- `count_pinned(conn, tenant_id, *, exclude_id=None)` — counts rows in `memory_items` for the tenant with `status = 'active'` that `is_pinned()` and are not expired (`expires_at` checked with `is_past()` from `app.helpers`). The `exclude_id` row is not counted, so re-pinning an already-pinned item does not count against itself.
- `check_can_pin(conn, tenant_id, item)` — raises `ApiError(400, "VALIDATION_ERROR", ...)` unless the item's `status` is `active` (only approved memory can be pinned), and raises `ApiError(409, "CONFLICT", ...)` when `count_pinned()` has already reached `pin_limit()`.
- `load_pinned(conn, tenant_id, *, limit=None)` — returns the tenant's active, pinned, unexpired items, newest first (`ORDER BY updated_at DESC`), each as a dict with `id`, `subject`, `category`, `confidence`, a 320-character `snippet`, `score` fixed at `1.0`, and `pinned: True`. The result is capped at `limit` when given, otherwise at `pin_limit()`.

## Routes / entry points

None in this module. Its behaviour surfaces through one route:

- `PATCH /api/v1/memory/items/{item_id}` (`update_memory_item()` in `apps/api/app/main.py`, which imports `check_can_pin`, `is_pinned`, `parse_expiry` from this module). When the request sets `pinned` on an item that was not already pinned, it calls `check_can_pin()`; when it sets `expires_at`, it calls `parse_expiry()`. The route then persists `pinned` and `expires_at` in its `UPDATE memory_items ...` statement. Pinning is therefore enforced at update time, not by a dedicated pin route.

## What calls it

- `update_memory_item()` in `apps/api/app/main.py` — the only direct caller of `check_can_pin()`, `is_pinned()`, and `parse_expiry()` (the module's `main.py` import line names exactly those three).
- `recall_memories()` in `apps/api/app/services/knowledge.py` — lazily imports `load_pinned()` and prepends the pinned items ahead of the scored recall results, deduplicated by id ("pinned items are always in context, ahead of the recalled ones, without duplicates").
- `_generate_chat_reply()` in `apps/api/app/main.py` calls `recall_memories(..., limit=5)` when building a chat reply, so pinned items reach the chat prompt through that chain. No other caller of `load_pinned()` was found in `apps/api/app/`.
- Inside the module, `check_can_pin()` is the only caller of `count_pinned()`, and `pin_limit()` is used by `check_can_pin()` and `load_pinned()`.

## What it reads and writes

- **Reads:** `memory_items` rows for one tenant (`SELECT ... WHERE tenant_id = ? AND status = 'active'` in `count_pinned()` and `load_pinned()`); the `MEMORY_PIN_LIMIT` environment variable in `pin_limit()`. The columns it depends on are `id`, `pinned`, `expires_at`, `subject`, `category`, `content`, `confidence`, `updated_at` (all present on `memory_items` in `app.db`'s SQLite DDL).
- **Writes:** nothing directly — this module issues no `INSERT`/`UPDATE`/`DELETE`. The `pinned` and `expires_at` columns are written by `update_memory_item()` in `main.py`.
- **Imports:** `ApiError` from `app.deps` (for the 400/409/422 errors) and `is_past` from `app.helpers` (expiry comparison).

## Tests

- `tests/unit/test_memory_pin_expiry_p10_p13.py` — the only test file covering this module. It exercises the module end-to-end through the API and `recall_memories()`, with `MEMORY_PIN_LIMIT=2`: pin cap enforced with 409 and a freed slot reusable (`test_pin_is_capped_and_unpin_frees_a_slot`); a non-active (candidate) item cannot be pinned, 400 (`test_candidate_cannot_be_pinned`); a pinned item is returned by `recall_memories()` even for an unrelated query and disappears after unpinning (`test_pinned_is_always_in_recall_even_for_unrelated_query`); past and unparseable `expires_at` give 422, a future date is accepted and clearable (`test_expiry_validation`); an item whose `expires_at` is moved into the past is never recalled (`test_expired_memory_is_never_recalled_or_pinned_into_context`).
- No test file imports `memory_pins` directly: `pin_limit()`, `is_pinned()`, `parse_expiry()`, `count_pinned()`, and `load_pinned()` have no isolated unit tests; they are covered only indirectly through the tests above. `tests/unit/test_memory_active_load_bound.py` tests `_load_active_memory_items()` from `main.py`, not this module. The imported helper `is_past()` has its own regression test in `tests/unit/test_is_past_regression_p45.py`.

---

*Verified against current `main` at HEAD `8e3e5e4c94d3e37ae9bada51e2bb41c3cce29d25` ("MUSE_TASKS: batch 13 (tasks 479-528)"), fetched 2026-12-05. Base commit for this batch is `9f75c92`; main has since advanced, so the file above was read from current main, not from the base commit.*
