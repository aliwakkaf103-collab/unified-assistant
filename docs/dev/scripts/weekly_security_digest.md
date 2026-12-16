# `scripts/weekly_security_digest.py`

Developer page for `scripts/weekly_security_digest.py` (34 lines), read at base commit `0ac4617a`. Entry point that builds the 7-day security digest and emails it to the owner (task B10).

## What it does

`main()` (line 25) imports `send_weekly_digest` from `app.services.security_digest` and calls it. It prints one JSON line with `stats`, `channel` and `error` (line 29) and returns 0. It does not return a failure code for a mail problem, so a misconfigured run does not fail the job (docstring; the workflow comment at lines 5 and 6 says the same).

`send_weekly_digest()` (`apps/api/app/services/security_digest.py` line 102) picks the recipient from the argument, then `A30_DIGEST_TO`, then `A30_MAIL_FROM` (line 107). With none set it returns `channel: "none"` and the error "no recipient: set A30_DIGEST_TO or A30_MAIL_FROM" (line 109).

## Inputs

The database (`DATABASE_URL`) and mail settings, read by the service. The workflow passes `DATABASE_URL`, `A30_DIGEST_TO` and the `SMTP_*` values from repository secrets (workflow lines 44 to 50).

## Who calls it

`.github/workflows/a30-weekly-digest.yml`, last step `python scripts/weekly_security_digest.py` (line 62). The workflow is `workflow_dispatch` only; its weekly cron (`0 6 * * 1`) is commented out until the secrets exist (workflow lines 3 to 10). See also `docs/dev/CI_WORKFLOW_MAP.md`.

## Tests

No test of the script itself. `tests/unit/test_security_digest.py` covers the service (cases not read).

## Not verified

Whether the digest has ever been sent.
