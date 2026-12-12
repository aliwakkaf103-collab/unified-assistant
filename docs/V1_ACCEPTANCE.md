# V1 acceptance checklist

One verifiable list: **v1 is complete when every "Not yet" row below is either proven live
or explicitly accepted by the owner as out of scope.** Rules:

- "Proven live" means checked on the deployed build (real browser, qa account, or the owner's
  phone), with the date and deployed commit recorded. Unit tests and local builds never
  count. Update a row only with probe evidence.
- "Who": **Agent** = an Instinct agent can run the check against the live deployment.
  **the owner** = needs the owner, his account, or his phone.
- Statuses pulled from `01_Projects/A30_AI_Executive/AI_STATE.md` (2026-12-04 ~01:55 update), `MATRIX_wave34.md`, and
  `OPEN_ITEMS.md` on 2026-12-04.
- Read-only re-audit 2026-12-04 ~03:17 (+03) by builder B2: public endpoints, rendered
  pages in headless Chrome, no credentials and no authenticated calls. Rows touched: A1, A5,
  A7, B19. Everything else was out of read-only reach and is unchanged. Hardening waves 1-4 (51 ops) are tracked as a block in
  `MATRIX_wave34.md` (41 live-probed, 4 partial, the rest owner-only/unit-only) and are not
  repeated row by row here.

## A. Core platform

| # | Feature | Exact live check | Who | Status |
|---|---|---|---|---|
| A1 | Site and API serve | Open the web URL, see the Arabic RTL shell; `GET /api/v1/readyz` returns ready | Agent | Proven live 2026-12-03 (`4cc4b379`), re-confirmed 2026-12-04 (`0188d09d`), re-confirmed read-only 2026-12-04 ~03:17: web 200 with `lang="ar" dir="rtl"` and Arabic title, rendered login shell in headless Chrome (EN and AR toggle both render); readyz 200 `ready`, db ok, worker heartbeat 130 s, `llm_key_present: true`, degraded empty; livez 200. The deployed commit is not exposed on public endpoints |
| A2 | Email/password registration + login code mail | Register a fresh account through the UI; the code mail actually arrives | Agent | Proven live 2026-12-04 (`0188d09d`, code mail sent after the env move) |
| A3 | Owner sign-in through the real UI | Sign in with the owner account; `/admin/health` card loads with real numbers | Agent | Proven live 2026-12-03 ~22:31 (`4cc4b379`) ; re-proven 2026-12-06 12:54 +03 on `a30d2c9d` after a password reset through the real reset form (mail arrives, new password signs in, shell loads signed in)|
| A4 | Session persistence + logout | Reload stays signed in; logout returns to the login screen; session hint cookie set and cleared | Agent | Proven live 2026-12-04 (`0188d09d`) |
| A5 | Google sign-in in a browser | Complete the Google flow from the login page in a desktop browser and land signed in | Agent | Not yet; completion needs a real Google account. Initiation proven read-only 2026-12-04 ~03:17: button renders on the login page in headless Chrome (EN + AR), `GET /api/v1/auth/google/start` returns 200 with a well-formed `authorization_url` (client_id, API callback redirect_uri, state, 600 s expiry), and following it Google 302s to its account sign-in page with no `invalid_client` error. (In the Android app the button is hidden by v1 decision 2026-12-04; in-app completion is post-v1, see `OPEN_ITEMS.md`) |
| A6 | Tenant isolation | Two disposable accounts see zero of each other's data; cross-tenant reads 404 | Agent | Proven live 2026-12-03 (`4cc4b379`), contacts RLS forced and re-proven 2026-12-04 |
| A7 | Stale conversation handling | Open an old/unknown conversation link: 404, no 500 | Agent | Proven live 2026-12-03 22:02 (`4cc4b379`); supporting read-only signal 2026-12-04 ~03:18: SPA route serves 200 shell, `GET /api/v1/conversations/{zero-uuid}/messages` without a token returns clean 401 UNAUTHENTICATED (no 500) |

## B. Product features

| # | Feature | Exact live check | Who | Status |
|---|---|---|---|---|
| B1 | Chat: send a message, get a reply | Send one message in a conversation; a reply streams back | the owner | Not yet on his phone; covered by browser use (A1/A3 sessions) |
| B2 | Password change + session management | Change password, list sessions, revoke one, log out all | Agent | Proven live 2026-12-03 ~22:55 (`4cc4b379`, S04-S07) |
| B3 | Memory: pin, expiry, import | Pin a memory, set expiry, import a markdown file | Agent | Pin + expiry API proven 2026-12-03 (`4cc4b379`, P10/P13); import proven 2026-12-04 (`0188d09d`) |
| B4 | Contacts: list + import | Import a contacts file, rows appear, isolated per user | Agent | Proven live 2026-12-04 (`0188d09d`) |
| B5 | Documents: upload with progress/cancel | Upload a file into Knowledge, watch progress, cancel one | Agent | Proven live 2026-12-04 (`0188d09d`) |
| B6 | Tasks: comments + timeline | Add a comment, see it and the cancel reason in the timeline | Agent | Proven live 2026-12-04 (`0188d09d`) |
| B7 | Preferences (language, theme, tone) | Change a preference, reload, it sticks; language syncs | Agent | Proven live 2026-12-04 (`0188d09d`) |
| B8 | Share summary by email | Share a summary; the mail really arrives (sent via Gmail) | Agent | Proven live 2026-12-04 (`0188d09d`) |
| B9 | Offline indicator + draft autosave + quick capture | Go offline: banner appears; typed draft survives reload; quick capture saves | Agent | Proven live 2026-12-04 (`0188d09d`) |
| B10 | Command palette | Ctrl+K and Ctrl+Shift+K open the palette and act | Agent | Proven live 2026-12-04 (`0188d09d`) |
| B11 | Mobile layout | 390 px wide viewport: no horizontal scroll; Arabic screens included | Agent | 390 px proven 2026-12-04 (`0188d09d`); Arabic mobile width for Wave 7/8 screens not yet |
| B12 | Non-owner cannot reach admin/owner APIs | Non-owner account gets 403 on S25/S26 owner endpoints | Agent | Proven live 2026-12-04 (`0188d09d`); remaining owner-only paths (S14/S15 wiring, S16/S17, P25/P26 owner, owner POST /admin/invites) unit-only, not yet |
| B13 | Owner health UI fields | Owner opens `/admin/health`: all P27 fields render with live data | Agent | Not yet (owner UI probe pending) |
| B14 | Budget warning (P19) | Approach the free-tier budget: warning shows actual-not-estimated numbers | Agent | Not yet |
| B15 | Reindex (P23) + citations (P24) | Trigger a reindex; a chat answer cites the right document | Agent | Not yet (needs an embedding/model call; model tasks stay off in prod per guardrail) |
| B16 | Bulk-select bar (W27) + dismissal cards (P28) + admin cards (W30) | Select items in a list, bulk bar appears and acts | Agent | Not yet (no selectable items found in the UI for qa28; W30 needs an admin qa account) |
| B17 | Service-worker update notice (W18) | Deploy twice; the old tab offers the update | Agent | Not yet (needs two deploys to observe) |
| B18 | Voice: one single TTS call | One text-to-speech call returns HTTP 200 with audio (no burst) | Agent | Not yet (Google quota 429; finish-line item 10) |
| B19 | Print + web quality | Print a page; Lighthouse re-run after the PostHog deferral | Agent | Proven live 2026-12-04: print proven (`0188d09d`); Lighthouse 12.8.2 re-run 2026-12-04 ~03:18 against the live URL, mobile: performance 79, accessibility 100, best-practices 100, SEO 100 (B2 setup). Same-day run on a different machine (npm lighthouse, mobile profile, login page, 3 runs): performance 0.65-0.69, LCP about 5 s, TBT 490-620 ms. Numbers are not comparable across setups; compare only within one setup. |
| B20 | Per-route rate limits (S21) | Trigger the 20/min route rule | Agent | Not provable live: stricter login limiters fire first (documented finding; `01_Projects/A30_AI_Executive/AI_STATE.md`) |

## C. Android app (the owner's phone)

Exact steps and order: `ANDROID_PHONE_TEST.md`.

| # | Feature | Exact live check | Who | Status |
|---|---|---|---|---|
| C1 | App opens the site | Install the CI APK; loading screen shows "v2.1.0 (3)", then the site | the owner | Not yet. (Firebase Robo run 4 rendered the site on a Pixel 5, 2026-12-03; the owner's phone is the acceptance) |
| C2 | Login on the phone | Sign in with email and password (Google button hidden in-app by design) | the owner | Not yet |
| C3 | Arabic RTL on the phone | Screens read right-to-left, nothing cut off | the owner | Not yet |
| C4 | Send a message on the phone | Message sends, reply arrives | the owner | Not yet |
| C5 | Offline banner on the phone | Airplane mode shows the banner, removing it refreshes | the owner | Not yet |
| C6 | Session survives app kill | Kill from recents, reopen: still signed in | the owner | Not yet |
| C7 | Back / upload / download in the WebView | Back goes one page back; a file uploads into Knowledge; an export lands in Downloads | the owner | Not yet (finish-line item 2; download fixed for API 26-28 on `fix-android-download-permission`, unmerged) |

## D. Operations

| # | Feature | Exact live check | Who | Status |
|---|---|---|---|---|
| D1 | Encrypted backup + restore | Newest dump decrypts; restore into a throwaway branch matches live counts | Agent | Restore proven 2026-12-03 (50/50 tables, 3 differ only by newer rows) |
| D2 | Weekly backup recurrence | A new encrypted dump lands on the owner's cloud drive after each weekly run | Agent | Not yet verified end-to-end (schedule exists; verify after the next run) |
| D3 | Uptime monitor | The daily GitHub Actions uptime run is green | Agent | Running: Actions healthy again 2026-12-04 (e.g. run 47226802825) |
| D4 | Weekly digest mail | The digest mail arrives after the weekly run | Agent + the owner | Not yet (workflow dispatch-only until secrets exist; see `.github/workflows/a30-weekly-digest.yml`) |
| D5 | Neon free-cap safety | Compute under 360000 s on 2026-12-31; endpoint idles | Agent | Not yet (due 2026-12-31, finish-line item 8) |

## E. Added 2026-12-06 (deploy `a30d2c9d`, live, signed in as the owner)

| # | Feature | Exact live check | Who | Status |
|---|---|---|---|---|
| E1 | Emergency stop and resume (M7) | Stop, read state, resume with the confirmation phrase, read state | Agent | Proven live 2026-12-06 12:56 +03 (`a30d2c9d`): state false, stop 200 (state true), resume without confirmation 422, resume with confirmation 200 (state false). Both events show in the audit log page. Stopped for about 12 seconds on the owner's tenant. 0 tasks and 0 device commands were queued, so the cancel counts were 0: cancellation of real queued work is NOT live-proven |
| E2 | Budget reservations (atomic budget check) | A chat call reserves, spends, releases under the limit | Agent | NOT live-probed (needs a model call, held by the no-model-tasks rule). Tables exist on prod Neon (head `0041`, read-only check 2026-12-06) |
| E3 | Worker fencing | Two workers, one lease | Agent | NOT live-probable: the worker is disabled on the mirror |
| E4 | Reset and sign-in mail on the mirror | Request a reset; the mail arrives | Agent | Proven live 2026-12-06 12:50 +03 after the mail variables were copied to Railway |
| E5 | Budgets page | Open the page: real forecast and per-model spend | Agent | Page renders with live data 2026-12-06 (forecast $0.03 of $200). The warning near the limit (B14) is still NOT proven |

B13 note, 2026-12-06: the health panel is not shown to this account on the audit and admin page, so B13 stays NOT proven.

## Explicitly out of v1 (accepted, do not chase)

- Google sign-in completing inside the Android app (custom tab + deep link): post-v1, listed in `OPEN_ITEMS.md`.
- Skills execution stays OFF in production.
- ADR-0002 tier backfill: deferred, no user-visible change.
- S21 live proof: accepted as unit-only unless a safe probe is designed.
