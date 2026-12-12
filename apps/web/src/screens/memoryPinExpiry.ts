import { apiFetch } from "../api/client";

/** P13: a calendar day (YYYY-MM-DD from <input type="date">) becomes the end of that local day as an ISO instant. */
export function expiryIsoFromDate(day: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(day.trim());
  if (!m) return "";
  const d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]), 23, 59, 0, 0);
  return Number.isFinite(d.getTime()) ? d.toISOString() : "";
}

/** Tomorrow as YYYY-MM-DD in local time: the earliest allowed expiry day. */
export function tomorrowInput(now: Date = new Date()): string {
  const d = new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

export function isPinned(m: Record<string, unknown>): boolean {
  return m.pinned === true || Number(m.pinned) === 1;
}

export async function setPinned(id: string, pinned: boolean): Promise<void> {
  await apiFetch(`/memory/items/${id}`, { method: "PATCH", body: JSON.stringify({ pinned }) });
}

export async function setExpiry(id: string, day: string | null): Promise<void> {
  const body = day === null ? { clear_expiry: true } : { expires_at: expiryIsoFromDate(day) };
  await apiFetch(`/memory/items/${id}`, { method: "PATCH", body: JSON.stringify(body) });
}
