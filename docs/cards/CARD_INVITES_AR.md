# بطاقة: الدعوات

## وين

- بطاقة "رموز الدعوة" بشاشة "الأجهزة والتكاملات" (المصدر: `apps/web/src/screens/KnowledgeAndGovernanceScreens.tsx`).

## مين بيقدر يعمل دعوة

- حساب مالك المنصة بس (المصدر: `apps/web/src/i18n/translations.ts` — `inviteOwnerOnly`؛ `apps/api/app/main.py` — `require_tier("super_admin")` + قائمة المالك المسموحة).

## إنشاء رمز

- اكتب ملاحظة (لمين الرمز) وعدد الاستخدامات، واضغط إنشاء (المصدر: `apps/web/src/screens/KnowledgeAndGovernanceScreens.tsx`).
- عدد الاستخدامات: من 1 لـ 100، والافتراضي 1 (المصدر: `packages/contracts/contracts/__init__.py` — `InviteCreateRequest`؛ نفس ملف الشاشة).
- الرمز عشوائي وبيظهر مرة واحدة بس: "الرمز يظهر مرة واحدة فقط - انسخه الآن" (المصدر: `apps/web/src/i18n/translations.ts` — `inviteCodeShownOnce`؛ `apps/api/app/main.py`).
- مع الرمز بيظهر رابط دعوة جاهز للمشاركة: `/?invite=<الرمز>` (المصدر: `apps/web/src/screens/KnowledgeAndGovernanceScreens.tsx`).
- الرمز نفسه ما بينحفظ؛ بينحفظ بس بصمته (hash) (المصدر: `apps/api/app/main.py`).
- الدعوة بتعطي مستوى `chat_user` افتراضيًا، أو `subscriber`؛ ما في دعوة بتعطي `super_admin` (المصدر: `packages/contracts/contracts/__init__.py`).

## الانتهاء

- من الواجهة ما في حقل لمدة الصلاحية: الرموز يلي بتنعمل من الواجهة ما إلها تاريخ انتهاء (المصدر: `apps/web/src/screens/KnowledgeAndGovernanceScreens.tsx` — النموذج بيبعت `max_uses` و`note` بس؛ `apps/api/app/main.py` — `expires_at` بيضل فارغ إذا ما انبعت `expires_in_hours`).
- عبر الـ API فيك تحط انتهاء من 1 ساعة لـ 8760 ساعة (سنة) (المصدر: `packages/contracts/contracts/__init__.py`).

## الحالات

- فعّال، ومنتهي الصلاحية، ومستنفد (خلصت استخداماته)، وملغى (المصدر: `apps/api/app/main.py` — `list_invites`؛ `apps/web/src/i18n/translations.ts`).
- القائمة بتعرض آخر 100 رمز، الأجدد أول (المصدر: `apps/api/app/main.py`).

## الإلغاء

- زر "إلغاء" جنب كل رمز، مع تأكيد: "متأكد من إلغاء رمز الدعوة؟ ما حدا رح يقدر يستعمله بعد هلق." (المصدر: `apps/web/src/i18n/translations.ts` — `confirmRevokeInviteMsg`).
- الإلغاء نهائي من جهة الاستعمال، وإعادة الإلغاء ما بتعمل شي زيادة (المصدر: `apps/api/app/main.py` — `revoke_invite`).

## استعمال الرمز

- يلي بيستلم الرمز بيدخله عند التسجيل بحقل "رمز الدعوة (إن وُجد)" (المصدر: `apps/web/src/i18n/translations.ts` — `authInviteCode`).
