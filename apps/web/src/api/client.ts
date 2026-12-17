import { ERROR_COPY_BY_CODE, errorCopyFor } from "./errorCopy";
import { notifySessionExpired } from "./sessionExpiry";
import { advanceAuthEpoch, captureAuthEpoch, isCurrentAuthEpoch } from "./authEpoch";
import { hasCrossTabCookieLock, serializeCookieWrite } from "./sessionCookieLock";
import { reportApiFailure } from "../errorReporting";

const API_BASE = (import.meta.env.VITE_API_URL || "/api/v1").replace(/\/+$/, "");

// Cookie-only session. The web app and the API are same-origin behind the
// Cloudflare Pages proxy, so the API's HttpOnly session cookies are
// first-party and are sent with every request (credentials: "include"). No
// tokens are kept in localStorage: anything readable there is readable by
// any script on this origin, unlike HttpOnly cookies.
export interface AuthTokenSet {
  access_token?: string;
  refresh_token?: string;
  csrf_token?: string;
}

const AR_MESSAGES: Record<string, string> = {
  "Invalid credentials": "البريد الإلكتروني أو كلمة المرور غير صحيحة.",
  "Invalid or expired code": "الرمز غير صحيح أو منتهي الصلاحية.",
  "Email is already registered": "هذا البريد الإلكتروني مسجّل مسبقاً.",
  "Tenant slug is already taken": "معرّف المساحة مستخدم مسبقاً، جرّب معرّفاً آخر.",
  "Missing authentication token": "انتهت الجلسة، سجّل الدخول من جديد.",
  "Session has been revoked": "انتهت الجلسة، سجّل الدخول من جديد.",
  "Refresh token expired": "انتهت الجلسة، سجّل الدخول من جديد.",
  "Invalid or expired token": "انتهت الجلسة، سجّل الدخول من جديد.",
  "Access is temporarily restricted": "الوصول مقيّد مؤقتاً.",
  "Registration is temporarily closed": "التسجيل مغلق مؤقتاً.",
  "Missing or invalid CSRF token": "تعذّر التحقق من الطلب، حدّث الصفحة وأعد المحاولة.",
  "Gmail is not connected - complete the Google consent flow first": "Gmail غير مربوط بعد، أكمل الربط عبر Google أولاً.",
  "Request failed": "فشل الطلب، أعد المحاولة.",
};
const HAS_ARABIC = /[\u0600-\u06FF]/;
const NETWORK_MESSAGE = { ar: "تعذّر الاتصال بالخادم. تأكد من الإنترنت وأعد المحاولة.", en: "Unable to reach the server. Check your connection and retry." };

function currentLang(): "ar" | "en" {
  try {
    return window.localStorage.getItem("ai_pref_lang") === "en" ? "en" : "ar";
  } catch {
    return "ar";
  }
}

/** Error thrown when fetch itself fails (offline, DNS, CORS, aborted). */
function networkError(): ApiClientError {
  return new ApiClientError("NETWORK_ERROR", NETWORK_MESSAGE[currentLang()], 0);
}

/**
 * Turn any thrown value into text that is safe to show: API errors keep their
 * localized message, everything else (TypeError, DOMException, JSON parse
 * errors) becomes a generic localized message instead of raw English.
 */
export function friendlyError(err: unknown): string {
  const lang = currentLang();
  if (err instanceof ApiClientError) return err.message;
  const name = (err as { name?: string } | null)?.name;
  if (name === "NotAllowedError" || name === "SecurityError") {
    return lang === "ar" ? "ما في صلاحية للميكروفون. فعّلها من إعدادات المتصفح وجرّب مرة تانية." : "Microphone permission was denied. Allow it in browser settings and try again.";
  }
  if (name === "NotFoundError") {
    return lang === "ar" ? "ما لقيت ميكروفون على هالجهاز." : "No microphone was found on this device.";
  }
  if (err instanceof TypeError) return NETWORK_MESSAGE[lang];
  return lang === "ar" ? "صار خطأ غير متوقع، أعد المحاولة." : "An unexpected error occurred, please retry.";
}

export function localizeApiMessage(code: string, msg: string, status = 0): string {
  const lang = currentLang();
  if (lang === "en") {
    // Known server messages are safe to show as-is; everything else maps by
    // code or status. Unknown English server text is never shown.
    if (Object.prototype.hasOwnProperty.call(AR_MESSAGES, msg) && msg !== "Request failed") return msg;
    return errorCopyFor(code, status, "en");
  }
  // Known message, then code/status table. An Arabic message from the server
  // is kept only when the code is not in the table.
  if (AR_MESSAGES[msg] && msg !== "Request failed") return AR_MESSAGES[msg];
  if (ERROR_COPY_BY_CODE[code]) return ERROR_COPY_BY_CODE[code].ar;
  if (HAS_ARABIC.test(msg)) return msg;
  return errorCopyFor(code, status, "ar");
}

export class ApiClientError extends Error {
  readonly code: string;
  readonly status: number;

  constructor(code: string, message: string, status: number) {
    super(message);
    this.code = code;
    this.status = status;
  }
}

export interface ApiList<T = Record<string, unknown>> {
  items: T[];
  next_cursor?: string | null;
}

export function getCookie(name: string): string {
  const match = document.cookie.match(new RegExp(`(^| )${name}=([^;]+)`));
  return match ? decodeURIComponent(match[2]) : "";
}

function readableCsrfCookie(): string {
  try { return getCookie("ai_csrf_token"); }
  catch { return ""; }
}

// W12: session hint for boot gating. The API mirrors every ai_access_token
// set/clear onto this JS-readable cookie (apps/api/app/session_hint_mw.py), so
// a browser that never logged in sends zero authenticated boot requests
// instead of three that all 401. The hint is a UX optimization, never a
// security boundary: the server stays authoritative, and a stale hint costs
// one 401 cycle that clears it.
const SESSION_HINT_COOKIE = "a30_session_hint";

export function hasSessionHint(): boolean {
  try {
    return Boolean(getCookie(SESSION_HINT_COOKIE));
  } catch {
    return false;
  }
}

export function clearSessionHint(): void {
  try {
    document.cookie = `${SESSION_HINT_COOKIE}=; Max-Age=0; Path=/`;
  } catch {
    // Ignore: nothing readable to clear.
  }
}

function getPostHogHeaders(): Record<string, string> {
  if (typeof window === "undefined") return {};
  const distinctId = window.posthog?.get_distinct_id?.();
  const sessionId = window.posthog?.get_session_id?.();
  return {
    ...(typeof distinctId === "string" && distinctId ? { "X-POSTHOG-DISTINCT-ID": distinctId } : {}),
    ...(typeof sessionId === "string" && sessionId ? { "X-POSTHOG-SESSION-ID": sessionId } : {}),
  };
}

type Epoch = ReturnType<typeof captureAuthEpoch>;
const SESSION_SET_OR_CLEAR = new Set([
  "/auth/session", "/auth/logout", "/auth/email-code/verify", "/auth/google/exchange",
  "/auth/google/callback", "/auth/password-reset/confirm", "/auth/logout-all", "/auth/password/change",
]);
let refreshInFlight: { epoch: Epoch; result: Promise<boolean> } | null = null;

function supportsPilotSilentRefresh(): boolean {
  if (import.meta.env.VITE_REX_PILOT_SILENT_REFRESH !== "1") return false;
  try {
    return hasCrossTabCookieLock() && new URL(API_BASE, window.location.href).origin === window.location.origin;
  } catch { return false; }
}

async function tryRefreshSession(epoch: Epoch, csrfAtRequest: string): Promise<boolean> {
  requireCurrentSession(epoch);
  if (refreshInFlight && isCurrentAuthEpoch(refreshInFlight.epoch)) return refreshInFlight.result;
  if (import.meta.env.VITE_REX_PRIVATE_PILOT === "1" && !supportsPilotSilentRefresh()) return false;
  const result = serializeCookieWrite(async () => {
    requireCurrentSession(epoch);
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 15_000);
    try {
      const csrf = readableCsrfCookie();
      // Set-Cookie completion and browser cookie reads, not renderer storage,
      // tell the next cooperating tab that the shared cookies have rotated.
      if (csrfAtRequest && csrf && csrfAtRequest !== csrf) return true;
      const res = await fetch(`${API_BASE}/auth/refresh`, {
        method: "POST",
        credentials: "include",
        signal: controller.signal,
        headers: {
          "Content-Type": "application/json",
          ...(csrf ? { "X-CSRF-Token": csrf } : {}),
          ...getPostHogHeaders(),
        },
      });
      return res.ok;
    } catch {
      return false;
    } finally {
      clearTimeout(timer);
    }
  });
  refreshInFlight = { epoch, result };
  try { return await result; }
  finally { if (refreshInFlight?.result === result) refreshInFlight = null; }
}

async function safeFetch(input: string, init: RequestInit, epoch: Epoch): Promise<Response> {
  const method = String(init.method || "GET").toUpperCase();
  // Reads are idempotent: one quiet retry absorbs a dropped connection or a free-tier
  // cold start without surfacing a "can't reach the server" error. Writes never retry.
  const attempts = method === "GET" || method === "HEAD" ? 2 : 1;
  for (let attempt = 1; ; attempt += 1) {
    requireCurrentSession(epoch);
    try {
      return await fetch(input, init);
    } catch (err) {
      if ((err as { name?: string } | null)?.name === "AbortError") throw err;
      if (attempt >= attempts) {
        reportApiFailure(method, input, 0, "NETWORK_ERROR");
        throw networkError();
      }
      await new Promise((resolve) => setTimeout(resolve, 700));
    }
  }
}

// B033: GET /me is asked for three times in one boot (session check, loadAll, a subscriber panel
// summary). Keep the last good answer for 30 s. Any write clears it, so a profile or security change
// is never hidden; errors are never cached.
export const ME_CACHE_TTL_MS = 30_000;
let meCache: { at: number; value: unknown; epoch: ReturnType<typeof captureAuthEpoch> } | null = null;
let meCacheRevision = 0;

export function clearMeCache(): void {
  meCache = null;
  meCacheRevision += 1;
}

export function primeMeCache(value: unknown, now = Date.now()): void {
  meCache = { at: now, value, epoch: captureAuthEpoch() };
}

export async function apiFetchMe<T>(opts: { force?: boolean; now?: number } = {}): Promise<T> {
  const now = opts.now ?? Date.now();
  if (!opts.force && meCache && isCurrentAuthEpoch(meCache.epoch) && now - meCache.at < ME_CACHE_TTL_MS) return meCache.value as T;
  const epoch = captureAuthEpoch();
  const cacheRevision = meCacheRevision;
  const value = await apiFetch<T>("/me");
  requireCurrentSession(epoch);
  if (cacheRevision === meCacheRevision) primeMeCache(value, opts.now ?? Date.now());
  return value;
}

function sessionChangedError(): ApiClientError {
  return new ApiClientError("SESSION_CHANGED", currentLang() === "ar" ? "تغيّرت الجلسة." : "The session changed.", 0);
}

function requireCurrentSession(epoch: Epoch): void {
  if (!isCurrentAuthEpoch(epoch)) throw sessionChangedError();
}

function requireIdentifiedWriteRetry(epoch: Epoch, isMutating: boolean): void {
  // An older server or cross-origin cookie setup can give us no marker. A
  // read can retry but a private write waits for the user's deliberate retry.
  if (isMutating && !epoch.cookie) throw sessionChangedError();
}

export async function apiFetch<T>(path: string, init?: RequestInit, allowRetry = true): Promise<T> {
  const epoch = captureAuthEpoch();
  const method = (init?.method || "GET").toUpperCase();
  const cookieWrite = method === "POST" && SESSION_SET_OR_CLEAR.has(path);
  const directRefresh = method === "POST" && path === "/auth/refresh";
  if (directRefresh) {
    // Keep explicit callers on the guarded path rather than allowing a second
    // cookie writer outside the queue. The web client does not send a body.
    throw new ApiClientError("AUTH_REFRESH_INTERNAL", currentLang() === "ar" ? "أعد تسجيل الدخول." : "Please sign in again.", 0);
  }
  const startedWith = readableCsrfCookie();
  const run = () => apiFetchCore<T>(path, init, allowRetry, epoch, method, startedWith, cookieWrite);
  return cookieWrite ? serializeCookieWrite(run, init?.signal ?? undefined) : run();
}

async function apiFetchCore<T>(path: string, init: RequestInit | undefined, allowRetry: boolean, epoch: Epoch,
                               method: string, startedWith: string, cookieWrite: boolean): Promise<T> {
  requireCurrentSession(epoch);
  const isMutating = !["GET", "HEAD", "OPTIONS"].includes(method);
  if (isMutating) clearMeCache();
  const csrf = isMutating ? getCookie("ai_csrf_token") : "";

  const res = await safeFetch(`${API_BASE}${path}`, {
    ...init,
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...(csrf ? { "X-CSRF-Token": csrf } : {}),
      ...getPostHogHeaders(),
      ...(init?.headers || {}),
    },
  }, epoch);

  const wasCurrent = isCurrentAuthEpoch(epoch, cookieWrite && res.ok);
  // A successful HTTP response already handled its cookies in the browser.
  // Invalidate other tabs even if this tab stopped waiting or JSON is malformed.
  if (cookieWrite && res.ok) {
    advanceAuthEpoch(true);
    clearMeCache();
  }
  if (!wasCurrent) requireCurrentSession(epoch);
  if (res.status === 401 && allowRetry && !path.startsWith("/auth/")) {
    const refreshed = await tryRefreshSession(epoch, startedWith);
    requireCurrentSession(epoch);
    if (refreshed) {
      requireIdentifiedWriteRetry(epoch, isMutating);
      return apiFetch<T>(path, init, false);
    }
  }
  if (res.status === 401 && !path.startsWith("/auth/")) {
    notifySessionExpired();
  }

  type Payload = { data?: T; error?: { code?: string; message?: string }; message?: string };
  let payload = null as Payload | null;
  try {
    payload = (await res.json()) as Payload;
  } catch {
    // Non-JSON body (a proxy 502 page while the free-tier API wakes up).
    if (res.ok) throw new ApiClientError("INTERNAL_ERROR", localizeApiMessage("INTERNAL_ERROR", "Request failed", 500), 500);
  }

  if (res.status !== 401 && !(cookieWrite && res.ok)) requireCurrentSession(epoch);
  if (!res.ok) {
    const code = payload?.error?.code || "INTERNAL_ERROR";
    const msg = payload?.error?.message || payload?.message || "Request failed";
    reportApiFailure(method, path, res.status, code);
    throw new ApiClientError(code, localizeApiMessage(code, msg, res.status), res.status);
  }
  if (!payload) throw new ApiClientError("INTERNAL_ERROR", localizeApiMessage("INTERNAL_ERROR", "Request failed", 500), 500);

  return (payload.data !== undefined ? payload.data : (payload as unknown as T));
}

/**
 * Binary variant of apiFetch for endpoints that return raw bytes (e.g.
 * /chat/tts audio/wav). Same auth headers, CSRF and 401-refresh behavior;
 * error bodies are JSON, success bodies come back as a Blob.
 */
export async function apiFetchBlob(path: string, init?: RequestInit, allowRetry = true): Promise<Blob> {
  const epoch = captureAuthEpoch();
  const startedWith = readableCsrfCookie();
  const method = (init?.method || "GET").toUpperCase();
  const isMutating = !["GET", "HEAD", "OPTIONS"].includes(method);
  const csrf = isMutating ? getCookie("ai_csrf_token") : "";

  const res = await safeFetch(`${API_BASE}${path}`, {
    ...init,
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...(csrf ? { "X-CSRF-Token": csrf } : {}),
      ...getPostHogHeaders(),
      ...(init?.headers || {}),
    },
  }, epoch);

  requireCurrentSession(epoch);
  if (res.status === 401 && allowRetry && !path.startsWith("/auth/")) {
    const refreshed = await tryRefreshSession(epoch, startedWith);
    requireCurrentSession(epoch);
    if (refreshed) {
      requireIdentifiedWriteRetry(epoch, isMutating);
      return apiFetchBlob(path, init, false);
    }
  }
  if (res.status === 401 && !path.startsWith("/auth/")) {
    notifySessionExpired();
  }

  if (!res.ok) {
    let code = "INTERNAL_ERROR";
    let msg = "Request failed";
    try {
      const payload = (await res.json()) as { error?: { code?: string; message?: string }; message?: string };
      code = payload?.error?.code || code;
      msg = payload?.error?.message || payload?.message || msg;
    } catch {
      // Non-JSON error body; keep defaults.
    }
    reportApiFailure(method, path, res.status, code);
    throw new ApiClientError(code, localizeApiMessage(code, msg, res.status), res.status);
  }

  const blob = await res.blob();
  requireCurrentSession(epoch);
  return blob;
}

/**
 * Idempotency key that also works on older Android WebViews, where
 * crypto.randomUUID (Chrome 92+) is missing and calling it threw a TypeError
 * that surfaced as "Unable to reach the server".
 */
export function newIdempotencyKey(): string {
  const g = globalThis as { crypto?: Crypto };
  if (g.crypto && typeof g.crypto.randomUUID === "function") return g.crypto.randomUUID();
  const bytes = new Uint8Array(16);
  if (g.crypto && typeof g.crypto.getRandomValues === "function") g.crypto.getRandomValues(bytes);
  else for (let i = 0; i < 16; i++) bytes[i] = Math.floor(Math.random() * 256);
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const h = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
}
