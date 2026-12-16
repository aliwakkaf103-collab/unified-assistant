/**
 * Registers /sw.js in production builds only (caching dev assets would fight
 * Vite's HMR). Failures are swallowed: the app must work identically with no
 * service worker.
 *
 * W18: the worker takes over at once (skipWaiting + clients.claim), but the open page keeps
 * running the old JS bundle. When a controller change happens on a page that already had a
 * controller, the page is stale: announce it with the SW_UPDATE_EVENT so the app can offer a reload.
 */
export const SW_UPDATE_EVENT = "a30:sw-update";

type Container = Pick<ServiceWorkerContainer, "controller" | "addEventListener" | "removeEventListener">;

/** Calls onUpdate when a new worker takes control of a page that was already controlled. Returns a detach function. */
export function watchServiceWorkerUpdate(sw: Container, onUpdate: () => void): () => void {
  let hadController = !!sw.controller;
  const onChange = () => {
    if (hadController) onUpdate();
    hadController = true;
  };
  sw.addEventListener("controllerchange", onChange);
  return () => sw.removeEventListener("controllerchange", onChange);
}

/** The hashed entry bundle path (/assets/index-XXXX.js) referenced by an index.html text, or "". */
export function entryBundle(html: string): string {
  const m = /<script[^>]+src="([^"]*\/assets\/[^"]+\.js)"/i.exec(html);
  return m ? m[1] : "";
}

/**
 * Deploys change the hashed bundle but not /sw.js, so the worker never updates by itself.
 * Compare the bundle this page runs with the one the server's index.html now points to.
 */
export async function newBuildAvailable(doc: Document = document, fetchFn: typeof fetch = fetch): Promise<boolean> {
  const current = doc.querySelector('script[type="module"][src*="/assets/"]')?.getAttribute("src") || "";
  if (!current) return false;
  try {
    const res = await fetchFn(`/index.html?__a30v=${Date.now()}`, { cache: "no-store" });
    if (!res.ok) return false;
    const next = entryBundle(await res.text());
    return !!next && next !== current;
  } catch {
    return false;
  }
}

export function registerServiceWorker(): void {
  if (!import.meta.env.PROD) return;
  if (typeof navigator === "undefined" || !("serviceWorker" in navigator)) return;
  watchServiceWorkerUpdate(navigator.serviceWorker, () => window.dispatchEvent(new Event(SW_UPDATE_EVENT)));
  window.addEventListener("load", () => {
    navigator.serviceWorker
      .register("/sw.js")
      .then((reg) => {
        const check = () => {
          void reg.update().catch(() => {});
          void newBuildAvailable().then((yes) => { if (yes) window.dispatchEvent(new Event(SW_UPDATE_EVENT)); });
        };
        watchNewBuild(window, document, check);
      })
      .catch(() => {
        // Unsupported scope, blocked by the browser, or offline first load:
        // the app still works, just without shell caching.
      });
  });
}

// the owner (2026-12-05): the phone must notice a new deploy on EVERY reopen, not only after a
// Back-exit restart. Home/recents just resumes the old page, so we check on every resume
// signal the platform gives us, plus a slow timer while the app is open. WebView.onPause()
// does not pause JavaScript, so the timer keeps covering phones whose WebView never fires
// visibilitychange. The gap guard collapses event bursts (pageshow+focus+visibilitychange
// fire together) into one fetch.
export const RESUME_CHECK_EVENTS = ["focus", "pageshow", "online", "a30:app-resume"] as const;
export const PERIODIC_CHECK_MS = 120000;
export const MIN_CHECK_GAP_MS = 5000;
const FIRST_CHECK_DELAY_MS = 4000;

type CheckWindow = Pick<Window, "addEventListener" | "removeEventListener" | "setTimeout" | "clearTimeout" | "setInterval" | "clearInterval">;
type CheckDocument = Pick<Document, "visibilityState" | "addEventListener" | "removeEventListener">;

/** Runs check on first-open, every resume signal, and periodically while visible. Returns a detach function. */
export function watchNewBuild(win: CheckWindow, doc: CheckDocument, check: () => void, now: () => number = Date.now): () => void {
  let lastCheck = 0;
  const throttled = () => {
    const t = now();
    if (t - lastCheck < MIN_CHECK_GAP_MS) return;
    lastCheck = t;
    check();
  };
  const timer = win.setTimeout(throttled, FIRST_CHECK_DELAY_MS);
  const onVisible = () => {
    if (doc.visibilityState === "visible") throttled();
  };
  doc.addEventListener("visibilitychange", onVisible);
  for (const ev of RESUME_CHECK_EVENTS) win.addEventListener(ev, throttled);
  const interval = win.setInterval(() => {
    if (doc.visibilityState === "visible") throttled();
  }, PERIODIC_CHECK_MS);
  return () => {
    win.clearTimeout(timer);
    win.clearInterval(interval);
    doc.removeEventListener("visibilitychange", onVisible);
    for (const ev of RESUME_CHECK_EVENTS) win.removeEventListener(ev, throttled);
  };
}
