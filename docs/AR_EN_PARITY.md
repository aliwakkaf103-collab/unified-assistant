# AR ↔ EN Meaning Parity — 60 Most-Visible Keys

- Branch: `muse/en-ar-meaning-parity` (batch 3, task 28)
- Date: 2026-12-05
- Source: live `apps/web/src/i18n/translations.ts` (main, commit `8410fbe2`), fetched
  2026-12-05 via raw.githubusercontent.com (HTTP 200, 98,994 bytes, 1,972 lines).
- Scope: the 60 most-visible keys — all 24 `nav*` keys, 14 `auth*` keys,
  8 chat keys, 7 task keys, 7 memory keys (listed in full below).
- Method: EN treated as source of truth; each AR value checked for same
  meaning, same scope (no added/dropped concept), and one-AR-term-per-concept
  against the rest of the file and `apps/web/src/i18n/arCopy.test.ts`
  (read first, before any wording change).

## Headline result

- Key-set parity: **968 ar keys / 968 en keys, identical sets** (no missing or
  extra keys on either side).
- Tanwin check: **zero `اً` violations in all 968 ar values** (tanwin-then-alef
  `ًا` rule holds file-wide).
- Of the 60 checked: **58 pass, 2 clear mistranslations fixed** in this patch
  (see "Fixed"). 3 further keys carry notes but were deliberately not changed
  (see "Notes — no change").

> Lead note (2026-12-05): the two label changes below were NOT applied. `navBudgets` and `navKnowledge` text is used by `tools/android-smoke/smoke.mjs`, the in-app guide (`apps/web/src/guide/appGuideAr.json`) and several docs, so a rename needs one coordinated change. Kept as a candidate for the owner to decide.

## Fixed (2) — patched in `translations.ts`

| Key | EN | AR before | AR after | Why |
|---|---|---|---|---|
| `navBudgets` | Budgets & Usage | الميزانيات والتكلفة | **الميزانيات والاستخدام** | التكلفة = "cost", not "usage". التكلفة is already the reserved term for cost (`budgetCost`, `usageColCost`, per `arCopy.test.ts`); "Usage" is الاستخدام elsewhere in this file (`subExportSection_usage`: سجل الاستخدام; `budgetOverview`: نظرة على الميزانية والاستخدام). |
| `navKnowledge` | Documents & Search | المستندات والمعرفة | **المستندات والبحث** | المعرفة = "knowledge", not "search" — and المعرفة is already the term for "Knowledge" (`navGroupKnowledge`), so the old value made two EN concepts share one AR term. البحث is the established term for search (`search`: بحث; `clearSearch`: مسح البحث). |

## Notes — no change (3)

- `navAgents` — EN "Specialized Agents" vs AR "الوكلاء" (drops "Specialized").
  Intentional, test-guarded: `arCopy.test.ts` asserts `ar.navAgents` is exactly
  "الوكلاء". Left alone.
- `navAria` — EN "Primary navigation" (aria-label) vs AR "القائمة الجانبية"
  ("the side menu"). AR names the element rather than translating the landmark
  description; both identify the same nav. A localization choice, not a wrong
  meaning. Left alone; lead may prefer "التنقل الرئيسي" if literal parity is
  wanted for this aria-label.
- `navProjects` — EN "Projects" vs AR "إدارة المشاريع" ("project management").
  AR adds a concept (إدارة) not present in EN. Minor over-specification, not a
  mistranslation; left alone because the page may in fact be the project
  management area. Lead to confirm against the UI; exact parity would be
  "المشاريع".

## Full 60-key table

Verdict: ✓ = meaning parity confirmed. FIXED = patched (see above).
NOTE = see "Notes — no change".

### Nav (24)

| Key | EN | AR | Verdict |
|---|---|---|---|
| `navAccount` | Account Settings | إعدادات الحساب | ✓ |
| `navAdmin` | Devices & Integrations | الأجهزة والتكاملات | ✓ |
| `navAgents` | Specialized Agents | الوكلاء | NOTE |
| `navAria` | Primary navigation | القائمة الجانبية | NOTE |
| `navAudit` | Audit Logs | سجل التدقيق | ✓ |
| `navBudgets` | Budgets & Usage | الميزانيات والتكلفة → الميزانيات والاستخدام | FIXED |
| `navChatHistory` | Chat history | سجل المحادثات | ✓ |
| `navConversations` | Conversations | المحادثات | ✓ |
| `navDashboard` | Dashboard | لوحة المعلومات | ✓ |
| `navGroupKnowledge` | Knowledge | المعرفة | ✓ |
| `navGroupMain` | Main | الرئيسية | ✓ |
| `navGroupSystem` | System | النظام | ✓ |
| `navGroupWork` | Work | العمل | ✓ |
| `navGuide` | App usage guide | شرح استخدام التطبيق | ✓ |
| `navKnowledge` | Documents & Search | المستندات والمعرفة → المستندات والبحث | FIXED |
| `navMemory` | Long-Term Memory | الذاكرة طويلة الأمد | ✓ |
| `navMySpace` | My Space | مساحتي | ✓ |
| `navNotifications` | Notifications | الإشعارات | ✓ |
| `navPreferences` | Language & Theme | اللغة والمظهر | ✓ |
| `navProjects` | Projects | إدارة المشاريع | NOTE |
| `navSoc` | Defensive SOC | الأمن الدفاعي (SOC) | ✓ |
| `navSupport` | Help & support | المساعدة والدعم | ✓ |
| `navTasks` | Tasks & Planner | المهام والتخطيط | ✓ |
| `navToolsApprovals` | Tools & Approvals | الأدوات والموافقات | ✓ |

### Auth (14)

| Key | EN | AR | Verdict |
|---|---|---|---|
| `authLoginTitle` | Sign In | تسجيل الدخول | ✓ |
| `authRegisterTitle` | Create Account & Workspace | إنشاء حساب ومساحة عمل | ✓ |
| `authRegisterDone` | Account created. Sign in now. | تم إنشاء الحساب. سجّل دخولك هلّق. | ✓ |
| `authGoogleSignIn` | Sign in with Google | الدخول عبر Google | ✓ |
| `authGoogleSignUp` | Sign up with Google | إنشاء حساب عبر Google | ✓ |
| `authInviteCode` | Invite code (if you have one) | رمز الدعوة (إن وُجد) | ✓ |
| `authInviteCodeHint` | Enter the code you received | أدخل الرمز الذي وصلك | ✓ |
| `authEmailCode` | Verification code (6 digits) | رمز التحقق (6 أرقام) | ✓ |
| `authEmailCodeSent` | If the invite and email are valid, a code was sent to your inbox. Enter it here. | إذا كانت الدعوة والبريد صحيحين، وصلك رمز التحقق على بريدك. أدخله هنا. | ✓ |
| `authEmailCodeInvalid` | The verification code is wrong or expired. Request a new one. | رمز التحقق غير صحيح أو منتهي. اطلب رمزًا جديدًا. | ✓ |
| `authResetTitle` | Reset Password | استعادة كلمة المرور | ✓ |
| `authResetRequest` | Send Reset Link | إرسال رابط الاستعادة | ✓ |
| `authResetSent` | If the address is registered, a reset link valid for 30 minutes will be sent. | إذا كان البريد مسجلًا، فسيصلك رابط استعادة صالح لمدة 30 دقيقة. | ✓ |
| `authResetDone` | Your password has been updated. Sign in with your new password. | تم تحديث كلمة المرور. سجّل الدخول باستخدام كلمة المرور الجديدة. | ✓ |

### Chat (8)

| Key | EN | AR | Verdict |
|---|---|---|---|
| `promptPlaceholder` | Enter a natural-language request for the Planner... | اكتب أمرًا باللغة الطبيعية ليحلّله المخطّط... | ✓ |
| `send` | Send | إرسال | ✓ |
| `sendFailed` | Send failed | فشل الإرسال | ✓ |
| `senderYou` | You | أنت | ✓ |
| `messagePlaceholder` | Type your message... | اكتب رسالتك هنا... | ✓ |
| `messageActions` | Message actions | خيارات الرسالة | ✓ |
| `messageLog` | Message log | سجل الرسائل | ✓ |
| `searchInConv` | Search in conversation | بحث في المحادثة | ✓ |

### Tasks (7)

| Key | EN | AR | Verdict |
|---|---|---|---|
| `taskRetry` | Retry | إعادة المحاولة | ✓ |
| `taskToggleDetails` | Show task details | عرض تفاصيل المهمة | ✓ |
| `taskErrorGeneric` | The task hit an error. Try again. | صار خطأ بالمهمة. جرّب تعيد المحاولة. | ✓ |
| `taskNoResult` | No recorded result for this task yet. | لا توجد نتيجة مسجلة لهذه المهمة بعد. | ✓ |
| `taskTypeConversation` | Conversation | محادثة | ✓ |
| `taskTypeResearch` | Research | بحث | ✓ |
| `taskTypeMemoryExtraction` | Memory extraction | استخراج الذاكرة | ✓ |

### Memory (7)

| Key | EN | AR | Verdict |
|---|---|---|---|
| `memorySearchPlaceholder` | Search memories... | ابحث بالذاكرة... | ✓ |
| `memoryNoMatch` | No memory matches your search. | ما في ذاكرة بتطابق بحثك. | ✓ |
| `memoryPin` | Pin | تثبيت | ✓ |
| `memoryUnpin` | Unpin | إلغاء التثبيت | ✓ |
| `memoryEdit` | Edit | تعديل | ✓ |
| `memoryDecisionPromote` | Promote | ترقية | ✓ |
| `memoryDecisionReject` | Reject | رفض | ✓ |

## Observations outside the 60 (not patched)

- `signIn` is "دخول" while `authLoginTitle` is "تسجيل الدخول" — two AR terms
  for EN "Sign In" (title vs button). Both are understandable; if the lead
  wants strict one-term-per-concept, align them. Left alone: different UI
  spots, and neither is in the 60.
- `memoryPinnedBadge` ("مثبّتة") was checked at byte level: it is the correct
  feminine form, not corrupted text (an earlier console rendering made it
  look like it ended in replacement characters).
- No Latin-word leftovers in the 60 AR values other than the allowed brands
  `SOC` (`navSoc`) and `Google` (`authGoogleSignIn`, `authGoogleSignUp`).

## Open / for the lead

- Verify the two fixes against the live nav (do the Budgets and Knowledge
  sections match their EN labels?) and run the test suite — no build/test was
  run here (per task rules, the lead verifies).
- Decide on `navAria` ("القائمة الجانبية" vs literal "التنقل الرئيسي") and
  `navProjects` ("إدارة المشاريع" vs "المشاريع") if literal parity is wanted.
- The remaining 908 keys were not checked in this task; the key-set and
  tanwin checks above are file-wide, but meaning parity beyond these 60 is
  still open.
