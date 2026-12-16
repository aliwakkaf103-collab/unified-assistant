# `scripts/ar_copy_audit.py`

Read-only audit of Arabic against English UI strings.

## What it does

Reads `apps/web/src/i18n/translations.ts`, finds the `ar` and `en` blocks (`ar_copy_audit.py:16-18`) and parses `key: "value"` lines (`block`, `:7`). It prints counts and the first 60 rows for each finding: keys missing on either side, Arabic equal to English, Latin words outside an allow-list (`ALLOW`, `:20`), Eastern-Arabic digits, `{placeholder}` mismatches, empty values, and leading or trailing spaces (`:22-33`). It edits nothing.

## Usage

```
python scripts/ar_copy_audit.py        # run from the project root; the path is relative
```

## Arguments

None.

## Exit codes

- `0` after printing. There is no failure exit; read the counts. A missing file raises.

## Reads

- `apps/web/src/i18n/translations.ts` (relative path in the `src = open(...)` line).

## Writes

Stdout only.

## Called by

- Manual. `../../../../../../../03_Archive/A30_AI_Executive/docs-history/AR_RTL_AUDIT_2026-12-04.md` records a run.
- No unit test imports this script (it runs at import time).

## Notes

Run it from the `AI-Platform` directory because the path is relative. Multi-line or template-literal values may not parse.

Citations are `file:line` against this tree; line numbers drift, so search for the named function if one has moved.
