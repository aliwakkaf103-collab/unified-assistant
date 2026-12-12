# AR_REVIEW first pass: 594 strings -> 26 proposed changes (2026-12-04, B2)

## Applied 2026-12-05 — branch muse/arabic-review (Muse, Task 1)
All 26 proposals applied as proposed, except: sfStep1, sfStep2 and sfStep3 were already live with the proposed wording (no code change). 23 translations.ts lines changed. Tanwin in the affected strings uses the tanwin-then-alef form (ًا): فورًا, أبدًا, أصلًا. The 27 flagged-but-correct rows were left unchanged. See muse-arabic-review-handoff.md. Lead to verify (git apply --check, tsc/vitest) before merging. Nothing merged to main by Muse.

Method: all 594 rows in AR_REVIEW.md checked mechanically (Arabic-Indic digits, ASCII
punctuation inside Arabic, placeholder parity with the English, double spaces,
untranslated rows) plus tone checks (MSA markers in a Levantine-tone app, mixed tone in
one string, future-tense سي where the rest of the file uses رح). 53 rows flagged; 27 of
them are correct as-is (listed at the bottom with why). What remains for the owner: the 26
rows below, ordered by most-seen screens first. Approve the proposal or write your own
wording; row numbers match AR_REVIEW.md.

Tone targets used: Levantine (مش، رح، هلق، بدك)، Western digits, placeholders untouched.

## Notifications & global chrome (most seen)

| Row | Key | Current | Issue | Proposed |
|---|---|---|---|---|
| 41 | notifBellUnread | الإشعارات ({n} غير مقروءة) | MSA غير | الإشعارات ({n} مش مقروءة) |
| 470 | unreadLabel | رسائل غير مقروءة | MSA غير | رسائل مش مقروءة |
| 471 | unreadMessages | رسائل غير مقروءة | MSA غير | رسائل مش مقروءة |
| 516 | unreadNotifSr | إشعار غير مقروء. | MSA غير | إشعار مش مقروء. |

## Tasks

| Row | Key | Current | Issue | Proposed |
|---|---|---|---|---|
| 433 | confirmCancelTaskMsg | متأكد من إلغاء هذه المهمة؟ لا يمكن التراجع عن الإلغاء. | MSA هذه / لا يمكن | متأكد من إلغاء هالمهمة؟ ما في تراجع عن الإلغاء. |

## Approvals

| Row | Key | Current | Issue | Proposed |
|---|---|---|---|---|
| 443 | approvalBulkConfirmMsg | سيتم تطبيق قرارك على كل الطلبات المحددة. هل تريد المتابعة؟ | MSA سيتم / هل تريد | قرارك رح ينطبّق على كل الطلبات المحددة. بدك تكمل؟ |

## Devices

| Row | Key | Current | Issue | Proposed |
|---|---|---|---|---|
| 103 | deviceCommandApproveMsg | إرسال هذا الأمر إلى الجهاز؟ سيتم تنفيذه على الهاتف. | MSA سيتم | نبعت هالأمر للجهاز؟ رح ينفّذ على الهاتف. |
| 104 | deviceCommandRejectMsg | رفض هذا الأمر؟ لن يصل إلى الجهاز أبدًا. | MSA لن + أبدًا tanwin | ترفض هالأمر؟ ما رح يوصل للجهاز أبدًا. |
| 112 | confirmRevokeDeviceMsg | سيتوقف هذا الجهاز عن استلام الأوامر فورا. هل تريد المتابعة؟ | MSA سيتوقف / هل تريد، فورا tanwin | هالجهاز رح يتوقف عن استلام الأوامر فورًا. بدك تكمل؟ |

## Integrations

| Row | Key | Current | Issue | Proposed |
|---|---|---|---|---|
| 202 | confirmDisconnectIntegrationMsg | هل أنت متأكد من قطع هذا التكامل؟ سيتوقف عن العمل فورًا. | MSA سيتوقف، فورًا tanwin | متأكد من قطع هالتكامل؟ رح يتوقف عن الشغل فورًا. |

## Profile & subscriber

| Row | Key | Current | Issue | Proposed |
|---|---|---|---|---|
| 213 | notifPrefsHint | اختر أنواع الإشعارات التي تريد استلامها. | MSA التي تريد استلامها | اختار أنواع الإشعارات اللي بدك توصلك. |
| 247 | subProfileMfaOff | التحقق بخطوتين غير مفعّل | MSA غير | التحقق بخطوتين مش مفعّل |
| 258 | subExportHonestScope | يُجمَّع التصدير في المتصفح من البيانات التي يمكنك الاطلاع عليها أصلًا؛ لا توجد حاليًا عملية تصدير خلفية منفصلة. | heavy MSA (يُجمَّع / أصلًا / حاليًا) | التصدير بينجم بمتصفحك من بيانات بتشوفها أصلًا؛ لسا ما في تصدير منفصل من السيرفر. |

## Invites (admin)

| Row | Key | Current | Issue | Proposed |
|---|---|---|---|---|
| 42 | emptyInvites | ما في دعوات حاليًا. | mixed tone (ما في + حاليًا) | ما في دعوات هلق. |
| 384 | confirmRevokeInviteMsg | هل أنت متأكد من إلغاء رمز الدعوة هذا؟ لن يتمكن أحد من استخدامه بعد الآن. | MSA لن يتمكن / بعد الآن | متأكد من إلغاء رمز الدعوة؟ ما حدا رح يقدر يستعمله بعد هلق. |

## Attachments

| Row | Key | Current | Issue | Proposed |
|---|---|---|---|---|
| 503 | attachmentUnsupported | هذا النوع من الملفات غير مدعوم | MSA هذا / غير | هالنوع من الملفات مش مدعوم |

## Skill foundry

| Row | Key | Current | Issue | Proposed |
|---|---|---|---|---|
| 454 | sfDroppedTools | أُزيلت أدوات غير مسموحة: {tools} | MSA أُزيلت / غير | انشالت أدوات مش مسموحة: {tools} |
| 527 | sfStep1 | ١. صف المهارة | Arabic-Indic digit | 1. صف المهارة |
| 528 | sfStep2 | ٢. راجع ملف التعريف (manifest) | Arabic-Indic digit | 2. راجع ملف التعريف (manifest) |
| 529 | sfStep3 | ٣. تشغيل تجريبي واختبار ونشر | Arabic-Indic digit | 3. تشغيل تجريبي واختبار ونشر |
| 545 | sfTested | نجح الاختبار. يمكنك النشر الآن. | MSA يمكنك / الآن | نجح الاختبار. فيك تنشر هلق. |
| 547 | sfRolledBack | تمت استعادة الإصدار {from}. وهو الآن فعّال كإصدار {n}. | MSA تمت / الآن | رجّعنا الإصدار {from}. وهو هلق الفعّال كإصدار {n}. |
| 549 | sfPlanOk | سيعمل | MSA س-future | رح يشتغل |
| 553 | sfAdapterOff | تشغيل المهارات معطّل على هذا الخادم، لذا سيُرفض التشغيل الفعلي حاليًا. | MSA سيُرفض / حاليًا | تشغيل المهارات معطّل عهالسيرفر، فالتشغيل الفعلي رح ينرفض هلق. |
| 555 | sfStepUnknown | أداة غير معروفة | MSA غير | أداة مش معروفة |
| 558 | sfEgressDenied | الوصول إلى {host} غير مدرج في قائمة الوصول الشبكي المسموح. | MSA غير مدرج | الوصول لـ{host} مش موجود بقائمة الشبكة المسموحة. |

## Flagged but correct as-is (27 rows, no action)

Latin tokens that should stay Latin on purpose:
- MITRE (proper noun): 283, 284, 315, 316, 379, 380
- Keyboard keys Enter / Shift+Enter: 477
- File/format names: Markdown 483; TXT, MD, CSV, PDF, DOCX 514; JSON 577; key names
  permissions / allowed_tools / {items} placeholders 578-581, 582, 584-591 (sfErr* family)
- Environment names production/staging: 135
- URL parameter ?qa={mode}: 65
- Action-name example auth.login: 348
- {status} placeholder: 341

## Notes for whoever applies the edits

- sfStep1-3: the digit fix also has an RTL display angle - "1." at the start of an RTL
  line renders on the right; that is what the EN layout does too, so no markup change.
- If the owner rejects the Levantine direction on any row, keep the current MSA: it is
  grammatically fine, just inconsistent with the app's voice.
