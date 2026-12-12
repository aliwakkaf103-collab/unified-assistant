# بطاقة: شاشة الوكلاء

## وين

- شاشة "الوكلاء" من القائمة الجانبية (المصدر: `apps/web/src/i18n/translations.ts` — `navAgents`؛ `apps/web/src/App.tsx` — `AgentsScreen`؛ `apps/web/src/screens/CoreScreens.tsx` — `AgentsScreen`).
- الكتالوج وعمليات التشغيل بينجابوا أول مرة بتنفتح الشاشة، مو عند تشغيل التطبيق (المصدر: `apps/web/src/App.tsx` — `LAZY` و`SCREEN_NEEDS` — `agents: ["catalog", "instances"]`).

## شو بتشوف

- بطاقة الكتالوج: بطاقة لكل وكيل فيها الاسم العربي والمسؤولية، وشارة "بحد أقصى {n}$"، وشارة التعقيد (منخفضة أو متوسطة أو عالية) (المصدر: `apps/web/src/screens/CoreScreens.tsx` — `AgentsScreen`؛ `apps/web/src/screens/agentLabels.ts`).
- إذا الكتالوج فاضي، بتظهر جملة "ما في وكلاء بالكتالوج لسا." (المصدر: `apps/web/src/i18n/translations.ts` — `emptyAgentCatalog`).
- بطاقة "عمليات التشغيل ({n})": كل عملية تشغيل بتظهر شارة حالتها وأول 8 أحرف من معرّفها بس، بلا اسم الوكيل وبلا مستوى الاستقلالية وبلا آخر نبضة (المصدر: `apps/web/src/screens/CoreScreens.tsx` — `AgentsScreen`).
- إذا ما في عمليات تشغيل، بتظهر جملة "ما في عمليات تشغيل لسا." (المصدر: `apps/web/src/i18n/translations.ts` — `emptyInstances`).
- حالات عمليات التشغيل اللي بتترجم بالواجهة: في قائمة الانتظار، قيد التنفيذ، ينتظر، متدهور، عم يتوقّف، متوقّف، فشلت، مكتملة — وأي قيمة جديدة من الخادم بتنعرض متل ما هي بلا ترجمة (المصدر: `apps/web/src/screens/CoreScreens.tsx` — `AGENT_STATE_KEYS` و`agentEnumLabel`؛ `apps/web/src/i18n/translations.ts` — `statusQueued` و`statusRunning` و`stateWaiting` و`stateDegraded` و`stateStopping` و`stateStopped` و`statusFailed` و`statusCompleted`).
- الشاشة بتعرض بس عمليات المشروع النشط؛ عناصر الكتالوج ما إلها مشروع، فبتظهر كلها (المصدر: `apps/web/src/App.tsx` — `inActiveProject`).

## الكتالوج: الوكلاء السبعة

- الكتالوج ثابت بالكود: 7 وكلاء متخصصين، وكل واحد إله اسم عربي ومسؤولية وأدوات مسموحة وتعقيد افتراضي وحد خطوات وحد تكلفة ومهلة، ووكلاء ممكن يسلّمهم المهمة (المصدر: `apps/worker/worker/agents.py` — `AGENT_CATALOG`).
- الكتالوج بينجاب من `GET /api/v1/agents/catalog` وبيحتاج صلاحية `agent:read` (المصدر: `apps/api/app/main.py` — `list_specialized_agents`).

| الوكيل | المسؤولية | التعقيد | الحد الأقصى للتكلفة | الخطوات | المهلة |
|---|---|---|---|---|---|
| وكيل البحث والتحليل | جمع المصادر وتلخيصها وإسناد النتائج للمراجع | متوسطة | 1.0$ | 5 | 45 ثانية |
| وكيل البرمجة | تصميم الكود والاختبارات ومراجعة البنية البرمجية دون تنفيذ أوامر نظام غير مصرحة | عالية | 2.0$ | 6 | 60 ثانية |
| وكيل تحليل البيانات | تحليل الأرقام والمقارنات والحسابات الدقيقة | متوسطة | 1.0$ | 5 | 45 ثانية |
| وكيل التواصل | صياغة الرسائل والإشعارات مع اشتراط الموافقة الصريحة قبل الإرسال الخارجي | منخفضة | 0.5$ | 3 | 30 ثانية |
| وكيل المعرفة والذاكرة | استرجاع وتنظيم الذاكرة والمستندات المفهرسة باحترام الصلاحيات | منخفضة | 0.5$ | 4 | 30 ثانية |
| وكيل التدقيق الأمني الدفاعي | فحص الثغرات الدفاعية والامتثال والسياسات للأصول المصرح بها فقط | عالية | 1.5$ | 5 | 60 ثانية |
| وكيل التخطيط والتنسيق | تقسيم الأهداف المعقدة وتنسيق التسليم بين الوكلاء ومنع الحلقات | متوسطة | 1.0$ | 5 | 45 ثانية |

- نوع المهمة بيحدد أي وكيل بيشتغل عليها: البحث لوكيل البحث، والكود لوكيل البرمجة، والتحليل لوكيل تحليل البيانات، والتواصل لوكيل التواصل، والذاكرة والمعرفة لوكيل المعرفة، والتدقيق الأمني لوكيل التدقيق، والعام والجدولة وأوامر الجهاز لوكيل التخطيط والتنسيق (المصدر: `apps/worker/worker/agents.py` — `TASK_TYPE_TO_AGENT` و`resolve_agent_for_task`).
- بالواجهة الإنجليزية، اسم الوكيل بينعرض من مفتاحه (مثلًا `data_analysis` بتصير "Data Analyst") لأن الكتالوج ما فيه غير الاسم العربي، والمسؤولية إلها ترجمة إنجليزية ثابتة بالكود (المصدر: `apps/web/src/screens/agentLabels.ts` — `agentDisplayName` و`agentResponsibility`).

## عمليات التشغيل

- عمليات التشغيل بتنجاب من `GET /api/v1/agents/instances` وبتحتاج صلاحية `agent:read` (المصدر: `apps/api/app/main.py` — `list_agent_instances`؛ `apps/web/src/App.tsx` — `LAZY`).
- كل عملية تشغيل مرتبطة بتعريف وكيل معتمد (`agent_definitions`)، مو بعنصر من الكتالوج مباشرةً: العملية بتحفظ `definition_id` و`definition_version` ومستوى الاستقلالية وآخر نبضة (المصدر: `apps/api/app/db.py` — جدول `agent_instances`؛ `apps/api/app/main.py` — `create_agent_instance`).
- الشاشة ما بتعرض اسم التعريف ولا مستوى الاستقلالية ولا آخر نبضة — هالتفاصيل موجودة بجدول "وكلائي" بمنطقة المشترك، اللي بيعرض المعرّف والحالة والاستقلالية وآخر نبضة (المصدر: `apps/web/src/subscriber/SubscriberAgentsList.tsx`؛ `apps/web/src/i18n/translations.ts` — `subAgentsTitle`).

## شو ما بتعمل هالشاشة

- الشاشة للعرض بس: ما فيها زر لتشغيل وكيل ولا لإيقاف عملية تشغيل (المصدر: `apps/web/src/screens/CoreScreens.tsx` — `AgentsScreen`، ما فيها أي زر).
- تشغيل عملية جديدة بيصير عبر `POST /api/v1/agents/instances` وبيحتاج صلاحية `agent:write` وتعريف وكيل معتمد، ومستوى الاستقلالية ما لازم يتجاوز حد التعريف (المصدر: `apps/api/app/main.py` — `create_agent_instance`).
- إيقاف عملية بيصير عبر `POST /api/v1/agents/instances/{instance_id}/stop` وبيحتاج صلاحية `agent:write` (المصدر: `apps/api/app/main.py` — `stop_agent_instance`).
- الحالة حسب الخطة الرئيسية: الكتالوج والشاشة مبنية (built) — الكود موجود بالأساس؛ أما التخطيط متعدد الوكلاء فهو "planning only; not started as a wave" (المصدر: `01_Projects/A30_AI_Executive/MASTER_PLAN_FULL_VERSION.md` — القسم 2). الاختبار الحي للشاشة على النسخة المنشورة لم يُتحقق منه بهالمهمة (not verified).
