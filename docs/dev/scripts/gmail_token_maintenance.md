# `scripts/gmail_token_maintenance.py`

Entry point that refreshes Gmail send tokens and notifies the owner when a reconnect is needed.

## What it does

Calls `run_gmail_token_maintenance()` from `app.services.gmail_token_maintenance` (`gmail_token_maintenance.py:27`) and prints its counters as one JSON line (`:29-30`). The refresh logic lives in the service, not in this script (`:1-11`).

## Usage

```
python scripts/gmail_token_maintenance.py
```

## Arguments

None. Needs the API environment (`DATABASE_URL` and the Google OAuth settings) to be present.

## Exit codes

- `0` after a run, even if individual refreshes failed; failures show in the counters (`:31`, docstring `:9-10`).
- A broken import environment raises and exits non-zero.

## Reads

- OAuth connection rows through the service.

## Writes

- Refreshed tokens and owner notifications, through the service.

## Called by

- Intended for a daily cron (`:4-7`). No cron entry exists in `render.yaml` or a workflow in this tree; `docs/GOOGLE_OAUTH_PUBLISH_CHECKLIST.md` (around line 51) lists it as a step.
- Tests: `tests/unit/test_gmail_token_maintenance.py`, `tests/unit/test_worker_gmail_maintenance.py`.

Citations are `file:line` against this tree; line numbers drift, so search for the named function if one has moved.
