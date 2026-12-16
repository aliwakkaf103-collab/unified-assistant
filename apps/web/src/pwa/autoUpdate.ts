/**
 * Auto-update on a new build (the owner's report, 2026-12-05: new deploys needed 2-3 manual
 * reloads on the phone). When the app learns the server now serves a newer bundle it
 * shows a short "updating" note and reloads ONCE. The reload is loop-protected: if the
 * last auto-reload was less than the cooldown ago, we do not reload again (the manual
 * banner stays as the fallback), so a bad deploy can never throw the phone into a
 * reload loop.
 */
const KEY = "a30_auto_reload_ts";
export const AUTO_RELOAD_COOLDOWN_MS = 60000;

export function shouldAutoReload(now: number, last: number | null, cooldownMs: number = AUTO_RELOAD_COOLDOWN_MS): boolean {
  return last === null || now - last > cooldownMs;
}

export function readLastReload(storage: Pick<Storage, "getItem">): number | null {
  try {
    const v = storage.getItem(KEY);
    const n = v ? Number(v) : NaN;
    return Number.isFinite(n) ? n : null;
  } catch {
    return null;
  }
}

export function stampReload(storage: Pick<Storage, "setItem">, now: number = Date.now()): void {
  try {
    storage.setItem(KEY, String(now));
  } catch {
    // Storage blocked: the cooldown simply falls back to the manual banner.
  }
}

/** Drop the app-shell caches so the coming reload's navigation cannot be served stale. */
export async function clearShellCaches(): Promise<void> {
  try {
    if (typeof caches === "undefined") return;
    const keys = await caches.keys();
    await Promise.all(keys.filter((k) => k.startsWith("a30-shell-")).map((k) => caches.delete(k)));
  } catch {
    // Cache API unavailable or denied: the network-first worker still saves us.
  }
}
