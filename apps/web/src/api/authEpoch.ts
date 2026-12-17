// Non-secret sign-in generation. Draft keys remain persistent per account;
// these snapshots only guard async work and detect stale pages across tabs.
export const AUTH_EPOCH_KEY = "a30_auth_session_generation";
let localEpoch = 0;

type AuthEpoch = Readonly<{ local: number; shared: string }>;

function sharedEpoch(): string {
  try { return localStorage.getItem(AUTH_EPOCH_KEY) || ""; }
  catch { return ""; }
}

export function captureAuthEpoch(): AuthEpoch {
  return { local: localEpoch, shared: sharedEpoch() };
}

export function isCurrentAuthEpoch(epoch: AuthEpoch): boolean {
  return epoch.local === localEpoch && epoch.shared === sharedEpoch();
}

export function advanceAuthEpoch(share = false): void {
  localEpoch += 1;
  if (!share) return;
  // This marker is not an auth token, and never authorizes a request.
  try { localStorage.setItem(AUTH_EPOCH_KEY, `${Date.now()}-${Math.random().toString(36).slice(2)}`); }
  catch { /* no cross-tab storage available */ }
}
