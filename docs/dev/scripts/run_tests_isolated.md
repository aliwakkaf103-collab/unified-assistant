# `scripts/run_tests_isolated.py`

Developer page for `scripts/run_tests_isolated.py` (76 lines) and `scripts/run_tests_isolated.sh` (12 lines), read at base commit `0ac4617a`. Runs every test file in its own pytest process. This page covers the Python runner (task H09) and the shell script it replaces.

## Why one process per file

Test modules set `DATABASE_URL`, `APP_ENV` and `A30_LOCKDOWN` when imported, so one shared process mixes them up. The shell script's header says this gives order-dependent 401 and 503 failures (`run_tests_isolated.sh` lines 1 to 4). `.github/workflows/a30-source-validation.yml` notes that its single pytest run depends on `tests/conftest.py` and `tests/unit/conftest.py` for the same isolation.

## `run_tests_isolated.py`

- `build_env()` (line 27) prepends `apps/api`, `apps/worker`, `apps/skill_runner` and the four `packages/*` directories to `PYTHONPATH` (`PKG_DIRS`, line 24) and sets `APP_ENV=development`, `A30_LOCKDOWN=false`.
- `discover()` (line 34) finds `test_*.py` under `--tests-dir` (default `tests`), optionally filtered by `--only` substring.
- `run_one()` (line 49) runs `python -m pytest -q <file>` and classifies the result with `classify()` (line 39): `error` when pytest is missing, `pass` for code 0, `empty` for code 5 (nothing collected), else `fail`.
- `main()` (line 56) runs files with `-j N` threads (default 1), prints `RESULT file: last line`, then a JSON summary `{files, passed, not_passed}`. Exit 1 when any file did not pass or no files were found (line 72).

Unlike the shell script, it fails when pytest is missing and counts an empty file as not passed.

## `run_tests_isolated.sh`

Sets `APP_ENV` and `A30_LOCKDOWN`, loops over `find tests -name 'test_*.py' | sort` one file at a time, takes the last pytest output line, and marks a file `FAIL` when that line contains `failed` or `error` (lines 5 to 11). Exit code is 1 if any file failed (line 12). It does not set `PYTHONPATH`; the caller must (see `docs/OPERATOR_RUNBOOK.md`).

## Who calls it

- `.github/workflows/a30-isolated-tests.yml` runs `python scripts/run_tests_isolated.py -j 2` (line 26). The workflow is `workflow_dispatch` only, so it runs on demand.
- `scripts/run_unit_sharded.sh` is the sharded variant; see [run_unit_sharded.md](run_unit_sharded.md).
- `docs/OPERATOR_RUNBOOK.md` names the shell script; `tests/unit/test_operator_runbook_j04.py` checks that it exists.

## Tests

`tests/unit/test_run_tests_isolated_h09.py`: `test_classify`, `test_env_sets_paths`, `test_end_to_end_on_temp_tree`, `test_no_tests_is_failure`, `test_only_filter`. The shell script has no test other than the existence check.

## Not verified

Run time. The two scripts were not run side by side to compare results.
