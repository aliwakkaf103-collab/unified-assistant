# Copy rules

The rules the tests enforce on user-facing text in the web app. All copy
lives in `apps/web/src/i18n/translations.ts` (`TRANSLATIONS.ar` and
`TRANSLATIONS.en`, 969 keys each at base commit `a0ebc176`). Run the tests
with `npm test` in `apps/web` (runs `vitest run`; source:
`apps/web/package.json`, line 11).

## Parity rules

File: `apps/web/src/i18n/parity.test.ts`.

- Same keys in both languages. Test: "has the same keys in both languages".
  Every key in `ar` must exist in `en` and vice versa.
- No empty values. Test: "has no empty values". No value may be empty or
  only spaces, in either language.
- Same placeholders. Test: "uses the same {placeholders} in both languages".
  The sorted list of `{name}` placeholders must match exactly for each key.
  Example: `queueOfflineWaiting` uses `{n}` in both languages
  (`apps/web/src/i18n/translations.ts`, line 15).
- Western digits only. Test: "has no Eastern Arabic digits in ar values".
  Arabic values must not contain U+0660–U+0669 or U+06F0–U+06F9. Numbers in
  copy are written with Western digits (0-9).
- Voice labels exist. Test: "has the voice button labels added in 6218b53d".
  `voicePlayLabel` and `voicePauseLabel` must exist in both languages.

## Arabic spelling rules

File: `apps/web/src/i18n/arCopy.test.ts`.

- Tanwin goes before the alef. Test: "tanwin orthography is standardized on
  tanwin-then-alef (ًا) in every ar value". Write فورًا, never "اً". The test
  checks every Arabic value.
- No plain English leftovers in Arabic strings. Tests: "promptPlaceholder no
  longer names the Planner in Latin" (`promptPlaceholder` must contain
  المخطّط), "workspaceSlug drops the English word slug" (no Latin letters at
  all), "sfStep2 drops the English word manifest" (no Latin letters at all;
  the Arabic is "2. راجع ملف التعريف"), "sfErrDOCKER_SOCKET keeps only the
  Docker brand in Latin" (the word "socket" must not appear; after removing
  `Docker`, no Latin letters may remain). Brand and code identifiers such as
  `Docker` and `MITRE ATT&CK` are allowed to stay Latin.
- English strings keep their meaning. Test: "en strings for the same keys are
  unchanged in meaning" — for example `en.promptPlaceholder` still contains
  "Planner" and `en.sfStep2` still contains "manifest".
- One term per concept. Test: "uses one term per concept". Revoke
  authorization is تفويض everywhere, never اعتماد. LLM tokens are التوكنات
  (رموز is reserved for invite/verification codes). Memory extraction is
  استخراج. Filter is التصفية. Cost is التكلفة. Workspace is مساحة العمل.
- Gender agreement. Test: "gender agreement". Examples: `subAgentsEmpty` is
  "لا يوجد وكلاء بعد." (وكلاء is masculine), `skillRunsEmpty` contains
  "لا توجد تشغيلات" (تشغيلات is feminine plural), `inviteExpired` is
  "منتهي الصلاحية", `inviteActiveLabel` is "فعّال".
- Spelling. Test: "spelling". Examples: `statusBounced` is "مرتد" (participle,
  not the verb ارتد), `liveNow` contains "يتحدّث", `docStatusProcessing` is
  "قيد المعالجة", `confirmRevokeDeviceMsg` contains "فورًا".
- Second-pass wording. Test: "second-pass wording decisions". Exact values
  the test pins, for example `retryLoad` and `voiceRetry` are "إعادة المحاولة",
  `taskTokens` is "التوكنات", `navAgents` is "الوكلاء", `statusQueued` and
  `docStatusQueued` are "في قائمة الانتظار", `healthWorker` is "منفّذ المهام".

## Status labels

File: `apps/web/src/i18n/statusLabelCoverage.test.ts`.

- Every status the API can store must have a translated label. Test:
  "statusLabel covers every status the API can store" (runs once per language,
  `ar` and `en`). The list has 35 statuses, from `active` to `blocked`
  (source: the `API_STATUSES` array in that file). For Arabic, each label must
  contain an Arabic character. Test: "unknown values still pass through" —
  an unknown status is shown as-is instead of failing.

## Offline queue copy

File: `apps/web/src/components/OfflineQueueCopy.test.ts`.

- The failed-send notice must not claim the connection came back. Test: "does
  not claim the connection came back". `queueBackOnline` must contain
  "ما انرسلت" in Arabic and "not sent" in English, and must not contain
  "رجع الاتصال" or "connection is back". The reason is in the file's comment:
  a plain 500 error while online showed "connection is back", which was untrue.
- Test: "is shown for online + waiting" — the online-and-waiting state maps to
  the `queueBackOnline` key.

## Language loading

File: `apps/web/src/i18n/langSplit.test.tsx`.

- "both dictionaries load on demand and have identical keys".
- "the virtual per-language modules equal the blocks of translations.ts".
- "shows Arabic RTL by default, then switches to English LTR and back".
- "starts in English when English is saved".
- "waits for a missing dictionary instead of rendering raw keys" — the UI must
  wait rather than show a raw key name.
- "crash/404 static copy matches the full dictionaries".
- "App does not import the combined table as a value".

## Changing a rule

A rule is changed by changing its test, not by editing copy to dodge it. If a
rule seems wrong for a new string, agree the change with the lead first; a
test edited silently hides the disagreement.
