# CI Workflow Map

Every workflow in `.github/workflows/` (13 files), when it runs, and what it checks. All paths in the triggers are relative to the repository root. "On demand" means `workflow_dispatch` — started by hand from the Actions tab. Nothing here runs on a push to `main` except the two path-scoped APK builds; most test workflows are manual or pull-request only.

## a30-source-validation.yml — "A30 Source Validation"

Runs on: pull requests to `main`, and on demand. This is the main gate for A30 code.

- `preflight` — a cheap change detector (about 10 seconds). It diffs the changed files and sets two outputs: `a30_code` (true when anything under `01_Projects/A30_AI_Executive/` changed, excluding Markdown and top-level A30 docs) and `android` (true when `apps/android/` changed). Docs-only changes skip every heavy job but still report green, so required checks never block a docs merge.
- `python-tests` (runs only when `a30_code` is true) — installs Python dependencies and runs the full Python test suite with pytest, then runs `scripts/openapi_contract_check.py`, which fails if the routes and the committed `openapi.yaml` have drifted apart.
- `security-scans` — dependency vulnerability audit, Bandit static analysis over `apps/api`, `apps/worker`, `apps/skill_runner` and `packages/*`, Gitleaks secret scanning, and a Trivy config scan of `infra/containers` (fails on CRITICAL or HIGH findings).
- `web-build-and-e2e` — installs and builds the web dashboard, uploads PostHog sourcemaps when credentials are available, runs Playwright end-to-end tests, and verifies the pinned Playwright MCP CLI installs.
- `android-build` (runs only when `android` is true) — Gradle unit tests and APK assembly, uploads the APK and the R8 mapping artifacts.

## a30-android-apk.yml — "A30 Android build"

Runs on: pushes that touch `01_Projects/A30_AI_Executive/Implementation/AI-Platform/apps/android/**` (or the workflow file itself), and on demand. Sets up Java and the Android SDK, installs platform android-35 and build-tools 35.0.0, runs JVM unit tests (`gradle testDebugUnitTest`), builds the debug APK (`gradle assembleDebug`), compiles the instrumented tests (`gradle assembleDebugAndroidTest`), and uploads the APK and the unit-test reports as artifacts.

## a30-android-emulator.yml — "a30-android-emulator"

Runs on: on demand only. Builds the debug APK (with unit tests), boots an emulator (API 30, x86_64, Google APIs), installs the APK, launches it with `adb monkey`, waits, then takes a screenshot and dumps crash logs (`AndroidRuntime:E`) into an `emulator-shots` artifact. A launch check, not a functional test — it proves the app starts without crashing.

## a30-android-smoke.yml — "a30-android-smoke"

Runs on: pushes that touch `01_Projects/A30_AI_Executive/Implementation/AI-Platform/tools/android-smoke/**` (or the workflow file itself), and on demand. Builds the debug APK, then runs `tools/android-smoke/smoke.mjs` (Node, with the `ws` package installed) on an emulator (API 30, Pixel 5 profile, animations off) and uploads the smoke output as an artifact. It uses the QA login from repository secrets; secret names only, never values.

## a30-docs-check.yml — "A30 Docs check"

Runs on: pull requests to `main` that touch `01_Projects/A30_AI_Executive/Implementation/AI-Platform/docs/**` or `scripts/check_api_reference.py`, and on demand. Runs the docs guard tests (`tests/unit/test_docs_b7.py`) and `scripts/check_api_reference.py`, which checks the API reference against `openapi.yaml`.

## a30-isolated-tests.yml — "A30 Isolated Tests"

Runs on: on demand only. Installs pytest and the project requirements, then runs `python scripts/run_tests_isolated.py -j 2`. That runner executes each `tests/**/test_*.py` file in its own pytest process (two in parallel), because the test modules set environment variables at import time and would leak into each other in one shared process.

## a30-postgres-tests.yml — "A30 Postgres Integration Tests"

Runs on: on demand only. Starts a throwaway PostgreSQL service from the `pgvector/pgvector:pg16` image, creates the extensions, applies all migrations (`alembic -c migrations/alembic.ini upgrade head`), and runs the integration suite (`python3 -m pytest tests/integration -q`) against that real database. Test-only credentials are set inside the workflow file; they are throwaway values for the CI container, not production secrets.

## a30-uptime-monitor.yml — "A30 Uptime Monitor"

Runs on: once a day at 05:23 UTC (`cron: '23 5 * * *'`), and on demand. It deliberately has no push trigger — the file's own comment says push-triggered runs failed within seconds and emailed a failure notice per push. It wakes the Render API, then checks the Cloudflare Pages frontend, the Render API readiness endpoint, and the Pages-to-API proxy, all with `curl --fail`. The comment also notes it never kept the free Render service warm; that would need a ping every few minutes, which the free Actions quota cannot sustain.

## a30-weekly-backup.yml — "A30 live database backup (alternative runner)"

Runs on: on demand only. Its weekly schedule (`cron: '0 3 * * 0'`) is commented out in the file, so it does not run by itself. It dumps the live production database with `pg_dump` (via `infra/backup/backup_postgres.sh` in a `postgres:16` container), encrypts the dump with AES-256 before it leaves the runner, writes a SHA-256 checksum, and uploads the encrypted file as an `a30-live-backup` artifact. If the database URL or the backup passphrase secret is not set, it skips with a notice instead of failing. Secret names only, never values.

## a30-weekly-digest.yml — "A30 weekly security digest"

Runs on: on demand only. Its weekly schedule (`cron: '0 6 * * 1'`) is commented out in the file, so it does not run by itself. It runs `scripts/weekly_security_digest.py`, which sends the weekly security digest email. If the production database URL or the SMTP host secret is not set, it skips with a notice instead of failing. Secret names only, never values.

## a30-zap-baseline.yml — "A30 ZAP baseline (staging or local only)"

Runs on: on demand only, with a required `target` input (the staging URL to scan). It first refuses production hosts, using `tests/load/target_guard.py` (`assert_safe_target`), then runs a ZAP baseline scan (`ghcr.io/zaproxy/zaproxy:stable`, `zap-baseline.py`) and uploads the HTML/JSON report as a `zap-baseline-report` artifact.

## image-to-pdf-android.yml — "Android APK build"

Runs on: pushes that touch `01_Projects/Image_to_PDF/AndroidApp/**` (or the workflow file itself), and on demand. This is the only workflow here that is not A30 — it builds the separate Image_to_PDF Android app: Java and Android SDK setup, platform android-35 and build-tools 35.0.0, `gradle assembleDebug`, and uploads the APK as `Image-to-PDF-debug-apk`.

## posthog-live-verification.yml — "PostHog Live Verification"

Runs on: on demand only. It deliberately has no push trigger — the file's own comment says main-push runs failed within seconds and emailed a failure notice each time; run it by hand after a deploy. It installs the web test dependencies and Chromium, wakes the Render API, then runs `scripts/posthog-live-smoke.mjs` (Node) to verify the deployed browser SDK initializes and events reach PostHog.

## Which workflow runs when — quick table

| Workflow | Push | Pull request to `main` | Schedule | On demand |
| --- | --- | --- | --- | --- |
| a30-source-validation | — | Yes | — | Yes |
| a30-android-apk | Yes (android paths) | — | — | Yes |
| a30-android-emulator | — | — | — | Yes |
| a30-android-smoke | Yes (smoke-tool paths) | — | — | Yes |
| a30-docs-check | — | Yes (docs paths) | — | Yes |
| a30-isolated-tests | — | — | — | Yes |
| a30-postgres-tests | — | — | — | Yes |
| a30-uptime-monitor | — | — | Daily 05:23 UTC | Yes |
| a30-weekly-backup | — | — | Commented out | Yes |
| a30-weekly-digest | — | — | Commented out | Yes |
| a30-zap-baseline | — | — | — | Yes (needs target) |
| image-to-pdf-android | Yes (Image_to_PDF paths) | — | — | Yes |
| posthog-live-verification | — | — | — | Yes |
