import type { TranslationKey } from "./translations";

// Raw backend status strings -> translation keys. Unknown values fall back to the raw text.
const STATUS_KEYS: Record<string, TranslationKey> = {
  active: "socStatusActive",
  inactive: "statusInactive",
  connected: "statusConnected",
  disconnected: "statusDisconnected",
  error: "statusError",
  sent: "statusSent",
  bounced: "statusBounced",
  pending: "statusPending",
  queued: "statusQueued",
  uploaded: "docStatusQueued",
  running: "statusRunning",
  processing: "docStatusProcessing",
  indexed: "docStatusIndexed",
  completed: "statusCompleted",
  failed: "statusFailed",
  cancelled: "statusCancelled",
  expired: "statusExpired",
  approved: "approvalStatusApproved",
  rejected: "approvalStatusRejected",
  revoked: "socStatusRevoked",
  candidate: "memoryPendingApproval",
  superseded: "statusSuperseded",
  awaiting_approval: "statusAwaitingApproval",
  disabled: "statusDisabled",
  published: "statusPublished",
  executed: "statusExecuted",
  archived: "statusArchived",
  draft: "statusDraft",
  // b7: remaining statuses the API can return (CHECK constraints in migrations).
  done: "cmdStatusDone",
  delivered: "cmdStatusDelivered",
  denied: "outcomeDenied",
  blocked: "sfPlanBlocked",
  pending_approval: "statusAwaitingApproval",
  detected: "socStatusDetected",
  triaged: "socStatusTriaged",
  investigating: "socStatusInvestigating",
  contained: "socStatusContained",
  resolved: "socStatusResolved",
  closed: "socStatusClosed",
  deleted: "statusDeleted",
  invited: "statusInvited",
  offline: "statusOffline",
  suspended: "statusSuspended",
  deprecated: "statusDeprecated",
};

export function statusLabel(t: (key: TranslationKey) => string, raw: unknown): string {
  const v = String(raw ?? "");
  const key = STATUS_KEYS[v.toLowerCase()];
  return key ? t(key) : v;
}
