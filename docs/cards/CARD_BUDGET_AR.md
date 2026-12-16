# بطاقة: شاشة الميزانية

> ملاحظة: هالبطاقة بتغطي نفس الشاشة اللي بتغطيها `docs/cards/CARD_BUDGETS_AR.md` (شاشة «الميزانيات والتكلفة»، `BudgetsUsageScreen`) — الاسم المفرد هون هو اسم المهمة بس، والمحتوى مكمّل للبطاقة التانية مو بديل عنها. إذا بدك التفاصيل الكاملة عن الحدود والتحذيرات، شوف `CARD_BUDGETS_AR.md`.

## الحالة

- مبنية ومنشورة (المصدر: `01_Projects/A30_AI_Executive/MASTER_PLAN_FULL_VERSION.md` — السطر 14: الميزانية ضمن الموجات 1-8 «built, deployed»).

## وين

- شاشة «الميزانيات والتكلفة» من القائمة الجانبية (المصدر: `apps/web/src/i18n/translations.ts` — `navBudgets`؛ `apps/web/src/screens/KnowledgeAndGovernanceScreens.tsx` — `BudgetsUsageScreen`).

## الحدود الافتراضية (من الكود)

- الحد اليومي: 10 دولار (المصدر: `apps/api/app/services/budget.py` — `get_or_create_budget`).
- الحد الشهري: 200 دولار (المصدر: نفس المصدر).
- حد التنبيه: 70% من الحد؛ حد الخطر: 90% (المصدر: نفس المصدر).
- هالقيم بتنحط أول مرة بينطلب فيها سجل الميزانية، إذا ما كان موجود (المصدر: نفس المصدر).

## شو بتشوف

- نموذج الحدين: حقل «الحد اليومي ($» وحقل «الحد الشهري ($» مع زر حفظ (المصدر: `apps/web/src/screens/KnowledgeAndGovernanceScreens.tsx` — `BudgetsUsageScreen`؛ `apps/web/src/i18n/translations.ts` — `dailyLimit`، `monthlyLimit`).
- بطاقة التوقع: توقع تكلفة آخر الشهر من متوسط آخر 7 أيام، وبتقول إذا رح تتجاوز الحد ومتى — توقع استشاريًا بس، وما بيغيّر أي حد (المصدر: `apps/api/app/cost_forecast.py` — `WINDOW_DAYS = 7`؛ `apps/web/src/components/ForecastCard.tsx`؛ `apps/web/src/i18n/translations.ts` — `forecastAdvisory`).
- رسم بياني للصرف اليومي والشهري من `/usage/series`؛ إذا فشل التحميل بينخفى الرسم (المصدر: نفس الشاشة — `UsageChart`).
- جدول الاستخدام: الغرض، والمزوّد والنموذج، والتوكنات الداخلة والطالعة، والتكلفة؛ وإذا ما في استهلاك بيطلع «ما في استهلاك مسجّل لسا.» (المصدر: نفس الشاشة؛ `apps/web/src/i18n/translations.ts` — `emptyUsage`).
- الصرف مقابل الحد مع النسبة المئوية وشارة الحالة (أخضر/أصفر/أحمر حسب حدي التنبيه والخطر) بيظهر ببطاقة «ميزانيتي» للمشترك وبلوحة الإدارة، مو بنموذج الشاشة الرئيسية نفسه (المصدر: `apps/web/src/subscriber/SubscriberBudgetCard.tsx`؛ `apps/web/src/admin/security/BudgetOverviewPanel.tsx`).

## تغيير الحدود

- اكتب الحدين واضغط «حفظ» (المصدر: `apps/web/src/screens/KnowledgeAndGovernanceScreens.tsx` — `handleSave`).
- الحد اليومي لازم يكون بين 0 و100000، والشهري بين 0 و1000000، واليومي ما يكون أكبر من الشهري (المصدر: نفس الشاشة — `parseBoundedAmount`؛ `apps/web/src/i18n/translations.ts` — `budgetInvalid`، `budgetDailyAboveMonthly`).
- بعد الحفظ بيطلع «انحفظت حدود الميزانية.» (المصدر: `apps/web/src/i18n/translations.ts` — `budgetSaved`).
- الحفظ بيحتاج صلاحية `budget:write` وبيتسجل بسجل التدقيق `budget.updated` (المصدر: `apps/api/app/main.py` — `update_tenant_budget`).

## شو بيصير لما يوصل الصرف للحد

- قبل أي تنفيذ، النظام بيفحص: إذا الصرف + التكلفة المتوقعة فوق الحد اليومي أو الشهري، التنفيذ بينرفض (المصدر: `apps/api/app/services/budget.py` — `check_budget_before_execution`).
- لما صرف الشهر يعبر حد التنبيه، كل عضو بيوصله إشعار واحد داخل التطبيق بهالشهر (المصدر: `apps/api/app/services/budget_warnings.py`).
- كل مهمة لحالها إلها سقف تكلفة افتراضي 5 دولار (المصدر: `apps/api/app/db.py` — جدول المهام `budget_max_usd`).
