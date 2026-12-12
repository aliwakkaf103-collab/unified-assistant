import { describe, expect, it } from "vitest";
import { AUTO_RELOAD_COOLDOWN_MS, readLastReload, shouldAutoReload, stampReload } from "./autoUpdate";

// B078: the auto-reload loop guard. A bad deploy must never throw the phone into a
// reload loop, so the cooldown decision and its storage plumbing are pinned here.
describe("shouldAutoReload cooldown", () => {
  it("reloads when there is no previous auto-reload", () => {
    expect(shouldAutoReload(100_000, null)).toBe(true);
  });

  it("does not reload again inside the cooldown window", () => {
    expect(shouldAutoReload(100_000, 100_000 - AUTO_RELOAD_COOLDOWN_MS + 1)).toBe(false);
    expect(shouldAutoReload(100_000, 100_000)).toBe(false);
  });

  it("does not reload at exactly the cooldown boundary (strictly greater)", () => {
    expect(shouldAutoReload(100_000, 100_000 - AUTO_RELOAD_COOLDOWN_MS)).toBe(false);
  });

  it("reloads again once the cooldown has passed", () => {
    expect(shouldAutoReload(100_000, 100_000 - AUTO_RELOAD_COOLDOWN_MS - 1)).toBe(true);
  });

  it("honours a custom cooldown", () => {
    expect(shouldAutoReload(10_000, 9_000, 500)).toBe(true);
    expect(shouldAutoReload(10_000, 9_900, 500)).toBe(false);
  });
});

describe("auto-reload storage plumbing", () => {
  const memStorage = () => {
    const m = new Map<string, string>();
    return {
      getItem: (k: string) => (m.has(k) ? m.get(k)! : null),
      setItem: (k: string, v: string) => void m.set(k, v),
    };
  };

  it("round-trips a stamped timestamp", () => {
    const s = memStorage();
    stampReload(s, 12345);
    expect(readLastReload(s)).toBe(12345);
  });

  it("reads missing or corrupt values as null", () => {
    expect(readLastReload(memStorage())).toBeNull();
    const s = memStorage();
    s.setItem("a30_auto_reload_ts", "not-a-number");
    expect(readLastReload(s)).toBeNull();
  });

  it("survives storage that throws (private mode) on both read and write", () => {
    const throwing = {
      getItem: () => { throw new Error("denied"); },
      setItem: () => { throw new Error("denied"); },
    };
    expect(readLastReload(throwing)).toBeNull();
    expect(() => stampReload(throwing, 1)).not.toThrow();
  });
});
