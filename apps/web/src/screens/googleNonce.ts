import { safeGet, safeRemove, safeSet } from "../safeStorage";
// Browser half of the Google sign-in login-CSRF binding (PKCE-style, cookie-free).
// A random nonce stays in this browser's localStorage; only its sha256 goes to the API.
// The one-time ticket the API hands back can only be redeemed with the nonce.
const KEY = "a30_google_nonce";
const TTL_MS = 10 * 60 * 1000;

function hex(bytes: Uint8Array): string {
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

export async function sha256Hex(text: string): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return hex(new Uint8Array(digest));
}

/** Create and remember a fresh nonce; returns its challenge (hex sha256) for /auth/google/start. */
export async function beginGoogleNonce(now: number = Date.now()): Promise<string> {
  const nonce = hex(crypto.getRandomValues(new Uint8Array(32)));
  safeSet(KEY, JSON.stringify({ nonce, at: now }));
  return sha256Hex(nonce);
}

/** Read and clear the remembered nonce (single use). Null when missing or older than 10 minutes. */
export function takeGoogleNonce(now: number = Date.now()): string | null {
  const raw = safeGet(KEY);
  safeRemove(KEY);
  if (!raw) return null;
  try {
    const { nonce, at } = JSON.parse(raw) as { nonce?: string; at?: number };
    if (!nonce || typeof at !== "number" || now - at > TTL_MS) return null;
    return nonce;
  } catch {
    return null;
  }
}

/** The Android app adds A30AndroidApp/<version> to the WebView user agent. */
export function isAndroidApp(ua: string = typeof navigator === "undefined" ? "" : navigator.userAgent): boolean {
  return /\bA30AndroidApp\//.test(ua);
}

/** /auth/google/start path; the app flag makes the server hand the ticket back through the a30app:// link. */
export function googleStartPath(cn: string, ua?: string): string {
  return `/auth/google/start?cn=${cn}${isAndroidApp(ua) ? "&app=1" : ""}`;
}
