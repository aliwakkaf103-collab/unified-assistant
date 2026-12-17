import { captureAuthEpoch, isCurrentAuthEpoch } from "./api/authEpoch";

// Composer drafts live in localStorage, which is shared by everyone who uses
// this browser. Every key is scoped to the signed-in user id so another
// account on the same browser never sees (or inherits) someone else's draft.
// With no known user, nothing is read or written. Logout and session expiry KEEP the
// user's drafts so the same user finds the text again on the next sign-in (B117);
// a different account signing in on this browser wipes the previous account's drafts.
const PREFIX = "a30_conv_draft_";
const SCOPED = `${PREFIX}u_`;
let scope = "";
let scopeEpoch = 0;

const LAST_USER_KEY = "a30_draft_last_user";

export function setDraftScope(userId: string) {
  const next = String(userId || "").replace(/[^A-Za-z0-9-]/g, "");
  if (next === scope) return;
  scope = next;
  scopeEpoch += 1;
  if (!next) return;
  // Account switch: another user signed in here, so the previous user's drafts go.
  try {
    const last = localStorage.getItem(LAST_USER_KEY);
    if (last !== next) {
      if (last) purgeOtherUsers(next);
      localStorage.setItem(LAST_USER_KEY, next);
    }
  } catch { /* storage unavailable */ }
}

function purgeOtherUsers(keepUser: string) {
  const keep = `${SCOPED}${keepUser}_`;
  const names: string[] = [];
  for (let i = 0; i < localStorage.length; i++) {
    const n = localStorage.key(i);
    if (n && n.startsWith(PREFIX) && !n.startsWith(keep)) names.push(n);
  }
  names.forEach((n) => localStorage.removeItem(n));
}

function key(id: string | null | undefined): string {
  if (!scope) return "";
  try {
    // A newer sign-in in another tab may have invalidated this tab's draft scope.
    return localStorage.getItem(LAST_USER_KEY) === scope ? `${SCOPED}${scope}_${id || "new"}` : "";
  } catch { return ""; }
}

export function readDraft(id: string | null | undefined): string {
  const k = key(id);
  if (!k) return "";
  try { return localStorage.getItem(k) || ""; } catch { return ""; }
}

export function writeDraft(id: string | null | undefined, text: string) {
  const k = key(id);
  if (!k) return;
  try {
    if (text.trim()) localStorage.setItem(k, text);
    else localStorage.removeItem(k);
  } catch { /* storage unavailable: drafts simply don't persist */ }
}

export function removeDraft(id: string | null | undefined) {
  const k = key(id);
  if (!k) return;
  try { localStorage.removeItem(k); } catch { /* storage unavailable */ }
}

// Bind delayed work to the sign-in epoch that created it. A callback left in
// an old component must never read or write under a later sign-in's storage key.
export function captureDraftSession() {
  const epoch = scopeEpoch;
  const auth = captureAuthEpoch();
  const sameSession = () => Boolean(scope) && epoch === scopeEpoch && isCurrentAuthEpoch(auth);
  return {
    isCurrent: sameSession,
    read: (id: string | null | undefined) => sameSession() ? readDraft(id) : "",
    write: (id: string | null | undefined, text: string) => { if (sameSession()) writeDraft(id, text); },
    remove: (id: string | null | undefined) => { if (sameSession()) removeDraft(id); },
  };
}

// Remove drafts. keepScoped=true drops only the old unscoped keys (startup);
// otherwise every draft key goes (explicit wipe, e.g. logout from all devices).
export function purgeDrafts(keepScoped = false) {
  try {
    const names: string[] = [];
    for (let i = 0; i < localStorage.length; i++) {
      const n = localStorage.key(i);
      if (n && n.startsWith(PREFIX) && !(keepScoped && n.startsWith(SCOPED))) names.push(n);
    }
    names.forEach((n) => localStorage.removeItem(n));
  } catch { /* storage unavailable */ }
}

// W22: the composer text is written to storage while typing (debounced), not only on
// conversation switch, so a reload, a closed tab or a killed mobile PWA keeps the draft.
export const DRAFT_AUTOSAVE_MS = 400;

const flushers = new Set<() => void>();

// Explicit auth boundaries can preserve the last keystrokes before revoking the old session.
export function flushCurrentDraft(): void {
  for (const flush of flushers) flush();
}

// Flush the latest composer text when the page is hidden or unloaded. Returns a detach function.
export function attachDraftFlush(
  get: () => { id: string; text: string } | null, session = captureDraftSession(),
): () => void {
  if (typeof window === "undefined" || typeof document === "undefined") return () => {};
  const flush = () => {
    if (!session.isCurrent()) return;
    const latest = get();
    if (latest) session.write(latest.id, latest.text);
  };
  const onVis = () => { if (document.visibilityState === "hidden") flush(); };
  flushers.add(flush);
  window.addEventListener("pagehide", flush);
  document.addEventListener("visibilitychange", onVis);
  return () => {
    flushers.delete(flush);
    window.removeEventListener("pagehide", flush);
    document.removeEventListener("visibilitychange", onVis);
  };
}
