# بطاقة: شاشة الأجهزة

## تسجيل جهاز

- من شاشة "الأجهزة والتكاملات": اكتب اسم الجهاز والطراز واضغط "إنشاء" (المصدر: `apps/web/src/screens/KnowledgeAndGovernanceScreens.tsx`).
- التسجيل بيبعت `platform: "android"` و`os_version: "11"` (المصدر: نفس الملف).

## الاقتران

- زر "رمز اقتران" بيولّد رمز لمرة واحدة بيظهر مرة واحدة وبس، وصالح 10 دقائق (المصدر: `apps/web/src/devices/DevicePairing.tsx`؛ `apps/api/app/device_pairing.py` — `CODE_TTL_SECONDS = 600`؛ `apps/web/src/i18n/translations.ts` — `devicePairCodeShownOnce`).
- مع الرمز بيظهر اسم مساحة العمل وتاريخ انتهاء الرمز (المصدر: `apps/web/src/devices/DevicePairing.tsx`).
- رمز جديد بيلغي أي رمز قديم ما انستعمل لسا (المصدر: `apps/api/app/device_pairing.py`).
- الهاتف بيستبدل الرمز برمز جهاز خاص بالأوامر بس (`POST /devices/pair`) (المصدر: نفس الملف).

## إلغاء جهاز

- زر "إلغاء الجهاز" بيطلب تأكيد قبل الإلغاء (المصدر: `apps/web/src/devices/DevicePairing.tsx`؛ `apps/web/src/i18n/translations.ts` — `confirmRevokeDeviceMsg`).
- الجهاز الملغى بيبين "الجهاز ملغى" وما عاد بيقبل أوامر (المصدر: `apps/web/src/i18n/translations.ts` — `deviceRevoked`؛ `apps/api/app/device_pairing.py`).

## الأوامر المسموحة: 17 نوع

(المصدر: `apps/api/app/device_command_policy.py` — `COMMAND_ALLOWLIST`)

- منخفضة الخطورة: ping، وsync، وlocate، وopen_app، وnotify، وtorch، وvibrate، وclipboard_set، وopen_url، وring.
- متوسطة: notifications.read — قراءة الإشعارات الظاهرة على الهاتف.
- حساسة، وبتحتاج موافقة صريحة من الواجهة قبل ما توصل للهاتف: messages.read، وmessages.send، وcalls.place، وcalls.end، وpayments.initiate، وpayments.status.
- أي شي بيمس الرسائل أو المكالمات أو المدفوعات بيحتاج موافقة دايمًا (المصدر: نفس الملف — `command_requires_approval`).

## حدود الأوامر

- الاهتزاز لحد 2000 ميلي ثانية؛ الحافظة لحد 300 حرف؛ الرابط لازم https ولحد 2000 حرف؛ الرنين لحد 20 ثانية والافتراضي 20 ثانية (المصدر: `apps/api/app/device_command_policy.py`).
- المهلة الافتراضية لاستلام الأمر 120 ثانية، والأقصى 3600 ثانية؛ الأوامر يلي ما استلمها الجهاز بتصير "منتهية" (المصدر: نفس الملف — `DEFAULT_TIMEOUT_SECONDS`، `MAX_TIMEOUT_SECONDS`، `expire_due_commands`).

## تنبيه مهم: لوحة الأوامر من الموقع

- اللوحة شغّالة (اتجرّبت حيًّا على هاتف حقيقي 2026-12-07: إشعار، اهتزاز، حافظة، رنين، كشاف). فتح الرابط بدّو نسخة التطبيق الجديدة (المصدر: `apps/web/src/featureAvailability.ts` — `deviceCommands: false`).
- وحتى لو تفعلت اللوحة، الكود بيبعت حمولة فاضية (`payload: {}`) مع كل أمر، من دون أي حقول (المصدر: `apps/web/src/screens/DeviceCommandsPanel.tsx` — السطر 215: `body: JSON.stringify({ kind, payload: {} })`).
- مع الحمولة الفاضية، الخادم بيقبل الرنين بس من أوامر التحكم (المدة الافتراضية 20 ثانية)، وبيرفض open_app وnotify وtorch وvibrate وclipboard_set وopen_url بخطأ تحقق (422) لأن كل واحد منهم بيحتاج حقل بالحمولة (المصدر: `apps/api/app/device_command_policy.py` — `validate_command_payload`؛ `apps/api/app/device_pairing.py` — `queue_command`).
- ping وsync وlocate بيمرّوا من التحقق كمان لأنهم ما بيحتاجوا حقول بالحمولة، بس هم فحص اتصال وتزامن وتحديد موقع، مش أوامر تحكم بتغيّر شي على الهاتف.
- الأنواع الحساسة (رسائل، مكالمات، مدفوعات) بتنشأ بحالة "بانتظار الموافقة" وما بتوصل للهاتف قبل موافقة صريحة من الواجهة.
- الخلاصة: من الموقع اليوم، أمر التحكم الوحيد يلي ممكن ينبعت هو الرنين؛ باقي أوامر التحكم بتحتاج حقول حمولة اللوحة ما بتبعتها بعد — الحالة حسب `MASTER_PLAN_FULL_VERSION.md` §9: "not built".
- جهة الهاتف أصلًا ما بتستلم الأوامر يلي بالقائمة بعد (المصدر: `apps/web/src/featureAvailability.ts` — `deviceCommands: true`).

- أزرار سريعة فوق النموذج: كشاف تشغيل/إطفاء، رنين، اهتزاز، إشعار، نسخ نص، فتح واتساب، فتح موقع A30 (المصدر: `apps/web/src/screens/quickPhoneActions.ts`).
