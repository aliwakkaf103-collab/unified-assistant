# Unified Assistant (A30 + Korona)

This repository is the consolidation of two private projects into one:
the **A30** multi-tenant assistant platform (API, worker, web app, Telegram
channel adapter, tool gateway) and **Korona**, a Syrian-Arabic personal
assistant (language/persona layer, reminders, briefs, helpers). The goal is
one general assistant with a web app and Telegram as entrypoints to the same
conversation, plus scoped, read-only-first plugins.

**Consolidation plan, decision record and port status: [docs/UNIFICATION.md](docs/UNIFICATION.md).**

Verified locally: full Python unit gate (3,100+ tests), web suite (710 tests),
TypeScript check, and Ruff are green; the first cross-channel conversation and
plugin-scope slices pass. Nothing here is deployed from this repository yet.

---

# A30 AI Executive — Platform & Modular Monolith

منصة وكيل ذكاء اصطناعي تنفيذي متعددة المستأجرين والأجهزة، مبنية وفق وثيقة التسليم `A30_AI_Executive_Developer_Handoff_v5_AR.docx` (V4/V5) وسجل القرارات `docs/adr/0001-baseline-decisions.md`.

للمستخدم الأول: [docs/QUICKSTART_AR.md](docs/QUICKSTART_AR.md). فهرس الوثائق: [docs/INDEX.md](docs/INDEX.md). حالة المشروع الحالية (للقراء الخارجيين): [docs/PROJECT_STATUS.md](docs/PROJECT_STATUS.md).

## البنية (Monorepo)
- `apps/api`: واجهة FastAPI (`/api/v1`) مع المصادقة، عزل المستأجرين عبر PostgreSQL `FORCE RLS`، Idempotency، CloudEvents Outbox، وسجل التدقيق.
- `apps/worker`: منفذ المهام، بوابة السياسات L1–L5، ناشر أحداث Outbox، ومراقب Heartbeat.
- `apps/web`: لوحة تحكم React + TypeScript بواجهة عربية كاملة (`RTL`).
- `packages/domain`, `packages/contracts`, `packages/policies`, `packages/providers`: طبقات النطاق والعقود والسياسات والمزودين.
- `migrations/`: ترحيلات Alembic (الرأس الحالي هو أحدث ملف مرقّم في `migrations/versions/`) ومخطط PostgreSQL + `pgvector` + `FORCE RLS`.
- `infra/containers/`: ملفات Docker و`docker-compose.yml` (تشمل خدمة `migrate` لتطبيق Alembic تلقائياً على قاعدة نظيفة).

## التشغيل عبر Docker Compose (PostgreSQL + pgvector + RLS + Redis)
```bash
cp .env.example .env
# عدّل كلمات المرور و APP_SECRET_KEY داخل .env قبل التشغيل
docker compose -f infra/containers/docker-compose.yml up --build
```

## تطبيق الترحيلات يدوياً (Alembic)
```bash
DATABASE_URL=postgresql://postgres:change_me_pg_admin@localhost:5432/ai_platform \
  alembic -c migrations/alembic.ini upgrade head
```

## التشغيل المحلي السريع للاختبار (SQLite للتطوير فقط — ممنوع في الإنتاج)
```bash
APP_ENV=development DATABASE_URL=sqlite:///./ai_platform.db PYTHONPATH=apps/api:packages/domain:packages/contracts:packages/policies:packages/providers \
  uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

## تشغيل الاختبارات
```bash
bash scripts/pre_push_gate.sh   # البوابة المحلية المعتمدة: tsc + vitest + pytest على نصفين (الإنتاج على Render، وليس docker-compose)
# ولتشغيل اختبار التكامل الحي على PostgreSQL RLS:
TEST_POSTGRES_URL=postgresql://postgres:change_me_pg_admin@localhost:5432/ai_platform \
  python3 -m unittest tests/integration/test_postgres_rls.py -v
```


## بوابة النشر الإنتاجي P9.2

ملف `.env.example` مخصص للتطوير المحلي. قبل استخدام `docker-compose.prod.yml` يجب استبدال كل القيم التي تبدأ بـ `REPLACE_`، واستخدام كلمات مرور URL-safe عشوائية:

- `POSTGRES_ADMIN_PASSWORD` و`POSTGRES_APP_PASSWORD` و`REDIS_PASSWORD`: 24 محرفاً على الأقل.
- `APP_SECRET_KEY` و`OAUTH_TOKEN_ENCRYPTION_KEY`: 32 محرفاً عشوائياً على الأقل.
- `GRAFANA_ADMIN_PASSWORD`: 24 محرفاً على الأقل.
- تعيين `OPENAI_API_KEY` أو `GEMINI_API_KEY` حقيقي.
- تعيين `CORS_ALLOWED_ORIGINS` إلى أصل HTTPS الفعلي، وليس localhost أو wildcard.
- وضع شهادة TLS صالحة في `certs/fullchain.pem` و`certs/privkey.pem`، وضبط `TLS_CERT_DIR` على المجلد الحاوي لهما.

تتحقق خدمة `preflight` من هذه الشروط قبل تشغيل PostgreSQL وRedis وبقية الخدمات، وترفض الأسرار الافتراضية أو غياب الشهادة ومفتاح مزود النموذج.

بعد تجهيز البيئة والشهادة:

```bash
docker compose --env-file .env -f infra/containers/docker-compose.prod.yml config
docker compose --env-file .env -f infra/containers/docker-compose.prod.yml up -d --build
docker compose --env-file .env -f infra/containers/docker-compose.prod.yml ps
```

لا تعتبر الخدمة جاهزة للإنتاج حتى تنجح اختبارات PostgreSQL/RLS وRedis ونسخ قاعدة البيانات واستعادتها، وفحوص TLS والمراقبة على الخادم الفعلي.

**ملاحظة أمنية:** تنفيذ المهارات في بيئة الإنتاج معطّل حالياً بشكل fail-closed؛ فحص وجود gVisor وحده لا يعزل استدعاءات الأدوات التي ما زالت تنفذ داخل عملية المضيف. لن يُفعّل تنفيذ المهارات قبل توصيل محوّل تنفيذ معزول فعلياً.

## Android release build

يجب تمرير عنوان HTTPS الحقيقي للـ API عند بناء إصدار Release:

```bash
A30_API_BASE_URL=https://YOUR_DOMAIN/api/v1/ gradle --no-daemon assembleRelease
```

يفشل بناء Release إذا لم يُمرّر عنوان HTTPS. ملف APK الناتج من CI غير موقّع بمفتاح نشر؛ يلزم إعداد مفتاح توقيع إصدار منفصل قبل توزيعه للمستخدمين.


## Product analytics and error tracking

PostHog integration, event taxonomy, privacy settings and deployment variables are documented in [docs/POSTHOG_INTEGRATION.md](docs/POSTHOG_INTEGRATION.md).

## Browser automation (developer tooling)

The web package uses Playwright Test for deterministic end-to-end checks. The root My-workspace workflow owns the CI run; `apps/web/playwright.config.ts` starts and stops Vite automatically, and the E2E tests use the configured base URL. For interactive AI browser control, use the separately configured Microsoft Playwright MCP server. See [docs/BROWSER_AUTOMATION.md](docs/BROWSER_AUTOMATION.md). MCP is not an A30 runtime dependency and is not deployed with the application.

## Known limits (2026-12-04)

- The command palette is desktop-only (Ctrl/Cmd+K); there is no touch entry point.
- Old Android WebViews (Chrome 83) measure every `vh` unit as 0px, so layouts must not use vh/dvh. See `../../../../03_Archive/A30_AI_Executive/docs-history/AR_RTL_AUDIT_2026-12-04.md`.
- Render does not auto-deploy on push; see `docs/RUNBOOK_QUICKSTART.md`.
- The soft-keyboard case and the chat image lightbox are not covered by the emulator smoke (the emulator did not open its keyboard; the lightbox needs a model-triggering message).
