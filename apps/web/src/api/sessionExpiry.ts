// Fired by the API client when a non-auth request still gets 401 after a
// refresh attempt: the session is really gone. App listens and returns to the
// login screen instead of leaving the user on stale data with failing writes.
export const SESSION_EXPIRED_EVENT = "a30:session-expired";

export function notifySessionExpired(): void {
  try {
    window.dispatchEvent(new CustomEvent(SESSION_EXPIRED_EVENT));
  } catch {
    // No window (SSR/tests without DOM): nothing to notify.
  }
}
