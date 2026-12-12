import { describe, expect, it, vi } from "vitest";
import { watchServiceWorkerUpdate } from "../../src/pwa/registerServiceWorker";

function fakeSw(controller: unknown) {
  const l = new Set<() => void>();
  return {
    controller,
    addEventListener: (_t: string, f: () => void) => { l.add(f); },
    removeEventListener: (_t: string, f: () => void) => { l.delete(f); },
    fire: () => l.forEach((f) => f()),
    size: () => l.size,
  };
}

describe("W18 service worker update prompt", () => {
  it("first install (no controller yet) does not prompt", () => {
    const sw = fakeSw(null);
    const cb = vi.fn();
    watchServiceWorkerUpdate(sw as never, cb);
    sw.fire(); // clients.claim() after first install
    expect(cb).not.toHaveBeenCalled();
    sw.fire(); // a real update afterwards
    expect(cb).toHaveBeenCalledTimes(1);
  });
  it("a page that already had a controller prompts on controller change", () => {
    const sw = fakeSw({});
    const cb = vi.fn();
    const detach = watchServiceWorkerUpdate(sw as never, cb);
    sw.fire();
    expect(cb).toHaveBeenCalledTimes(1);
    detach();
    expect(sw.size()).toBe(0);
    sw.fire();
    expect(cb).toHaveBeenCalledTimes(1);
  });
});

import { entryBundle, newBuildAvailable } from "../../src/pwa/registerServiceWorker";

describe("W18 new build detection (sw.js itself never changes between deploys)", () => {
  const html = (h: string) => `<html><head><script type="module" crossorigin src="/assets/index-${h}.js"></script></head></html>`;
  it("extracts the entry bundle", () => {
    expect(entryBundle(html("AAA"))).toBe("/assets/index-AAA.js");
    expect(entryBundle("<html></html>")).toBe("");
  });
  const doc = (src: string | null) => ({ querySelector: () => (src ? { getAttribute: () => src } : null) }) as unknown as Document;
  const resp = (body: string, ok = true) => (async () => ({ ok, text: async () => body })) as unknown as typeof fetch;
  it("true only when the server entry differs from the running one", async () => {
    expect(await newBuildAvailable(doc("/assets/index-AAA.js"), resp(html("BBB")))).toBe(true);
    expect(await newBuildAvailable(doc("/assets/index-AAA.js"), resp(html("AAA")))).toBe(false);
  });
  it("false on errors, non-ok and dev pages", async () => {
    expect(await newBuildAvailable(doc("/assets/index-AAA.js"), resp("x", false))).toBe(false);
    expect(await newBuildAvailable(doc("/assets/index-AAA.js"), (async () => { throw new Error("offline"); }) as unknown as typeof fetch)).toBe(false);
    expect(await newBuildAvailable(doc(null), resp(html("BBB")))).toBe(false);
  });
});
