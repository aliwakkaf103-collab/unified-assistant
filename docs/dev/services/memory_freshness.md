# memory_freshness — service developer page

Source: `apps/api/app/services/memory_freshness.py` (40 lines, base `35575ad`).
E10 Knowledge freshness flags: labels active memories `fresh` / `aging` / `stale` by
category-specific age (module docstring).

## What it does

- `freshness_flag(category, updated_at, *, now=None)` computes one memory's flag
  from its age in whole days. It calls `_parse(updated_at)`; an unparseable
  timestamp returns `"unknown"`. Otherwise it compares the age against the
  category thresholds and returns `"stale"` if `age >= stale`, `"aging"` if
  `age >= aging`, otherwise `"fresh"`.
- `flag_memories(conn, *, tenant_id, now=None)` flags every active memory of one
  tenant: it reads `memory_items` and returns one dict per row with `id`,
  `subject`, `category`, and `freshness` (computed by `freshness_flag`).
- `_parse(ts)` normalises timestamps: a `datetime` is used as-is (naive values are
  treated as UTC); anything else is parsed with `datetime.fromisoformat` after
  replacing a trailing `Z` with `+00:00`; a `ValueError` returns `None`.

## Thresholds

`THRESHOLDS` maps each category to `(aging_days, stale_days)`; categories not in
the map use `DEFAULT_THRESHOLD`:

| Category | Aging at (days) | Stale at (days) |
| --- | --- | --- |
| `preference` | 180 | 365 |
| `fact` | 365 | 730 |
| `project` | 30 | 90 |
| `task` | 14 | 45 |
| any other (default) | 180 | 540 |

Boundaries are inclusive: an age exactly equal to the threshold already counts
(`freshness_flag` uses `>=`).

## Entry points

| Function | Signature | Returns |
| --- | --- | --- |
| `freshness_flag` | `(category: str, updated_at: Any, *, now: datetime \| None = None) -> str` | `"fresh"`, `"aging"`, `"stale"`, or `"unknown"` |
| `flag_memories` | `(conn: DBConnection, *, tenant_id: str, now: datetime \| None = None) -> list[dict[str, Any]]` | list of `{id, subject, category, freshness}` |
| `_parse` | `(ts: Any) -> datetime \| None` | timezone-aware `datetime`, or `None` |

`now` is an injectable clock (defaults to `datetime.now(timezone.utc)` inside
`freshness_flag`); pass it in tests to get deterministic flags. The only import
is `DBConnection` from `app.db`.

## Callers

No caller was found in the files checked at base `35575ad` (see Review notes):
`apps/api/app/main.py` does not import this module, and neither do
`knowledge.py`, `memory_curation.py`, `memory_retrieval_filter.py`,
`memory_retention.py`, `memory_export.py`, `memory_correction.py`,
`memory_dedupe.py`, `memory_provenance.py`, or `memory_embedding_backfill.py`.
There is no HTTP route and no worker job wired to `flag_memories` in the files
checked — the module is currently a standalone helper awaiting a caller.

## What it reads and writes

- Reads: `flag_memories` runs one `SELECT id, subject, category, updated_at FROM
  memory_items WHERE tenant_id = ? AND status = 'active'` via `conn.execute`
  on the passed `DBConnection`. The `tenant_id` parameter scopes the read to one
  tenant; only `status = 'active'` rows are returned.
- Writes: none. The module issues no `INSERT`, `UPDATE`, or `DELETE`; it only
  annotates rows in memory with a computed `freshness` label.

## Tests

No test covers this module at base `35575ad`, as far as checked: there is no
`freshness` entry in the `tests/unit/` listing, and no test file was found that
imports `memory_freshness` (see Review notes). No test was run for this page.
