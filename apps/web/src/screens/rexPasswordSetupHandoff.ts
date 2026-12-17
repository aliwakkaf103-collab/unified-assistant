// Rex-only handoff from a password-setup URL fragment to the sign-in screen.
// The server owns validation, expiration and single-use enforcement. Never log,
// persist or pass a raw credential in an event, query string or network request here.
let pendingToken = "";
const listeners = new Set<() => void>();

export function subscribeRexPasswordSetup(listener: () => void): () => void {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}

export function takeRexPasswordSetupToken(): string {
  const token = pendingToken;
  pendingToken = "";
  return token;
}

export function installRexPasswordSetupHandoff(w: Window): () => void {
  function capture(event?: HashChangeEvent): void {
    const fragment = w.location.hash;
    if (!fragment.startsWith("#reset?")) return;
    // The browser event itself also carries the previous and new URL. Do not
    // let later listeners inspect the raw event even after the address is clean.
    event?.stopImmediatePropagation();
    const matches = new URLSearchParams(fragment.slice(7)).getAll("token");
    // Scrub before notifying anyone. Preserve existing URL path/query and history state.
    w.history.replaceState(w.history.state, w.document.title, w.location.pathname + w.location.search);
    pendingToken = matches.length === 1 && /^[A-Za-z0-9_-]{32,256}$/.test(matches[0]) ? matches[0] : "";
    if (pendingToken) listeners.forEach((listener) => listener());
  }

  // Installed before analytics, so this also runs first on a later hash-only navigation.
  w.addEventListener("hashchange", capture, { capture: true });
  capture();
  return () => w.removeEventListener("hashchange", capture, true);
}
