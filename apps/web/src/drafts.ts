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
  const slot = id || "new";
  if (!scope || !/^[A-Za-z0-9-]+$/.test(slot)) return "";
  try {
    // A newer sign-in in another tab may have invalidated this tab's draft scope.
    return localStorage.getItem(LAST_USER_KEY) === scope ? `${SCOPED}${scope}_${slot}` : "";
  } catch { return ""; }
}

// Old drafts remain readable under their original key. New editors write only
// their own revision record. A cleanup marker covers an exact revision, never
// overwrites/removes a different tab's data, and survives page expiry.
export type DraftSnapshot = Readonly<{ tick: number; writer: string; text: string }>;
export type DraftMove = "moved" | "sourceChanged" | "destinationUncertain" | "cleanupUncertain";
const empty: DraftSnapshot = { tick: 0, writer: "", text: "" };
let revisionTick = 0;

function compare(a: DraftSnapshot, b: DraftSnapshot): number {
  return a.tick - b.tick || (a.writer < b.writer ? -1 : a.writer > b.writer ? 1 : 0);
}

export function sameDraft(a: DraftSnapshot | null, b: DraftSnapshot | null): boolean {
  return a !== null && b !== null && a.tick === b.tick && a.writer === b.writer && a.text === b.text;
}

function parse(raw: string | null): DraftSnapshot | null {
  if (raw === null) return null;
  try {
    const data = JSON.parse(raw) as Partial<DraftSnapshot> | null;
    if (!data || !Number.isSafeInteger(data.tick) || (data.tick ?? -1) < 0 ||
        typeof data.writer !== "string" || typeof data.text !== "string") return null;
    return data as DraftSnapshot;
  } catch { return null; }
}

function inspect(id: string | null | undefined): DraftSnapshot | null {
  const base = key(id);
  if (!base) return null;
  try {
    const legacy = localStorage.getItem(base);
    const records: DraftSnapshot[] = legacy === null ? [] : [{ ...empty, text: legacy }];
    const clears: DraftSnapshot[] = [];
    const prefix = `${base}|`;
    for (let i = 0; i < localStorage.length; i++) {
      const entry = localStorage.key(i);
      if (!entry?.startsWith(prefix)) continue;
      const suffix = entry.slice(prefix.length);
      if (!suffix.startsWith("draft|") && !suffix.startsWith("clear|")) continue;
      const row = parse(localStorage.getItem(entry));
      if (!row) return null;
      (suffix.startsWith("draft|") ? records : clears).push(row);
    }
    const visible = records.filter((row) => !clears.some((mark) => row.tick === 0 || mark.tick === 0
      ? sameDraft(row, mark) : row.tick === mark.tick && row.writer === mark.writer)).sort(compare);
    return visible[visible.length - 1] || empty;
  } catch { return null; }
}

function storeRevision(k: string, snapshot: DraftSnapshot): boolean {
  const value = JSON.stringify(snapshot);
  try {
    localStorage.setItem(k, value);
    return localStorage.getItem(k) === value;
  } catch { return false; }
}

function nextSnapshot(previous: DraftSnapshot | null, writer: string, text: string): DraftSnapshot {
  const clock = typeof performance === "undefined" ? Date.now() * 1000 : Math.floor((performance.timeOrigin + performance.now()) * 1000);
  revisionTick = Math.max(Number.isSafeInteger(clock) ? clock : Date.now() * 1000, revisionTick + 1, (previous?.tick ?? 0) + 1);
  return { tick: revisionTick, writer, text };
}

function newWriter(): string {
  try { return crypto.randomUUID(); }
  catch { return `${Date.now()}-${Math.random().toString(36).slice(2)}-${Math.random().toString(36).slice(2)}`; }
}

// Serialize competing structural moves between cooperating tabs. Ordinary input
// stays synchronous and independently recoverable; a move only masks the exact
// source revision it inspected, even if another edit lands while it is moving.
async function withDraftMove<T>(owner: string, run: () => T): Promise<T> {
  if (typeof navigator !== "undefined" && navigator.locks?.request)
    return navigator.locks.request(`a30-draft-move:${owner}`, run);
  return run();
}

export function captureDraftSession() {
  const epoch = scopeEpoch;
  const owner = scope;
  const auth = captureAuthEpoch();
  const writer = newWriter();
  const sameSession = () => Boolean(scope) && epoch === scopeEpoch && isCurrentAuthEpoch(auth);
  const snapshot = (id: string | null | undefined) => sameSession() ? inspect(id) : null;
  const clear = (id: string, expected: DraftSnapshot): boolean => {
    const base = key(id);
    if (!sameSession() || !base) return false;
    if (expected.tick === 0 && !expected.text) return true;
    const mark = expected.tick === 0 ? expected : { ...expected, text: "" };
    return storeRevision(`${base}|clear|${writer}|${expected.tick}|${expected.writer}`, mark);
  };
  return {
    isCurrent: sameSession,
    read: (id: string | null | undefined) => snapshot(id)?.text ?? "",
    snapshot,
    write: (id: string | null | undefined, text: string): DraftSnapshot | null => {
      const base = key(id);
      if (!sameSession() || !base) return null;
      const record = nextSnapshot(inspect(id), writer, text);
      return storeRevision(`${base}|draft|${writer}`, record) ? record : null;
    },
    removeIfUnchanged: (id: string, expected: DraftSnapshot) => {
      if (!sameDraft(snapshot(id), expected)) return false;
      // Retains newer revisions even if they arrive after the compare. No
      // read-then-delete of a shared record, and uncertain writes are preserved.
      if (expected.tick === 0 && !expected.text) return true;
      const latest = clear(id, expected) ? snapshot(id) : null;
      return latest !== null && !sameDraft(latest, expected) && !latest.text;
    },
    recoverExact: (id: string, expected: DraftSnapshot): DraftSnapshot | null => {
      const base = key(id);
      if (!sameSession() || !base || !expected.text) return null;
      try {
        if (expected.tick === 0 && localStorage.getItem(base) === expected.text) return expected;
        for (let i = 0; i < localStorage.length; i++) {
          const stored = localStorage.key(i);
          if (stored?.startsWith(`${base}|draft|`) && sameDraft(parse(localStorage.getItem(stored)), expected)) return expected;
        }
        return null;
      } catch { return null; }
    },
    pruneAcknowledgedCopy: (id: string, expected: DraftSnapshot) => {
      const base = key(id);
      if (!sameSession() || !base) return;
      const owned = `${base}|draft|${writer}`;
      try {
        if (sameDraft(parse(localStorage.getItem(owned)), expected)) localStorage.removeItem(owned);
      } catch { /* keep a recoverable copy rather than retry uncertain cleanup */ }
    },
    moveNewDraft: async (id: string, expected: DraftSnapshot, stillOwns: () => boolean): Promise<DraftMove> => {
      if (!/^[A-Za-z0-9-]+$/.test(id) || id === "new") return "destinationUncertain";
      try {
        return await withDraftMove(owner, () => {
          if (!stillOwns() || !sameDraft(snapshot("new"), expected)) return "sourceChanged";
          const base = key(id), other = snapshot(id);
          if (!base || !other || other.text) return "destinationUncertain";
          if (!expected.text.trim()) return "moved";
          // Keep the copied revision's order. A later independent destination
          // edit still wins, even if its journal became visible after this write.
          if (!storeRevision(`${base}|draft|${writer}`, expected) || !sameDraft(snapshot(id), expected))
            return "destinationUncertain";
          if (!stillOwns() || !sameDraft(snapshot("new"), expected)) return "cleanupUncertain";
          if (!clear("new", expected) || !sameDraft(snapshot("new"), empty) || !sameDraft(snapshot(id), expected))
            return "cleanupUncertain";
          return "moved";
        });
      } catch { return "destinationUncertain"; }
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
