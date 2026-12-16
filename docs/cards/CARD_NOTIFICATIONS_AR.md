# بطاقة: الإشعارات

## الجرس

- الجرس فوق بالقائمة، وبيبين عدد غير المقروءة؛ إذا العدد فوق 99 بيبين "99+" (المصدر: `apps/web/src/components/chrome.tsx` — `bellBadgeText`).
- اسم زر الجرس لما في غير مقروءة: "الإشعارات ({n} مش مقروءة)" (المصدر: `apps/web/src/i18n/translations.ts` — `notifBellUnread`).

## مركز الإشعارات

- القائمة بتيجي من `GET /notifications`، وكل إشعار فيه عنوان ونص ونوع وتاريخ (المصدر: `apps/web/src/subscriber/SubscriberNotificationsCenter.tsx`).
- الإشعار غير المقروء بيبين بخلفية مميزة، وجنبه زر "تعليم كمقروء" (`POST /notifications/{id}/read`) (المصدر: نفس الملف؛ `apps/api/app/main.py`).
- زر "تحديث" بيعيد تحميل القائمة (المصدر: نفس الملف).
- إذا ما في إشعارات: "لا توجد إشعارات." (المصدر: `apps/web/src/i18n/translations.ts` — `subNotificationsEmpty`).
- الإشعارات داخل التطبيق بس: لا إيميل ولا دفع للهاتف (المصدر: `apps/api/app/digest_api.py` — "In-app only - no email, no push"؛ `apps/api/app/services/budget_warnings.py`).

## شو بيولّد إشعار

- اكتمال مهمة (`task`)، وتنبيهات اتصال Gmail، والمهام العالقة، وتعطل الموقع، والنسخ الاحتياطي (المصدر: `apps/api/app/notification_prefs.py` — `NOTIFICATION_TYPES`).
- تحذير الميزانية لما صرف الشهر يوصل لحد التنبيه (المصدر: `apps/api/app/services/budget_warnings.py`).
- الملخص اليومي: مهام اليوم المنجزة والموافقات المعلقة، إشعار واحد باليوم كحد أقصى (المصدر: `apps/api/app/digest_api.py`).

## التفضيلات

- 5 أنواع فيك تطفي أو تشغّل كل نوع لحاله من لوحة "تفضيلات الإشعارات" (المصدر: `apps/web/src/subscriber/SubscriberNotificationsCenter.tsx` — `NotificationPrefsPanel`؛ `apps/api/app/notification_prefs.py`).
- الافتراضي: كل الأنواع شغالة؛ النوع بينطفى بس إذا طفيته إنت بنفسك (المصدر: `apps/api/app/notification_prefs.py` — `notification_enabled`).

## ساعات الهدوء

- مطفية افتراضيًا؛ الافتراضي من 22:00 لـ 07:00 بتوقيت UTC (المصدر: `apps/web/src/subscriber/quietHours.ts` — `QUIET_DEFAULT`).
- خلالها الإشعارات الجديدة بتنحفظ بس ما بتظهر على الجرس وما بتنحسب بعدد غير المقروءة (المصدر: `apps/web/src/i18n/translations.ts` — `quietHoursHint`؛ `apps/web/src/App.tsx`).

## قديش الإشعارات مفيدة

- لوحة "قديش الإشعارات مفيدة" بتبين نسبة يلي فتحتها بآخر 30 يوم؛ الاقتراحات نصيحة بس، وما في شي بينكتم عنك (المصدر: `apps/web/src/i18n/translations.ts` — `relevanceHint`؛ `apps/web/src/subscriber/NotificationRelevancePanel.tsx`).
