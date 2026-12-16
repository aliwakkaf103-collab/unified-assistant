# `scripts/gen_api_reference.py`

Regenerates `docs/API_ENDPOINTS.generated.md` from the live app.

## What it does

`render` (`gen_api_reference.py:22`) groups `app.openapi()` operations by first tag, sorted by path and method (GET, POST, PUT, PATCH, DELETE; `:19`), and emits a table with method, path, summary and an Auth column that is `yes` when the operation declares `security` (`:28-44`). `main` (`:48`) writes the result.

## Usage

```
python scripts/gen_api_reference.py [output.md]
```

## Arguments

- `output.md` (optional): default `docs/API_ENDPOINTS.generated.md` (see `main`).
- Sets `DATABASE_URL` to `/tmp/a30_gen_api_reference.db` and `APP_ENV=development` if unset (`:49-50`).

## Exit codes

- `0` after writing (`:56`).

## Reads

- The live FastAPI app.

## Writes

- The output file (overwrites).

## Called by

- Manual, after routes change. `check_api_endpoints_drift.py` reuses `render` and fails CI when the committed file differs (`.github/workflows/a30-docs-check.yml`).
- Test: `tests/unit/test_gen_api_reference_j03.py`.

## Notes

The generated file says "Do not edit by hand" (`:36`). Fix drift by rerunning this script.

Citations are `file:line` against this tree; line numbers drift, so search for the named function if one has moved.
