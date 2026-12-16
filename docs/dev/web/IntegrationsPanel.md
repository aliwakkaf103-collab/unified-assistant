# IntegrationsPanel

Developer page for `apps/web/src/integrations/IntegrationsPanel.tsx` (85 lines at base `0ac4617a`). Revoke and disconnect controls for the connected integrations list (header comment G08, lines 7-13).

## Export

`IntegrationsPanel({ integrations, onReload })` (line 14). Props: the rows loaded by the app and an async reload callback.

## Behaviour

- Empty list: renders only `integrationNone` (line 44).
- Each row shows the provider badge, the name, and a status badge translated by `statusLabel(t, status)` when a status exists (lines 52-55).
- Two buttons per row, disabled while that row is busy:
  - "Revoke" asks the server to revoke at the provider and disconnect: `POST /integrations/{id}/revoke` (line 31).
  - "Disconnect" removes the local connection: `DELETE /integrations/{id}` (line 33).
- Both open the app's `ConfirmDialog` first (lines 70-82). The message is `integrationConfirm` with `{action}` replaced by the label of the chosen action (line 73). After confirm, `act()` runs, awaits `onReload()`, and on failure shows `friendlyError` in a `role="alert"` paragraph (lines 26-41, 67).
- The comment on lines 68-69 says why: `window.confirm` blocked the tab and ignored the app's direction and theme.

## Server side

`apps/api/app/main.py`: `DELETE /api/v1/integrations/{integration_id}` (line 4552) and `POST /api/v1/integrations/{integration_id}/revoke` (line 5589, summary "Revoke OAuth tokens and disconnect integration").

## Who uses it

`apps/web/src/screens/KnowledgeAndGovernanceScreens.tsx` imports it (line 629) and renders `<IntegrationsPanel integrations={integrations} onReload={onReload} />` (line 836).

## Tests

All are source-reading Python tests:

- `tests/unit/test_web_integrations_panel.py`: both endpoint calls are present, `role="alert"` is present, the panel is wired into the admin screen, and the four copy keys (`integrationRevoke`, `integrationDisconnect`, `integrationConfirm`, `integrationNone`) appear twice each in `translations.ts`.
- `tests/unit/test_web_integrations_confirm.py`: `window.confirm(` is absent and `<ConfirmDialog` is present.
- `tests/unit/test_web_status_badges.py` pins the status badge line.
- Note: the first test also asserts the plain string `window.confirm` appears in the file. It passes only because of the comment on line 69. Removing that comment would fail it while the file stays correct.

Arabic wording: the term for revoking authorization is "تفويض" in both `socRevokeAsset` and `integrationRevoke` (`apps/web/src/i18n/arCopy.test.ts` lines 42-43).
