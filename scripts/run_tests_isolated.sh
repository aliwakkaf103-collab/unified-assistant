#!/usr/bin/env bash
# Each test module sets DATABASE_URL/APP_ENV/A30_LOCKDOWN at import time, so a
# single pytest process mixes them up (order-dependent 401/503 failures). Run
# every file in its own process instead; exits non-zero if any file fails.
set -u
export APP_ENV=development A30_LOCKDOWN=false
fail=0
for f in $(find tests -name 'test_*.py' | sort); do
  out=$(python -m pytest -q "$f" 2>&1 | tail -1)
  case "$out" in *failed*|*error*) echo "FAIL $f: $out"; fail=1;; *) echo "ok   $f: $out";; esac
done
exit $fail
