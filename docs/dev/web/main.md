# `apps/web/src/main.tsx`

Browser entry point. It exports nothing and nothing imports it; the Vite `index.html` loads it.

## What runs, in order

1. Imports the stylesheets `styles/global.css`, `styles/wave8.css`, `styles/wave-ar-mobile.css`.
2. `loadDictionary(savedLang())` starts the active-language download before React renders.
3. `installFlexGapFallback()` (`compat/flexGap`): margin-based fallback for Chrome 83, which ignores flex `gap`. No-op on modern browsers.
4. `captureResetTokenBeforeAnalytics()`: if the URL hash carries `?token=`, copies it to `window.__A30_PASSWORD_RESET_TOKEN__` and removes it from the URL with `history.replaceState`.
5. `captureGoogleHandoffBeforeAnalytics()`: same for the query parameters `gt` (to `window.__A30_GOOGLE_TICKET__`) and `google_error` (to `window.__A30_GOOGLE_ERROR__`). Both strips happen before PostHog can capture a page view.
6. `registerServiceWorker()` (`pwa/registerServiceWorker`).
7. `installGlobalErrorReporting()` (see [errorReporting.md](errorReporting.md)).
8. `bootstrap()`: renders `<Wave8Root />` (`wave8/Root`) inside `React.StrictMode`, then calls `schedulePostHogInit()`.

## PostHog start-up

`schedulePostHogInit()` calls `initializePostHog()` (see [analytics.md](analytics.md)) only after the `load` event and then browser idle: `requestIdleCallback` with a 4000 ms timeout, or a 1500 ms `setTimeout` where it does not exist. The comments give the reason: loading `array.js` earlier puts its download in the first-paint network window. Events fired before init are queued by the stub.

## Tests

None import `main.tsx`. Files that mention it by text search (not read in detail): `i18n/dictPreload.test.ts`, `i18n/I18nContext.tsx`, `styles/wave-ar-mobile.css`.
