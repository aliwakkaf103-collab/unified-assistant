#!/usr/bin/env bash
# Local gate (free, no CI minutes). Run from AI-Platform: scripts/pre_push_gate.sh
set -e
(cd apps/web && npx tsc --noEmit && npx vitest run)
ls tests/unit/test_*.py | awk 'NR%2==0' > /tmp/h1.txt
ls tests/unit/test_*.py | awk 'NR%2==1' > /tmp/h2.txt
python -m pytest -q $(cat /tmp/h1.txt) -p no:cacheprovider
python -m pytest -q $(cat /tmp/h2.txt) -p no:cacheprovider
python evals/run_evals.py || true  # non-blocking bilingual evals; report lands in evals/reports/
echo GATE_OK
