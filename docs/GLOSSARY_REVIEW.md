# Glossary Arabic review / مراجعة عربية المسرد

Cross-check of `GLOSSARY_AR_EN.md` Arabic terms against the UI strings in
`apps/web/src/i18n/translations.ts` and the pending-review list `AR_REVIEW.md` (2026-12-05).

- **exact** = the term is a UI string verbatim (key named).
- **part** = the term appears inside longer UI strings only (not standalone).
- **docs-only** = not in the UI dictionary; used in docs only.
- **the owner** = the matching key is in AR_REVIEW.md awaiting the owner's OK, so the wording may still change.
- **resolved 2026-12-05 (muse/glossary-consistency)** = one Arabic form per term fixed in the glossary and, where the UI differed, in `translations.ts`. "Awaiting the owner" still stands for wording approval; this patch does not claim owner approval.

| English term | العربية | Match | Key(s) | Awaiting the owner |
|---|---|---|---|---|
| Workspace / tenant | مساحة العمل | exact | deviceWorkspaceSlug | yes |
| Project | مشروع | part |  |  |
| Conversation | محادثة | exact | taskTypeConversation | yes |
| Memory item | عنصر ذاكرة | part | subMemoryEmpty |  |
| Pin | تثبيت | exact | memoryPin | yes |
| Install (PWA) | تثبيت التطبيق | exact | pwaInstallButton | yes |
| Expiry | تاريخ الانتهاء | exact | memoryExpiryButton |  |
| Candidate (pending review) | بانتظار المراجعة | exact | memoryCandidatesCount |  |
| Document | مستند | exact | sourceDoc, attachmentDoc | yes |
| Knowledge (section) | المعرفة | exact | navGroupKnowledge |  |
| Task | مهمة | part |  |  |
| Approval | موافقة | exact | approve |  |
| Agent | وكيل | part |  |  |
| Tool | أداة | part |  |  |
| Skill | مهارة | part |  |  |
| Budget | ميزانية | exact | subExportSection_budget |  |
| Audit log | سجل التدقيق | part | auditExplorer, emptyAudit |  |
| SOC | الأمن الدفاعي | part | socTitle |  |
| Device pairing | اقتران جهاز | part | devicePairCode |  |
| Invite code | رمز الدعوة | part |  |  |
| Cold start | بدء بارد | docs-only |  |  |
| Soon badge | قريبًا | exact | soonBadge |  |
| Remember button | تذكّر | exact | w8CaptureButton |  |
| Command palette | قائمة الأوامر | exact | w8PaletteOpen |  |
| RLS | عزل الصفوف | docs-only |  |  |
| Gate | البوابة | docs-only |  |  |
| Smoke test | اختبار الدخان | docs-only |  |  |
| APK | ملف التطبيق | docs-only |  |  |

## Resolved 2026-12-05 — muse/glossary-consistency

- **Document vs Knowledge (split, was one row with two Arabic forms):** Document = مستند (`sourceDoc`, `attachmentDoc`, and every `مستندات` UI string); Knowledge = المعرفة (`navGroupKnowledge` only). The UI already used them distinctly; the glossary conflated them. Same split applied in `GLOSSARY_AR_EN.md`.
- **Pin vs Install (collision, both were تثبيت):** Pin stays تثبيت (`memoryPin`, `pinConv`); Install (PWA) is now تثبيت التطبيق (`pwaInstallButton`, matching `pwaInstallTitle` "ثبّت تطبيق A30…"). `pwaInstallButton` removed from the Pin row; new Install row added.
- **Unpin (two forms):** `unpinConv` was "فك التثبيت" while `memoryUnpin` is "إلغاء التثبيت" — now both إلغاء التثبيت.
- **Pinned (spelling):** `pinnedConv` was "مثبتة" (no shadda) while `memoryPinnedBadge` is "مثبّتة" — now both مثبّتة.
- **Memory extraction (two forms):** `purposeMemoryExtraction` was "استخراج ذاكرة" while `taskTypeMemoryExtraction` is "استخراج الذاكرة" — now both استخراج الذاكرة (test pins only that `taskTypeMemoryExtraction` contains استخراج).
- **Budget (part → exact):** standalone ميزانية found at `subExportSection_budget`.
- **Command palette (part → exact):** قائمة الأوامر found in `w8PaletteOpen`.
- **Audit log (exact → part, key corrected):** `navAudit` was not found in the fetched `translations.ts` ar section; the term appears inside longer strings only (`auditExplorer` "مستكشف سجل التدقيق", `emptyAudit` "…بسجل التدقيق"). No wording change.
- **SOC:** glossary form الأمن الدفاعي kept. In the UI it only appears inflected (`socTitle` "مركز العمليات الأمنية الدفاعي (SOC)"); the team is فريق الأمن (`socActionNotifySoc`, pinned exactly by `arCopy.test.ts`, not changed). No wording change.
- **Device pairing / Memory item (docs-only → part):** the roots appear in the UI (`devicePairCode` "رمز اقتران"; `subMemoryEmpty` "عناصر ذاكرة"), but the bare glossary phrases اقتران جهاز / عنصر ذاكرة have no standalone UI key. No wording change; `enrollDevice` ("تسجيل جهاز") is a different action and was left alone.
- **Docs-only, no conflict found, kept as-is:** Cold start بدء بارد, RLS عزل الصفوف, Gate البوابة, Smoke test اختبار الدخان, APK ملف التطبيق. No UI string uses a rival form.
- **Already consistent, verified in the UI, no change:** Workspace مساحة العمل, Project مشروع, Conversation محادثة, Expiry تاريخ الانتهاء, Candidate بانتظار المراجعة, Task مهمة, Approval موافقة, Agent وكيل, Tool أداة, Skill مهارة, Invite code رمز الدعوة (رموز reserved for codes; LLM tokens are التوكنات everywhere), Soon badge قريبًا, Remember button تذكّر.
- **Title typo fixed:** "المصرد" → "المسرد".

## Left open

- **"Awaiting the owner" column unchanged.** The owner has not OK'd these wordings in this task; this patch fixes one-form-per-term consistency only and does not claim owner approval. Note `pwaInstallButton`, `unpinConv`, `pinnedConv` and `purposeMemoryExtraction` are all owner-pending keys (AR_REVIEW / Wave 6 placeholders) whose wording changed here — they still need the owner's OK.
- **SOC team vs SOC centre:** فريق الأمن (team) vs الأمن الدفاعي (centre) is kept as two sub-concepts because `arCopy.test.ts` pins `socActionNotifySoc` to "تنبيه فريق الأمن"; changing it would break the test. If the owner wants one form for both, that needs a test change first.
- **تسجيل shared by three concepts** (register `register`, voice record `voiceRecord` "تسجيل صوتي", enroll device `enrollDevice` "تسجيل جهاز") was observed but not changed — out of glossary scope and owner-pending; compounds differ, bare word collides.
