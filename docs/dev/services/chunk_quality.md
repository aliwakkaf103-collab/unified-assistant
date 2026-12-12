# chunk_quality — document chunking quality check

Source: `apps/api/app/services/chunk_quality.py` (34 lines, base `35575ad`).
E09. Pure function, no I/O: it reads nothing (no database, files, or
environment) and writes nothing. It takes a list of chunk strings and
reports which chunks will retrieve badly.

## What it does

`check_chunks` inspects each chunk and returns a report dict. The module
docstring states its purpose: "E09 Document chunking quality check: report
chunks that will retrieve badly."

## Entry points

### `check_chunks(chunks, *, min_chars=MIN_CHARS, max_chars=MAX_CHARS)`

The only function in the module. `MIN_CHARS` is 40 and `MAX_CHARS` is 4000.
It returns a dict with four keys:

- `total` — number of chunks passed in (`len(chunks)`).
- `issues` — list of per-chunk issue dicts, each with `index` and `issue`.
- `ok` — `True` when `issues` is empty.
- `good_ratio` — `(total - bad) / total` rounded to 3 decimals, where `bad`
  is the number of distinct chunk indices with at least one issue; `1.0`
  when the input list is empty.

Issue kinds, in the order `check_chunks` checks them per chunk:

| Issue | Condition in `check_chunks` |
| --- | --- |
| `empty` | Chunk is empty after `.strip()`; no further checks for that chunk. |
| `too_short` | Stripped length `< min_chars` (default 40); dict also carries `chars`. |
| `too_long` | Stripped length `> max_chars` (default 4000); dict also carries `chars`. |
| `replacement_characters` | Body contains one or more `\ufffd` characters. |
| `duplicate_of` | SHA-256 of the normalised body matches an earlier chunk; dict carries `of` with the first chunk's index. |

Duplicate normalisation in `check_chunks`: `" ".join(body.split()).lower()`,
so duplicates are detected case-insensitively and across whitespace
differences. A chunk with several issues appears once per issue in
`issues`, but counts once toward `good_ratio` because `bad` is a set of
indices.

## Callers

No production caller was found at base `35575ad`. Checked and found no
reference to `chunk_quality` or `check_chunks` in: `apps/api/app/main.py`,
`apps/api/app/services/knowledge.py`,
`apps/api/app/services/memory_embedding_backfill.py`,
`apps/api/app/document_cascade.py`, `apps/api/app/documents_reindex.py`,
`apps/api/app/knowledge_citations.py`, `apps/api/app/memory_import.py`,
`apps/api/app/memory_bulk_api.py`, `apps/api/app/documents_tags.py`, and
`apps/worker/worker/documents.py`. Note that `documents.py` chunks
documents itself with its own `chunk_segments` and does not call
`check_chunks`. The only known consumer is the unit test below.

## Tests

`tests/unit/test_chunk_quality_e09.py` imports `check_chunks` from
`app.services.chunk_quality` and covers it with `TestChunks`:

- `test_clean` — two in-range chunks give `ok` true and `good_ratio` 1.0.
- `test_issues_detected` — one input exercises all five issue kinds
  (`empty`, `too_short`, `duplicate_of`, `too_long`,
  `replacement_characters`) and asserts `ok` is false.
- `test_empty_list` — `check_chunks([])` gives `good_ratio` 1.0.

Tests were read, not run; no test result is claimed here.
