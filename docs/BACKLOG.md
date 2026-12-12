# Backlog B111-B140 (proposed batch, 2026-12-05)

The master list B001-B110 lives with the lead. This file carries the next proposed batch, grounded in findings from the 2026-12-05 audit pass (B029, B048, B052, B053, B057, B060-B063, B065, B069, B070, B087, B090). The lead reviews, renumbers if needed, and merges items into the master list.

Standing rule (owner's standing order): the backlog keeps 100 or more open items at all times. When a lane runs low, add real tasks instead of idling. Every item needs a lane, an acceptance check, and a risk note.

## Tests and CI (lead)

- [ ] B111 Coverage tooling: add `@vitest/coverage-v8` to apps/web and `pytest-cov` to the API test env, add `coverage` scripts, and wire a CI step that uploads the summary as an artifact.
  - Acceptance: CI run posts a coverage summary artifact for web and API; no gate threshold at first (informational only).
  - Risk: new dev dependencies and extra CI minutes on the free tier.
  - Evidence: B090 found no coverage provider installed (`node_modules/@vitest` has only mocker + spy; no `pytest-cov`). Baseline: web 124 files / 571 tests, API 1947 tests collected. Implementation notes: `docs/COVERAGE_CI.md`.
- [ ] B112 Live cookie-flags assertion: CI job logs in with the QA secrets and asserts `Secure`, `HttpOnly`, and `SameSite` on `ai_access_token`, `ai_refresh_token`, and `ai_csrf_token`.
  - Acceptance: pytest or curl-based CI step fails if any attribute regresses; runs against the deployed API.
  - Risk: uses `A30_QA_EMAIL`/`A30_QA_PASSWORD` repo secrets; must not print tokens.
  - Evidence: B063 verified the code path (`_set_auth_cookies`, `effective_cookie_secure`) but no live `Set-Cookie` has ever been asserted.
- [ ] B113 Declare `SUPPORT_EMAIL` and `SUPPORT_WHATSAPP` in `render.yaml` and add a CI check that `GET /api/v1/support-contact` returns non-null values for a QA session.
  - Acceptance: render.yaml lists both keys; CI check passes against the deployed API.
  - Risk: values are visible in the Render dashboard; acceptable because the endpoint exists to show them to signed-in users.
  - Evidence: `render.yaml` has no support keys today, so `support_api.py` returns `{"email": null, "whatsapp": null}` and the Help and Support screen has nothing to show.
- [ ] B114 Deflake the emulator smoke workflow: fix the top offenders from the B087 flaky-test audit (failing runs 47441323642, 47433352507, 47432286688).
  - Acceptance: three consecutive green emulator smoke runs on main.
  - Risk: emulator CI time cost; fixes may mask a real race, so each fix needs a root-cause note.
- [ ] B115 Drift check for `docs/API_ENDPOINTS.generated.md`: CI runs `scripts/gen_api_reference.py` and fails when the committed file is stale, mirroring `scripts/check_env_drift.py`.
  - Acceptance: CI fails on a deliberately stale generated file in a test PR.
  - Risk: false positives from unstable ordering; pin the generator's sort order first.
- [ ] B116 Error-copy contract test: every error code the API emits (envelope `error.code`, e.g. `VALIDATION_ERROR`, `NOT_FOUND`) has an Arabic string in `ERROR_COPY_BY_CODE` (`apps/web/src/api/errorCopy.ts`).
  - Acceptance: vitest enumerates the API-side code list and fails on a missing AR copy.
  - Risk: couples a web test to the API code list; keep the list in one shared constant.

## UI (Front 2)

- [ ] B117 Decide: keep drafts at logout (live behaviour) or purge them: logout and session expiry KEEP the user's drafts by design (`apps/web/src/drafts.ts:4-6`), so the same user finds the text again on the next sign-in. Drafts are scoped per user id, so another account on the same browser never sees them; the wipe happens on account switch (`setDraftScope` -> `purgeOtherUsers`, `apps/web/src/drafts.ts:13-36`, wired at sign-in in `apps/web/src/App.tsx:402`). `purgeDrafts(false)` is the explicit wipe (e.g. logout from all devices, `apps/web/src/drafts.ts:63-65`), not the plain-logout path: `handleLogout` (`apps/web/src/App.tsx:346-357`) only clears the scope (`setDraftScope("")`) and never calls `purgeDrafts`. The only production `purgeDrafts` call is `purgeDrafts(true)` at startup (`App.tsx:27`), which drops legacy unscoped keys only.
  - Acceptance: the owner decides keep vs purge; if purge wins, the logout flow calls `purgeDrafts(false)` and a vitest covers the wiring; if keep wins, this item closes as decided with the behaviour documented (already covered by `apps/web/src/drafts.test.ts:102-145`).
  - Risk: if kept, an unsent draft stays in this browser's localStorage until the same user returns or another account signs in (which wipes it); if purged, a user loses an unsent draft at logout.
  - Evidence: corrected 2026-12-05 from live code at 39aaf91 (task 345); supersedes the earlier inverted wording, which claimed `drafts.ts` documents a logout purge and that draft text survives logout on shared devices.
- [ ] B118 Move the `WakingHint` AR/EN strings into `translations.ts`: the component keeps a local dict (`apps/web/src/components/WakingHint.tsx`), outside the single i18n review surface.
  - Acceptance: strings live in `translations.ts`; the waking-hint tests pass unchanged.
  - Risk: key naming collision; trivial.
  - Evidence: B048.
- [ ] B119 Help and Support screen: hide contact rows that come back null from `/api/v1/support-contact` (until B113 lands, both are null in prod).
  - Acceptance: with null values the screen shows the fallback copy only, no empty rows; emulator screenshot in the PR.
  - Risk: none visible; copy already exists.
- [ ] B120 Verify `role="status"` announcements fire in the Chrome 83 WebView (typing indicator, waking hint) with TalkBack on the emulator.
  - Acceptance: emulator evidence (capture or log) that both announcements fire.
  - Risk: emulator flakiness; mark evidence tag `emulator`.
  - Evidence: B029 and B048 passed by code read only.
- [ ] B121 Session-expiry redirect preserves the deep link: `notifySessionExpired` (`apps/web/src/api/sessionExpiry.ts`) should return the user to the screen they were on after re-login.
  - Acceptance: unit test for the return-to parameter; manual emulator pass.
  - Risk: redirect-loop edge cases; keep the allowlist of return paths strict.
- [ ] B122 Update-modal AR copy check: review the `swUpdateReady` strings and the update modal flow wording in AR against the glossary.
  - Acceptance: wording matches `GLOSSARY_AR_EN.md`; strings-only patch if off.
  - Risk: none; strings only.

## Performance (Front 4)

- [ ] B123 Deduplicate the doubled `vary: Accept-Encoding` response header on the static web host (Render plus Cloudflare each append it).
  - Acceptance: one `vary: Accept-Encoding` header on HTML and asset responses.
  - Risk: host config change; needs the lead to deploy.
- [ ] B124 Wire `scripts/coldstart_probe.py` into a weekly CI run and record p50/p95 in `docs/PERF_COST.md`.
  - Acceptance: scheduled workflow runs and the doc table updates.
  - Risk: CI minutes on the free tier; weekly cadence only.
- [ ] B125 Run `scripts/error_budget_report.py` monthly and commit the summary into `docs/PERF_COST.md`.
  - Acceptance: one committed report per month.
  - Risk: low; reporting only.
- [ ] B126 Audit whether the Arabic i18n chunk (`_virtual_i18n-ar-*.js`) downloads in English sessions; lazy-load it only when `lang=ar`.
  - Acceptance: an English session's network log shows no AR chunk; sizes recorded in `PERF_BUDGET.md`.
  - Risk: bundle-splitting regression; keep the change behind a test.
- [ ] B127 Measure the conversations-list response size for a 30-row page and record it in `PERF_BUDGET.md` (pairs with B005/B035 list work).
  - Acceptance: byte numbers for empty, 10-row, and 30-row accounts in the doc.
  - Risk: none; measurement only.
- [ ] B128 Verify the service-worker update flow end to end on the Chrome 83 emulator: new version detected, `swUpdateReady` modal shown, reload lands on the new build.
  - Acceptance: emulator evidence tagged `emulator` in the PR.
  - Risk: SW behavior on old WebView is flaky; budget retries.

## Security (Front 1)

- [ ] B129 Decide the owner first name hardcoded in the API system prompt (`apps/api/app/main.py` around lines 3017, 3209, 3234): scrub to "the owner" or keep.
  - Acceptance: owner decision recorded in the PR; strings patch if scrubbed.
  - Risk: changes the assistant persona wording; user-visible.
- [ ] B130 `chat-samples/*.html` contain real third-party contact details: scrub them or move the samples out of the public repo.
  - Acceptance: no real third-party PII in the public repo; history note recorded.
  - Risk: sample conversations lose fidelity; scrub keeps more value than deletion.
- [ ] B131 Plan a bounded B054 run: verify login rate limiting against a staging slot, or agree a fixed attempt budget on prod with the QA account, before anyone probes.
  - Acceptance: written plan plus one executed run showing 429s kick in; no lockout of real users.
  - Risk: unbounded probing locks accounts; that is why the plan comes first.
- [ ] B132 Audit which POST endpoints honor the `Idempotency-Key` header (the CORS allowlist already advertises it) and document the behavior per endpoint.
  - Acceptance: doc section plus a test that a repeated message send with the same key does not duplicate.
  - Risk: finding gaps may require endpoint work; report first.
- [x] B133 Moot since 2026-12-06: the Bearer localStorage fallback is removed from the web client (cookie-only behind the same-origin Pages proxy), so there is no copied token that could outlive a server-side revocation. The server still accepts Bearer for non-browser clients, and revocation is enforced server-side there as before.
- [ ] B134 Confirm only the public PostHog project key ships in the web bundle and no personal API key exists anywhere in the repo (`POSTHOG_PROJECT_TOKEN` warning in `app/analytics.py` is the server side).
  - Acceptance: grep evidence in the PR; no findings, or a scrub patch.
  - Risk: low; audit only.

## Docs (Front 3)

- [ ] B135 After B113 lands, update the support-contact doc (`docs/` B100 deliverable) with the render.yaml keys and a screenshot of the Help and Support screen showing both contacts.
  - Acceptance: doc updated with `live` evidence tag.
  - Risk: depends on B113; order the work.
- [ ] B136 Add a regeneration header note to `docs/API_REFERENCE.md`: the command (`python scripts/gen_api_reference.py`) and the freshness date convention already used for the 175-path route list (as of 2026-12-05).
  - Acceptance: header lines added; `check_api_reference.py` still passes.
  - Risk: trivial.
- [ ] B137 Play Console data-safety sync checklist: before each APK upload, walk `DATA_SAFETY.md` and `DATA_SAFETY_AR.md` against the Play form answers and log the check.
  - Acceptance: checklist section in the release runbook; one logged pass.
  - Risk: low; process only.
- [ ] B138 Runbook symptom entry: "Help and Support screen shows no contact" maps to unset `SUPPORT_EMAIL`/`SUPPORT_WHATSAPP` (null fields from the endpoint).
  - Acceptance: entry in `OPERATIONS_RUNBOOK.md`; docs test passes.
  - Risk: trivial.
- [ ] B139 Glossary additions: add the waking-hint and typing-indicator terms (AR/EN) to `GLOSSARY_AR_EN.md`, matching the merged strings.
  - Acceptance: entries added; docs test passes.
  - Risk: trivial.
- [ ] B140 Backlog grooming cadence: monthly pass over the oldest open items to re-verify they still apply, with the outcome logged in this file; keeps the 100-plus open-items rule honest.
  - Acceptance: one logged grooming pass per month.
  - Risk: low; process only.
