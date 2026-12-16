# memory_dedupe — duplicate-memory merge (E08)

Source: `apps/api/app/services/memory_dedupe.py` (47 lines), base commit `35575ad`.
Related test: `tests/unit/test_memory_dedupe_e08.py`.

## What it does

Finds active duplicate memories — rows in `memory_items` with the same
normalized content within one tenant — and merges them: the oldest row
survives, the others become `superseded` pointing at it. Dry-run by
default (module docstring).

- `_norm(text)` — lowercases the text, strips punctuation (`[^\w\s]`),
  collapses runs of whitespace to one space, and trims. So
  `"the owner likes tea!"` and `"ali  likes tea"` normalize to the same key.
- `find_duplicate_groups(conn, *, tenant_id)` — selects `id, content`
  from `memory_items` where `tenant_id = ?` and `status = 'active'`,
  ordered by `created_at, id` (so the first id in a group is the oldest
  row); groups ids by `_norm(content)`; skips rows whose normalized
  content is empty; returns only groups with more than one id.
- `merge_duplicates(conn, *, tenant_id, dry_run=True)` — calls
  `find_duplicate_groups`; with the default `dry_run=True` it writes
  nothing and returns `merged: 0`. With `dry_run=False` it keeps
  `ids[0]` of each group and, for every other id, runs
  `UPDATE memory_items SET status = 'superseded', supersedes_id = ?,
  updated_at = ? WHERE id = ? AND tenant_id = ?`, with the timestamp
  from `utc_now()` (from `app.helpers`). Returns
  `{"dry_run": ..., "groups": ..., "merged": ...}` where `merged` counts
  the rows marked superseded. Losers are marked, never deleted.

## Reads and writes

- Reads: `memory_items` (`id`, `content`) — active rows of one tenant
  only, via `find_duplicate_groups`.
- Writes (only when `dry_run=False`): `memory_items.status`,
  `memory_items.supersedes_id`, `memory_items.updated_at` on the
  duplicate rows, via `merge_duplicates`. No other table is touched.
- `merge_duplicates` executes the updates but never commits; the caller
  owns the transaction. Both functions take `tenant_id` as a required
  keyword argument, so a merge can never span tenants.

## Callers

No caller found in the files checked: `apps/api/app/main.py` does not
import `memory_dedupe` and contains no reference to
`merge_duplicates` or `find_duplicate_groups`; neither do
`apps/api/app/services/memory_curation.py` nor
`apps/api/app/services/knowledge.py`. No route, CLI, or job wiring for
it was found in the files checked, so it is currently a standalone
utility to be invoked by its caller, not something the API calls.

Related but separate duplicate handling (does not call this module):

- `main.py`, chat-extraction path (around line 3471): its own inline
  check — same `subject`, exact content match — skips re-storing an
  identical fact, and routes a same-subject/different-content item to
  the review queue via `conflict_with_id`.
- `main.py`, create-memory endpoint (around line 3965): returns
  `duplicate: True` when an active row with the same `subject`,
  `category`, and exact `content` already exists.
- `memory_curation.decide_candidate` rejects duplicates at write time
  (`duplicate-of-active` / `near-duplicate-of-active`).

## Tests that cover it

Tests were read, not run. No test result is claimed here.

- `tests/unit/test_memory_dedupe_e08.py` — `TestDedupe`, 2 tests,
  importing `find_duplicate_groups` and `merge_duplicates` from
  `app.services.memory_dedupe`, against a temporary SQLite database
  (`init_db`, `get_connection` from `app.db`):
  - `test_merge_keeps_oldest` — inserts `d1` (`"the owner likes tea!"`,
    2026-01-01) and `d2` (`"ali  likes tea"`, 2026-02-01) plus
    unrelated `d3`; asserts `find_duplicate_groups` returns
    `[["d1", "d2"]]`; asserts a dry-run `merge_duplicates` leaves `d2`
    `active`; asserts `merge_duplicates(..., dry_run=False)` returns
    `merged: 1`, `d2` becomes `superseded` with `supersedes_id: "d1"`,
    and `d1` stays `active`.
  - `test_tenant_scoped` — `find_duplicate_groups` for tenant
    `"nobody"` returns `[]`.
