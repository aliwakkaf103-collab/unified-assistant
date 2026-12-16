# A30 AI platform: architecture on one page

For someone new to the repo. Verified against the code on 2026-12-05 (commit `196805d4`).
Deeper detail: `docs/PRODUCTION_DEPLOYMENT_GUIDE.md`, `docs/OPERATIONS_RUNBOOK.md`,
`docs/SECURITY_SOC_ARCHITECTURE.md`.

## The pieces

```
Browser / Android app (WebView)
        |
        v
Static web app -------------->  API service (one container runs two processes)
(apps/web, React + Vite)        - apps/api: FastAPI, serves /api/v1/*
on the host's free static       - apps/worker: queue consumer and periodic jobs
plan, SPA rewrite to            (same image, started by apps/api/render_entrypoint.py)
/index.html                          |
                                     v
                       Postgres (Neon free plan in production)
                       Redis (host's free keyvalue instance)
                                     |
                       External free services: Google Gemini (chat models
                       and TTS), Gmail push (optional), PostHog (analytics)
```

- **apps/web**: React + TypeScript (Vite). Built with `npm ci && npm run build`, served as
  static files. Arabic RTL is the default UI; `apps/web/src/i18n/translations.ts` holds
  every user-facing string.
- **apps/api**: FastAPI. Entrypoint in production is `apps/api/render_entrypoint.py`:
  it runs the Alembic migrations with the managed database owner, then starts the API and
  the worker as two processes in the same container, both using a restricted database
  role. Health: `/api/v1/readyz` (checks dependencies), `/api/v1/livez` (process is up).
- **apps/worker**: background jobs: agent task execution, Gmail maintenance, the
  conversation retention sweep (soft-deleted chats are hard-purged after 30 days, checked
  every 6 hours by default), credential sweep, budget warnings. Monitors and the agent
  supervisor ship in the code but stay off until `A30_MONITORS_ENABLED` is set.
- **apps/android**: Kotlin shell that loads the website in a WebView. Google sign-in is
  hidden inside it on purpose; email + password is the sign-in path there.
- **apps/skill_runner**: isolated runner for drafted skills. Skill execution is off in
  production.
- **packages/**: shared domain, contracts, policies and provider code used by api/worker.
- **infra/**: containers/Dockerfile.api, backup and Neon migration scripts.

## Data and tenancy

- One Postgres database; every table is scoped by tenant and users see only their own
  data (checked live with two test accounts).
- Production uses Neon (free plan). `render.yaml` still declares a Render Postgres for
  fresh-host setups; the old Render database is scheduled for suspension and production
  no longer depends on it. Details: `docs/DISASTER_RECOVERY.md`.
- Encrypted backups go to the owner's own cloud storage; one restore was proven on a
  throwaway branch (2026-12-03).

## Deploys

- The repo is public. The `main` branch is the only deployed branch; agents work on
  `b7/` branches and one lead agent merges and deploys.
- A push alone does not deploy (observed 2026-12-04). The merge agent triggers the deploy
  after checks pass; `scripts/render_deploy.py` triggers one by hand (dry run unless
  `--go`). See `docs/OPERATIONS_RUNBOOK.md` section 2.1.
- Gate before any deploy: `tsc --noEmit`, `vitest run` (apps/web), and `pytest`.

## Cost

Everything runs on free plans: hosting (static + one container + Redis), Neon, Gemini
quota, GitHub Actions. No paid feature exists; anything that needs payment is out of
scope by owner rule. Free-tier numbers and monitoring: `docs/FREE_TIER_LIMITS_AND_MONITORING.md`.
