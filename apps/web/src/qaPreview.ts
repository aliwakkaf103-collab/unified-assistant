/**
 * Reviewer-only preview switches, local to this browser tab. Nothing is sent
 * to or stored on the server; reload without the query to return to real data.
 *   ?qa=empty   usage, audit, tasks, memory, approvals, devices, skills show as empty
 *   ?qa=notifs  adds sample notifications (English, Arabic, a Gmail notice)
 */
export type QaMode = "empty" | "notifs" | null;

export function qaMode(search: string = typeof window !== "undefined" ? window.location.search : ""): QaMode {
  const v = new URLSearchParams(search).get("qa");
  return v === "empty" || v === "notifs" ? v : null;
}

const EMPTYABLE = new Set(["usage", "audits", "tasks", "memories", "approvals", "devices", "skills"]);

export const QA_NOTIFICATIONS: Record<string, unknown>[] = [
  { id: "qa-n1", notification_type: "gmail_token_maintenance", title: "Gmail connection expiring soon", body: "Your Google consent for Gmail expires in ~2 day(s). Reconnect Google from the integrations page.", payload: { kind: "expiry_warning" }, read_at: null, created_at: "2026-01-01T00:00:00Z" },
  { id: "qa-n2", notification_type: "task", title: "✅ خلصت: ملخص اجتماع الأسبوع", body: "تم إعداد الملخص بنجاح. شوف النتيجة بالمحادثة.", payload: {}, read_at: null, created_at: "2026-01-01T00:00:00Z" },
  { id: "qa-n3", notification_type: "system", title: "Backup finished", body: "Nightly backup completed (12 files). See the audit log.", payload: {}, read_at: "2026-01-01T00:00:00Z", created_at: "2026-01-01T00:00:00Z" },
];

export function qaItems(kind: string, items: Record<string, unknown>[], mode: QaMode = qaMode()): Record<string, unknown>[] {
  if (mode === "empty" && EMPTYABLE.has(kind)) return [];
  if (mode === "notifs" && kind === "notifications") return [...QA_NOTIFICATIONS, ...items];
  return items;
}
