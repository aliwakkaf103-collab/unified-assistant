import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MIN_CHECK_GAP_MS, PERIODIC_CHECK_MS, RESUME_CHECK_EVENTS, watchNewBuild } from "../../src/pwa/registerServiceWorker";

function fakeWin() {
  const listeners = new Map<string, Set<() => void>>();
  return {
    addEventListener: (t: string, f: () => void) => { (listeners.get(t) ?? listeners.set(t, new Set()).get(t)!).add(f); },
    removeEventListener: (t: string, f: () => void) => { listeners.get(t)?.delete(f); },
    fire: (t: string) => listeners.get(t)?.forEach((f) => f()),
    setTimeout: globalThis.setTimeout,
    clearTimeout: globalThis.clearTimeout,
    setInterval: globalThis.setInterval,
    clearInterval: globalThis.clearInterval,
  };
}
function fakeDoc(state: "visible" | "hidden" = "visible") {
  const listeners = new Set<() => void>();
  return {
    visibilityState: state,
    addEventListener: (_t: string, f: () => void) => listeners.add(f),
    removeEventListener: (_t: string, f: () => void) => listeners.delete(f),
    fireVisible: () => listeners.forEach((f) => f()),
  };
}

describe("watchNewBuild: update check on every reopen (Ali 2026-12-05)", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("checks once shortly after start", () => {
    const win = fakeWin(); const doc = fakeDoc(); const check = vi.fn();
    watchNewBuild(win as never, doc as never, check);
    vi.advanceTimersByTime(3999);
    expect(check).not.toHaveBeenCalled();
    vi.advanceTimersByTime(2);
    expect(check).toHaveBeenCalledTimes(1);
  });

  it("every resume signal triggers a check", () => {
    const win = fakeWin(); const doc = fakeDoc(); const check = vi.fn();
    watchNewBuild(win as never, doc as never, check);
    RESUME_CHECK_EVENTS.forEach((ev, i) => {
      win.fire(ev);
      expect(check, ev).toHaveBeenCalledTimes(i + 1);
      vi.advanceTimersByTime(MIN_CHECK_GAP_MS + 1);
    });
    expect(check).toHaveBeenCalledTimes(RESUME_CHECK_EVENTS.length);
  });

  it("hidden -> visible triggers a check; staying hidden does not", () => {
    const win = fakeWin(); const doc = fakeDoc(); const check = vi.fn();
    watchNewBuild(win as never, doc as never, check);
    (doc as { visibilityState: string }).visibilityState = "hidden";
    doc.fireVisible();
    expect(check).not.toHaveBeenCalled();
    (doc as { visibilityState: string }).visibilityState = "visible";
    doc.fireVisible();
    expect(check).toHaveBeenCalledTimes(1);
  });

  it("event bursts inside the gap collapse into one check", () => {
    const win = fakeWin(); const doc = fakeDoc(); const check = vi.fn();
    watchNewBuild(win as never, doc as never, check);
    win.fire("pageshow"); win.fire("focus"); doc.fireVisible(); win.fire("online");
    expect(check).toHaveBeenCalledTimes(1);
  });

  it("the periodic timer checks while visible and pauses while hidden", () => {
    const win = fakeWin(); const doc = fakeDoc(); const check = vi.fn();
    watchNewBuild(win as never, doc as never, check);
    // first check at 4s, then the interval at 120s
    vi.advanceTimersByTime(PERIODIC_CHECK_MS + MIN_CHECK_GAP_MS);
    expect(check).toHaveBeenCalledTimes(2);
    (doc as { visibilityState: string }).visibilityState = "hidden";
    vi.advanceTimersByTime(PERIODIC_CHECK_MS * 3);
    expect(check).toHaveBeenCalledTimes(2);
  });

  it("detach removes every listener and timer", () => {
    const win = fakeWin(); const doc = fakeDoc(); const check = vi.fn();
    const detach = watchNewBuild(win as never, doc as never, check);
    detach();
    vi.advanceTimersByTime(PERIODIC_CHECK_MS * 2);
    for (const ev of RESUME_CHECK_EVENTS) win.fire(ev);
    doc.fireVisible();
    expect(check).not.toHaveBeenCalled();
  });
});
