export type QuietHours = { enabled: boolean; start: string; end: string; tz: string; active_now?: boolean };

export const QUIET_DEFAULT: QuietHours = { enabled: false, start: "22:00", end: "07:00", tz: "UTC" };

export function browserZone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
  } catch {
    return "UTC";
  }
}

/** A window needs two valid, different HH:MM values. */
export function quietWindowValid(start: string, end: string): boolean {
  const ok = /^([01]\d|2[0-3]):[0-5]\d$/;
  return ok.test(start) && ok.test(end) && start !== end;
}
