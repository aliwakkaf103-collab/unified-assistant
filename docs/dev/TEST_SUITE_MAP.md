# Test Suite Map

How the A30 test suites are laid out, what the CI gate runs, and what is
excluded and why. All paths are relative to the platform root
(`01_Projects/A30_AI_Executive/Implementation/AI-Platform/`), and all counts
and file lists below are as of base commit `64bee44` unless a source says
otherwise.

See also `docs/dev/CI_WORKFLOW_MAP.md` for the per-workflow view of the same
gate; this page is the test-side view.

## Layout

### Python API tests — `tests/`

| Directory | Contents | Count |
| --- | --- | --- |
| `tests/test_platform.py` | The original platform suite (`unittest`, `TestClient` against a temporary SQLite database): health endpoints, tenant isolation, idempotency, agent lifecycle, task approval and the outbox. | 1 file |
| `tests/unit/` | Flat directory — all files at the top level, no subdirectories. One `test_*.py` file per area (auth, copy, docs guards, RLS, worker, web/PWA, and so on). | 573 files |
| `tests/security/` | Security-focused suites: auth throttles, CSRF, CORS allowlist, cross-tenant IDOR, tenant isolation and RLS, sandbox hardening, supply chain, requirements pins, security headers, password policy and reset, and others. | 30 files |
| `tests/integration/` | PostgreSQL-gated suites: RLS, pgvector hybrid search, JSONB/like RLS, audit append-only, credential sweep, purge/tenant isolation, perf indexes, and one real-LLM smoke file. | 10 files |
| `tests/load/` | Not a pytest suite: `locustfile.py` (Locust load tests) and `target_guard.py` (refuses unsafe/production targets). | 2 files |

No pytest configuration file exists at the platform root: there is no
`pyproject.toml`, `pytest.ini`, `setup.cfg`, or `tox.ini`, so pytest runs
with its defaults. Test dependencies are minimal — `requirements-dev.txt`
only adds Pillow (used by `tests/unit/test_web_pwa.py`); pytest itself is
installed by CI on top of `requirements.txt` (see
`.github/workflows/a30-source-validation.yml`).

### Test isolation — why the suite needs it

Two `conftest.py` files exist because the modules are not process-safe in
one shared pytest process:

- `tests/conftest.py` — an autouse fixture resets the process-global rate
  limiters (`api_rate_limiter`, `auth_rate_limiter`, `login_email_limiter`)
  before every test. The file's own comment says a shared process and a
  single `TestClient` IP let one module's logins push a later, unrelated
  test into a 429 (`test_soc_defensive_p8` failed that way depending on
  module order).
- `tests/unit/conftest.py` — records the environment changes each module
  makes at import time (`DATABASE_URL`, `A30_LOCKDOWN`, and others), applies
  exactly that set while the module's tests run, and restores the original
  environment afterwards. Its comment says the full run used to be order
  dependent while each file passed alone. It also resets the per-email login
  limiter before every test.

The local runners work around the same problem differently: each
`tests/**/test_*.py` file runs in its own pytest process.

- `scripts/run_tests_isolated.py` — the per-file runner (`-j N` for
  parallel files, JSON summary line). Sets `PYTHONPATH` to the repo
  packages and forces `APP_ENV=development`, `A30_LOCKDOWN=false`. This is
  what the manual `a30-isolated-tests` workflow runs.
- `scripts/run_tests_isolated.sh` — the older shell equivalent of the same
  idea (sequential, one process per file).
- `scripts/run_unit_sharded.sh` — the same isolation, but the file list can
  be split into shards (`bash scripts/run_unit_sharded.sh 4 0`) so each call
  fits a short time limit.
- `scripts/pre_push_gate.sh` — the local gate: `tsc --noEmit` plus
  `vitest run` in `apps/web`, then the unit suite split into two halves
  (even/odd files) run as two pytest processes, printing `GATE_OK`.

### Web tests — `apps/web/`

`npm test` is `vitest run` (`apps/web/package.json`); `npm run test:e2e`
is `playwright test`. The test runner is configured in
`apps/web/vite.config.ts` (the `test:` block): setup file
`./src/test-setup.ts`, which registers the Arabic and English dictionaries
up front so tests render synchronously.

| Location | Contents | Count |
| --- | --- | --- |
| `apps/web/src/**/*.test.ts(x)` | Co-located unit tests next to the code they cover: API clients, attachments, components, screens, i18n, subscriber, voice, CSP, PWA, and others. Largest groups are `screens/` (29 files), `components/` (21), `subscriber/` (11), and `api/` (7). | 95 files |
| `apps/web/tests/unit/` | Standalone unit tests that do not live next to a source file: a11y, RTL/bidi, contrast, motion, touch targets, offline queue, update checks, wave-8 pages and features, and others. | 41 files |
| `apps/web/tests/e2e/` | Playwright specs (see below). | 11 spec files + `helpers/mockApi.ts` |

Total Vitest files: 136 (95 co-located + 41 in `tests/unit/`).

### Web end-to-end tests — Playwright

- Config: `apps/web/playwright.config.ts`. `testDir` is `./tests/e2e`,
  `testMatch` is `**/*.spec.ts`, Chromium only, `baseURL`
  `http://127.0.0.1:5173`, fully parallel, 1 retry on CI, 30 s test timeout,
  trace and screenshot retained only on failure. The config starts the dev
  server itself (`npm run dev -- --host 127.0.0.1`) and waits for it.
- Specs (11): `ar-flow`, `auth-screen-body-class`, `chat-keyboard-resize`,
  `chat-layout-390`, `chat-mobile-viewports`, `chat-polish-mobile`,
  `chat-short-viewport`, `dashboard`, `tts-button-compact`,
  `webview-zero-vh-overlays`, `webview-zero-vh`. They run against the built
  dev server with a mocked API (`tests/e2e/helpers/mockApi.ts`).

### Android tests — `apps/android/`

| Location | Contents | Count |
| --- | --- | --- |
| `apps/android/app/src/test/` | JVM unit tests (JUnit): auth/Shizuku, manifest, network errors, web policy, and the `phonecontrol` package (command handlers for all kinds, device API client, poller, token handling, safe command executor, fakes). | 10 files |
| `apps/android/app/src/androidTest/` | One instrumented (Espresso-web) test: `WebLoginTest.kt`. | 1 file |
| `tools/android-smoke/smoke.mjs` | Node smoke script (WebSocket via the `ws` package) that drives the debug APK on an emulator against production, using a dedicated QA account. | 1 file |

## What the gate runs

The main gate is `.github/workflows/a30-source-validation.yml`
("A30 Source Validation"), on pull requests to `main` and on demand
(`workflow_dispatch`). It starts with a `preflight` change detector
(~10 s): `a30_code` is true when anything under
`01_Projects/A30_AI_Executive/` changed, excluding Markdown and top-level
A30 docs; `android` is true when `apps/android/` changed. Docs-only and
non-A30 changes skip every heavy job but still report green, so required
checks never block a docs merge.

When `a30_code` is true, these jobs run (all Python 3.11, Node 22):

1. **`python-tests`** — `python -m pytest tests/test_platform.py
   tests/unit tests/security -q` with `PYTHONPATH` set to the repo
   packages (`apps/api`, `apps/worker`, `packages/domain`,
   `packages/contracts`, `packages/policies`, `packages/providers`). The
   workflow comment says pytest, not unittest, because a single-process
   unittest run of the same files fails ~20 tests on cross-module leakage.
   Then `scripts/openapi_contract_check.py`, which fails the gate when the
   routes and the committed `openapi.yaml` have drifted apart.
2. **`security-scans`** — dependency vulnerability audit, Bandit static
   analysis over `apps/api`, `apps/worker`, `apps/skill_runner` and
   `packages/*`, Gitleaks secret scanning, and a Trivy config scan of
   `infra/containers` (fails on CRITICAL or HIGH findings).
3. **`web-build-and-e2e`** — `npm ci`, `npm audit`, `npm run build`
   (`tsc --noEmit` then `vite build`), `npm run test` (Vitest, the 136
   files above), then Playwright E2E (`npx playwright install --with-deps
   chromium`, `npm run test:e2e`). It also verifies the pinned Playwright
   MCP CLI installs (`npx --yes @playwright/mcp@0.0.86 --help`).
4. **`postgres-rls-integration`** — a throwaway PostgreSQL 16 + pgvector
   service container, migrations applied (`alembic upgrade head`), then
   `python -m unittest discover -s tests/integration -p 'test_*.py' -v`,
   plus a runtime-role/tenant-isolation check and a backup-and-restore
   check against the same throwaway database. Nothing here touches
   production Neon; all credentials are CI-only throwaway values.
5. **`android-build`** — only when `android` is true: Gradle unit tests
   and APK assembly (`gradle testDebugUnitTest assembleDebug
   assembleRelease`).

A final `validation-gate` job needs all five jobs and prints that all
source validation jobs passed; its own text notes this is not a production
release approval.

Other workflows that run tests:

- **`a30-docs-check.yml`** — on pull requests to `main` that touch
  `docs/**`, `scripts/check_api_reference.py`, `openapi.yaml`,
  `apps/web/src/i18n/translations.ts`, or the workflow itself, and on
  demand. Runs the docs guard tests (`python -m pytest
  tests/unit/test_docs_b7.py -q`) and `scripts/check_api_reference.py`.
- **`a30-android-apk.yml`** — on pushes touching `apps/android/**` and on
  demand. Runs the JVM unit tests (`gradle testDebugUnitTest`), builds the
  debug APK, and compiles the instrumented tests
  (`gradle assembleDebugAndroidTest`). Uploads the APK (14-day retention)
  and the unit-test reports (7 days).
- **`a30-android-smoke.yml`** — on pushes touching
  `tools/android-smoke/**` and on demand. Builds the debug APK, then runs
  `tools/android-smoke/smoke.mjs` on an API 30 emulator (Pixel 5 profile)
  against production with the QA account from repository secrets.
- **`a30-android-emulator.yml`** — on demand only. Builds the debug APK
  (with unit tests), boots an API 30 emulator, installs the APK, launches
  it with `adb monkey`, waits, then captures a screenshot and crash logs
  (`AndroidRuntime:E`). A launch check, not a functional test.
- **`a30-isolated-tests.yml`** — on demand only. Runs
  `python scripts/run_tests_isolated.py -j 2` (every `tests/**/test_*.py`
  file in its own pytest process, two in parallel).
- **`a30-postgres-tests.yml`** — on demand only. Starts a throwaway
  PostgreSQL 16 + pgvector container, creates the `vector` and `pgcrypto`
  extensions, applies all migrations, and runs
  `python3 -m pytest tests/integration -q` against it.
- **`a30-uptime-monitor.yml`** — daily at 05:23 UTC and on demand. Not a
  test-suite run: it curls the live Render API readiness endpoint, the
  Cloudflare Pages frontend, and the Pages-to-API proxy. It deliberately
  has no push trigger (push-triggered runs failed within seconds and
  emailed a failure notice per push).
- **`a30-zap-baseline.yml`** — on demand only, staging/local targets only.
  Runs an OWASP ZAP passive baseline scan and refuses production hosts via
  `tests/load/target_guard.py`.

## What is excluded, and why

- **`tests/integration/` is not in the main gate's pytest run.** The
  `python-tests` job runs only `tests/test_platform.py tests/unit
  tests/security`. The integration suite needs a real PostgreSQL + pgvector
  database, so it runs in the separate `postgres-rls-integration` job
  (via `unittest discover`) and in the manual `a30-postgres-tests`
  workflow (via pytest). The platform suite's own SQLite database is not a
  substitute: RLS, pgvector, and migration behaviour only exist on
  Postgres.
- **`tests/load/` is not run by any workflow.** `locustfile.py` is a
  Locust load-test script, not a pytest file, and `target_guard.py` is a
  helper imported by the ZAP workflow. No workflow invokes Locust, so load
  testing is manual and untriggered in CI as configured.
- **Playwright specs are excluded from Vitest.** `vite.config.ts` sets
  `test.exclude` to `["**/node_modules/**", "**/dist/**",
  "tests/e2e/**"]` with the comment that Playwright specs live in
  `tests/e2e` and run via `npm run test:e2e`, not Vitest. They run in the
  gate's `web-build-and-e2e` job instead.
- **The instrumented Android test is compile-only in CI.**
  `a30-android-apk.yml` runs `gradle assembleDebugAndroidTest` with the
  comment that no emulator or device exists in that job, so nothing runs
  `WebLoginTest`; the workflow comment says physical-device Firebase runs
  execute it per `docs/android-login-test.md`. The emulator workflows run
  the APK but do not execute the instrumented test either.
- **The two extra Python test workflows are manual-only, on purpose.**
  Both `a30-isolated-tests.yml` and `a30-postgres-tests.yml` say in their
  own comments that a new always-on check would gate Render's
  `autoDeployTrigger=checksPass`, and to promote them to `pull_request`
  once they have proven stable. Until then the per-file isolated run and
  the pytest Postgres run are opt-in.
- **Docs-only changes skip the heavy jobs.** The `preflight` detector
  excludes Markdown and top-level A30 docs from `a30_code`, so a docs-only
  pull request reports green without running any test job.
- **Real-LLM smoke tests skip without keys.** In
  `tests/integration/test_real_llm_smoke_p4.py` both tests are
  `unittest.skipUnless` on `OPENAI_API_KEY` / `GEMINI_API_KEY`, and the
  OpenAI one is also disabled in Gemini free-tier mode
  (`PROVIDER_TEST_MODE=gemini_free`). CI sets neither key, so these two
  tests skip in every gate run; they only call a live provider when a
  human runs them with keys set.
- **Android smoke login steps skip without QA secrets.** The
  `a30-android-smoke.yml` header says that without the `A30_QA_EMAIL` /
  `A30_QA_PASSWORD` repository secrets, the login-dependent steps are
  reported as SKIP.
- **ZAP never targets production.** `a30-zap-baseline.yml` refuses
  production hosts (checked by `tests/load/target_guard.py`) because the
  baseline scan still sends many requests, even though it is passive.

## Sources

- Repository tree at base `64bee44` (GitHub API recursive tree):
  counts for `tests/unit/` (573 files), `tests/security/` (30),
  `tests/integration/` (10), `tests/load/` (2), `apps/web/src/`
  co-located tests (95), `apps/web/tests/unit/` (41),
  `apps/web/tests/e2e/` (11 specs), Android unit tests (10) and
  instrumented tests (1).
- `.github/workflows/a30-source-validation.yml` — gate structure,
  `preflight` detector, `python-tests` pytest command and OpenAPI check,
  `security-scans`, `web-build-and-e2e`, `android-build`,
  `postgres-rls-integration`, `validation-gate`.
- `.github/workflows/a30-docs-check.yml`, `a30-android-apk.yml`,
  `a30-android-smoke.yml`, `a30-android-emulator.yml`,
  `a30-isolated-tests.yml`, `a30-postgres-tests.yml`,
  `a30-uptime-monitor.yml`, `a30-zap-baseline.yml`.
- `tests/conftest.py` and `tests/unit/conftest.py` — rate-limiter reset
  and per-module environment isolation.
- `scripts/run_tests_isolated.py`, `scripts/run_tests_isolated.sh`,
  `scripts/run_unit_sharded.sh`, `scripts/pre_push_gate.sh`.
- `apps/web/package.json` (`test`, `test:e2e` scripts),
  `apps/web/vite.config.ts` (`test.exclude`, `setupFiles`),
  `apps/web/src/test-setup.ts`, `apps/web/playwright.config.ts`.
- `requirements-dev.txt`, `requirements.txt` (pytest is not a project
  dependency; CI installs it).
- `tests/integration/test_real_llm_smoke_p4.py` — `skipUnless` on
  `OPENAI_API_KEY` / `GEMINI_API_KEY` and the Gemini free-tier mode.
- `tests/test_platform.py` — unittest-based platform suite on a temporary
  SQLite database.
- `docs/dev/CI_WORKFLOW_MAP.md` — cross-checked for workflow triggers and
  job descriptions; no contradictions found.
