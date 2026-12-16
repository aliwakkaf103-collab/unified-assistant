# memory_retrieval_filter

- **Source:** `apps/api/app/services/memory_retrieval_filter.py` (29 lines)
- **Base commit:** `35575ad`
- **Module tag:** E06 Retrieval classification filter (module docstring in `memory_retrieval_filter.py`)

## What it does

`filter_for_prompt` decides which memory rows may be placed in a model prompt. It is a pure function: it takes an iterable of row dicts, applies three drop rules, and returns a new list containing only the rows that pass. It performs no database access, no network access, and no logging; it reads only the `status`, `sensitivity`, and `expires_at` keys of the rows it is given.

## Entry points

| Name | Kind | Behaviour |
| --- | --- | --- |
| `filter_for_prompt(rows, *, ceiling=DEFAULT_CEILING)` | Function | The only public entry point. Returns the rows that pass all three rules, in input order. |
| `DEFAULT_CEILING` | Constant | `"internal"`. The default sensitivity ceiling when the caller passes no `ceiling`. |
| `_RANK` | Constant | Sensitivity ranks: `public` 0, `internal` 1, `confidential` 2, `restricted` 3. |

## Rules, in order

All three rules live in `filter_for_prompt`:

1. **Status** — a row passes only if `str(row.get("status", "active")) == "active"`. A missing `status` is treated as `"active"`.
2. **Sensitivity ceiling** — a row passes only if its sensitivity rank is at or below the caller's ceiling. The ceiling is resolved with `_RANK.get(ceiling, _RANK[DEFAULT_CEILING])`, so an unknown ceiling value falls back to `"internal"` (rank 1). A row's sensitivity is resolved with `_RANK.get(str(row.get("sensitivity") or "internal"), 3)`: a missing or empty label is treated as `"internal"`, while an unknown non-empty label maps to rank 3, the most sensitive, so it never passes unless the ceiling is `"restricted"`.
3. **Expiry** — a row with an `expires_at` value is dropped when `is_past(row["expires_at"])` is true. `is_past` is imported from `app.helpers` (`helpers.py:is_past`); it accepts a `datetime` or an ISO-8601 string, treats a naive timestamp as UTC, and returns `False` for `None` and for an unparseable string — so a row whose `expires_at` cannot be parsed is kept, not dropped. A row with no `expires_at` value is kept.

## What it reads and writes

- **Reads:** only the `status`, `sensitivity`, and `expires_at` keys of each input row dict, plus `is_past` from `app.helpers`. It does not read the database, the filesystem, or any configuration.
- **Writes:** nothing. It returns a new list; the input rows themselves are not copied or modified, and the surviving dicts in the output are the same objects as in the input.

## Callers

No caller of `filter_for_prompt` was found in the files checked at base `35575ad`: `apps/api/app/main.py`, `apps/worker/worker/main.py`, `apps/api/app/services/knowledge.py`, and the `memory_*` services (`memory_curation.py`, `memory_dedupe.py`, `memory_export.py`, `memory_freshness.py`, `memory_provenance.py`, `memory_retention.py`) contain no reference to `filter_for_prompt` or `memory_retrieval_filter`.

The related recall path does not use it: `recall_memories` in `app/services/knowledge.py` — the function the chat reply path in `main.py` calls to ground replies in memory — applies its own filters instead (SQL `status = 'active'` and its own `is_past` expiry check) and does not select the `sensitivity` column, so it applies no sensitivity ceiling. A repo-wide search was not possible here (GitHub code search requires sign-in; the GitHub API returned rate-limited), so the "no caller" statement covers only the files listed above — see Review notes.

## Tests that cover it

No dedicated test for `filter_for_prompt` was found. The checked candidate filenames under `tests/unit/` (`test_memory_retrieval_filter.py`, `test_memory_filter.py`, `test_memory_sensitivity.py`, `test_memory_prompt_filter.py`, `test_recall_memories.py`, `test_knowledge_recall.py`) all return 404 at base `35575ad`, except `test_memory_recall.py`, which exists and tests `recall_memories` from `app/services/knowledge.py` (`test_filters_to_active_only_in_sql`, `test_ranks_relevant_memory_first_and_limits`, `test_drops_low_similarity_results`, `test_empty_query_returns_all_within_limit`) — it does not import `filter_for_prompt`. Tests were read only, never run; no test result is claimed here.

## Related files

- `apps/api/app/helpers.py` — `is_past`, the expiry check `filter_for_prompt` relies on.
- `apps/api/app/services/knowledge.py` — `recall_memories`, the chat-grounding recall path that applies its own active/expiry filtering instead of this module.
- `apps/api/app/main.py` — the `memory_items` table is written with `status`, `sensitivity`, and `expires_at` columns (see the `INSERT INTO memory_items` statements), which are the fields this filter reads.
