#!/usr/bin/env bash
# Sharded variant of run_tests_isolated.sh: same one-process-per-test-file isolation,
# but the file list can be split into shards (so each call fits a short time limit) and
# files can run in parallel. No test or production behavior changes.
#
# Usage (from AI-Platform/):
#   bash scripts/run_unit_sharded.sh                 # every file, JOBS parallel (default: CPU count)
#   bash scripts/run_unit_sharded.sh 4 0             # shard 0 of 4 (files whose index % 4 == 0)
#   for i in 0 1 2 3; do bash scripts/run_unit_sharded.sh 4 $i || echo "shard $i failed"; done
# Env: JOBS=<n> parallel files per call; TEST_ROOT=<dir> (default tests).
# Exit code: 0 when every file in the shard passed, 1 otherwise. Prints a FAIL line per
# failing file and a one-line summary: "SUMMARY shard i/N: P passed, F failed, T files".
# PYTHONPATH gets the repo packages prepended (an existing value is kept after them).
set -u
cd "$(dirname "$0")/.."
ROOT_DIR="$PWD"
N="${1:-1}"
I="${2:-0}"
JOBS="${JOBS:-$(nproc 2>/dev/null || echo 1)}"
TEST_ROOT="${TEST_ROOT:-tests}"
export APP_ENV=development A30_LOCKDOWN=false
# Repo packages always come first; any PYTHONPATH already set is kept after them.
PYTHONPATH="$ROOT_DIR/apps/api:$ROOT_DIR/apps/worker:$ROOT_DIR/packages/domain:$ROOT_DIR/packages/providers:$ROOT_DIR/packages/policies:$ROOT_DIR/packages/contracts:$ROOT_DIR/apps/skill_runner${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONPATH
case "$N$I" in *[!0-9]*) echo "usage: $0 [shards] [index]" >&2; exit 2;; esac
if [ "$I" -ge "$N" ]; then echo "index $I must be < shards $N" >&2; exit 2; fi

RESULTS="$(mktemp -d)"
trap 'rm -rf "$RESULTS"' EXIT
export RESULTS

run_one() {
  f="$1"
  out=$(python3 -m pytest -q "$f" 2>&1 | tail -1)
  key=$(echo "$f" | tr '/' '_')
  case "$out" in
    *failed*|*error*) echo "FAIL $f: $out" > "$RESULTS/$key.fail"; echo "FAIL $f: $out";;
    *) echo "ok   $f: $out" > "$RESULTS/$key.ok"; echo "ok   $f: $out";;
  esac
}
export -f run_one

find "$TEST_ROOT" -name 'test_*.py' | sort | awk -v n="$N" -v i="$I" '(NR-1) % n == i' \
  | xargs -r -P "$JOBS" -I{} bash -c 'run_one "$1"' _ {}

pass=$(find "$RESULTS" -name '*.ok' | wc -l)
fails=$(find "$RESULTS" -name '*.fail' | wc -l)
echo "SUMMARY shard $I/$N: $pass passed, $fails failed, $((pass + fails)) files"
[ "$fails" -eq 0 ]
