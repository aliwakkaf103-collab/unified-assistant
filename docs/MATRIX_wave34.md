# Wave 3/4 + main-track status (2026-12-03, as of b6017329 + nits)

Two numbers, never merged: built+gated vs live-probed on the deployed build.

## Live PASS (probed on deployed build)
S12, S13 (non-owner), S18, S28, S29, P01, P05, P09 (PEM fix needs re-probe), P18, P26 (non-owner revoke 403),
W11, W12, W15, W19, W20, W16 (Tasks, Memory, Documents), tail paging API, P01/P05/P09/P18 web EN.

## Built + gated, NOT live-counted
- S21: unit-only (cheap low-limit route probe not designed; no TTS bursts in prod).
- W13, W14 (EN): partly by design, label unification shipped (USD); not counted.
- S14, S15 not wired; S16, S17, P25 retry, P26 owner paths, S13 owner paths, owner POST /admin/invites: owner-only, unit-only.
- Op 10 retry path unit-only. Op 15 Android local-only (30 JVM tests).
- 404 stale-conversation: unit-covered; live repro not achieved.

## Fixes shipped since the last probe
readyz async on own executor; voice cap 4 (503 + Retry-After info); PEM private-key refusal; DB close rollback (INTRANS);
approvals filter 44px; install banner hidden on login card; day pill non-interactive on phones.

## Findings (no action without plan, rollback, the owner's OK)
7 tables without tenant RLS: contacts, users, tenants, email_login_codes, invite_codes, mail_deliveries, password_reset_tokens.
P25 retry covers welcome mails only. ADR-0002 backfill decision pending.

## Questions for the owner
"$" vs "دولار" in AR; AR chart bar direction; Levantine wording for AR placeholders; ADR-0002.

## Item 4 live probes (2026-12-03 22:02 +03, deployed build, disposable account qa27, no model tasks, about 40 small requests total)
- 404 stale/unknown conversation: LIVE PASS. GET /conversations/<unknown uuid>/messages returns 404 NOT_FOUND; a malformed id returns 400 VALIDATION_ERROR; unknown task id returns 404. No 500s.
- W14 (API error code to localized text): LIVE PARTIAL. The served bundle (assets/index-ofk74TCB.js) contains the code table. Live API codes NOT_FOUND, VALIDATION_ERROR, RATE_LIMITED each have AR+EN copy; METHOD_NOT_ALLOWED has no entry (generic fallback by design). Not checked in a rendered browser UI.
- S21 route limit table: NOT PROVABLE LIVE. Auth login hits older, stricter limiters first (429 RATE_LIMITED "Too many login attempts for this email" after 10 tries; "Too many authentication attempts" after 7 tries with distinct emails), so the S21 20/min rule is never reached. Finding: those 429 responses carry no Retry-After header. The other S21 routes (chat send, voice) need model or TTS calls: not probed (standing rule).
- S14, S15: not wired to routes, nothing to probe; not counted.
- S16, S17, P25 retry, P26 owner paths, S13 owner paths, owner POST /admin/invites, op 10 retry: owner-only or email-sending; probing needs owner login or elevation (not allowed). Stay "built, unit-only".
- W13: unit scan test only. Op 15 Android: local-only.

## Update 2026-12-03 ~23:10 (deployed 4cc4b379; header above is older)
Wave 5 (13 ops), live probes on prod with disposable qa accounts, one at a time:
- PASS live: S04 (password change: wrong current 403, change 200, other sessions revoked, old password 401, new 200, reverted), S05 (list sessions, current flag), S06 (revoke one session 200, unknown id 404), S07 (logout-all, all sessions 401), P10 pin and P13 expiry (API only: past expiry 422, future saved, unpin and clear OK), P15 (clone to draft, disable to deprecated, repeat disable changed false, enable 200, second enable 409, unknown id 404).
- NOT live-tested: P27 (health fields; owner UI probe pending), W17 (offline indicator), W18 (service-worker update; needs two deploys), W22 (draft autosave), S08 (no route; owner-only role-change route queued), expired memory kept out of a chat prompt (needs a model task, off in prod), W21 (existed before).
Android WebView: root cause was logical-assignment syntax (Chrome 85+) in the web bundle on a WebView 83 device; fixed by build target chrome80 (live). Robo run 4 (Pixel 5 API 30) shows the site rendering. Not a scripted login test.
Owner probes through the owner's session in the site UI (2026-12-03 ~22:32): login, health card, invites list, create and revoke one marked test invite: PASS. Email delivery log retry: not testable (no failed deliveries). Invite tier on registration, S16, P25: not live-tested.

## Update 2026-12-04 (prod 3150ecc8, qa28, disposable test data deleted)
- PASS live: S08 owner-only role route (non-owner 403 "Owner account only", logged-out 401); command palette (19 options, Ctrl+K); upload progress and cancel (W28); print; session hint cookie set and cleared; logged-out first visit makes one session-state call with 0 console errors; memory import skips key-shaped text (skipped_secrets 1); AR 390 px probe 16 of 16 screens, 34 PASS; validation messages localized AR and EN; login with 0 CSP violations; 11 bad logins on a fake address give 429 with Retry-After, spoofed X-Forwarded-For does not change the result (S21 now has a live count for the login route only); B1 chat create, send, reply, delete via API.
- Built, gated and deployed, NOT live-tested: chat reply fallback, worker task failure path, error-reporting events, invite uses race, documents project tenant check, session-expired notice, boot retry and timeout, per-user limits on chat send and uploads, CF-Connecting-IP bucket (two-network case cannot be proven from one machine), Google button hidden in the app.
- Not live: security response headers (render.yaml ignored by the unmanaged static site; dashboard step in `RENDER_HEADERS_STEP.md`), lang-split (reverted, branch kept), OAuth state cookie (parked), weekly digest and digest i18n, owner paths, on-device login, chat, offline banner and session after app kill.
- Not testable or not countable: W27 bulk bar, subscriber table and W30 admin cards (qa28 is not admin). Cookie-only auto-login now exists (same-origin Pages proxy since 2026-12-06; web client cookie-only, Bearer fallback removed) and joins the next live-probe pass.

## Update 2026-12-04 13:32 (prod b814d162: surveys off + lang-split re-merged, qa28)
- Lighthouse mobile (1 run each): 06605dfa perf 0.77-0.81 LCP 4.9 s 500 KiB; after surveys-off perf 0.80 LCP 4.9 s 447 KiB; after lang-split perf 0.82 LCP 4.6 s FCP 0.9 s 435 KiB.
- Lang-split revert conflicted with the CSP and error-reporting work (main.tsx, ErrorScreens.tsx, vite.config.ts); re-applied keeping both sides. The original revert reason is not recorded.
- PASS live: EN and AR cold login load only their own dictionary chunk, 0 console errors; W29 language switch in a logged-in session and fresh-session sync; command palette (19 options); offline indicator; draft autosave; quick capture; print; upload progress and cancel; AR 390 px probe; W26 chip URL; P31 shortcuts; W14 login error rendered in AR and EN.
- NOT tested: subscriber table and W30 admin cards (qa28 not admin); W27 bulk bar (probe cannot seed memory items, GET /memory/items is 405 and the seed response gave no ids; probe or UI selector needs a fix); Android WebView with lang-split.

## Update 2026-12-04 13:52 (prod 4b6bbc70, M11 slice 2: spend outlook)
- New read-only `GET /api/v1/usage/outlook`: per provider/model month-to-date, 7-day moving-average projection to month end, share of projected total, top 6 plus "other". Same basis as the forecast (advisory, actual rows only, tenant-scoped). No new flags, secrets or tables.
- PASS live (qa28): API 200 with 2 groups, projected total 0.020439 equals the forecast's projected month end; logged-out 401; table renders on Budgets & Usage in EN and AR (screenshot checked, Western digits, model keys kept LTR); 0 page errors.
- Gate: web 466, API 885 + 845. Tests: outlook math (3), route tenant scoping and estimate-row exclusion, auth, web render (2).
- Caveat: amounts at this tenant's usage level round to $0.00 or $0.01 in the table (2 decimals); the forecast card has the same format.

## Update 2026-12-04 13:58 (v0.1-rc1 smoke, prod code 4b6bbc70, qa28)
- Full probe pack: 75 PASS, 0 FAIL after one re-run. First pack run had one FAIL in w27-bulk-bar ("login form did not close", transient, a re-run alone passed 3 of 3 checks). SKIP: subscriber table and W30 admin cards (qa28 not admin), W27 cancel step (bar has no cancel control).
- Pack: language sync, command palette, offline indicator, draft autosave, quick capture, print, upload progress, AR 390 px, bulk bar, B3 chip and shortcuts, memory CRUD, chat send (one message), spend outlook, axe-core (11 screens).
- Tag `v0.1-rc1` on 6f8f3c8f (a candidate tag only; no GitHub Release published). APK: run 47319994660, artifact A30-debug-apk, expires 2026-12-18 10:53 UTC.
