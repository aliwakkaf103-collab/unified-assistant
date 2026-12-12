# How to add a copy key

All user-facing text in the web app lives in one file, in two languages.
Source: `apps/web/src/i18n/translations.ts`.

## Where the text lives

- `TRANSLATIONS.ar` — Arabic strings (line 4 onwards).
- `TRANSLATIONS.en` — English strings.
- Both objects must have exactly the same keys. At base commit `a0ebc176` there are 969 keys in each language.
- The key type is `TranslationKey` (`apps/web/src/i18n/translations.ts`, line 1974): `keyof typeof TRANSLATIONS.ar`. A key that exists in only one language is a type error at the use site, not at the dictionary.
- The default language is Arabic. Source: `apps/web/src/i18n/dictionaries.ts`, `savedLang()` returns `"ar"` unless `localStorage` key `ai_pref_lang` is `"en"`.

## Steps to add a key

1. Pick a short camelCase key name that says what the string is, for example `budgetTokens`.
2. Add the Arabic value under `TRANSLATIONS.ar` in `apps/web/src/i18n/translations.ts`, next to related keys if there is an obvious group.
3. Add the English value with the same key under `TRANSLATIONS.en` in the same file.
4. If the string takes a value at run time, use a `{name}` placeholder, for example `{n}` in `queueOfflineWaiting` (`apps/web/src/i18n/translations.ts`, line 15). The placeholder name must be identical in both languages.
5. Use Western digits (0-9) in both languages. Eastern Arabic digits are rejected by the tests (see below).
6. Arabic spelling: tanwin goes before the alef, for example فورًا, never "اً". Source: `apps/web/src/i18n/arCopy.test.ts`, test "tanwin orthography is standardized on tanwin-then-alef (ًا) in every ar value".
7. Keep brand and code identifiers in Latin where the tests allow them (for example `Docker`); do not leave plain English words inside an Arabic string. Source: `apps/web/src/i18n/arCopy.test.ts`, tests "promptPlaceholder no longer names the Planner in Latin" and "sfStep2 drops the English word manifest".
8. Run the tests: `npm test` in `apps/web` (runs `vitest run`; source: `apps/web/package.json`, line 11). Both test files below must pass.

## The parity tests

File: `apps/web/src/i18n/parity.test.ts`.

- "has the same keys in both languages" — every key in `ar` must exist in `en` and vice versa. A new key added to only one language fails here.
- "has no empty values" — no value may be empty or only spaces, in either language.
- "uses the same {placeholders} in both languages" — the sorted list of `{name}` placeholders must match exactly for each key.
- "has no Eastern Arabic digits in ar values" — Arabic values must not contain U+0660–U+0669 or U+06F0–U+06F9.
- "has the voice button labels added in 6218b53d" — `voicePlayLabel` and `voicePauseLabel` must exist in both languages.

## The Arabic copy tests

File: `apps/web/src/i18n/arCopy.test.ts`. These guard wording decisions, not just shape:

- "uses one term per concept" — one Arabic term per concept, for example تفويض for revoke authorization, التوكنات for LLM tokens, استخراج for memory extraction, التصفية for filter, التكلفة for cost, مساحة العمل for workspace.
- "gender agreement" — for example `subAgentsEmpty` is "لا يوجد وكلاء بعد." and `inviteActiveLabel` is "فعّال".
- "spelling" — for example `statusBounced` is "مرتد", `confirmRevokeDeviceMsg` contains "فورًا".
- "second-pass wording decisions" — exact values for keys such as `retryLoad` ("إعادة المحاولة"), `taskTokens` ("التوكنات"), `navAgents` ("الوكلاء").

If a new key touches one of these rules, follow the rule; if the rule seems wrong for the new string, change the test only with the lead's agreement, not silently.

## How the strings reach the screen

Dictionaries are loaded on demand per language. Source: `apps/web/src/i18n/dictionaries.ts` — `loadDictionary(lang)` imports the `virtual:i18n-ar` or `virtual:i18n-en` chunk, caches it, and shares one in-flight request between concurrent callers. `registerDictionary` / `getDictionary` read the cache. `dictPreload.ts` preloads only the saved language's chunk from `index.html`.
