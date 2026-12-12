# Coverage in CI (implementation notes for B111)

Status: API side implemented 2026-12-06 (pytest-cov and ruff in requirements-dev.txt, `pyproject.toml`, a ruff step and a `--cov` summary in the python-tests job, no threshold). Web coverage is still proposed. No coverage tooling is installed today (2026-12-05, B090 finding): apps/web has no `@vitest/coverage-v8` and no coverage script, and the API test env has no `pytest-cov`. This doc is the agreed plan once the owner approves the new dev dependencies.

## Baseline (2026-12-05, main @ bce4d15d)

- Web: vitest, 124 test files / 571 tests, all passing. Split: `tests/unit` 41, `src/screens` 22, `src/components` 20, `src/subscriber` 11, `src` root 9, `src/api` 7, `src/i18n` 5, `src/attachments` 3, `src/foundry` 2, `src/voice` 1, `src/styles` 1, `src/compat` 1.
- API: pytest, 1947 tests collected across `tests/unit` (569 files) and `tests/security` (28 files).

## Web: @vitest/coverage-v8

1. `cd apps/web && npm install --save-dev @vitest/coverage-v8` (version must match the installed vitest major).
2. Add to `apps/web/package.json` scripts: `"coverage": "vitest run --coverage"`.
3. Optional coverage block in `apps/web/vite.config.ts` (`test.coverage` — there is no separate `vitest.config` file; the `test` block in `vite.config.ts` is the vitest config): provider `v8`, reporters `["text", "html", "lcov"]`, include `src/**`, exclude `**/*.test.*` and generated assets.
4. CI step in the web job of `.github/workflows/a30-source-validation.yml`, after the existing `npm run test` (vitest) run inside the "Install & Build Web Dashboard" step: `npm run coverage`, then upload `apps/web/coverage/` as a workflow artifact.

## API: pytest-cov

1. Add `pytest-cov` to `requirements-dev.txt` (test/dev-only dependencies; CI installs `-r requirements.txt -r requirements-dev.txt -c requirements-constraints.txt` for the pytest job).
2. CI step (same working directory and `PYTHONPATH` as the existing pytest job in `.github/workflows/a30-source-validation.yml`): `PYTHONPATH=apps/api:apps/worker:packages/domain:packages/contracts:packages/policies:packages/providers python -m pytest tests/test_platform.py tests/unit tests/security --cov=apps/api/app --cov-report=term-missing --cov-report=html`.
3. Upload the HTML report as a workflow artifact.

## Free-tier and gating rules

- Coverage runs add CI minutes; keep them in the PR workflow (`.github/workflows/a30-source-validation.yml`, `pull_request` to `main`) only — that workflow has no `push` trigger, so branch pushes without a PR do not run it; every push to an open PR does re-run it.
- No threshold gates at first. Record the first numbers in `PERF_BUDGET.md` as the baseline, then discuss thresholds at the next 25-done review.
- Artifacts count against storage on the free tier; set artifact retention to 7 days.
- Never print env vars or secrets in coverage output. Note: the docs guard test (`tests/unit/test_docs_b7.py`, run by `.github/workflows/a30-docs-check.yml`) covers only the docs listed in its `B7_DOCS`, and this doc is not in that list — so its link/secret guards do not run on this file unless the lead adds it.
