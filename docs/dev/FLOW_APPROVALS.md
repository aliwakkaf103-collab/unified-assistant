# Flow: approvals

How an approval is created, decided and expired in the A30 platform, as the
code works today (base `64bee44`). All approvals live in one table,
`approval_requests`, and move through the statuses `pending` → `approved` /
`rejected` / `expired`.

## Statuses

| Status | Meaning |
| --- | --- |
| `pending` | Waiting for a human decision. |
| `approved` | A human approved it (`decide_approval`, below). |
| `rejected` | A human rejected it. |
| `expired` | Past `expires_at`, or the linked task stopped being eligible. |

The list endpoint only accepts these four values as a `status` filter
(`apps/api/app/main.py`, `list_approvals`).

## 1. Creation — task approvals (worker)

When the worker claims a task it first checks for an existing approved
request, then asks the policy engine whether the task may run
(`apps/worker/worker/main.py`, task-claim loop):

- `authorize_action(...)` — `packages/policies/policies/__init__.py`. It
  returns `WAIT_FOR_APPROVAL` when `requires_human_approval(autonomy_level,
  risk_level)` is true and no approved request exists (`approval_valid` is
  false). `requires_human_approval` returns true for critical risk at any
  autonomy level, for L1 (suggest) at any risk, for L2/L3 at medium risk and
  above, and for L4/L5 at high risk and above. A `DENY` decision instead fails
  the task immediately.
- On `WAIT_FOR_APPROVAL` the worker checks for an existing `pending` request
  for the task. If none exists it inserts one row into `approval_requests`
  with `status = 'pending'`, `payload` = the task input JSON,
  `payload_hash = hash_payload(task_input)` (`apps/api/app/helpers.py`),
  `reason = 'Autonomy policy requires human approval'` and
  `expires_at = utc_after(24)` — 24 hours from creation
  (`apps/api/app/helpers.py`, `utc_after`). The task is set to
  `awaiting_approval` and its lease is released. An outbox event
  `approval.requested.v1` is enqueued (source `ai.policies`).
- If a `pending` request already exists, no new row is created; the task lease
  is just released and the worker moves on.
- An approved request is re-used: the next claim finds it
  (`SELECT ... WHERE task_id = ? AND status = 'approved'`) and
  `authorize_action` is called with `approval_valid=True`, so the task runs
  without a second approval.

The planner also marks steps that will need approval ahead of time:
`build_execution_plan` in `apps/api/app/services/planner.py` sets
`requires_approval` on the execution step when the policy decision is
`WAIT_FOR_APPROVAL`. The plan flag itself does not create an approval row;
the worker loop above does.

## 2. Creation — SOC incident responses (API)

`propose_soc_response` (`apps/api/app/main.py`,
`POST /api/v1/soc/incidents/{incident_id}/propose-response`, permission
`soc:respond`) inserts an `approval_requests` row with `status = 'pending'`,
`risk_level = 'high'`, `action_type = 'soc.<action_type>'`,
`payload_hash = hash_payload(payload)` and `expires_at = utc_after(24)`
(24 hours), plus an `incident_responses` row with status
`pending_approval`. No task is linked (`task_id` is null).

`execute_soc_response` (`POST /api/v1/soc/responses/{response_id}/execute`)
refuses with 403 `POLICY_DENIED` unless the linked approval row has status
`approved`; on success it marks the response `executed` and the incident
`contained`.

## 3. Listing

`list_approvals` (`apps/api/app/main.py`, `GET /api/v1/approvals`,
permission `task:read`) returns the tenant's rows newest first, with an
optional `status` filter (`pending|approved|rejected|expired`) and a
composite `<created_at>|<id>` cursor (`limit` 1–100, default 25).

## 4. Decision

`decide_approval` (`apps/api/app/main.py`,
`POST /api/v1/approvals/{approval_id}/decision`, permission
`approval:decide`) takes `ApprovalDecisionRequest`
(`packages/contracts/contracts/__init__.py`): `decision` must be
`approved` or `rejected`, `reason` is required (1–2000 characters). The
checks run in this order, all inside one tenant-scoped session (PostgreSQL
uses `FOR UPDATE` row locks):

1. Row not found → 404 `NOT_FOUND`.
2. Row status is not `pending` → 409 `CONFLICT`
   (`Approval already <status>`).
3. If a task is linked: the task must still be `awaiting_approval` and must
   not have a cancellation requested. Otherwise the request is marked
   `expired` with reason `Task is no longer awaiting approval` and the call
   fails 409.
4. Payload check: `hash_payload` of the task's current input must still equal
   the stored `payload_hash`. If the task input changed, the request is
   marked `expired` (`Task input changed after approval was requested`), the
   task is set to `failed` with `approval_payload_mismatch`, and the call
   fails 409 — a new approval is required.
5. Expiry check: if `is_past(expires_at)` (`apps/api/app/helpers.py`), the
   request is marked `expired` (`Approval request expired`), the linked task
   is set to `expired`, and the call fails 409.
6. The decision is written with a conditional update
   (`status = 'pending' AND expires_at >= now`); if no row is updated the
   call fails 409 — the request was decided or expired in the meantime.
7. The linked task moves to `running` on approval or `failed` on rejection
   (only from `awaiting_approval` and only if no cancellation was requested;
   otherwise the whole decision is rolled back).
8. An audit event `approval.<decision>` is recorded via `record_audit_event`
   and an outbox event `approval.decided.v1` is enqueued via
   `enqueue_outbox_event` (source `ai.approvals`).

The response returns the approval id, the decision, the audit event id and
`decided_at`.

## 5. Expiry

There are two expiry mechanisms:

- **Lazy, at decision time.** Step 5 of `decide_approval` (above) expires a
  request the first time someone tries to decide it after `expires_at`.
  `expires_at` is 24 hours after creation for both task approvals and SOC
  approvals (`utc_after(24)`).
- **Sweeper, not wired up.** `expire_pending_approvals`
  (`apps/worker/worker/approval_timeout.py`) selects `pending` rows past
  `expires_at` (via `is_past`), marks each `expired` with reason
  `approval timed out` and `decided_at` set, and — when the linked task's
  status transition allows it (`validate_task_transition`, `domain`) — marks
  that task `expired` with `error_detail = 'approval timed out'`. The
  conditional updates mean a decision that lands first is never overwritten.
  The file's own header note says there is **no production caller yet**;
  no caller was found in `apps/api/app/main.py` or
  `apps/worker/worker/main.py`. Until it is wired up, a pending approval past
  its deadline only expires when someone attempts a decision on it.

## 6. Web UI

- `PendingApprovalsCard` (`apps/web/src/screens/CoreScreens.tsx`) shows up
  to 3 pending approvals on the dashboard (action type, risk badge, relative
  time) with per-row Approve / Reject buttons. Each opens a `ConfirmDialog`;
  confirming calls `apiFetch('/approvals/<id>/decision', { method: 'POST',
  body: { decision, reason: decision } })` and then reloads.
- `ToolsAndApprovalsScreen` (`apps/web/src/screens/KnowledgeAndGovernanceScreens.tsx`)
  is the approvals inbox: three filter buttons (all / pending / decided),
  a checkbox per pending row plus select-all, and bulk Approve / Reject
  buttons (disabled until something is selected). Bulk decisions send one
  `POST /approvals/<id>/decision` call per item — a failure on one item does
  not stop the rest — and show a per-item result list. Single-row decisions
  go through the same confirm dialog and endpoint as the card.
- The inbox reads its rows from `GET /api/v1/approvals` (see §3). The UI
  sends `reason` equal to the decision string (`"approved"` / `"rejected"`).

## Related flows (not approvals themselves)

- Skill approval is a separate lifecycle on the `skills` table
  (`approval_status`: `draft` → `tested` → `approved` → `published` /
  `disabled`); it does not use `approval_requests`.
- Memory candidates use a `candidate` status on memory rows, not approvals.
