# `scripts/render_deploy.py`

Developer page for `scripts/render_deploy.py` (56 lines), read at base commit `0ac4617a`. Triggers a Render deploy through the Render API (task H02). Dry run by default.

## What it does

`main()` (line 34) takes `--service` (required), `--clear-cache` and `--go`. `build_request()` (line 22) rejects a service id that does not start with `srv-` (raises `ValueError`) and builds `POST https://api.render.com/v1/services/<id>/deploys` with body `{"clearCache": "clear"}` or `"do_not_clear"` (lines 25 to 31). It prints the method, URL and body; without `--go` it stops with "dry run" (lines 45 to 48). With `--go` it sends the request and prints the new deploy id and status (lines 49 to 51).

`RENDER_API_KEY` is read from the environment only; if empty the script exits 2 (lines 40 to 43). The key is sent as a Bearer header and is not printed.

## Who calls it

No workflow or test other than its own. Named in `docs/OPERATIONS_RUNBOOK.md` section 2.1, `docs/OPERATOR_RUNBOOK.md`, `docs/RUNBOOK_QUICKSTART.md` and `docs/dev/DEPLOY_CHECKLIST.md`.

## Tests

`tests/unit/test_render_deploy_h02.py`: `test_request_shape`, `test_rejects_bad_service_id`, `test_dry_run_sends_nothing_and_hides_key`, `test_missing_key`.

## Not verified

Render only. The Render services are suspended (`docs/PROJECT_STATUS.md`), so the script cannot deploy the Railway mirror. It was not run against the Render API.
