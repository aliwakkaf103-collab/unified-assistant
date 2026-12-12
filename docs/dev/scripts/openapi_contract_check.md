# `scripts/openapi_contract_check.py`

Developer page for `scripts/openapi_contract_check.py` (70 lines), read at base commit `0ac4617a`. Compares the committed `openapi.yaml` with the spec the running FastAPI app generates (task J06).

## What it does

`main()` (line 60) calls `compare(load_live(), load_file())` and prints three lists with counts: `missing_from_file`, `only_in_file`, `no_summary_or_tag` (`compare()`, line 37). Operations are `(path, METHOD)` pairs for get, post, put, patch, delete (`operations()`, line 24). `undocumented()` (line 28) flags live operations with no `summary` or no `tags`.

- `load_live()` (line 46) sets `DATABASE_URL` to a temp SQLite file and `APP_ENV=development` when unset, imports `app.main.app` and returns `app.openapi()`.
- `load_file()` (line 54) reads `openapi.yaml` at the platform root with PyYAML (dev and CI only).
- `sys.path` gets the app and package directories first (lines 17 to 19), so run it from the platform root.

Exit 0 when all three lists are empty, else 1 (line 66).

## Who calls it

`.github/workflows/a30-source-validation.yml`, step "OpenAPI contract drift check (B081)" (line 80), with `PYTHONPATH` set to the app and package directories. Also named in `docs/dev/CI_WORKFLOW_MAP.md`, `docs/RUNBOOK_QUICKSTART.md` and `docs/PENTEST_CHECKLIST.md`.

## Tests

`tests/unit/test_openapi_contract_check_j06.py` (cases not read). `tests/unit/test_openapi_contract.py` is a separate test file.

## Not verified

Whether `openapi.yaml` matches the app today: the script was not run for this page.
