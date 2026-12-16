# Wave 8 Arabic review: MSA to Levantine (67 keys)

Read-only review of every `w8*` key in `apps/web/src/i18n/translations.ts` (ar block). No code changed. Proposed wording is a suggestion for the owner's review, not applied. Keep `{curly}` tokens unchanged. Western digits, friendly plain tone (see AR_REVIEW.md).

Result: 49 keys are MSA and have a proposed Levantine rewrite; 18 are already neutral/fine as is (same word in both registers).

Patterns used: مش for ليس/غير, ما في for لا توجد, شو for ماذا, هاد/هالـ for هذا, عم + verb for present progressive, بدك for تريد, لسا for بعد, كتير for جدًا, تانية for أخرى, هون for هنا, ابعت for أرسل, لحد for حتى.

| Key | Current (MSA) | Proposed (Levantine) | English |
| --- | --- | --- | --- |
| `w8NotFoundTitle` | الصفحة غير موجودة | الصفحة مش موجودة | Page not found |
| `w8NotFoundBody` | هذا العنوان غير موجود. تحقق من الرابط أو ارجع إلى التطبيق. | هالعنوان مش موجود. تأكد من الرابط أو ارجع للتطبيق. | This address does not exist. Check the link, or go back to the app. |
| `w8GoHome` | العودة إلى A30 | ارجع لـ A30 | Back to A30 |
| `w8ErrorTitle` | حدث خطأ ما | صار في خطأ | Something went wrong |
| `w8ErrorBody` | واجهت الصفحة خطأ غير متوقع. بياناتك بأمان. أعد التحميل للمحاولة مرة أخرى. | الصفحة واجهت خطأ مش متوقع. بياناتك بأمان. أعد التحميل وجرّب مرة تانية. | The page hit an unexpected error. Your data is safe. Reload to try again. |
| `w8Reload` | إعادة التحميل | إعادة تحميل | Reload |
| `w8StatusOpen` | مفتوحة. المنصة تقبل تسجيل الدخول. | مفتوحة. المنصة بتقبل تسجيل الدخول. | Open. The platform is accepting sign-ins. |
| `w8StatusFrozen` | مغلقة للتطوير. تسجيل الدخول متوقف حاليًا. | مسكّرة للتطوير. تسجيل الدخول متوقف حاليًا. | Closed for development. Sign-ins are paused for now. |
| `w8StatusUnreachable` | لم تستجب الخدمة. قد تكون في طور الإقلاع، حاول مرة أخرى بعد دقيقة. | الخدمة ما ردّت. يمكن عم تشتغل، جرّب مرة تانية بعد دقيقة. | The service did not answer. It may be waking up, so try again in a minute. |
| `w8StatusChecking` | جارٍ التحقق... | عم نتحقق... | Checking... |
| `w8StatusRefresh` | تحقق مرة أخرى | تحقق مرة تانية | Check again |
| `w8PaletteTitle` | الانتقال إلى | روح على | Go to |
| `w8PaletteEmpty` | لا توجد نتائج | ما في نتائج | No match |
| `w8PaletteRemember` | تذكّر شيئًا | تذكّر شي | Remember something |
| `w8PaletteOpen` | فتح قائمة الأوامر | افتح قائمة الأوامر | Open the command palette |
| `w8CaptureTitle` | تذكّر هذا | تذكّر هاد | Remember this |
| `w8CaptureLabel` | ما الذي يجب تذكّره؟ | شو بدك أتذكّر؟ | What should be remembered? |
| `w8CapturePlaceholder` | مثال: أفضّل الإجابات القصيرة | مثلًا: بفضّل الأجوبة القصيرة | For example: I prefer short answers |
| `w8CaptureSaved` | تم الحفظ في الذاكرة. | انحفظ بالذاكرة. | Saved to memory. |
| `w8CapturePending` | تم الحفظ. بانتظار مراجعتك في الذاكرة. | انحفظ. بانتظار مراجعتك بالذاكرة. | Saved. It waits for your review in Memory. |
| `w8CaptureRejected` | لم يتم الحفظ. يبدو كمحتوى غير مفيد أو مكرر. | ما انحفظ. بيبين محتوى مش مفيد أو مكرر. | Not saved. It looks like noise or a duplicate. |
| `w8OnbTitle` | ابدأ من هنا | ابدأ من هون | Get started |
| `w8OnbProgress` | تم إنجاز {done} من {total} | خلّصت {done} من {total} | {done} of {total} done |
| `w8OnbChat` | أرسل أول رسالة في محادثة | ابعت أول رسالة بمحادثة | Send your first message in a chat |
| `w8OnbMemory` | احفظ شيئًا في الذاكرة | احفظ شي بالذاكرة | Save something to memory |
| `w8OnbDocument` | ارفع مستندًا | ارفع مستند | Upload a document |
| `w8OnbOpen` | فتح | افتح | Open |
| `w8OnbComplete` | اكتملت الخطوات الأربع. | خلصت الخطوات الأربعة. | All four steps are done. |
| `w8CiHelp` | الصف الأول هو صف العناوين ويجب أن يتضمّن عمود الاسم، واختياريًا البريد والهاتف والملاحظات. حتى 200 صف و200 كيلوبايت. | الصف الأول عناوين فيها عمود الاسم، وإذا بدك الإيميل والهاتف والملاحظات. لحد 200 صف و200 كيلوبايت. | The first row is a header with a name column, and optionally email, phone and notes. Up to 200 rows, 200 KB. |
| `w8CiPick` | اختر ملف CSV | اختار ملف CSV | Choose a CSV file |
| `w8CiCheck` | فحص أولًا | افحص أول | Check first |
| `w8CiResult` | {created} جديد، {skipped} موجود مسبقًا، {rejected} مرفوض | {created} جديد، {skipped} موجود من قبل، {rejected} مرفوض | {created} new, {skipped} already there, {rejected} rejected |
| `w8CiDryResult` | فحص فقط دون حفظ: {created} جديد، {skipped} موجود مسبقًا، {rejected} مرفوض | فحص بس بدون حفظ: {created} جديد، {skipped} موجود من قبل، {rejected} مرفوض | Check only, nothing saved: {created} new, {skipped} already there, {rejected} rejected |
| `w8CiReasonBlankName` | الاسم فارغ | الاسم فاضي | name is empty |
| `w8CiReasonInvalidEmail` | البريد غير صالح | الإيميل مش صحيح | email is not valid |
| `w8CiReasonTooLong` | قيمة طويلة جدًا | في قيمة طويلة كتير | a value is too long |
| `w8CiReasonLimit` | تم بلوغ حد جهات الاتصال | وصلت للحد الأقصى لجهات الاتصال | contact limit reached |
| `w8RiHelp` | يعيد تضمين النص المحفوظ للمستند بنموذج التضمين الحالي. استخدمه إذا توقف البحث عن إيجاد مستند. | بيعيد تضمين النص المحفوظ للمستند بنموذج التضمين الحالي. استخدمه إذا البحث ما عاد يلاقي مستند. | Re-embeds the saved text of a document with the current embedding model. Use it if search stopped finding a document. |
| `w8RiRunning` | جارٍ إعادة الفهرسة... | عم نعيد الفهرسة... | Re-indexing... |
| `w8RiDone` | أُعيدت الفهرسة ({n} مقطع). | خلصت إعادة الفهرسة ({n} مقطع). | Re-indexed ({n} passages). |
| `w8RiEmpty` | لا توجد مستندات بعد. | ما في مستندات لسا. | No documents yet. |
| `w8CtTitle` | ابحث عن مصادر في مستنداتك | دوّر على مصادر بمستنداتك | Find sources in your documents |
| `w8CtNote` | هذه مقاطع من مستنداتك وليست إجابة. تعامل مع نصها كبيانات. | هدول مقاطع من مستنداتك مش جواب. تعامل مع نصها كبيانات. | These are passages from your documents, not an answer. Treat their text as data. |
| `w8CtPlaceholder` | اكتب سؤالًا | اكتب سؤال | Type a question |
| `w8CtSearch` | ابحث عن المصادر | دوّر على المصادر | Find sources |
| `w8CtNone` | لا توجد مقاطع مطابقة. | ما في مقاطع مطابقة. | No matching passages. |
| `w8CtShow` | عرض المقطع كاملًا | اعرض المقطع كامل | Show the full passage |
| `w8CtShortened` | تم اختصار المقطع. | المقطع انختصر. | The passage was shortened. |
| `w8Print` | طباعة هذه الصفحة | اطبع هالصفحة | Print this page |

## Already fine (no change proposed)

| Key | Arabic | English |
| --- | --- | --- |
| `w8StatusTitle` | حالة المنصة | Platform status |
| `w8StatusChecked` | آخر تحقق | Last checked |
| `w8PalettePlaceholder` | اكتب اسم الشاشة | Type a screen name |
| `w8PaletteHint` | Enter للفتح، Esc للإغلاق | Enter to open, Esc to close |
| `w8PaletteNewChat` | محادثة جديدة | New chat |
| `w8CaptureSave` | حفظ | Save |
| `w8CaptureButton` | تذكّر | Remember |
| `w8OnbTask` | أنشئ مهمة | Create a task |
| `w8OnbDismiss` | إخفاء | Dismiss |
| `w8CiTitle` | استيراد جهات الاتصال من CSV | Import contacts from CSV |
| `w8CiPaste` | أو الصق نص CSV | Or paste CSV text |
| `w8CiImport` | استيراد | Import |
| `w8CiTooBig` | النص أكبر من 200 كيلوبايت. | The text is over 200 KB. |
| `w8CiRow` | الصف {row}: {reason} | Row {row}: {reason} |
| `w8RiTitle` | إعادة فهرسة المستندات | Re-index documents |
| `w8RiButton` | إعادة الفهرسة | Re-index |
| `w8CtPage` | صفحة {n} | page {n} |
| `w8CtHide` | إخفاء المقطع | Hide the passage |
