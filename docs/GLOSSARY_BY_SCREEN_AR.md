# مسرد الواجهة العربية حسب الشاشة

> المصدر: التسميات الحيّة في `apps/web/src/i18n/translations.ts`
> (القسم `ar`، 969 مفتاحًا، عند الالتزام `a0ebc176`).
> هذا المسرد مختارات من أهم الكلمات الظاهرة للمستخدم في كل شاشة،
> وليس نسخة من كل المفاتيح — القائمة الكاملة في الملف نفسه.
> الأرقام بالأرقام الغربية، والتنوين ثم ألف (`ًا`) دائمًا.

## التنقل العام

| الكلمة | وين تظهر |
|---|---|
| لوحة المعلومات | القائمة الجانبية (`navDashboard`) |
| مساحتي | القائمة الجانبية (`navMySpace`) |
| إدارة المشاريع | القائمة الجانبية (`navProjects`) |
| المحادثات | القائمة الجانبية (`navConversations`) |
| المهام والتخطيط | القائمة الجانبية (`navTasks`) |
| الوكلاء | القائمة الجانبية (`navAgents`) |
| الذاكرة طويلة الأمد | القائمة الجانبية (`navMemory`) |
| المستندات والبحث | القائمة الجانبية (`navKnowledge`) |
| الأدوات والموافقات | القائمة الجانبية (`navToolsApprovals`) |
| الميزانيات والاستخدام | القائمة الجانبية (`navBudgets`) |
| سجل التدقيق | القائمة الجانبية (`navAudit`) |
| الإشعارات | القائمة الجانبية (`navNotifications`) |
| الأجهزة والتكاملات | القائمة الجانبية (`navAdmin`) |
| إعدادات الحساب | القائمة الجانبية (`navAccount`) |
| اللغة والمظهر | القائمة الجانبية (`navPreferences`) |
| شرح استخدام التطبيق | القائمة الجانبية (`navGuide`) |
| المساعدة والدعم | القائمة الجانبية (`navSupport`) |
| الأمن الدفاعي (SOC) | القائمة الجانبية (`navSoc`) |
| سجل المحادثات | القائمة الجانبية (`navChatHistory`) |
| الرئيسية / العمل / المعرفة / النظام | عناوين مجموعات القائمة (`navGroupMain`، `navGroupWork`، `navGroupKnowledge`، `navGroupSystem`) |

## الدخول وإنشاء الحساب

| الكلمة | المعنى |
|---|---|
| تسجيل الدخول | عنوان شاشة الدخول (`authLoginTitle`) |
| إنشاء حساب ومساحة عمل | عنوان شاشة التسجيل (`authRegisterTitle`) |
| الدخول عبر Google | زر الدخول بحساب Google (`authGoogleSignIn`) |
| إرسال رمز التحقق إلى بريدي | زر طلب رمز الدخول بالبريد (`authSendEmailCode`) |
| رمز التحقق (6 أرقام) | حقل رمز الدخول (`authEmailCode`) |
| رمز الدعوة (إن وُجد) | حقل رمز الدعوة (`authInviteCode`) |
| استعادة كلمة المرور | عنوان شاشة الاستعادة (`authResetTitle`) |
| كلمة المرور الجديدة | حقل كلمة المرور الجديدة (`authResetPassword`) |
| تأكيد كلمة المرور الجديدة | حقل التأكيد (`authResetConfirmPassword`) |
| معرّف مساحة العمل | حقل معرّف مساحة العمل (`workspaceSlug`) |
| حسابك مجمّد حاليًا بسبب تحديثات على المنصة. رح نرجع نفتح التسجيل قريبًا. | رسالة تجميد الحساب (`authAccountLocked`) |
| التسجيل مقفل مؤقتًا بسبب تحديثات. | رسالة إغلاق التسجيل (`authRegistrationClosed`) |

## المحادثات

| الكلمة | المعنى |
|---|---|
| اكتب رسالتك هنا... | صندوق الكتابة (`messagePlaceholder`) |
| اكتب أمرًا باللغة الطبيعية ليحلّله المخطّط... | صندوق الأوامر (`promptPlaceholder`) |
| إرسال | زر الإرسال (`send`) |
| محادثة جديدة | زر محادثة جديدة (`newChat`) |
| أنت / A30 | اسم المرسل تحت كل رسالة (`senderYou`، `senderA30`) |
| يكتب الآن… | مؤشر الكتابة (`typingDots`) |
| رسائل مش مقروءة | فاصل الرسائل غير المقروءة (`unreadMessages`) |
| أحدث الرسائل | زر النزول لآخر رسالة (`scrollToLatest`) |
| رسائل جديدة | تنبيه رسائل جديدة تحت (`newMessagesBelow`) |
| عرض المزيد / عرض أقل | توسيع الرسالة الطويلة وطيّها (`showMore`، `showLess`) |
| خيارات الرسالة | قائمة خيارات الرسالة (`messageActions`) |
| تسجيل صوتي | زر الميكروفون (`voiceRecord`) |
| إيقاف التسجيل | زر إيقاف التسجيل (`voiceStop`) |
| جارٍ تفريغ الصوت... | حالة تفريغ المقطع الصوتي (`voiceTranscribing`) |
| استماع | زر الاستماع للرد (`voicePlayLabel`) — موسوم «قريبًا» حاليًا |
| فشل الإرسال | عنوان الرسالة التي فشل إرسالها (`sendFailed`) |

## المشاريع ومساحات العمل

| الكلمة | المعنى |
|---|---|
| إدارة المشاريع ومساحات العمل | عنوان الشاشة (`projectManagement`) |
| المشروع النشط | منتقي المشروع الحالي (`projectSelect`) |
| اسم المشروع | حقل اسم المشروع (`projectName`) |
| معرّف المشروع (بالإنجليزية) | حقل معرّف المشروع (`projectKey`) |
| وصف المشروع | حقل الوصف (`projectDescription`) |
| إنشاء مشروع / تعديل المشروع | زرّا الإنشاء والتعديل (`createProject`، `editProject`) |
| مؤرشف | حالة المشروع المؤرشف (`archivedProject`) |
| اسم مساحة العمل | حقل اسم مساحة العمل (`workspaceName`) |
| إنشاء / حذف | زرّان عامان (`create`، `delete`) |

## المهام والتخطيط

| الكلمة | المعنى |
|---|---|
| مهمة جديدة | زر مهمة جديدة (`newTask`) |
| بحث / محادثة / استخراج الذاكرة | أنواع المهام (`taskTypeResearch`، `taskTypeConversation`، `taskTypeMemoryExtraction`) |
| عرض تفاصيل المهمة | زر تفاصيل المهمة (`taskToggleDetails`) |
| إعادة المحاولة | زر إعادة محاولة المهمة (`taskRetry`) |
| نجحت / فشلت | حالة خطوة المهمة (`taskStepOk`، `taskStepFailed`) |
| التوكنات | عمود التوكنات (`taskTokens`) |
| ما في مهام لسا. اكتب طلبك فوق وخلّي المنصة تخطّط وتنفّذ. | حالة الفراغ (`emptyTasks`) |

## الذاكرة طويلة الأمد

| الكلمة | المعنى |
|---|---|
| ابحث بالذاكرة... | صندوق بحث الذاكرة (`memorySearchPlaceholder`) |
| فعّالة | حالة عنصر الذاكرة الفعّال (`memoryActiveLabel`) |
| بانتظار موافقتك | عنصر ذاكرة يحتاج موافقة (`memoryPendingApproval`) |
| تثبيت / إلغاء التثبيت | زرّا التثبيت (`memoryPin`، `memoryUnpin`) |
| مثبّتة | شارة العنصر المثبّت (`memoryPinnedBadge`) |
| تاريخ الانتهاء | زر تاريخ انتهاء العنصر (`memoryExpiryButton`) |
| السجل / إخفاء السجل | زرّا سجل الإصدارات (`memoryHistory`، `memoryHideHistory`) |
| إصدارات هذا العنصر | عنوان سجل الإصدارات (`memoryHistoryTitle`) |
| الحالي / قديم | حالة الإصدار (`memoryVersionCurrent`، `memoryVersionOld`) |
| معلومة / تفضيل / سياق مشروع / تعليمة / مرجع | تصنيفات الذاكرة (`memoryCatFact`، `memoryCatPreference`، `memoryCatProjectContext`، `memoryCatInstruction`، `memoryCatReference`) |
| ترقية / مراجعة / رفض | قرارات التنقيح (`memoryDecisionPromote`، `memoryDecisionReview`، `memoryDecisionReject`) |
| الذاكرة فاضية لسا. رح تتعبّى مع استخدامك للمنصة. | حالة الفراغ (`emptyMemory`) |

## الموافقات

| الكلمة | المعنى |
|---|---|
| موافقات بانتظارك | عنوان قائمة الموافقات (`approvalsForYou`) |
| بانتظار القرار / موافَق عليه / مرفوض | حالات الموافقة (`approvalStatusPending`، `approvalStatusApproved`، `approvalStatusRejected`) |
| تصفية الموافقات | منتقي التصفية (`approvalFilterLabel`) |
| المعلقة / المنتهية / الكل | خيارات التصفية (`approvalFilterPending`، `approvalFilterDecided`، `approvalFilterAll`) |
| الموافقة على المحدد / رفض المحدد | زرّا الموافقة الجماعية (`approvalBulkApprove`، `approvalBulkReject`) |
| لا توجد موافقات معلقة | حالة الفراغ (`noPendingApprovals`) |

## المستندات والبحث وجهات الاتصال

| الكلمة | المعنى |
|---|---|
| ابحث في المستندات | تسمية بحث المستندات (`docsSearchLabel`) |
| اسم الملف أو الوسم | صندوق بحث المستندات (`docsSearchPlaceholder`) |
| تصفية حسب الوسم / كل الوسوم | منتقي الوسوم (`docsTagFilter`، `docsAllTags`) |
| تعديل الوسوم | زر تعديل الوسوم (`docsEditTags`) |
| لا توجد مستندات مطابقة. | حالة عدم وجود نتائج (`docsNoMatch`) |
| ابحث في جهات الاتصال | تسمية بحث جهات الاتصال (`contactsSearchLabel`) |
| الاسم أو البريد أو الهاتف أو الوسم | صندوق بحث جهات الاتصال (`contactsSearchPlaceholder`) |
| إضافة | زر إضافة جهة اتصال (`contactsAdd`) |
| بدون وسوم | جهة اتصال بلا وسوم (`contactsNoTags`) |

## الميزانيات والاستخدام

| الكلمة | المعنى |
|---|---|
| نظرة على الميزانية والاستخدام | عنوان الشاشة (`budgetOverview`) |
| اليوم / هذا الشهر | الحد اليومي والشهري (`budgetDaily`، `budgetMonthly`) |
| التوكنات | عمود التوكنات (`budgetTokens`) |
| التكلفة ($) | عمود التكلفة (`budgetCost`) |
| انحفظت حدود الميزانية. | رسالة حفظ الحدود (`budgetSaved`) |
| الإنفاق اليومي (آخر 30 يومًا) | عنوان رسم الإنفاق اليومي (`usageChartDaily`) |
| توقّع المصروف لآخر الشهر | عنوان التوقع (`forecastTitle`) |
| بهالوتيرة رح توصل للحد الشهري | تحذير التوقع (`forecastExceeds`) |
| تقدير استرشادي ما بيغيّر أي حد. | تنبيه التوقع (`forecastAdvisory`) |
| رد محادثة / تسمية محادثة / بحث ذكي / استخراج الذاكرة / تنفيذ مهمة | أغراض الاستخدام (`purposeChatReply`، `purposeChatTitle`، `purposeChatSearch`، `purposeMemoryExtraction`، `purposeTaskRun`) |

## الأجهزة والتكاملات

| الكلمة | المعنى |
|---|---|
| رمز اقتران | عنوان رمز اقتران الجهاز (`devicePairCode`) |
| رمز الاقتران يظهر مرة واحدة وصالح 10 دقائق | تنبيه رمز الاقتران (`devicePairCodeShownOnce`) |
| مقترن / غير مقترن | حالة الجهاز (`devicePaired`، `deviceNotPaired`) |
| إلغاء الجهاز | زر إلغاء الجهاز (`deviceRevoke`) |
| أوامر الهاتف | عنوان لوحة الأوامر (`deviceCommandsTitle`) |
| إضافة الأمر إلى قائمة الانتظار | زر إضافة أمر (`deviceCommandQueue`) |
| بانتظار الموافقة / في قائمة الانتظار / وصل إلى الجهاز / تم التنفيذ / فشل / انتهت المهلة / مرفوض | حالات الأمر (`cmdStatusPendingApproval`، `cmdStatusQueued`، `cmdStatusDelivered`، `cmdStatusDone`، `cmdStatusFailed`، `cmdStatusExpired`، `cmdStatusRejected`) |
| اتصال Gmail | تسمية تكامل Gmail (`integrationGmail`) |
| غير متصل | حالة التكامل غير المتصل (`integrationNotConnected`) |
| إلغاء التفويض | زر إلغاء تفويض التكامل (`integrationRevoke`) |
| صحة التكاملات | عنوان صحة التكاملات (`integrationHealth`) |

## الأمن الدفاعي (SOC)

| الكلمة | المعنى |
|---|---|
| لوحة الحوادث الأمنية | عنوان لوحة الحوادث (`incidentsBoard`) |
| قيد التحقيق / تمت السيطرة / مرصود / تم الفرز / تم الحل / مغلق | حالات الحادث (`socStatusInvestigating`، `socStatusContained`، `socStatusDetected`، `socStatusTriaged`، `socStatusResolved`، `socStatusClosed`) |
| نوع الأصل / نوع الحدث | تسميتا الحقلين (`socAssetTypeLabel`، `socEventTypeLabel`) |
| نطاق / نطاق عناوين IP / خدمة / حساب سحابي / مستودع | أنواع الأصول (`socAssetTypeDomain`، `socAssetTypeIpCidr`، `socAssetTypeService`، `socAssetTypeCloudAccount`، `socAssetTypeRepository`) |
| التقنية (MITRE) / التكتيك (MITRE) | تسميتا حقلي MITRE (`socTechniqueLabel`، `socTacticLabel`) |
| إنهاء الجلسة / حظر العنوان / تدوير بيانات الاعتماد / عزل حمل العمل / تنبيه فريق الأمن | إجراءات الاستجابة (`socActionRevokeSession`، `socActionBlockIp`، `socActionRotateCredential`، `socActionIsolateWorkload`، `socActionNotifySoc`) |

## الإشعارات

| الكلمة | المعنى |
|---|---|
| الإشعارات ({n} مش مقروءة) | عنوان جرس الإشعارات (`notifBellUnread`) |
| تفضيلات الإشعارات | عنوان التفضيلات (`notifPrefsTitle`) |
| اختار أنواع الإشعارات اللي بدك توصلك. | تلميح التفضيلات (`notifPrefsHint`) |
| اكتمال المهام / تنبيهات اتصال Gmail / تنبيهات المهام العالقة / تنبيهات تعطل الموقع / تنبيهات النسخ الاحتياطي | أنواع الإشعارات (`notifPrefsTypeTask`، `notifPrefsTypeGmail`، `notifPrefsTypeStuck`، `notifPrefsTypeSiteDown`، `notifPrefsTypeBackup`) |
| ساعات الهدوء | عنوان ساعات الهدوء (`quietHoursTitle`) |
| خلال هالفترة الإشعارات الجديدة بتنحفظ بس ما بتظهر على الجرس. | تلميح ساعات الهدوء (`quietHoursHint`) |
| ربط Gmail عم يقرّب ينتهي | عنوان تنبيه انتهاء ربط Gmail (`notifGmailExpiringTitle`) |

## صحة المنصة وسجل التدقيق والإغلاق

| الكلمة | المعنى |
|---|---|
| صحة المنصة | عنوان شاشة الصحة (`healthTitle`) |
| النسخة المنشورة | حقل نسخة النشر (`healthCommit`) |
| مهام مكتملة خلال 24 ساعة | إحصائية الصحة (`healthCompleted24`) |
| منفّذ المهام | تسمية العامل (`healthWorker`) |
| شغّال / متوقف / غير معروف | حالات العامل (`healthWorkerOk`، `healthWorkerStale`، `healthWorkerUnknown`) |
| مستكشف سجل التدقيق | عنوان مستكشف التدقيق (`auditExplorer`) |
| الوقت / النتيجة / المورد / الإجراء | أعمدة سجل التدقيق (`auditColTime`، `auditColOutcome`، `auditColResource`، `auditColAction`) |
| إيقاف الطوارئ (الإغلاق) | عنوان لوحة الإغلاق (`lockdownTitle`) |
| الإغلاق مفعّل / المنصة تعمل | حالتا الإغلاق (`lockdownActive`، `lockdownOff`) |
| ما في أحداث بسجل التدقيق لسا. | حالة فراغ التدقيق (`emptyAudit`) |

## مساحتي (لوحات المشتركين)

| الكلمة | المعنى |
|---|---|
| مهامي | عنوان مهام المشترك (`subTasksTitle`) |
| لا توجد مهام بعد. | حالة فراغ مهام المشترك (`subTasksEmpty`) |
| ميزانيتي | عنوان ميزانية المشترك (`subBudgetTitle`) |
| اليوم / هذا الشهر | حدّا ميزانية المشترك (`subBudgetDaily`، `subBudgetMonthly`) |
| ذاكرتي | عنوان ذاكرة المشترك (`subMemoryTitle`) |
| مستنداتي / جهات الاتصال | عنوانا مستندات وجهات اتصال المشترك (`subDocsTitle`، `subContactsTitle`) |
| تصدير الذاكرة | زر تصدير ذاكرة المشترك (`subMemoryExport`) |

## مصنع المهارات

| الكلمة | المعنى |
|---|---|
| مصنع المهارات | عنوان الشاشة (`sfTitle`) |
| 1. صف المهارة | الخطوة 1 (`sfStep1`) |
| 2. راجع ملف التعريف | الخطوة 2 (`sfStep2`) — بلا `(manifest)` حسب `arCopy.test.ts` |
| 3. تشغيل تجريبي واختبار ونشر | الخطوة 3 (`sfStep3`) |
| اسم المهارة / ماذا يجب أن تفعل؟ | حقلا الاسم والوصف (`sfName`، `sfDescription`) |
| أدوات للقراءة فقط | تسمية أدوات المهارة (`sfTools`) |
| ملف تعريف المهارة (JSON) | تسمية ملف التعريف (`sfManifest`) |
| فحص الملف / ملف التعريف صالح. | زر الفحص ونتيجته (`sfValidate`، `sfValid`) |
| حفظ المسودة / نشر / تشغيل تجريبي / تشغيل الاختبار | أزرار الإجراءات (`sfSaveDraft`، `sfPublish`، `sfDryRun`، `sfRunTest`) |
| مسودة / بانتظار الموافقة / مفعّلة / مرفوضة | حالات المهارة (`skillStatusDraft`، `skillStatusPending`، `skillStatusApproved`، `skillStatusRejected`) |

## الدعوات والدليل والمساعدة وحالات عامة

| الكلمة | المعنى |
|---|---|
| رموز الدعوة | عنوان رموز الدعوة (`inviteCodesTitle`) |
| الرمز يظهر مرة واحدة فقط - انسخه الآن | تنبيه رمز الدعوة (`inviteCodeShownOnce`) |
| عدد الاستخدامات | حقل عدد الاستخدامات (`inviteMaxUses`) |
| فعّال / منتهي الصلاحية / مستنفد / ملغى | حالات رمز الدعوة (`inviteActiveLabel`، `inviteExpired`، `inviteUsedUp`، `inviteRevoked`) |
| ابحث في الشرح | صندوق بحث الدليل (`guideSearchPlaceholder`) |
| تواصل معنا إذا واجهت مشكلة أو عندك سؤال. | مقدمة صفحة الدعم (`supportIntro`) |
| البريد الإلكتروني / واتساب | قناتا الدعم (`supportEmail`، `supportWhatsapp`) |
| الصفحة مش موجودة | عنوان صفحة 404 (`w8NotFoundTitle`) |
| صار في خطأ | عنوان شاشة الخطأ (`w8ErrorTitle`) |
| إعادة تحميل | زر إعادة تحميل الصفحة (`w8Reload`) |
| المظهر / ليلي / نهاري | إعداد المظهر (`themeLabel`، `themeDark`، `themeLight`) |
| بحث | زر البحث العام (`search`) |
| حالة المنصة | عنوان شاشة حالة المنصة (`w8StatusTitle`) |
