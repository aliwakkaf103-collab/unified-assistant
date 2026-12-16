# Unified assistant: no-cost isolated test deployment

The first choice is a private, loopback-only web pilot, with a fresh SQLite
file, synthetic accounts and `MODEL_PROVIDER=mock`. This requires no hosted
account, live bot or model key. Use `APP_ENV=development`, serve the built web
bundle with `UNIFIED_WEB_DIST` or a same-origin local proxy, and bind only to
`127.0.0.1`. Never expose the development seed or credentials to the network.
The capability reply states that live model chat and Telegram/voice are off.

The alternatives below were not deployed. Do not point them at an existing
app, bot, database or secrets.

## Option A - single machine, docker-compose (container build unverified)

`infra/containers/docker-compose.yml` already wires: pgvector Postgres 16,
alembic migrations, API, web (nginx), worker. Every component was verified
today on this codebase: all 106 migrations apply and pass RLS checks on real
PostgreSQL, the API serves the acceptance scenario 10/10, the web app builds
and was exercised in a real browser. Docker itself was not available in the
build sandbox, so the image build is the one unverified step.

Requirements: any machine with Docker (a laptop, a free-tier VM such as
Oracle Cloud Always Free). Cost: zero. Isolation: total.

Steps:
1. Copy `.env.example` to `.env`; set `POSTGRES_APP_PASSWORD` (24+ chars),
   `APP_SECRET_KEY`, `OAUTH_TOKEN_ENCRYPTION_KEY`.
2. `docker compose -f infra/containers/docker-compose.yml up --build`.
3. Telegram: set `TELEGRAM_BOT_TOKEN` + `TELEGRAM_WEBHOOK_SECRET` and point the
   bot webhook at the machine (needs a public URL, e.g. a tunnel for a laptop).
4. Voice (optional): set `GEMINI_API_KEY`, `STT_MODEL`; ffmpeg is now in the
   API image. Without keys, voice degrades to text-only by design.

## Option B - Render free tier (hosted, verified current terms)

Example blueprint: `infra/render.unified.yaml` (not applied). It builds the
web app into the API image and serves both on one origin. Use the exact final
HTTPS origin in `CORS_ALLOWED_ORIGINS`, `PUBLIC_APP_URL`, and `A30_WEB_URL`.
`MIGRATION_DATABASE_URL` points to the isolated database owner; the startup
script derives the restricted `ai_app_user` runtime URL from it. Production
startup requires a real matching model key as well as strong secrets. Do not
fill any optional Telegram settings with legacy credentials.

The active deploy must use a reviewed revision containing these changes.
Do not apply the example against an older branch. The image build and hosted
startup still need verification. See https://render.com/docs/free for current
terms: free services sleep and the free database expires after 30 days. Treat
this option as an interactive preview only, not timely reminder hosting.

## First live smoke (when a deployment is chosen)

Dedicated test resources only: a NEW Telegram test bot (not the legacy A30 or
Korona bots), a fresh database, synthetic accounts. No live cutover, no legacy
account changes, no migration of real data. Suggested order: (1) health +
register/login over HTTPS, (2) web chat turn, (3) test-bot link + Telegram
turn, (4) one reminder end to end, (5) one brief delivery, (6) voice note in
(if a Gemini key is configured). Each step re-proves the integration on the
merged product before any release claim is made (see "Counts kept separate"
in UNIFICATION.md).

## Where the pilot runs

For hands-on use of the local preview, pick a computer that can run the app.
A shareable pilot is separate: choose a test host, a fresh database, and, for
Telegram, a dedicated test bot with a new webhook secret. To test real model
replies, use an approved test provider credential. To test punctual delivery,
choose an always-on runtime. In-app delivery is the fallback when a Telegram
send is rejected or its acknowledgement is unclear. Neither transport is
exactly-once across crashes or ambiguous acknowledgements.
