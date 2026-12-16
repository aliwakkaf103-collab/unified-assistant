# `scripts/smoke_with_auth.py`

Developer page for `scripts/smoke_with_auth.py` (57 lines), read at base commit `0ac4617a`. Logs in, then runs `postdeploy_smoke.py` with the token so the authenticated checks run (task H01).

## What it does

`main()` (line 42) reads `A30_SMOKE_EMAIL` and `A30_SMOKE_PASSWORD` (exit 2 when either is missing, lines 43 to 46), calls `login()` (line 26), then runs `postdeploy_smoke.py` from the same folder in a subprocess with `TOKEN` set in its environment (lines 52 and 53). Its exit code is the subprocess's exit code.

`login()` posts to `/api/v1/auth/session` and returns `data.access_token`. It raises `RuntimeError` on an HTTP error (message holds the status only, line 35) or when the response has no token, with the hint that an email code step may be required (line 38). The password and token are not printed.

## Exit codes

0 all smoke checks pass, 1 smoke failure, 2 no token (docstring).

## Inputs

`A30_SMOKE_EMAIL`, `A30_SMOKE_PASSWORD`, and `API` (default is the Pages frontend URL in code, line 24; the login request sends a browser-like `User-Agent`). The environment is passed on to `postdeploy_smoke.py`, so its `WEB`, `A30_SMOKE_WRITE_DOCS` and `A30_SMOKE_WRITE_TASKS` apply too. Use a QA account if you enable the write flags.

## Who calls it

Named in `docs/OPERATOR_RUNBOOK.md`, `docs/dev/REPO_MAP.md` and the dev API pages for `lockdown`, `onboarding_api` and `knowledge_citations`. No workflow runs it.

## Tests

`tests/unit/test_smoke_with_auth_h01.py` (cases not read).

## Not verified

Not run. An account with a login code step cannot get a token this way (line 38).
