import { describe, expect, it } from "vitest";

const store = new Map<string, string>();
const target = globalThis as unknown as { localStorage: Storage };
target.localStorage = {
  getItem: (k: string) => store.get(k) ?? null,
  setItem: (k: string, v: string) => void store.set(k, v),
  removeItem: (k: string) => void store.delete(k),
  clear: () => store.clear(),
  key: (i: number) => [...store.keys()][i] ?? null,
  get length() {
    return store.size;
  },
} as Storage;

import { safeGet, safeRemove, safeSet } from "./safeStorage";

describe("safeStorage", () => {
  it("round-trips values through localStorage", () => {
    expect(safeSet("k", "v")).toBe(true);
    expect(safeGet("k")).toBe("v");
    safeRemove("k");
    expect(safeGet("k")).toBeNull();
  });

  it("returns null / false instead of throwing when storage is blocked (no white screen)", () => {
    const normal = target.localStorage;
    target.localStorage = {
      getItem: () => {
        throw new Error("SecurityError");
      },
      setItem: () => {
        throw new Error("QuotaExceededError");
      },
      removeItem: () => {
        throw new Error("SecurityError");
      },
    } as unknown as Storage;
    try {
      expect(safeGet("k")).toBeNull();
      expect(safeSet("k", "v")).toBe(false);
      expect(() => safeRemove("k")).not.toThrow();
    } finally {
      target.localStorage = normal;
    }
  });
});
