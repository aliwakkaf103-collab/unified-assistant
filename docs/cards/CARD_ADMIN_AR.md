# بطاقة: شاشات الإدارة

شاشات الإدارة للمشرفين: شاشة "الأمن الدفاعي (SOC)"، وشاشة "الأجهزة والتكاملات"، وشاشة "سجل التدقيق".

## وين بتلاقيهم

- من القائمة الجانبية: "الأمن الدفاعي (SOC)"، و"الأجهزة والتكاملات"، و"سجل التدقيق" (المصدر: `apps/web/src/components/chrome.tsx`؛ `apps/web/src/i18n/translations.ts` — `navSoc`، `navAdmin`، `navAudit`).

## شاشة SOC

- العنوان: "مركز العمليات الأمنية الدفاعي (SOC)" (المصدر: `apps/web/src/i18n/translations.ts` — `socTitle`).
- أربع أقسام: الأصول، والأحداث، والقواعد، والحوادث (المصدر: `apps/web/src/screens/SocSecurityScreen.tsx`).
- تحتها 9 لوحات (المصدر: `apps/web/src/admin/security/index.tsx`):
  - حالة الإغلاق (LockdownStatusPanel).
  - لوحة الحوادث (IncidentsBoard).
  - خريطة محاولات الدخول (LoginHeatmapPanel).
  - صحة التكاملات (IntegrationHealthPanel).
  - محرر القواعد (RulesEditorPanel).
  - حدود المعدل (RateLimitPanel).
  - نظرة على الميزانية والاستخدام (BudgetOverviewPanel).
  - مستكشف سجل التدقيق (AuditExplorerPanel).
  - سجل البريد (EmailLogPanel).

## شاشة "الأجهزة والتكاملات"

- بطاقة صحة النظام (HealthPanel): نبض منفّذ المهام، وهل مفتاح النموذج موجود، ورقم نسخة الكود، ومهام ورسائل آخر 24 ساعة (المصدر: `apps/web/src/admin/HealthPanel.tsx`).
- تسجيل جهاز جديد: اسم الجهاز والطراز (المصدر: `apps/web/src/screens/KnowledgeAndGovernanceScreens.tsx`).
- أوامر الهاتف: اللوحة معطّلة حاليًا ومكتوب عليها "قريبًا"، لأن جهة الهاتف ما بتستلم الأوامر بعد (المصدر: `apps/web/src/featureAvailability.ts` — `deviceCommands: true`).
- رموز الدعوة: بس لحساب مالك المنصة (المصدر: `apps/web/src/screens/KnowledgeAndGovernanceScreens.tsx`؛ `apps/api/app/main.py`).

## تنظيف تلقائي

- الرموز المنتهية (رموز التحديث وغيرها) بتنمسح من قاعدة البيانات كل 24 ساعة، بس بعد ما يمر 14 يوم على انتهائها (المصدر: `apps/worker/worker/main.py` — `CREDENTIAL_SWEEP_INTERVAL_SECONDS` الافتراضي 86400 ثانية؛ `apps/api/app/services/credential_sweep.py` — `MARGIN_DAYS` الافتراضي 14).
