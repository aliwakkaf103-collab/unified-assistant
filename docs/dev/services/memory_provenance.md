# memory_provenance — service

- Module: `apps/api/app/services/memory_provenance.py`
- Base commit: `35575ad`
- Scope: E07 source-provenance display — turns one memory row's raw
  `source` / `provenance` fields into a short Arabic/English label plus
  notes and a confidence percentage.

## What it does

`describe_provenance` takes a memory row (a plain dict, as read from the
`memory_items` table) and returns a display-ready dict. It does no I/O:
no database access, no HTTP calls, no writes. It is a pure function over
the row it is given.

## Entry points

- `describe_provenance(row, *, lang="ar")` — the only public function in
  the module. `lang="ar"` selects the Arabic label (index 0 of each label
  pair); any other value selects the English label (index 1).
- `_SOURCE_LABELS` — module-level table mapping a `source` value to an
  `(Arabic, English)` label pair. Known sources: `chat` ("من المحادثة" /
  "From chat"), `chatgpt-import` ("مستورد من ChatGPT" / "Imported from
  ChatGPT"), `user-correction` ("تصحيح منك" / "Corrected by you"),
  `manual` ("أضفته يدويا" / "Added manually"), `document` ("من مستند" /
  "From a document"). An unknown source is used verbatim as its own label
  in both languages.

## What `describe_provenance` returns

`describe_provenance` returns a dict with four keys:

- `source` — `str(row.get("source") or "unknown")`.
- `label` — the `_SOURCE_LABELS` entry for that source, or the source
  itself when it is not in the table.
- `notes` — a list of zero or more short strings, built in this order:
  1. If `provenance["auto_curation"]` is a dict with a `decision`, a
     "قرار تلقائي: …" / "Auto decision: …" note with the decision and
     its `reason`. This is the `auto_curation` object written by
     `main.py` when auto-curation reviews a candidate memory item.
  2. If `provenance["correction"]` is a dict with an `of`, a "يصحح
     العنصر …" / "Corrects item …" note naming the corrected item.
  3. If the row has a `supersedes_id` and there is no `correction`
     entry, a "يحل محل …" / "Replaces …" note naming the superseded
     item.
- `confidence_pct` — `int(round(float(row.get("confidence") or 0) * 100))`,
  i.e. the row's 0–1 `confidence` as a 0–100 integer.

## What it reads and writes

Reads (from the `row` dict passed in, via `describe_provenance`):

- `row["source"]`, `row["provenance"]`, `row["confidence"]`,
  `row["supersedes_id"]`.
- Inside `provenance`: `auto_curation.decision`, `auto_curation.reason`,
  `correction.of`.

Reads (from another module):

- `parse_json_field` from `app.helpers` — parses the `provenance` field,
  which may arrive as a JSON string or an already-parsed dict; defaults
  to `{}` when absent. (Defined in `apps/api/app/helpers.py`.)

Writes: none. The module holds no state beyond the `_SOURCE_LABELS`
constant and mutates nothing it is given.

## Callers

No caller of `describe_provenance` (or importer of
`app.services.memory_provenance`) was found in the files checked at base
`35575ad`: `apps/api/app/main.py`, `apps/api/app/memory_versions.py`,
`apps/api/app/memory_bulk_api.py`, `apps/api/app/memory_import.py`,
`apps/api/app/services/memory_curation.py`,
`apps/api/app/services/memory_export.py`, `apps/api/app/memory_pins.py`,
and `apps/api/app/helpers.py`. See Review notes for the limits of that
check — a repo-wide search was not possible, so a caller elsewhere in
the tree cannot be ruled out.

Related producers of the data it displays (checked, not callers):

- `main.py` writes `provenance["auto_curation"]` (`{"decision",
  "reason", "at": now}`) when auto-curation reviews a candidate memory
  item, and writes `provenance` on memory-item insert. That is the
  `auto_curation` object `describe_provenance` surfaces as a note.

## Tests that cover it

No dedicated test file for this module was found at base `35575ad`.
The following paths were probed and all returned 404:

- `apps/api/tests/test_memory_provenance.py`
- `apps/api/tests/services/test_memory_provenance.py`
- `apps/api/tests/test_memory.py`
- `tests/test_memory_provenance.py`
- `apps/api/tests/test_memory_curation.py`
- `apps/api/tests/test_memory_versions.py`
- `apps/api/tests/test_memory_import.py`
- `apps/api/tests/test_services.py`
- `apps/api/tests/test_e07.py`
- `apps/api/test_memory_provenance.py`

No test was run for this page, and no test result is claimed.
