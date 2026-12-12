# `scripts/pre_push_gate.sh`

Developer page for `scripts/pre_push_gate.sh` (9 lines), read at base commit `0ac4617a`. The local test gate. It costs no CI minutes.

## What it does

Run from the platform root (comment, line 2). With `set -e` (line 3) it stops at the first failure:

1. In `apps/web`: `npx tsc --noEmit` then `npx vitest run` (line 4).
2. Splits `tests/unit/test_*.py` into two lists by line number parity and writes them to `/tmp/h1.txt` (even lines) and `/tmp/h2.txt` (odd lines) (lines 5 and 6).
3. Runs `python -m pytest -q` on each half with `-p no:cacheprovider` (lines 7 and 8).
4. Prints `GATE_OK` (line 9).

## Limits

- It only covers `tests/unit/`. Other test folders (for example e2e under `apps/web/tests`) are not run.
- It uses the `python` on `PATH` and does not set `PYTHONPATH`; the unit tests set up their own paths (see the header of `tests/unit/test_operator_runbook_j04.py`).
- The fixed `/tmp/h1.txt` and `/tmp/h2.txt` names mean two runs at once would overwrite each other's lists.
- It does not run playwright.

## Who calls it

Nobody automatically. `README.md` (line 36) calls it the approved local gate. It is also named in `docs/OPERATOR_RUNBOOK.md`, `docs/RUNBOOK_QUICKSTART.md` (line 16) and `docs/dev/DEPLOY_CHECKLIST.md`.

## Not verified

Run time and whether the odd/even split balances the load.
