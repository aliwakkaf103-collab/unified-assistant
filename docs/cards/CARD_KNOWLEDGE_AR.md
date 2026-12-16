# بطاقة: شاشة المستندات والمعرفة

## وين

- شاشة "المستندات والمعرفة" من مجموعة "المعرفة" بالقائمة الجانبية (المصدر: `apps/web/src/i18n/translations.ts` — `navGroupKnowledge`، `navKnowledge`؛ `apps/web/src/App.tsx` — `KnowledgeScreen`).
- الشاشة بتشتغل على المشروع النشط؛ إذا ما في مشروع مختار بيظهر تنبيه "اختر مشروعًا نشطًا أو أنشئ مشروعًا جديدًا قبل إنشاء المحادثات والمهام." وبتتعطل الأزرار (المصدر: `apps/web/src/screens/KnowledgeScreen.tsx` — `KnowledgeScreen`؛ `translations.ts` — `selectProjectFirst`).
- الحالة: built (المصدر: `MASTER_PLAN_FULL_VERSION.md` — القسم 2: Waves 1-8 built, deployed).

## الحدود والصيغ (من الكود)

- الصيغ المدعومة: TXT, MD, CSV, PDF, DOCX (المصدر: `apps/web/src/i18n/translations.ts` — `uploadDocFormats`).
- الحد الأقصى لحجم الملف: 20 MB؛ والملف الفارغ مرفوض (المصدر: `apps/web/src/attachments/attachmentsApi.ts` — `MAX_DOC_BYTES`، `precheckFile`؛ `apps/web/src/screens/KnowledgeScreen.tsx` — `uploadFile`).
- ملف xlsx بينقبل بالرفع (المصدر: `attachmentsApi.ts` — `DOC_MIME_TYPES`، `DOC_EXT_MIME`) مع أن الشاشة ما بتذكره بقائمة الصيغ.
- الصور (PNG, JPEG, WebP) مرفوضة كمستندات (المصدر: `attachmentsApi.ts` — `resolveDocMime` بيرجع null للصور).

## شو بتشوف

- حقل بحث وزر "بحث"؛ البحث بيدور بالمستندات والذاكرة معًا (المصدر: `KnowledgeScreen` — `runSearch` عبر `/knowledge/search`؛ `apps/api/app/main.py` — `GET /api/v1/knowledge/search`: "Hybrid semantic and keyword search across documents and memory").
- نتائج البحث: كل نتيجة فيها شارة مصدرها ("مستند" أو "ذاكرة") وشارة تحذير "محتوى غير موثوق (بيانات فقط)"، ثم اسم الملف أو الموضوع ومقتطف من النص المطابق (المصدر: `KnowledgeScreen`؛ `translations.ts` — `sourceDoc`، `sourceMemory`، `untrustedBadge`).
- قائمة المستندات: كل مستند سطر فيه اسمه وشارة حالته ونسبة تقدّم الفهرسة (المصدر: `KnowledgeScreen`).
- حالات المستند: "مفهرس"، "قيد المعالجة"، "فشل"، "في قائمة الانتظار" (المصدر: `translations.ts` — `docStatusIndexed`، `docStatusProcessing`، `docStatusFailed`، `docStatusQueued`؛ `KnowledgeScreen` — `DOC_STATUS_KEYS`: الحالة `uploaded` بتنعرض "في قائمة الانتظار" كمان).
- إذا ما في مستندات لسا بيظهر "ما في مستندات لسا. ارفع أول ملف." مع زر "اختر ملف" (المصدر: `translations.ts` — `emptyDocuments`؛ `KnowledgeScreen` — `EmptyState`).

## رفع مستند

- اضغط "اختر ملف"، اختار الملف، بينرفع وبيتفهرس فورًا (المصدر: `KnowledgeScreen` — `handleFileUpload`، `uploadFile`).
- أثناء الرفع بيظهر "جارٍ رفع {اسم الملف}" مع شريط تقدّم بالنسبة المئوية وزر "إلغاء" بيوقف الرفع؛ الإلغاء من المستخدم ما بيظهر رسالة خطأ (المصدر: `KnowledgeScreen` — `uploadProgress`؛ `translations.ts` — `uploadingFile`).
- إذا فشل الرفع بيظهر شريط خطأ مع زر "إعادة المحاولة"، بيعيد رفع الملف نفسه من دون ما تختاره من جديد (المصدر: `KnowledgeScreen` — `failedUpload`، `StateBanner`).
- إذا فشل البحث بيضل نص البحث بالحقل، وزر "إعادة المحاولة" بيعيد البحث نفسه (المصدر: `KnowledgeScreen` — `searchFailed`).

## حذف مستند

- زر "حذف" جنب كل مستند بيفتح تأكيد "هل أنت متأكد من حذف هذا العنصر نهائيًا؟ سيتم تسجيل العملية في سجل التدقيق."، والحذف نهائي وبيحذف المقاطع والتضمينات المشتقة كمان (المصدر: `KnowledgeScreen`؛ `translations.ts` — `confirmDeleteMsg`؛ `apps/api/app/main.py` — `DELETE /api/v1/documents/{document_id}`: "Delete document and all derived chunks/embeddings").

## شو ما فيه بالشاشة

- لا يوجد زر "تنزيل المستند" ولا "فتح المستند": القائمة بتعرض الاسم والحالة بس، وما بتفتح محتوى الملف (المصدر: `KnowledgeScreen` — ما فيه زر تنزيل أو فتح).
- لا يوجد تعديل لاسم مستند ولا إعادة رفع فوق مستند موجود: التغيير بيكون بحذف القديم ورفع جديد (المصدر: نفس الملف).
- لا يوجد بحث داخل مستند واحد ولا تصفية القائمة حسب الحالة: صندوق البحث بيدور بالمعرفة كلها وبيعرض النتائج فوق القائمة (المصدر: نفس الملف).
- لا يوجد زر إعادة فهرسة من القائمة: حالة "فشل" ما بتعرض سبب الفشل (المصدر: نفس الملف).
