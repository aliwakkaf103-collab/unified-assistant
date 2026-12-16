# V1 announcement checklist

Do not announce v1 until every check below is yes, or the owner has explicitly
accepted the remaining item as out of scope. One yes/no check per item.

Sources, and nothing beyond them: `docs/FINISH_LINE.md` (11 finish-line items)
and `docs/V1_ACCEPTANCE.md` (39 acceptance rows), both read at base `39aaf91`
on 2026-12-05. Each check names its source page and row or item. Statuses are
the sources' own status text; the word in front of each status is the
`MASTER_PLAN_FULL_VERSION.md` status vocabulary: **built** (merged, gated,
deployed), **built, not live-tested**, **in progress**, **not built**, **held**
(owner decision or risk). Where a source records no current state, the status
says so instead of inventing one.

Count today: 50 checks — 19 yes, 30 not yet, 1 accepted as unit-only (B20).
The finish-line rule is "the project is done when all eleven are yes"
(`FINISH_LINE.md`); the acceptance rule is "v1 is complete when every
'Not yet' row below is either proven live or explicitly accepted by the owner
as out of scope" (`V1_ACCEPTANCE.md`).

## 1. Finish-line checks — source `docs/FINISH_LINE.md`

| # | Check (yes/no) | Status today |
|---|---|---|
| 1 | The owner installs `app-debug.apk` (from the `A30-debug-apk` artifact of the "A30 Android build" workflow — see `docs/ANDROID_INSTALL.md`), the loading screen shows "v2.1.0 (3)", then the website login appears in Arabic RTL and he signs in — confirmed by screenshot. | built, not live-tested — WebView hang fixed (build target chrome80, deployed `4cc4b379`); Firebase Robo run 4 on a Pixel 5 shows the site rendering; the owner's own phone check is still open. |
| 2 | On the phone, three WebView behaviours work: Back button goes back one page, a file upload works (for example into Knowledge), a download or export lands in Downloads — three separate yes/no taps by the owner. | built, not live-tested — owner taps pending. |
| 3 | Phone control from Settings: pair with a code from the website, run one safe command, see it complete on the website. | built, not live-tested — server side already 15/15 live; device side not yet tested. |
| 4 | The capped 100-op list (waves 1 to 4, 51 ops): every op live-counted — `docs/MATRIX` shows 51 of 51 PASS on the live build. (The matrix file is `MATRIX_wave34.md`, per the `FINISH_LINE.md` header update.) | in progress — today 40 live, 3 partial, 8 built but not counted. |
| 5 | Arabic placeholder strings are reviewed by the owner: the owner marks each reviewed or changed in one list; zero left unreviewed. | in progress — no count recorded in the source; the check has not yet passed. |
| 6 | Database safety: the weekly encrypted Neon dump to the owner's cloud drive is running — the drive holds at least 2 dumps, 7 days apart, and the newest decrypts and lists with `pg_restore`. | in progress — no current count recorded in the source; the check has not yet passed. |
| 7 | Restore proven once: restore the newest dump into a throwaway Neon branch and count tables and rows against live — counts match, then the branch is deleted. | built — restore proven 2026-12-03. |
| 8 | Neon free cap safe: compute use stays under 100 CU-h for December and the endpoint suspends when idle — Neon project `compute_time_seconds` under 360000 on 2026-12-31, and endpoint state shows idle at least once. | in progress — due 2026-12-31. |
| 9 | One free CI route for tests and APK builds is chosen by the owner and runs green once on current main. | in progress — GitHub Actions works again (rc1 APK run 47319994660, 2026-12-04); the owner still chooses the route and one green run on current main is pending. |
| 10 | Voice: one single text-to-speech call succeeds live (not a burst) once the Google quota recovers — HTTP 200 with audio on the live API. | built, not live-tested — Google quota 429 at time of writing. |
| 11 | Waves 5 to 8 (48 ops, reinstated by the owner on 2026-12-03): every op built, gated and live-probed — `MATRIX_wave34.md` shows 48 of 48 PASS on the live build. Nothing is shown to the owner until tested and ready. | in progress — built and gated on main; the v0.1-rc1 probe pack passed 75 of 75 on prod 2026-12-04, but the collective 48/48 live count is still open (see `FINISH_LINE.md` item 11 for the remaining list). |

## 2. Acceptance checks — source `docs/V1_ACCEPTANCE.md`

"Proven live" means checked on the deployed build (real browser, qa account,
or the owner's phone), with the date and deployed commit recorded. Unit tests
and local builds never count.

### A. Core platform

| # | Check (yes/no) | Who | Status today |
|---|---|---|---|
| A1 | Open the web URL, see the Arabic RTL shell; `GET /api/v1/readyz` returns ready. | Agent | built — Proven live 2026-12-03 (`4cc4b379`), re-confirmed 2026-12-04 (`0188d09d`), re-confirmed read-only 2026-12-04 ~03:17: web 200 with `lang="ar" dir="rtl"` and Arabic title, rendered login shell in headless Chrome; readyz 200 `ready`, db ok, worker heartbeat 130 s, `llm_key_present: true`, degraded empty; livez 200. |
| A2 | Register a fresh account through the UI; the code mail actually arrives. | Agent | built — Proven live 2026-12-04 (`0188d09d`, code mail sent after the env move). |
| A3 | Sign in with the owner account; `/admin/health` card loads with real numbers. | Agent | built — Proven live 2026-12-03 ~22:31 (`4cc4b379`). |
| A4 | Reload stays signed in; logout returns to the login screen; session hint cookie set and cleared. | Agent | built — Proven live 2026-12-04 (`0188d09d`). |
| A5 | Complete the Google flow from the login page in a desktop browser and land signed in. | Agent | built, not live-tested — Not yet; completion needs a real Google account. Initiation proven read-only 2026-12-04 ~03:17: button renders on the login page in headless Chrome (EN + AR), `GET /api/v1/auth/google/start` returns 200 with a well-formed `authorization_url`, and following it Google 302s to its account sign-in page with no `invalid_client` error. |
| A6 | Two disposable accounts see zero of each other's data; cross-tenant reads 404. | Agent | built — Proven live 2026-12-03 (`4cc4b379`), contacts RLS forced and re-proven 2026-12-04. |
| A7 | Open an old/unknown conversation link: 404, no 500. | Agent | built — Proven live 2026-12-03 22:02 (`4cc4b379`); supporting read-only signal 2026-12-04 ~03:18: SPA route serves 200 shell, `GET /api/v1/conversations/{zero-uuid}/messages` without a token returns clean 401 UNAUTHENTICATED (no 500). |

### B. Product features

| # | Check (yes/no) | Who | Status today |
|---|---|---|---|
| B1 | Send one message in a conversation on the phone; a reply streams back. | the owner | built, not live-tested — Not yet on his phone; covered by browser use (A1/A3 sessions). Lead to confirm whether browser coverage counts toward B1 or the row stays "Not yet" until the phone check. |
| B2 | Change password, list sessions, revoke one, log out all. | Agent | built — Proven live 2026-12-03 ~22:55 (`4cc4b379`, S04-S07). |
| B3 | Pin a memory, set expiry, import a markdown file. | Agent | built — Pin + expiry API proven 2026-12-03 (`4cc4b379`, P10/P13); import proven 2026-12-04 (`0188d09d`). |
| B4 | Import a contacts file, rows appear, isolated per user. | Agent | built — Proven live 2026-12-04 (`0188d09d`). |
| B5 | Upload a file into Knowledge, watch progress, cancel one. | Agent | built — Proven live 2026-12-04 (`0188d09d`). |
| B6 | Add a comment, see it and the cancel reason in the timeline. | Agent | built — Proven live 2026-12-04 (`0188d09d`). |
| B7 | Change a preference, reload, it sticks; language syncs. | Agent | built — Proven live 2026-12-04 (`0188d09d`). |
| B8 | Share a summary; the mail really arrives (sent via Gmail). | Agent | built — Proven live 2026-12-04 (`0188d09d`). |
| B9 | Go offline: banner appears; typed draft survives reload; quick capture saves. | Agent | built — Proven live 2026-12-04 (`0188d09d`). |
| B10 | Ctrl+K and Ctrl+Shift+K open the palette and act. | Agent | built — Proven live 2026-12-04 (`0188d09d`). |
| B11 | 390 px wide viewport: no horizontal scroll; Arabic screens included. | Agent | in progress — 390 px proven 2026-12-04 (`0188d09d`); Arabic mobile width for Wave 7/8 screens not yet. |
| B12 | Non-owner account gets 403 on S25/S26 owner endpoints. | Agent | in progress — Proven live 2026-12-04 (`0188d09d`); remaining owner-only paths (S14/S15 wiring, S16/S17, P25/P26 owner, owner POST /admin/invites) unit-only, not yet. |
| B13 | Owner opens `/admin/health`: all P27 fields render with live data. | Agent | built, not live-tested — Not yet (owner UI probe pending). |
| B14 | Approach the free-tier budget: warning shows actual-not-estimated numbers. | Agent | built, not live-tested — Not yet. |
| B15 | Trigger a reindex; a chat answer cites the right document. | Agent | held — Not yet (needs an embedding/model call; model tasks stay off in prod per guardrail). |
| B16 | Select items in a list, bulk bar appears and acts (W27); dismissal cards (P28); admin cards (W30). | Agent | in progress — Not yet (no selectable items found in the UI for qa28; W30 needs an admin qa account). Note: `MATRIX_wave34.md` (update 2026-12-04 13:58, v0.1-rc1 smoke, prod code `4b6bbc70`) lists the bulk bar among the 75 PASS probe pack — lead to re-check whether that closes the bulk-bar half. |
| B17 | Deploy twice; the old tab offers the update. | Agent | built, not live-tested — Not yet (needs two deploys to observe). |
| B18 | One text-to-speech call returns HTTP 200 with audio (no burst). | Agent | built, not live-tested — Not yet (Google quota 429; finish-line item 10). |
| B19 | Print a page; Lighthouse re-run after the PostHog deferral. | Agent | built — Proven live 2026-12-04: print proven (`0188d09d`); Lighthouse 12.8.2 re-run 2026-12-04 ~03:18 against the live URL, mobile: performance 79, accessibility 100, best-practices 100, SEO 100. |
| B20 | Trigger the 20/min route rule (S21). | Agent | Accepted, unit-only — Not provable live: stricter login limiters fire first (documented finding). Accepted as unit-only unless a safe probe is designed; not a blocker (see section 3). |

### C. Android app (the owner's phone)

Exact steps and order: `ANDROID_PHONE_TEST.md`.

| # | Check (yes/no) | Who | Status today |
|---|---|---|---|
| C1 | Install the CI APK; loading screen shows "v2.1.0 (3)", then the site. | the owner | built, not live-tested — Not yet. Firebase Robo run 4 rendered the site on a Pixel 5, 2026-12-03; the owner's phone is the acceptance. |
| C2 | Sign in with email and password (Google button hidden in-app by design). | the owner | built, not live-tested — Not yet. |
| C3 | Screens read right-to-left, nothing cut off. | the owner | built, not live-tested — Not yet. |
| C4 | Message sends, reply arrives. | the owner | built, not live-tested — Not yet. |
| C5 | Airplane mode shows the banner, removing it refreshes. | the owner | built, not live-tested — Not yet. |
| C6 | Kill from recents, reopen: still signed in. | the owner | built, not live-tested — Not yet. |
| C7 | Back goes one page back; a file uploads into Knowledge; an export lands in Downloads. | the owner | in progress — Not yet (finish-line item 2; download fixed for API 26-28 on `fix-android-download-permission`, unmerged). |

### D. Operations

| # | Check (yes/no) | Who | Status today |
|---|---|---|---|
| D1 | Newest dump decrypts; restore into a throwaway branch matches live counts. | Agent | built — Restore proven 2026-12-03 (50/50 tables, 3 differ only by newer rows). |
| D2 | A new encrypted dump lands on the owner's cloud drive after each weekly run. | Agent | in progress — Not yet verified end-to-end (schedule exists; verify after the next run). |
| D3 | The daily GitHub Actions uptime run is green. | Agent | built — Running: Actions healthy again 2026-12-04 (e.g. run 47226802825). |
| D4 | The digest mail arrives after the weekly run. | Agent + the owner | held — Not yet (workflow dispatch-only until secrets exist; see `.github/workflows/a30-weekly-digest.yml`). |
| D5 | Compute under 360000 s on 2026-12-31; endpoint idles. | Agent | in progress — Not yet (due 2026-12-31, finish-line item 8). |

## 3. Not blockers — explicitly out of v1 (source `docs/V1_ACCEPTANCE.md`)

These do not hold the announcement:

- Google sign-in completing inside the Android app (custom tab + deep link): post-v1.
- Skills execution stays OFF in production.
- ADR-0002 tier backfill: deferred, no user-visible change.
- S21 live proof: accepted as unit-only unless a safe probe is designed (check B20 above).
