// Rex-only handoff from a password-setup URL fragment to the sign-in screen.
// The server owns validation, expiration and single-use enforcement. Never log,
// persist or pass a raw credential in an event, query string or network request here.
let pendingToken = "";
type SetupState = Readonly<{ revision: number; kind: "none" | "valid" | "invalid" }>;
let setupState: SetupState = { revision: 0, kind: "none" };

export function getRexPasswordSetupState(): SetupState { return setupState; }

function setState(kind: SetupState["kind"]): void {
  setupState = { revision: setupState.revision + 1, kind };
  listeners.forEach((listener) => listener());
}

export function dismissRexPasswordSetup(): void {
  pendingToken = "";
  setState("none");
}
const listeners = new Set<() => void>();

export function subscribeRexPasswordSetup(listener: () => void): () => void {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}

export function peekRexPasswordSetupToken(): string { return pendingToken; }

export function takeRexPasswordSetupToken(): string {
  const token = pendingToken;
  pendingToken = "";
  return token;
}

export function installRexPasswordSetupHandoff(w: Window): () => void {
  function capture(event?: HashChangeEvent): void {
    const fragment = w.location.hash;
    const hasSetupFragment = (url: string) => {
      const start = url.indexOf("#");
      return start >= 0 && url.startsWith("#reset?", start);
    };
    // Two navigations can queue two events before the first listener runs.
    // Suppress any raw event with a credential in either URL, even if current
    // history already points elsewhere or the fragment was already scrubbed.
    if (event && (hasSetupFragment(event.oldURL) || hasSetupFragment(event.newURL))) event.stopImmediatePropagation();
    if (!fragment.startsWith("#reset?")) return;
    // The browser event itself also carries the previous and new URL. Do not
    // let later listeners inspect the raw event even after the address is clean.
    event?.stopImmediatePropagation();
    const matches = new URLSearchParams(fragment.slice(7)).getAll("token");
    // Scrub before notifying anyone. Preserve existing URL path/query and history state.
    w.history.replaceState(w.history.state, w.document.title, w.location.pathname + w.location.search);
    pendingToken = matches.length === 1 && /^[A-Za-z0-9_-]{32,256}$/.test(matches[0]) ? matches[0] : "";
    setState(pendingToken ? "valid" : "invalid");
  }

  // Installed before analytics, so this also runs first on a later hash-only navigation.
  w.addEventListener("hashchange", capture, { capture: true });
  capture();
  return () => w.removeEventListener("hashchange", capture, true);
}
