import { describe, expect, it } from "vitest";
import { readLastReload, shouldAutoReload, stampReload, AUTO_RELOAD_COOLDOWN_MS } from "../../src/pwa/autoUpdate";

function fakeStorage() {
  const m = new Map<string, string>();
  return {
    getItem: (k: string) => (m.has(k) ? m.get(k)! : null),
    setItem: (k: string, v: string) => void m.set(k, v),
  };
}

describe("auto-update reload loop protection", () => {
  it("reloads when no auto-reload has happened yet", () => {
    expect(shouldAutoReload(100000, null)).toBe(true);
  });
  it("does not reload again inside the cooldown (loop guard)", () => {
    expect(shouldAutoReload(100000, 100000 - AUTO_RELOAD_COOLDOWN_MS + 1000)).toBe(false);
  });
  it("reloads again after the cooldown", () => {
    expect(shouldAutoReload(100000, 100000 - AUTO_RELOAD_COOLDOWN_MS - 1000)).toBe(true);
  });
  it("stamp/read round-trip through storage", () => {
    const s = fakeStorage();
    expect(readLastReload(s)).toBeNull();
    stampReload(s, 123456);
    expect(readLastReload(s)).toBe(123456);
  });
  it("a broken value reads as never reloaded", () => {
    const s = fakeStorage();
    s.setItem("a30_auto_reload_ts", "junk");
    expect(readLastReload(s)).toBeNull();
  });
});
