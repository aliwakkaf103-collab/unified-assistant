# عزل المهارات (Skill Sandbox) وتكاملات OAuth 2.0 الرسمية

## 1. حدود عزل بيئة المهارات (Skill Sandbox)
- **مسار الحاوية المعزولة (gVisor/Firecracker): غير مبني (not built).** لا يوجد اليوم محوّل تنفيذ معزول حقيقي: الكود يبني أمر حاوية gVisor (`build_gvisor_command` في `apps/worker/worker/skill_sandbox.py`) لكنه لا ينفذه أبدًا؛ الاستدعاء الوحيد لـ Docker في الملف هو فحص الكشف (`docker info`) في `detect_isolation_backend`، واستدعاءات الأدوات تجري في عملية المضيف عبر `ProductionToolGateway`. وفي production/staging يرفض `execute_skill` كل تنفيذ ما لم يُفعَّل المحوّل المجاني الاختياري، حتى عند اكتشاف gVisor: «A real isolated execution adapter must be implemented before production enablement».
- **التصميم المستهدف للحاوية (عندما تُبنى):** حاوية **Rootless Ephemeral Container** معزولة بـ **gVisor (`runsc`)** أو **Firecracker MicroVM**، بالأعلام التي يبنيها `build_gvisor_command` اليوم:
  - `--network=none` افتراضيًا (أو Network Egress Allowlist محصور بنطاقات معتمدة).
  - `--read-only`، `--cap-drop=ALL`، `--security-opt=no-new-privileges`، `--user=65534:65534`.
  - حدود الموارد: `--memory=128m`، `--cpus=0.5`، `--pids-limit=32`، ومهلة زمنية قصوى 120 ثانية.
  - عدم ربط Docker Socket (`/var/run/docker.sock`) أو ملفات المضيف أو متغيرات أسرار النظام.
- **ما يعمل اليوم — المحوّل المجاني الاختياري فقط:** `SKILL_EXEC_ADAPTER=gateway_mediated` مع `SKILL_EXEC_ACK_WEAKER_ISOLATION=1` في production/staging (إقرار المشغّل بأن العزل أضعف من gVisor/Firecracker). يشغّل استدعاءات الأدوات في عملية المضيف عبر `ProductionToolGateway`، للقراءة فقط (أدوات موسومة `side_effect=False` فقط)، وبمهلة غير قاطعة (انظر «Known limitations» أدناه). وفي التطوير خارج production/staging يعمل التنفيذ أيضًا في عملية المضيف دون عزل.
- **النشر اليوم:** لا توجد خدمة `skill_runner` في `render.yaml` ولا متغيرا `SKILL_EXEC_ADAPTER` / `SKILL_EXEC_ACK_WEAKER_ISOLATION`، فالتنفيذ مطفأ في الإنتاج. كود العدّاء موجود (`apps/skill_runner/main.py`: خدمة FastAPI على المنفذ 8090، مسارا `/health` و`/execute`، وبوابة `SKILL_RUNNER_TOKEN` تردّ بـ 503 في production/staging عند غياب الرمز) لكنه غير منشور عبر `render.yaml`؛ وصورته (`infra/containers/Dockerfile.skill_runner`) لا تثبّت Docker ولا `runsc` ولا Firecracker، فيعيد كشف الخلفية `detect_isolation_backend` القيمة `none` داخلها.
- **كشف الخلفية (`detect_isolation_backend`):** ‏gVisor يتطلب `runsc` مع Docker وسجل `runsc` في runtimes؛ وFirecracker يتطلب ثنائية `firecracker` مع `/dev/kvm` قابلًا للقراءة والكتابة؛ وإلا فالنتيجة `none`. والفحص الساكن `run_static_security_checks` يبلّغ دائمًا `production_ready: False`.
- **وساطة الأدوات:** كل استدعاء أداة من داخل المهارة يمر حصرًا عبر `ProductionToolGateway` بصلاحيات المستأجر والوكيل.

## 2. إعداد مزودي OAuth 2.0 الرسميين (Authorization Code + PKCE)
لا تُخزن أي أسرار عميل (`CLIENT_SECRET`) في الواجهة أو تطبيق Android؛ تُضبط فقط على الخادم عبر متغيرات البيئة:
- `OAUTH_TOKEN_ENCRYPTION_KEY`: مفتاح تشفير الرموز في قاعدة البيانات (Fernet).
- `OAUTH_ALLOWED_REDIRECT_URIS`: قائمة Redirect URIs المسموحة مفصولة بفاصلة.
- **Google OAuth 2.0:** `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`.
- **Microsoft Identity Platform:** `MICROSOFT_OAUTH_CLIENT_ID`, `MICROSOFT_OAUTH_CLIENT_SECRET`.

## Known limitations

- **Skill timeout is not a hard kill (as of 2026-12):** a skill execution thread that exceeds its timeout returns a timeout result, but the thread keeps running as a daemon. A side-effecting tool step can still complete after the caller saw the timeout. Treat timeouts as best-effort cancellation; design skill steps to be idempotent.
- **Free adapter is read-only (as of 2026-12):** because deadlines do not reach gateway calls and a timed-out thread keeps running, the `gateway_mediated` adapter refuses any skill whose steps (or allowed tools, when no steps are declared) include a tool the gateway does not mark `side_effect=False`. This is a software restriction, not hard isolation and not guaranteed cancellation.
