# Developer pages: `scripts/` (a to m)

One page per script. Each lists what it does, arguments, exit codes, what it reads and writes, and what calls it. Run all of them from the `AI-Platform` directory unless a page says otherwise.

| Script | Purpose |
|---|---|
| [`apply_ar_w8_review.py`](apply_ar_w8_review.md) | Applies the approved Wave 8 Levantine Arabic wording to `translations.ts`. |
| [`ar_copy_audit.py`](ar_copy_audit.md) | Read-only audit of Arabic against English UI strings. |
| [`backup_export.py`](backup_export.md) | Manual JSON export of the user data tables. |
| [`check_api_endpoints_drift.py`](check_api_endpoints_drift.md) | Fails when `docs/API_ENDPOINTS.generated.md` is stale against the live app. |
| [`check_api_reference.py`](check_api_reference.md) | Checks that every endpoint path in `docs/API_REFERENCE.md` exists in `openapi.yaml`. |
| [`check_env_drift.py`](check_env_drift.md) | Compares environment variables the code reads with the keys declared in `render.yaml`. |
| [`coldstart_probe.py`](coldstart_probe.md) | Measures the cold-start time of the free-tier API with two requests. |
| [`convert_chatgpt_export.py`](convert_chatgpt_export.md) | Converts a ChatGPT data export into one markdown file per conversation. |
| [`dependency_audit.py`](dependency_audit.md) | Offline report of declared and installed dependency versions. |
| [`error_budget_report.py`](error_budget_report.md) | Turns probe results into an availability and error-budget verdict. |
| [`gen_api_reference.py`](gen_api_reference.md) | Regenerates `docs/API_ENDPOINTS.generated.md` from the live app. |
| [`gen_changelog.py`](gen_changelog.md) | Builds a changelog section from git commit subjects. |
| [`gmail_token_maintenance.py`](gmail_token_maintenance.md) | Entry point that refreshes Gmail send tokens and notifies the owner when a reconnect is needed. |
| [`import_chatgpt_export.py`](import_chatgpt_export.md) | Imports a ChatGPT export into a running A30 API as documents and candidate memories. |
| [`live_probe_unauth.py`](live_probe_unauth.md) | Probes deployed routes without credentials and checks they answer as gated. |
| [`migration_dryrun_check.py`](migration_dryrun_check.md) | Static check of the Alembic migration chain. No database needed. |
| [`monitors_dry_run.py`](monitors_dry_run.md) | Dry run for the monitors in `app/services/monitors.py`: stuck tasks and site checks. |
| [`neon_backup.py`](neon_backup.md) | Encrypted pg_dump of the live Neon database. |
| [`neon_cu_daily_log.py`](neon_cu_daily_log.md) | Daily Neon CU-hours row to a CSV. |
| [`openapi_contract_check.py`](openapi_contract_check.md) | Diffs openapi.yaml against the live spec. |
| [`phone_control_smoke.py`](phone_control_smoke.md) | Emulated-device pairing smoke test. |
| [`pinning_review.py`](pinning_review.md) | Requirement pinning review. |
| [`postdeploy_smoke.py`](postdeploy_smoke.md) | Live-deployment smoke checks. |
| [`pre_push_gate.sh`](pre_push_gate.md) | Local gate: tsc, vitest, pytest halves. |
| [`render_deploy.py`](render_deploy.md) | Triggers a Render deploy (dry run default). |
| [`rls_probe.py`](rls_probe.md) | Row-level-security probe. |
| [`run_tests_isolated.py` and `.sh`](run_tests_isolated.md) | One pytest process per file. |
| [`run_unit_sharded.sh`](run_unit_sharded.md) | Sharded parallel test runner. |
| [`secret_scan.py`](secret_scan.md) | Credential-shape scan of added diff lines. |
| [`seed_persona_memories.py`](seed_persona_memories.md) | Seeds persona memory candidates. |
| [`seed_qa_notifications.py`](seed_qa_notifications.md) | Seeds or removes QA notifications. |
| [`smoke_with_auth.py`](smoke_with_auth.md) | Login then postdeploy_smoke. |
| [`token_rotation_audit.py`](token_rotation_audit.md) | Read-only token age audit. |
| [`traceability_check.py`](traceability_check.md) | Checks matrix paths, writes TRACEABILITY_STATUS.md. |
| [`weekly_security_digest.py`](weekly_security_digest.md) | Builds and emails the weekly security digest. |

## Which of these CI runs

Only two run in GitHub Actions in this tree, both in `.github/workflows/a30-docs-check.yml`: `check_api_reference.py` and `check_api_endpoints_drift.py`. The rest are manual or cron-style tools.

## Scope

The table lists every script file in `scripts/`. The `scripts/githooks/` folder has no page yet. Pages for a to m and n to z were written separately, so their wording differs slightly.
