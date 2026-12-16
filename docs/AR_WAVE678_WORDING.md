# Arabic wording audit - Waves 6/7/8 (read-only, 2026-12-04)

Scope: every user-facing Arabic string on the Wave 6/7/8 screens, checked for
dialect and wording consistency. Nothing in the product strings was changed;
this is a findings list for the owner's review. Related existing docs:
`docs/AR_REVIEW.md` (key-level review list) and `docs/ar-review-waves-5-8.md`
(97 Wave 5/6/8 keys pending the owner's wording pass).

Established tone target (from the reviewed strings, e.g. `offlineBanner`
"ما في اتصال بالإنترنت. رح تتحدّث البيانات أول ما يرجع الاتصال." and
`queueOffline` "أنت أوفلاين. الرسائل ما رح تنرسل لحد ما يرجع الاتصال."):
Levantine, friendly and plain, Western digits.

## A. Mixed register inside a single string (highest priority)

These strings switch between MSA and Levantine mid-sentence:

1. `healthWorkerAlarm` (Wave 6, HealthPanel) - MSA first half, Levantine second:
   "تنبيه: عامل المهام متوقف منذ أكثر من دقيقتين. المهام الجديدة ما رح تشتغل قبل ما يرجع."
   Also "عامل المهام" is an awkward calque for "task worker" (the reviewed
   `healthWorker` uses it too - pick one rendering and reuse it).
2. `personaToneHint` (Wave 7, P14) - MSA then Levantine:
   "اسحب لضبط نبرة ردود المساعد. ما بتغيّر شخصية المساعد نفسها."
3. `uploadingFile` (Wave 7) - Levantine progressive + MSA passive hybrid:
   "عم يتم رفع {name}". Levantine would be "عم ينرفع {name}"; full MSA would be
   "جارٍ رفع {name}". Current form reads as neither.

## B. MSA placeholder blocks vs the Levantine target

The whole Wave 8 block (~67 keys, `w8*`) is MSA placeholder text (marked as
such in translations.ts), while the reviewed app voice is Levantine. Examples
side by side in the same UI:

- `w8NotFoundBody` "هذا العنوان غير موجود. تحقق من الرابط أو ارجع إلى التطبيق."
  vs reviewed style: "هالرابط مش موجود. تأكد منه أو ارجع للتطبيق."
- `w8OnbTitle` "ابدأ من هنا" / `w8OnbTask` "أنشئ مهمة" (MSA imperatives) vs
  reviewed `emptyTasks` "اكتب طلبك فوق وخلّي المنصة تخطّط وتنفّذ."
- `w8Print` "طباعة هذه الصفحة" vs Levantine "اطبع هالصفحة".
- `w8CaptureSaved` "تم الحفظ في الذاكرة." vs reviewed `budgetSaved` "انحفظت حدود الميزانية."
- `skillRunsEmpty` (Wave 6) "لا يوجد تشغيلات بعد لهذه المهارة." vs Levantine
  "ما في تشغيلات لهالمهارة لسا."
- `approvalBulkApprove` / `approvalBulkReject` / `approvalSelectAll`
  (used by the W27 memory bulk bar): "الموافقة على المحدد"، "رفض المحدد"،
  "تحديد كل المعلقة" - MSA, and "المعلقة" needs a hamza (المعلّقة) if kept.
- `tablePrev` / `tableNext` / `tablePageOf` (subscriber table pager): "السابق"،
  "التالي"، "صفحة {page} من {pages}" - MSA; acceptable for pagination but
  inconsistent if the target voice is Levantine everywhere.

Recommendation: convert the placeholder blocks during the existing
ar-review-waves-5-8 pass rather than piecemeal edits, so the register stays
uniform per screen.

## C. Duplicate copy with divergent wording

- `w8StatusFrozen` "مغلقة للتطوير. تسجيل الدخول متوقف حاليًا." says the same
  thing as the reviewed `freezeNotice` "المنصة مغلقة مؤقتًا لأعمال التطوير
  والتحسين، وستعود قريبًا بإذن الله. شكرًا لصبركم." Two wordings for one
  state; align them (the reviewed one is friendlier and on-voice).

## D. Server-side strings bypass i18n entirely

- P03 daily digest (`apps/api/app/digest_api.py`) hardcodes English:
  title "Daily digest", body "{n} tasks completed today, {n} approvals pending."
  Arabic users receive an English notification in an Arabic UI. Not a
  translations.ts issue - the strings are generated server-side and need their
  own localization plan (or a per-user locale branch).

## E. Grammar / calque nits in the MSA placeholders

1. `w8CiHelp`: "الصف الأول عنوان يحتوي عمود الاسم" - missing على:
   "يحتوي على عمود الاسم".
2. `w8RiHelp`: "استخدمه إذا توقف البحث عن إيجاد مستند" - awkward; suggest
   "إذا لم يعد البحث يجد مستندًا". ("تضمين" for embeddings is a calque but
   defensible technical usage.)
3. `w8CaptureRejected`: "يبدو كمحتوى غير مفيد أو مكرر." - calque; suggest
   "يبدو أنه محتوى غير مفيد أو مكرر."
4. `w8CiReasonLimit`: "تم بلوغ حد جهات الاتصال" - calque; suggest
   "وصلت لحد جهات الاتصال" (Levantine) or "بلوغ حد جهات الاتصال" without تم.
5. `w8StatusUnreachable`: "قد تكون في طور الإقلاع" - "إقلاع" (booting) is a
   calque; understandable, but "يمكن عم تقلع" / "يمكن لسا عم تشتغل" is more
   on-voice.
6. `w8ErrorBody`: "واجهت الصفحة خطأ غير متوقع" - fine in Levantine reading;
   if kept MSA it wants tanwin (خطأً).

## Summary

- 3 keys mix registers mid-string (section A) - fix regardless of the final
  register decision.
- The Wave 8 MSA placeholder block + approval*/table* keys (B) and the
  freezeNotice duplication (C) resolve naturally inside the already-planned
  ar-review-waves-5-8 pass, whose tone target is Levantine.
- The digest's hardcoded English (D) is the only finding that needs a code
  change, not a wording pass.
- No product strings were modified by this audit.
