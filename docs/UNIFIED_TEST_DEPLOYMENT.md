# Unified assistant: no-cost isolated test deployment

Two verified options for letting users try the merged product without touching
the legacy A30/Korona deployments, Neon, or any paid resource. Neither has
been applied; both are prepared only.

## Option A - single machine, docker-compose (fully verified components)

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

Prepared blueprint: `infra/render.unified.yaml` (not applied). Current free
terms verified from https://render.com/docs/free on 2026-12-12:

- Free web services exist (750 instance-hours/month per workspace; one
  always-on service uses ~720 - it fits).
- Free services spin down after 15 idle minutes (~1 min cold start).
- Free Render Postgres exists but EXPIRES 30 days after creation - acceptable
  for a time-boxed test release, not beyond.
- Free Key Value exists; the app does not require Redis (readiness probe is
  optional), so none is provisioned.
- Background workers are NOT a free service type, so the blueprint runs the
  API and the reminder/brief worker loop in ONE web service process.

Consequences for the demo:
- After 15 idle minutes the service sleeps; the next web or Telegram request
  wakes it (~1 min delay). Reminder/brief delivery runs while awake; an
  external free ping (e.g. cron-job.org against /api/v1/readyz every 5
  minutes) keeps it awake during a demo window - Ali's call.
- The free Postgres must be recreated (or upgraded) after 30 days.

## First live smoke (when a deployment is chosen)

Dedicated test resources only: a NEW Telegram test bot (not the legacy A30 or
Korona bots), a fresh database, synthetic accounts. No live cutover, no legacy
account changes, no migration of real data. Suggested order: (1) health +
register/login over HTTPS, (2) web chat turn, (3) test-bot link + Telegram
turn, (4) one reminder end to end, (5) one brief delivery, (6) voice note in
(if a Gemini key is configured). Each step re-proves the integration on the
merged product before any release claim is made (see "Counts kept separate"
in UNIFICATION.md).

## Exact decisions needed from Ali

1. Publication of the repo (held): the blueprint needs the public repo URL
   and default branch name.
2. Which option: A (own machine, full isolation) or B (hosted URL anyone can
   open, Render account needed, 30-day database expiry).
3. A Telegram bot token for the test instance (from BotFather), and whether
   to reuse the existing bot or create a separate test bot.
4. Model provider keys for the test deployment (without keys, model chat
   falls back to the honest unavailable path; helpers/smalltalk/reminders/
   briefs still work).
5. Optional: Gemini key for voice-in/out; a keep-alive ping for option B.
