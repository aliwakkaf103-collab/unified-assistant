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
    removeIfUnchanged: (id: string, expected: string) => {
      if (!sameSession()) return;
      const stored = key(id);
      if (!stored) return;
      try { if (localStorage.getItem(stored) === expected) localStorage.removeItem(stored); }
      catch { /* unverified or unavailable storage is not safe to clear */ }
    },
    moveNewDraft: (id: string, expected: string) => {
      if (!sameSession() || !/^[A-Za-z0-9-]+$/.test(id) || id === "new") return false;
      const from = key("new"), to = key(id);
      if (!expected.trim()) return !readDraft(id); // attachment-only: no text to migrate
      if (!from || !to) return false;
      try {
        const existing = localStorage.getItem(to);
        if (existing !== null && existing !== expected) return false;
        if (existing !== expected) localStorage.setItem(to, expected);
        // Quota errors, dropped writes and conflicting snapshots must not erase
        // the recoverable source. localStorage does not give us a cross-tab CAS.
        if (!sameSession() || localStorage.getItem(to) !== expected) return false;
        if (localStorage.getItem(from) === expected) {
          try { localStorage.removeItem(from); } catch { /* confirmed destination beats destructive cleanup */ }
        }
        return true;
      } catch { return false; }
    },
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
