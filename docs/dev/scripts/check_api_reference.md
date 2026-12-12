# `scripts/check_api_reference.py`

Checks that every endpoint path in `docs/API_REFERENCE.md` exists in `openapi.yaml`.

## What it does

Collects paths from backtick spans in the doc (`doc_paths`, `check_api_reference.py:47`) and from the `paths:` block of `openapi.yaml` (`openapi_paths`, `:31`). Placeholder names are collapsed to `{}` (`norm`, `:26`), and the `/api/v1` prefix is added when the doc omits it. Paths in the doc but not in the spec are drift. Spec paths the doc does not mention are only counted, because the doc is a curated subset (`:64-78`). It does not compare methods or summaries.

## Usage

```
python scripts/check_api_reference.py
```

## Arguments

None.

## Exit codes

- `0`: every documented path exists in the spec (`:78`).
- `1`: at least one documented path is missing (`:76`).

## Reads

- `openapi.yaml` and `docs/API_REFERENCE.md` (`:20-21`).

## Writes

Stdout only.

## Called by

- CI: step "API reference vs openapi.yaml" in `.github/workflows/a30-docs-check.yml`.
- Docs: `docs/API_REFERENCE.md`, `docs/BACKLOG.md`.

## Notes

No unit test imports this script. The generated endpoint doc is checked separately by `check_api_endpoints_drift.py`.

Citations are `file:line` against this tree; line numbers drift, so search for the named function if one has moved.
