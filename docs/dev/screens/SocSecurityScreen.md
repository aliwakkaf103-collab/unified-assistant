# SocSecurityScreen

Developer page for the defensive Security Operations Center (SOC) screen.

- **Source:** `apps/web/src/screens/SocSecurityScreen.tsx` (exported component `SocSecurityScreen`; label map `SOC_LABEL_KEYS`)
- **Mounted in:** `apps/web/src/App.tsx` — lazy import (line 45) and rendered when `screen === "soc"` (line 558), inside a `ChunkBoundary` + `React.Suspense` wrapper, alongside `AdminSecurityPanels`
- **Base commit:** `64bee44`
- **File name note:** the screen file is `SocSecurityScreen.tsx`. `apps/web/src/screens/SocScreen.tsx` does **not** exist at this base (raw fetch returned 404); use the `SocSecurityScreen` name.

## What the screen shows

The screen is a single-page SOC console. It takes all of its data as props from `App.tsx` and never fetches lists itself (see "Data flow" below). It renders:

1. **Header** — `SectionHeader` with `socTitle` / `socSubtitle`, plus a success `StateBanner` (`statusMsg`) and an error `StateBanner` (`errorMsg`) when set.
2. **KPI overview** — four cards:
   - `socKpiAssets`: count of active assets (`assets` filtered to `status === "active"`)
   - `socKpiEvents`: `events.length`
   - `socKpiRules`: `rules.length`
   - `socKpiIncidents`: count of open incidents (`incidents` filtered to `status` neither `"closed"` nor `"contained"`)
3. **Authorized Assets** (`socAssetsTitle`) — a registration form (asset type, identifier, display name, authorization proof) and a list of registered assets. Each asset row shows display name, asset type, identifier, authorization proof, a status `Badge` (success tone when active, danger otherwise), and a "Revoke" button (`socRevokeAsset`) for active assets only. Revoking opens a `ConfirmDialog` (`confirmSensitiveTitle`, `confirmRevokeAssetMsg`, `confirm` / `cancel`). Empty list shows `emptyAssets`.
4. **Security Events** (`socEventsTitle`) — an ingest form (asset selector defaulting to the first active asset, event type, raw summary) and the first 10 events (`events.slice(0, 10)`). Each event row shows event type, a severity `Badge` (danger for `critical`/`high`, neutral otherwise), raw summary, and its MITRE tactic / technique (or `-` when absent).
5. **Detection Rules** (`socRulesTitle`) — a creation form (rule key, name, severity, MITRE tactic, MITRE technique) and a list of rules showing name, version (`v{version}`), severity badge, and MITRE tactic / technique.
6. **Incidents & Human-Approved Responses** (`socIncidentsTitle`) — a correlation form (incident title, "Run correlation" button), a response-proposal row (action selector, target ref, reason, and an "Execute approved" button that appears only after a response has been proposed), and the incident list. Each incident row shows title, summary, severity badge, status badge, a "Propose response" button (`socProposeResponse`) and a "Close incident" button (`socCloseIncident`, sets status to `"closed"`). Empty list shows `emptyIncidents`.

The screen is defensive-only by design: responses are proposed first and executed only after a human-approved proposal exists (`lastResponseId`); nothing here auto-executes a containment action.

## Props

`SocSecurityScreenProps` (`SocSecurityScreen.tsx`):

| Prop | Type | Meaning |
| --- | --- | --- |
| `assets` | `Record<string, unknown>[]` | Authorized assets (from `GET /soc/assets`) |
| `events` | `Record<string, unknown>[]` | Security events (from `GET /soc/events`) |
| `rules` | `Record<string, unknown>[]` | Detection rules (from `GET /soc/rules`) |
| `incidents` | `Record<string, unknown>[]` | Incidents (from `GET /soc/incidents`) |
| `onReload` | `() => Promise<void>` | `App.tsx` `loadAll`; called after every successful mutation |

## Data flow

The screen itself makes no `GET` requests. `App.tsx` loads the four lists through its lazy-load table (lines 107–110, `soft: true`):

- `GET /soc/assets` → `socAssets`
- `GET /soc/events` → `socEvents`
- `GET /soc/rules` → `socRules`
- `GET /soc/incidents` → `socIncidents`

The `soc` group (line 121) loads all four together when the `soc` screen is opened. After each successful mutation the screen calls `onReload()` (`loadAll`) to refresh the lists.

## API calls

All calls use `apiFetch` from `../api/client`; errors are shown via `friendlyError(err)` in the error banner. Every form submit is wrapped in `guardedSubmit` from `../components/guard` with a stable id (`soc:handleRegisterAsset:1`, `soc:handleIngestEvent:2`, `soc:handleCreateRule:3`, `soc:handleCorrelateIncident:4`).

| Handler | Method & path | Request body | Success message key |
| --- | --- | --- | --- |
| `handleRegisterAsset` | `POST /soc/assets` | `{ asset_type, identifier, display_name, authorization_proof }` | `socAssetRegistered`; clears the three text fields |
| `confirmRevokeAsset` | `DELETE /soc/assets/{revokeTarget}` | — | `socAssetRevoked` |
| `handleIngestEvent` | `POST /soc/events` | `{ asset_id, source: "web_soc_console", event_type, raw_summary }` | `socEventIngested`; clears the summary field |
| `handleCreateRule` | `POST /soc/rules` | `{ rule_key, name, severity, mitre_tactic, mitre_technique, condition_json: { threshold: 5, window_minutes: 10 } }` | `socRuleCreated`; clears rule key and name |
| `handleCorrelateIncident` | `POST /soc/incidents` | `{ asset_id, title }` (`title` omitted when empty) | `socIncidentCorrelated`; clears the title field |
| `handleProposeResponse(incidentId)` | `POST /soc/incidents/{incidentId}/propose-response` | `{ action_type, target_ref, reason }` | `socResponseProposed`; stores `response_id` as `lastResponseId` |
| `handleExecuteResponse` | `POST /soc/responses/{lastResponseId}/execute` | — | `socResponseExecuted` |
| `handleUpdateIncidentStatus(incidentId, status)` | `PATCH /soc/incidents/{incidentId}/status` | `{ status }` | (no success message; reloads only) |

Defaults and fallbacks worth knowing:

- **Asset for ingest / correlate:** the selected asset, falling back to the first active asset; if there is no active asset, the screen shows `socNoActiveAsset` and makes no request.
- **Event type** defaults to `"auth_failed_login"`; **rule severity** defaults to `"high"`; **MITRE tactic** defaults to `"Credential Access"` and **technique** to `"T1110"`.
- **Rule condition is hard-coded:** `condition_json` is always `{ threshold: 5, window_minutes: 10 }` — there is no UI to change it.
- **Response action** defaults to `"revoke_session"`; **target ref** defaults to the incident id when the target field is empty; **reason** defaults to `"Defensive containment requested by analyst"` (English literal in the code, not a translation key) when the reason field is empty.
- **Close incident** always sets status `"closed"`; no other status transition is offered in the UI.

## Translation keys

All keys are used through `useI18n()` (`t(...)`) or through the `SOC_LABEL_KEYS` map (values are looked up with `t(...)`; unknown values fall back to the raw string). Verified against `apps/web/src/i18n/translations.ts` at base `64bee44`: **all 73 keys below exist in both the `ar` and `en` locales** (one definition each). `TranslationKey` is `keyof typeof TRANSLATIONS.ar` (`translations.ts` line 1994).

### Direct `t("…")` keys (50)

`cancel`, `confirm`, `confirmRevokeAssetMsg`, `confirmSensitiveTitle`, `emptyAssets`, `emptyIncidents`, `socAssetDisplayName`, `socAssetIdentifier`, `socAssetRegistered`, `socAssetRevoked`, `socAssetTypeLabel`, `socAssetsTitle`, `socAuthProof`, `socCloseIncident`, `socCreateRule`, `socEventAssetLabel`, `socEventIngested`, `socEventSummary`, `socEventTypeLabel`, `socEventsTitle`, `socExecuteApproved`, `socIncidentCorrelated`, `socIncidentTitleLabel`, `socIncidentTitlePlaceholder`, `socIncidentsTitle`, `socIngestEvent`, `socKpiAssets`, `socKpiEvents`, `socKpiIncidents`, `socKpiRules`, `socNoActiveAsset`, `socProposeResponse`, `socRegisterAsset`, `socResponseActionLabel`, `socResponseExecuted`, `socResponseProposed`, `socResponseReason`, `socResponseTarget`, `socRevokeAsset`, `socRuleCreated`, `socRuleKeyLabel`, `socRuleName`, `socRuleSeverity`, `socRulesTitle`, `socRunCorrelation`, `socSelectAsset`, `socSubtitle`, `socTacticLabel`, `socTechniqueLabel`, `socTitle`.

### Label keys via `SOC_LABEL_KEYS` (23)

- Severities: `sevLow`, `sevMedium`, `sevHigh`, `sevCritical`.
- Statuses: `socStatusActive`, `socStatusRevoked`, `socStatusOpen`, `socStatusInvestigating`, `socStatusContained`, `socStatusClosed`, `socStatusDetected`, `socStatusTriaged`, `socStatusResolved`.
- Asset types: `socAssetTypeDomain`, `socAssetTypeIpCidr`, `socAssetTypeService`, `socAssetTypeCloudAccount`, `socAssetTypeRepository`.
- Response actions: `socActionRevokeSession`, `socActionBlockIp`, `socActionRotateCredential`, `socActionIsolateWorkload`, `socActionNotifySoc`.

Sample values (`translations.ts`): `socTitle` — ar "مركز العمليات الأمنية الدفاعي (SOC)" / en "Defensive Security Operations Center (SOC)"; `socSubtitle` — ar "مراقبة الأصول المصرح بها فقط، تصنيف MITRE ATT&CK، والاستجابة الموافق عليها بشريًا." / en "Authorized-asset-only monitoring, MITRE ATT&CK mapping, and human-approved response."; `socNoActiveAsset` — ar "يرجى تسجيل وتفعيل أصل مصرح به أولًا." / en "Register an active authorized asset first."

## Tests

- **No test file covers this screen.** The `apps/web/src/screens/` directory listing at base `64bee44` contains `SocSecurityScreen.tsx` and no `SocSecurity*` test file; the test files present there (e.g. `guideScreens.test.tsx`, `lazyScreens.test.ts`, `webQuickWinsB7.test.tsx`) do not mention `SocSecurity` — verified by fetching `lazyScreens.test.ts` and `guideScreens.test.tsx` and grepping for `SocSecurity` (no matches).
- The screen is **not verified** to be covered by any test outside `apps/web/src/screens/` either — no repo-wide test search was done for this task.
- The screen renders the events list capped at 10 items and the rules/incidents lists uncapped; there is no test asserting that cap — **not verified** by a test.
