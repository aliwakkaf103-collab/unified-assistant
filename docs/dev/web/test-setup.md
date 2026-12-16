# `apps/web/src/test-setup.ts`

Vitest setup file. It exports nothing.

```ts
registerDictionary("ar", TRANSLATIONS.ar);
registerDictionary("en", TRANSLATIONS.en);
```

Why: the app loads one language dictionary lazily, but tests render synchronously. This file registers both dictionaries up front (`registerDictionary` from `i18n/dictionaries`, `TRANSLATIONS` from `i18n/translations`).

## Who uses it

`apps/web/vite.config.ts` lists it under `setupFiles: ["./src/test-setup.ts"]`, so every Vitest file runs it first. Nothing imports it.

## Tests

It has no test of its own. A test that renders a translated component without it would not find the dictionaries (not verified; I did not try).
