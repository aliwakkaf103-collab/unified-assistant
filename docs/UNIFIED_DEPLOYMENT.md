# Unified assistant: deployment notes

Notes from the unification work that a deploy of the merged product needs.
They complement (do not replace) the A30 runbooks in this directory.

## PostgreSQL

- **initdb with UTF8.** A cluster initialized with the C locale defaults to
  SQL_ASCII; psycopg then returns bytes and SQLAlchemy's version detection
  breaks. Rehearsal used `initdb -E UTF8 --locale=C.UTF-8`.
- **pgvector pairing.** The user-space rehearsal ran PostgreSQL 18.7 with
  pgvector 0.8.6 (conda-forge's current compatible pair). Before any cutover,
  run the migration suite against the actual production major version; the
  hosted provider's major was not verified during unification.
- All 106 migrations (through 0054 `user_briefs`) apply cleanly on a fresh
  database, and row-level security was proven: a tenant-scoped role sees only
  its rows, and a session without tenant context sees none.

## Worker cadence

- `A30_REMINDER_DELIVERY_INTERVAL_SECONDS` (default 60) drives the loop that
  runs `run_reminder_delivery_safely` (due reminders) and
  `run_brief_delivery_safely` (due brief subscriptions) each tick.
- Delivery goes through the user's Telegram link, or falls back to a
  `reminder`/`brief` notification record when no link exists.

## Voice (Telegram)

- `TELEGRAM_BOT_TOKEN`, `TELEGRAM_WEBHOOK_SECRET`: channel credentials.
- `GEMINI_API_KEY`, `STT_MODEL` (default `gemini-3.5-flash`): STT for voice
  input. Unverified against the live API as of this writing.
- `VOICE_DATA_DIR` (default `data/voice`): TTS cache directory.
- TTS: Gemini voice first (`TTS_VOICE`), Edge TTS (`ar-SY-AmanyNeural`)
  fallback; output is converted to OGG/Opus for Telegram.
- **ffmpeg is a hard runtime dependency** for voice (mp3/wav -> OGG/Opus via
  `libopus`, and audio splitting for long notes). The container/image must
  ship it; without it voice silently degrades to text-only.

## Persona and content

- The default persona prompt uses a `{name}` placeholder; no personal
  identity is baked into the tree.
- Helper home city for prayer/weather defaults is env-configurable.

## Publication

- The sanitized public snapshot lives on the orphan branch `publish-main`
  (single commit, always rebuilt to match `main`; verify with
  `git diff main publish-main --stat` returning nothing).
- Publication to a new remote repository is a held, separately authorized
  step.
