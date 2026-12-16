# Knowledge and Governance Screens

Developer page for `apps/web/src/screens/KnowledgeAndGovernanceScreens.tsx`
(889 lines at base `64bee44`). One file holds several screens: memory,
tools/approvals, budgets/usage, and audit/admin/account/preferences. All of
them are presentational over data passed in as props — the file fetches almost
nothing itself (see "API calls"). Routing — which nav item mounts which export
— was **not verified** (`App.tsx` was not read for this page).

## Exports

| Export | Props | What it shows |
| --- | --- | --- |
| `MemoryItemMenu` | `items: { key, label, danger?, ariaLabel?, onSelect }[]` | Three-dots overflow menu for one memory item. Opens upward near the bottom of the screen (phone bottom nav ~80 px, `useLayoutEffect` on `open`). Label: `memoryItemActions`. |
| `MemoryScreen` | `projectId`, `memories`, `onReload`, `loading?`, `hasMore?`, `onLoadMore?` | Add-memory form, search filter, candidate/active counts, memory list with approve/reject, pin, expiry, edit, history, delete. |
| `ToolsAndApprovalsScreen` | `tools`, `approvals`, `onReload` | KPI card (`kpiApprovals`) with a client-side status filter (`all` / `pending` / `decided`, P08) and bulk approve/reject, plus a tools list card (`navToolsApprovals`). |
| `localizedNotification(n, t)` | a notification record and a `t` function | Localizes known system notifications; everything else passes `title`/`body` through unchanged. |
| `BudgetsUsageScreen` | `budget`, `usage`, `onReload` | Budget form (daily/monthly USD limits), spend forecast and chart, usage table. |
| `AuditAndAdminScreens` | `mode`, `audits`, `notifications`, `devices`, `integrations`, `skills`, `me`, `onReload` | One component with five modes: `audit`, `notifications`, `admin`, `account`, `preferences`. |
| `RISK_KEYS` | — | Re-exported from `./riskKeys` (imported at line 337, re-exported at line 338). |

## MemoryScreen — what it shows

- Add form (`guardedSubmit("kg:handleSave:1", handleSave)`): subject input
  (`memorySubjectPlaceholder`), category `<select>` (`memoryCategoryLabel`;
  options `fact`, `preference`, `project_context`, `instruction`,
  `reference`), content input (`memoryContentPlaceholder`), `save` button.
  Disabled while `!projectId`; a `selectProjectFirst` info banner shows
  when there is no project.
- Search filter (`memorySearchPlaceholder`) matching `subject` or `content`,
  case-insensitive. Count badges: `memoryCandidatesCount` (status
  `candidate`) and `memoryActiveCount` (all others).
- Per memory row: category badge (via `MEMORY_CATEGORY_KEYS`, raw backend
  value as fallback), status badge (`memoryPendingApproval` /
  `memoryActiveLabel`), `memoryFromChat` badge when `source ===
  "chat-extraction"`, `memoryPinnedBadge` when `isPinned(m)`, expiry badge
  (`memoryExpiresOn`, `{date}` replaced with `formatDateTime(m.expires_at,
  lang)`), auto-curation badge (`memoryAutoCurated`, decision via
  `MEMORY_DECISION_KEYS`, reason in the `title` as `memoryCurationReason`).
- Approve/reject stay inline for candidates (primary decision, not
  overflow). Pin, expiry, edit, history and delete live in `MemoryItemMenu`.
- Edit form (`guardedSubmit("kg:memory-revise", …)`) with `memoryEditHint`;
  expiry form (`guardedSubmit("kg:memory-expiry", …)`) with a `date` input
  whose minimum is `tomorrowInput()` and a clear button
  (`memoryExpiryClear`). History region (`memoryHistoryTitle`) lists versions
  with `memoryVersionCurrent` / `memoryVersionOld` badges.
- Delete goes through `ConfirmDialog` (`confirmSensitiveTitle`,
  `confirmDeleteMsg`, `confirm`, `cancel`).
- Errors render in a `StateBanner` (`retry` button re-runs `saveMemory`).
  A server-side curation rejection shows an info banner
  (`memorySaveRejected`) and keeps the draft.
- Pagination: when `hasMore && onLoadMore`, a "load more" button
  (`auditLoadMore`, `data-testid="memory-load-more"`, B041 comment) calls
  `onLoadMore()`; `loading` shows `SkeletonList`, empty shows
  `EmptyState` (`emptyMemory`), no filter match shows `memoryNoMatch`.
- `MemoryBulkDecideBar` (from `./MemoryBulkDecideBar`) renders above the
  list for candidate memories, with `onDone={onReload}` and
  `onError={setError}`.

## ToolsAndApprovalsScreen — what it shows

- Approvals card (`kpiApprovals`): filter group (`approvalFilterLabel`),
  select-all (`approvalSelectAll`), selected count
  (`approvalSelectedCount`), bulk approve/reject buttons
  (`approvalBulkApprove`, `approvalBulkReject`). Bulk results list each item
  as `approvalBulkResultOk` or `approvalBulkResultFail` with the error in
  parentheses. Empty states: `noPendingApprovals`, `noApprovalsForFilter`.
- Each approval row shows `action_type`, a risk badge via `RISK_KEYS`
  (raw value as fallback), a status badge via `APPROVAL_STATUS_KEYS`
  (fallback `statusLabel(t, …)`), and per-row approve/reject buttons.
  Single decisions ask for confirmation first (`confirmApprovalMsg`);
  bulk decisions ask first too (`approvalBulkConfirmMsg`).
- Tools card (`navToolsApprovals`): each tool shows its name/description
  via `toolNameLabel` / `toolDescLabel` (from `../i18n/auditLabels`) and a
  badge — `toolSideEffect` (danger tone) or `toolReadOnly` (success tone).
  Empty: `emptyTools`.

## BudgetsUsageScreen — what it shows

- Budget form (`guardedSubmit("kg:handleSave:3", handleSave)`): `dailyLimit`
  and `monthlyLimit` inputs. Defaults are 10 / 200 USD when `budget` is
  null, and the inputs re-sync when the budget arrives or changes after a
  save. Validation via `parseBoundedAmount` (daily cap 100000, monthly cap
  1000000): `budgetInvalid`, and `budgetDailyAboveMonthly` when daily >
  monthly. Success banner: `budgetSaved`.
- `ForecastCard` (`reloadKey={usage.length}`) and, when loaded, `UsageChart`
  (`daily` / `monthly` points from `/usage/series`; a failed load just hides
  the chart — P18 comment).
- Usage table columns: `usagePurpose`, `usageColModel`, `usageColTokens`,
  `usageColCost`. Purpose is localized via `purposeKeys` (raw key as
  fallback). Empty: `emptyUsage`.

## AuditAndAdminScreens — what it shows (by `mode`)

- `audit`: audit table with columns `auditColAction`, `auditColResource`,
  `auditColOutcome`, `auditColTime`. Action/resource are localized by
  `auditActionLabel` / `auditResourceLabel` (from `../i18n/auditLabels`);
  outcome via `AUDIT_OUTCOME_KEYS` (raw value as fallback); time via
  `formatDateTime(a.occurred_at, lang)`. Empty: `emptyAudit`.
- `notifications`: list with `localizedNotification` titles/bodies,
  `unreadNotifSr` screen-reader text for unread items, and a `markRead`
  button per item. Empty: `emptyNotifications`.
- `admin`: `HealthPanel` (from `../admin/HealthPanel`); device enrolment
  card (`enrollDevice`, `deviceName`, `deviceModel` — model defaults to
  `SM-A305F` — `create`, `emptyDevices`) with `DevicePairingControls` per
  device driven by `usePairingStatus(devices.length, mode === "admin")`;
  invite codes card (`inviteCodesTitle`): create form
  (`inviteNotePlaceholder`, `inviteMaxUses` clamped 1–100, `create`),
  one-time code banner (`inviteCodeShownOnce`) and share link
  (`inviteShareLink`, `/?invite=<code>`), per-invite status badges
  (`inviteActiveLabel`, `inviteExpired`, `inviteUsedUp`, `inviteRevoked`),
  revoke with confirmation (`confirmRevokeInviteMsg`). A 403 on the invites
  list sets `inviteForbidden` and shows `inviteOwnerOnly`.
  Integrations/skills card (`integrationsLabel` (`{n}`) · `skillsLabel`
  (`{n}`)): per skill, name + version, status badge via `SKILL_STATUS_KEYS`
  (fallback `statusLabel(t, …)`), `SkillRunHistory`, an `activateSkill`
  button, `SkillFoundryPanel` (`soon={FEATURE_SOON.skillRun}`) and
  `SkillVersionsPanel` (the `../foundry/SkillFoundryPanel` import, aliased).
  Empty: `skillsEmpty` with hint `skillsEmptyHint`.
- `account`: `navAccount` card showing `email`, `displayName`,
  `workspaceName` (active workspace name, else `active_tenant_id`).
- `preferences`: `navPreferences` card with language (`languageLabel`,
  `langArabic` / `langEnglish`) and theme (`themeLabel`, `themeDark` /
  `themeLight`) selects, wired to `setLang` / `setTheme` from `useI18n`.

## API calls

All calls go through `apiFetch` from `../api/client`; errors are shown via
`friendlyError`. The screens do **not** fetch their own lists — `memories`,
`tools`, `approvals`, `audits`, `notifications`, `devices`, `integrations`,
`skills`, `budget` and `usage` arrive as props and the parent reloads them
through `onReload`. The only fetches inside this file are:

| Call | Where | Notes |
| --- | --- | --- |
| `POST /memory/items` | `MemoryScreen.saveMemory` | Body: `{ project_id, subject, memory_type: "semantic", category, content, source: "web_ui" }`; sends an `Idempotency-Key` header from `newIdempotencyKey()`. A response with `status === "rejected"` means server-side auto-curation dropped it. |
| `POST /memory/items/{id}/approve` | `MemoryScreen` approve/reject buttons | Body `{ decision: "active" }` or `{ decision: "rejected" }`. |
| `POST /memory/items/{id}/revise` | `MemoryScreen.saveEdit` | Body `{ content }`. |
| `DELETE /memory/items/{id}` | `MemoryScreen` delete confirm | No body. |
| `GET /memory/items/{id}/history` | `MemoryScreen.loadHistory` | Returns `{ items }`; shown as version list. |
| `POST /approvals/{id}/decision` | `ToolsAndApprovalsScreen`, single and bulk | Body `{ decision, reason: decision }`. Bulk makes one call per selected item; a failure never stops the rest. |
| `GET /usage/series` | `BudgetsUsageScreen` effect | Returns `{ daily, monthly }` for `UsageChart`; failure hides the chart. |
| `PUT /budgets` | `BudgetsUsageScreen.handleSave` | Body `{ daily_limit_usd, monthly_limit_usd }`. |
| `GET /admin/invites` | `AuditAndAdminScreens` effect, `mode === "admin"` only | 403 → owner-only message; other errors → `inviteError`. Re-fetched after create/revoke. |
| `POST /admin/invites` | `AuditAndAdminScreens` invite create | Returns `{ code }`, shown once. |
| `POST /admin/invites/{id}/revoke` | `AuditAndAdminScreens` revoke confirm | No body. |
| `POST /notifications/{id}/read` | `AuditAndAdminScreens` notifications mode | No body. |
| `POST /devices/enroll` | `AuditAndAdminScreens` device enrolment | Body `{ platform: "android", device_name, model, os_version: "11" }`. |
| `POST /skills/{id}/activate` | `AuditAndAdminScreens` admin mode | No body. |

Pin/expiry helpers come from `./memoryPinExpiry` (`isPinned`, `setPinned`,
`setExpiry`, `tomorrowInput`); their own API calls are **not verified** here
(that file was not read). Likewise `MemoryBulkDecideBar`,
`SkillFoundryPanel`, `SkillRunHistory`, `HealthPanel`, `ForecastCard`,
`UsageChart` and `DevicePairingControls` make their own calls, **not
verified** here.

## Translation keys

Source of truth: `apps/web/src/i18n/translations.ts` (`TRANSLATIONS.ar`,
868 keys; `TranslationKey = keyof typeof TRANSLATIONS.ar`). The screen uses
142 distinct keys, counted by grepping `t("…")` (122 keys) plus the values of the
lookup maps below (18 more, reached only through a map). **All 140 are present in `TRANSLATIONS.ar`** (checked
2026-12-05 against base `64bee44`).

Lookup maps that turn backend English values into keys (raw value is the
fallback when unmapped):

- `MEMORY_CATEGORY_KEYS` (lines 21–27): `fact` → `memoryCatFact`,
  `preference` → `memoryCatPreference`, `project_context` →
  `memoryCatProjectContext`, `instruction` → `memoryCatInstruction`,
  `reference` → `memoryCatReference`.
- `AUDIT_OUTCOME_KEYS` (line 340): `success` → `outcomeSuccess`,
  `failure`/`failed` → `outcomeFailure`, `denied` → `outcomeDenied`.
- `MEMORY_DECISION_KEYS` (line 342): `promote` →
  `memoryDecisionPromote`, `review` → `memoryDecisionReview`, `reject` →
  `memoryDecisionReject`.
- `APPROVAL_STATUS_KEYS` (line 343): `pending` →
  `approvalStatusPending`, `approved` → `approvalStatusApproved`,
  `rejected` → `approvalStatusRejected`.
- `SKILL_STATUS_KEYS` (line 344): `approved` → `skillStatusApproved`,
  `pending` → `skillStatusPending`, `rejected` → `skillStatusRejected`,
  `draft` → `skillStatusDraft`.
- `purposeKeys` in `BudgetsUsageScreen` (lines 541–547): `chat_reply` →
  `purposeChatReply`, `chat_title` → `purposeChatTitle`, `chat_search` →
  `purposeChatSearch`, `memory_extraction` → `purposeMemoryExtraction`,
  `task_run` → `purposeTaskRun`.
- `RISK_KEYS` is imported from `./riskKeys`; its values were **not
  verified** here (that file was not read).
- `auditActionLabel`, `auditResourceLabel`, `toolNameLabel`,
  `toolDescLabel` come from `../i18n/auditLabels`; their key sets were
  **not verified** here (that file was not read).

Keys used directly with `t("…")`, by screen:

- Shared / chrome: `save`, `cancel`, `confirm`, `delete`, `create`,
  `approve`, `reject`, `retry`, `dismissBanner`, `confirmSensitiveTitle`,
  `confirmDeleteMsg`.
- Memory: `navMemory`, `memoryItemActions`, `memorySubjectPlaceholder`,
  `memoryCategoryLabel`, `memoryContentPlaceholder`,
  `memorySearchPlaceholder`, `memoryCandidatesCount`, `memoryActiveCount`,
  `memoryPendingApproval`, `memoryActiveLabel`, `memoryFromChat`,
  `memoryPinnedBadge`, `memoryExpiresOn`, `memoryAutoCurated`,
  `memoryCurationReason`, `memoryPin`, `memoryUnpin`, `memoryExpiryButton`,
  `memoryExpiryClear`, `memoryEdit`, `memoryEditHint`, `memoryHistory`,
  `memoryHistoryTitle`, `memoryHideHistory`, `memoryVersionCurrent`,
  `memoryVersionOld`, `memorySaveRejected`, `selectProjectFirst`,
  `emptyMemory`, `memoryNoMatch`, `auditLoadMore`.
- Approvals/tools: `kpiApprovals`, `navToolsApprovals`,
  `approvalFilterLabel`, `approvalSelectAll`, `approvalSelectedCount`,
  `approvalBulkApprove`, `approvalBulkReject`, `approvalBulkConfirmMsg`,
  `approvalBulkResultOk`, `approvalBulkResultFail`, `approvalSelectRow`,
  `confirmApprovalMsg`, `noPendingApprovals`, `noApprovalsForFilter`,
  `emptyTools`, `toolSideEffect`, `toolReadOnly`.
- Notifications: `navNotifications`, `emptyNotifications`, `markRead`,
  `unreadNotifSr`, `notifGmailExpiringTitle`, `notifGmailExpiringBody`,
  `notifGmailReauthTitle`, `notifGmailReauthBody` (only for
  `notification_type === "gmail_token_maintenance"` with payload kinds
  `expiry_warning` / `refresh_failed`).
- Budgets/usage: `navBudgets`, `dailyLimit`, `monthlyLimit`, `budgetSaved`,
  `budgetInvalid`, `budgetDailyAboveMonthly`, `usagePurpose`,
  `usageColModel`, `usageColTokens`, `usageColCost`, `emptyUsage`.
- Audit/admin/account/preferences: `navAudit`, `auditColAction`,
  `auditColResource`, `auditColOutcome`, `auditColTime`, `emptyAudit`,
  `enrollDevice`, `deviceName`, `deviceModel`, `emptyDevices`,
  `inviteCodesTitle`, `inviteOwnerOnly`, `inviteCodeShownOnce`,
  `inviteShareLink`, `inviteNotePlaceholder`, `inviteMaxUses`,
  `emptyInvites`, `inviteActiveLabel`, `inviteExpired`, `inviteUsedUp`,
  `inviteRevoked`, `inviteRevoke`, `confirmRevokeInviteMsg`,
  `integrationsLabel`, `skillsLabel`, `skillsEmpty`, `skillsEmptyHint`,
  `activateSkill`, `navAccount`, `email`, `displayName`, `workspaceName`,
  `navPreferences`, `languageLabel`, `langArabic`, `langEnglish`,
  `themeLabel`, `themeDark`, `themeLight`.

## Tests

There is **no dedicated test file** for this screen
(`KnowledgeAndGovernanceScreens.test.*` does not exist in
`apps/web/src/screens/` at base `64bee44`). Coverage comes from tests that
import its exports:

| Test file | Covers |
| --- | --- |
| `memoryItemMenu.test.tsx` | Imports `MemoryItemMenu` and `MemoryScreen` from `./KnowledgeAndGovernanceScreens`. |
| `memoryLoadMore.test.tsx` | Imports `MemoryScreen` from `./KnowledgeAndGovernanceScreens`. |
| `approvalsInboxP08.test.tsx` | Imports `ToolsAndApprovalsScreen` from `./KnowledgeAndGovernanceScreens`. |
| `notifications.test.ts` | Imports `localizedNotification` from `./KnowledgeAndGovernanceScreens`. |
| `lazyScreens.test.ts` | Asserts the lazy-loading setup names `KnowledgeAndGovernanceScreens` among the screen modules. |

Not covered by any test found in `apps/web/src/screens/`:
`BudgetsUsageScreen` and `AuditAndAdminScreens` have no importing test file
in that directory. `memoryBulkDecideWave7.test.tsx` tests
`MemoryBulkDecideBar` (a different file), `skillFoundry.test.tsx` tests
`SkillFoundryPanel`, and `approvalsCard.test.tsx` tests
`PendingApprovalsCard` from `./CoreScreens` — none of them import this
file. Whether the listed tests pass was **not verified** (they were not
run). Test files outside `apps/web/src/screens/` were **not verified**.
