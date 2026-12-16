# A30 open items

Single list of open work, newest first by priority. Owner column: Lead = merging agent, Builder = branch agent, the owner = needs his decision or his phone. State comes from `../../AI_STATE.md`; update both together.

## P0, in progress
| # | Item | Owner | Done when |
|---|---|---|---|
| 1 | Android WebView hang: root cause fixed (bundle needed Chrome 85+ syntax, device WebView is 83; build target set to chrome80, live in 4cc4b379). Robo run 4 on a Pixel 5 shows the site rendering. Open: the owner's own phone check (finish line 1 to 3) and a scripted login test | the owner, Lead | the owner confirms login and a chat on his phone |
| 2 | Wave 5 deployed (4cc4b379). 7 of 13 ops live-probed PASS (S04 S05 S06 S07 P10 P13 P15). Not yet live-tested: P27 health UI, W17, W18, W22, S08 (no route). Matrix rows not yet added | Lead | Remaining probes run and MATRIX_wave34.md updated |

## P1
| # | Item | Owner | Done when |
|---|---|---|---|
| 3 | Waves 6 to 8 (35 ops): split into tickets and live-probed 2026-12-04 (`../../../../../03_Archive/A30_AI_Executive/docs-history/WAVE9_CANDIDATES.md`, `../../../../../03_Archive/A30_AI_Executive/docs-history/PROBE_wave5_8_2026-12-04.md` Part 3/3b). Most PASS live; the partial and pending rows carry on in #4, #1 and #10 | Lead | Remaining partial/pending probe rows closed |
| 4 | Ops built but not live-counted: S14, S15 (not wired), S16, S17, P25 retry, P26 owner, S13 owner, owner POST /admin/invites, op 10 retry | Lead + the owner (owner elevation needed) | Probed live or explicitly accepted as unit-only by the owner |
| 5 | S21: Retry-After + per-route limits shipped on main (route_limits.py + middleware, unit-tested). Open: how to count S21 - unit-only by design, or a cheap low-limit live probe | Lead | Counting decision recorded in ../../AI_STATE.md |
| 6 | W14 rendered-UI check: DONE 2026-12-04 on b814d162 (wrong-password login renders Arabic text in AR and "Invalid credentials" in EN, headless Chrome). Only the one login code was rendered; other codes are in the served table only | Lead | Closed for the login code |
| 7 | GitHub Actions: failures 2026-11-30 to 12-03 were a billing block on the private repo; repo is public since 2026-12-04 and runs are green (Android build, emulator). Open: on-device login run needs QA secrets in GitHub (the owner) | the owner | Optional: secrets added, or accept no on-device login run |
| 8 | Voice TTS: one single live call once Google quota recovers | Lead | HTTP 200 with audio |

## Post-v1
- Owner requirement gaps (2026-12-05, see `../../../REQUIREMENTS_COVERAGE.md`): (a) OR-07 no speed target for the Android app, only a web budget; (b) OR-17 an always-on independent agent that keeps testing the defence is not built, M10 is a proposal and the current auditor is not independent; (c) OR-02 phone calls and speaking for the owner have no feature yet.
- Memory category taxonomy mismatch (found in PG triage 2026-12-05): the E10 freshness service has thresholds for categories "task" and "project", but the PG CHECK constraint allows only preference/fact/project_context/instruction/reference. Lead decision: do not widen the CHECK (no prod Neon migrations without the owner); POST /memory/items returns a clean 422 for them (pinned by test_memory_category_422.py). Open: align the service thresholds with the 5 stored categories or keep them for future use.
- Google OAuth login-CSRF: RESOLVED 2026-12-05 by commit 47663a8d (cookie-free PKCE-style nonce binding: the web app holds a secret nonce, `/auth/google/start` embeds its sha256 in the signed state, and the ticket can only be redeemed with that nonce, so a flow started in one browser cannot be completed in another; works cross-site, no cookie needed). The older `fix-google-oauth-state-cookie` branch is redundant and was dropped: its httpOnly state cookie would break legitimate sign-in wherever third-party cookies are blocked. Tests: `tests/unit/test_google_signin_nonce.py`, `tests/unit/test_google_signin.py`.
- Google sign-in inside the Android wrapper: today the flow opens the system browser and the session lands there, not in the app, so the button is hidden in the app's WebView (v1 decision 2026-12-04, `fix-web-google-btn-android`). Proper fix: custom-tab + deep-link back into the app, wiring the unused `WebPolicy.isExternalAuth`.

## Needs the owner
- Review `AR_REVIEW.md` (594 Arabic strings). Questions: "$" vs "دولار", chart bar direction in Arabic, Levantine wording.
- ADR-0002 decision: backfill of existing users' tiers (nothing changes until decided).
- RLS on the 7 flagged tables: RESOLVED 2026-12-04, no approval needed. contacts hardened (migration 0036, live); the 4 pre-auth tables (email_login_codes, invite_codes, mail_deliveries, password_reset_tokens) stay without RLS by design - runtime connects as ai_app_user so no GUC policy fits; they store hashes only and are app-layer controlled (accepted risk, `../../../../../03_Archive/A30_AI_Executive/docs-history/rls-audit-7-tables.md` v2); users/tenants deferred pending ADR-0002.
- Approve what to do with the stray zips (below).
- Neon free cap check on 2026-12-31 (compute under 360000 s). Render's old DB is deleted about 2027-01-07.

## Repo hygiene (proposed, nothing deleted)
Stray archives at `Implementation/AI-Platform/`: `7x1last.zip`, `7x7.zip`, `7x8.zip`, `7x9.zip`, `7x10.zip`, `A30_AI_Executive_Developer_Package_v5.zip`. Proposal for the owner: move them to `03_Archive/A30_AI_Executive/` in a later commit with a one-line note each. Not done, needs his OK. The lead is merging; do not move code files meanwhile.

## Done recently (see ../../AI_STATE.md for evidence)
Neon migration and restore proof; RLS live probe; owner-session live probes; 404 stale conversation; readiness and worker backoff; weekly Neon backup verification scheduled and run (../scripts/neon_backup.py: read-only pg_dump -Fc, AES-256 encrypted, size/table-count/sha256 printed, decrypt path verified).


## Live-proven 2026-12-04 (prod f2e6578e, qa28)
- s08 owner-only 403, logged-out 401; login and wrong-password error; memory import skips key-shaped text; B1 chat send and reply (API); AR 390 px probe 16 of 16 screens (34 PASS); command palette; CSP meta with 0 browser violations; prod alembic head 0036_contacts_rls; emulator cold start, 0 FATAL, language button fixed.
- Deployed but unit-only: chat reply fallback, worker task failure path, error reporting events, invite uses race, documents project tenant check, session expiry notice, boot retry and timeout, Google button hidden in the app.
- Not live: security response headers (../render.yaml ignored; dashboard step in `RENDER_HEADERS_STEP.md`, the owner, optional), lang-split (re-merged and live in b814d162; EN and AR cold login and EN to AR toggle probed on prod), weekly digest, owner paths.

## Added 2026-12-05
| # | Item | Owner | Done when |
|---|---|---|---|
| 9 | Standing backlog of 100+ tasks, worked as execution, inspection (batches of 25) and publish (batches of 50 with a rollback point). See `BACKLOG_PROCESS.md` | Lead + fronts | Never idle |
| 10 | Android hardening (log redaction, cleartext, download cap) is merged and CI-green; run it on a real device with a fresh APK | Lead + owner phone | Device login and one chat message pass |
| 11 | Memory "Load more" (B041) and immutable asset headers (B042): check on the emulator and in production | Lead | Smoke step or probe recorded |
| 12 | Smoke write checks: DONE, the document check (`A30_SMOKE_WRITE_DOCS=1`) and the task check (`A30_SMOKE_WRITE_TASKS=1`) are separate flags in `scripts/postdeploy_smoke.py`, covered by `tests/unit/test_smoke_postdeploy_writes_b7.py`; the task check may start a model run, so it stays off in production | Lead | Closed |
| 13 | Account self-delete and cold-start patch stay held until the owner decides after the handover | Lead | Real purge tested on a throwaway account first |
| 14 | Outside AI branches (`muse/<topic>`): CLOSED 2026-12-06. Muse was stopped by the owner's order; its task queue and chat file are archived under `03_Archive/A30_AI_Executive/muse/` | Lead | Closed |
