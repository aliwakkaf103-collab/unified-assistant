# `apps/web/src/App.tsx`

The signed-in application shell (634 lines). Default export `App`; the only importer is `wave8/Root.tsx`, which renders it inside `AppErrorBoundary`. `Root.tsx` also routes `/status` to `StatusPage` and unknown routes to `NotFoundScreen` without loading `App`.

## Structure

- `App()` (line 626): `<I18nProvider>` wrapping `FreezeNotice`, `DashboardApp` and `PwaInstallPrompt`.
- `DashboardApp()` (line 48): the shell. Not read in full for this page; what it visibly wires from its imports and the lines checked:
  - `useViewportHeightVars()` at line 50 ([viewportHeight.md](viewportHeight.md)).
  - `document.title = documentTitleFor(authenticated, screen, t)` at line 294 ([screenTitle.md](screenTitle.md)).
  - `qaItems(...)` wrapping list loads and `qaMode()` banner at line 497 ([qaPreview.md](qaPreview.md)).
  - `setDraftScope`, `purgeDrafts` ([drafts.md](drafts.md)).
  - `captureEvent`, `identifyUser`, `resetAnalytics` ([analytics.md](analytics.md)).
  - Session expiry (`SESSION_EXPIRED_EVENT`), boot timeout and retry (`bootTimeoutSignal`, `BootRetry`, `WakingHint`), service-worker update (`SW_UPDATE_EVENT`, `shouldAutoReload`).
- Screens are code-split with `React.lazy` (lines 31 to 46): conversations, knowledge, memory, tools and approvals, agents, guide, support, dashboard, projects, tasks, SOC, admin security, subscriber panels. `AuthScreen` is imported eagerly.

## Tests

Tests that mention `App` by text search (not read in detail): `components/BootRetry5xx.test.ts`, `components/BootRetry.test.tsx`, `api/bootTimeout.test.ts`, `screens/lazyScreens.test.ts`, `screens/conversationsMemo.test.ts`, `screens/chunkSplit.test.ts`, `screens/AuthSessionExpired.test.tsx`, `i18n/langSplit.test.tsx`. The Playwright specs in `apps/web/tests/e2e` exercise the running app.

## Not verified

Everything inside `DashboardApp` beyond the lines named above: the load order, the per-screen API paths, auth flow and freeze logic.
