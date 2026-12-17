// Cookie writes can happen inside the browser before JS sees a fetch result.
// Serialize cooperating same-origin tabs at the request, not just at the UI.
const NAME = "a30-session-cookie-write-v1";
let localTail: Promise<void> = Promise.resolve();

function webLocks(): LockManager | undefined {
  return typeof navigator === "undefined" ? undefined : navigator.locks;
}

export function hasCrossTabCookieLock(): boolean {
  return typeof webLocks()?.request === "function";
}

export function serializeCookieWrite<T>(write: () => Promise<T>, signal?: AbortSignal): Promise<T> {
  const locks = webLocks();
  if (locks?.request) return locks.request(NAME, { signal }, write) as Promise<T>;
  // Legacy clients get only same-document ordering. The private pilot disables
  // silent refresh without a cross-tab lock instead of claiming equivalent safety.
  const result = localTail.then(write);
  localTail = result.then(() => undefined, () => undefined);
  return result;
}
