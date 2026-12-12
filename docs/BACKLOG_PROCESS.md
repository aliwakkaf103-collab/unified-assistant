# Backlog process (B001 to B110)

Standing order from the owner (voice 61280415, 2026-12-05 02:49): the A30 backlog must keep moving. The list lives in `BACKLOG.md` (owned by the lead).

## Lanes
Front 2 UI (B001-B030), Front 4 Performance (B031-B050), Front 1 Security (B051-B070), Tests and CI (B071-B090, lead), Front 3 Docs (B091-B110). Only the lead merges and deploys.

## Rules for a task
1. Work on a branch named `b7/...` (or the lane's prefix). Never push to main.
2. A task is done only when the patch includes a test and the gate passes (tsc, vitest, pytest). For docs the test is `tests/unit/test_docs_b7.py`.
3. Report: branch, commit, what changed, gate result, live proof if any. Never claim untested success.
4. Free tier only. No secrets in files, logs or messages.

## Counter
`done_total` counts finished tasks. At 25 the lead freezes, reviews, fixes and publishes. When a lane runs low, add real new tasks to the list instead of idling. Standing rule (owner's standing order, 2026-12-05): the backlog keeps 100 or more open items at all times; the proposed B111-B140 batch lives in `BACKLOG.md`.
