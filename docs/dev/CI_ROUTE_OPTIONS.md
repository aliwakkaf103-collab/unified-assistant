# CI route options

Decision doc for the lead: how checks should route as the wave plan adds jobs. The inventory of what each workflow does today lives in `CI_WORKFLOW_MAP.md`; this file is only about routing. Dated 2026-12-05, base main @ 64bee449.

## Constraints that shape every option

- Render's `autoDeployTrigger=checksPass` treats any always-on failing check as a deploy blocker. That is why the newer workflows (isolated tests, Postgres integration) are `workflow_dispatch` only until they prove stable.
- Free Actions minutes: the uptime monitor's own history shows a 6-hourly ping was cut to daily for quota. Any new always-on job spends the same budget.
- The PR gate (a30-source-validation) already routes by change via its preflight detector (a30_code, android). Routing by path is an established pattern in this repo.
- Android smoke has a known deploy-skew flake (`../../../../../../03_Archive/A30_AI_Executive/docs-history/FLAKY_TEST_AUDIT_B087.md`): it must not become a merge gate until it waits on the deployed commit id.

## Option A: keep the current routing (status quo)

PR gate for code, docs-check for docs PRs, everything heavier manual. Cost: zero new minutes. Risk: the Postgres integration job and isolated-tests run only when someone remembers; migration regressions can reach main undetected between manual runs.

## Option B: promote the Postgres job into the PR gate, path-scoped (recommended first step)

Add `pull_request` to a30-postgres-tests.yml with paths limited to `apps/api/**`, `migrations/**`, `packages/**`, and the workflow file. Rationale: those are exactly the changes that can break the migration chain or RLS, the suite is containerised and deterministic, and the preflight pattern already exists to copy. Watch the first weeks; if runtime or flake rate is bad, revert to manual (one-line change). Minutes cost: only on API-touching PRs.

## Option C: nightly catch-all

One scheduled workflow (cron, off-peak UTC) that runs isolated tests, the Postgres suite, and the full Playwright set from `../../../../../../03_Archive/A30_AI_Executive/docs-history/GATE_E2E_SUBSET_B088.md`, with failure notifications but no merge gating. Catches what path-scoped PR triggers miss (dependency drift, cross-area interaction). Costs a fixed daily block of minutes; pair with the B089 trims to stay in budget.

## Option D: split the PR gate by lane

Break a30-source-validation into per-lane workflows (api-gate, web-gate, android-gate) so each required check reports separately. Clearer signal per failure, but more YAML to maintain and more queued jobs per PR. Not recommended now: the preflight `if:` conditions already give per-lane skipping inside one workflow.

## Recommendation

B now, C when the wave count of manual-only jobs exceeds three, A as the fallback for anything that flakes twice, D only if the gate's runtime passes ~10 minutes median (today: ~2.8).

## Non-goals

No push-triggered checks on main beyond the two existing path-scoped APK builds; no always-on uptime pinging (proven unaffordable on free minutes); no merge gating on android-smoke until the deploy-skew fix lands.
