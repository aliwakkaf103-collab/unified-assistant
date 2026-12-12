# CoreScreens — developer page

Source: `apps/web/src/screens/CoreScreens.tsx` (787 lines, base `64bee44`).
This file holds the four main screens of the web app — Projects, Dashboard,
Tasks and Agents — plus the shared `relativeTime` helper and the
`PendingApprovalsCard` used on the dashboard. It is a screen file only: it
renders UI and calls the API through `apiFetch` from `../api/client`; it does
not own routing or data loading. The parent passes the lists in as props
(except where noted below) and the screens call `onReload` after a mutation.

Wiring: `apps/web/src/App.tsx` lazy-loads all four screens from this file
(lines 39, 42–44):

- `AgentsScreen` — `React.lazy(() => import("./screens/CoreScreens")…m.AgentsScreen)`
- `DashboardScreen` — same pattern, `m.DashboardScreen`
- `ProjectsScreen` — same pattern, `m.ProjectsScreen`
- `TasksScreen` — same pattern, `m.TasksScreen`

## Exports

| Export | Kind | Lines |
| --- | --- | --- |
| `ProjectsScreen` | Component | 19–184 |
| `PlatformHealthCard` | Internal component (dashboard only) | 186–202 |
| `BudgetBar` | Internal component | 204–215 |
| `LiveBudgetCard` | Internal component (dashboard only) | 217–238 |
| `relativeTime` | Exported helper | 242–261 |
| `PendingApprovalsCard` | Component (also used on the dashboard) | 263–324 |
| `RecentActivityCard` | Internal component (dashboard only) | 326–348 |
| `DashboardScreen` | Component | 350–424 |
| `TasksScreen` | Component | 438–727 |
| `AgentsScreen` | Component | 753–787 |
| `localizeDigits`, `localizeDigitsText` | Re-exported from `./digits` | 17 |

## What each screen shows

### ProjectsScreen — projects list, create, edit

Props: `projects`, `activeProjectId`, `onSelectProject`, `onReload`.

- A "create project" card (`createProject`) with three fields: name
  (`projectName`, required, max 200), key (`projectKey`, required, 2–64 chars,
  pattern `[a-zA-Z0-9_-]+`, lowercased before send), description
  (`projectDescription`, max 2000). Validation comes from
  `projectFormError` in `./projectForm`: empty name →
  `projectNameRequired`; bad key → `projectKeyInvalid`.
- A "project management" card (`projectManagement`) listing every project:
  name (`dir="auto"`), key badge, an `activeProject` badge on the selected
  project, an `archivedProject` badge when `status` is not `active`, and the
  description when present. Each row has `setActiveProject` (disabled when
  archived or already selected) and `editProject` buttons.
- Inline edit form (name + description only — the key cannot be edited):
  `saveProject` / `cancel`; Escape closes the form without saving
  (`isEscapeDismiss` from `../components/keys`).
- Footer line: `{active count} / {total count} {activeProject}`, digits
  localised with `localizeDigits`.
- Success and error banners via `StateBanner` (`projectCreated`,
  `projectUpdated`, `friendlyError` on failure). All forms are wrapped in
  `guardedSubmit` (`core:createProject:1`, `core:saveProject:2`).

### DashboardScreen — KPIs, approvals, chart, budget, health, activity

Props: `projects`, `agents`, `tasks`, `approvals`, `budget`, `audits`,
`onReload`, `onGoToApprovals`, `loading`.

- Four KPI cards: `kpiProjects`, `kpiAgents`, `kpiTasks`, `kpiApprovals`
  (pending-approval count, shown in warning colour when > 0). Counts are
  localised with `localizeDigits`.
- While `loading` is true (B007 cold start), the KPIs are skeleton blocks
  with the real card titles and `aria-busy="true"` instead of flashing "0";
  the chart card is a skeleton block too.
- `PendingApprovalsCard` (see below), then a two-column grid: a tasks-by-
  status chart (`chartTasksTitle`, `MiniBarChart`, empty state
  `emptyChart`) and a stack of `LiveBudgetCard` + `PlatformHealthCard`.
- `RecentActivityCard`: the latest 4 audit rows (`recentActivity`), each a
  coloured dot (success / failure|failed|denied / other), a label from
  `auditActionLabel` (`../i18n/auditLabels`) and a `relativeTime` stamp;
  empty state `emptyActivity`.
- Chart labels come from `TASK_STATUS_KEYS` (backend status →
  `statusQueued`, `statusPending`, `statusRunning`, `statusCompleted`,
  `statusFailed`, `statusCancelled`, `statusExpired`); unknown statuses
  render raw instead of blank.

### PendingApprovalsCard — approve / reject from the dashboard

Props: `approvals`, `onReload`, `onGoToApprovals`.

- Card titled `approvalsForYou`; a `viewAll` link-button appears only when
  there is at least one pending approval.
- Shows at most the first 3 pending approvals (`status === "pending"`):
  action type (`dir="auto"`), a risk badge from `RISK_KEYS` in
  `./riskKeys` (`low` → `riskLow`, `medium` → `riskMedium`,
  `high` → `riskHigh`; unknown risk renders raw), and a `relativeTime`
  stamp from `created_at`.
- Approve / reject buttons carry an accessible name of the form
  `{approve|reject}: {action_type}`. Both open the same confirmation
  dialog (`confirmSensitiveTitle`, `confirmApprovalMsg`, `confirm`,
  `cancel`); the decision is sent only after confirmation.
- Empty state: `noPendingApprovals` (no buttons).

### TasksScreen — plan, create, list, retry, cancel

Props: `projectId`, `tasks`, `onReload`, `loading` (default `false`).

- "Plan and run" form (`navTasks` card): a prompt input
  (`promptPlaceholder`) and a `planAndRun` button; disabled with no
  project or an empty prompt. Sends `POST /tasks/plan` with
  `{ project_id, prompt, auto_create_task: true }`; if the plan is
  ambiguous, the clarification questions are shown in an info banner
  (`clarificationNeeded` + questions joined with ` | `), otherwise the
  prompt clears and the list reloads.
- Manual-create form: title input (`manualTaskPlaceholder`), `create`
  button; type defaults to `research`, priority defaults to `2`. Also
  guarded (`core:handlePlan:3`, `core:handleManualCreate:4`).
- Template row: a select (`templateUse`, `templateNone` when empty) that
  fills the manual form from the chosen template; `templateSave` saves the
  current manual title/type/priority/input as a template (name = title,
  truncated to 100 chars); `templateDelete` opens a confirmation dialog
  (`confirmDeleteMsg`) and deletes the template.
- Status filter chips (`filterAllStatuses` plus one chip per status present,
  labelled via `statusLabel` from `../i18n/statusLabel`); the choice is
  persisted by `readTaskStatusFilter` / `writeTaskStatusFilter` from
  `./taskFilter` (read from `window.location.search` on mount). Filtering
  itself is `filterTasksByStatus`.
- Task table (`colTitle`, `colType`, `colStatus`, `colActions`): clicking a
  row (or its title toggle, `taskToggleDetails`) expands a detail row with
  the task result and a `<TaskTree taskId={…} />`. Type badges come from
  `TASK_TYPE_KEYS` (`research` → `taskTypeResearch`,
  `conversation` → `taskTypeConversation`,
  `conversation_search` → `taskTypeConversationSearch`,
  `conversation_title` → `taskTypeConversationTitle`,
  `memory_extraction` → `taskTypeMemoryExtraction`); status badges from
  `TASK_STATUS_KEYS` with success / danger / warning tones. Unknown type or
  status renders raw.
- Row actions: `cancel` (non-terminal tasks only, confirmation dialog
  `confirmCancelTaskMsg`, sends `reason: "user_cancelled"`) and `taskRetry`
  (only for `failed`, `expired`, `cancelled`).
- Result view: summary (if present), model / agent badges, `{tokens_used}
  {taskTokens}`, per-step lines `{step_id}: {tool} — {taskStepOk |
  taskStepFailed}`, and an error alert (`taskErrorGeneric` fallback);
  `taskNoResult` when there is neither a result nor an error detail.
- Auto-refresh: while any task is non-terminal (`completed`, `failed`,
  `cancelled`, `expired` are terminal), `onReload` runs every 3 seconds,
  gated by `whenVisible` from `../components/polling`.
- Empty state: `SkeletonList` while loading, otherwise `emptyTasks`.
  A `selectProjectFirst` info banner shows when `projectId` is empty.

### AgentsScreen — catalog and running instances

Props: `catalog`, `instances`. This screen makes no API calls of its own;
both lists are passed in by the parent.

- Catalog card (`navAgents`): one tile per agent with the display name and
  responsibility from `agentDisplayName` / `agentResponsibility` in
  `./agentLabels`, a `{max_cost_usd} {agentMaxCost}` badge (number localised
  by `localizeNumberText`) and a complexity badge from
  `AGENT_COMPLEXITY_KEYS` (`low` → `complexityLow`,
  `medium` → `complexityMedium`, `high` → `complexityHigh`). Empty state
  `emptyAgentCatalog`.
- Running-instances card: title `runningInstances` with `{n}` replaced by
  the localised instance count; each row shows a state badge from
  `AGENT_STATE_KEYS` (`queued` → `statusQueued`, `running` →
  `statusRunning`, `waiting` → `stateWaiting`, `degraded` →
  `stateDegraded`, `stopping` → `stateStopping`, `stopped` →
  `stateStopped`, `failed` → `statusFailed`, `completed` →
  `statusCompleted`) and the first 8 characters of the instance id
  (LTR). Empty state `emptyInstances`.
- Unknown enum values render raw in both cards (via `agentEnumLabel`),
  never blank.

### PlatformHealthCard (internal, dashboard only)

- Fetches `GET /admin/health` once on mount; renders nothing (`null`) while
  the fetch is pending or if it fails.
- Shows: `healthCommit` (git commit), `healthCompleted24` /
  `healthFailed24` (from `health.tasks`), `healthMessages24`,
  `healthOutbox`, `healthAccounts`; missing values fall back to `0` (or
  `-` for the commit).

### LiveBudgetCard (internal, dashboard only)

- Takes the dashboard's `budget` prop as its initial value, then polls
  `GET /budgets` every 30 seconds (`whenVisible` gate) and updates in place.
- Two bars (`BudgetBar`): `dailySpend` (limit defaults to 10) and
  `monthlySpend` (limit defaults to 200), with warn / critical thresholds
  from `budget.warn_threshold_pct` (default 70) /
  `budget.critical_threshold_pct` (default 90). A `liveNow` line marks the
  card as live.

### relativeTime (exported helper)

- `relativeTime(iso, t, lang)`: "now" under a minute (`agoNow`); minutes
  1 / 2 / 3–10 / 11+ use `agoMinute1`, `agoMinutes2`, `agoMinutesFew`,
  `agoMinutesMany` with `{n}` replaced by `localizeDigits(minutes, lang)`;
  hours use the matching `agoHour1`, `agoHours2`, `agoHoursFew`,
  `agoHoursMany`; 24 hours or more falls back to
  `toLocaleDateString` (`ar-u-nu-latn` for Arabic, `en` otherwise, short
  month + day). Invalid dates return `""`. The code comment notes Syrian
  plural forms (دقيقة / دقيقتين / دقايق, ساعة / ساعتين / ساعات) with
  Eastern Arabic digits.

## API calls

All calls go through `apiFetch` from `../api/client`; errors surface with
`friendlyError`. Base URL and auth are the client's concern, not this file's
— not verified here.

| Call | Where | Notes |
| --- | --- | --- |
| `POST /projects` | `ProjectsScreen.createProject` (line 51) | `Idempotency-Key` header via `newIdempotencyKey()`; body `{ key, name, description }`; selects the created project and reloads |
| `PATCH /projects/:id` | `ProjectsScreen.saveProject` (line 86) | Body `{ name, description }`; reloads |
| `GET /admin/health` | `PlatformHealthCard` (line 190) | Once on mount; silent failure → card hidden |
| `GET /budgets` | `LiveBudgetCard` (line 223) | On mount + every 30 s; silent failure keeps the old value |
| `POST /approvals/:id/decision` | `PendingApprovalsCard` (line 312) | Body `{ decision, reason: decision }` where decision is `approved` or `rejected`; reloads |
| `POST /tasks/plan` | `TasksScreen.handlePlan` (line 523) | Body `{ project_id, prompt, auto_create_task: true }` |
| `GET /task-templates` | `TasksScreen.loadTemplates` (line 540) | On mount and after save/delete; failure → empty list |
| `POST /task-templates` | `TasksScreen.saveTemplate` (line 565) | Body `{ name, title, task_type, priority, input }` |
| `POST /tasks` | `TasksScreen.handleManualCreate` (line 581) | `Idempotency-Key` header; body `{ project_id, title, task_type, priority, input }`; resets the form and reloads |
| `POST /tasks/:id/retry` | Tasks table, retry button (line 664) | Failed / expired / cancelled only; reloads |
| `DELETE /task-templates/:id` | Delete-template confirm (line 694) | Reloads the template list |
| `POST /tasks/:id/cancel` | Cancel-task confirm (line 717) | Body `{ reason: "user_cancelled" }`; reloads |

No other endpoint is called from this file. `TasksScreen` also reloads via
the `onReload` prop (3-second poll while tasks are active); the actual list
fetch lives in the parent — not verified here.

## Translation keys

The screen uses `useI18n` (`../i18n/I18nContext`) and `t(…)` throughout.
100 unique keys are used, all verified present in both the `ar` and `en`
sections of `apps/web/src/i18n/translations.ts` (each key appears once per
language):

- 77 keys used directly as `t("…")`: `activeProject`,
  `agentMaxCost`, `agoHour1`, `agoHours2`, `agoMinute1`, `agoMinutes2`,
  `agoNow`, `approvalsForYou`, `approve`, `archivedProject`, `cancel`,
  `chartTasksTitle`, `chartUsageTitle`, `clarificationNeeded`,
  `colActions`, `colStatus`, `colTitle`, `colType`, `confirm`,
  `confirmApprovalMsg`, `confirmCancelTaskMsg`, `confirmDeleteMsg`,
  `confirmSensitiveTitle`, `create`, `createProject`, `dailySpend`,
  `editProject`, `emptyActivity`, `emptyAgentCatalog`, `emptyChart`,
  `emptyInstances`, `emptyTasks`, `filterAllStatuses`, `healthAccounts`,
  `healthCommit`, `healthCompleted24`, `healthFailed24`,
  `healthMessages24`, `healthOutbox`, `healthTitle`, `kpiAgents`,
  `kpiApprovals`, `kpiProjects`, `kpiTasks`, `liveNow`,
  `manualTaskPlaceholder`, `monthlySpend`, `navAgents`, `navTasks`,
  `noPendingApprovals`, `noProjects`, `planAndRun`, `projectCreated`,
  `projectDescription`, `projectKey`, `projectManagement`,
  `projectName`, `projectUpdated`, `promptPlaceholder`,
  `recentActivity`, `reject`, `runningInstances`, `saveProject`,
  `selectProjectFirst`, `setActiveProject`, `taskErrorGeneric`,
  `taskNoResult`, `taskRetry`, `taskStepFailed`, `taskStepOk`,
  `taskToggleDetails`, `taskTokens`, `templateDelete`, `templateNone`,
  `templateSave`, `templateUse`, `viewAll`.
- 23 more keys reached only through lookup maps in this file:
  `agoHoursFew`, `agoHoursMany`, `agoMinutesFew`, `agoMinutesMany`
  (dynamic plural keys in `relativeTime`); `complexityLow`,
  `complexityMedium`, `complexityHigh` (`AGENT_COMPLEXITY_KEYS`);
  `stateDegraded`, `stateStopped`, `stateStopping`, `stateWaiting`
  (`AGENT_STATE_KEYS`); `statusCancelled`, `statusCompleted`,
  `statusExpired`, `statusFailed`, `statusPending`, `statusQueued`,
  `statusRunning` (`TASK_STATUS_KEYS` and `AGENT_STATE_KEYS`);
  `taskTypeConversation`, `taskTypeConversationSearch`,
  `taskTypeConversationTitle`, `taskTypeMemoryExtraction`,
  `taskTypeResearch` (`TASK_TYPE_KEYS`).
- Keys from neighbouring modules this file relies on (verified in their own
  files and in `translations.ts`): `riskLow`, `riskMedium`, `riskHigh`
  (`./riskKeys`, `RISK_KEYS`); `projectNameRequired`,
  `projectKeyInvalid` (`./projectForm`, `projectFormError`); the filter
  chips use `statusLabel` (`../i18n/statusLabel`), which maps raw backend
  statuses to keys such as `statusPending`, `statusRunning`,
  `statusCompleted` and falls back to the raw value; activity labels come
  from `auditActionLabel` (`../i18n/auditLabels`), which carries its own
  ar/en strings and falls back to the raw action key.
- Sample values (Arabic / English): `navTasks` — "المهام والتخطيط" /
  "Tasks & Planner"; `navAgents` — "الوكلاء" / "Specialized Agents";
  `kpiProjects` — "المشاريع" / "Projects"; `healthTitle` — "صحة المنصة" /
  "Platform health".

## Tests

There is no `CoreScreens.test.*` file. Coverage comes from four test files
in `apps/web/src/screens/` (all read at base `64bee44`):

| Test file | What it covers in this file |
| --- | --- |
| `projectsScreen.test.tsx` | `ProjectsScreen` create form — "keeps the project key input free of phone auto-capitalize/correct/spellcheck", "shows the empty state when there are no projects", "renders a row per project with dir=auto names" |
| `approvalsCard.test.tsx` | `PendingApprovalsCard` — "gives each approve/reject button a name that includes its action", "shows the empty state with no buttons when nothing is pending" |
| `webQuickWinsB7.test.tsx` | `DashboardScreen` B007 cold-start skeletons — "loading shows aria-busy skeleton blocks with the real card titles", "not loading renders the real KPI values" (the file's B014–B016 tests cover the composer, not this file) |
| `lazyScreens.test.ts` | Bundle shape, not behaviour — "App.tsx loads the heavy screens lazily" (asserts `CoreScreens` is among the lazily loaded modules and that `chrome.tsx` does not import `screens/CoreScreens` statically); "helpers keep their behaviour" (digit helpers) |

Not covered by any test file in `apps/web/src/screens/` (checked every
`*.test.*` file in that directory for the names `CoreScreens`,
`TasksScreen`, `AgentsScreen`, `relativeTime`, `DashboardScreen`,
`ProjectsScreen`, `PendingApprovalsCard`): `TasksScreen` (plan / create /
templates / filter / retry / cancel), `AgentsScreen`, `relativeTime`,
`PlatformHealthCard`, `LiveBudgetCard`, `RecentActivityCard`, and the
`ProjectsScreen` edit flow (save / Escape-to-cancel). Test results were
not run — not verified.

## Not verified

- Runtime behaviour of any of these screens (no run, no browser check);
  everything above is from reading the source.
- The parent component that owns `onReload` and passes the lists in, and
  which endpoints it calls to load them.
- Backend behaviour of the endpoints listed above (response shapes beyond
  what the code reads); not checked against `API_REFERENCE.md` or
  `openapi.yaml`.
- That the tests listed above pass; they were read, not executed.
- Visual / a11y behaviour beyond what the code states (aria labels,
  skeleton `aria-hidden`, `dir="auto"`); the assertions quoted are the
  tests' own descriptions.
