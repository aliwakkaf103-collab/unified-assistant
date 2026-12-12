# docs/dev/web: web app source map

This folder holds developer pages for `apps/web/src/` (React and Vite, base `0ac4617a`). The table maps each `src/` folder to what it holds and to the page that explains it, if one exists. Pages for the Kotlin app are in `docs/dev/android/`; per-screen pages are in `docs/dev/screens/`.

## Folders under `apps/web/src/`

| Folder | Files | What it holds | Page |
| --- | --- | --- | --- |
| (root) | | entry and shared modules: `main.tsx`, `App.tsx`, `analytics.ts`, `csp.ts`, `drafts.ts`, `errorReporting.ts`, `featureAvailability.ts`, `motion.ts`, `qaPreview.ts`, `screenTitle.ts`, `viewportHeight.ts`, `test-setup.ts` | `main.md`, `App.md`, `analytics.md`, `csp.md`, `drafts.md`, `errorReporting.md`, `featureAvailability.md`, `motion.md`, `qaPreview.md`, `screenTitle.md`, `viewportHeight.md`, `test-setup.md` |
| `admin/` | 12 | owner pages: `HealthPanel.tsx` and the `security/` sub-folder | `HealthPanel.md` |
| `api/` | 13 | `client.ts` (`apiFetch`, `friendlyError`), boot timeout and shell helpers, error copy | none yet |
| `attachments/` | 8 | chat attachment buttons, chips, API calls and checks | none yet |
| `compat/` | 2 | `flexGap.ts`, the old-WebView flex gap fallback | `flexGap.md` |
| `components/` | 40 | shared UI (`ui`, `chrome`, `BootRetry`, banners and similar) | none yet |
| `devices/` | 1 | `DevicePairing.tsx` | `DevicePairing.md` |
| `foundry/` | 5 | skill manifest editor: panel, utils, pending draft | `foundry-SkillFoundryPanel.md`, `foundryUtils.md`, `pendingDraft.md` |
| `guide/` | 1 | `appGuideAr.json`, the in-app guide text | see `docs/dev/screens/GuideScreens.md` |
| `i18n/` | 12 | translations, dictionary loader, `I18nContext`, status labels, copy tests | `i18n.md` (and `docs/dev/COPY_RULES.md`) |
| `integrations/` | 1 | `IntegrationsPanel.tsx` | `IntegrationsPanel.md` |
| `pwa/` | 5 | service worker registration, auto-update, install prompt, online hook | none yet |
| `screens/` | 55 | the main screens and their tests | `docs/dev/screens/` |
| `styles/` | 7 | `global.css`, `tokens.css`, `wave-ar-mobile.css` and style tests | none yet |
| `subscriber/` | 33 | subscriber panels (quiet hours, persona tone, agents list and others) | none yet |
| `voice/` | 4 | TTS play button, voice recorder, voice API calls | none yet |
| `wave8/` | 15 | `Root.tsx` (`Wave8Root`: public routes and error boundary), status page, command palette, error screens, citations | none yet |

File counts are from the base commit and include test files.

## How the pieces fit

- `index.html` loads `src/main.tsx`, which renders `Wave8Root` (`wave8/Root.tsx`), which wraps `App.tsx` in an error boundary (see `main.md` and `App.md`).
- `App.tsx` loads shared data, holds the current screen, and passes data and a reload callback to the lazy screens in `screens/`. Admin panels such as `HealthPanel`, `DevicePairing` and `IntegrationsPanel` are rendered from `screens/KnowledgeAndGovernanceScreens.tsx` in its admin mode.
- All user text goes through `useI18n().t(key)` from `i18n/`.
- Tests: vitest (`*.test.ts(x)` next to the source, set up by `test-setup.ts`) and Python tests in `tests/unit/` that read source files as text (see `docs/dev/TEST_SUITE_MAP.md`).

## Page conventions

Each page names the file and its line count at the base commit, lists exports with line numbers, says who imports it, and says which tests cover it and what is not covered. Line numbers drift; re-check them against the current file before relying on them.
