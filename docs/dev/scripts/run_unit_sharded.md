# `scripts/run_unit_sharded.sh`

Developer page for `scripts/run_unit_sharded.sh` (49 lines), read at base commit `0ac4617a`. Sharded and parallel variant of `run_tests_isolated.sh`. Same one-process-per-file isolation.

## What it does

Usage (header, lines 6 to 13): `bash scripts/run_unit_sharded.sh [shards] [index]`. With no arguments it runs every file (`N=1`, `I=0`, lines 17 and 18).

- `cd` to the platform root (line 15). `JOBS` defaults to `nproc` or 1 (line 19). `TEST_ROOT` defaults to `tests` (line 20).
- Exports `APP_ENV=development`, `A30_LOCKDOWN=false` and prepends the repo packages (`apps/api`, `apps/worker`, four `packages/*`, `apps/skill_runner`) to `PYTHONPATH`, keeping any existing value after them (lines 21 to 24).
- Validates arguments: non-digits give exit 2 with a usage line, and an index not below the shard count gives exit 2 (lines 25 to 26).
- `run_one()` (line 32) runs `python3 -m pytest -q <file>`, takes the last output line, and records `FAIL` when it contains `failed` or `error`, else `ok`. Results go to a temp directory removed on exit (lines 28 to 30).
- File selection (line 43): sorted `test_*.py` files, keeping those where `(line number - 1) % N == I`, run through `xargs -P $JOBS`.
- Ends with `SUMMARY shard I/N: P passed, F failed, T files` and exits 1 if any failed (lines 46 to 49).

## Who calls it

No workflow. Named in `docs/OPERATOR_RUNBOOK.md` (the `4 0` to `4 3` loop), `docs/RUNBOOK_QUICKSTART.md` and `docs/dev/TEST_SUITE_MAP.md`.

## Tests

None found for this script.

## Not verified

Not run for this page. The shard split is by file order, not by run time.
