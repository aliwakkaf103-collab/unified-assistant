# Glossary / مسرد المصطلحات

Terms as they appear in the app and docs. Arabic labels are the UI strings in `apps/web/src/i18n/translations.ts`.

| English | العربية | Meaning |
|---|---|---|
| Workspace / tenant | مساحة العمل | One account's isolated data. Other users cannot see it. |
| Project | مشروع | A work area inside a workspace; chats, tasks, memory and documents belong to the active project. |
| Conversation | محادثة | A chat thread with the assistant. |
| Memory item | عنصر ذاكرة | A fact the assistant remembers about you. |
| Pin | تثبيت | A pinned memory item is always added to chat context (up to 10). |
| Install (PWA) | تثبيت التطبيق | Install the A30 app on the device (PWA install button). |
| Expiry | تاريخ الانتهاء | After this date a memory item never enters a reply. |
| Candidate (pending review) | بانتظار المراجعة | A memory item waiting for your approval. |
| Document | مستند | An uploaded file, indexed so search and answers can use it. |
| Knowledge (section) | المعرفة | The Knowledge section of the app (navigation group). |
| Task | مهمة | A unit of work an agent runs; actions with outside effects need approval. |
| Approval | موافقة | Your explicit yes or no before an outside action. |
| Agent | وكيل | A specialised worker (seven in the catalog). |
| Tool | أداة | A capability an agent can call; read-only or makes changes. |
| Skill | مهارة | A saved, reusable procedure. Execution is OFF in production. |
| Budget | ميزانية | Daily and monthly spend limits (USD). |
| Audit log | سجل التدقيق | Record of who did what and when. |
| SOC | الأمن الدفاعي | Defensive security centre for assets you are authorised to monitor. |
| Device pairing | اقتران جهاز | Linking a phone with a one-time code valid 10 minutes. |
| Invite code | رمز الدعوة | One-time-shown code that lets a new user register. Owner only. |
| Cold start | بدء بارد | The first request after the free server slept; up to 45 s. |
| Soon badge | قريبًا | Marker on a feature that is not working yet. |
| Remember button | تذكّر | Floating button that saves a sentence to memory. |
| Command palette | قائمة الأوامر | Ctrl+K quick navigation on desktop. |
| RLS | عزل الصفوف | Database rule that stops one tenant reading another's rows. |
| Gate | البوابة | The local check before any merge: tsc, vitest, pytest. |
| Smoke test | اختبار الدخان | Emulator run on production with a qa account. |
| APK | ملف التطبيق | The Android install file. The debug build is unsigned for distribution. |
| Waking hint | الخادم عم يصحى من النوم | The calm line shown after 6 s while the free server wakes from sleep (`wakingHint`). |
| Typing indicator | يكتب الآن… | The status line shown while the assistant writes a reply (`typingDots`). |
| Update | تحديث جديد | A newer app version is ready; reload to use it (`swUpdateReady`). |
