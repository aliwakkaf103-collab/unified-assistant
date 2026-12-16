// Composer drafts live in localStorage, which is shared by everyone who uses
// this browser. Every key is scoped to the signed-in user id so another
// account on the same browser never sees (or inherits) someone else's draft.
// With no known user, nothing is read or written. Logout and session expiry KEEP the
// user's drafts so the same user finds the text again on the next sign-in (B117);
// a different account signing in on this browser wipes the previous account's drafts.
const PREFIX = "a30_conv_draft_";
const SCOPED = `${PREFIX}u_`;
let scope = "";

const LAST_USER_KEY = "a30_draft_last_user";

export function setDraftScope(userId: string) {
  const next = String(userId || "").replace(/[^A-Za-z0-9-]/g, "");
  if (next === scope) return;
  scope = next;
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
  return scope ? `${SCOPED}${scope}_${id || "new"}` : "";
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

// Flush the latest composer text when the page is hidden or unloaded. Returns a detach function.
export function attachDraftFlush(get: () => { id: string; text: string }): () => void {
  if (typeof window === "undefined" || typeof document === "undefined") return () => {};
  const flush = () => {
    const { id, text } = get();
    writeDraft(id, text);
  };
  const onVis = () => { if (document.visibilityState === "hidden") flush(); };
  window.addEventListener("pagehide", flush);
  document.addEventListener("visibilitychange", onVis);
  return () => {
    window.removeEventListener("pagehide", flush);
    document.removeEventListener("visibilitychange", onVis);
  };
}
