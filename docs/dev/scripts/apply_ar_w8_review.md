# `scripts/apply_ar_w8_review.py`

Applies the approved Wave 8 Levantine Arabic wording to `translations.ts`.

## What it does

Parses the table rows in `docs/ar-w8-levantine-review.md` (`parse_rows`, `apply_ar_w8_review.py:25`, text before `## Already fine`). For each key, `apply` (`:30`) edits only the `ar` block, only when the current value still equals the table's Current column exactly once, and only when `{tokens}` match. Otherwise it records a problem. Dry run by default.

## Usage

```
python3 scripts/apply_ar_w8_review.py                      # dry run
python3 scripts/apply_ar_w8_review.py --skip w8Print,w8GoHome --apply
```

## Arguments

- `--apply`: write `translations.ts` (`:53`).
- `--skip KEYS`: comma-separated keys to leave out (`:54`).

## Exit codes

- `0`: no problems; with `--apply` the file was written (`:65`).
- `1`: at least one problem (token mismatch, or current value not found exactly once). Nothing is written (`:61-62`).

## Reads

- `docs/ar-w8-levantine-review.md`, `apps/web/src/i18n/translations.ts`.

## Writes

- `translations.ts`, only with `--apply`.

## Called by

- Manual, after the owner approves. `docs/ar-w8-confirm-list.md` gives the approval phrasing and the run command.
- Test: `tests/unit/test_apply_ar_w8_review.py`.

## Notes

Rerunning after a successful apply reports problems, because the Current values no longer match. That is the intended guard.

Citations are `file:line` against this tree; line numbers drift, so search for the named function if one has moved.
