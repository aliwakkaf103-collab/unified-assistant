import { captureEvent } from "./analytics";

// Failure reporting with no PII. Events carry only coarse, non-user data:
// kind, error class name, HTTP status, API error code, method and a path with
// ids and query removed. Never the message, stack, headers, body or user id.
// Sink: PostHog (queued by the analytics stub until it loads) plus a console line.
const MAX_EVENTS_PER_SESSION = 20;
let sent = 0;
const seen = new Set<string>();

export type ErrorKind = "window_error" | "unhandled_rejection" | "render" | "api_failure";

export interface SafeErrorInfo {
  name?: string;
  status?: number;
  code?: string;
  method?: string;
  path?: string;
  online?: boolean;
}

const ID_SEGMENT = /^(?:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|\d+|[0-9a-f]{16,})$/i;

/** Drop query/hash and replace id-like segments, so paths never carry user data. */
export function normalizePath(path: string): string {
  const clean = path.replace(/^https?:\/\/[^/]+/i, "").split(/[?#]/)[0];
  return clean.split("/").map((seg) => (ID_SEGMENT.test(seg) ? ":id" : seg)).join("/");
}

function errorName(err: unknown): string {
  const name = (err as { name?: unknown } | null)?.name;
  return typeof name === "string" && /^[A-Za-z]{1,40}$/.test(name) ? name : "Error";
}

export function reportError(kind: ErrorKind, info: SafeErrorInfo = {}): void {
  const payload: Record<string, unknown> = { kind };
  if (info.name) payload.error_name = info.name;
  if (typeof info.status === "number") payload.status = info.status;
  if (info.code && /^[A-Z_]{1,40}$/.test(info.code)) payload.code = info.code;
  if (info.method) payload.method = info.method.toUpperCase();
  if (info.path) payload.path = normalizePath(info.path);
  if (typeof info.online === "boolean") payload.online = info.online;
  const fingerprint = JSON.stringify(payload);
  if (seen.has(fingerprint) || sent >= MAX_EVENTS_PER_SESSION) return;
  seen.add(fingerprint);
  sent += 1;
  console.warn("[a30:error]", fingerprint);
  try {
    captureEvent("web_error", payload);
  } catch {
    // Reporting must never throw into the app.
  }
}

/** Only server faults and unreachable-server cases; 4xx are expected user-level outcomes. */
export function reportApiFailure(method: string, path: string, status: number, code?: string): void {
  if (status !== 0 && status < 500) return;
  reportError("api_failure", { method, path, status, code, online: typeof navigator === "undefined" ? undefined : navigator.onLine });
}

let installed = false;

export function installGlobalErrorReporting(): void {
  if (installed || typeof window === "undefined") return;
  installed = true;
  window.addEventListener("error", (event) => {
    reportError("window_error", { name: errorName(event.error) });
  });
  window.addEventListener("unhandledrejection", (event) => {
    reportError("unhandled_rejection", { name: errorName(event.reason) });
  });
}

export function resetErrorReportingForTests(): void {
  sent = 0;
  seen.clear();
  installed = false;
}
