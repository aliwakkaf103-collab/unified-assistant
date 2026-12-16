# `scripts/secret_scan.py`

Developer page for `scripts/secret_scan.py` (86 lines), read at base commit `0ac4617a`. Scans the added lines of a git diff for credential-shaped strings (task I03). Used by the pre-push hook.

## What it does

`RULES` (lines 20 to 30) holds nine regular expressions: `github-token`, `openai-style-key`, `google-api-key`, `google-oauth-secret`, `aws-access-key`, `slack-token`, `private-key-block`, `render-api-key` and `assigned-secret` (a password, secret, api key or token name assigned a quoted value of 12 or more characters).

- `scan_lines()` (line 35) skips any line containing `secret-scan:allow` (`ALLOW_MARK`, line 31). For `assigned-secret` it also skips a match containing a placeholder hint such as `example`, `changeme`, `your-`, `dummy`, `xxxx`, `<` or `test` (`PLACEHOLDER_HINTS`, line 32).
- `scan_diff()` (line 50) reads a unified diff, tracks new-file line numbers from the `@@` header, and scans only `+` lines.
- `main()` (line 69) takes the diff from stdin with `--stdin`, or runs `git diff --unified=0 <range>` where the range is `--range` or `origin/main..HEAD`.

Output is `SECRET? <file>:<line> rule=<name>` per hit. The matched text is never printed. Exit 1 with a stderr message when anything matched, else prints `secret scan clean` and exits 0.

## Who calls it

`scripts/githooks/pre-push` runs it with `--range @{u}..HEAD`, or `origin/main..HEAD` when there is no upstream (hook lines 6 to 8). The hook is installed with `git config core.hooksPath ...` (hook line 2). It is also named in `docs/OPERATOR_RUNBOOK.md` and `docs/handover/MONTHLY_ROUTINE.md`. No workflow runs it.

## Tests

`tests/unit/test_secret_scan_i03.py` (cases not read).

## Limits

It checks only lines added in the range, so a secret already in history is not found. A push with `--no-verify` skips the hook (hook comment, line 3). Rule coverage is limited to the nine patterns above.
