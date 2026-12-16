# Memory curation service

Source: `apps/api/app/services/memory_curation.py` (116 lines, base commit `35575ad`).
Pure decision logic — no database access, no HTTP, no LLM calls. The only
import outside the standard library is `cosine_similarity` from
`providers.embeddings`.

## What it does

Automatic memory curation replaces the manual approve/reject queue for
clear-cut cases (module docstring, citing the owner's directive of Dec 2, 2026):
facts that are clearly valuable and conflict-free go active immediately;
genuine conflicts, sensitive items and low-confidence extractions stay in
the review queue; exact/semantic duplicates and noise are rejected
automatically. Every automatic decision is recorded in the item's
provenance and the audit log, and the owner can override any of it through the
existing approve/reject/delete endpoints.

`decide_candidate()` is the single decision function. It returns
`{"decision": "promote" | "review" | "reject", "reason": str,
"conflict_with_id": str | None}`. The checks run in this order:

1. Noise — `is_noise()` rejects content that is empty, shorter than
   `_MIN_CONTENT_CHARS` (12 characters after normalisation), digits or
   punctuation only, or matching `_NOISE_RE` (English/Arabic greetings and
   filler such as "hi", "thanks", "مرحبا", "شكرا", "تمام"). Reason
   `"noise"`.
2. Exact duplicate — same normalised subject and same normalised content
   as an active item. Reason `"duplicate-of-active"`.
3. Conflict — same normalised subject but different content from an active
   item. Stays in review, with `conflict_with_id` set to the first matching
   active item's id. Reason `"conflict-with-active"`.
4. Near-duplicate — when the candidate has an embedding, any active item
   whose embedding has `cosine_similarity` above `_DUP_THRESHOLD` (0.85,
   "same value the chat extraction path uses for near-duplicates").
   Reason `"near-duplicate-of-active"`.
5. Sensitive — `sensitivity` of `"confidential"` or `"restricted"` stays
   in review (default sensitivity `"internal"` when unset). Reason
   `"sensitive"`.
6. Low confidence — `confidence` below `min_confidence_for(category)`.
   Stays in review. Reason `"low-confidence"`.
7. Otherwise promote. Reason `"clear-fact"`.

Normalisation is `_normalize()`: strip, collapse whitespace, lowercase.
Comparison is therefore case- and whitespace-insensitive, but not
punctuation-insensitive beyond the noise pattern.

## Entry points

| Function | Purpose |
| --- | --- |
| `auto_curate_enabled()` | Kill switch. Reads `A30_MEMORY_AUTOCURATE`, default `"true"`; accepts `1`/`true`/`yes`/`on` (case-insensitive). |
| `min_confidence()` | Base confidence floor. Reads `A30_MEMORY_AUTOCURATE_MIN_CONFIDENCE`, default `0.65`; invalid values fall back to `0.65`; result clamped to `[0.0, 1.0]`. |
| `min_confidence_for(category)` | Per-category floor: base floor plus `_CATEGORY_FLOOR_DELTA` — `preference` −0.10, `profile` −0.05, `task` +0.10, anything else 0.0. Overridable per category with `A30_MEMORY_MIN_CONFIDENCE_<CATEGORY>` (non-alphanumeric characters in the category become `_`); invalid override values are ignored and the computed floor is used. Result clamped to `[0.0, 1.0]`. |
| `is_noise(content)` | Noise test described above. |
| `decide_candidate(*, subject, content, confidence, sensitivity, embedding, active_items, coerce_embedding, category="")` | The decision function. `active_items` is a list of rows with keys `subject`, `category`, `content`, `embedding` (JSON string or list); `coerce_embedding` converts a stored embedding to a float list. |

## Callers (in `apps/api/app/main.py`)

The service itself touches no storage. All persistence lives in `main.py`:

- `create_memory_item()` — `POST /api/v1/memory/items` (line 3925).
  After inserting the candidate and enqueueing a
  `memory.candidate_created.v1` outbox event, it calls
  `_apply_auto_curation()` and maps the decision to the final status:
  `promote` → `active`, `reject` → `rejected`, `review` → stays
  `candidate`. The response includes the `auto_curation` outcome.
- `_extract_memory_candidates()` (line 3428) — runs after a chat reply
  succeeds (called at line 3860 in the chat send path). Each extracted
  candidate is inserted and then passed through `_apply_auto_curation()`
  (line 3541).
- `auto_curate_memory()` — `POST /api/v1/memory/auto-curate` (line 4043,
  requires `memory:approve`). Sweeps queued candidates oldest-touched
  first, at most 50 per call (`batch_cap = 50`, one extra row fetched to
  set `has_more`), calling `_apply_auto_curation()` on each and returning
  `{processed, promoted, rejected, kept, items, has_more}`.
- `_apply_auto_curation()` (line 3356, in `main.py`, not in this module)
  is the glue: it returns `review`/`disabled` when curation is off,
  `review`/`not-a-candidate` when the item is not a `candidate`, and
  `review`/`curation-error` on any exception — curation failure never
  raises and leaves the item queued for manual review. It loads the
  comparison set with `_load_active_memory_items()`: active items for the
  tenant, most recently updated first, capped by
  `MEMORY_CURATION_ACTIVE_LIMIT` (default 500, clamped to 1–5000).

## What it reads and writes

The module itself reads only environment variables (listed above) and the
`active_items` rows and `embedding` passed in by the caller. It writes
nothing.

Through `_apply_auto_curation()` in `main.py`, a decision writes to
`memory_items`:

- `review` — status stays `candidate`; `provenance` gains
  `auto_curated: true` and `auto_curation: {decision: "review", reason,
  at}`; `conflict_with_id` is set when the outcome names one.
- `promote` / `reject` — status becomes `active` / `rejected`;
  `provenance` gains `auto_curated: true` and
  `auto_curation: {decision, reason, at}`; `reviewed_at` and `updated_at`
  are set. An outbox event `memory.auto_curated.v1` (source `ai.memory`)
  is enqueued, and an audit event `memory.auto_promote` /
  `memory.auto_reject` is recorded with actor `memory-auto-curation`.

## Configuration

| Variable | Default | Used by |
| --- | --- | --- |
| `A30_MEMORY_AUTOCURATE` | `true` | `auto_curate_enabled()` |
| `A30_MEMORY_AUTOCURATE_MIN_CONFIDENCE` | `0.65` | `min_confidence()` |
| `A30_MEMORY_MIN_CONFIDENCE_<CATEGORY>` | — (computed floor) | `min_confidence_for()` |
| `MEMORY_CURATION_ACTIVE_LIMIT` | `500` | `_load_active_memory_items()` in `main.py` |

## Tests that cover it

Tests were read, not run. No test result is claimed here.

- `tests/unit/test_memory_autocuration.py` —
  `TestMemoryAutoCuration`, 9 tests through the API (`TestClient`):
  `test_01_clear_fact_auto_promotes`,
  `test_02_exact_duplicate_not_recreated`,
  `test_03_near_duplicate_rejected`,
  `test_04_conflict_stays_in_review`,
  `test_05_low_confidence_stays_in_review`,
  `test_06_sensitive_stays_in_review`, `test_07_noise_rejected`,
  `test_08_sweep_endpoint_processes_queue` (posts to
  `/api/v1/memory/auto-curate`), `test_09_owner_can_still_override`.
- `tests/unit/test_memory_curation_tuning_e01.py` —
  `TestCurationTuning`, 3 tests calling `decide_candidate`,
  `is_noise` and `min_confidence_for` directly:
  `test_new_noise_forms`, `test_category_floor`,
  `test_env_override_and_backward_compat`.
