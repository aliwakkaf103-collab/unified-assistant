# AR placeholder review - Waves 5-8 (strings added since 2026-12-03, on main 17bdcd03)

All 97 i18n keys added across Waves 5, 6 and 8, with the current Arabic placeholder (MSA, needs your Levantine review), the English source, and the screen file that renders it.
Wave 7 added no user-facing strings on main yet (its UI strings sit on unmerged branches such as wave7-doc-upload-progress and wave7-admin-cards; they can join this review when they merge).

How to review: correct the Arabic column in place. Keep any {curly} tokens unchanged (they are filled in at runtime, e.g. {n}, {reason}, {row}). The tone target is Levantine, friendly and plain, with Western digits.

## Wave 5 (23 keys)

| Key | Arabic (current placeholder) | English | Screen |
| --- | --- | --- | --- |
| `healthByStatus` | حسب الحالة | By status | HealthPanel.tsx |
| `healthLastCompleted` | آخر مهمة مكتملة | Last completed | HealthPanel.tsx |
| `healthLlmKey` | مفتاح النموذج | LLM key | HealthPanel.tsx |
| `healthLoadFailed` | ما قدرنا نحمّل بيانات الصحة | Couldn't load health data | HealthPanel.tsx |
| `healthNo` | مش موجود | Missing | HealthPanel.tsx |
| `healthRefresh` | تحديث | Refresh | HealthPanel.tsx |
| `healthUpdatedAt` | آخر تحديث | Updated | HealthPanel.tsx |
| `healthWorker` | عامل المهام | Worker | HealthPanel.tsx |
| `healthWorkerOk` | شغّال | Healthy | HealthPanel.tsx |
| `healthWorkerStale` | متوقف | Stale | HealthPanel.tsx |
| `healthWorkerUnknown` | غير معروف | Unknown | HealthPanel.tsx |
| `healthYes` | موجود | Present | HealthPanel.tsx |
| `memoryExpiresOn` | تنتهي بتاريخ {date} | Expires {date} | KnowledgeAndGovernanceScreens.tsx |
| `memoryExpiryButton` | تاريخ الانتهاء | Expiry date | KnowledgeAndGovernanceScreens.tsx |
| `memoryExpiryClear` | إزالة الانتهاء | Remove expiry | KnowledgeAndGovernanceScreens.tsx |
| `memoryPin` | تثبيت | Pin | KnowledgeAndGovernanceScreens.tsx |
| `memoryPinnedBadge` | مثبّتة | Pinned | KnowledgeAndGovernanceScreens.tsx |
| `memoryUnpin` | إلغاء التثبيت | Unpin | KnowledgeAndGovernanceScreens.tsx |
| `queueBackOnline` | رجع الاتصال. دوس إعادة المحاولة لإرسال رسالتك. | Connection is back. Tap Retry to send your message. | OfflineQueue.tsx |
| `queueOffline` | أنت أوفلاين. الرسائل ما رح تنرسل لحد ما يرجع الاتصال. | You are offline. Messages cannot be sent until you reconnect. | OfflineQueue.tsx |
| `queueOfflineWaiting` | أوفلاين. في {n} رسالة بانتظار الإرسال، دوس إعادة المحاولة لما يرجع الاتصال. | Offline. {n} message waiting to send. Tap Retry when you are back online. | OfflineQueue.tsx |
| `swUpdateReady` | نسخة جديدة من التطبيق جاهزة. أعد التحميل لتشتغل عليها. | A new version of the app is ready. Reload to use it. | App.tsx |
| `swUpdateReload` | إعادة تحميل | Reload | App.tsx |

## Wave 6 (7 keys)

| Key | Arabic (current placeholder) | English | Screen |
| --- | --- | --- | --- |
| `filterAllStatuses` | كل الحالات | All statuses | CoreScreens.tsx |
| `healthWorkerAlarm` | تنبيه: عامل المهام متوقف منذ أكثر من دقيقتين. المهام الجديدة ما رح تشتغل قبل ما يرجع. | Alarm: the task worker has been silent for over 2 minutes. New tasks will not run until it recovers. | HealthPanel.tsx |
| `pinConv` | تثبيت المحادثة | Pin conversation | ConversationsScreen.tsx |
| `pinnedConv` | مثبتة | Pinned | ConversationsScreen.tsx |
| `skillRunHistory` | سجل التشغيل | Run history | SkillRunHistory.tsx |
| `skillRunsEmpty` | لا يوجد تشغيلات بعد لهذه المهارة. | No runs for this skill yet. | SkillRunHistory.tsx |
| `unpinConv` | فك التثبيت | Unpin | ConversationsScreen.tsx |

## Wave 8 (67 keys)

| Key | Arabic (current placeholder) | English | Screen |
| --- | --- | --- | --- |
| `w8CaptureButton` | تذكّر | Remember | QuickCapture.tsx |
| `w8CaptureLabel` | ما الذي يجب تذكّره؟ | What should be remembered? | QuickCapture.tsx |
| `w8CapturePending` | تم الحفظ. بانتظار مراجعتك في الذاكرة. | Saved. It waits for your review in Memory. | QuickCapture.tsx |
| `w8CapturePlaceholder` | مثال: أفضّل الإجابات القصيرة | For example: I prefer short answers | QuickCapture.tsx |
| `w8CaptureRejected` | لم يتم الحفظ. يبدو كمحتوى غير مفيد أو مكرر. | Not saved. It looks like noise or a duplicate. | QuickCapture.tsx |
| `w8CaptureSave` | حفظ | Save | QuickCapture.tsx |
| `w8CaptureSaved` | تم الحفظ في الذاكرة. | Saved to memory. | QuickCapture.tsx |
| `w8CaptureTitle` | تذكّر هذا | Remember this | QuickCapture.tsx |
| `w8CiCheck` | فحص أولًا | Check first | ContactsImport.tsx |
| `w8CiDryResult` | فحص فقط دون حفظ: {created} جديد، {skipped} موجود مسبقًا، {rejected} مرفوض | Check only, nothing saved: {created} new, {skipped} already there, {rejected} rejected | ContactsImport.tsx |
| `w8CiHelp` | الصف الأول عنوان يحتوي عمود الاسم، واختياريًا البريد والهاتف والملاحظات. حتى 200 صف و200 كيلوبايت. | The first row is a header with a name column, and optionally email, phone and notes. Up to 200 rows, 200 KB. | ContactsImport.tsx |
| `w8CiImport` | استيراد | Import | ContactsImport.tsx |
| `w8CiPaste` | أو الصق نص CSV | Or paste CSV text | ContactsImport.tsx |
| `w8CiPick` | اختر ملف CSV | Choose a CSV file | ContactsImport.tsx |
| `w8CiReasonBlankName` | الاسم فارغ | name is empty | ContactsImport.tsx |
| `w8CiReasonInvalidEmail` | البريد غير صالح | email is not valid | ContactsImport.tsx |
| `w8CiReasonLimit` | تم بلوغ حد جهات الاتصال | contact limit reached | ContactsImport.tsx |
| `w8CiReasonTooLong` | قيمة طويلة جدًا | a value is too long | ContactsImport.tsx |
| `w8CiResult` | {created} جديد، {skipped} موجود مسبقًا، {rejected} مرفوض | {created} new, {skipped} already there, {rejected} rejected | ContactsImport.tsx |
| `w8CiRow` | الصف {row}: {reason} | Row {row}: {reason} | ContactsImport.tsx |
| `w8CiTitle` | استيراد جهات الاتصال من CSV | Import contacts from CSV | ContactsImport.tsx |
| `w8CiTooBig` | النص أكبر من 200 كيلوبايت. | The text is over 200 KB. | ContactsImport.tsx |
| `w8CtHide` | إخفاء المقطع | Hide the passage | Citations.tsx |
| `w8CtNone` | لا توجد مقاطع مطابقة. | No matching passages. | Citations.tsx |
| `w8CtNote` | هذه مقاطع من مستنداتك وليست إجابة. تعامل مع نصها كبيانات. | These are passages from your documents, not an answer. Treat their text as data. | Citations.tsx |
| `w8CtPage` | صفحة {n} | page {n} | Citations.tsx |
| `w8CtPlaceholder` | اكتب سؤالًا | Type a question | Citations.tsx |
| `w8CtSearch` | ابحث عن المصادر | Find sources | Citations.tsx |
| `w8CtShortened` | تم اختصار المقطع. | The passage was shortened. | Citations.tsx |
| `w8CtShow` | عرض المقطع كاملًا | Show the full passage | Citations.tsx |
| `w8CtTitle` | ابحث عن مصادر في مستنداتك | Find sources in your documents | Citations.tsx |
| `w8ErrorBody` | واجهت الصفحة خطأ غير متوقع. بياناتك بأمان. أعد التحميل للمحاولة مرة أخرى. | The page hit an unexpected error. Your data is safe. Reload to try again. | ErrorScreens.tsx |
| `w8ErrorTitle` | حدث خطأ ما | Something went wrong | ErrorScreens.tsx |
| `w8GoHome` | العودة إلى A30 | Back to A30 | ErrorScreens.tsx, StatusPage.tsx |
| `w8NotFoundBody` | هذا العنوان غير موجود. تحقق من الرابط أو ارجع إلى التطبيق. | This address does not exist. Check the link, or go back to the app. | ErrorScreens.tsx |
| `w8NotFoundTitle` | الصفحة غير موجودة | Page not found | ErrorScreens.tsx |
| `w8OnbChat` | أرسل أول رسالة في محادثة | Send your first message in a chat | Onboarding.tsx |
| `w8OnbComplete` | اكتملت الخطوات الأربع. | All four steps are done. | Onboarding.tsx |
| `w8OnbDismiss` | إخفاء | Dismiss | Onboarding.tsx |
| `w8OnbDocument` | ارفع مستندًا | Upload a document | Onboarding.tsx |
| `w8OnbMemory` | احفظ شيئًا في الذاكرة | Save something to memory | Onboarding.tsx |
| `w8OnbOpen` | فتح | Open | Onboarding.tsx |
| `w8OnbProgress` | تم إنجاز {done} من {total} | {done} of {total} done | Onboarding.tsx |
| `w8OnbTask` | أنشئ مهمة | Create a task | Onboarding.tsx |
| `w8OnbTitle` | ابدأ من هنا | Get started | Onboarding.tsx |
| `w8PaletteEmpty` | لا توجد نتائج | No match | CommandPalette.tsx |
| `w8PaletteHint` | Enter للفتح، Esc للإغلاق | Enter to open, Esc to close | CommandPalette.tsx |
| `w8PaletteNewChat` | محادثة جديدة | New chat | CommandPalette.tsx |
| `w8PaletteOpen` | فتح قائمة الأوامر | Open the command palette | (not referenced yet) |
| `w8PalettePlaceholder` | اكتب اسم الشاشة | Type a screen name | CommandPalette.tsx |
| `w8PaletteRemember` | تذكّر شيئًا | Remember something | CommandPalette.tsx |
| `w8PaletteTitle` | الانتقال إلى | Go to | CommandPalette.tsx |
| `w8Print` | طباعة هذه الصفحة | Print this page | PrintButton.tsx |
| `w8Reload` | إعادة التحميل | Reload | ErrorScreens.tsx |
| `w8RiButton` | إعادة الفهرسة | Re-index | DocsReindex.tsx |
| `w8RiDone` | أُعيدت الفهرسة ({n} مقطع). | Re-indexed ({n} passages). | DocsReindex.tsx |
| `w8RiEmpty` | لا توجد مستندات بعد. | No documents yet. | DocsReindex.tsx |
| `w8RiHelp` | يعيد تضمين النص المحفوظ للمستند بنموذج التضمين الحالي. استخدمه إذا توقف البحث عن إيجاد مستند. | Re-embeds the saved text of a document with the current embedding model. Use it if search stopped finding a document. | DocsReindex.tsx |
| `w8RiRunning` | جارٍ إعادة الفهرسة... | Re-indexing... | DocsReindex.tsx |
| `w8RiTitle` | إعادة فهرسة المستندات | Re-index documents | DocsReindex.tsx |
| `w8StatusChecked` | آخر تحقق | Last checked | StatusPage.tsx |
| `w8StatusChecking` | جارٍ التحقق... | Checking... | StatusPage.tsx |
| `w8StatusFrozen` | مغلقة للتطوير. تسجيل الدخول متوقف حاليًا. | Closed for development. Sign-ins are paused for now. | StatusPage.tsx |
| `w8StatusOpen` | مفتوحة. المنصة تقبل تسجيل الدخول. | Open. The platform is accepting sign-ins. | StatusPage.tsx |
| `w8StatusRefresh` | تحقق مرة أخرى | Check again | StatusPage.tsx |
| `w8StatusTitle` | حالة المنصة | Platform status | StatusPage.tsx |
| `w8StatusUnreachable` | لم تستجب الخدمة. قد تكون في طور الإقلاع، حاول مرة أخرى بعد دقيقة. | The service did not answer. It may be waking up, so try again in a minute. | StatusPage.tsx |
