/** W26: tasks-screen status filter, persisted in the URL (?task_status=). */

export const TASK_FILTER_PARAM = "task_status";
export const TASK_FILTER_ALL = "all";

export function readTaskStatusFilter(search: string): string {
  const v = new URLSearchParams(search).get(TASK_FILTER_PARAM);
  return v && v.trim() ? v.trim() : TASK_FILTER_ALL;
}

/** Replace the current URL's filter param without a navigation (other params preserved). */
export function writeTaskStatusFilter(status: string, loc: { search: string; pathname: string } = window.location): void {
  const params = new URLSearchParams(loc.search);
  if (status === TASK_FILTER_ALL) params.delete(TASK_FILTER_PARAM);
  else params.set(TASK_FILTER_PARAM, status);
  const qs = params.toString();
  window.history.replaceState(null, "", loc.pathname + (qs ? `?${qs}` : "") + window.location.hash);
}

export function filterTasksByStatus(tasks: Record<string, unknown>[], status: string): Record<string, unknown>[] {
  if (status === TASK_FILTER_ALL) return tasks;
  return tasks.filter((tk) => String(tk.status) === status);
}

/** Distinct statuses present, in stable first-seen order. */
export function presentStatuses(tasks: Record<string, unknown>[]): string[] {
  const seen: string[] = [];
  for (const tk of tasks) {
    const s = String(tk.status || "");
    if (s && !seen.includes(s)) seen.push(s);
  }
  return seen;
}
