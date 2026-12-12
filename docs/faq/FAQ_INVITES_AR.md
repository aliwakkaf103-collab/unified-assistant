# الأسئلة الشائعة: رموز الدعوة

هالصفحة بتشرح رموز الدعوة متل ما بتشتغل فعلًا اليوم: مين بيقدر يعملها، وكيف بتنعمل، وكيف بتستعملها للتسجيل.

## شو هو رمز الدعوة

- رمز الدعوة هو كلمة سر عشوائية بيولّدها النظام، بتفتح التسجيل لشخص مو موجود بريده بقائمة المالك المسموحة. (المصدر: `apps/api/app/main.py` — `create_invite`، `register_account`)
- التسجيل بالمنصة مقفل بشكل عام: إذا بريدك مو بالقائمة المسموحة، ما فيك تسجّل بدون رمز دعوة صحيح. (المصدر: `apps/api/app/main.py` — `register_account`)
- إذا بريدك موجود بالقائمة المسموحة، التسجيل مفتوح إلك وما بتحتاج رمز دعوة. (المصدر: `apps/api/app/main.py` — `register_account`؛ `apps/api/app/lockdown.py` — `email_allowed`)

## مين بيقدر يعمل رمز دعوة

- حساب مالك المنصة بس. الواجهة بتقلك: "أكواد الدعوة متاحة لحساب مالك المنصة فقط." (المصدر: `apps/web/src/i18n/translations.ts` — `inviteOwnerOnly`)
- تقنيًا، الإنشاء بيطلب صلاحية `super_admin` وكمان إنو البريد يكون بقائمة المالك المسموحة. (المصدر: `apps/api/app/main.py` — `create_invite`، `_require_owner_allowlist`)
- أي حساب تاني بيحاول يفتح قائمة الدعوات بيشوف رسالة المالك بس، وبياخد خطأ 403 من الخادم. (المصدر: `apps/web/src/screens/KnowledgeAndGovernanceScreens.tsx`؛ `apps/api/app/main.py` — `list_invites`)

## كيف بيعمل المالك رمز دعوة

- من شاشة "الأجهزة والتكاملات"، بطاقة "رموز الدعوة": بيكتب ملاحظة (لمين الرمز) وعدد الاستخدامات، وبيدوس إنشاء. (المصدر: `apps/web/src/screens/KnowledgeAndGovernanceScreens.tsx`)
- عدد الاستخدامات من 1 لـ 100، والافتراضي 1، يعني الرمز لشخص واحد إلا إذا غيّر المالك العدد. (المصدر: `packages/contracts/contracts/__init__.py` — `InviteCreateRequest`؛ `apps/web/src/screens/KnowledgeAndGovernanceScreens.tsx`)
- الرمز بيظهر مرة واحدة بس: "الرمز يظهر مرة واحدة فقط - انسخه الآن". إذا ما نسخته بهاللحظة، ما في طريقة تشوفو مرة تانية؛ لازم تعمل رمز جديد. (المصدر: `apps/web/src/i18n/translations.ts` — `inviteCodeShownOnce`؛ `apps/web/src/screens/KnowledgeAndGovernanceScreens.tsx`)
- مع الرمز بيظهر رابط دعوة جاهز للمشاركة: `/?invite=<الرمز>`. (المصدر: `apps/web/src/screens/KnowledgeAndGovernanceScreens.tsx`)
- الرمز نفسه ما بينحفظ بالداتابيس أبدًا؛ بينحفظ بس بصمته (hash)، فحتى المالك ما بيقدر يسترجع رمز قديم من النظام. (المصدر: `apps/api/app/main.py` — `create_invite`؛ `apps/api/app/security.py` — `hash_token`)

## شو المستوى يلي بيعطيه الرمز

- الدعوة بتعطي مستوى `chat_user` افتراضيًا، أو `subscriber` إذا اختار المالك هيك. ما في دعوة بتعطي `super_admin` أبدًا. (المصدر: `packages/contracts/contracts/__init__.py` — `InviteCreateRequest`)
- المستوى بينعطى لما يقبل الواحد الدعوة ويسجّل، وبيتسجّل بسجل التدقيق كمصدر `invite_accept`. (المصدر: `apps/api/app/main.py` — `register_account`)

## مدة الصلاحية

- من الواجهة ما في حقل لمدة الصلاحية: الرموز يلي بتنعمل من الواجهة ما إلها تاريخ انتهاء. (المصدر: `apps/web/src/screens/KnowledgeAndGovernanceScreens.tsx`)
- عبر الـ API فيك تحط انتهاء من 1 ساعة لـ 8760 ساعة (سنة كاملة). (المصدر: `packages/contracts/contracts/__init__.py` — `InviteCreateRequest`)
- الرمز المنتهي ما بيشتغل، حتى لو بعدو ما استُخدم ولا مرة. (المصدر: `apps/api/app/main.py` — `register_account`)

## حالات الرمز

- القائمة بتعرض آخر 100 رمز، الأجدد أول، وكل رمز إلو حالة: فعّال، منتهي الصلاحية، مستنفد (خلصت استخداماته)، أو ملغى. (المصدر: `apps/api/app/main.py` — `list_invites`؛ `apps/web/src/i18n/translations.ts` — `inviteActiveLabel`، `inviteExpired`، `inviteUsedUp`، `inviteRevoked`)
- الرمز بصير "مستنفد" لما يوصل عدد الاستخدامات للحد الأقصى. (المصدر: `apps/api/app/main.py` — `list_invites`)
- إذا ما في دعوات، القائمة بتعرض: "ما في دعوات هلق." (المصدر: `apps/web/src/i18n/translations.ts` — `emptyInvites`)

## إلغاء رمز

- جنب كل رمز في زر "إلغاء"، ومع تأكيد: "متأكد من إلغاء رمز الدعوة؟ ما حدا رح يقدر يستعمله بعد هلق." (المصدر: `apps/web/src/i18n/translations.ts` — `confirmRevokeInviteMsg`؛ `apps/web/src/screens/KnowledgeAndGovernanceScreens.tsx`)
- الإلغاء نهائي من جهة الاستعمال: الرمز الملغى ما بيشتغل أبدًا، حتى لو بعدو ما استُخدم. (المصدر: `apps/api/app/main.py` — `revoke_invite`)
- إذا انلغى رمز ملغى أصلًا، ما بيصير شي زيادة؛ العملية آمنة تتكرر. (المصدر: `apps/api/app/main.py` — `revoke_invite`)
- كل إنشاء وإلغاء لرمز بيتسجّل بسجل التدقيق. (المصدر: `apps/api/app/main.py` — `create_invite`، `revoke_invite`)

## كيف تستعمل رمز الدعوة للتسجيل

1. افتح صفحة التسجيل واكتب بريدك ورمز الدعوة بالحقل "رمز الدعوة (إن وُجد)". (المصدر: `apps/web/src/i18n/translations.ts` — `authInviteCode`، `authInviteCodeHint`)
2. اطلب رمز التحقق: النظام بيبعت رمز من 6 أرقام على بريدك، صالح 10 دقائق بس. (المصدر: `apps/api/app/main.py` — `request_registration_code`)
3. دخّل رمز التحقق مع باقي بيانات التسجيل. عندك 5 محاولات بس للرمز الواحد، وبعدها لازم تطلب رمز جديد. (المصدر: `apps/api/app/main.py` — `_consume_registration_code`)
4. إذا كان الرمز صحيح، التسجيل بيكمل وبينحسب استخدام واحد من الرمز. إذا وصل الرمز لحد الاستخدامات بنفس اللحظة يلي عم تسجّل فيها، التسجيل بينرفض برسالة "التسجيل مقفل مؤقتًا". (المصدر: `apps/api/app/main.py` — `register_account`)

## إذا الرمز ما اشتغل

- النظام ما بيقلك ليش الرمز ما انقبل: إذا الرمز غلط أو ملغى أو منتهي أو مستنفد، الرد دايمًا نفسو — "التسجيل مقفل مؤقتًا بسبب تحديثات." (المصدر: `apps/api/app/main.py` — `register_account`)
- إذا طلبت رمز تحقق برمز دعوة مو صحيح، ما بيوصلك أي رمز على البريد، والرد بيكون نفس الرد العام تبع القبول بدون ما يبيّن شي. (المصدر: `apps/api/app/main.py` — `request_registration_code`)
- إذا البريد مسجّل أصلًا، التسجيل بينرفض برسالة إنو البريد مسجّل. (المصدر: `apps/api/app/main.py` — `register_account`)
- بهالحالات، الحل الوحيد هو رمز جديد من المالك؛ ما في طريقة "إصلاح" رمز منتهي أو مستنفد أو ملغى. (المصدر: `apps/api/app/main.py` — `register_account`، `revoke_invite`)

## حدود الطلبات

- طلب رمز التحقق محدود: 10 طلبات من نفس عنوان الإنترنت (IP)، و5 طلبات لنفس البريد. إذا تعدّيت الحد، الرد بيضل نفس الرد العام بدون رمز. (المصدر: `apps/api/app/main.py` — `request_registration_code`)
