# الأسئلة الشائعة: الأجهزة

> وضع اليوم: الاقتران من الموقع شغال، أما لوحة أوامر الجهاز على الموقع فمطفأة — بتظهر بشارة «قريبًا» وكل أزرارها معطلة. ما فيك تبعت أمرًا من الموقع اليوم.

## لوحة أوامر الجهاز مطفأة؟ يعني شو؟

إيه، مطفأة. اللوحة موجودة بصفحة الأجهزة، بس كل شي فيها معطل: اختيار الجهاز، واختيار نوع الأمر، وزر الإرسال، وزرا الموافقة والرفض. السبب المعلن بالكود: جهة الخادم مختبرة، أما جهة الهاتف فلم تُختبر بعد.

المصدر: `apps/web/src/featureAvailability.ts` (`FEATURE_SOON.deviceCommands: true`)، و`apps/web/src/screens/KnowledgeAndGovernanceScreens.tsx:767` بتمرر `soon={FEATURE_SOON.deviceCommands}` للوحة، و`apps/web/src/screens/DeviceCommandsPanel.tsx` بتعطل كل الأزرار لما `soon` يكون `true`. و`docs/release/V0_1_KNOWN_LIMITS.md` بيحط «لوحة أوامر الجهاز» بين المزايا اللي عليها شارة «قريبًا» وما بتشتغل بعد.

## كيف بقترن هاتفي؟

1. من صفحة الأجهزة بالموقع، اضغط «رمز اقتران» جنب الجهاز.
2. بيطلع رمز من 8 أحرف بصيغة XXXX-XXXX، بيظهر مرةً وحدة، صالح 10 دقائق فقط، وبيستعمل مرةً وحدة. إذا طلبت رمزًا جديدًا، القديم بيبطل يشتغل. مع الرمز بيظهر معرّف مساحة العمل.
3. من تطبيق أندرويد، روح على «الإعدادات والتحكم بالهاتف» ودخّل معرّف مساحة العمل والرمز، واضغط «اقتران».
4. إذا الرمز غلط أو منتهي أو مستعمل، بيطلع «الرمز غير صالح أو منتهي».

المصدر: `create_pairing_code` و`pair_device` في `apps/api/app/device_pairing.py` (`CODE_TTL_SECONDS = 600`)، و`apps/web/src/devices/DevicePairing.tsx`، و`docs/android-phone-control.md`.

## شو بيصير بعد الاقتران؟

الهاتف بياخد توكن خاص فيه، بينحفظ مشفّر بالهاتف وما بينعرض أبدًا. التوكن بيشتغل بس لمساري أوامر الجهاز (`GET /api/v1/device/commands` و`POST /api/v1/device/commands/{id}/result`)، وما بيفتح أي شي تاني بالمنصة.

المصدر: `pair_device` و`get_device_context` في `apps/api/app/device_pairing.py`.

## كيف بعرف إذا الهاتف مقترن؟

جنب كل جهاز بيظهر «مقترن» أو «مو مقترن»، وآخر مرة استُعمل فيها التوكن.

المصدر: `pairing_status` في `apps/api/app/device_pairing.py` و`usePairingStatus` في `apps/web/src/devices/DevicePairing.tsx`.

## كيف بلغي الاقتران؟

من الموقع اضغط «إلغاء» جنب الجهاز وأكّد. الإلغاء بيقتُل التوكن فورًا، وبيلغي الأوامر المعلقة، وبيلغي رموز الاقتران اللي ما استُعملت. الجهاز الملغي لازم يتسجّل من جديد إذا بدك ترجعه.

المصدر: `revoke_device` في `apps/api/app/device_pairing.py`.

## شو الأوامر اللي بيشتغلها الهاتف اليوم؟

الخادم بيسمح بـ 17 نوع أمر فقط (`COMMAND_ALLOWLIST` في `apps/api/app/device_command_policy.py`)، وأي نوع تاني بينرفض قبل ما ينحط بالقائمة (`queue_command` بيرجع 400 `COMMAND_NOT_ALLOWED`). بس الهاتف نفسه بينفذ 7 أنواع فقط:

- `device.open_app` — فتح تطبيق مثبّت حسب اسم حزمته
- `device.notify` — إظهار إشعار على الهاتف (العنوان حتى 80 حرفًا، والنص حتى 300 حرف)
- `device.torch` — تشغيل الكشاف أو إطفاؤه
- `device.vibrate` — اهتزاز حتى ثانيتين كحد أقصى
- `device.clipboard_set` — وضع نص بالحافظة حتى 300 حرف
- `device.open_url` — فتح رابط `https` فقط، حتى 2000 حرف
- `device.ring` — رنين للعثور على الهاتف، حتى 20 ثانية

باقي الأنواع المسموحة بالخادم (`device.ping` و`device.sync` و`device.locate` و`notifications.read`، والرسائل والمكالمات والمدفوعات) بتنحط بالقائمة، بس الهاتف بيرفضها وبيرد `failed` مع `refused:not_supported_on_device` — ما بتتنفذ أبدًا.

المصدر: `docs/android-phone-control.md` و`queue_command` في `apps/api/app/device_pairing.py`.

## الأوامر الحساسة لازم موافقة؟

إيه. أوامر الرسائل والمكالمات والمدفوعات (`messages.*` و`calls.*` و`payments.*`) ما بتوصل للهاتف إلا بعد موافقة صريحة من واجهة الويب (`command_requires_approval` و`decide_command` في `apps/api/app/device_command_policy.py`). بس زرّا الموافقة والرفض موجودان بلوحة الأوامر المطفأة، فاليوم هالأوامر بتضل بانتظار الموافقة وما بتوصل للهاتف.

## الهاتف كيف بيستلم الأوامر؟

خدمة بالمقدمة بتسأل الخادم كل 15 ثانية (`GET device/commands` مع التوكن). إذا صار خطأ، بتنتظر 30 ثانية، بعدين 60، وهيك حتى 5 دقائق. إذا رجع الخادم 401، التوكن بينمسح والخدمة بتوقف. بعد التنفيذ، الهاتف بيرد بالنتيجة (`POST device/commands/{id}/result` مع `done` أو `failed` فقط).

المصدر: `docs/android-phone-control.md` (`DevicePoller.kt`) و`device_poll_commands` و`device_command_result` في `apps/api/app/device_pairing.py`.

## هل التحكم بالهاتف مختبر على هاتف حقيقي؟

لا. التطبيق بيشتغل وبيفتح على محاكي Pixel 5، والموقع بيظهر جواته، بس الاقتران والأوامر ما انفحصت على جهاز بعد.

المصدر: `docs/android-phone-control.md` و`docs/release/V0_1_KNOWN_LIMITS.md` («الخادم مختبر، أما جهة الهاتف فلم تُختبر»).

## حدود لازم تعرفها

- 50 أمرًا معلقًا كحد أقصى لكل جهاز (`MAX_PENDING_COMMANDS` في `device_pairing.py`).
- حجم بيانات الأمر 4 كيلوبايت كحد أقصى.
- مهلة الأمر الافتراضية 120 ثانية، والأقصى ساعة (3600 ثانية). الأمر اللي ما استلمه الهاتف قبل انتهاء المهلة بيصير «منتهي الصلاحية». الأمر بانتظار الموافقة ما بينتهي بمهلة الانتظار؛ الموافقة بتعيد تشغيل مهلة الاستلام من جديد (`DEFAULT_TIMEOUT_SECONDS = 120` و`MAX_TIMEOUT_SECONDS = 3600` في `device_command_policy.py`).
- محاولات الاقتران محدودة: 10 محاولات من نفس العنوان، وبعدها لازم تستنى (`pair_device` في `device_pairing.py`).

## ملاحظات المراجعة (2026-12-05)

- كل الحقائق من الكود الحي على `main` (رأس `8e3e5e4c94d3e37ae9bada51e2bb41c3cce29d25`): `apps/api/app/device_pairing.py` و`apps/api/app/device_command_policy.py` و`apps/web/src/devices/DevicePairing.tsx` و`apps/web/src/screens/DeviceCommandsPanel.tsx` و`apps/web/src/screens/KnowledgeAndGovernanceScreens.tsx:767` و`apps/web/src/featureAvailability.ts` و`docs/android-phone-control.md` و`docs/release/V0_1_KNOWN_LIMITS.md`.
- القائمة الكاملة للـ 17 نوع أمر موجودة كمان بصفحة `FAQ_PHONE_CONTROL_AR.md`؛ هالصفحة بتزيد عليها وضع لوحة الأوامر اليوم وحقيقة أن الهاتف بينفذ 7 أنواع فقط.
- ما انفحص شي على هاتف حقيقي بهالمهمة؛ مهمة توثيق فقط، بلا بناء أو اختبار.
