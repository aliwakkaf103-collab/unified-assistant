# `scripts/check_api_endpoints_drift.py`

Fails when `docs/API_ENDPOINTS.generated.md` is stale against the live app.

## What it does

Imports the FastAPI app, renders the endpoint table with `gen_api_reference.render` (`check_api_endpoints_drift.py:38`, `gen_api_reference.py:22`) and compares it to the committed file, ignoring trailing newlines (`:34`). On a match it prints the operation count. On a mismatch it prints up to 40 lines of unified diff and tells you to regenerate (`:44-55`).

## Usage

```
python scripts/check_api_endpoints_drift.py [path]
```

## Arguments

- `path` (optional, first positional): file to compare. Default `docs/API_ENDPOINTS.generated.md` (`:33`).
- Sets `DATABASE_URL` to a temp sqlite file and `APP_ENV=development` if unset (`:27-28`).

## Exit codes

- `0`: file matches (`:38`).
- `1`: file missing or stale (`:56`). Fix: `python scripts/gen_api_reference.py`, then commit.

## Reads

- The committed endpoint doc.
- `app.openapi()` from `app.main` (needs API dependencies installed).

## Writes

Nothing in the repo. The default sqlite path is `/tmp/a30_check_api_endpoints_drift.db` (`:27`).

## Called by

- CI: step "B115 API_ENDPOINTS.generated.md is fresh" in `.github/workflows/a30-docs-check.yml`; the script is also in that workflow's path filter.
- Test: `tests/unit/test_api_endpoints_drift_b115.py`.
- Docs: `docs/BACKLOG.md` item B115.

Citations are `file:line` against this tree; line numbers drift, so search for the named function if one has moved.
