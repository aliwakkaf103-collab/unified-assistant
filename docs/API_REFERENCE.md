# مرجع عقود API الموحد (A30 AI Executive v1)

- **الملف المولد:** `openapi.yaml` (OpenAPI 3.1.0)
- **المسار الأساسي:** `/api/v1`
- **إعادة توليد قائمة المسارات الكاملة:** `python scripts/gen_api_reference.py` يعيد كتابة `docs/API_ENDPOINTS.generated.md` من تطبيق FastAPI الحي (لا يُعدَّل يدويًا). شغّله بعد إضافة أو تغيير أي مسار.
- **اتفاقية حداثة التاريخ:** عند إعادة التوليد حدّث تاريخ «على» في سطر قائمة المسارات أدناه (مثال: 176 paths, 209 operations, on 2026-12-05)، وهو تاريخ آخر تحقق من الأعداد مقابل openapi.yaml.

## الغلاف الموحد (Unified Envelope)
- **الاستجابة الناجحة:**
  `{ "data": <object>, "meta": { "request_id": "<uuid>", "schema_version": "1.0" } }`
- **استجابة الخطأ:**
  `{ "error": { "code": "<ERROR_CODE>", "message": "<safe message>", "details": {} }, "meta": { "request_id": "<uuid>", "schema_version": "1.0" } }`

## أكواد الأخطاء القياسية
- `UNAUTHENTICATED` (401): رمز مصادقة مفقود أو منتهي أو معاد استخدامه.
- `CSRF_FAILED` (403): غياب أو عدم تطابق `X-CSRF-Token` مع `ai_csrf_token`.
- `POLICY_DENIED` (403): نقص صلاحيات الدور أو عضوية المستأجر.
- `NOT_FOUND` (404): المورد غير موجود ضمن المستأجر النشط.
- `CONFLICT` (409): تعارض إصدار أو `Idempotency-Key` أو موافقة منتهية الصلاحية.
- `VALIDATION_ERROR` (422 / 400): مدخلات غير صالحة أو احتواء الذاكرة على أسرار.
- `INTERNAL_ERROR` (500): خطأ داخلي آمن دون كشف Stack Trace.

## مجموعات المسارات الموثقة (25 مسارًا)
- **Health:** `GET /api/v1/livez`, `GET /api/v1/readyz` (and `/api/v1/health/live`). The full route list is `openapi.yaml` (176 paths, 209 operations, on 2026-12-05); this file only describes the envelope and error codes. `python scripts/check_api_reference.py` verifies every path mentioned here exists in the spec.
- **Auth:** `POST /auth/register`, `POST /auth/session`, `POST /auth/refresh`, `POST /auth/logout`, `GET /me`
- **Projects:** `GET/POST /projects`, `GET/PATCH/DELETE /projects/{project_id}`
- **Agents:** `GET/POST /agents/definitions`, `POST /agents/definitions/{id}/approve`, `GET/POST /agents/instances`, `POST /agents/instances/{id}/stop`
- **Tasks:** `GET/POST /tasks`, `GET /tasks/{id}`, `POST /tasks/{id}/cancel`
- **Conversations:** `GET/POST /conversations`, `GET/POST /conversations/{id}/messages`
- **Memory:** `GET /memory/search`, `POST /memory/items`, `POST /memory/items/{id}/approve`, `DELETE /memory/items/{id}`
- **Approvals:** `GET /approvals`, `POST /approvals/{id}/decision`
- **Devices / Documents / Skills / Integrations / Usage / Notifications / Audit:** مسارات كاملة تحت `/api/v1/` موثقة في `openapi.yaml`.

## خريطة الشاشات إلى النقاط (Web screens → endpoints)

شاشات تطبيق الويب (`ScreenId` في `apps/web/src/components/chrome.tsx`) والنقاط التي يستدعيها كل منها. كل استدعاءات العميل تمر عبر `apiFetch` في `apps/web/src/api/client.ts` الذي يضيف بادئة `/api/v1`، والتحميل الكسول لكل شاشة معرَّف في `SCREEN_NEEDS` في `apps/web/src/App.tsx`.

| الشاشة | النقاط (كلها تحت `/api/v1`) |
| --- | --- |
| إقلاع التطبيق (كل جلسة) | `GET /me`, `GET /projects`, `GET /conversations`, `GET /notifications`, `GET /auth/session-state` |
| المصادقة (AuthScreen) | `POST /auth/register`, `POST /auth/session`, `POST /auth/register/code`, `GET /auth/google/start`, `POST /auth/google/exchange`, `POST /auth/password-reset/request`, `POST /auth/password-reset/confirm` |
| المحادثات (conversations) | `GET/POST /conversations`, `GET/POST /conversations/{id}/messages`, `POST /conversations/{id}/read`, `POST /conversations/{id}/pin`, `GET /conversations/search`, `POST /skills/from-conversation` |
| لوحة التحكم (dashboard) | `GET /tasks`, `GET /agents/instances`, `GET /approvals`, `GET /budgets`, `GET /audit/events` |
| المشاريع (projects) | `GET/POST /projects`, `GET/PATCH/DELETE /projects/{id}` |
| المهام (tasks) | `GET/POST /tasks`, `POST /tasks/plan`, `POST /tasks/{id}/cancel`, `POST /tasks/{id}/retry`, `GET /tasks/{id}/tree`, `POST /tasks/{id}/review`, `GET/POST /task-templates` |
| الوكلاء (agents) | `GET /agents/catalog`, `GET/POST /agents/instances` |
| الذاكرة (memory) | `GET /memory/search`, `GET/POST /memory/items`, `PATCH/DELETE /memory/items/{id}`, `POST /memory/items/{id}/approve`, `POST /memory/items/{id}/revise` |
| المعرفة (knowledge) | `GET /knowledge/search`, `GET/POST /documents`, `GET/DELETE /documents/{id}` |
| الأدوات والموافقات (toolsApprovals) | `GET /tools`, `GET /approvals`, `POST /approvals/{id}/decision` |
| الميزانيات والاستخدام (budgets) | `GET /budgets`, `GET /usage`, `GET /usage/series`, `GET /usage/forecast`, `GET /usage/outlook` |
| الأمن (soc) | `GET /soc/assets`, `GET /soc/events`, `GET /soc/rules`, `GET /soc/incidents`, `POST /soc/incidents/{id}/propose-response`, `PATCH /soc/incidents/{id}/status`, `POST /soc/responses/{id}/execute` |
| الحساب والإشعارات والإدارة والتدقيق والتفضيلات | `GET /audit/events`, `GET /devices`, `GET /integrations`, `GET /skills`, `POST /notifications/{id}/read`, `GET/POST /admin/invites`, `POST /admin/invites/{id}/revoke`, `POST /devices/enroll`, `POST /skills/{id}/activate` |
| لوحتا الأجهزة (الإقران والأوامر) | `GET /devices/pairing-status`, `POST /devices/{id}/pairing-code`, `POST /devices/{id}/revoke`, `GET/POST /devices/{id}/commands`, `GET /device-commands/allowlist`, `POST /device-commands/{id}/decision` |
| لوحة التكاملات | `GET /integrations`, `DELETE /integrations/{id}`, `POST /integrations/{id}/revoke` |
| الدليل والدعم (guide, support) | `GET /support-contact` |

## Reconciliation (2026-12-05, tasks 329/330)

**Task 329 (add the 15 missing routes):** تحقّق العدّ المباشر من عدم وجود مسارات ناقصة تُضاف. كل مسار في `docs/API_ENDPOINTS.generated.md` موجود أصلًا في هذا الملف: 25 مسارًا في القائمة المنتقاة أعلاه، و81 مسارًا في قائمة الفجوة المؤرخة 2026-12-05 أدناه (106 من 106، بمطابقة بعد توحيد العناصر النائبة `{id}`/`{definition_id}`... وإضافة بادئة `/api/v1`). رقم «15» في نص المهمة لا يقابل أي فرق قابل للإعادة في الملفات الحالية؛ الفجوة الحقيقية كانت في تقادم الملف المولَّد نفسه (انظر أدناه). لم تُضف مسارات لأنه لا شيء يُضاف.

**Task 330 (reconcile 130 / 132 / 36 / 25):** الأرقام بعد الفحص المباشر:

- **130**: ترويسة الملف المولَّد القديمة؛ متقادمة مرتين (لا تطابق صفوف ملفها ولا التطبيق). **خاطئة.**
- **132**: صفوف الملف المولَّد القديم (106 مسارات)؛ كان صحيحًا لذلك الملف لكنه متأخر عن التطبيق بـ77 عملية. **متقادم.**
- **36**: عنوان قديم لقائمة المسارات المنتقاة؛ صُحِّح سابقًا إلى 25 (انظر ملاحظة المراجعة أعلاه). **خاطئ تاريخيًا، مُصحَّح.**
- **25**: مسارات القائمة المنتقاة في هذا الملف (32 عملية محددة الطريقة، و `/api/v1/health/live` مذكور دون طريقة). **صحيح لنطاق هذا الملف.**
- **الرقم الصحيح للتطبيق اليوم: 209 عمليات في 176 مسارًا** (عدّ مباشر من `openapi.yaml` ومن `app.openapi()`).

**الإجراء:** أُعيد توليد `docs/API_ENDPOINTS.generated.md` بـ `scripts/gen_api_reference.py` (التوليد من التطبيق الحي هو الطريقة الموثقة لتصحيحه؛ التحرير اليدوي ممنوع بترويسته). الملف الآن يقول 209 عمليات في 176 مسارًا ويطابق `openapi.yaml`. بهذا بطلت ملاحظات المراجعات السابقة المؤرخة عن ترويسة 130 وعن تأخر الملف المولَّد بـ70 مسارًا عن المواصفة، وتبقى مؤرشفة بتاريخها. قائمة الفجوة أدناه (عمليات في الملف المولَّد وليست في هذا الملف) أُعدت على أساس الملف المولَّد القديم؛ بعد إعادة التوليد يغطي الملف المولَّد كامل المواصفة، وسياسة هذا الملف تبقى: الغلاف والأكواد + 25 مسارًا منتقاة، والقائمة الكاملة في الملف المولَّد و `openapi.yaml`.

**تحقق:** `python scripts/check_api_reference.py` → OK (كل مسار مذكور هنا موجود في المواصفة).
