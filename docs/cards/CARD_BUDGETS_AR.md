# بطاقة: شاشة الميزانيات

## وين

- شاشة "الميزانيات والاستخدام" من القائمة الجانبية (المصدر: `apps/web/src/i18n/translations.ts` — `navBudgets`؛ `apps/web/src/App.tsx` — `BudgetsUsageScreen`).

## الحدود الافتراضية (من الكود)

- الحد اليومي: 10 دولار (المصدر: `apps/api/app/services/budget.py` — `get_or_create_budget`؛ `apps/api/app/db.py` — جدول `tenant_budgets`).
- الحد الشهري: 200 دولار (المصدر: نفس المصدرين).
- حد التنبيه: 70% من الحد؛ حد الخطر: 90% (المصدر: نفس المصدرين).
- هالقيم بتنحط أول مرة بينطلب فيها سجل الميزانية، إذا ما كان موجود (المصدر: `apps/api/app/services/budget.py`).

## شو بتشوف

- صرف اليوم وصرف الشهر مقابل الحدين، مع النسبة المئوية (المصدر: `apps/web/src/screens/KnowledgeAndGovernanceScreens.tsx` — `BudgetsUsageScreen`).
- لوحة "ميزانيتي" للمشترك بتعرض نفس الأرقام (المصدر: `apps/web/src/subscriber/SubscriberBudgetCard.tsx`).
- لوحة الإدارة بتعرض كمان جدول لكل وكيل: عدد التشغيلات والتوكنات والتكلفة (المصدر: `apps/web/src/admin/security/BudgetOverviewPanel.tsx`).
- جدول الاستخدام: الغرض، والمزوّد والنموذج، والتوكنات الداخلة والطالعة، والتكلفة (المصدر: `apps/web/src/screens/KnowledgeAndGovernanceScreens.tsx`).
- بطاقة التوقع: توقع تكلفة آخر الشهر من متوسط آخر 7 أيام، وبتقول إذا رح تتجاوز الحد ومتى — توقع استشاري بس (المصدر: `apps/api/app/cost_forecast.py`؛ `apps/web/src/components/ForecastCard.tsx`).

## تغيير الحدود

- غيّر الحد اليومي أو الشهري واضغط "حفظ" (المصدر: `apps/web/src/screens/KnowledgeAndGovernanceScreens.tsx` — `handleSave`).
- الحد اليومي لازم ما يكون أكبر من الحد الشهري (المصدر: `apps/web/src/i18n/translations.ts` — `budgetDailyAboveMonthly`).
- الحفظ بيحتاج صلاحية `budget:write` (المصدر: `apps/api/app/main.py` — `update_tenant_budget`).
- كل حفظ بيتسجل بسجل التدقيق (المصدر: نفس الملف — `budget.updated`).

## شو بيصير لما يوصل الصرف للحد

- قبل أي تنفيذ، النظام بيفحص: إذا الصرف + التكلفة المتوقعة فوق الحد اليومي أو الشهري، التنفيذ بينرفض (المصدر: `apps/api/app/services/budget.py` — `check_budget_before_execution`).
- لما صرف الشهر يعبر حد التنبيه، كل عضو بيوصله إشعار واحد داخل التطبيق بهالشهر (المصدر: `apps/api/app/services/budget_warnings.py`).
- كل مهمة لحالها إلها سقف تكلفة افتراضي 5 دولار (المصدر: `apps/api/app/db.py` — جدول المهام `budget_max_usd`).
