# Settings reference

Environment settings the API reads, and what each one does. Names only —
never values. No password, key, token, or URL value is written here.

How settings are read: the core settings live in one frozen dataclass,
`Settings`, in `apps/api/app/config.py` (lines 17-30). Everything else is
read with `os.getenv` at the place that uses it; the "Read at" column gives
the first place found at base commit `a0ebc176`. Startup validation in
`apps/api/app/config.py` (`validate_security_config`, lines 52-96) fails
closed in staging/production: it rejects a wildcard in
`CORS_ALLOWED_ORIGINS`, a bad `COOKIE_SAMESITE`, a short or placeholder
`APP_SECRET_KEY`, a non-PostgreSQL `DATABASE_URL`, and a model provider
with no matching key.

## Core

| Setting | What it does | Read at |
|---|---|---|
| `APP_ENV` | Environment name (`development`, `staging`, `production`). Decides production behaviour throughout the code. | `apps/api/app/config.py:18` |
| `APP_SECRET_KEY` | Signs session tokens. Must be a strong random secret in staging/production. Rotating it invalidates all existing sessions. | `apps/api/app/config.py:19` |
| `ACCESS_TOKEN_TTL_SECONDS` | How long an access token lasts. | `apps/api/app/config.py:20` |
| `REFRESH_TOKEN_TTL_SECONDS` | How long a refresh token lasts. Expired refresh tokens are swept daily. | `apps/api/app/config.py:21` |
| `DATABASE_URL` | Database connection string. PostgreSQL is mandatory in staging/production; SQLite is development only. | `apps/api/app/config.py:22` |
| `REDIS_URL` | Redis connection string. | `apps/api/app/config.py:23` |
| `CORS_ALLOWED_ORIGINS` | Comma-separated list of origins allowed to call the API from a browser. A wildcard is forbidden when credentials are allowed. | `apps/api/app/config.py:24` |
| `COOKIE_SECURE` | Whether the session cookie is marked Secure. Also forced on in staging/production. | `apps/api/app/config.py:25` |
| `COOKIE_SAMESITE` | SameSite mode for the session cookie; must be `lax`, `strict`, or `none`. | `apps/api/app/config.py:26` |
| `MODEL_PROVIDER` | Which model provider to use: `auto`, `openai`, or `gemini`. | `apps/api/app/config.py:27` |
| `WORKER_POLL_INTERVAL_SECONDS` | How often the background worker polls for work. | `apps/api/app/config.py:28` |
| `AGENT_HEARTBEAT_STALE_SECONDS` | How old an agent heartbeat may be before the agent counts as stale. | `apps/api/app/config.py:29` |

## Model providers and embeddings

| Setting | What it does | Read at |
|---|---|---|
| `OPENAI_API_KEY` | Key for the OpenAI provider; required when `MODEL_PROVIDER` is `openai`, or when it is `auto` and no other provider key is set. | `apps/api/app/config.py:87` |
| `GEMINI_API_KEY` | Key for the Gemini provider; required when `MODEL_PROVIDER` is `gemini`, or when it is `auto` and no other provider key is set. Also required for voice transcription. | `apps/api/app/config.py:88` |
| `EMBEDDING_PROVIDER` | Which provider makes embeddings; falls back to `MODEL_PROVIDER`. A real provider is mandatory in staging/production. | `packages/providers/providers/embeddings.py:178` |
| `EMBEDDING_MODEL` | Embedding model name. | `packages/providers/providers/embeddings.py:191` |
| `EMBEDDING_DIMENSIONS` | Vector size for embeddings. | `packages/providers/providers/embeddings.py:179` |
| `DEV_EMBEDDING_DIMENSIONS` | Vector size for the deterministic development embedding provider only. | `packages/providers/providers/embeddings.py:197` |
| `MODEL_PRICING_JSON` | Pricing catalogue for models, loaded as JSON. | `packages/providers/providers/router.py:33` |

## Email

| Setting | What it does | Read at |
|---|---|---|
| `PUBLIC_APP_URL` | Public web address of the app; used to build links in emails (for example password-reset links). Must be HTTPS in staging/production. | `apps/api/app/email.py:13` |
| `SMTP_HOST` | SMTP server hostname for outgoing mail. | `apps/api/app/email.py:11` |
| `SMTP_PORT` | SMTP server port. | `apps/api/app/email.py:16` |
| `SMTP_USERNAME` | SMTP login name; must be set together with `SMTP_PASSWORD`. | `apps/api/app/email.py:14` |
| `SMTP_PASSWORD` | SMTP login secret. | `apps/api/app/email.py:15` |
| `SMTP_FROM_EMAIL` | Sender address on outgoing mail. | `apps/api/app/email.py:12` |
| `SMTP_USE_SSL` | Use implicit TLS for SMTP. | `apps/api/app/email.py:17` |
| `SMTP_STARTTLS` | Use STARTTLS for SMTP. At least one of `SMTP_USE_SSL` and `SMTP_STARTTLS` must be on. | `apps/api/app/email.py:18` |
| `A30_MAIL_FROM` | Fallback address used when sending the weekly security digest if `A30_DIGEST_TO` is not set. | `apps/api/app/services/security_digest.py:107` |
| `A30_MAIL_RETRY_BASE_DELAY` | Base delay between retries when sending transactional mail. | `apps/api/app/services/transactional_mail.py:225` |
| `A30_DIGEST_TO` | Recipient of the weekly security digest. | `apps/api/app/services/security_digest.py:107` |

## Auth and OAuth

| Setting | What it does | Read at |
|---|---|---|
| `OAUTH_TOKEN_ENCRYPTION_KEY` | Encrypts stored OAuth tokens. Rotating it makes stored tokens unreadable. | `apps/api/app/services/crypto_vault.py:13` |
| `GOOGLE_OAUTH_CLIENT_ID` | Google OAuth client id used when linking a Google account. | `apps/api/app/main.py:5323` |
| `GOOGLE_OAUTH_CLIENT_SECRET` | Google OAuth client secret used when linking a Google account. | `apps/api/app/main.py:5324` |
| `GOOGLE_SIGNIN_CLIENT_ID` | Google OAuth client id used for sign-in with Google (separate from account linking). | `apps/api/app/services/google_signin.py:30` |
| `GOOGLE_SIGNIN_CLIENT_SECRET` | Google OAuth client secret used for sign-in with Google. | `apps/api/app/services/google_signin.py:31` |
| `GOOGLE_SIGNIN_REDIRECT_URI` | Redirect URI for sign-in with Google. | `apps/api/app/services/google_signin.py:32` |
| `A30_REQUIRE_REGISTRATION_CODE` | When on, registration requires a code; off in development unless this is set. | `apps/api/app/main.py:898` |

## Database and migrations

| Setting | What it does | Read at |
|---|---|---|
| `MIGRATION_DATABASE_URL` | Connection string the entrypoint uses to run migrations on start. | `apps/api/render_entrypoint.py:23` |
| `A30_NEON_MIGRATION_URL` | Neon connection string used by the entrypoint for migrations. | `apps/api/render_entrypoint.py:28` |
| `DB_HOST` | Database host used by the entrypoint. | `apps/api/render_entrypoint.py:25` |
| `DB_PORT` | Database port used by the entrypoint. | `apps/api/render_entrypoint.py:26` |
| `DB_NAME` | Database name used by the entrypoint. | `apps/api/render_entrypoint.py:27` |
| `POSTGRES_APP_PASSWORD` | Password for the application database role, used by the entrypoint. | `apps/api/render_entrypoint.py:24` |
| `POSTGRES_ENFORCE_APP_ROLE` | When on, database sessions switch to the limited application role. | `apps/api/app/db.py:802` |
| `DB_POOL_ENABLED` | Whether the database connection pool is used. | `apps/api/app/db.py:705` |
| `DB_CONNECT_TIMEOUT_SECONDS` | How long a database connection attempt may take. | `apps/api/app/db.py:680` |

## Rate limits

| Setting | What it does | Read at |
|---|---|---|
| `RATE_LIMIT_PER_MINUTE` | Requests allowed per minute per client on the general API limiter. | `apps/api/app/rate_limit.py:44` |
| `AUTH_RATE_LIMIT_PER_MINUTE` | Requests allowed per minute per client on auth endpoints. | `apps/api/app/rate_limit.py:49` |
| `LOGIN_EMAIL_RATE_LIMIT_PER_MINUTE` | Login attempts allowed per minute per email address. | `apps/api/app/rate_limit.py:58` |

## Operations

| Setting | What it does | Read at |
|---|---|---|
| `A30_MAINTENANCE_MODE` | When on, all non-health requests get 503 `MAINTENANCE_MODE`. | `apps/api/app/main.py:278` |
| `READYZ_DB_CACHE_SECONDS` | How long a successful database check is cached for the readiness endpoint. | `apps/api/app/main.py:466` |
| `TRUST_CLIENT_IP_HEADER` | Name of the header to trust for the client IP (for example when behind a proxy). Unset means do not trust any header. | `apps/api/app/client_ip.py:31` |
| `A30_PROMETHEUS_PUBLIC` | Whether the Prometheus metrics endpoint is public. Default `0`: closed, needs a session with `usage:read`. | `apps/api/app/deps.py:108` |
| `RENDER_GIT_COMMIT` | Commit the deployment was built from; shown shortened in the admin status response. Set by Render. | `apps/api/app/main.py:1725` |
| `PORT` | Port the API listens on. Set by Render. | `apps/api/render_entrypoint.py:90` |
| `A30_LOCKDOWN` | When on, only listed emails may sign in. | `apps/api/app/lockdown.py:20` |
| `A30_LOCKDOWN_ALLOWED_EMAILS` | Comma-separated emails allowed in during lockdown. | `apps/api/app/lockdown.py:27` |
| `POSTHOG_PROJECT_TOKEN` | PostHog project token for product analytics. | `apps/api/app/analytics.py:9` |
| `POSTHOG_HOST` | PostHog host for product analytics. | `apps/api/app/analytics.py:10` |

## Product limits

| Setting | What it does | Read at |
|---|---|---|
| `SKILL_DAILY_RUN_LIMIT` | Maximum skill runs per day. | `apps/api/app/skill_foundry_api.py:129` |
| `MEMORY_PIN_LIMIT` | Maximum pinned memories. | `apps/api/app/memory_pins.py:20` |
| `MEMORY_NEARDUPE_SCAN_LIMIT` | How many memories are scanned when looking for near-duplicates. | `apps/api/app/main.py:3441` |
| `MEMORY_CURATION_ACTIVE_LIMIT` | How many active memories the auto-curation pass considers. | `apps/api/app/main.py:3291` |
| `KNOWLEDGE_FULL_SCAN_MAX` | Maximum rows for the full-scan path in knowledge search. | `apps/api/app/services/knowledge.py:16` |
| `KNOWLEDGE_ANN_CANDIDATES` | How many candidates the approximate-nearest-neighbour search returns. | `apps/api/app/services/knowledge.py:17` |
| `A30_MAX_CHILD_TASKS` | Maximum child tasks per plan. | `apps/api/app/services/task_tree.py:36` |
| `A30_BUDGET_WARN_PCT` | Spend percentage at which budget warnings fire. | `apps/api/app/services/budget_warnings.py:16` |
| `A30_CONVERSATION_RETENTION_DAYS` | How long conversations are kept before retention cleanup. | `apps/api/app/services/conversation_retention.py:22` |
| `A30_MEMORY_AUTOCURATE` | Whether automatic memory curation runs. | `apps/api/app/services/memory_curation.py:33` |
| `A30_MEMORY_AUTOCURATE_MIN_CONFIDENCE` | Minimum confidence for a memory to be auto-curated. | `apps/api/app/services/memory_curation.py:38` |
| `A30_CREDENTIAL_SWEEP_MARGIN_DAYS` | How many days before expiry a credential counts as expiring in the sweep. | `apps/api/app/services/credential_sweep.py:20` |
| `A30_GMAIL_EXPIRY_WARN_DAYS` | How many days before expiry to warn about a Gmail token. | `apps/api/app/services/gmail_token_maintenance.py:36` |

## Voice

| Setting | What it does | Read at |
|---|---|---|
| `VOICE_TIMEOUT_SECONDS` | Timeout for a voice transcription call. | `packages/providers/providers/voice.py:132` |
| `VOICE_TRANSCRIBE_MODEL` | Model used to transcribe voice notes. | `packages/providers/providers/voice.py:145` |
| `VOICE_MAX_CONCURRENT` | How many voice transcriptions may run at once. | `apps/api/app/main.py:3558` |
| `TTS_MODEL` | Model used for text-to-speech. | `packages/providers/providers/voice.py:221` |
| `TTS_VOICE` | Voice used for text-to-speech. | `packages/providers/providers/voice.py:222` |

## Backup, monitoring, support

| Setting | What it does | Read at |
|---|---|---|
| `A30_BACKUP_REPORT_TOKEN` | Token that authenticates backup status reports. | `apps/api/app/backup_status.py:36` |
| `A30_BACKUP_REPORT_TENANT_ID` | Tenant the backup status report belongs to. | `apps/api/app/backup_status.py:37` |
| `A30_BACKUP_MAX_AGE_DAYS` | How old a backup may be before the monitor flags it. | `apps/api/app/services/monitors.py:113` |
| `A30_MONITOR_URLS` | Comma-separated URLs the uptime monitor checks. | `apps/api/app/services/monitors.py:165` |
| `A30_MONITOR_STUCK_HOURS` | How long a task may sit without progress before the monitor flags it as stuck. | `apps/api/app/services/monitors.py:24` |
| `SUPPORT_EMAIL` | Support email address shown on the support page. | `apps/api/app/support_api.py:29` |
| `SUPPORT_WHATSAPP` | Support WhatsApp contact shown on the support page. | `apps/api/app/support_api.py:30` |

## Not API settings

These names appear in the repo but are not read by the API code:

- `A30_SMOKE_EMAIL`, `A30_SMOKE_PASSWORD`, `A30_SMOKE_WRITE_DOCS`,
  `A30_SMOKE_WRITE_TASKS` — read by `scripts/postdeploy_smoke.py`, not by
  the API.
- `RENDER_API_KEY` — read by `scripts/render_deploy.py`, not by the API.
- `POSTGRES_DB`, `POSTGRES_ADMIN_USER`, `POSTGRES_ADMIN_PASSWORD`,
  `REDIS_PASSWORD`, `GRAFANA_ADMIN_USER`, `GRAFANA_ADMIN_PASSWORD`,
  `TLS_CERT_DIR` — named in `.env.example` for the self-hosted Docker
  Compose stack; the API code does not read them.
