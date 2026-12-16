# ADR-0001: قرارات التأسيس والمواءمة المرجعية (Baseline Decisions)

- **التاريخ:** 2026-11-23
- **الحالة:** معتمد (Approved)
- **المرحلة:** P0 — Discovery & Baseline

## السياق
تمت مطابقة وثيقة التسليم `A30_AI_Executive_Developer_Handoff_v5_AR.docx` (V4 + V5) مع النواة البرمجية المرفقة `ai-platform.zip`، وحسم النقاط المفتوحة مع مالك المشروع.

## القرارات المعتمدة
1. **الإبقاء على مسميات النواة الحالية (V2 Naming):**
   - اعتماد مسميات الجداول والمسارات الحالية (`tenants`, `tenant_memberships`, `app.tenant_id`, `agent_definitions`, `agent_instances`, `/api/v1/auth/session`, `/api/v1/memory/items`, `/api/v1/audit/events`) مع إكمال المسارات الناقصة وتوحيد غلاف الاستجابة (`Envelope`).
2. **تجريد مزودي النماذج (Provider-Neutral LLM Abstraction):**
   - دعم مزودي **OpenAI** و**Gemini** عبر واجهة `ModelProvider` موحدة و`ModelRouter` قابل للتهيئة من متغيرات البيئة، مع حصر `MockModelProvider` في بيئتي `development` و`test` فقط.
3. **بنية الجلسات والمصادقة (Dual-Client Auth):**
   - **واجهة الويب (RTL):** استخدام `HttpOnly`, `Secure`, `SameSite=Lax` Cookies للجلسات وحماية من CSRF/XSS بدلًا من `localStorage`.
   - **تطبيق Android والعملاء البرمجيين:** استخدام `Authorization: Bearer <access_token>` قصير العمر + `Refresh Token` قابل للتدوير والإبطال (`POST /api/v1/auth/refresh`, `POST /api/v1/auth/logout`).
   - **تجزئة كلمات المرور:** الترقية إلى `Argon2id` مع دعم الترقية التدريجية للهاشات القديمة عند تسجيل الدخول.
4. **الهدف الأولي للجوال (Android Target):**
   - تطبيق Kotlin أصلي يستهدف **Samsung Galaxy A30 (Android 11, 4GB RAM, دون Root)** مع توفر جهاز فعلي للاختبار الميداني، ودعم `WorkManager` و`Foreground Service` وتكامل `Shizuku` الاختياري ضمن الأذونات الرسمية فقط.
5. **قاعدة البيانات الإنتاجية:**
   - توحيد التشغيل على **PostgreSQL 16 + pgvector + FORCE ROW LEVEL SECURITY** عبر دور تطبيق غير مالك لقاعدة البيانات، وحصر SQLite بالاختبارات المحلية السريعة فقط.
