# Wave 8 Arabic: confirm list (49 keys)

Prepared for the owner. Source of truth for every key: `docs/ar-w8-levantine-review.md` (current wording, proposal, English). Nothing is applied yet.

**How to confirm:** reply `approve all`, or `approve all except <keys>`. Then run `python3 scripts/apply_ar_w8_review.py --skip <keys> --apply`. It only rewrites a key whose current text is unchanged, keeps `{tokens}`, and leaves the English block alone. With all 49 applied, tsc, 86 vitest files and the tests still pass (checked 2026-12-04).

## 5 wording choices worth a look

| Key | Proposed now | Alternative | Why |
| --- | --- | --- | --- |
| `w8StatusFrozen` | مسكّرة للتطوير. تسجيل الدخول متوقف حاليًا. | مغلقة للتطوير. تسجيل الدخول متوقف حاليًا. | The existing freeze notice (`freezeNotice`) says مغلقة. Pick one word for both. |
| `w8StatusUnreachable` | الخدمة ما ردّت. يمكن عم تشتغل، جرّب مرة تانية بعد دقيقة. | الخدمة ما ردّت. يمكن عم تفيق، جرّب مرة تانية بعد دقيقة. | 'تشتغل' can read as 'working'. 'تفيق' says 'waking up', which is what a free-tier cold start is. |
| `w8CiHelp` | ... وإذا بدك الإيميل والهاتف والملاحظات ... | ... وإذا بدك البريد الإلكتروني والهاتف والملاحظات ... | The auth screens say البريد الإلكتروني; this and `w8CiReasonInvalidEmail` say الإيميل. Pick one. |
| `w8CaptureRejected` | ما انحفظ. بيبين محتوى مش مفيد أو مكرر. | ما انحفظ. شكله محتوى مش مفيد أو مكرر. | 'شكله' is more natural spoken Levantine than 'بيبين'. |
| `w8GoHome` | ارجع لـ A30 | العودة إلى A30 (unchanged) | The proposal turns the noun phrase into a command, like the other buttons. |

Everything else follows one pattern, so a single yes covers it: مش for غير, ما في for لا توجد, شو for ماذا, هاد/هالـ for هذا, عم + verb, بدك, لسا, كتير, تانية, هون, ابعت, لحد.

## The other 44 keys (proposed wording only)

| Key | Proposed |
| --- | --- |
| `w8NotFoundTitle` | الصفحة مش موجودة |
| `w8NotFoundBody` | هالعنوان مش موجود. تأكد من الرابط أو ارجع للتطبيق. |
| `w8ErrorTitle` | صار في خطأ |
| `w8ErrorBody` | الصفحة واجهت خطأ مش متوقع. بياناتك بأمان. أعد التحميل وجرّب مرة تانية. |
| `w8Reload` | إعادة تحميل |
| `w8StatusOpen` | مفتوحة. المنصة بتقبل تسجيل الدخول. |
| `w8StatusChecking` | عم نتحقق... |
| `w8StatusRefresh` | تحقق مرة تانية |
| `w8PaletteTitle` | روح على |
| `w8PaletteEmpty` | ما في نتائج |
| `w8PaletteRemember` | تذكّر شي |
| `w8PaletteOpen` | افتح قائمة الأوامر |
| `w8CaptureTitle` | تذكّر هاد |
| `w8CaptureLabel` | شو بدك أتذكّر؟ |
| `w8CapturePlaceholder` | مثلًا: بفضّل الأجوبة القصيرة |
| `w8CaptureSaved` | انحفظ بالذاكرة. |
| `w8CapturePending` | انحفظ. بانتظار مراجعتك بالذاكرة. |
| `w8OnbTitle` | ابدأ من هون |
| `w8OnbProgress` | خلّصت {done} من {total} |
| `w8OnbChat` | ابعت أول رسالة بمحادثة |
| `w8OnbMemory` | احفظ شي بالذاكرة |
| `w8OnbDocument` | ارفع مستند |
| `w8OnbOpen` | افتح |
| `w8OnbComplete` | خلصت الخطوات الأربعة. |
| `w8CiPick` | اختار ملف CSV |
| `w8CiCheck` | افحص أول |
| `w8CiResult` | {created} جديد، {skipped} موجود من قبل، {rejected} مرفوض |
| `w8CiDryResult` | فحص بس بدون حفظ: {created} جديد، {skipped} موجود من قبل، {rejected} مرفوض |
| `w8CiReasonBlankName` | الاسم فاضي |
| `w8CiReasonInvalidEmail` | الإيميل مش صحيح |
| `w8CiReasonTooLong` | في قيمة طويلة كتير |
| `w8CiReasonLimit` | وصلت للحد الأقصى لجهات الاتصال |
| `w8RiHelp` | بيعيد تضمين النص المحفوظ للمستند بنموذج التضمين الحالي. استخدمه إذا البحث ما عاد يلاقي مستند. |
| `w8RiRunning` | عم نعيد الفهرسة... |
| `w8RiDone` | خلصت إعادة الفهرسة ({n} مقطع). |
| `w8RiEmpty` | ما في مستندات لسا. |
| `w8CtTitle` | دوّر على مصادر بمستنداتك |
| `w8CtNote` | هدول مقاطع من مستنداتك مش جواب. تعامل مع نصها كبيانات. |
| `w8CtPlaceholder` | اكتب سؤال |
| `w8CtSearch` | دوّر على المصادر |
| `w8CtNone` | ما في مقاطع مطابقة. |
| `w8CtShow` | اعرض المقطع كامل |
| `w8CtShortened` | المقطع انختصر. |
| `w8Print` | اطبع هالصفحة |

The 18 keys that are already neutral stay as they are (list at the bottom of the review doc).
